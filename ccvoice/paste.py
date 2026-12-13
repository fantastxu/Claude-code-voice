"""Paste text into the focused window: set the clipboard → simulate Cmd+V → (optionally) Enter → restore the clipboard."""
from __future__ import annotations

import time
from typing import Callable

import AppKit
from pynput.keyboard import Controller, Key

MODIFIERS = {"alt", "alt_r", "ctrl", "ctrl_r", "cmd", "cmd_r", "shift", "shift_r"}

_kb = Controller()


def _snapshot(pb) -> list[dict[str, bytes]]:
    """Save every type of every clipboard item (text, images, files, ...)."""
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
    """Wait until all modifier keys are released, or Cmd+V would become something like Ctrl+Cmd+V."""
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
        time.sleep(0.15)  # let the target app finish pasting, or Enter may land in the middle
        _kb.tap(Key.enter)

    if saved is not None:
        time.sleep(restore_delay)  # apps read the clipboard asynchronously; restoring too early pastes the old contents
        if pb.changeCount() == our_change:  # don't overwrite something the user copied meanwhile
            _restore(pb, saved)
