"""语音识别（mlx-whisper 或 faster-whisper，按配置切换）和识别后的文字清理。"""
from __future__ import annotations

import platform
import re
import subprocess
import sys
from typing import Callable

import numpy as np

from .config import Config

TAIL_SILENCE = 0.4  # 秒
SR = 16000
DEFAULT_MODELS = {
    "mlx": "mlx-community/whisper-large-v3-turbo",
    "faster-whisper": "large-v3-turbo",
}


def resolve_engine(name: str) -> str:
    """auto：苹果芯片的 Mac 用 mlx，其它机器用 faster-whisper。"""
    if name == "auto":
        apple_silicon = sys.platform == "darwin" and platform.machine() == "arm64"
        return "mlx" if apple_silicon else "faster-whisper"
    return name


def _mlx(cfg: Config, model: str) -> Callable[[np.ndarray], str]:
    try:
        import mlx_whisper
    except ImportError as e:
        raise RuntimeError("转写引擎 mlx 只能在苹果芯片的 Mac 上用；"
                           "其它机器请在 config.toml 里把 stt.engine 改成 faster-whisper") from e

    def run(audio: np.ndarray) -> str:
        r = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=model,
            language=cfg.language,               # 固定语言，短句才不会被判错
            initial_prompt=cfg.initial_prompt,
            condition_on_previous_text=False,    # 不让上一段的错误延续
            fp16=True,
            verbose=None,
        )
        return r["text"]
    return run


def _faster_whisper(cfg: Config, model: str) -> Callable[[np.ndarray], str]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError("转写引擎 faster-whisper 还没安装，请先运行：uv sync --extra faster") from e
    m = WhisperModel(model, device="auto", compute_type="auto")  # 没有 NVIDIA 显卡就用 CPU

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
        # 松开按键时录音戛然而止，模型会以为话没说完而在句尾打逗号；补一段静音让它听出句子结束
        audio = np.concatenate([audio, np.zeros(int(SR * TAIL_SILENCE), dtype=np.float32)])
        return self._run(audio).strip()


def load_audio(path) -> np.ndarray:
    """用 ffmpeg 把任意音频文件解码成 16kHz 单声道 float32。"""
    out = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path),
         "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32)


_PUNCT_RUN = re.compile(r"[，,、；;：:\s]*([。！？!?])[，,。！？!?\s]*$")
_SOFT_END = re.compile(r"[，,、；;：:\s]+$")
_HARD_END = ("。", "！", "？", "!", "?", "…", ".", "”", "」", "）", ")")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_WORDISH = re.compile(r"[\u4e00-\u9fffA-Za-z]")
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
    if not _WORDISH.search(text):  # 只有数字和符号（比如 “3,0%1%0%”）：噪声上编出来的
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
