"""本地语音识别（mlx-whisper）和识别后的文字清理。"""
from __future__ import annotations

import re

import mlx_whisper
import numpy as np

from .config import Config


class Transcriber:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def warmup(self):
        self.transcribe_raw(np.zeros(16000, dtype=np.float32))

    def transcribe_raw(self, audio: np.ndarray) -> str:
        r = mlx_whisper.transcribe(
            np.asarray(audio, dtype=np.float32),
            path_or_hf_repo=self.cfg.model,
            language=self.cfg.language,          # 固定语言，短句才不会被判错
            initial_prompt=self.cfg.initial_prompt,
            condition_on_previous_text=False,    # 不让上一段的错误延续
            fp16=True,
            verbose=None,
        )
        return r["text"].strip()


_PUNCT_RUN = re.compile(r"[，,、；;：:\s]*([。！？!?])[，,。！？!?\s]*$")


def clean(text: str, cfg: Config) -> str | None:
    """清理识别结果；判定为幻觉时返回 None。"""
    if not text:
        return None
    if any(p and p in text for p in cfg.hallucination_phrases):
        return None
    for wrong, right in cfg.corrections.items():
        text = text.replace(wrong, right)
    text = _PUNCT_RUN.sub(r"\1", text)              # 句尾 “，。” → “。”
    text = re.sub(r"([，。！？、])\1+", r"\1", text)  # 重复标点
    return text.strip() or None
