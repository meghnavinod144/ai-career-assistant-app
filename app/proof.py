"""The "never invent" checks. Plain code, no AI, so they behave the same way every time."""
from __future__ import annotations

import re
import unicodedata

_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    # Keep letters (with their vowel signs, which Malayalam and Hindi need), digits, + and #.
    kept = (c if unicodedata.category(c)[0] in "LMN" or c in "+#" else " " for c in text)
    return " ".join("".join(kept).split())


def quote_is_in(quote: str, text: str) -> bool:
    """True only if the quoted words appear, in order, as whole words in the text."""
    wanted = _plain(quote)
    return bool(wanted) and f" {wanted} " in f" {_plain(text)} "


def numbers(text: str) -> set[str]:
    """Numbers in the text, with digits from other scripts (४, ൪) turned into 0-9."""
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.digit(c, None)
                   is not None else c for c in str(text or ""))
    return {n.replace(",", "").lstrip("0") or "0" for n in _NUMBER.findall(text)}


def new_numbers(output: str, *sources: str) -> list[str]:
    """Numbers in the output that none of the sources contain."""
    known = set().union(*(numbers(s) for s in sources)) if sources else set()
    parts = {p for n in known for p in re.split(r"[.:]", n)}
    return sorted(n for n in numbers(output) if n not in known | parts)
