"""读取 config.toml，缺的项用默认值补上。"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass
class Config:
    hotkey: str = "alt_r"
    mode: str = "hold"  # hold | toggle
    model: str = "mlx-community/whisper-large-v3-turbo"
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


def load(path: Path | None = None) -> Config:
    path = path or DEFAULT_PATH
    raw = tomllib.loads(path.read_text("utf-8")) if path.exists() else {}
    hk, stt = raw.get("hotkey", {}), raw.get("stt", {})
    audio, flt = raw.get("audio", {}), raw.get("filter", {})
    out = raw.get("output", {})
    d = Config()
    cfg = Config(
        hotkey=hk.get("key", d.hotkey),
        mode=hk.get("mode", d.mode),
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
    )
    if cfg.mode not in ("hold", "toggle"):
        raise ValueError(f"hotkey.mode 只能是 hold 或 toggle，现在是 {cfg.mode!r}")
    if cfg.output not in ("paste", "print"):
        raise ValueError(f"output.mode 只能是 paste 或 print，现在是 {cfg.output!r}")
    return cfg
