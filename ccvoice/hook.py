"""Claude Code hook script, and the switch behind the /speak and /speak-quit commands. Standard library only; Claude Code runs it directly.

As a hook (stdin is the hook JSON):
  Stop is forwarded to the background ccvoice only if /speak on was used in this session;
  UserPromptSubmit is always forwarded (so ccvoice stops reading). It exits right after; nothing happens if ccvoice isn't running.
  SessionEnd removes this session's flag; on /clear the flag is handed to the SessionStart (new session) that follows.

As a switch:
  python -I hook.py speak <session_id> [on|off|restart]
      No argument toggles; on starts the background process if needed and restarts it if code or settings changed; restart always restarts
  python -I hook.py quit    stop the background ccvoice; each session's flag is kept for next time
"""
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # run with -I, so add our folder for messages.py
import languages  # noqa: E402
import messages  # noqa: E402
from messages import t  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path.home() / ".cache" / "ccvoice"
SOCKET_PATH = STATE_DIR / "speak.sock"
PID_FILE = STATE_DIR / "ccvoice.pid"
VERSION_FILE = STATE_DIR / "ccvoice.version"  # code/settings version the background process started with
CLEAR_CARRY = STATE_DIR / "clear-carry"  # hands the flag to the new session on /clear
STALE_DAYS = 7  # flags unused this many days are removed (left behind by crashed sessions)
LOG_FILE = STATE_DIR / "ccvoice.log"
SESSIONS_DIR = STATE_DIR / "sessions"  # one empty file per session with spoken replies on


def _flag(session_id: str) -> Path:
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_")
    return SESSIONS_DIR / safe


def code_version() -> str:
    """Fingerprint of the code and settings: changes whenever any of the files changes."""
    files = sorted((ROOT / "ccvoice").glob("*.py")) + [
        ROOT / n for n in ("config.toml", "config.local.toml", "pyproject.toml", "uv.lock")]
    h = hashlib.sha1()
    for f in files:
        try:
            h.update(f"{f.name}:{f.stat().st_mtime_ns}\n".encode())
        except OSError:
            pass
    return h.hexdigest()[:12]


def write_ready_files(pid: int):
    """Called when the background process is ready. PID_FILE tells /speak on it is ready, so it's written last."""
    VERSION_FILE.write_text(code_version())
    PID_FILE.write_text(str(pid))


def clear_ready_files(pid: int):
    if PID_FILE.exists() and PID_FILE.read_text().strip() == str(pid):
        PID_FILE.unlink(missing_ok=True)
        VERSION_FILE.unlink(missing_ok=True)


def _pid() -> int | None:
    try:
        return int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return None


def _alive(pid: int | None) -> bool:
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _prune_flags():
    """Remove flags that haven't been used for a long time (each spoken reply refreshes the file's time)."""
    cutoff = time.time() - STALE_DAYS * 86400
    for f in SESSIONS_DIR.glob("*"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def send(data: bytes) -> bool:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            s.connect(str(SOCKET_PATH))
            s.sendall(data)
        return True
    except OSError:
        return False  # ccvoice isn't running


def running() -> bool:
    return send(b"{}")


def hook():
    data = sys.stdin.buffer.read()
    try:
        msg = json.loads(data)
    except ValueError:
        return
    event, sid = msg.get("hook_event_name"), msg.get("session_id") or ""
    if event == "SessionEnd":
        if sid and _flag(sid).exists():
            _flag(sid).unlink(missing_ok=True)
            if msg.get("reason") == "clear":
                CLEAR_CARRY.write_text(str(time.time()))
        return
    if event == "SessionStart":
        # /clear: if the previous session had spoken replies on, keep them on in the new one
        if msg.get("source") == "clear" and sid and CLEAR_CARRY.exists():
            try:
                fresh = time.time() - float(CLEAR_CARRY.read_text()) < 30
            except (OSError, ValueError):
                fresh = False
            CLEAR_CARRY.unlink(missing_ok=True)
            if fresh:
                SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
                _flag(sid).touch()
        return
    if event == "Stop":
        if not sid or not _flag(sid).exists():
            return  # spoken replies are off in this session
        _flag(sid).touch()  # mark as recently used so it isn't pruned as stale
    send(data)


def start_daemon(timeout: float = 60, started: str = "d_started") -> str:
    """Start ccvoice in the background (detached, logging to LOG_FILE) and return once it's ready."""
    if running():
        return t("d_already_running")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _prune_flags()
    PID_FILE.unlink(missing_ok=True)  # left over from an unclean exit
    with open(LOG_FILE, "wb") as log:
        proc = subprocess.Popen(
            [sys.executable, "-u", "-m", "ccvoice"], cwd=ROOT,
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True)  # new session: survives closing the terminal that started it
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return t("d_start_failed", log=LOG_FILE, tail=_log_tail())
        if PID_FILE.exists() and running():
            msg = t(started)
            if t("perm_hint")[:24] in _log_tail():  # the daemon logs perm_hint in the same language
                msg += "\n" + t("d_no_permission")
            return msg
        time.sleep(0.3)
    return t("d_still_starting", log=LOG_FILE)


def _log_tail(n: int = 15) -> str:
    try:
        return "\n".join(LOG_FILE.read_text("utf-8", "replace").splitlines()[-n:])
    except OSError:
        return ""


def speak(session_id: str, action: str = ""):
    lang = messages.language_from_config()
    messages.set_language(lang)
    if not session_id or session_id.startswith("${"):
        print(t("no_session"))
        return
    flag = _flag(session_id)
    action = action.strip().lower()
    on = {"on": True, "off": False, "restart": True}.get(action, not flag.exists())
    if on:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        flag.touch()
        if action == "restart" and running():
            print(restart_daemon("d_restarted"))
        elif running() and _daemon_version() != code_version():
            print(restart_daemon("d_updated"))
        else:
            print(start_daemon())
        print(t("speak_on"))
        if lang in languages.WHISPER_LANGUAGES and not messages.has_translation(lang):
            print(t("translating", name=languages.WHISPER_LANGUAGES[lang].title()))
    else:
        flag.unlink(missing_ok=True)
        send(json.dumps({"hook_event_name": "UserPromptSubmit"}).encode())  # stop what is being read
        print(t("speak_off"))


def _daemon_version() -> str:
    try:
        return VERSION_FILE.read_text().strip()
    except OSError:
        return ""  # older daemons wrote no version; treat as needing a restart


def stop_daemon(timeout: float = 10) -> bool:
    """Stop the background ccvoice and wait until it has exited. Returns whether it was running."""
    pid = _pid()
    if send(json.dumps({"ccvoice": "quit"}).encode()):
        pass
    elif _alive(pid):  # socket unreachable but the process is alive (e.g. stuck)
        os.kill(pid, signal.SIGTERM)
    else:
        return False
    end = time.monotonic() + timeout
    while time.monotonic() < end and (SOCKET_PATH.exists() or _alive(pid)):
        time.sleep(0.1)
    if _alive(pid):  # hung while exiting: don't leave it behind with its menu bar icon
        os.kill(pid, signal.SIGKILL)
        end = time.monotonic() + 2
        while time.monotonic() < end and _alive(pid):
            time.sleep(0.1)
    return True


def restart_daemon(started: str) -> str:
    stop_daemon()
    return start_daemon(started=started)


def quit_daemon():
    messages.set_language(messages.language_from_config())
    print(t("quit_done" if stop_daemon() else "quit_not_running"))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "speak":
        speak(sys.argv[2], " ".join(sys.argv[3:]))
    elif sys.argv[1:] == ["quit"]:
        quit_daemon()
    else:
        hook()
