"""Speech-to-text engines built on Underdog Bark 3.0.

Bark 3.0 / Plus / Clean ship as a packed `model.bark` plus Conway Research's
`bark_loader.py` (PyTorch; device cuda / cpu / mps). Bark 3.0 Pro ships as a
stock transformers checkpoint (model.safetensors). Both paths fall back from
CUDA to CPU automatically, so the app works on any PC.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
CHUNK_SECONDS = 45          # long recordings are split so memory stays flat on small PCs


class EngineError(RuntimeError):
    pass


class BaseEngine:
    name = "base"

    def __init__(self, model_dir: Path, device: str = "auto", threads: int | None = None):
        self.model_dir = Path(model_dir)
        self.requested_device = device
        self.device = "cpu"
        self.threads = threads
        self._lock = threading.Lock()
        self._loaded = False

    # -- public ---------------------------------------------------------------
    def load(self) -> str:
        with self._lock:
            if self._loaded:
                return self.device
            import torch
            if self.threads:
                torch.set_num_threads(self.threads)
            wanted = self._pick_device(torch)
            try:
                self._load(wanted)
                self.device = wanted
            except Exception as e:  # CUDA out of memory, driver mismatch, no BF16, ...
                if wanted == "cpu":
                    raise EngineError(f"Could not load {self.model_dir.name}: {e}") from e
                log.warning("Loading on %s failed (%s); falling back to CPU", wanted, e)
                self._load("cpu")
                self.device = "cpu"
            self._loaded = True
            return self.device

    def transcribe(self, audio: np.ndarray, sr: int = SAMPLE_RATE) -> str:
        if not self._loaded:
            self.load()
        audio = to_mono_16k(audio, sr)
        if audio.size == 0:
            return ""
        step = CHUNK_SECONDS * SAMPLE_RATE
        pieces = []
        with self._lock:
            for start in range(0, len(audio), step):
                chunk = audio[start:start + step]
                if len(chunk) < SAMPLE_RATE // 4:  # under 0.25 s: nothing useful
                    continue
                pieces.append(self._transcribe(chunk).strip())
        return " ".join(p for p in pieces if p)

    # -- internals --------------------------------------------------------------
    def _pick_device(self, torch) -> str:
        if self.requested_device in ("cpu", "cuda"):
            if self.requested_device == "cuda" and not torch.cuda.is_available():
                return "cpu"
            return self.requested_device
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _load(self, device: str) -> None:
        raise NotImplementedError

    def _transcribe(self, audio: np.ndarray) -> str:
        raise NotImplementedError


class PackedBarkEngine(BaseEngine):
    """Bark 3.0 / Plus / Clean via Conway's bark_loader.py."""
    name = "bark"

    def _load(self, device: str) -> None:
        loader_path = self.model_dir / "bark_loader.py"
        weights = self.model_dir / "model.bark"
        if not loader_path.exists() or not weights.exists():
            raise EngineError(f"{self.model_dir} is missing model.bark or bark_loader.py")
        spec = importlib.util.spec_from_file_location(f"bark_loader_{abs(hash(self.model_dir))}", loader_path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        self._mod = mod
        self._model = mod.load_model(str(weights), device=device)

    def _transcribe(self, audio: np.ndarray) -> str:
        return str(self._mod.transcribe(self._model, audio, SAMPLE_RATE))


class ProBarkEngine(BaseEngine):
    """Bark 3.0 Pro: stock transformers Parakeet-TDT checkpoint."""
    name = "bark-pro"

    def _load(self, device: str) -> None:
        import torch
        from transformers import pipeline
        if device == "cuda" and torch.cuda.is_bf16_supported():
            dtype = torch.bfloat16
        elif device == "cuda":
            dtype = torch.float16
        else:
            dtype = torch.float32
        self._pipe = pipeline("automatic-speech-recognition", model=str(self.model_dir),
                              device=0 if device == "cuda" else -1, torch_dtype=dtype)

    def _transcribe(self, audio: np.ndarray) -> str:
        # The Pro runner pads 0.25 s of leading silence; do the same.
        padded = np.concatenate([np.zeros(SAMPLE_RATE // 4, dtype=np.float32), audio])
        out = self._pipe({"raw": padded, "sampling_rate": SAMPLE_RATE})
        return out["text"] if isinstance(out, dict) else str(out)


class FakeEngine(BaseEngine):
    """For tests and for trying the UI before a model is downloaded."""
    name = "demo"

    def load(self) -> str:
        self._loaded = True
        return "cpu"

    def _transcribe(self, audio: np.ndarray) -> str:
        return f"(demo engine: heard {len(audio) / SAMPLE_RATE:.1f} seconds of audio)"


def to_mono_16k(audio: np.ndarray, sr: int) -> np.ndarray:
    a = np.asarray(audio, dtype=np.float32)
    if a.ndim == 2:
        a = a.mean(axis=1)
    if sr != SAMPLE_RATE and a.size:
        try:
            import soxr
            a = soxr.resample(a, sr, SAMPLE_RATE)
        except ImportError:
            n = int(round(len(a) * SAMPLE_RATE / sr))
            a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
    return a


def make_engine(models_root: Path, variant: str, device: str = "auto", threads: int | None = None) -> BaseEngine:
    d = Path(models_root) / variant
    if variant == "demo" or not d.exists():
        if variant != "demo":
            log.warning("Model folder %s not found; using the demo engine", d)
        return FakeEngine(d, device)
    if (d / "model.bark").exists():
        return PackedBarkEngine(d, device, threads)
    if any(d.glob("*.safetensors")):
        return ProBarkEngine(d, device, threads)
    log.warning("No Bark weights in %s; using the demo engine", d)
    return FakeEngine(d, device)


def installed_variants(models_root: Path) -> list[str]:
    root = Path(models_root)
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir()
                  if p.is_dir() and ((p / "model.bark").exists() or any(p.glob("*.safetensors"))))
