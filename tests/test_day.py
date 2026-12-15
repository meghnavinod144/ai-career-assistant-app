"""The daily assistant: plans, calendars, briefings and notifications."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import ai, briefing, calendars, db, news, notify, plans
from tests.conftest import person

INDIA = ZoneInfo("Asia/Kolkata")
LINK = "https://calendar.google.com/calendar/ical/made-up/private-abc/basic.ics"


def day(ahead=0):
    return (plans.local_now(1).date() + timedelta(days=ahead)).isoformat()


def add(client, **extra):
    body = {"kind": "meeting", "title": "Client call", "day": day(), "time": "23:59"} | extra
    made = client.post("/api/plans", json=body)
    assert made.status_code == 200, made.text
    return made.json()["id"]


def ics(*events):
    inside = "".join(f"BEGIN:VEVENT\r\n{e}\r\nEND:VEVENT\r\n" for e in events)
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:test\r\n{inside}END:VCALENDAR\r\n".encode()


def test_plans_are_split_into_late_today_and_week(asha):
    add(asha, kind="deadline", title="Old", day=day(-2), time="")
    add(asha, kind="meeting", title="Past meeting", day=day(-2))
    add(asha, title="Now")
    add(asha, title="Soon", day=day(3))
    add(asha, title="Far", day=day(20))
    view = asha.get("/api/today").json()
    assert [[p["title"] for p in view[k]] for k in ("late", "today", "week")] == \
        [["Old"], ["Now"], ["Soon"]]


def test_impossible_days_are_refused(asha):
    for bad in ({"day": "2026-02-30"}, {"day": "soon"}, {"time": "25:00"}):
        body = {"kind": "task", "title": "x", "day": day()} | bad
        assert asha.post("/api/plans", json=body).status_code == 400


def test_nobody_can_reach_another_persons_plans(asha):
    plan = add(asha)
    ravi = person("Ravi", "ravi@example.com")
    assert ravi.get("/api/today").json()["today"] == []
    assert ravi.delete(f"/api/plans/{plan}").status_code == 404
    assert ravi.post(f"/api/plans/{plan}/done", json={"done": True}).status_code == 404
    assert ravi.post(f"/api/plans/{plan}/prepare", json={"notes": "hello"}).status_code == 404


def test_found_plans_need_real_words_and_are_not_saved(asha, fake):
    item = {"kind": "deadline", "title": "Report", "person": "", "day": day(2), "time": "",
            "notes": "", "quote": "send the report"}
    fake.answer = {"items": [item, item | {"quote": "book a flight"},
                             item | {"title": "Old", "day": "2020-01-01"}]}
    found = asha.post("/api/plans/find", json={"text": "Please send the report"}).json()
    assert [(f["title"], f["day"]) for f in found] == [("Report", day(2)), ("Old", "")]
    assert asha.get("/api/today").json()["week"] == []


def test_calendar_times_repeats_and_cancellations():
    content = ics(
        "UID:a\r\nSUMMARY:Standup\r\nDTSTART:20261214T043000Z\r\nRRULE:FREQ=DAILY;COUNT=3",
        "UID:b\r\nSUMMARY:Report due\r\nDTSTART;VALUE=DATE:20261216",
        "UID:c\r\nSUMMARY:Gone\r\nSTATUS:CANCELLED\r\nDTSTART:20261215T043000Z")
    got = calendars.read_events(content, INDIA, date(2026, 12, 15), date(2027, 1, 1))
    assert sorted((e["title"], e["day"], e["time"], e["kind"]) for e in got) == [
        ("Report due", "2026-12-16", "", "deadline"),
        ("Standup", "2026-12-15", "10:00", "meeting"),
        ("Standup", "2026-12-16", "10:00", "meeting")]
    with pytest.raises(calendars.CalendarProblem):
        calendars.read_events(b"<html>not a calendar</html>", INDIA, date.today(), date.today())


@pytest.mark.parametrize("link", [
    "http://calendar.google.com/a.ics", "https://127.0.0.1/a.ics", "https://localhost/a.ics",
    "https://calendar.google.com.evil.test/a.ics", "https://calendar.google.com:8020/a.ics",
    "https://calendar.google.com@evil.test/a.ics", "file:///etc/passwd"])
def test_only_real_calendar_addresses_are_opened(asha, link):
    assert asha.post("/api/calendars", json={"link": link}).status_code == 400


def test_calendar_link_is_secret_and_updates_keep_preparation(asha, monkeypatch):
    def event(title, ahead):
        start = day(ahead).replace("-", "")
        return f"UID:a\r\nSUMMARY:{title}\r\nDTSTART:{start}T180000"
    monkeypatch.setattr(calendars, "_download", lambda link: ics(event("Review", 1)))
    made = asha.post("/api/calendars", json={"name": "Work", "link": LINK})
    assert made.json()["events"] == 1 and "private-abc" not in made.text
    with db.connect() as conn:
        assert "private-abc" not in conn.execute("SELECT link FROM calendars").fetchone()[0]
        conn.execute("UPDATE plans SET prep='{}'")
    monkeypatch.setattr(calendars, "_download", lambda link: ics(event("Review moved", 2)))
    calendars.sync(made.json()["id"])
    with db.connect() as conn:
        rows = conn.execute("SELECT title,day,prep FROM plans").fetchall()
    assert [tuple(r) for r in rows] == [("Review moved", day(2), "{}")]

    def broken(link):
        raise calendars.CalendarProblem("no internet")
    monkeypatch.setattr(calendars, "_download", broken)
    calendars.sync(made.json()["id"])
    assert len(asha.get("/api/today").json()["week"]) == 1
    asha.delete(f"/api/calendars/{made.json()['id']}")
    assert asha.get("/api/today").json()["week"] == []


def test_briefing_still_works_when_the_ai_is_busy(asha, monkeypatch):
    add(asha)

    def busy(*args, **kwargs):
        raise ai.AIProblem("busy")
    monkeypatch.setattr(ai, "ask", busy)
    made = asha.post("/api/briefing").json()
    assert made["counts"]["meetings"] == 1 and made["problems"] == ["summary"]
    assert asha.get("/api/today").json()["briefing"]["counts"] == made["counts"]


def test_briefing_drops_invented_numbers_and_plans(asha, fake):
    plan = add(asha)
    fake.answer = {"summary": "You have 47 clients waiting.", "spoken": "You have 47 clients.",
                   "focus": [{"plan_id": plan, "why": "It's today."},
                             {"plan_id": 999, "why": "Made up."}]}
    made = asha.post("/api/briefing").json()
    assert made["summary"] == made["spoken"] == ""
    assert [f["plan_id"] for f in made["focus"]] == [plan]


def test_news_can_only_come_from_the_real_headlines(fake, monkeypatch):
    monkeypatch.setattr(news, "headlines", lambda t: [
        {"title": "New rule", "source": "Paper", "url": "https://news.google.com/1"}])
    fake.answer = {"picks": [{"headline": "New Rule", "line": "A new rule."},
                              {"headline": "Made up", "line": "Fake"}]}
    assert [n["url"] for n in news.choose(1, "rules", "", "English")] == \
        ["https://news.google.com/1"]


def test_each_person_gets_one_briefing_a_day_at_their_time(asha, monkeypatch):
    clock = {"now": datetime(2026, 12, 15, 7, 0, tzinfo=INDIA)}
    monkeypatch.setattr(plans, "local_now", lambda uid: clock["now"])
    body = {"timezone": "Asia/Kolkata", "brief_on": True, "brief_time": "08:00"}
    assert asha.post("/api/profile", json=body).status_code == 200
    assert briefing.due_users() == []
    clock["now"] = clock["now"].replace(hour=8, minute=3)
    assert [u["name"] for u in briefing.due_users()] == ["Asha Rao"]
    assert briefing.due_users() == []
    clock["now"] += timedelta(days=1)
    assert len(briefing.due_users()) == 1


def test_lock_screen_text_has_no_private_details():
    text = briefing.notice({"meetings": 1, "due": 2, "late": 0, "ready": 1})
    assert text == "1 meeting, 2 things due. Your preparation is ready."


def test_notifications_only_go_to_real_push_services(asha, monkeypatch):
    monkeypatch.setattr(notify, "send", lambda *a: 1)
    keys = {"p256dh": "x", "auth": "y"}
    for address, status in (("https://127.0.0.1/x", 400), ("https://evil.test/x", 400),
                            ("https://fcm.googleapis.com/fcm/send/x", 200)):
        got = asha.post("/api/notify/device", json={"endpoint": address, "keys": keys})
        assert got.status_code == status
    assert len(notify.public_key()) == 87


def test_twelve_hour_times_are_not_called_invented(asha, fake):
    add(asha, time="16:30")
    fake.answer = {"summary": "One call at 4:30.", "spoken": "Your call is at 4:30.", "focus": []}
    assert asha.post("/api/briefing").json()["spoken"] == "Your call is at 4:30."


def test_version_1_data_survives_the_upgrade(asha):
    with db.connect() as conn:
        conn.execute("UPDATE profiles SET role='Nurse'")
        for column in db.NEW_PROFILE_COLUMNS:
            conn.execute(f"ALTER TABLE profiles DROP COLUMN {column}")
    db.setup()
    db.setup()
    profile = asha.get("/api/me").json()["profile"]
    assert profile["role"] == "Nurse" and profile["brief_time"] == "08:00"


def test_one_story_from_two_papers_is_shown_once():
    first = "UK's CMA orders WhatsApp to allow other AI agents after it blocked Instinct"
    second = "British competition watchdog orders Meta to allow rival AI agents on WhatsApp"
    assert news.same_story(first, second)
    assert not news.same_story(first, "OpenAI introduces Skydive, expanding AI agents' access")
