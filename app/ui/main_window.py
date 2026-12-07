"""The app window, shared by ERS Dictate and Whiskers (branding comes from the profile)."""
from __future__ import annotations

import datetime as dt
import logging
import re
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QSplitter, QTabWidget, QVBoxLayout, QWidget)

from ..core import hardware, output
from ..core.audio import Recorder, load_audio_file
from ..core.config import Profile, Settings
from ..core.engine import BaseEngine, installed_variants, make_engine
from ..core.llm import LocalLLM
from ..core.modes import Mode, run_mode
from ..core.postprocess import Options, parse_glossary, process

log = logging.getLogger(__name__)
VARIANT_ORDER = ["pro", "plus", "clean", "base"]


# --- background work -----------------------------------------------------------
class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Job(QRunnable):
    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args, self.signals = fn, args, _Signals()

    @Slot()
    def run(self):
        try:
            self.signals.done.emit(self.fn(*self.args))
        except Exception as e:
            log.error("job failed: %s", traceback.format_exc())
            self.signals.failed.emit(str(e))


class HotkeyBridge(QObject):
    pressed = Signal()


# --- settings dialog -----------------------------------------------------------
class SettingsDialog(QDialog):
    def __init__(self, parent, profile: Profile, settings: Settings, hw: hardware.Hardware):
        super().__init__(parent)
        self.setWindowTitle(f"{profile.app_name} settings")
        self.s = settings
        form = QFormLayout()

        self.model = QComboBox()
        self.model.addItem("Best installed (automatic)", "")
        for v in installed_variants(profile.models_root):
            self.model.addItem(f"Bark 3.0 {v.title()}" if v != "base" else "Bark 3.0", v)
        self.model.setCurrentIndex(max(0, self.model.findData(settings.model)))
        form.addRow("Speech model", self.model)

        self.device = QComboBox()
        for label, val in [("Automatic (GPU if available, else CPU)", "auto"), ("NVIDIA GPU (CUDA)", "cuda"), ("Processor (CPU)", "cpu")]:
            self.device.addItem(label, val)
        self.device.setCurrentIndex(max(0, self.device.findData(settings.device)))
        form.addRow("Run on", self.device)

        rec = hardware.recommend_llms(hw) or {"office": "", "creative": ""}

        def picker(current: str, recommended: str) -> QComboBox:
            c = QComboBox(); c.setEditable(True)
            c.addItem(f"Automatic ({recommended or 'templates only - low memory'})", "")
            for tag, (mb, desc) in hardware.LLM_CHOICES.items():
                c.addItem(f"{desc}  [{mb / 1000:.1f} GB]", tag)
            i = c.findData(current)
            if i >= 0:
                c.setCurrentIndex(i)
            elif current:
                c.setEditText(current)
            return c

        self.llm = picker(settings.llm_model, rec["office"])
        self.llm_creative = picker(settings.llm_creative, rec["creative"])
        form.addRow("Writing model for emails, prompts, notes", self.llm)
        form.addRow("Writing model for stories, posts, letters", self.llm_creative)
        self.humanize = QCheckBox("Make it sound human (removes AI-sounding phrases)")
        self.humanize.setChecked(settings.humanize)
        form.addRow("", self.humanize)

        self.hotkey = QLineEdit(settings.hotkey)
        self.hotkey.setToolTip("pynput format, e.g. <ctrl>+<alt>+<space> or <f9>")
        form.addRow("Start/stop hotkey", self.hotkey)

        self.fillers = QCheckBox("Remove um / uh");          self.fillers.setChecked(settings.remove_fillers)
        self.punct = QCheckBox("Spoken punctuation (\"comma\", \"new paragraph\")"); self.punct.setChecked(settings.spoken_punctuation)
        self.cmds = QCheckBox("Voice commands (\"scratch that\", \"send it\")"); self.cmds.setChecked(settings.voice_commands)
        for w in (self.fillers, self.punct, self.cmds):
            form.addRow("", w)

        self.mic = QComboBox()
        self.mic.addItem("Windows default", None)
        for i, name in Recorder.input_devices():
            self.mic.addItem(name, i)
        self.mic.setCurrentIndex(max(0, self.mic.findData(settings.mic)))
        form.addRow("Microphone", self.mic)

        self.glossary = QPlainTextEdit(settings.glossary)
        self.glossary.setPlaceholderText("heard => written")
        self.glossary.setMinimumHeight(140)
        form.addRow("Word list", self.glossary)
        form.addRow("", QLabel(f"<small>This PC: {hw.summary()}</small>"))

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(btns)

    def apply(self):
        s = self.s
        s.model, s.device = self.model.currentData(), self.device.currentData()
        def val(c):
            d = c.currentData()
            return d if d is not None and c.currentText() == c.itemText(c.currentIndex()) else c.currentText().strip()
        s.llm_model, s.llm_creative = val(self.llm), val(self.llm_creative)
        s.humanize = self.humanize.isChecked()
        s.hotkey = self.hotkey.text().strip() or s.hotkey
        s.remove_fillers, s.spoken_punctuation, s.voice_commands = (self.fillers.isChecked(), self.punct.isChecked(), self.cmds.isChecked())
        s.mic, s.glossary = self.mic.currentData(), self.glossary.toPlainText()


