"""Per-language settings: recognition prompt, voice, hallucination filters, punctuation rules, cut-off note.

Every language except English is designed for "native language with English tech terms mixed in":
the prompt contains English words so Whisper keeps their English spelling.
Empty settings in config.toml fall back to these defaults; filled-in ones win.
Any other language Whisper supports works too: see generic() and translate.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field

try:
    from . import messages
except ImportError:  # imported by hook.py as a top-level module
    import messages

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


# Every language Whisper can transcribe (code → English name). Languages without an entry in LANGUAGES get a
# generic profile; translate.py fills in the language-specific text with Claude the first time it's used.
WHISPER_LANGUAGES = {
    "en": "english", "zh": "chinese", "de": "german", "es": "spanish", "ru": "russian", "ko": "korean", "fr":
    "french", "ja": "japanese", "pt": "portuguese", "tr": "turkish", "pl": "polish", "ca": "catalan", "nl":
    "dutch", "ar": "arabic", "sv": "swedish", "it": "italian", "id": "indonesian", "hi": "hindi", "fi":
    "finnish", "vi": "vietnamese", "he": "hebrew", "uk": "ukrainian", "el": "greek", "ms": "malay", "cs":
    "czech", "ro": "romanian", "da": "danish", "hu": "hungarian", "ta": "tamil", "no": "norwegian", "th":
    "thai", "ur": "urdu", "hr": "croatian", "bg": "bulgarian", "lt": "lithuanian", "la": "latin", "mi":
    "maori", "ml": "malayalam", "cy": "welsh", "sk": "slovak", "te": "telugu", "fa": "persian", "lv":
    "latvian", "bn": "bengali", "sr": "serbian", "az": "azerbaijani", "sl": "slovenian", "kn": "kannada",
    "et": "estonian", "mk": "macedonian", "br": "breton", "eu": "basque", "is": "icelandic", "hy": "armenian",
    "ne": "nepali", "mn": "mongolian", "bs": "bosnian", "kk": "kazakh", "sq": "albanian", "sw": "swahili",
    "gl": "galician", "mr": "marathi", "pa": "punjabi", "si": "sinhala", "km": "khmer", "sn": "shona", "yo":
    "yoruba", "so": "somali", "af": "afrikaans", "oc": "occitan", "ka": "georgian", "be": "belarusian", "tg":
    "tajik", "sd": "sindhi", "gu": "gujarati", "am": "amharic", "yi": "yiddish", "lo": "lao", "uz": "uzbek",
    "fo": "faroese", "ht": "haitian creole", "ps": "pashto", "tk": "turkmen", "nn": "nynorsk", "mt":
    "maltese", "sa": "sanskrit", "lb": "luxembourgish", "my": "myanmar", "bo": "tibetan", "tl": "tagalog",
    "mg": "malagasy", "as": "assamese", "tt": "tatar", "haw": "hawaiian", "ln": "lingala", "ha": "hausa",
    "ba": "bashkir", "jw": "javanese", "su": "sundanese", "yue": "cantonese",
}


# Until a native voice is picked, a multilingual voice can still read most languages
FALLBACK_VOICE = "en-US-AvaMultilingualNeural"


def generic(code: str) -> Language:
    """Profile for a language without a hand-written entry. The language-specific parts come from the
    cache that translate.py writes; before that exists, English text and a multilingual voice are used."""
    c = messages.load_cache(code)
    return Language(
        code=code, name=c.get("name") or WHISPER_LANGUAGES[code].title(),
        initial_prompt=c.get("initial_prompt") or "commit, push, deploy, function, GitHub.",
        voice=c.get("voice") or FALLBACK_VOICE,
        more_note=c.get("more_note") or LANGUAGES["en"].more_note,
        period=c.get("period") or ".",
        hallucinations=LANGUAGES["en"].hallucinations,
    )


def get(code: str) -> Language:
    if code in LANGUAGES:
        return LANGUAGES[code]
    if code in WHISPER_LANGUAGES:
        return generic(code)
    raise ValueError(f"language {code!r} isn't supported by Whisper. Use a code such as en, zh, ja, es, fr, de, ko.")
