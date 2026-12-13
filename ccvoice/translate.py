"""One-time translation for languages without hand-written text, using the user's own Claude Code.

The first time ccvoice starts with such a language, this runs `claude -p` once in the background to translate
the program messages and the few language-specific texts (recognition prompt, cut-off note, sentence-ending
punctuation), and picks a native edge-tts voice. Everything is cached in ~/.cache/ccvoice/lang/<code>.json.
Any entry that comes back broken is dropped, so it falls back to English; if Claude isn't available at all,
everything stays in English and ccvoice works as usual.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import string
import subprocess
import tempfile

from . import messages
from .languages import WHISPER_LANGUAGES

TIMEOUT = 300  # seconds

_PROMPT = """Translate the user-facing messages of a small command-line voice tool into {name} (language code "{code}").

Rules:
- Return only a JSON object of the form {{"messages": {{...}}, "name": "...", "more_note": "...",
  "initial_prompt": "...", "period": "..."}}, where "messages" has exactly the same keys as the input. No other text, no code fences.
- Keep every placeholder in curly braces exactly as written, e.g. {{key}}, {{info}}, {{e}}, {{dur:.1f}}.
- Keep these unchanged: ccvoice, Claude Code, commands such as /speak on and uv run ..., file names,
  setting names such as tts.enabled, key names, and "Ctrl+C", "Cmd+Q", "Enter".
- For macOS settings (System Settings, Privacy & Security, Accessibility, Input Monitoring, Microphone),
  use the names macOS shows in {name}.
- Keep the tone short and plain, like the English.

Extra keys:
- "name": the name of the language, written in {name} (e.g. "français" for French).
- "more_note": a short sentence read aloud after a long reply is cut off, meaning "The rest is on screen."
- "initial_prompt": one sentence in {name} saying that this is a technical conversation in {name} with English
  words mixed in, such as commit, push, deploy, function and GitHub. Keep those English words in English.
- "period": the punctuation mark that ends a sentence in {name}, e.g. "." or "。" or "।".

Input:
{payload}
"""


def find_claude() -> str | None:
    found = shutil.which("claude")
    if found:
        return found
    for p in ("~/.local/bin/claude", "~/.claude/local/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude"):
        p = os.path.expanduser(p)
        if os.access(p, os.X_OK):
            return p
    return None


def _fields(s: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(s) if f is not None}


def _ask_claude(prompt: str) -> str:
    claude = find_claude()
    if not claude:
        raise RuntimeError("the claude command wasn't found")
    with tempfile.TemporaryDirectory() as tmp:  # empty folder: no project CLAUDE.md or settings
        r = subprocess.run(
            [claude, "-p", "--model", "sonnet", "--tools", "", "--strict-mcp-config",
             "--no-session-persistence", "--setting-sources", ""],
            input=prompt, capture_output=True, text=True, timeout=TIMEOUT, cwd=tmp)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or f"claude exited with {r.returncode}")
    return r.stdout


def _parse(out: str) -> dict:
    m = re.search(r"\{.*\}", out, re.S)
    if not m:
        raise RuntimeError("Claude didn't return JSON")
    data = json.loads(m.group(0))
    if not isinstance(data, dict):
        raise RuntimeError("Claude didn't return a JSON object")
    return data


def _validate(data: dict) -> dict:
    """Keep only translations whose placeholders match the English text."""
    good = {}
    for key, texts in messages.M.items():
        tr = data.get(key)
        if isinstance(tr, str) and tr.strip():
            try:
                if _fields(tr) == _fields(texts["en"]):
                    good[key] = tr
            except ValueError:  # unbalanced braces
                pass
    return good


async def _voices(code: str) -> list[dict]:
    import edge_tts
    return [v for v in await edge_tts.list_voices() if v["Locale"].lower().startswith(code + "-")]


def pick_voice(code: str) -> str:
    """A native edge-tts voice: prefer the main locale (fr-FR, de-DE, ...), else the locale with the most
    voices; then non-multilingual, female, alphabetical."""
    voices = asyncio.run(_voices(code))
    if not voices:
        return ""
    count: dict[str, int] = {}
    for v in voices:
        count[v["Locale"]] = count.get(v["Locale"], 0) + 1
    main = f"{code}-{code}".lower()
    voices.sort(key=lambda v: (v["Locale"].lower() != main, -count[v["Locale"]],
                               "Multilingual" in v["ShortName"], v.get("Gender") != "Female", v["ShortName"]))
    return voices[0]["ShortName"]


def _save(code: str, cache: dict):
    messages.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = messages.cache_path(code).with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(messages.cache_path(code))


def translate(code: str) -> dict:
    """Pick a voice and translate everything for this language, save the cache and return it.
    The voice doesn't need Claude, so it's saved first; if the translation then fails, this raises and the
    cache has no "source", so the translation is retried at the next start."""
    cache = messages.load_cache(code)
    cache.pop("source", None)
    try:
        cache["voice"] = pick_voice(code) or cache.get("voice", "")
        _save(code, cache)
    except Exception:  # offline: keep the multilingual fallback voice
        pass
    name = WHISPER_LANGUAGES[code].title()
    payload = json.dumps({"messages": {k: v["en"] for k, v in messages.M.items()}}, ensure_ascii=False, indent=1)
    data = _parse(_ask_claude(_PROMPT.format(name=name, code=code, payload=payload)))
    msgs = data.get("messages") if isinstance(data.get("messages"), dict) else data
    cache["messages"] = _validate(msgs)
    for key in ("name", "more_note", "initial_prompt"):
        if isinstance(data.get(key), str) and data[key].strip():
            cache[key] = data[key].strip()
    period = data.get("period")
    if isinstance(period, str) and 0 < len(period.strip()) <= 2:
        cache["period"] = period.strip()
    cache["source"] = messages.source_hash()
    _save(code, cache)
    return cache
