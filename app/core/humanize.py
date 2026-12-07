"""'Make it sound human': keep AI-written text from reading like AI wrote it.

Two layers:
1. GUIDE is added to the writing assistant's instructions so it avoids the
   usual tells in the first place.
2. clean() is a rule-based pass over the result that removes or rewrites the
   tells that still slip through (stock openers and closers, buzzwords,
   em-dash habits, "not only... but also" filler).
"""
from __future__ import annotations

import re

GUIDE = (
    "\n\nWrite like a real person in a hurry, not like an AI assistant:\n"
    "- Plain, specific words. Short sentences mixed with longer ones.\n"
    "- No stock openers or closers (no 'I hope this email finds you well', 'I hope this helps', "
    "'Feel free to reach out', 'Let me know if you have any questions' unless the user said it).\n"
    "- Avoid: delve, tapestry, testament, seamless, leverage, robust, elevate, embark, "
    "navigate the complexities, in today's fast-paced world, it's important to note, rest assured.\n"
    "- No em dashes; use commas or full stops. No rhetorical questions. No lists of three for rhythm.\n"
    "- Don't summarise what you just said at the end. Don't add enthusiasm the user didn't express."
)

# Whole sentences that are pure filler: removed.
_FILLER_SENTENCES = [
    r"I hope (?:this|my) (?:e-?mail|message|note) finds you (?:well|in good health)[.!]?",
    r"I hope you(?:'re| are) (?:doing )?well[.!]?",
    r"I hope this helps[.!]?",
    r"(?:Please )?(?:feel free to|don't hesitate to) (?:reach out|contact (?:me|us)|get in touch)[^.!?\n]*[.!]?",
    r"Thank you for your (?:time and )?(?:attention|consideration)(?: to this matter)?[.!]?",
    r"It(?:'s| is) (?:important|worth) (?:to note|noting) that ",
    r"In today's (?:fast-paced|ever-changing|digital) world,? ",
    r"Rest assured,? ",
]

# Word swaps: buzzword -> plain word.
_SWAPS = {
    r"\bdelve into\b": "look at", r"\bdelve\b": "dig",
    r"\butili[sz]e\b": "use", r"\butili[sz]ing\b": "using",
    r"\bleverage\b": "use", r"\bleveraging\b": "using",
    r"\bseamless(?:ly)?\b": "smooth", r"\brobust\b": "solid",
    r"\bembark on\b": "start", r"\belevate\b": "improve",
    r"\bfacilitate\b": "help", r"\bcommence\b": "start",
    r"\bendeavou?r\b": "try", r"\bplethora of\b": "lots of",
    r"\ba testament to\b": "proof of", r"\btapestry of\b": "mix of",
    r"\bnavigate the complexities of\b": "handle",
    r"\bat this point in time\b": "now", r"\bin order to\b": "to",
    r"\bplease be advised that\b": "", r"\bkindly\b": "please",
}


def clean(text: str) -> str:
    t = text
    for pat in _FILLER_SENTENCES:
        t = re.sub(r"[ \t]*" + pat + r"[ \t]*", "", t, flags=re.I)
    for pat, rep in _SWAPS.items():
        t = re.sub(pat, lambda m, rep=rep: _match_case(m.group(0), rep), t, flags=re.I)
    # Em/en dashes used as pauses -> comma (keep number ranges like 9-5)
    t = re.sub(r"\s*[—–]\s*(?=\D)", ", ", t)
    # "not only X but also Y" -> "X and Y"
    t = re.sub(r"\bnot only (.+?),? but also\b", r"\1 and", t, flags=re.I)
    # tidy
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +([,.!?])", r"\1", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r"(^|\n)[ \t]*,\s*", r"\1", t)
    t = re.sub(r"(^|[.!?]\s+|\n)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t.strip()


def _match_case(src: str, rep: str) -> str:
    if not rep:
        return rep
    return rep[0].upper() + rep[1:] if src[:1].isupper() else rep
