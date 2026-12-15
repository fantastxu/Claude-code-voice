"""Global hotkey: single keys (alt_r, f15) or combinations (ctrl+alt+space), in hold or toggle mode."""
from __future__ import annotations

import threading
from typing import Callable

from pynput import keyboard

from .messages import t

KEY_NAMES = {k.name for k in keyboard.Key}


def key_id(key) -> str | None:
    """Convert a pynput key object to the name used in the config."""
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
        raise ValueError(t("hotkey_empty"))
    for p in parts:
        if p in KEY_NAMES or len(p) == 1 or p.startswith("vk:"):
            continue
        raise ValueError(t("hotkey_unknown", key=p, keys=", ".join(sorted(KEY_NAMES))))
    return frozenset(parts)


class HotkeyListener:
    """Listen for global keys. hold: on_start when the whole combination is down, on_stop when any key is released;
    toggle: alternate on_start / on_stop each time the combination is pressed. Auto-repeat is ignored.
    extra: more key specs, each calling its function when pressed (e.g. Esc to stop reading)."""

    def __init__(self, spec: str, mode: str,
                 on_start: Callable[[], None], on_stop: Callable[[], None],
                 extra: dict[str, Callable[[], None]] | None = None):
        self.combo = parse(spec)
        self.extra = [(parse(k), fn) for k, fn in (extra or {}).items()]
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
                return  # auto-repeat
            self.pressed.add(kid)
        for combo, fn in self.extra:
            if kid in combo and combo <= self.pressed:
                fn()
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
        """Keys currently held (a thread-safe copy)."""
        with self._lock:
            return set(self.pressed)

    def start(self):
        self.listener.start()
        self.listener.wait()

    @property
    def trusted(self) -> bool:
        return getattr(self.listener, "IS_TRUSTED", True)


def detect_keys():
    """Print the name of each key pressed; Ctrl+C to quit."""
    print(t("detect_prompt"))

    def on_press(key):
        print(f"  {key_id(key)!s:12}  ({key!r})", flush=True)

    with keyboard.Listener(on_press=on_press) as l:
        if not getattr(l, "IS_TRUSTED", True):
            print(t("perm_hint"))
        l.join()
