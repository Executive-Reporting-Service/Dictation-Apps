"""Text clean-up after Bark: fillers, spoken punctuation, voice commands, word list."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

FILLERS = r"(?:\b(?:u+m+|u+h+|e+r+m*|hmm+|mm+|uh-huh|you know|i mean)\b|,?\s*\blike,)"

# Spoken punctuation / layout. Order matters: longer phrases first.
SPOKEN = [
    (r"\bnew paragraph\b", "\n\n"),
    (r"\b(?:new line|next line)\b", "\n"),
    (r"\bfull stop\b|\bperiod\b", "."),
    (r"\bcomma\b", ","),
    (r"\bquestion mark\b", "?"),
    (r"\bexclamation (?:mark|point)\b", "!"),
    (r"\bcolon\b", ":"),
    (r"\bsemicolon\b", ";"),
    (r"\b(?:open quote|quote)\b", '"'),
    (r"\b(?:close quote|end quote|unquote)\b", '"'),
    (r"\bopen paren(?:thesis)?\b", "("),
    (r"\bclose paren(?:thesis)?\b", ")"),
    (r"\b(?:dash|hyphen)\b", "-"),
    (r"\bbullet point\b", "\n- "),
]

SCRATCH = re.compile(r"[^.!?\n]*\b(?:scratch that|delete that)\b[.!?,]?\s*", re.I)


@dataclass
class Options:
    remove_fillers: bool = True
    spoken_punctuation: bool = True
    voice_commands: bool = True
    capitalize: bool = True
    glossary: dict[str, str] = field(default_factory=dict)   # heard -> written


@dataclass
class Result:
    text: str
    command: str | None = None     # e.g. "send", "copy", "clear" for the UI to act on


TRAILING_COMMANDS = {
    "send it": "send", "press enter": "send",
    "copy that": "copy", "copy it": "copy",
    "clear that": "clear", "start over": "clear",
}


def process(raw: str, opts: Options | None = None) -> Result:
    opts = opts or Options()
    text = raw.strip()
    command = None

    if opts.voice_commands:
        low = text.lower().rstrip(" .!?")
        for phrase, cmd in TRAILING_COMMANDS.items():
            if low.endswith(phrase):
                command = cmd
                text = text[: len(low) - len(phrase)].rstrip(" ,.")
                break
        text = SCRATCH.sub("", text)

    if opts.remove_fillers:
        text = re.sub(FILLERS + r"[,.]?\s*", " ", text, flags=re.I)

    if opts.spoken_punctuation:
        for pat, rep in SPOKEN:
            text = re.sub(r"[ ,]*" + pat + r"[ ,.]*" if rep in ".,?!:;" else pat, rep + (" " if rep in ".,?!:;" else ""),
                          text, flags=re.I)

    for heard, written in opts.glossary.items():
        if heard.strip():
            text = re.sub(r"\b" + re.escape(heard) + r"\b", written, text, flags=re.I)

    text = _tidy(text)
    if opts.capitalize:
        text = _capitalize(text)
    return Result(text=text, command=command)


def _tidy(t: str) -> str:
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" +([.,?!:;)])", r"\1", t)
    t = re.sub(r"\( +", "(", t)
    t = re.sub(r"([.,?!:;])(?=[^\s\d\"')\]])", r"\1 ", t)
    t = re.sub(r"([.?!])[.,]+", r"\1", t)
    t = re.sub(r",{2,}", ",", t)
    t = re.sub(r" *\n *", "\n", t)
    return t.strip(" ,\n")


def _capitalize(t: str) -> str:
    t = re.sub(r"(^(?:- )?|[.?!]\s+|\n\s*(?:- )?)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return re.sub(r"\bi\b", "I", t)


def parse_glossary(text: str) -> dict[str, str]:
    """Lines like `heard => written` (or `heard = written`)."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sep = "=>" if "=>" in line else ("=" if "=" in line else None)
        if sep:
            a, b = line.split(sep, 1)
            if a.strip():
                out[a.strip()] = b.strip()
    return out
