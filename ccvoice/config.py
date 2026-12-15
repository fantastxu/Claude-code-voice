"""Load the settings (config.toml + config.local.toml) and fill in defaults for anything missing."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import configfile, languages, messages
from .messages import t
from .languages import Language

STT_ENGINES = ("auto", "mlx", "faster-whisper")


@dataclass
class Config:
    hotkey: str = "alt_r"
    mode: str = "hold"  # hold | toggle
    engine: str = "auto"  # auto | mlx | faster-whisper
    model: str = ""       # empty: the engine's default model
    language: str = "en"  # see languages.py
    lang: Language = field(default_factory=lambda: languages.get("en"))
    initial_prompt: str | None = None
    add_period: bool = True
    min_seconds: float = 0.3
    silence_rms: float = 0.01
    hallucination_phrases: list[str] = field(default_factory=list)
    corrections: dict[str, str] = field(default_factory=dict)
    output: str = "paste"  # paste | print
    auto_enter: bool = False
    restore_clipboard: bool = True
    tts_enabled: bool = True
    tts_voice: str = ""   # these four: empty means the language's default
    tts_rate: str = ""
    tts_pitch: str = ""
    tts_max_chars: int = -1
    tts_stop_key: str = "esc"   # key that stops the reading; "" to turn off
    start_sound: str = "Tink"   # sound at the start of recording (name from /System/Library/Sounds); "" for none
    stop_sound: str = "Pop"     # sound at the end of recording
    sound_volume: float = 0.3
    menubar: bool = True        # menu bar icon


def load(path: Path | None = None) -> Config:
    raw = configfile.read(path)  # config.toml + config.local.toml, or just --config
    hk, stt = raw.get("hotkey", {}), raw.get("stt", {})
    audio, flt = raw.get("audio", {}), raw.get("filter", {})
    out, tts = raw.get("output", {}), raw.get("tts", {})
    fb = raw.get("feedback", {})
    d = Config()
    messages.set_language(str(raw.get("language") or stt.get("language") or d.language))
    cfg = Config(
        hotkey=hk.get("key", d.hotkey),
        mode=hk.get("mode", d.mode),
        engine=stt.get("engine", d.engine),
        model=stt.get("model", d.model),
        language=str(raw.get("language") or stt.get("language") or d.language),
        initial_prompt=stt.get("initial_prompt") or None,
        add_period=bool(stt.get("add_period", d.add_period)),
        min_seconds=float(audio.get("min_seconds", d.min_seconds)),
        silence_rms=float(audio.get("silence_rms", d.silence_rms)),
        hallucination_phrases=list(flt.get("hallucination_phrases", [])),  # in addition to the language's own list
        corrections=dict(raw.get("corrections", {})),
        output=out.get("mode", d.output),
        auto_enter=bool(out.get("auto_enter", d.auto_enter)),
        restore_clipboard=bool(out.get("restore_clipboard", d.restore_clipboard)),
        tts_enabled=bool(tts.get("enabled", d.tts_enabled)),
        tts_voice=tts.get("voice", d.tts_voice),
        tts_rate=tts.get("rate", d.tts_rate),
        tts_pitch=tts.get("pitch", d.tts_pitch),
        tts_max_chars=int(tts.get("max_chars", d.tts_max_chars)),  # 0 means no limit
        tts_stop_key=str(tts.get("stop_key", d.tts_stop_key)).strip(),
        start_sound=str(fb.get("start_sound", d.start_sound)),
        stop_sound=str(fb.get("stop_sound", d.stop_sound)),
        sound_volume=float(fb.get("sound_volume", d.sound_volume)),
        menubar=bool(fb.get("menubar", d.menubar)),
    )
    if cfg.mode not in ("hold", "toggle"):
        raise ValueError(t("bad_mode", v=cfg.mode))
    if cfg.engine not in STT_ENGINES:
        raise ValueError(t("bad_engine", opts=" / ".join(STT_ENGINES), v=cfg.engine))
    if cfg.output not in ("paste", "print"):
        raise ValueError(t("bad_output", v=cfg.output))
    # unset items take the language's defaults
    lang = cfg.lang = languages.get(cfg.language)
    cfg.initial_prompt = cfg.initial_prompt or lang.initial_prompt
    cfg.tts_voice = cfg.tts_voice or lang.voice
    cfg.tts_rate = cfg.tts_rate or lang.rate
    cfg.tts_pitch = cfg.tts_pitch or lang.pitch
    if cfg.tts_max_chars < 0:
        cfg.tts_max_chars = lang.max_chars
    cfg.hallucination_phrases = [*lang.hallucinations, *cfg.hallucination_phrases]
    return cfg
