"""Speech recognition (mlx-whisper or faster-whisper, chosen in the config) and transcript cleanup."""
from __future__ import annotations

import platform
import re
from functools import lru_cache
import subprocess
import sys
from typing import Callable

import numpy as np

from .config import Config
from .messages import t

TAIL_SILENCE = 0.4  # seconds
SR = 16000
DEFAULT_MODELS = {
    "mlx": "mlx-community/whisper-large-v3-turbo",
    "faster-whisper": "large-v3-turbo",
}


def resolve_engine(name: str) -> str:
    """auto: mlx on Apple Silicon Macs, faster-whisper elsewhere."""
    if name == "auto":
        apple_silicon = sys.platform == "darwin" and platform.machine() == "arm64"
        return "mlx" if apple_silicon else "faster-whisper"
    return name


def _mlx(cfg: Config, model: str) -> Callable[[np.ndarray], str]:
    try:
        import mlx_whisper
    except ImportError as e:
        raise RuntimeError(t("mlx_unavailable")) from e

    def run(audio: np.ndarray) -> str:
        r = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=model,
            language=cfg.language,               # fixed language, so short phrases aren't misdetected
            initial_prompt=cfg.initial_prompt,
            condition_on_previous_text=False,    # don't carry errors over from the previous segment
            fp16=True,
            verbose=None,
        )
        return r["text"]
    return run


def _faster_whisper(cfg: Config, model: str) -> Callable[[np.ndarray], str]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError(t("fw_missing")) from e
    m = WhisperModel(model, device="auto", compute_type="auto")  # falls back to CPU without an NVIDIA GPU

    def run(audio: np.ndarray) -> str:
        segments, _ = m.transcribe(
            audio,
            language=cfg.language,
            initial_prompt=cfg.initial_prompt,
            condition_on_previous_text=False,
        )
        return "".join(s.text for s in segments)
    return run


_ENGINES = {"mlx": _mlx, "faster-whisper": _faster_whisper}


class Transcriber:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.engine = resolve_engine(cfg.engine)
        self.model = cfg.model or DEFAULT_MODELS[self.engine]
        self._run = _ENGINES[self.engine](cfg, self.model)

    def warmup(self):
        self.transcribe_raw(np.zeros(SR, dtype=np.float32))

    def transcribe_raw(self, audio: np.ndarray) -> str:
        audio = np.asarray(audio, dtype=np.float32)
        # Recording stops abruptly on release, so the model thinks the sentence goes on and ends it with a comma;
        # a bit of silence lets it hear the end of the sentence
        audio = np.concatenate([audio, np.zeros(int(SR * TAIL_SILENCE), dtype=np.float32)])
        return self._run(audio).strip()


def load_audio(path) -> np.ndarray:
    """Decode any audio file to 16 kHz mono float32 with ffmpeg."""
    out = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path),
         "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32)


_PUNCT_RUN = re.compile(r"[，,、；;：:\s]*([。！？!?.])[，,、。！？!?.\s]*$")
_SOFT_END = re.compile(r"[，,、；;：:\s]+$")
_HARD_END = ("。", "！", "？", "!", "?", "…", ".", "”", "」", "）", ")", '"')


@lru_cache(maxsize=None)
def _halfwidth_re(script: str) -> re.Pattern:
    """Half-width punctuation right next to native text (preceded by it, or followed by it after spaces).
    "." is converted only after native text, so config.toml or 3.14 stay intact."""
    return re.compile(
        rf"(?<=[{script}])\s*([,?!:;.])\s*"
        rf"|\s*([,?!:;])\s*(?=[{script}])"
    )


def clean(text: str, cfg: Config) -> str | None:
    """Clean up a transcript; returns None if it looks like a hallucination."""
    if not text:
        return None
    if any(p and p in text for p in cfg.hallucination_phrases):
        return None
    if not any(c.isalpha() for c in text):  # only digits and symbols (like "3,0%1%0%"): invented from noise
        return None
    for wrong, right in cfg.corrections.items():
        text = text.replace(wrong, right)
    lang = cfg.lang
    if lang.fullwidth:                                # , ? ! next to Chinese/Japanese text → full-width
        full = lang.fullwidth
        text = _halfwidth_re(lang.script).sub(lambda m: full[m.group(1) or m.group(2)], text)
    text = _PUNCT_RUN.sub(r"\1", text)               # trailing "，。" → "。"
    text = re.sub(r"([，、。！？])\1+", r"\1", text)  # repeated punctuation
    # End with sentence punctuation. In Chinese/Japanese mode, an English-only phrase (like "OK") is left alone
    if cfg.add_period and (not lang.script or re.search(f"[{lang.script}]", text)):
        text = _SOFT_END.sub("", text)
        if text and not text.endswith(_HARD_END):
            text += lang.period
    return text.strip() or None
