"""Claude Code 的 hook 脚本，也是 /speak、/speak-quit 命令背后的开关。只用标准库，由 Claude Code 直接执行。

作为 hook（stdin 是 hook 的 JSON）：
  Stop 只在本会话用 /speak on 打开过朗读时，才转给后台的 ccvoice；
  UserPromptSubmit 总是转发（让 ccvoice 停止朗读）。转发完立刻退出，ccvoice 没在运行时什么都不做。
  SessionEnd 删掉本会话的朗读开关；如果是 /clear，开关交给紧接着的 SessionStart（新会话）接着用。

作为开关：
  python -I hook.py speak <session_id> [on|off|restart]
      不写就是切换；on 时后台没在运行就先启动，代码或配置改过就重启；restart 总是重启
  python -I hook.py quit    关掉后台 ccvoice；各会话的朗读开关保留，下次启动后照旧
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

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path.home() / ".cache" / "ccvoice"
SOCKET_PATH = STATE_DIR / "speak.sock"
PID_FILE = STATE_DIR / "ccvoice.pid"
VERSION_FILE = STATE_DIR / "ccvoice.version"  # 后台程序启动时的代码和配置版本
CLEAR_CARRY = STATE_DIR / "clear-carry"  # /clear 时把朗读开关交给新会话
STALE_DAYS = 7  # 朗读开关这么多天没用过就清掉（会话异常退出时留下的）
LOG_FILE = STATE_DIR / "ccvoice.log"
SESSIONS_DIR = STATE_DIR / "sessions"  # 每个打开了朗读的会话一个空文件
NO_PERMISSION = "没有收到监听按键的权限"  # 和 hotkey.PERMISSION_HINT 开头一致


def _flag(session_id: str) -> Path:
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_")
    return SESSIONS_DIR / safe


def code_version() -> str:
    """代码和配置的指纹：任何一个文件改过，结果就不一样。"""
    files = sorted((ROOT / "ccvoice").glob("*.py")) + [
        ROOT / n for n in ("config.toml", "pyproject.toml", "uv.lock")]
    h = hashlib.sha1()
    for f in files:
        try:
            h.update(f"{f.name}:{f.stat().st_mtime_ns}\n".encode())
        except OSError:
            pass
    return h.hexdigest()[:12]


def write_ready_files(pid: int):
    """后台程序就绪时调用。PID_FILE 是 /speak on 判断“已就绪”的标志，所以最后写。"""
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
    """清掉很久没用过的朗读开关（每次朗读都会刷新开关文件的时间）。"""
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
        return False  # ccvoice 没在运行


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
        # /clear：上一个会话开着朗读的话，新会话接着开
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
            return  # 本会话没打开朗读
        _flag(sid).touch()  # 记下最近用过，免得被当成过期开关清掉
    send(data)


def start_daemon(timeout: float = 60) -> str:
    """在后台启动 ccvoice（脱离终端，日志写到 LOG_FILE），等到它就绪再返回。"""
    if running():
        return "ccvoice 已在后台运行。"
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _prune_flags()
    PID_FILE.unlink(missing_ok=True)  # 上次没退干净留下的
    with open(LOG_FILE, "wb") as log:
        proc = subprocess.Popen(
            [sys.executable, "-u", "-m", "ccvoice"], cwd=ROOT,
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True)  # 新会话：关掉启动它的终端也不受影响
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return f"ccvoice 启动失败，日志：{LOG_FILE}\n{_log_tail()}"
        if PID_FILE.exists() and running():
            msg = "已在后台启动 ccvoice，按住快捷键就能说话。"
            if NO_PERMISSION in _log_tail():
                msg += ("\n但它没有监听按键的权限：请在 系统设置 → 隐私与安全性 → 辅助功能"
                        "（新版叫 Device Control and Data Access）和 输入监控 里打开"
                        "运行 Claude Code 的终端 App，Cmd+Q 重开终端后再试。")
            return msg
        time.sleep(0.3)
    return f"ccvoice 还在启动（第一次运行要下载模型），稍后再试。日志：{LOG_FILE}"


def _log_tail(n: int = 15) -> str:
    try:
        return "\n".join(LOG_FILE.read_text("utf-8", "replace").splitlines()[-n:])
    except OSError:
        return ""


def speak(session_id: str, action: str = ""):
    if not session_id or session_id.startswith("${"):
        print("拿不到当前会话的 ID，无法切换朗读。")
        return
    flag = _flag(session_id)
    action = action.strip().lower()
    on = {"on": True, "off": False, "restart": True}.get(action, not flag.exists())
    if on:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        flag.touch()
        if action == "restart" and running():
            print(restart_daemon("已重启 ccvoice"))
        elif running() and _daemon_version() != code_version():
            print(restart_daemon("代码或配置有更新，已重启 ccvoice"))
        else:
            print(start_daemon())
        print("本会话已开启朗读。")
    else:
        flag.unlink(missing_ok=True)
        send(json.dumps({"hook_event_name": "UserPromptSubmit"}).encode())  # 停掉正在读的
        print("本会话已关闭朗读（快捷键说话仍可用，/speak-quit 可关掉后台程序）。")


def _daemon_version() -> str:
    try:
        return VERSION_FILE.read_text().strip()
    except OSError:
        return ""  # 旧版本的后台程序没写版本，也当作需要重启


def stop_daemon(timeout: float = 10) -> bool:
    """关掉后台 ccvoice 并等它真正退出。返回原来是否在运行。"""
    pid = _pid()
    if send(json.dumps({"ccvoice": "quit"}).encode()):
        pass
    elif _alive(pid):  # socket 不通但进程还在（比如卡住了）
        os.kill(pid, signal.SIGTERM)
    else:
        return False
    end = time.monotonic() + timeout
    while time.monotonic() < end and (SOCKET_PATH.exists() or _alive(pid)):
        time.sleep(0.1)
    return True


def restart_daemon(what: str) -> str:
    stop_daemon()
    msg = start_daemon()
    return msg.replace("已在后台启动 ccvoice", what, 1)


def quit_daemon():
    if stop_daemon():
        print("已关掉后台 ccvoice。各会话的朗读开关都保留着，下次 /speak on 启动后照旧朗读。")
    else:
        print("ccvoice 没在后台运行。")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "speak":
        speak(sys.argv[2], " ".join(sys.argv[3:]))
    elif sys.argv[1:] == ["quit"]:
        quit_daemon()
    else:
        hook()
