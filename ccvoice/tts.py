"""流式朗读：按句子切分 → edge-tts 合成 MP3 → ffmpeg 解码成 PCM → sounddevice 播放。

合成和播放分在两个线程，第一句一合成好就开始播放，后面的句子边播边合成。
stop() 会立刻停止播放并丢掉还没读的内容。
"""
from __future__ import annotations

import asyncio
import queue
import re
import subprocess
import threading
import time

import edge_tts
import numpy as np
import sounddevice as sd

SR = 24000
_PIECE = SR // 20  # 每次写 50ms，打断时最多再响这么久（加上声卡缓冲）
_SPLIT = re.compile(r"(?<=[。！？!?；;\n])")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SPLIT.split(text) if s.strip()]


class Speaker:
    def __init__(self, voice: str, rate: str, pitch: str, log=print):
        self.voice, self.rate, self.pitch = voice, rate, pitch
        self.log = log
        self._gen = 0                    # 每次 stop() 加一，旧任务看到编号变了就作废
        self._texts: queue.Queue[tuple[int, str]] = queue.Queue()
        self._pcm: queue.Queue[tuple[int, np.ndarray]] = queue.Queue()
        self._synth_busy = False
        self._playing = False
        threading.Thread(target=self._synth_loop, daemon=True).start()
        threading.Thread(target=self._play_loop, daemon=True).start()

    def say(self, text: str):
        """打断正在读的内容，改读这段。"""
        gen = self.stop()
        for s in split_sentences(text):
            self._texts.put((gen, s))

    def stop(self) -> int:
        self._gen += 1
        for q in (self._texts, self._pcm):
            try:
                while True:
                    q.get_nowait()
            except queue.Empty:
                pass
        return self._gen

    def busy(self) -> bool:
        """还有没读完的内容（包括声卡里还没放完的）。"""
        return self._synth_busy or not self._texts.empty() or not self._pcm.empty() \
            or self._playing

    # ---- 合成 ----
    def _synth_loop(self):
        while True:
            gen, text = self._texts.get()
            if gen != self._gen:
                continue
            self._synth_busy = True
            try:
                self._synth(text, gen)
            except Exception as e:  # 网络抖动等：跳过这一句，不影响后面
                self.log(f"  （朗读失败，跳过一句：{e}）")
            finally:
                self._synth_busy = False

    def _synth(self, text: str, gen: int):
        ff = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-fflags", "nobuffer", "-probesize", "32",
             "-analyzeduration", "0", "-f", "mp3", "-i", "pipe:0",
             "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)

        def read():
            rest = b""
            while b := ff.stdout.read(4096):
                b = rest + b
                n = len(b) // 4 * 4
                rest = b[n:]
                if n and gen == self._gen:
                    self._pcm.put((gen, np.frombuffer(b[:n], dtype=np.float32)))

        reader = threading.Thread(target=read, daemon=True)
        reader.start()

        async def feed():
            comm = edge_tts.Communicate(text, self.voice, rate=self.rate, pitch=self.pitch)
            async for ch in comm.stream():
                if gen != self._gen:
                    break
                if ch["type"] == "audio":
                    ff.stdin.write(ch["data"])

        try:
            asyncio.run(feed())
        finally:
            try:
                ff.stdin.close()
            except OSError:
                pass
            if gen != self._gen:
                ff.kill()
            reader.join()
            ff.wait()

    # ---- 播放 ----
    def _play_loop(self):
        stream: sd.OutputStream | None = None
        stream_gen = -1
        idle_since = 0.0

        def close(drain: bool):
            nonlocal stream
            (stream.stop if drain else stream.abort)()  # stop 放完缓冲，abort 立刻停
            stream.close()
            stream = None
            self._playing = False

        while True:
            try:
                gen, pcm = self._pcm.get(timeout=0.1)
            except queue.Empty:
                gen, pcm = None, None
            if stream is not None and stream_gen != self._gen:
                close(drain=False)  # 被打断
            if pcm is None:
                # 句子之间可能在等网络，空闲超过 1 秒且没有待合成的内容才关掉声卡
                if stream is not None and not self._synth_busy and self._texts.empty():
                    if idle_since == 0.0:
                        idle_since = time.monotonic()
                    elif time.monotonic() - idle_since > 1.0:
                        close(drain=True)
                continue
            idle_since = 0.0
            if gen != self._gen:
                continue
            if stream is None:
                stream = sd.OutputStream(samplerate=SR, channels=1, dtype="float32")
                stream.start()
                stream_gen = gen
                self._playing = True
            for i in range(0, len(pcm), _PIECE):
                if gen != self._gen:
                    break  # 下一圈循环开头会关掉声卡
                stream.write(pcm[i:i + _PIECE])
