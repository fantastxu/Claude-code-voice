"""接收 hook 转来的消息（本地 Unix socket），以及把 hook 装进 / 移出 ~/.claude/settings.json。"""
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

HOOK_SCRIPT = Path(__file__).resolve().parent / "hook.py"
SETTINGS = Path.home() / ".claude" / "settings.json"
SKILLS_DIR = Path.home() / ".claude" / "skills"
EVENTS = ("Stop", "UserPromptSubmit", "SessionStart", "SessionEnd")


class AlreadyRunning(RuntimeError):
    pass


def serve(handle: Callable[[dict], None]) -> Callable[[], None]:
    """在后台线程监听 socket，每收到一条 hook 消息就调用 handle(msg)。返回清理函数。"""
    path = SOCKET_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.connect(str(path))
            raise AlreadyRunning("已经有一个 ccvoice 在运行，朗读消息会发给它")
        except (ConnectionRefusedError, FileNotFoundError):
            path.unlink(missing_ok=True)  # 上次没退干净留下的
        finally:
            probe.close()

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(path))
    os.chmod(path, 0o600)  # 只有自己能连
    srv.listen(8)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return  # 已关闭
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
                print(f"  （处理 hook 消息出错：{e}）", flush=True)

    threading.Thread(target=loop, daemon=True).start()

    def close():
        srv.close()
        path.unlink(missing_ok=True)
    return close


# ---- 安装 / 卸载 hook ----

def hook_command() -> str:
    return f"{shlex.quote(sys.executable)} -I {shlex.quote(str(HOOK_SCRIPT))}"


def _skills() -> dict[str, str]:
    """/speak 和 /speak-quit 两个命令的 SKILL.md 内容。"""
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

上面是执行结果。用一两句话把它告诉用户，不要做其它事情。
"""
    return {
        "speak": skill(
            "speak",
            "开关本会话的语音朗读（ccvoice）。/speak on 开启（后台没运行会先启动，代码或配置改过会自动重启），"
            "/speak off 关闭，/speak restart 重启后台程序，不带参数就是切换。",
            "speak ${CLAUDE_SESSION_ID} $ARGUMENTS", "[on|off|restart]"),
        "speak-quit": skill(
            "speak-quit",
            "关掉后台的 ccvoice 语音程序（快捷键说话和朗读都停止；各会话的朗读开关保留）。",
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
    """去掉我们装过的 hook（包括旧路径的），保留其它 hook。"""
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
    print(f"已在 {SETTINGS} 加入 {' / '.join(EVENTS)} hook（原文件备份为 settings.json.bak）。")
    print(f"已加入 /speak、/speak-quit 命令：{SKILLS_DIR}")
    print("平时什么都不运行：在 Claude Code 里输入 /speak on 才在后台启动 ccvoice 并开启本会话朗读；")
    print("/speak off 关闭本会话朗读；/speak restart 重启后台程序；/speak-quit 关掉后台程序。")
    print("已经打开的 Claude Code 会话需要重启才会生效。")


def uninstall_hooks():
    data = _load()
    hooks = data.get("hooks", {})
    _strip(hooks)
    if not hooks:
        data.pop("hooks", None)
    _save(data)
    print(f"已从 {SETTINGS} 移除 ccvoice 的 hook，其它 hook 保持不变。")
    for name in _skills():
        if _skill_is_ours(name):
            shutil.rmtree(SKILLS_DIR / name)
            print(f"已删除 /{name} 命令")
