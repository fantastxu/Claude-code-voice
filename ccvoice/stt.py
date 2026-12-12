"""本地语音识别（mlx-whisper）和识别后的文字清理。"""
from __future__ import annotations

import re

import mlx_whisper
import numpy as np

from .config import Config


TAIL_SILENCE = 0.4  # 秒


class Transcriber:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def warmup(self):
        self.transcribe_raw(np.zeros(16000, dtype=np.float32))

    def transcribe_raw(self, audio: np.ndarray) -> str:
        audio = np.asarray(audio, dtype=np.float32)
        # 松开按键时录音戛然而止，模型会以为话没说完而在句尾打逗号；补一段静音让它听出句子结束
        audio = np.concatenate([audio, np.zeros(int(16000 * TAIL_SILENCE), dtype=np.float32)])
        r = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self.cfg.model,
            language=self.cfg.language,          # 固定语言，短句才不会被判错
            initial_prompt=self.cfg.initial_prompt,
            condition_on_previous_text=False,    # 不让上一段的错误延续
            fp16=True,
            verbose=None,
        )
        return r["text"].strip()


_PUNCT_RUN = re.compile(r"[，,、；;：:\s]*([。！？!?])[，,。！？!?\s]*$")
_SOFT_END = re.compile(r"[，,、；;：:\s]+$")
_HARD_END = ("。", "！", "？", "!", "?", "…", ".", "”", "」", "）", ")")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_FULL = {",": "，", "?": "？", "!": "！", ":": "：", ";": "；", ".": "。"}
# 紧挨着汉字的半角标点（前面是汉字，或后面跳过空格是汉字）；“.” 只在前面是汉字时换，
# 免得把 config.toml、3.14 这类写法改坏
_HALF_PUNCT = re.compile(
    r"(?<=[\u4e00-\u9fff])\s*([,?!:;.])\s*"
    r"|\s*([,?!:;])\s*(?=[\u4e00-\u9fff])"
)


def _to_fullwidth(text: str) -> str:
    return _HALF_PUNCT.sub(lambda m: _FULL[m.group(1) or m.group(2)], text)


def clean(text: str, cfg: Config) -> str | None:
    """清理识别结果；判定为幻觉时返回 None。"""
    if not text:
        return None
    if any(p and p in text for p in cfg.hallucination_phrases):
        return None
    for wrong, right in cfg.corrections.items():
        text = text.replace(wrong, right)
    text = _to_fullwidth(text)                       # 中文旁边的 , ? ! 换成全角
    text = _PUNCT_RUN.sub(r"\1", text)              # 句尾 “，。” → “。”
    text = re.sub(r"([，。！？、])\1+", r"\1", text)  # 重复标点
    if cfg.add_period and _CJK.search(text):        # 中文句子保证以句末标点结尾
        text = _SOFT_END.sub("", text)
        if text and not text.endswith(_HARD_END):
            text += "。"
    return text.strip() or None
