"""What the assistant already knows about you, so you never have to explain it again."""
from __future__ import annotations

from app import db, privacy


def about(user: dict, limit: int = 40) -> str:
    """The work profile and confirmed record as text, with contact details hidden."""
    p = db.profile(user["id"])
    lines = [f"Role: {p['role'] or 'not given'}", f"Company: {p['company'] or 'not given'}",
             f"What they do: {p['work'] or 'not given'}"]
    facts = db.facts(user["id"])[:limit]
    if facts:
        lines.append("Confirmed career record:")
        lines += [f"- (id {f['id']}, {f['kind']}) {f['text']}" for f in facts]
    return privacy.hide("\n".join(lines), user["name"])[0]
