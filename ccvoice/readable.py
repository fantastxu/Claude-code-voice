"""Turn Claude's Markdown reply into text for reading aloud: drop code, tables, links and Markdown symbols,
read only file names from paths, and cut long replies short."""
from __future__ import annotations

import re

from . import languages
from .languages import Language

_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_INLINE_CODE = re.compile(r"`([^`\n]*)`")
# Paths: /a/b, ~/a, ./a, a/b.py, a/b.py:12. ASCII only, so Chinese like "和/或" isn't taken as a path
_PATH = re.compile(r"(?:~|\.{1,2})?/[A-Za-z0-9_.\-/]+|[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)+(?::\d+)?")
_SLASH_COMMAND = re.compile(r"/[A-Za-z][A-Za-z0-9_\-]*")  # /speak, /speak-quit, /clear: read as they are
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
_SENT_END = re.compile(r"[。！？!?；;]|\.(?=\s|$)")
_CLAUSE_END = re.compile(r"[，,、：:]")


def _basename(path: str) -> str:
    """ccvoice/stt.py:20 → stt.py; directories and paths without a file name are dropped.
    A slash command such as /speak is kept as it is."""
    if _SLASH_COMMAND.fullmatch(path):
        return path
    name = re.sub(r":\d+$", "", path).rstrip("/").rsplit("/", 1)[-1]
    return name if "." in name.strip(".") else ""


def _inline_code(m: re.Match) -> str:
    s = m.group(1).strip()
    if "/" in s and " " not in s:
        return _basename(s)
    # short command and file names are read; long code snippets aren't
    return s if len(s) <= 24 else ""


def _clean_line(s: str) -> str:
    s = re.sub(r"^#{1,6}\s+", "", s)               # headings
    s = re.sub(r"^(?:>\s*)+", "", s)                # quotes
    s = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s)     # list markers
    s = re.sub(r"^\[[ xX]\]\s+", "", s)             # task lists
    s = _LINK.sub(r"\1", s)
    s = _URL.sub("", s)
    s = _INLINE_CODE.sub(_inline_code, s)
    s = _PATH.sub(lambda m: _basename(m.group(0)), s)
    s = re.sub(r"(\*\*|__|~~|\*)", "", s)           # bold, italic, strikethrough
    s = _EMOJI.sub("", s)
    s = re.sub(r"[（(]\s*[）)]", "", s)             # brackets left empty
    s = re.sub(r"\s+([，。！？、；：])", r"\1", s)
    s = re.sub(r"([，、；：])\s*([，。！？、；：])", r"\2", s)  # punctuation runs left after removals
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ，、：")


def to_speech(md: str, max_chars: int = 200, lang: Language | None = None) -> str:
    text = _FENCE.sub("\n", md or "")  # code blocks are not read
    paragraphs: list[str] = []
    cur: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("|"):
            continue
        if not line or re.fullmatch(r"[-*_]{3,}", line):  # blank line or rule → end of paragraph
            if cur:
                paragraphs.append("\n".join(cur))
                cur = []
            continue
        line = _clean_line(line)
        if line:
            cur.append(line)
    if cur:
        paragraphs.append("\n".join(cur))
    return _limit(paragraphs, max_chars, lang or languages.get("zh"))


def _limit(paragraphs: list[str], max_chars: int, lang: Language) -> str:
    """Add whole paragraphs up to max_chars; if the first one is already too long, cut it at the last sentence end."""
    out: list[str] = []
    total = 0
    for p in paragraphs:
        if total + len(p) <= max_chars or max_chars <= 0:
            out.append(p)
            total += len(p)
            continue
        if not out:
            cut = p[:max_chars]
            ends = list(_SENT_END.finditer(cut))
            if ends:
                cut = cut[: ends[-1].end()]
            elif ends := list(_CLAUSE_END.finditer(cut)):  # no sentence end: fall back to a comma
                cut = cut[: ends[-1].start()] + lang.period
            out.append(cut)
        out.append(lang.more_note)
        break
    return "\n".join(out)
