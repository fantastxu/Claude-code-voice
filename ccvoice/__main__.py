"""全局快捷键录音 → 本地转写（mlx-whisper 或 faster-whisper） → 粘贴到当前焦点窗口；Claude Code 回复完后朗读回复。

  uv run python -m ccvoice                 # 开始使用
  uv run python -m ccvoice --install-hooks # 把朗读用的 hook 装进 ~/.claude/settings.json
  uv run python -m ccvoice --say "你好"     # 试听朗读效果
  uv run python -m ccvoice --detect-key    # 查看按键在配置里的写法
  uv run python -m ccvoice --file a.wav    # 不用麦克风，直接转写一个音频文件
"""
from __future__ import annotations

import argparse
import os
import queue
import signal
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import config as config_mod
from . import paste, server
from .feedback import IDLE, RECORDING, TRANSCRIBING, MenuBar, Sounds
from .hook import clear_ready_files, write_ready_files
from .hotkey import PERMISSION_HINT, HotkeyListener, detect_keys
from .recorder import SR, Recorder, loudness
from .readable import to_speech
from .stt import Transcriber, clean, load_audio


def process(audio: np.ndarray, cfg, tr: Transcriber, skip: float = 0.0) -> str | None:
    dur = len(audio) / SR
    vol = loudness(audio[int(SR * skip):]) if dur > skip else 0.0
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
    return text


def main():
    ap = argparse.ArgumentParser(prog="ccvoice")
    ap.add_argument("--config", type=Path, help="配置文件路径，默认用项目根目录的 config.toml")
    ap.add_argument("--detect-key", action="store_true", help="打印按下的按键名字")
    ap.add_argument("--file", type=Path, help="转写一个音频文件（需要 ffmpeg）")
    ap.add_argument("--install-hooks", action="store_true", help="把朗读用的 hook 装进 ~/.claude/settings.json")
    ap.add_argument("--uninstall-hooks", action="store_true", help="从 ~/.claude/settings.json 移除朗读 hook")
    ap.add_argument("--say", metavar="TEXT", help="清洗并朗读一段文字后退出（试听音色和语速）")
    args = ap.parse_args()

    if args.install_hooks:
        server.install_hooks()
        return
    if args.uninstall_hooks:
        server.uninstall_hooks()
        return

    if args.detect_key:
        try:
            detect_keys()
        except KeyboardInterrupt:
            pass
        return

    cfg = config_mod.load(args.config)
    if args.say:
        _say_and_wait(to_speech(args.say, cfg.tts_max_chars), cfg)
        return
    try:
        tr = Transcriber(cfg)
    except RuntimeError as e:
        sys.exit(str(e))

    if args.file:
        _warmup(tr)
        process(load_audio(args.file), cfg, tr)
        return

    stopping = threading.Event()
    menubar = None

    def shutdown(*_):
        stopping.set()
        if menubar:
            menubar.stop()

    signal.signal(signal.SIGTERM, shutdown)  # /speak-quit 和 kill 都走正常退出
    signal.signal(signal.SIGINT, shutdown)

    rec = Recorder()
    jobs: queue.Queue[np.ndarray] = queue.Queue()
    ready = threading.Event()
    sounds = Sounds(cfg.start_sound, cfg.stop_sound, cfg.sound_volume)
    skip = 0.25 if sounds.has_start else 0.0  # 开头的提示音可能被麦克风录进去，算音量时跳过
    state = {"recording": False}

    def set_state(st: str):
        if menubar:
            menubar.set_state(st)

    def worker():
        # 模型在这个线程里加载和使用（MLX 要求在同一个线程里用）
        _warmup(tr)
        ready.set()
        while True:
            text = process(jobs.get(), cfg, tr, skip=skip)
            if text and cfg.output == "paste":
                try:
                    paste.wait_modifiers_released(hk.held)
                    print(f"  → 粘贴到 {paste.frontmost_app()}", flush=True)
                    paste.paste(text, auto_enter=cfg.auto_enter,
                                restore_clipboard=cfg.restore_clipboard)
                except Exception as e:
                    print(f"  （粘贴失败：{e}）", flush=True)
            if jobs.empty() and not state["recording"]:
                set_state(IDLE)

    def on_start():
        if speaker:
            speaker.stop()  # 开口说话就打断朗读
        try:
            rec.start()
        except Exception as e:  # 麦克风打不开时不退出
            print(f"  （打开麦克风失败：{e}）", flush=True)
            return
        state["recording"] = True
        sounds.start()
        set_state(RECORDING)
        print("● 录音中……", flush=True)

    def on_stop():
        if not state["recording"]:
            return
        state["recording"] = False
        audio = rec.stop()
        sounds.stop()
        set_state(TRANSCRIBING)
        jobs.put(audio)

    threading.Thread(target=worker, daemon=True).start()
    while not ready.wait(0.2):  # 等模型就绪；期间收到退出信号也能退
        if stopping.is_set():
            sys.exit(0)

    speaker = _make_speaker(cfg)
    close_server = _start_server(cfg, speaker)
    hk = HotkeyListener(cfg.hotkey, cfg.mode, on_start, on_stop)
    hk.start()
    if not hk.trusted:
        print(PERMISSION_HINT, flush=True)
    how = "按住说话，松开结束" if cfg.mode == "hold" else "按一下开始，再按一下结束"
    where = "粘贴到当前焦点窗口" + ("并回车" if cfg.auto_enter else "") \
        if cfg.output == "paste" else "只打印"
    print(f"快捷键：{cfg.hotkey}（{how}）。输出：{where}。Ctrl+C 退出。", flush=True)
    if cfg.menubar:
        menubar = MenuBar(f"快捷键 {cfg.hotkey}：{how}", shutdown)
    write_ready_files(os.getpid())  # 最后才写：/speak on 以它为“已就绪”的标志

    try:
        if menubar and not stopping.is_set():
            menubar.run()  # 主线程跑菜单栏的事件循环，直到 shutdown()
        else:
            while not stopping.wait(0.5):
                pass
        print("\n再见。")
    finally:
        close_server()
        clear_ready_files(os.getpid())
        _discard_tty_input()
    sys.exit(0)


