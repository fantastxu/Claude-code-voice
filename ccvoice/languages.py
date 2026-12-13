"""Per-language settings: recognition prompt, voice, hallucination filters, punctuation rules, cut-off note.

Every language except English is designed for "native language with English tech terms mixed in":
the prompt contains English words so Whisper keeps their English spelling.
Empty settings in config.toml fall back to these defaults; filled-in ones win.
To add a language, add an entry to LANGUAGES.
"""
from __future__ import annotations

from dataclasses import dataclass, field

_HAN = "\u3400-\u4dbf\u4e00-\u9fff"   # CJK ideographs
_KANA = "\u3040-\u30ff\u31f0-\u31ff"  # hiragana and katakana


@dataclass(frozen=True)
class Language:
    code: str                  # Whisper language code
    name: str
    initial_prompt: str        # tells the model to expect English terms
    voice: str                 # default edge-tts voice
    more_note: str             # read when a long reply is cut off
    period: str = "."          # period added at the end of a sentence
    max_chars: int = 500       # default maximum characters to read
    rate: str = "+0%"
    pitch: str = "+0Hz"
    # Character ranges of the script (to detect native text and convert nearby punctuation to full-width);
    # empty means no full-width conversion
    script: str = ""
    fullwidth: dict[str, str] = field(default_factory=dict)
    hallucinations: tuple[str, ...] = ()  # phrases Whisper invents on silence or noise


LANGUAGES: dict[str, Language] = {
    "zh": Language(
        code="zh", name="中文",
        initial_prompt="以下是普通话的技术对话，可能夹杂 English 单词，比如 commit、deploy、function。",
        voice="zh-CN-XiaoyiNeural", rate="+10%", pitch="+20Hz",
        more_note="后面的内容请看屏幕。", period="。", max_chars=200,
        script=_HAN,
        fullwidth={",": "，", "?": "？", "!": "！", ":": "：", ";": "；", ".": "。"},
        hallucinations=("请不吝点赞", "点赞订阅", "谢谢观看", "感谢观看", "字幕由", "明镜与点点"),
    ),
    "ja": Language(
        code="ja", name="日本語",
        initial_prompt="以下は日本語の技術的な会話です。commit、push、deploy、function などの English の単語が混ざります。",
        voice="ja-JP-NanamiNeural",
        more_note="続きは画面でご確認ください。", period="。", max_chars=250,
        script=_HAN + _KANA,
        fullwidth={",": "、", "?": "？", "!": "！", ":": "：", ";": "；", ".": "。"},
        hallucinations=("ご視聴ありがとうございました", "チャンネル登録", "最後までご視聴"),
    ),
    "es": Language(
        code="es", name="Español",
        initial_prompt="Conversación técnica en español, con palabras en inglés como commit, push, deploy, bug y function.",
        voice="es-MX-DaliaNeural",
        more_note="El resto está en la pantalla.",
        hallucinations=("Amara.org", "Subtítulos realizados por", "Subtítulos por", "Gracias por ver", "Suscríbete"),
    ),
    "en": Language(
        code="en", name="English",
        initial_prompt="A technical conversation about software, with words like commit, push, deploy and function.",
        voice="en-US-AvaNeural",
        more_note="The rest is on screen.",
        hallucinations=("Thanks for watching", "Thank you for watching", "Subtitles by", "Please subscribe", "Amara.org"),
    ),
}


def get(code: str) -> Language:
    try:
        return LANGUAGES[code]
    except KeyError:
        raise ValueError(f"language must be one of {' / '.join(LANGUAGES)}, got {code!r}") from None
