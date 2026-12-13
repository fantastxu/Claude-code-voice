"""Receive messages forwarded by the hooks (local Unix socket), and add/remove the hooks in ~/.claude/settings.json."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import socket
import sys
import threading
from pathlib import Path
from typing import Callable

from .hook import SOCKET_PATH
from .messages import t

HOOK_SCRIPT = Path(__file__).resolve().parent / "hook.py"
SETTINGS = Path.home() / ".claude" / "settings.json"
SKILLS_DIR = Path.home() / ".claude" / "skills"
EVENTS = ("Stop", "UserPromptSubmit", "SessionStart", "SessionEnd")


class AlreadyRunning(RuntimeError):
    pass


def serve(handle: Callable[[dict], None]) -> Callable[[], None]:
    """Listen on the socket in a background thread and call handle(msg) for each hook message. Returns a cleanup function."""
    path = SOCKET_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.connect(str(path))
            raise AlreadyRunning(t("already_running"))
        except (ConnectionRefusedError, FileNotFoundError):
            path.unlink(missing_ok=True)  # left over from an unclean exit
        finally:
            probe.close()

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(path))
    os.chmod(path, 0o600)  # only our user can connect
    srv.listen(8)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return  # closed
            with conn:
                conn.settimeout(2)
                chunks = []
                try:
                    while b := conn.recv(65536):
                        chunks.append(b)
                    msg = json.loads(b"".join(chunks) or b"{}")
                except (OSError, ValueError):
                    continue
            try:
                handle(msg)
            except Exception as e:
                print(t("hook_msg_error", e=e), flush=True)

    threading.Thread(target=loop, daemon=True).start()

    def close():
        srv.close()
        path.unlink(missing_ok=True)
    return close


# ---- install / uninstall hooks ----

def hook_command() -> str:
    return f"{shlex.quote(sys.executable)} -I {shlex.quote(str(HOOK_SCRIPT))}"


def _skills() -> dict[str, str]:
    """SKILL.md contents for the /speak and /speak-quit commands."""
    base = f"{hook_command()}"

    def skill(name: str, desc: str, args: str, hint: str = "") -> str:
        cmd = f"{base} {args}"
        return f"""---
name: {name}
description: {desc}
{f'argument-hint: "{hint}"' + chr(10) if hint else ""}disable-model-invocation: true
allowed-tools: Bash({base} *)
---

!`{cmd}`

Above is the command's output. Tell the user what it says in one or two sentences, in the language they are using, and do nothing else.
"""
    return {
        "speak": skill(
            "speak",
            "Turn spoken replies (ccvoice) on or off for this session. /speak on turns them on (starting the "
            "background process if needed, and restarting it if the code or settings changed), /speak off turns "
            "them off, /speak restart restarts the background process, and no argument toggles.",
            "speak ${CLAUDE_SESSION_ID} $ARGUMENTS", "[on|off|restart]"),
        "speak-quit": skill(
            "speak-quit",
            "Stop the background ccvoice process (dictation and spoken replies both stop; each session's "
            "spoken-reply setting is kept).",
            "quit"),
    }


def _skill_is_ours(name: str) -> bool:
    f = SKILLS_DIR / name / "SKILL.md"
    return f.exists() and str(HOOK_SCRIPT) in f.read_text("utf-8")


def _is_ours(h: dict) -> bool:
    return str(HOOK_SCRIPT) in h.get("command", "")


def _load() -> dict:
    return json.loads(SETTINGS.read_text("utf-8")) if SETTINGS.exists() else {}


def _save(data: dict):
    if SETTINGS.exists():
        shutil.copy2(SETTINGS, SETTINGS.with_suffix(".json.bak"))
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def _strip(hooks: dict):
    """Remove hooks we installed (including from old paths) and keep all others."""
    for ev in EVENTS:
        groups = []
        for g in hooks.get(ev, []):
            kept = [h for h in g.get("hooks", []) if not _is_ours(h)]
            if kept:
                groups.append({**g, "hooks": kept})
        if groups:
            hooks[ev] = groups
        else:
            hooks.pop(ev, None)


def hooks_installed() -> bool:
    try:
        hooks = _load().get("hooks", {})
    except (OSError, ValueError):
        return False
    return all(_skill_is_ours(n) for n in _skills()) and all(
        any(_is_ours(h) for g in hooks.get(ev, []) for h in g.get("hooks", [])) for ev in EVENTS)


def install_hooks():
    data = _load()
    hooks = data.setdefault("hooks", {})
    _strip(hooks)
    for ev in EVENTS:
        hooks.setdefault(ev, []).append(
            {"hooks": [{"type": "command", "command": hook_command(), "timeout": 5}]})
    _save(data)
    for name, text in _skills().items():
        (SKILLS_DIR / name).mkdir(parents=True, exist_ok=True)
        (SKILLS_DIR / name / "SKILL.md").write_text(text, "utf-8")
    print(t("hooks_added", path=SETTINGS, events=" / ".join(EVENTS)))
    print(t("skills_added", path=SKILLS_DIR))
    print(t("install_usage"))


def uninstall_hooks():
    data = _load()
    hooks = data.get("hooks", {})
    _strip(hooks)
    if not hooks:
        data.pop("hooks", None)
    _save(data)
    print(t("hooks_removed", path=SETTINGS))
    for name in _skills():
        if _skill_is_ours(name):
            shutil.rmtree(SKILLS_DIR / name)
            print(t("skill_removed", name=name))
