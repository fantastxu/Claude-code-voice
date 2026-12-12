"""Claude Code 的 hook 脚本，也是 /speak、/speak-quit 命令背后的开关。只用标准库，由 Claude Code 直接执行。

作为 hook（stdin 是 hook 的 JSON）：
  Stop 只在本会话用 /speak on 打开过朗读时，才转给后台的 ccvoice；
  UserPromptSubmit 总是转发（让 ccvoice 停止朗读）。转发完立刻退出，ccvoice 没在运行时什么都不做。

作为开关：
  python -I hook.py speak <session_id> [on|off]   不写 on/off 就是切换；on 时后台没在运行就先启动
  python -I hook.py quit                          关掉后台 ccvoice，并关闭所有会话的朗读
"""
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
LOG_FILE = STATE_DIR / "ccvoice.log"
SESSIONS_DIR = STATE_DIR / "sessions"  # 每个打开了朗读的会话一个空文件
NO_PERMISSION = "没有收到监听按键的权限"  # 和 hotkey.PERMISSION_HINT 开头一致


def _flag(session_id: str) -> Path:
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_")
    return SESSIONS_DIR / safe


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
    if msg.get("hook_event_name") == "Stop":
        sid = msg.get("session_id") or ""
        if not sid or not _flag(sid).exists():
            return  # 本会话没打开朗读
    send(data)


def start_daemon(timeout: float = 60) -> str:
    """在后台启动 ccvoice（脱离终端，日志写到 LOG_FILE），等到它就绪再返回。"""
    if running():
        return "ccvoice 已在后台运行。"
    STATE_DIR.mkdir(parents=True, exist_ok=True)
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
    on = {"on": True, "off": False}.get(action.strip().lower(), not flag.exists())
    if on:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        flag.touch()
        print(start_daemon())
        print("本会话已开启朗读。")
    else:
        flag.unlink(missing_ok=True)
        send(json.dumps({"hook_event_name": "UserPromptSubmit"}).encode())  # 停掉正在读的
        print("本会话已关闭朗读（快捷键说话仍可用，/speak-quit 可关掉后台程序）。")


def quit_daemon():
    for f in SESSIONS_DIR.glob("*"):
        f.unlink(missing_ok=True)
    if send(json.dumps({"ccvoice": "quit"}).encode()):
        end = time.monotonic() + 5
        while SOCKET_PATH.exists() and time.monotonic() < end:
            time.sleep(0.1)
        print("已关掉后台 ccvoice，所有会话的朗读也已关闭。")
        return
    try:  # socket 不通但进程还在（比如卡住了）
        os.kill(int(PID_FILE.read_text().strip()), signal.SIGTERM)
        print("已关掉后台 ccvoice，所有会话的朗读也已关闭。")
    except (OSError, ValueError):
        print("ccvoice 没在后台运行。")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "speak":
        speak(sys.argv[2], " ".join(sys.argv[3:]))
    elif sys.argv[1:] == ["quit"]:
        quit_daemon()
    else:
        hook()
