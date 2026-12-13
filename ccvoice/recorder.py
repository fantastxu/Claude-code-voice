"""Microphone recording: 16 kHz mono float32. The mic opens on key press and closes on release."""
from __future__ import annotations

import threading

import numpy as np
import sounddevice as sd

SR = 16000


class Recorder:
    def __init__(self):
        self._chunks: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()

    def _cb(self, indata, frames, time_info, status):
        self._chunks.append(indata[:, 0].copy())

    def start(self):
        with self._lock:
            if self._stream is not None:
                return
            self._chunks = []
            self._stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                                          callback=self._cb)
            self._stream.start()

    def stop(self) -> np.ndarray:
        with self._lock:
            if self._stream is None:
                return np.zeros(0, dtype=np.float32)
            self._stream.stop()
            self._stream.close()
            self._stream = None
            chunks, self._chunks = self._chunks, []
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def loudness(audio: np.ndarray, frame: int = SR * 30 // 1000) -> float:
    """RMS of the loudest 30 ms window."""
    n = len(audio) // frame
    if n == 0:
        return float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0
    frames = audio[: n * frame].reshape(n, frame)
    return float(np.sqrt((frames**2).mean(axis=1)).max())
