"""Status feedback: sounds at the start/end of recording, and a menu bar icon (a color each for idle, recording, transcribing)."""
from __future__ import annotations

import threading
from typing import Callable

import AppKit
import objc
from Foundation import NSObject
from PyObjCTools import AppHelper

from .messages import t

IDLE, RECORDING, TRANSCRIBING = "idle", "recording", "transcribing"

# icon (SF Symbols), color (None follows the menu bar's color), message key for the menu text
_LOOK = {
    IDLE: ("mic", None, "state_idle"),
    RECORDING: ("mic.fill", AppKit.NSColor.systemRedColor, "state_recording"),
    TRANSCRIBING: ("mic.fill", AppKit.NSColor.systemOrangeColor, "state_transcribing"),
}


class Sounds:
    """System sounds (names from /System/Library/Sounds, e.g. Tink, Pop). An empty name plays nothing."""

    def __init__(self, start: str, stop: str, volume: float):
        self._start = self._load(start, volume)
        self._stop = self._load(stop, volume)

    @staticmethod
    def _load(name: str, volume: float):
        if not name:
            return None
        s = AppKit.NSSound.soundNamed_(name)
        if s is None:
            print(t("sound_missing", name=name), flush=True)
            return None
        s.setVolume_(volume)
        return s

    @property
    def has_start(self) -> bool:
        return self._start is not None

    @staticmethod
    def _play(s):
        if s is not None:
            s.stop()  # play fails if the previous one is still playing
            s.play()

    def start(self):
        self._play(self._start)

    def stop(self):
        self._play(self._stop)


class _Target(NSObject):
    """Target object for the menu item and timer callbacks."""

    def initWithQuit_(self, on_quit):
        self = objc.super(_Target, self).init()
        if self is not None:
            self._on_quit = on_quit
        return self

    def quit_(self, _sender):
        self._on_quit()

    def tick_(self, _timer):
        pass  # return to Python regularly so signals (Ctrl+C, kill) are handled promptly


class MenuBar:
    """Menu bar icon. Create and run it on the main thread; set_state may be called from any thread."""

    def __init__(self, hint: str, on_quit: Callable[[], None]):
        app = AppKit.NSApplication.sharedApplication()
        app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)  # no Dock icon
        self._target = _Target.alloc().initWithQuit_(on_quit)
        self._item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(
            AppKit.NSSquareStatusItemLength)

        menu = AppKit.NSMenu.alloc().init()
        self._status = menu.addItemWithTitle_action_keyEquivalent_("", None, "")
        self._status.setEnabled_(False)
        hint_item = menu.addItemWithTitle_action_keyEquivalent_(hint, None, "")
        hint_item.setEnabled_(False)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        quit_item = menu.addItemWithTitle_action_keyEquivalent_(t("menu_quit"), "quit:", "")
        quit_item.setTarget_(self._target)
        self._item.setMenu_(menu)

        self._lock = threading.Lock()
        self._state = None
        self._apply(IDLE)

    def _apply(self, state: str):
        symbol, color, key = _LOOK[state]
        text = t(key)
        img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            symbol, f"ccvoice: {text}")
        if color:
            # the menu bar draws template images in one color and ignores tinting, so colored states use a non-template image
            conf = AppKit.NSImageSymbolConfiguration.configurationWithPaletteColors_([color()])
            img = img.imageWithSymbolConfiguration_(conf)
            img.setTemplate_(False)
        else:
            img.setTemplate_(True)  # idle: follows the menu bar color (clear in both dark and light mode)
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
        """Run the main-thread event loop until stop()."""
        AppKit.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.2, self._target, "tick:", None, True)
        AppKit.NSApp.run()

    def stop(self):
        # Not AppHelper.stopEventLoop: it can terminate the whole process, skipping our cleanup
        AppHelper.callAfter(self._stop)

    @staticmethod
    def _stop():
        app = AppKit.NSApp
        app.stop_(None)
        # stop_ takes effect on the next event, so post an empty one to wake run()
        ev = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            AppKit.NSEventTypeApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0)
        app.postEvent_atStart_(ev, True)
