"""Up to three pieces of news for the user's field.

The AI only sees headlines and may only choose from that list, so every item has a real link.
The feed is for personal, non-commercial use; choose a licensed source before a public launch.
"""
from __future__ import annotations

import logging
import re

import httpx
from defusedxml import ElementTree
from pydantic import BaseModel, Field

from app import ai

log = logging.getLogger("career.news")


def _same(title: str) -> str:
    return re.sub(r"\W+", " ", title).strip().casefold()


def same_story(a: str, b: str) -> bool:
    """Two papers often report one story, so compare the longer words in their headlines."""
    one, two = ({w for w in t.lower().split() if len(w) > 3} for t in (a, b))
    return len(one & two) >= 0.4 * max(1, min(len(one), len(two)))


class Pick(BaseModel):
    headline: str = Field(description="The chosen headline, copied exactly")
    line: str = Field(description="A full, natural sentence in your own words, saying only what "
                                  "the headline says")


class Picks(BaseModel):
    picks: list[Pick]


def headlines(topics: str) -> list[dict]:
    found, seen = [], set()
    for topic in [t.strip() for t in re.split(r"[,;\n]", topics) if t.strip()][:3]:
        try:
            reply = httpx.get("https://news.google.com/rss/search", timeout=20, params={
                "q": f"{topic} when:1d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
            reply.raise_for_status()
            items = ElementTree.fromstring(reply.content).findall(".//item")
        except (httpx.HTTPError, ElementTree.ParseError) as exc:
            log.warning("News failed: %s", type(exc).__name__)
            continue
        for item in items[:15]:
            title, link = item.findtext("title") or "", item.findtext("link") or ""
            if title and link.startswith("https://news.google.com/") and title not in seen:
                seen.add(title)
                headline, _, source = title.rpartition(" - ")
                found.append({"title": headline or title, "source": source, "url": link})
    return found


def choose(user_id: int, topics: str, about: str, language: str) -> list[dict]:
    found = headlines(topics)
    if not found:
        return []
    listing = "\n".join(h["title"] for h in found)
    result: Picks = ai.ask(
        user_id, "Choose at most 3 headlines this person would truly want to know for their work "
        "today: real changes, launches, rules or events in their field. Skip opinion, adverts, "
        "predictions, lists of trends or tips, share prices and repeats of one story. Choose none "
        "if nothing matters. You only know "
        "the headline, so add no detail. Report it as news about the world: never say or guess "
        "that this person uses, owns or is affected by something, and don't write 'you' or "
        f"'your'. Write each line in {language}.",
        f"THE PERSON\n{about}\nTopics: {topics}\n\nHEADLINES\n{listing}", Picks)
    # Matched by the headline itself. With numbers, the AI sometimes miscounted a long list and
    # put a sentence next to the wrong article.
    by_title = {_same(h["title"]): h for h in found}
    chosen = {_same(p.headline): p.line for p in result.picks if _same(p.headline) in by_title}
    kept = []
    for title, line in chosen.items():
        if not any(same_story(title, _same(k["title"])) for k in kept):
            kept.append(by_title[title] | {"line": line})
    return kept[:3]
