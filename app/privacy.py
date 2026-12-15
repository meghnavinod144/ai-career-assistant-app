"""Hide contact details before any text goes to the AI, and put them back afterwards.

It finds emails, web links, phone numbers and the user's own name. It can't recognise every
private detail (a colleague's name, a client, a postal address), so the app also warns people.
"""
from __future__ import annotations

import re

_PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("LINK", re.compile(
        r"(?:https?://|www\.)[^\s,;)]+|\b(?:linkedin|github)\.com/[^\s,;)]+", re.I)),
    ("PHONE", re.compile(r"(?<![\w/])\+?\d[\d\s().-]{8,16}\d(?![\w/])")),
]


def hide(text: str, name: str = "") -> tuple[str, dict[str, str]]:
    """Return the text with private details replaced, plus the list needed to restore them."""
    found: dict[str, str] = {}

    def swap(label: str, value: str) -> str:
        for token, original in found.items():
            if original == value:
                return token
        token = f"[{label}_{sum(t.startswith(f'[{label}_') for t in found) + 1}]"
        found[token] = value
        return token

    for label, pattern in _PATTERNS:
        def replace(match: re.Match, label: str = label) -> str:
            value = match.group(0)
            if label == "PHONE" and not 10 <= sum(c.isdigit() for c in value) <= 14:
                return value
            return swap(label, value)
        text = pattern.sub(replace, text)
    if len(name.strip()) >= 3:
        text = re.sub(rf"\b{re.escape(name.strip())}\b", lambda m: swap("NAME", m.group(0)),
                      text, flags=re.I)
    return text, found


def restore(text: str, found: dict[str, str]) -> str:
    for token, value in found.items():
        text = text.replace(token, value)
    return text
