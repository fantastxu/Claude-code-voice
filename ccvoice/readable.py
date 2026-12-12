"""把 Claude 的 Markdown 回复清洗成适合朗读的文字：去掉代码、表格、链接和 Markdown 符号，路径只读文件名，太长就截断。"""
from __future__ import annotations

import re

_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_INLINE_CODE = re.compile(r"`([^`\n]*)`")
# 路径：/a/b、~/a、./a、a/b.py、a/b.py:12。只认 ASCII，免得把“和/或”这类中文当成路径
_PATH = re.compile(r"(?:~|\.{1,2})?/[A-Za-z0-9_.\-/]+|[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)+(?::\d+)?")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
_SENT_END = re.compile(r"[。！？!?；;]")
_CLAUSE_END = re.compile(r"[，,、：:]")
MORE_NOTE = "后面的内容请看屏幕。"


def _basename(path: str) -> str:
    """ccvoice/stt.py:20 → stt.py；目录或看不出文件名的路径不读。"""
    name = re.sub(r":\d+$", "", path).rstrip("/").rsplit("/", 1)[-1]
    return name if "." in name.strip(".") else ""


def _inline_code(m: re.Match) -> str:
    s = m.group(1).strip()
    if "/" in s and " " not in s:
        return _basename(s)
    # 短的命令名、文件名照读；长的代码片段不读
    return s if len(s) <= 24 else ""


def _clean_line(s: str) -> str:
    s = re.sub(r"^#{1,6}\s+", "", s)               # 标题
    s = re.sub(r"^(?:>\s*)+", "", s)                # 引用
    s = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s)     # 列表符号
    s = re.sub(r"^\[[ xX]\]\s+", "", s)             # 任务列表
    s = _LINK.sub(r"\1", s)
    s = _URL.sub("", s)
    s = _INLINE_CODE.sub(_inline_code, s)
    s = _PATH.sub(lambda m: _basename(m.group(0)), s)
    s = re.sub(r"(\*\*|__|~~|\*)", "", s)           # 粗体、斜体、删除线
    s = _EMOJI.sub("", s)
    s = re.sub(r"[（(]\s*[）)]", "", s)             # 内容被删光的括号
    s = re.sub(r"\s+([，。！？、；：])", r"\1", s)
    s = re.sub(r"([，、；：])\s*([，。！？、；：])", r"\2", s)  # 删掉内容后留下的连续标点
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ，、：")


def to_speech(md: str, max_chars: int = 200) -> str:
    text = _FENCE.sub("\n", md or "")  # 代码块和表格不读
    paragraphs: list[str] = []
    cur: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("|"):
            continue
        if not line or re.fullmatch(r"[-*_]{3,}", line):  # 空行、分隔线 → 段落结束
            if cur:
                paragraphs.append("\n".join(cur))
                cur = []
            continue
        line = _clean_line(line)
        if line:
            cur.append(line)
    if cur:
        paragraphs.append("\n".join(cur))
    return _limit(paragraphs, max_chars)


def _limit(paragraphs: list[str], max_chars: int) -> str:
    """按段落累加到 max_chars 为止；第一段就超长时，在最后一个句末标点处截断。"""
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
            elif ends := list(_CLAUSE_END.finditer(cut)):  # 没有句号就退到逗号处
                cut = cut[: ends[-1].start()] + "。"
            out.append(cut)
        out.append(MORE_NOTE)
        break
    return "\n".join(out)
