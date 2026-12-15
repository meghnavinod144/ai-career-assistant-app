"""Your meetings, deadlines, promises and tasks, each with a day in your own time zone."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field

from app import ai, db, privacy, proof

KINDS = ("meeting", "event", "deadline", "promise", "task")


def local_now(user_id: int) -> datetime:
    try:
        return datetime.now(ZoneInfo(db.profile(user_id)["timezone"]))
    except (ZoneInfoNotFoundError, ValueError):
        return datetime.now(ZoneInfo("UTC"))


def valid_day(day: str) -> bool:
    try:
        return date.fromisoformat(day).isoformat() == day
    except (ValueError, TypeError):
        return False


def valid_time(time: str) -> bool:
    return bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time or ""))


def calendar_help(now: datetime) -> str:
    """A small table of real dates, because AI often gets 'next Tuesday' wrong on its own."""
    days = [now.date() + timedelta(days=i) for i in range(15)]
    names = {0: " (today)", 1: " (tomorrow)"}
    return (f"It is now {now:%H:%M} on {now:%A} {now:%Y-%m-%d}. Dates you can use:\n"
            + "\n".join(f"{d:%A} = {d.isoformat()}{names.get(i, '')}"
                        for i, d in enumerate(days)))


def add(user_id: int, kind: str, title: str, day: str, time: str = "", person: str = "",
        notes: str = "") -> int:
    if kind not in KINDS or not valid_day(day) or (time and not valid_time(time)):
        raise ValueError("Choose a real day and time.")
    with db.connect() as conn:
        return conn.execute(
            "INSERT INTO plans (user_id,kind,title,person,notes,day,time,created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (user_id, kind, title.strip(), person.strip(), notes.strip(), day, time,
             db.now())).lastrowid


def _row(row) -> dict:
    plan = {k: row[k] for k in ("id", "kind", "title", "person", "notes", "day", "time", "done")}
    return plan | {"prep": json.loads(row["prep"]) if row["prep"] else None,
                   "from_calendar": row["calendar_id"] is not None}


def get(user_id: int, plan_id: int) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM plans WHERE id=? AND user_id=?",
                           (plan_id, user_id)).fetchone()
    return _row(row) if row else None


def day_view(user_id: int, ahead: int = 7) -> dict:
    """Split plans into today, the coming week, and things that are late."""
    today = local_now(user_id).date()
    with db.connect() as conn:
        rows = [_row(r) for r in conn.execute(
            "SELECT * FROM plans WHERE user_id=? AND day<=? AND (day>=? OR (done=0 AND kind IN "
            "('deadline','promise','task') AND calendar_id IS NULL AND day>=?)) "
            "ORDER BY day, time='', time, id",
            (user_id, (today + timedelta(days=ahead)).isoformat(), today.isoformat(),
             (today - timedelta(days=30)).isoformat()))]
    now = today.isoformat()
    return {"day": now, "late": [p for p in rows if p["day"] < now],
            "today": [p for p in rows if p["day"] == now],
            "week": [p for p in rows if p["day"] > now and not p["done"]]}


class Found(BaseModel):
    kind: str = Field(description="meeting, event, deadline, promise (the user will do something "
                                  "for someone) or task")
    title: str = Field(description="A short title in the language of the text")
    person: str = Field(description="Who it is with or for, or empty")
    day: str = Field(description="YYYY-MM-DD from the list of dates, or empty if not given")
    time: str = Field(description="HH:MM in 24-hour time, or empty if not given")
    notes: str = Field(description="What will be discussed or is needed, only if given")
    quote: str = Field(description="Exact words from the text that show this")


class AllFound(BaseModel):
    items: list[Found]


def clean(items: list[Found], text: str, today: str) -> list[dict]:
    """Keep only items the text really mentions. Wrong dates are emptied for the user to fill."""
    kept = []
    for i in items[:10]:
        if i.kind not in KINDS or not i.title.strip() or not proof.quote_is_in(i.quote, text):
            continue
        day = i.day if valid_day(i.day) and i.day >= today else ""
        kept.append({"kind": i.kind, "title": i.title.strip()[:200], "person": i.person[:100],
                     "day": day, "time": i.time if valid_time(i.time) else "",
                     "notes": i.notes[:1000]})
    return kept


def read_text(user: dict, text: str) -> list[dict]:
    """Find plans in something the user typed, said or pasted. Nothing is saved yet."""
    now = local_now(user["id"])
    hidden, found = privacy.hide(text, user["name"])
    result: AllFound = ai.ask(
        user["id"], "Find the meetings, events, deadlines, promises and tasks that matter to the "
        "user in this text, which may be a note or a message somebody sent them. Don't guess a "
        f"day or time that isn't given.\n{calendar_help(now)}", hidden, AllFound)
    items = clean(result.items, hidden, now.date().isoformat())
    mine = {user["name"].casefold(), user["name"].split()[0].casefold()}
    plans = [{k: privacy.restore(v, found) for k, v in i.items()} for i in items]
    # "Hi Asha, can we meet?" doesn't mean Asha is meeting herself.
    return [p | {"person": "" if p["person"].casefold() in mine else p["person"]} for p in plans]
