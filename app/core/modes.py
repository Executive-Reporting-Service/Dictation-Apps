"""Modes: what happens to cleaned-up speech before it reaches the user.

A mode comes from the profile JSON:
  {"id": "email", "name": "Email", "icon": "✉", "hint": "...",
   "output": "paste" | "copy" | "window" | "save",
   "system": "<instructions for the local AI>",            (omit for plain dictation)
   "fallback": "<template using {text} and {first_line}>"}  (used when no local AI)
"""
from __future__ import annotations

from dataclasses import dataclass

from .llm import LocalLLM


@dataclass
class Mode:
    id: str
    name: str
    icon: str = ""
    hint: str = ""
    output: str = "paste"
    system: str | None = None
    fallback: str = "{text}"
    temperature: float = 0.4
    context: str = "none"      # "clipboard": also send what's on the clipboard (e.g. an email to reply to)

    @classmethod
    def from_dict(cls, d: dict) -> "Mode":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    @property
    def uses_ai(self) -> bool:
        return bool(self.system)


def run_mode(mode: Mode, text: str, llm: LocalLLM | None, context: str = "") -> tuple[str, bool]:
    """Return (output_text, used_ai)."""
    if not mode.uses_ai or not text.strip():
        return text, False
    user = text if not context else f"{text}\n\n---\nContext / text to work from:\n{context}"
    if llm is not None and llm.available():
        try:
            return llm.generate(mode.system, user, mode.temperature), True
        except Exception:
            pass
    first = text.strip().split(".")[0].strip()
    return mode.fallback.format(text=text.strip(), first_line=first, context=context.strip()), False