# --- main window ---------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self, profile: Profile):
        super().__init__()
        self.p = profile
        self.s = Settings.load(profile)
        self.hw = hardware.detect(probe_torch=False)
        self.pool = QThreadPool.globalInstance()
        self.engine: BaseEngine | None = None
        self.recorder = Recorder(self.s.mic)
        self.modes = {m.id: m for m in profile.modes}
        self._hotkeys = None
        self._last_raw = ""
        self._jobs: set = set()   # keep Python refs alive until signals fire

        self.setWindowTitle(profile.app_name)
        self.resize(980, 660)
        self._build_ui()
        self._apply_style()
        self._select_mode(self.s.mode if self.s.mode in self.modes else profile.modes[0].id)
        self._start_hotkey()
        self._load_engine()
        if not installed_variants(profile.models_root):
            QTimer.singleShot(600, self._open_models)

        self.meter_timer = QTimer(self, interval=60, timeout=lambda: self.meter.setValue(int(self.recorder.level * 100)))
        self.meter_timer.start()

    def _start(self, job: "Job"):
        self._jobs.add(job)
        job.setAutoDelete(False)
        job.signals.done.connect(lambda *_: self._jobs.discard(job))
        job.signals.failed.connect(lambda *_: self._jobs.discard(job))
        self.pool.start(job)

    # ---------- UI ----------
    def _build_ui(self):
        root = QWidget()
        outer = QVBoxLayout(root)

        head = QHBoxLayout()
        title = QLabel(self.p.app_name); title.setObjectName("title")
        tag = QLabel(self.p.tagline); tag.setObjectName("tag")
        col = QVBoxLayout(); col.addWidget(title); col.addWidget(tag)
        head.addLayout(col, 1)
        self.status = QLabel("Starting…"); self.status.setObjectName("status")
        self.status.setWordWrap(True); self.status.setMaximumWidth(460)
        head.addWidget(self.status)
        models_btn = QPushButton("⬇ Models"); models_btn.clicked.connect(self._open_models)
        head.addWidget(models_btn)
        gear = QPushButton("⚙ Settings"); gear.clicked.connect(self._open_settings)
        head.addWidget(gear)
        outer.addLayout(head)

        split = QSplitter(Qt.Horizontal)

        # modes
        self.mode_list = QListWidget(); self.mode_list.setObjectName("modes")
        self.mode_list.setMinimumWidth(215); self.mode_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for m in self.p.modes:
            it = QListWidgetItem(f"{m.icon}  {m.name}")
            it.setData(Qt.UserRole, m.id)
            self.mode_list.addItem(it)
        self.mode_list.currentItemChanged.connect(lambda cur, _: cur and self._select_mode(cur.data(Qt.UserRole), from_list=True))
        split.addWidget(self.mode_list)

        # work area
        work = QWidget(); wl = QVBoxLayout(work)
        self.hint = QLabel(); self.hint.setWordWrap(True); self.hint.setObjectName("hint")
        wl.addWidget(self.hint)

        rec_row = QHBoxLayout()
        self.rec_btn = QPushButton("🎙  Start talking"); self.rec_btn.setObjectName("rec")
        self.rec_btn.setMinimumHeight(56)
        self.rec_btn.clicked.connect(self.toggle_recording)
        rec_row.addWidget(self.rec_btn, 1)
        open_btn = QPushButton("Open audio file…"); open_btn.clicked.connect(self._open_audio)
        rec_row.addWidget(open_btn)
        wl.addLayout(rec_row)
        self.meter = QProgressBar(); self.meter.setTextVisible(False); self.meter.setMaximumHeight(6)
        wl.addWidget(self.meter)
        self.hotkey_label = QLabel(); self.hotkey_label.setObjectName("small")
        wl.addWidget(self.hotkey_label)

        wl.addWidget(QLabel("What you said"))
        self.heard = QPlainTextEdit(); self.heard.setMaximumHeight(110)
        wl.addWidget(self.heard)
        redo_row = QHBoxLayout()
        self.redo_btn = QPushButton("Run mode again on this text"); self.redo_btn.clicked.connect(self._rerun)
        redo_row.addStretch(1); redo_row.addWidget(self.redo_btn)
        wl.addLayout(redo_row)

        wl.addWidget(QLabel("Result"))
        self.result = QPlainTextEdit(); f = QFont("Segoe UI", 11); self.result.setFont(f)
        wl.addWidget(self.result, 1)
        out_row = QHBoxLayout()
        for label, fn in [("Copy", self._copy), ("Type into last app", self._paste_last), ("Save…", self._save_as)]:
            b = QPushButton(label); b.clicked.connect(fn); out_row.addWidget(b)
        out_row.addStretch(1)
        wl.addLayout(out_row)

        if self.p.library:
            tabs = QTabWidget()
            tabs.addTab(work, "Talk")
            tabs.addTab(self._build_library(), f"📚 {self.p.library_name}")
            split.addWidget(tabs)
        else:
            split.addWidget(work)
        split.setSizes([220, 760])
        outer.addWidget(split, 1)
        self.setCentralWidget(root)

        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.toggle_recording)

    def _build_library(self) -> QWidget:
        w = QWidget(); lay = QHBoxLayout(w)
        self.lib_list = QListWidget(); self.lib_list.currentItemChanged.connect(self._show_story)
        self.lib_view = QPlainTextEdit(); self.lib_view.setReadOnly(True)
        left = QVBoxLayout(); left.addWidget(self.lib_list, 1)
        row = QHBoxLayout()
        for label, fn in [("Refresh", self._refresh_library), ("Copy story", lambda: output.copy(self.lib_view.toPlainText())),
                          ("Open folder", lambda: __import__("os").startfile(str(self.p.library)) if hasattr(__import__("os"), "startfile") else None)]:
            b = QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
        left.addLayout(row)
        lw = QWidget(); lw.setLayout(left)
        lay.addWidget(lw, 1); lay.addWidget(self.lib_view, 2)
        self._refresh_library()
        return w

    def _apply_style(self):
        a, at, bg = self.p.accent, self.p.accent_text, self.p.background
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background: {bg}; font-family: 'Segoe UI'; font-size: 10.5pt; }}
            QLabel#title {{ font-size: 20pt; font-weight: 600; color: {a}; }}
            QLabel#tag, QLabel#small, QLabel#status {{ color: #5b6470; }}
            QLabel#hint {{ background: white; border-left: 4px solid {a}; padding: 8px; }}
            QPushButton {{ background: white; border: 1px solid #cfd6de; border-radius: 6px; padding: 6px 12px; }}
            QPushButton:hover {{ border-color: {a}; }}
            QPushButton#rec {{ background: {a}; color: {at}; font-size: 13pt; font-weight: 600; border: none; }}
            QPushButton#rec[live="true"] {{ background: #C0392B; }}
            QListWidget#modes {{ background: white; border: 1px solid #e1e6eb; font-size: 11pt; }}
            QListWidget#modes::item {{ padding: 9px 6px; }}
            QListWidget#modes::item:selected {{ background: {a}; color: {at}; }}
            QPlainTextEdit {{ background: white; border: 1px solid #e1e6eb; border-radius: 6px; }}
            QProgressBar::chunk {{ background: {a}; }}
        """)

    # ---------- modes ----------
    @property
    def mode(self) -> Mode:
        return self.modes[self.s.mode]

    def _select_mode(self, mid: str, from_list: bool = False):
        self.s.mode = mid
        m = self.modes[mid]
        ai = ""
        if m.uses_ai:
            ai = "  <i>(uses the local writing assistant)</i>"
        self.hint.setText(f"<b>{m.icon} {m.name}</b> - {m.hint}{ai}")
        if not from_list:
            for i in range(self.mode_list.count()):
                if self.mode_list.item(i).data(Qt.UserRole) == mid:
                    self.mode_list.setCurrentRow(i)
        self.s.save(self.p)

    # ---------- engine ----------
    def _pick_variant(self) -> str:
        have = installed_variants(self.p.models_root)
        if self.s.model in have:
            return self.s.model
        rec, _, _ = hardware.recommend_bark(self.hw, self.p.prefer_clean_model)
        if rec in have:
            return rec
        for v in VARIANT_ORDER:
            if v in have:
                return v
        return "demo"

    def _load_engine(self):
        variant = self._pick_variant()
        threads = hardware.cpu_threads_for_inference(self.hw)
        self.engine = make_engine(self.p.models_root, variant, self.s.device, threads)
        self.status.setText(f"Loading speech model ({variant})…")
        job = Job(self.engine.load)
        job.signals.done.connect(lambda dev: self.status.setText(
            f"Ready - Bark {variant} on {dev.upper()}" if variant != "demo" else "No speech model yet - click ⬇ Models to download one"))
        job.signals.failed.connect(lambda e: self.status.setText(f"Model failed to load: {e}"))
        self._start(job)

    def _llm_tags(self) -> dict:
        rec = hardware.recommend_llms(self.hw) or {"office": "", "creative": ""}
        return {"office": self.s.llm_model or rec["office"], "creative": self.s.llm_creative or rec["creative"]}

    def _llm(self, kind: str = "office") -> LocalLLM:
        tags = self._llm_tags()
        return LocalLLM(tags.get(kind) or tags["office"] or None)

    # ---------- recording ----------
    def toggle_recording(self):
        if self.recorder.recording:
            audio = self.recorder.stop()
            self._set_live(False)
            self._transcribe(audio, 16_000)
        else:
            try:
                self.recorder.device = self.s.mic
                self.recorder.start()
                self._set_live(True)
            except Exception as e:
                QMessageBox.warning(self, self.p.app_name, f"Couldn't open the microphone:\n{e}")

    def _set_live(self, live: bool):
        self.rec_btn.setText("■  Stop - I'm done" if live else "🎙  Start talking")
        self.rec_btn.setProperty("live", "true" if live else "false")
        self.rec_btn.style().unpolish(self.rec_btn); self.rec_btn.style().polish(self.rec_btn)
        self.status.setText("Listening…" if live else self.status.text())

    def _open_audio(self):
        path, _ = QFileDialog.getOpenFileName(self, "Transcribe an audio file", "", "Audio (*.wav *.flac *.ogg *.mp3)")
        if path:
            audio, sr = load_audio_file(path)
            self._transcribe(audio, sr, paste=False)

    def _transcribe(self, audio, sr, paste: bool = True):
        self.status.setText("Transcribing…")
        job = Job(self.engine.transcribe, audio, sr)
        job.signals.done.connect(lambda text: self._after_transcribe(text, paste))
        job.signals.failed.connect(lambda e: self.status.setText(f"Transcription failed: {e}"))
        self._start(job)

    def _after_transcribe(self, raw: str, paste: bool):
        self._last_raw = raw
        opts = Options(self.s.remove_fillers, self.s.spoken_punctuation, self.s.voice_commands,
                       glossary=parse_glossary(self.s.glossary))
        res = process(raw, opts)
        if res.command == "clear":
            self.heard.clear(); self.result.clear(); self.status.setText("Cleared"); return
        self.heard.setPlainText(res.text)
        self._run_mode(res.text, paste, press_enter=res.command == "send", force_copy=res.command == "copy")

    def _rerun(self):
        self._run_mode(self.heard.toPlainText(), paste=False)

    def _run_mode(self, text: str, paste: bool, press_enter: bool = False, force_copy: bool = False):
        m = self.mode
        context = ""
        if m.context == "clipboard":
            context = QApplication.clipboard().text()
            if not context and self.p.library and hasattr(self, "lib_view"):
                context = self.lib_view.toPlainText()
        if m.uses_ai:
            self.status.setText(f"{m.name}: writing…")
        job = Job(run_mode, m, text, self._llm(m.kind) if m.uses_ai else None, context, self.s.humanize)
        job.signals.done.connect(lambda r: self._deliver(r[0], r[1], paste, press_enter, force_copy))
        job.signals.failed.connect(lambda e: self.status.setText(f"{m.name} failed: {e}"))
        self._start(job)

    def _deliver(self, text: str, used_ai: bool, paste: bool, press_enter: bool, force_copy: bool):
        m = self.mode
        self.result.setPlainText(text)
        note = "" if (used_ai or not m.uses_ai) else " (template - start the local writing assistant for full results)"
        if force_copy or m.output == "copy":
            output.copy(text); self.status.setText(f"Copied to clipboard{note}")
        elif m.output == "paste" and paste:
            try:
                output.paste_into_active_window(text, press_enter)
                self.status.setText(f"Typed into your app{note}")
            except Exception as e:
                output.copy(text); self.status.setText(f"Copied (couldn't type: {e})")
        elif m.output == "save" and self.p.library:
            path = self._save_story(text)
            self.status.setText(f"Saved to {self.p.library_name}: {path.name}{note}")
        else:
            self.status.setText(f"Done{note}")
            self.raise_(); self.activateWindow()

    # ---------- output buttons ----------
    def _copy(self):
        output.copy(self.result.toPlainText()); self.status.setText("Copied")

    def _paste_last(self):
        text = self.result.toPlainText()
        self.showMinimized()   # hand focus back to the previous window
        QTimer.singleShot(400, lambda: output.paste_into_active_window(text))

    def _save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save", str(Path.home() / "Documents"), "Text (*.txt);;Markdown (*.md)")
        if path:
            Path(path).write_text(self.result.toPlainText(), encoding="utf-8")

    # ---------- story library ----------
    def _save_story(self, text: str) -> Path:
        lib = self.p.library; lib.mkdir(parents=True, exist_ok=True)
        m = re.match(r"#\s*(.+)", text.strip())
        title = (m.group(1) if m else "Story").strip()
        safe = re.sub(r"[^\w\- ]+", "", title)[:60].strip() or "Story"
        path = lib / f"{dt.date.today():%Y-%m-%d} {safe}.md"
        if self.mode.id == "continue" and self.lib_list.currentItem():
            path = lib / self.lib_list.currentItem().text()
            path.write_text(path.read_text(encoding="utf-8") + "\n\n" + text, encoding="utf-8")
        else:
            n = 2
            while path.exists():
                path = lib / f"{dt.date.today():%Y-%m-%d} {safe} ({n}).md"; n += 1
            path.write_text(text, encoding="utf-8")
        self._refresh_library()
        return path

    def _refresh_library(self):
        if not hasattr(self, "lib_list"):
            return
        self.lib_list.clear()
        lib = self.p.library
        if lib and lib.exists():
            for f in sorted(lib.glob("*.md"), reverse=True):
                self.lib_list.addItem(f.name)

    def _show_story(self, cur, _prev):
        if cur:
            self.lib_view.setPlainText((self.p.library / cur.text()).read_text(encoding="utf-8"))

    # ---------- hotkey / settings ----------
    def _start_hotkey(self):
        self.hotkey_label.setText(f"Hotkey: {self.s.hotkey.replace('<', '').replace('>', '').title()} starts and stops - works from any app.  Ctrl+R in this window.")
        try:
            from pynput import keyboard
            if self._hotkeys:
                self._hotkeys.stop()
            bridge = HotkeyBridge(self)
            bridge.pressed.connect(self.toggle_recording)
            self._bridge = bridge
            self._hotkeys = keyboard.GlobalHotKeys({self.s.hotkey: bridge.pressed.emit})
            self._hotkeys.start()
        except Exception as e:
            self.hotkey_label.setText(f"Hotkey unavailable ({str(e).splitlines()[0][:80]}). Use the button or Ctrl+R.")

    def _open_models(self):
        from .models_dialog import ModelsDialog
        dlg = ModelsDialog(self, self.p, self.hw, self._llm_tags())
        dlg.changed.connect(self._load_engine)
        dlg.exec()

    def _open_settings(self):
        dlg = SettingsDialog(self, self.p, self.s, self.hw)
        if dlg.exec():
            old = (self.s.model, self.s.device)
            dlg.apply(); self.s.save(self.p)
            self._start_hotkey()
            if (self.s.model, self.s.device) != old:
                self._load_engine()

    def closeEvent(self, e):
        if self._hotkeys:
            self._hotkeys.stop()
        self.s.save(self.p)
        super().closeEvent(e)
