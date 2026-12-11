"""里程碑 1：全局快捷键录音 → 本地转写 → 打印文字。

  uv run python -m ccvoice                 # 开始使用
  uv run python -m ccvoice --detect-key    # 查看按键在配置里的写法
  uv run python -m ccvoice --file a.wav    # 不用麦克风，直接转写一个音频文件
"""
from __future__ import annotations

import argparse
import queue
import sys
import time
from pathlib import Path

import numpy as np

from . import config as config_mod
from .hotkey import PERMISSION_HINT, HotkeyListener, detect_keys
from .recorder import SR, Recorder, loudness
from .stt import Transcriber, clean


def process(audio: np.ndarray, cfg, tr: Transcriber):
    dur = len(audio) / SR
    vol = loudness(audio)
    info = f"{dur:.1f}s 音量 {vol:.3f}"
    if dur < cfg.min_seconds:
        print(f"  （太短，丢弃：{info}）", flush=True)
        return
    if vol < cfg.silence_rms:
        print(f"  （静音，丢弃：{info}，门限 {cfg.silence_rms}）", flush=True)
        return
    t = time.perf_counter()
    raw = tr.transcribe_raw(audio)
    cost = time.perf_counter() - t
    text = clean(raw, cfg)
    if text is None:
        print(f"  （疑似幻觉，丢弃：{raw!r}，{info}）", flush=True)
        return
    print(f"\n{text}", flush=True)
    print(f"  [{info} · 识别 {cost:.2f}s]", flush=True)


def main():
    ap = argparse.ArgumentParser(prog="ccvoice")
    ap.add_argument("--config", type=Path, help="配置文件路径，默认用项目根目录的 config.toml")
    ap.add_argument("--detect-key", action="store_true", help="打印按下的按键名字")
    ap.add_argument("--file", type=Path, help="转写一个音频文件（需要 ffmpeg）")
    args = ap.parse_args()

    if args.detect_key:
        try:
            detect_keys()
        except KeyboardInterrupt:
            pass
        return

    cfg = config_mod.load(args.config)
    tr = Transcriber(cfg)
    print("加载模型并预热……", flush=True)
    t = time.perf_counter()
    tr.warmup()
    print(f"就绪（{time.perf_counter() - t:.1f}s）", flush=True)

    if args.file:
        import mlx_whisper
        process(np.array(mlx_whisper.audio.load_audio(str(args.file))), cfg, tr)
        return

    rec = Recorder()
    jobs: queue.Queue[np.ndarray] = queue.Queue()

    def on_start():
        try:
            rec.start()
            print("● 录音中……", flush=True)
        except Exception as e:  # 麦克风打不开时不退出
            print(f"  （打开麦克风失败：{e}）", flush=True)

    def on_stop():
        jobs.put(rec.stop())

    hk = HotkeyListener(cfg.hotkey, cfg.mode, on_start, on_stop)
    hk.start()
    if not hk.trusted:
        print(PERMISSION_HINT, flush=True)
    how = "按住说话，松开结束" if cfg.mode == "hold" else "按一下开始，再按一下结束"
    print(f"快捷键：{cfg.hotkey}（{how}）。Ctrl+C 退出。", flush=True)

    try:
        while True:  # 转写放在主线程，按键回调只负责开关录音
            process(jobs.get(), cfg, tr)
    except KeyboardInterrupt:
        print("\n再见。")
        sys.exit(0)


if __name__ == "__main__":
    main()
