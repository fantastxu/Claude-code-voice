"""读取 config.toml，缺的项用默认值补上。"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.toml"
STT_ENGINES = ("auto", "mlx", "faster-whisper")


@dataclass
class Config:
    hotkey: str = "alt_r"
    mode: str = "hold"  # hold | toggle
    engine: str = "auto"  # auto | mlx | faster-whisper
    model: str = ""       # 空：用所选引擎的默认模型
    language: str = "zh"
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
    tts_voice: str = "zh-CN-XiaoyiNeural"
    tts_rate: str = "+10%"
    tts_pitch: str = "+20Hz"
    tts_max_chars: int = 200
    start_sound: str = "Tink"   # 开始录音的提示音（/System/Library/Sounds 里的名字），空字符串不放
    stop_sound: str = "Pop"     # 结束录音的提示音
    sound_volume: float = 0.3
    menubar: bool = True        # 菜单栏图标


def load(path: Path | None = None) -> Config:
    path = path or DEFAULT_PATH
    raw = tomllib.loads(path.read_text("utf-8")) if path.exists() else {}
    hk, stt = raw.get("hotkey", {}), raw.get("stt", {})
    audio, flt = raw.get("audio", {}), raw.get("filter", {})
    out, tts = raw.get("output", {}), raw.get("tts", {})
    fb = raw.get("feedback", {})
    d = Config()
    cfg = Config(
        hotkey=hk.get("key", d.hotkey),
        mode=hk.get("mode", d.mode),
        engine=stt.get("engine", d.engine),
        model=stt.get("model", d.model),
        language=stt.get("language", d.language),
        initial_prompt=stt.get("initial_prompt") or None,
        add_period=bool(stt.get("add_period", d.add_period)),
        min_seconds=float(audio.get("min_seconds", d.min_seconds)),
        silence_rms=float(audio.get("silence_rms", d.silence_rms)),
        hallucination_phrases=list(flt.get("hallucination_phrases", [])),
        corrections=dict(raw.get("corrections", {})),
        output=out.get("mode", d.output),
        auto_enter=bool(out.get("auto_enter", d.auto_enter)),
        restore_clipboard=bool(out.get("restore_clipboard", d.restore_clipboard)),
        tts_enabled=bool(tts.get("enabled", d.tts_enabled)),
        tts_voice=tts.get("voice", d.tts_voice),
        tts_rate=tts.get("rate", d.tts_rate),
        tts_pitch=tts.get("pitch", d.tts_pitch),
        tts_max_chars=int(tts.get("max_chars", d.tts_max_chars)),
        start_sound=str(fb.get("start_sound", d.start_sound)),
        stop_sound=str(fb.get("stop_sound", d.stop_sound)),
        sound_volume=float(fb.get("sound_volume", d.sound_volume)),
        menubar=bool(fb.get("menubar", d.menubar)),
    )
    if cfg.mode not in ("hold", "toggle"):
        raise ValueError(f"hotkey.mode 只能是 hold 或 toggle，现在是 {cfg.mode!r}")
    if cfg.engine not in STT_ENGINES:
        raise ValueError(f"stt.engine 只能是 {' / '.join(STT_ENGINES)}，现在是 {cfg.engine!r}")
    if cfg.output not in ("paste", "print"):
        raise ValueError(f"output.mode 只能是 paste 或 print，现在是 {cfg.output!r}")
    return cfg
