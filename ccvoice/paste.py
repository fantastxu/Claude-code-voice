"""把文字粘贴到当前焦点窗口：写剪贴板 → 模拟 Cmd+V →（可选）回车 → 恢复原剪贴板。"""
from __future__ import annotations

import time
from typing import Callable

import AppKit
from pynput.keyboard import Controller, Key

MODIFIERS = {"alt", "alt_r", "ctrl", "ctrl_r", "cmd", "cmd_r", "shift", "shift_r"}

_kb = Controller()


def _snapshot(pb) -> list[dict[str, bytes]]:
    """保存剪贴板里所有条目的所有类型（文字、图片、文件等）。"""
    saved = []
    for item in pb.pasteboardItems() or []:
        entry = {}
        for t in item.types():
            data = item.dataForType_(t)
            if data is not None:
                entry[str(t)] = data
        if entry:
            saved.append(entry)
    return saved


def _restore(pb, saved: list[dict[str, bytes]]):
    pb.clearContents()
    if not saved:
        return
    items = []
    for entry in saved:
        item = AppKit.NSPasteboardItem.alloc().init()
        for t, data in entry.items():
            item.setData_forType_(data, t)
        items.append(item)
    pb.writeObjects_(items)


def wait_modifiers_released(pressed: Callable[[], set[str]], timeout: float = 2.0):
    """等用户松开所有修饰键，否则 Cmd+V 会变成 Ctrl+Cmd+V 之类的组合。"""
    end = time.monotonic() + timeout
    while pressed() & MODIFIERS and time.monotonic() < end:
        time.sleep(0.02)


def frontmost_app() -> str:
    app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    return str(app.localizedName()) if app else "?"


def paste(text: str, *, auto_enter: bool = False, restore_clipboard: bool = True,
          restore_delay: float = 0.5):
    pb = AppKit.NSPasteboard.generalPasteboard()
    saved = _snapshot(pb) if restore_clipboard else None

    pb.clearContents()
    pb.setString_forType_(text, AppKit.NSPasteboardTypeString)
    our_change = pb.changeCount()

    with _kb.pressed(Key.cmd):
        _kb.tap("v")
    if auto_enter:
        time.sleep(0.15)  # 等目标程序处理完粘贴，否则回车可能落在粘贴内容中间
        _kb.tap(Key.enter)

    if saved is not None:
        time.sleep(restore_delay)  # 目标程序读剪贴板是异步的，太早恢复会粘贴成旧内容
        if pb.changeCount() == our_change:  # 期间用户自己复制了东西就不覆盖
            _restore(pb, saved)
