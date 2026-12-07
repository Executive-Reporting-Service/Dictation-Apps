"""Microphone capture at 16 kHz mono (what Bark expects)."""
from __future__ import annotations

import threading

import numpy as np

SAMPLE_RATE = 16_000


class Recorder:
    def __init__(self, device: int | str | None = None):
        self.device = device
        self._frames: list[np.ndarray] = []
        self._stream = None
        self._lock = threading.Lock()
        self.level = 0.0          # 0..1, for a mic meter

    @staticmethod
    def input_devices() -> list[tuple[int, str]]:
        try:
            import sounddevice as sd
            return [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
        except Exception:
            return []

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        import sounddevice as sd
        if self._stream:
            return
        self._frames = []

        def cb(indata, frames, time, status):
            mono = indata.mean(axis=1) if indata.ndim == 2 else indata
            with self._lock:
                self._frames.append(mono.copy())
            self.level = float(min(1.0, np.sqrt(np.mean(mono ** 2)) * 8))

        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                      device=self.device, callback=cb)
        self._stream.start()

    def stop(self) -> np.ndarray:
        if not self._stream:
            return np.zeros(0, dtype=np.float32)
        self._stream.stop()
        self._stream.close()
        self._stream = None
        self.level = 0.0
        with self._lock:
            audio = np.concatenate(self._frames) if self._frames else np.zeros(0, dtype=np.float32)
            self._frames = []
        return audio


def load_audio_file(path: str) -> tuple[np.ndarray, int]:
    import soundfile as sf
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    return data.mean(axis=1), sr
