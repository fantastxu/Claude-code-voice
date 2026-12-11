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
    min_seconds: float = 0.3
    silence_rms: float = 0.01
    hallucination_phrases: list[str] = field(default_factory=list)
    corrections: dict[str, str] = field(default_factory=dict)


def load(path: Path | None = None) -> Config:
    path = path or DEFAULT_PATH
    raw = tomllib.loads(path.read_text("utf-8")) if path.exists() else {}
    hk, stt = raw.get("hotkey", {}), raw.get("stt", {})
    audio, flt = raw.get("audio", {}), raw.get("filter", {})
    d = Config()
    cfg = Config(
        hotkey=hk.get("key", d.hotkey),
        mode=hk.get("mode", d.mode),
        model=stt.get("model", d.model),
        language=stt.get("language", d.language),
        initial_prompt=stt.get("initial_prompt") or None,
        min_seconds=float(audio.get("min_seconds", d.min_seconds)),
        silence_rms=float(audio.get("silence_rms", d.silence_rms)),
        hallucination_phrases=list(flt.get("hallucination_phrases", [])),
        corrections=dict(raw.get("corrections", {})),
    )
    if cfg.mode not in ("hold", "toggle"):
        raise ValueError(f"hotkey.mode 只能是 hold 或 toggle，现在是 {cfg.mode!r}")
    return cfg
