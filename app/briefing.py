"""The morning briefing: what matters today, with the preparation already done.

Code decides what is in it. The AI only puts it into words. If the AI is busy, the person still
gets the full list.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from pydantic import BaseModel, Field

from app import ai, calendars, context, db, news, notify, plans, privacy, proof, speak

log = logging.getLogger("career.briefing")
AUTO_PREPARE = 2
_locks: dict[int, threading.Lock] = {}


class Focus(BaseModel):
    plan_id: int
    why: str = Field(description="One short sentence: why this needs attention today")


class Words(BaseModel):
    summary: str = Field(description="One or two short sentences about the day")
    focus: list[Focus] = Field(description="At most 3, most important first")
    spoken: str = Field(description="The briefing to be read aloud, under 150 words")


def prepare(user: dict, plan: dict, minutes: int = 2, language: str = "") -> dict:
    """Make the preparation for one meeting and keep it with the meeting."""
    language = language or db.profile(user["id"])["write_language"]
    who = " ".join(x for x in (plan["title"], plan["person"], plan["time"]) if x)
    prep = speak.prepare_meeting(user, who[:300], minutes, plan["notes"] or plan["title"], language)
    prep |= {"minutes": minutes, "language": language}
    with db.connect() as conn:
        conn.execute("UPDATE plans SET prep=?,notes=? WHERE id=? AND user_id=?",
                     (json.dumps(prep), plan["notes"], plan["id"], user["id"]))
    return prep


def _line(plan: dict) -> str:
    parts = [f"id {plan['id']}", plan["kind"], plan["day"], plan["time"] or "no time",
             plan["title"]]
    if plan["person"]:
        parts.append(f"with or for {plan['person']}")
    if plan["notes"]:
        parts.append(f"notes: {plan['notes'][:300]}")
    if plan["prep"]:
        parts.append("preparation is ready in the app")
    return " | ".join(parts)


def _write(user: dict, view: dict, language: str, now: datetime) -> dict:
    """Ask for the words, then drop anything that isn't in the user's own plans."""
    open_today = [p for p in view["today"] if not p["done"]]
    shown = {p["id"]: p for p in [*view["late"], *open_today, *view["week"]]}
    if not shown:
        return {"summary": "", "focus": [], "spoken": "", "words_ok": True}
    data = "\n".join(f"{title}:\n" + ("\n".join(_line(p) for p in group) or "nothing")
                     for title, group in (("LATE", view["late"]), ("TODAY", open_today),
                                          ("LATER THIS WEEK", view["week"])))
    hidden, found = privacy.hide(data, user["name"])
    task = f"""Write the user's morning briefing in {language}, like a calm, helpful colleague.
Cover what is late, then today in time order, then anything this week that needs work before its
day. Don't list everything; say what matters. Mention ready preparation. Use only these plans. Do
not add advice about things that aren't there, and don't connect one plan to another unless the
plans themselves do. The focus must include what is late or due today before
anything else. Say days by name, not as dates, and times the way people say them, such as 4:30 PM.
{plans.calendar_help(now)}"""
    words: Words = ai.ask(user["id"], task, f"{context.about(user, 10)}\n\n{hidden}", Words)
    clean = [privacy.restore(t, found) for t in (words.summary, words.spoken)]
    facts = re.sub(r"(?m)^id \d+ ", "", data) + now.strftime("%d %H:%M %Y") + view["day"]
    # 24-hour times may be spoken as 12-hour ones, and groups may be counted aloud.
    hours = " ".join(f"{int(p['time'][:2]) % 12 or 12}{p['time'][2:]}"
                     for p in shown.values() if p["time"])
    counts = " ".join(map(str, range(len(shown) + 1)))
    if any(proof.new_numbers(t, facts, hours, counts) for t in clean):
        log.warning("A briefing had a number that isn't in the plans, so its words were dropped")
        clean = ["", ""]
    focus = [{"plan_id": f.plan_id, "why": privacy.restore(f.why, found)} for f in words.focus
             if f.plan_id in shown and not proof.new_numbers(f.why, facts, hours, counts)]
    return {"summary": clean[0], "spoken": clean[1], "focus": focus[:3],
            "words_ok": bool(clean[1])}


def make(user: dict) -> dict:
    """Make (or remake) today's briefing. Every AI step may fail without losing the rest."""
    with _locks.setdefault(user["id"], threading.Lock()):
        uid, p = user["id"], db.profile(user["id"])
        calendars.sync_user(uid)
        now = plans.local_now(uid)
        view, problems = plans.day_view(uid), []
        may_use_ai = bool(p["agreed_at"])
        waiting = [m for m in view["today"] if m["kind"] == "meeting" and not m["prep"]
                   and not m["done"] and len(m["notes"].split()) >= 4
                   and m["time"] >= now.strftime("%H:%M")]
        pool = ThreadPoolExecutor(AUTO_PREPARE + 1)
        prepared = [(m, pool.submit(prepare, user, m))
                    for m in (waiting[:AUTO_PREPARE] if may_use_ai else [])]
        found = pool.submit(news.choose, uid, p["news_topics"], f"{p['role']}. {p['work']}",
                            p["read_language"]) if may_use_ai and p["news_topics"] else None
        pool.shutdown(wait=False)
        for meeting, job in prepared:
            try:
                meeting["prep"] = job.result()
            except ai.AIProblem:
                problems.append("preparation")
        words = {"summary": "", "focus": [], "spoken": "", "words_ok": False}
        items = []
        if may_use_ai:
            try:
                words = _write(user, view, p["read_language"], now)
            except ai.AIProblem:
                problems.append("summary")
            try:
                items = found.result() if found else []
            except ai.AIProblem:
                problems.append("news")
        lines = [n["line"].rstrip(" .।") + "." for n in items]
        spoken = " ".join(filter(None, [words["spoken"], *lines]))
        content = words | {"spoken": spoken, "news": items, "problems": problems,
                           "counts": counts(view)}
        with db.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO briefings VALUES (?,?,?,NULL,?)",
                         (uid, view["day"], json.dumps(content), db.now()))
        return content


