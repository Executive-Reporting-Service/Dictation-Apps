"""Models window: add, repair or remove Bark models and the writing assistant, with progress bars."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtWidgets import (QDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
                               QProgressBar, QPushButton, QVBoxLayout)

from ..core import hardware
from ..core.config import Profile
from ..core.engine import installed_variants

NAMES = {"base": "Bark 3.0", "plus": "Bark 3.0 Plus", "clean": "Bark 3.0 Clean", "pro": "Bark 3.0 Pro"}
DESC = {"base": "Smallest. Any PC.", "plus": "More accurate, still small.",
        "clean": "Leaves out um / uh. Best for dictation.", "pro": "Most accurate. Best with an NVIDIA RTX card."}
PATTERNS = {
    "packed": ["model.bark", "bark_loader.py", "runtime/*", "NOTICE", "LICENSE", "README.md"],
    "pro": ["*.safetensors", "*.json", "runtime/*", "NOTICE", "LICENSE", "README.md"],
}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def folder_mb(p: Path) -> float:
    if not p.exists():
        return 0.0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6


class _Worker(QObject):
    progress = Signal(int, str)     # percent (-1 = unknown), message
    finished = Signal(bool, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.fn(self)
            self.finished.emit(True, "")
        except Exception as e:
            self.finished.emit(False, str(e))


class ModelsDialog(QDialog):
    changed = Signal()

    def __init__(self, parent, profile: Profile, hw: hardware.Hardware, llm_model: str):
        super().__init__(parent)
        self.p, self.hw, self.llm_model = profile, hw, llm_model
        self.setWindowTitle(f"{profile.app_name} - models")
        self.setMinimumWidth(640)
        self._thread = None
        self._poll = QTimer(self, interval=500)

        lay = QVBoxLayout(self)
        rec, dev, why = hardware.recommend_bark(hw, profile.prefer_clean_model)
        self.rec = rec
        top = QLabel(); top.setWordWrap(True); lay.addWidget(top)
        top.setText(f"<b>This PC:</b> {hw.summary()}<br><b>Recommended:</b> {NAMES[rec]} on the "
                             f"{'graphics card' if dev == 'cuda' else 'processor'} - {why}")

        box = QGroupBox("Speech models (Bark 3.0)")
        self.grid = QGridLayout(box)
        self.rows = {}
        for r, (v, (_repos, kind, mb)) in enumerate(hardware.BARK_VARIANTS.items()):
            name = QLabel(f"<b>{NAMES[v]}</b>{'  ★ recommended' if v == rec else ''}<br><small>{DESC[v]} {mb} MB</small>")
            state = QLabel()
            get = QPushButton()
            rm = QPushButton("Remove")
            get.clicked.connect(lambda _=False, v=v: self.download(v))
            rm.clicked.connect(lambda _=False, v=v: self.remove(v))
            for c, w in enumerate((name, state, get, rm)):
                self.grid.addWidget(w, r, c)
            self.rows[v] = (state, get, rm)
        lay.addWidget(box)

        abox = QGroupBox("Writing assistant (for Email, Prompt, Story and other writing modes)")
        al = QHBoxLayout(abox)
        self.llm_state = QLabel()
        self.llm_btn = QPushButton()
        self.llm_btn.clicked.connect(self.download_llm)
        al.addWidget(self.llm_state, 1)
        al.addWidget(self.llm_btn)
        lay.addWidget(abox)

        self.bar = QProgressBar(); self.bar.setVisible(False)
        self.msg = QLabel(); self.msg.setWordWrap(True)
        lay.addWidget(self.bar); lay.addWidget(self.msg)
        close = QPushButton("Close"); close.clicked.connect(self.accept)
        row = QHBoxLayout(); row.addStretch(1); row.addWidget(close); lay.addLayout(row)
        self.refresh()

    # ---------- state ----------
    def refresh(self):
        have = set(installed_variants(self.p.models_root))
        busy = self._thread is not None
        for v, (state, get, rm) in self.rows.items():
            ok = v in have
            state.setText("✔ Installed" if ok else "Not installed")
            get.setText("Repair" if ok else "Download")
            get.setEnabled(not busy)
            rm.setEnabled(ok and not busy)
        ollama = self._ollama()
        if not self.llm_model:
            self.llm_state.setText("Skipped - this PC has under 8 GB of memory. Writing modes use templates.")
            self.llm_btn.setVisible(False)
        elif not ollama:
            self.llm_state.setText("Not installed. Run the installer again and tick the writing assistant, "
                                   "or install Ollama from ollama.com.")
            self.llm_btn.setVisible(False)
        else:
            present = self._llm_present(ollama)
            self.llm_state.setText(f"{self.llm_model}: {'✔ ready' if present else 'not downloaded yet'}")
            self.llm_btn.setText("Re-download" if present else "Download")
            self.llm_btn.setVisible(True)
            self.llm_btn.setEnabled(not busy)

    def _ollama(self) -> str | None:
        p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        return str(p) if p.exists() else shutil.which("ollama")

    def _llm_present(self, ollama: str) -> bool:
        try:
            out = subprocess.run([ollama, "list"], capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW).stdout
            return self.llm_model.split(":")[0] in out and self.llm_model.split(":")[-1] in out
        except Exception:
            return False

    # ---------- actions ----------
    def _start(self, fn, label: str, watch: Path | None = None, expect_mb: float = 0):
        self.bar.setVisible(True); self.bar.setRange(0, 0); self.msg.setText(label)
        self._thread = QThread(self)
        self._worker = _Worker(fn)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        if watch is not None and expect_mb:
            self._poll.timeout.connect(lambda: self._on_progress(min(99, int(folder_mb(watch) / expect_mb * 100)), label))
            self._poll.start()
        self._thread.start()
        self.refresh()

    def _on_progress(self, pct: int, msg: str):
        if pct >= 0:
            self.bar.setRange(0, 100); self.bar.setValue(pct)
        self.msg.setText(msg)

    def _on_finished(self, ok: bool, err: str):
        self._poll.stop()
        try:
            self._poll.timeout.disconnect()
        except Exception:
            pass
        self._thread.quit(); self._thread.wait()
        self._thread = None
        self.bar.setVisible(False)
        self.msg.setText("Done." if ok else f"That didn't work: {err}")
        self.refresh()
        if ok:
            self.changed.emit()

    def download(self, v: str):
        repos, kind, mb = hardware.BARK_VARIANTS[v]
        dest = self.p.models_root / v

        def work(w: _Worker):
            from huggingface_hub import snapshot_download
            last = None
            for repo in repos + [r.replace("ConwayResearch/", "LoyalAI/") for r in repos if r.startswith("ConwayResearch/")]:
                try:
                    snapshot_download(repo, local_dir=str(dest), allow_patterns=PATTERNS[kind])
                    if v in installed_variants(self.p.models_root):
                        return
                except Exception as e:
                    last = e
            raise RuntimeError(f"couldn't download {NAMES[v]} ({last})")

        self._start(work, f"Downloading {NAMES[v]} ({mb} MB)...", dest, mb)

    def remove(self, v: str):
        if QMessageBox.question(self, "Remove model", f"Remove {NAMES[v]} from this PC?") == QMessageBox.Yes:
            shutil.rmtree(self.p.models_root / v, ignore_errors=True)
            self.refresh(); self.changed.emit()

    def download_llm(self):
        ollama, model = self._ollama(), self.llm_model

        def work(w: _Worker):
            try:
                subprocess.Popen([ollama, "serve"], creationflags=NO_WINDOW,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            proc = subprocess.Popen([ollama, "pull", model], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
            buf = ""
            while True:
                ch = proc.stdout.read(1)
                if not ch:
                    break
                if ch in "\r\n":
                    m = re.search(r"(\d+)%", buf)
                    if m:
                        w.progress.emit(int(m.group(1)), f"Downloading writing assistant {model}... {m.group(1)}%")
                    buf = ""
                else:
                    buf += ch
            if proc.wait() != 0:
                raise RuntimeError("ollama pull failed")

        self._start(work, f"Downloading writing assistant {model}...")
