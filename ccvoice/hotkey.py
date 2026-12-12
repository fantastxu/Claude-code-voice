"""全局快捷键：支持单键（alt_r、f15）和组合键（ctrl+alt+space），hold / toggle 两种模式。"""
from __future__ import annotations

import threading
from typing import Callable

from pynput import keyboard

KEY_NAMES = {k.name for k in keyboard.Key}


def key_id(key) -> str | None:
    """把 pynput 的按键对象转成配置里用的名字。"""
    if isinstance(key, keyboard.Key):
        return key.name
    if isinstance(key, keyboard.KeyCode):
        if key.char and key.char.isprintable() and not key.char.isspace():
            return key.char.lower()
        if key.vk is not None:
            return f"vk:{key.vk}"
    return None


def parse(spec: str) -> frozenset[str]:
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if not parts:
        raise ValueError("hotkey.key 不能为空")
    for p in parts:
        if p in KEY_NAMES or len(p) == 1 or p.startswith("vk:"):
            continue
        raise ValueError(
            f"不认识的按键 {p!r}。可用的特殊键：{', '.join(sorted(KEY_NAMES))}；"
            "也可以运行 --detect-key 查看按键名字"
        )
    return frozenset(parts)


class HotkeyListener:
    """监听全局按键。hold：组合键全部按下时 on_start，任一松开时 on_stop；
    toggle：每次组合键全部按下时交替调用 on_start / on_stop。按住时的自动重复会被忽略。"""

    def __init__(self, spec: str, mode: str,
                 on_start: Callable[[], None], on_stop: Callable[[], None]):
        self.combo = parse(spec)
        self.mode = mode
        self.on_start, self.on_stop = on_start, on_stop
        self.pressed: set[str] = set()
        self._lock = threading.Lock()
        self.combo_down = False
        self.recording = False
        self.listener = keyboard.Listener(on_press=self._press, on_release=self._release)

    def _press(self, key):
        kid = key_id(key)
        with self._lock:
            if kid is None or kid in self.pressed:
                return  # 自动重复
            self.pressed.add(kid)
        if not self.combo_down and self.combo <= self.pressed:
            self.combo_down = True
            if self.mode == "hold" or not self.recording:
                self.recording = True
                self.on_start()
            else:
                self.recording = False
                self.on_stop()

    def _release(self, key):
        kid = key_id(key)
        with self._lock:
            self.pressed.discard(kid)
        if self.combo_down and kid in self.combo:
            self.combo_down = False
            if self.mode == "hold" and self.recording:
                self.recording = False
                self.on_stop()

    def held(self) -> set[str]:
        """当前按住的键（线程安全的拷贝）。"""
        with self._lock:
            return set(self.pressed)

    def start(self):
        self.listener.start()
        self.listener.wait()

    @property
    def trusted(self) -> bool:
        return getattr(self.listener, "IS_TRUSTED", True)


def detect_keys():
    """打印每次按下的按键名字，Ctrl+C 退出。"""
    print("按任意键查看它在配置里的写法（Ctrl+C 退出）：")

    def on_press(key):
        print(f"  {key_id(key)!s:12}  ({key!r})", flush=True)

    with keyboard.Listener(on_press=on_press) as l:
        if not getattr(l, "IS_TRUSTED", True):
            print(PERMISSION_HINT)
        l.join()


PERMISSION_HINT = (
    "⚠️  没有收到监听按键的权限。请到 系统设置 → 隐私与安全性 → 辅助功能"
    "（新版 macOS 叫 Device Control and Data Access）**和** 输入监控（Input Monitoring），"
    "两个列表里都要打开你正在用的终端 App（只开输入监控不够，检查的是辅助功能），"
    "然后完全退出终端（Cmd+Q）再重新打开。"
)
