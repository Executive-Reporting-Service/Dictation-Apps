"""Hardware detection and adaptive choices.

Nothing here assumes a GPU or NPU exists. Every probe is wrapped so a missing
driver, library or WMI class just means "not available", and the app falls
back to the CPU.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field


@dataclass
class Hardware:
    cpu_name: str = "unknown"
    cpu_threads: int = 1
    ram_gb: float = 0.0
    nvidia_name: str | None = None
    nvidia_vram_gb: float = 0.0
    nvidia_compute_cap: float = 0.0
    cuda_usable: bool = False          # torch can actually run on the NVIDIA GPU
    npu_name: str | None = None        # reported only; Bark has no Windows NPU path yet
    other_gpus: list[str] = field(default_factory=list)

    @property
    def bf16(self) -> bool:
        return self.cuda_usable and self.nvidia_compute_cap >= 8.0

    def summary(self) -> str:
        parts = [f"{self.cpu_name} ({self.cpu_threads} threads)", f"{self.ram_gb:.0f} GB RAM"]
        if self.nvidia_name:
            state = "CUDA ready" if self.cuda_usable else "CUDA not available"
            parts.append(f"{self.nvidia_name} {self.nvidia_vram_gb:.0f} GB ({state})")
        if self.npu_name:
            parts.append(f"NPU: {self.npu_name} (not used yet)")
        return " | ".join(parts)


def _run(cmd: list[str], timeout: float = 5.0) -> str:
    try:
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def _ram_gb() -> float:
    try:
        import psutil
        return psutil.virtual_memory().total / 1024**3
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEMORYSTATUSEX()
            m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.ullTotalPhys / 1024**3
        except Exception:
            return 0.0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except Exception:
        return 0.0


def _windows_devices() -> tuple[list[str], str | None]:
    """Display adapters and any NPU, via PowerShell CIM (no extra Python deps)."""
    if os.name != "nt":
        return [], None
    gpus = _run(["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_VideoController).Name"]).splitlines()
    npu = _run(["powershell", "-NoProfile", "-Command",
                "(Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match 'NPU|AI Boost|Ryzen AI|Hexagon' } "
                "| Select-Object -First 1).Name"])
    return [g.strip() for g in gpus if g.strip()], (npu or None)


def detect(probe_torch: bool = True) -> Hardware:
    hw = Hardware()
    hw.cpu_name = platform.processor() or platform.machine() or "unknown"
    hw.cpu_threads = os.cpu_count() or 1
    hw.ram_gb = _ram_gb()
    hw.other_gpus, hw.npu_name = _windows_devices()

    if shutil.which("nvidia-smi"):
        line = _run(["nvidia-smi", "--query-gpu=name,memory.total,compute_cap",
                     "--format=csv,noheader,nounits"]).splitlines()
        if line:
            try:
                name, mem, cap = [p.strip() for p in line[0].split(",")]
                hw.nvidia_name, hw.nvidia_vram_gb, hw.nvidia_compute_cap = name, float(mem) / 1024, float(cap)
            except ValueError:
                pass

    if probe_torch:
        try:
            import torch
            hw.cuda_usable = bool(torch.cuda.is_available())
            if hw.cuda_usable and not hw.nvidia_name:
                hw.nvidia_name = torch.cuda.get_device_name(0)
                hw.nvidia_vram_gb = torch.cuda.get_device_properties(0).total_memory / 1024**3
                major, minor = torch.cuda.get_device_capability(0)
                hw.nvidia_compute_cap = major + minor / 10
        except Exception:
            hw.cuda_usable = False
    return hw


# --- Adaptive choices --------------------------------------------------------

BARK_VARIANTS = {
    #  key      repo candidates                                                 kind     MB
    "base":  (["ConwayResearch/Underdog-Bark-3.0"],                               "packed", 163),
    "plus":  (["ConwayResearch/Underdog-Bark-3.0-Plus"],                          "packed", 180),
    "clean": (["ConwayResearch/Underdog-Bark-3.0-Clean"],                         "packed", 165),
    "pro":   (["ConwayResearch/Underdog-Bark-3.0-Pro", "LoyalAI/Underdog-Bark-3.0-Pro"], "pro", 1254),
}


def recommend_bark(hw: Hardware, prefer_clean: bool = False) -> tuple[str, str, str]:
    """Return (variant, device, reason)."""
    if hw.bf16 and hw.nvidia_vram_gb >= 4:
        return "pro", "cuda", "NVIDIA RTX 30-series or newer: the most accurate model runs on the GPU."
    small = "clean" if prefer_clean else "plus"
    if hw.cuda_usable:
        return small, "cuda", "NVIDIA GPU without BF16: a small model on the GPU."
    if hw.ram_gb >= 12:
        return small, "cpu", "No usable GPU/NPU: a small model on the CPU (fast enough for dictation)."
    return "base", "cpu", "No usable GPU/NPU and limited RAM: the smallest model on the CPU."


def cpu_threads_for_inference(hw: Hardware) -> int:
    # Leave headroom so the PC stays responsive while transcribing.
    return max(1, min(8, hw.cpu_threads - 2 if hw.cpu_threads > 4 else hw.cpu_threads))


# Writing-assistant models (Ollama tags). "office" = emails, replies, prompts, notes:
# needs precise instruction following. "creative" = stories, posts, thank-you notes.
LLM_CHOICES = {
    "gemma3:1b":   (806,  "Gemma 3 1B - fastest; fine on any 8 GB PC without a graphics card"),
    "llama3.2:3b": (2000, "Llama 3.2 3B - all-rounder"),
    "phi4-mini":   (2500, "Phi-4 mini - best at following instructions (emails, prompts, notes)"),
    "gemma3:4b":   (3400, "Gemma 3 4B - most natural writing (stories, posts, letters)"),
}


def recommend_llms(hw: Hardware) -> dict[str, str] | None:
    """{'office': tag, 'creative': tag} sized for this PC, or None for templates only."""
    roomy = hw.ram_gb >= 16 or hw.nvidia_vram_gb >= 6
    if roomy:
        return {"office": "phi4-mini", "creative": "gemma3:4b"}
    if hw.ram_gb >= 8:
        return {"office": "gemma3:1b", "creative": "gemma3:1b"}
    return None


def recommend_llm(hw: Hardware) -> str | None:
    r = recommend_llms(hw)
    return r["office"] if r else None
