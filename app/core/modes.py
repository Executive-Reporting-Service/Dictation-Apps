"""Modes: what happens to cleaned-up speech before it reaches the user.

A mode comes from the profile JSON:
  {"id": "email", "name": "Email", "icon": "✉", "hint": "...",
   "output": "paste" | "copy" | "window" | "save",
   "system": "<instructions for the local AI>",            (omit for plain dictation)
   "fallback": "<template using {text} and {first_line}>"}  (used when no local AI)
"""
from __future__ import annotations

from dataclasses import dataclass

from . import humanize as _h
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
    kind: str = "office"       # "office" (precise) or "creative" (natural writing): picks the model
    humanize: bool = True      # apply the "make it sound human" step

    @classmethod
    def from_dict(cls, d: dict) -> "Mode":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    @property
    def uses_ai(self) -> bool:
        return bool(self.system)


def run_mode(mode: Mode, text: str, llm: LocalLLM | None, context: str = "", humanize: bool = True) -> tuple[str, bool]:
    """Return (output_text, used_ai)."""
    if not mode.uses_ai or not text.strip():
        return text, False
    user = text if not context else f"{text}\n\n---\nContext / text to work from:\n{context}"
    if llm is not None and llm.available():
        try:
            sys_prompt = mode.system + (_h.GUIDE if humanize and mode.humanize else "")
            out = llm.generate(sys_prompt, user, mode.temperature)
            return (_h.clean(out) if humanize and mode.humanize else out), True
        except Exception:
            pass
    first = text.strip().split(".")[0].strip()
    return mode.fallback.format(text=text.strip(), first_line=first, context=context.strip()), False