def _warmup(tr: Transcriber):
    print(f"加载模型并预热（{tr.engine}：{tr.model}）……", flush=True)
    t = time.perf_counter()
    tr.warmup()
    print(f"就绪（{time.perf_counter() - t:.1f}s）", flush=True)


def _make_speaker(cfg):
    if not cfg.tts_enabled:
        return None
    from .tts import Speaker
    return Speaker(cfg.tts_voice, cfg.tts_rate, cfg.tts_pitch,
                   log=lambda m: print(m, flush=True))


def _start_server(cfg, speaker):
    """接收 Claude Code hook 转来的消息：Stop → 朗读回复，UserPromptSubmit → 停止朗读。"""
    if speaker is None:
        print("朗读：已关闭（config.toml 里 tts.enabled = false）", flush=True)
        return lambda: None

    def handle(msg: dict):
        if msg.get("ccvoice") == "quit":
            os.kill(os.getpid(), signal.SIGTERM)  # 让主线程走正常退出流程
            return
        event = msg.get("hook_event_name")
        if event == "UserPromptSubmit":
            speaker.stop()
        elif event == "Stop":
            text = to_speech(msg.get("last_assistant_message") or "", cfg.tts_max_chars)
            if text:
                preview = text.replace("\n", " ")
                print(f"🔊 {preview[:60]}{'…' if len(preview) > 60 else ''}", flush=True)
                speaker.say(text)

    try:
        close = server.serve(handle)
    except server.AlreadyRunning as e:
        print(f"朗读：{e}", flush=True)
        return lambda: None
    print("朗读：在 Claude Code 会话里输入 /speak on 开启，该会话回复完会读出来；/speak-quit 退出"
          if server.hooks_installed() else
          "朗读：还没装 hook，先运行 uv run python -m ccvoice --install-hooks", flush=True)
    return close


def _say_and_wait(text: str, cfg):
    from .tts import Speaker
    print(text, flush=True)
    sp = Speaker(cfg.tts_voice, cfg.tts_rate, cfg.tts_pitch)
    sp.say(text)
    time.sleep(0.5)
    while sp.busy():
        time.sleep(0.1)


def _discard_tty_input():
    """丢掉本终端里还没读的输入。焦点在本窗口时粘贴进来的文字会留在这里，
    不清掉的话，程序退出后 shell 会把它当命令读进去。"""
    try:
        import termios
        if sys.stdin.isatty():
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except Exception:
        pass


if __name__ == "__main__":
    main()
