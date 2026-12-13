"""Streaming speech: split into sentences → edge-tts synthesizes MP3 → ffmpeg decodes to PCM → sounddevice plays it.

Synthesis and playback run in separate threads: playback starts as soon as the first sentence is ready,
and later sentences are synthesized while earlier ones play.
stop() halts playback immediately and drops anything not yet read.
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

from .messages import t

SR = 24000
_PIECE = SR // 20  # write 50 ms at a time; an interruption plays at most this much more (plus the device buffer)
_SPLIT = re.compile(r"(?<=[。！？!?；;\n])|(?<=\.)(?=\s)")  # in English/Spanish a period ends a sentence only when followed by a space


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SPLIT.split(text) if s.strip()]


class Speaker:
    def __init__(self, voice: str, rate: str, pitch: str, log=print):
        self.voice, self.rate, self.pitch = voice, rate, pitch
        self.log = log
        self._gen = 0                    # bumped by each stop(); older work sees the change and is dropped
        self._texts: queue.Queue[tuple[int, str]] = queue.Queue()
        self._pcm: queue.Queue[tuple[int, np.ndarray]] = queue.Queue()
        self._synth_busy = False
        self._playing = False
        threading.Thread(target=self._synth_loop, daemon=True).start()
        threading.Thread(target=self._play_loop, daemon=True).start()

    def say(self, text: str):
        """Interrupt whatever is being read and read this instead."""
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
        """Whether anything is left to read (including audio still in the device buffer)."""
        return self._synth_busy or not self._texts.empty() or not self._pcm.empty() \
            or self._playing

    # ---- synthesis ----
    def _synth_loop(self):
        while True:
            gen, text = self._texts.get()
            if gen != self._gen:
                continue
            self._synth_busy = True
            try:
                self._synth(text, gen)
            except Exception as e:  # network hiccups etc.: skip this sentence, keep going
                self.log(t("tts_sentence_failed", e=e))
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

    # ---- playback ----
    def _play_loop(self):
        stream: sd.OutputStream | None = None
        stream_gen = -1
        idle_since = 0.0

        def close(drain: bool):
            nonlocal stream
            (stream.stop if drain else stream.abort)()  # stop drains the buffer, abort stops at once
            stream.close()
            stream = None
            self._playing = False

        while True:
            try:
                gen, pcm = self._pcm.get(timeout=0.1)
            except queue.Empty:
                gen, pcm = None, None
            if stream is not None and stream_gen != self._gen:
                close(drain=False)  # interrupted
            if pcm is None:
                # we may be waiting on the network between sentences; close the device only after 1 s idle with nothing pending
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
                    break  # the device is closed at the top of the next loop
                stream.write(pcm[i:i + _PIECE])
