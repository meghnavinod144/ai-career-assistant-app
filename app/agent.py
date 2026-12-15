"""The chat agent. It chooses which tools to use; our code runs them, for this user only.

It can look things up and suggest saving something. It can't save, send or apply by itself.
"""
from __future__ import annotations

from app import ai, context, db, jobs, plans, privacy

KINDS = ["work", "project", "skill", "education", "achievement"]
TASK = """You are the user's career and work assistant. Help with work conversations, meetings,
interviews, resumes, learning and jobs. For anything else, help briefly if it's harmless.
Reply in the language the user writes in, unless they ask for another. Be brief and practical:
give the finished words or the answer first. When you practise an interview, ask one question at
a time and give honest feedback. If the user tells you about finished work, a result or a new
skill worth keeping, call suggest_saving once. If they mention a meeting, deadline or promise with
a day, call suggest_reminder once. Never say something is saved; the user decides that
with a button. Don't claim to have sent or applied for
anything.

WHAT YOU KNOW ABOUT THE USER
"""


def _tool(description: str, **properties) -> dict:
    return {"description": description, "parameters": {
        "type": "object", "properties": properties, "required": list(properties)}}


def reply(user: dict, text: str) -> dict:
    uid, suggestions, reminders = user["id"], [], []
    hidden, found = privacy.hide(text, user["name"])

    def search_record(words: str) -> list[str]:
        wanted = [w for w in words.lower().split() if len(w) > 2]
        rows = [f for f in db.facts(uid) if any(w in f["text"].lower() for w in wanted)]
        return [privacy.hide(f["text"], user["name"])[0] for f in rows[:15]] or ["Nothing found."]

    def list_jobs(words: str) -> list[dict] | str:
        wanted = words.lower().split()
        rows = [j for j in jobs.shortlist(uid, 200)
                if all(w in f"{j['title']} {j['company']} {j['location']}".lower()
                       for w in wanted)]
        return [{k: j[k] for k in ("title", "company", "location", "min_years", "url")}
                for j in rows[:8]] or "No matching jobs in today's list."

    def suggest_saving(kind: str, fact: str) -> str:
        if kind not in KINDS or not fact.strip():
            return "Use a valid kind and some text."
        suggestions.append({"kind": kind, "text": privacy.restore(fact.strip()[:400], found)})
        return "The user now sees a Save button. It is not saved yet."

    def my_plans(days: int) -> dict:
        view = plans.day_view(uid, max(1, min(int(days), 30)))
        return {k: [{f: privacy.hide(str(p[f]), user["name"])[0] for f in (
            "kind", "title", "person", "day", "time", "notes")} for p in view[k][:25]]
            for k in ("late", "today", "week")}

    def suggest_reminder(kind: str, title: str, person: str, day: str, time: str) -> str:
        today = plans.local_now(uid).date().isoformat()
        if kind not in plans.KINDS or not plans.valid_day(day) or day < today \
                or (time and not plans.valid_time(time)) or not title.strip():
            return "Use a valid kind, a title and a day from today on (YYYY-MM-DD, HH:MM)."
        reminders.append({"kind": kind, "title": privacy.restore(title.strip()[:200], found),
                          "person": privacy.restore(person[:100], found), "day": day,
                          "time": time})
        return "The user now sees an Add button. It is not added yet."

    string = {"type": "string"}
    tools = {
        "search_record": (_tool("Search the user's whole confirmed career record.",
                                words=string), search_record),
        "list_jobs": (_tool("Search today's job list, already filtered to the user's settings. "
                            "Pass an empty string for all.", words=string), list_jobs),
        "suggest_saving": (_tool("Offer to save one fact, in English, using only what the user "
                                 "just said. Don't add an employer or result they didn't say.",
                                 kind={"type": "string", "enum": KINDS},
                                 fact=string), suggest_saving),
        "my_plans": (_tool("The user's meetings, deadlines, promises and tasks for the next "
                           "days.", days={"type": "integer"}), my_plans),
        "suggest_reminder": (_tool("Offer to add one plan. Use empty strings for an unknown "
                                   "person or time.",
                                   kind={"type": "string", "enum": list(plans.KINDS)},
                                   title=string, person=string, day=string, time=string),
                             suggest_reminder),
    }
    with db.connect() as conn:
        past = conn.execute("SELECT speaker,text FROM messages WHERE user_id=? "
                            "ORDER BY id DESC LIMIT 16", (uid,)).fetchall()[::-1]
    history = [(m["speaker"], privacy.hide(m["text"], user["name"])[0]) for m in past]
    while history and history[0][0] != "user":
        history.pop(0)
    help_text = plans.calendar_help(plans.local_now(uid))
    answer = ai.run_agent(uid, f"{TASK}<data>\n{context.about(user)}\n</data>\n{help_text}",
                          [*history, ("user", hidden)], tools)
    answer = privacy.restore(answer, found)
    with db.connect() as conn:
        conn.executemany("INSERT INTO messages (user_id,speaker,text,created_at) VALUES (?,?,?,?)",
                         [(uid, "user", text, db.now()), (uid, "assistant", answer, db.now())])
    return {"text": answer, "suggestions": suggestions[:2], "reminders": reminders[:2]}
