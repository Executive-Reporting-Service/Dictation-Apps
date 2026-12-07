"""Profiles (ERS / Whiskers) and per-user settings."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .modes import Mode

PROFILE_DIR = Path(__file__).resolve().parent.parent / "profiles"


@dataclass
class Profile:
    id: str
    app_name: str
    tagline: str
    data_folder: str            # under %LOCALAPPDATA%
    accent: str
    accent_text: str
    background: str
    prefer_clean_model: bool
    library_name: str | None    # e.g. "Story library" for Whiskers
    library_folder: str | None  # under Documents
    modes: list[Mode]
    default_glossary: str = ""

    @classmethod
    def load(cls, pid: str) -> "Profile":
        d = json.loads((PROFILE_DIR / f"{pid}.json").read_text(encoding="utf-8"))
        d["modes"] = [Mode.from_dict(m) for m in d["modes"]]
        return cls(**d)

    @property
    def home(self) -> Path:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        return Path(base) / self.data_folder

    @property
    def models_root(self) -> Path:
        return self.home / "models"

    @property
    def library(self) -> Path | None:
        if not self.library_folder:
            return None
        return Path.home() / "Documents" / self.library_folder


@dataclass
class Settings:
    model: str = ""                 # bark variant folder name; "" = best installed
    device: str = "auto"            # auto | cuda | cpu
    llm_model: str = ""             # office/precise writing model; "" = pick from hardware
    llm_creative: str = ""          # creative writing model; "" = pick from hardware
    humanize: bool = True           # "make it sound human" on writing modes
    hotkey: str = "<ctrl>+<alt>+<space>"
    hold_to_talk: bool = True
    mode: str = "dictate"
    mic: int | None = None
    remove_fillers: bool = True
    spoken_punctuation: bool = True
    voice_commands: bool = True
    glossary: str = ""
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, profile: Profile) -> "Settings":
        p = profile.home / "settings.json"
        s = cls(glossary=profile.default_glossary)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8-sig"))  # tolerate a BOM from PowerShell
                for k, v in data.items():
                    if k in cls.__dataclass_fields__:
                        setattr(s, k, v)
            except Exception:
                pass
        return s

    def save(self, profile: Profile) -> None:
        profile.home.mkdir(parents=True, exist_ok=True)
        (profile.home / "settings.json").write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