def counts(view: dict) -> dict:
    today = [p for p in view["today"] if not p["done"]]
    return {"meetings": sum(p["kind"] in ("meeting", "event") for p in today),
            "due": sum(p["kind"] in ("deadline", "promise", "task") for p in today),
            "late": len(view["late"]), "ready": sum(bool(p["prep"]) for p in today)}


def read(user_id: int) -> dict | None:
    day = plans.local_now(user_id).date().isoformat()
    with db.connect() as conn:
        row = conn.execute("SELECT content,created_at FROM briefings WHERE user_id=? AND day=?",
                           (user_id, day)).fetchone()
    return json.loads(row["content"]) | {"made_at": row["created_at"]} if row else None


def audio(user: dict) -> bytes:
    """The spoken briefing. It's made once a day and kept, to save the free AI limit."""
    day = plans.local_now(user["id"]).date().isoformat()
    with db.connect() as conn:
        row = conn.execute("SELECT content,audio FROM briefings WHERE user_id=? AND day=?",
                           (user["id"], day)).fetchone()
    text = json.loads(row["content"])["spoken"] if row else ""
    if not text:
        raise ValueError("There's nothing to read aloud today.")
    if row["audio"]:
        return row["audio"]
    sound = ai.say_aloud(user["id"], text[:2500])
    with db.connect() as conn:
        conn.execute("UPDATE briefings SET audio=? WHERE user_id=? AND day=? AND content=?",
                     (sound, user["id"], day, row["content"]))
    return sound


def notice(c: dict) -> str:
    """The lock-screen text. Only counts, because other people can see a lock screen."""
    parts = [f"{n} {one if n == 1 else many}" for n, one, many in (
        (c["meetings"], "meeting", "meetings"), (c["due"], "thing due", "things due"),
        (c["late"], "late", "late")) if n]
    text = ", ".join(parts) or "Nothing planned today"
    return f"{text}. {'Your preparation is ready.' if c['ready'] else 'Tap to see your day.'}"


def due_users() -> list[dict]:
    """People whose briefing time has come today. Each is claimed once, so nobody gets two."""
    ready = []
    with db.connect() as conn:
        rows = conn.execute("SELECT u.id,u.email,u.full_name AS name,p.brief_time,p.last_brief "
                            "FROM users u JOIN profiles p ON p.user_id=u.id WHERE p.brief_on=1"
                            ).fetchall()
    for row in rows:
        now = plans.local_now(row["id"])
        day = now.date().isoformat()
        if row["last_brief"] == day or now.strftime("%H:%M") < row["brief_time"]:
            continue
        with db.connect() as conn:
            claimed = conn.execute("UPDATE profiles SET last_brief=? WHERE user_id=? AND "
                                   "(last_brief IS NULL OR last_brief<>?)",
                                   (day, row["id"], day)).rowcount
        if claimed:
            ready.append({k: row[k] for k in ("id", "email", "name")})
    return ready


def run_due() -> int:
    def one(user: dict) -> None:
        try:
            notify.send(user["id"], "Your day is ready", notice(make(user)["counts"]))
        except Exception:  # one person's problem must not stop the others
            log.exception("Briefing failed for user %s", user["id"])

    users = due_users()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, users))
    return len(users)
