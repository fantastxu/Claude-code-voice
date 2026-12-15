"""Global hotkey recording → local transcription (mlx-whisper or faster-whisper) → paste into the focused window;
reads Claude Code's replies aloud when they finish.

  uv run python -m ccvoice                 # run in the foreground
  uv run python -m ccvoice --install-hooks # add the hooks to ~/.claude/settings.json
  uv run python -m ccvoice --say "Hello"    # try the voice
  uv run python -m ccvoice --detect-key    # show how keys are named in the config
  uv run python -m ccvoice --file a.wav    # transcribe an audio file instead of the microphone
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
from .hotkey import HotkeyListener, detect_keys
from .recorder import SR, Recorder, loudness
from . import messages
from .messages import t
from .readable import to_speech
from .stt import Transcriber, clean, load_audio


def process(audio: np.ndarray, cfg, tr: Transcriber, skip: float = 0.0) -> str | None:
    dur = len(audio) / SR
    vol = loudness(audio[int(SR * skip):]) if dur > skip else 0.0
    info = t("info", dur=dur, vol=vol)
    if dur < cfg.min_seconds:
        print(t("too_short", info=info), flush=True)
        return
    if vol < cfg.silence_rms:
        print(t("silent", info=info, thr=cfg.silence_rms), flush=True)
        return
    t0 = time.perf_counter()
    raw = tr.transcribe_raw(audio)
    cost = time.perf_counter() - t0
    text = clean(raw, cfg)
    if text is None:
        print(t("hallucination", raw=raw, info=info), flush=True)
        return
    print(f"\n{text}", flush=True)
    print(t("transcribed", info=info, cost=cost), flush=True)
    return text


def main():
    ap = argparse.ArgumentParser(prog="ccvoice")
    ap.add_argument("--config", type=Path, help="config file (default: config.toml in the project root)")
    ap.add_argument("--detect-key", action="store_true", help="print the name of each key you press")
    ap.add_argument("--file", type=Path, help="transcribe an audio file (needs ffmpeg)")
    ap.add_argument("--install-hooks", action="store_true", help="add the hooks and /speak commands to Claude Code")
    ap.add_argument("--uninstall-hooks", action="store_true", help="remove the hooks and /speak commands from Claude Code")
    ap.add_argument("--say", metavar="TEXT", help="clean up and read a piece of text aloud, then exit (to try the voice)")
    args = ap.parse_args()
    messages.set_language(messages.language_from_config(args.config))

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
        _say_and_wait(to_speech(args.say, cfg.tts_max_chars, cfg.lang), cfg)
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

    signal.signal(signal.SIGTERM, shutdown)  # /speak-quit and kill both exit cleanly
    signal.signal(signal.SIGINT, shutdown)

    rec = Recorder()
    jobs: queue.Queue[np.ndarray] = queue.Queue()
    ready = threading.Event()
    sounds = Sounds(cfg.start_sound, cfg.stop_sound, cfg.sound_volume)
    skip = 0.25 if sounds.has_start else 0.0  # the start sound may be picked up by the mic; skip it when measuring loudness
    state = {"recording": False}

    def set_state(st: str):
        if menubar:
            menubar.set_state(st)

    def worker():
        # the model is loaded and used in this thread (MLX requires the same thread)
        _warmup(tr)
        ready.set()
        while True:
            text = process(jobs.get(), cfg, tr, skip=skip)
            if text and cfg.output == "paste":
                try:
                    paste.wait_modifiers_released(hk.held)
                    print(t("pasted_to", app=paste.frontmost_app()), flush=True)
                    paste.paste(text, auto_enter=cfg.auto_enter,
                                restore_clipboard=cfg.restore_clipboard)
                except Exception as e:
                    print(t("paste_failed", e=e), flush=True)
            if jobs.empty() and not state["recording"]:
                set_state(IDLE)

    def on_start():
        if speaker:
            speaker.stop()  # talking interrupts the spoken reply
        try:
            rec.start()
        except Exception as e:  # don't exit if the microphone can't be opened
            print(t("mic_failed", e=e), flush=True)
            return
        state["recording"] = True
        sounds.start()
        set_state(RECORDING)
        print(t("recording"), flush=True)

    def on_stop():
        if not state["recording"]:
            return
        state["recording"] = False
        audio = rec.stop()
        sounds.stop()
        set_state(TRANSCRIBING)
        jobs.put(audio)

    threading.Thread(target=worker, daemon=True).start()
    while not ready.wait(0.2):  # wait for the model; still exit if a quit signal arrives meanwhile
        if stopping.is_set():
            sys.exit(0)

    speaker = _make_speaker(cfg)
    close_server = _start_server(cfg, speaker)
    if not messages.has_translation(cfg.language):
        threading.Thread(target=_translate, args=(cfg, args.config, speaker), daemon=True).start()
    extra = {}
    if speaker and cfg.tts_stop_key:
        def stop_reading():
            if speaker.busy():
                speaker.stop()
                print(t("tts_stopped", key=cfg.tts_stop_key), flush=True)
        extra[cfg.tts_stop_key] = stop_reading
    hk = HotkeyListener(cfg.hotkey, cfg.mode, on_start, on_stop, extra)
    hk.start()
    if not hk.trusted:
        print(t("perm_hint"), flush=True)
    how = t("how_hold" if cfg.mode == "hold" else "how_toggle")
    where = t(("out_paste_enter" if cfg.auto_enter else "out_paste") if cfg.output == "paste" else "out_print")
    print(t("startup", key=cfg.hotkey, how=how, where=where), flush=True)
    if cfg.menubar:
        menubar = MenuBar(t("menubar_hint", key=cfg.hotkey, how=how), shutdown)
    write_ready_files(os.getpid())  # written last: /speak on treats it as the "ready" signal

    try:
        if menubar and not stopping.is_set():
            menubar.run()  # the main thread runs the menu bar event loop until shutdown()
        else:
            while not stopping.wait(0.5):
                pass
        print("\n" + t("bye"))
    finally:
        close_server()
        clear_ready_files(os.getpid())
        _discard_tty_input()
    # Exit without the interpreter's normal shutdown: sounddevice's atexit handler (Pa_Terminate) can deadlock
    # stopping an audio stream, leaving a hung process with a frozen menu bar icon. Our cleanup is already done.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


def _warmup(tr: Transcriber):
    print(t("loading", engine=tr.engine, model=tr.model), flush=True)
    t0 = time.perf_counter()
    tr.warmup()
    print(t("ready", secs=time.perf_counter() - t0), flush=True)


def _make_speaker(cfg):
    if not cfg.tts_enabled:
        return None
    from .tts import Speaker
    return Speaker(cfg.tts_voice, cfg.tts_rate, cfg.tts_pitch,
                   log=lambda m: print(m, flush=True))


def _translate(cfg, config_path, speaker):
    """Translate messages and language text for a language without hand-written ones (see translate.py),
    then switch to them without a restart."""
    from . import translate
    name = cfg.lang.name
    print(t("translating", name=name), flush=True)
    try:
        translate.translate(cfg.language)
    except Exception as e:
        print(t("translate_failed", name=name, e=e), flush=True)
    messages.set_language(cfg.language)
    fresh = config_mod.load(config_path)
    cfg.lang, cfg.initial_prompt, cfg.tts_voice = fresh.lang, fresh.initial_prompt, fresh.tts_voice
    if speaker:
        speaker.voice = cfg.tts_voice
    if messages.has_translation(cfg.language):
        print(t("translated", name=cfg.lang.name) + f" (voice: {cfg.tts_voice})", flush=True)


def _start_server(cfg, speaker):
    """Handle messages forwarded by the Claude Code hooks: Stop → read the reply, UserPromptSubmit → stop reading."""
    if speaker is None:
        print(t("tts_disabled"), flush=True)
        return lambda: None

    def handle(msg: dict):
        if msg.get("ccvoice") == "quit":
            os.kill(os.getpid(), signal.SIGTERM)  # let the main thread go through the normal exit
            return
        event = msg.get("hook_event_name")
        if event == "UserPromptSubmit":
            speaker.stop()
        elif event == "Stop":
            text = to_speech(msg.get("last_assistant_message") or "", cfg.tts_max_chars, cfg.lang)
            if text:
                preview = text.replace("\n", " ")
                print(f"🔊 {preview[:60]}{'…' if len(preview) > 60 else ''}", flush=True)
                speaker.say(text)

    try:
        close = server.serve(handle)
    except server.AlreadyRunning as e:
        print(t("tts_error", e=e), flush=True)
        return lambda: None
    print(t("tts_ready" if server.hooks_installed() else "tts_no_hooks"), flush=True)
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
    """Discard unread input in this terminal. Text pasted while this window had focus stays here,
    and the shell would read it as a command after we exit."""
    try:
        import termios
        if sys.stdin.isatty():
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except Exception:
        pass


if __name__ == "__main__":
    main()
