"""Connect a calendar with its private link. The app can read it but never change it.

Google Calendar, Outlook and iCloud can each give a secret link to a live copy of a calendar.
Only those companies' addresses are allowed. Otherwise somebody could paste a link that makes our
server open private pages on its own network.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events
from cryptography.fernet import Fernet, InvalidToken

from app import db, plans

HOSTS = re.compile(r"(calendar\.google\.com|outlook\.live\.com|outlook\.office(365)?\.com|"
                   r"(p\d+-)?caldav\.icloud\.com|p\d+-calendars\.icloud\.com)", re.I)
MAX_BYTES = 6 * 1024 * 1024
DUE = re.compile(r"\b(deadline|due|submit|submission|last date)\b", re.I)


class CalendarProblem(ValueError):
    """The calendar can't be read. The message is safe to show to the person."""


def _box() -> Fernet:
    secret = os.getenv("CAREER_SESSION_SECRET")
    if not secret:
        raise CalendarProblem("Calendars need CAREER_SESSION_SECRET in the .env file.")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"calendar:{secret}".encode()).digest()))


def check_link(link: str) -> str:
    link = re.sub(r"^webcals?://", "https://", link.strip(), flags=re.I)
    parts = urlsplit(link)
    if parts.scheme != "https" or not HOSTS.fullmatch(parts.hostname or "") \
            or parts.port not in (None, 443) or parts.username:
        raise CalendarProblem("Use the private calendar link from Google, Outlook or iCloud.")
    return link


def _download(link: str) -> bytes:
    try:
        with httpx.stream("GET", link, timeout=25, follow_redirects=False,
                          headers={"User-Agent": "career-assistant/1.0"}) as response:
            if response.status_code != 200:
                raise CalendarProblem("That link didn't open. Copy the private link again.")
            content = b""
            for piece in response.iter_bytes():
                content += piece
                if len(content) > MAX_BYTES:
                    raise CalendarProblem("That calendar is too big to read.")
            return content
    except httpx.HTTPError as exc:
        raise CalendarProblem("I couldn't reach the calendar. I'll try again later.") from exc


def read_events(content: bytes, zone: ZoneInfo, start: date, end: date) -> list[dict]:
    """Turn calendar data into plans, with repeating events spread out over their days."""
    try:
        calendar = icalendar.Calendar.from_ical(content)
        repeating = {str(e.get("UID")) for e in calendar.walk("VEVENT")
                     if e.get("RRULE") or e.get("RDATE")}
        events = recurring_ical_events.of(calendar).between(start, end)
    except Exception as exc:  # calendar files in the wild break in many ways
        raise CalendarProblem("That link isn't a calendar I can read.") from exc
    found = {}
    for event in events[:600]:
        if str(event.get("STATUS", "")).upper() == "CANCELLED" or not event.get("DTSTART"):
            continue
        when = event["DTSTART"].dt
        timed = isinstance(when, datetime)
        if timed:
            when = when.astimezone(zone) if when.tzinfo else when.replace(tzinfo=zone)
        title = str(event.get("SUMMARY") or "Busy").strip()[:200]
        uid = str(event.get("UID") or title)
        # A one-off event keeps its key when it moves, so its preparation isn't lost.
        key = f"{uid}|{when.isoformat()}" if uid in repeating else uid
        notes = re.sub(r"<[^>]+>", " ", str(event.get("DESCRIPTION") or ""))
        found[key] = {"key": key[:500], "title": title, "day": when.strftime("%Y-%m-%d"),
                      "time": when.strftime("%H:%M") if timed else "",
                      "kind": "deadline" if DUE.search(title) else
                              "meeting" if timed else "event",
                      "notes": " ".join(notes.split())[:1500]}
    return list(found.values())


def sync(calendar_id: int) -> None:
    """Copy the next 30 days. If it fails, keep the old events and remember why."""
    with db.connect() as conn:
        cal = conn.execute("SELECT * FROM calendars WHERE id=?", (calendar_id,)).fetchone()
    if not cal:
        return
    now = plans.local_now(cal["user_id"])
    start = now.date()
    try:
        link = _box().decrypt(cal["link"].encode()).decode()
        events = read_events(_download(check_link(link)), now.tzinfo, start,
                             start + timedelta(days=31))
    except (CalendarProblem, InvalidToken) as exc:
        why = str(exc) or "Please connect this calendar again."
        with db.connect() as conn:
            conn.execute("UPDATE calendars SET problem=? WHERE id=?", (why, calendar_id))
        return
    with db.connect() as conn:
        keys = {e["key"] for e in events}
        for row in conn.execute("SELECT id,calendar_key FROM plans WHERE calendar_id=? AND "
                                "day>=?", (calendar_id, start.isoformat())).fetchall():
            if row["calendar_key"] not in keys:
                conn.execute("DELETE FROM plans WHERE id=?", (row["id"],))
        conn.executemany(
            "INSERT INTO plans (user_id,kind,title,notes,day,time,calendar_id,calendar_key,"
            "created_at) VALUES (:user,:kind,:title,:notes,:day,:time,:cal,:key,:now) "
            "ON CONFLICT(calendar_id,calendar_key) DO UPDATE SET title=excluded.title,"
            "day=excluded.day,time=excluded.time,kind=excluded.kind,"
            "notes=CASE WHEN plans.prep IS NULL THEN excluded.notes ELSE plans.notes END",
            [{**e, "user": cal["user_id"], "cal": calendar_id, "now": db.now()} for e in events])
        conn.execute("UPDATE calendars SET problem=NULL,checked_at=? WHERE id=?",
                     (db.now(), calendar_id))


def connect(user_id: int, name: str, link: str) -> dict:
    link = check_link(link)
    with db.connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM calendars WHERE user_id=?",
                        (user_id,)).fetchone()[0] >= 5:
            raise CalendarProblem("You can connect up to 5 calendars.")
        new = conn.execute("INSERT INTO calendars (user_id,name,link) VALUES (?,?,?)",
                           (user_id, name.strip() or "Calendar",
                            _box().encrypt(link.encode()).decode())).lastrowid
    sync(new)
    made = next(c for c in listing(user_id) if c["id"] == new)
    if made["problem"]:
        remove(user_id, new)
        raise CalendarProblem(made["problem"])
    return made


def listing(user_id: int) -> list[dict]:
    """The user's calendars, without their private links."""
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id,name,checked_at,problem,(SELECT COUNT(*) FROM plans WHERE "
            "calendar_id=calendars.id) AS events FROM calendars WHERE user_id=?", (user_id,))]


def remove(user_id: int, calendar_id: int) -> None:
    with db.connect() as conn:
        conn.execute("DELETE FROM calendars WHERE id=? AND user_id=?", (calendar_id, user_id))


def sync_user(user_id: int) -> None:
    for cal in listing(user_id):
        sync(cal["id"])
