"""状态提示：开始 / 结束录音时的提示音，和菜单栏图标（空闲、录音中、识别中各一种颜色）。"""
from __future__ import annotations

import threading
from typing import Callable

import AppKit
import objc
from Foundation import NSObject
from PyObjCTools import AppHelper

IDLE, RECORDING, TRANSCRIBING = "idle", "recording", "transcribing"

# 图标（SF Symbols）、颜色（None 表示跟随系统菜单栏的颜色）、菜单里显示的说明
_LOOK = {
    IDLE: ("mic", None, "空闲"),
    RECORDING: ("mic.fill", AppKit.NSColor.systemRedColor, "录音中"),
    TRANSCRIBING: ("mic.fill", AppKit.NSColor.systemOrangeColor, "识别中"),
}


class Sounds:
    """系统提示音（/System/Library/Sounds 里的名字，比如 Tink、Pop）。名字留空就不放。"""

    def __init__(self, start: str, stop: str, volume: float):
        self._start = self._load(start, volume)
        self._stop = self._load(stop, volume)

    @staticmethod
    def _load(name: str, volume: float):
        if not name:
            return None
        s = AppKit.NSSound.soundNamed_(name)
        if s is None:
            print(f"  （找不到提示音 {name!r}，不放了）", flush=True)
            return None
        s.setVolume_(volume)
        return s

    @property
    def has_start(self) -> bool:
        return self._start is not None

    @staticmethod
    def _play(s):
        if s is not None:
            s.stop()  # 上一次还没放完时，play 会直接失败
            s.play()

    def start(self):
        self._play(self._start)

    def stop(self):
        self._play(self._stop)


class _Target(NSObject):
    """菜单项和定时器的回调对象。"""

    def initWithQuit_(self, on_quit):
        self = objc.super(_Target, self).init()
        if self is not None:
            self._on_quit = on_quit
        return self

    def quit_(self, _sender):
        self._on_quit()

    def tick_(self, _timer):
        pass  # 让主线程定期回到 Python，信号（Ctrl+C、kill）才能及时处理


class MenuBar:
    """菜单栏图标。必须在主线程创建和运行；set_state 可以在任何线程调用。"""

    def __init__(self, hint: str, on_quit: Callable[[], None]):
        app = AppKit.NSApplication.sharedApplication()
        app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)  # 不在 Dock 里显示
        self._target = _Target.alloc().initWithQuit_(on_quit)
        self._item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(
            AppKit.NSSquareStatusItemLength)

        menu = AppKit.NSMenu.alloc().init()
        self._status = menu.addItemWithTitle_action_keyEquivalent_("", None, "")
        self._status.setEnabled_(False)
        hint_item = menu.addItemWithTitle_action_keyEquivalent_(hint, None, "")
        hint_item.setEnabled_(False)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        quit_item = menu.addItemWithTitle_action_keyEquivalent_("退出 ccvoice", "quit:", "")
        quit_item.setTarget_(self._target)
        self._item.setMenu_(menu)

        self._lock = threading.Lock()
        self._state = None
        self._apply(IDLE)

    def _apply(self, state: str):
        symbol, color, text = _LOOK[state]
        img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            symbol, f"ccvoice：{text}")
        if color:
            # 菜单栏会把模板图标画成单色，忽略着色；所以有颜色的状态直接画成彩色图标
            conf = AppKit.NSImageSymbolConfiguration.configurationWithPaletteColors_([color()])
            img = img.imageWithSymbolConfiguration_(conf)
            img.setTemplate_(False)
        else:
            img.setTemplate_(True)  # 空闲：跟随系统菜单栏的颜色（深色 / 浅色模式都清楚）
        button = self._item.button()
        button.setImage_(img)
        button.setToolTip_(f"ccvoice：{text}")
        self._status.setTitle_(f"ccvoice：{text}")

    def set_state(self, state: str):
        with self._lock:
            if state == self._state:
                return
            self._state = state
        AppHelper.callAfter(self._apply, state)

    def run(self):
        """进入主线程的事件循环，直到 stop()。"""
        AppKit.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.2, self._target, "tick:", None, True)
        AppKit.NSApp.run()

    def stop(self):
        # 不用 AppHelper.stopEventLoop：它在某些情况下会直接 terminate 整个进程，收尾代码就不执行了
        AppHelper.callAfter(self._stop)

    @staticmethod
    def _stop():
        app = AppKit.NSApp
        app.stop_(None)
        # stop_ 要等下一个事件才生效，补一个空事件把 run() 叫醒
        ev = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            AppKit.NSEventTypeApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0)
        app.postEvent_atStart_(ev, True)
