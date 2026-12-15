"""The web server: every address the website can call."""
from __future__ import annotations

import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import available_timezones

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import (
    accounts,
    agent,
    ai,
    auth,
    briefing,
    calendars,
    db,
    jobs,
    notify,
    plans,
    resume,
    speak,
)

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DIST = ROOT / "web" / "dist"
MAX_UPLOAD = 8 * 1024 * 1024
AUDIO = {"audio/webm", "audio/mp4", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mpeg",
         "audio/aac"}


def _daily_jobs() -> None:
    while True:
        try:
            if jobs.is_stale():
                jobs.refresh()
        except Exception:  # a bad day for one feed must never stop the server
            jobs.log.exception("Daily job collection failed")
        time.sleep(60 * 60)


def _every_minute() -> None:
    """Make briefings when they're due, and look at connected calendars every half hour."""
    minute = 0
    while True:
        try:
            briefing.run_due()
            if minute % 30 == 0:
                with db.connect() as conn:
                    ids = [r[0] for r in conn.execute("SELECT id FROM calendars")]
                for calendar_id in ids:
                    calendars.sync(calendar_id)
        except Exception:
            briefing.log.exception("The scheduler had a problem")
        minute += 1
        time.sleep(60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.setup()
    for name in auth.missing_settings():
        briefing.log.error("Sign-up is closed: %s is not set", name)
    if os.getenv("CAREER_JOBS_AUTO", "1") != "0":
        threading.Thread(target=_daily_jobs, daemon=True).start()
    if os.getenv("CAREER_CLOCK", "1") != "0":
        threading.Thread(target=_every_minute, daemon=True).start()
    yield


app = FastAPI(title="AI Career Assistant", lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url=None)


@app.middleware("http")
async def protect(request: Request, call_next):
    # Other websites can't add this header, so they can't make requests in the user's name.
    if request.url.path.startswith("/api/") and request.method != "GET" \
            and request.headers.get("x-career-app") != "1":
        return JSONResponse({"detail": "This request didn't come from the app."}, 403)
    if int(request.headers.get("content-length") or 0) > MAX_UPLOAD + 100_000:
        return JSONResponse({"detail": "That file is too big. The limit is 8 MB."}, 413)
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin", "Permissions-Policy": "microphone=(self), camera=()",
        "Content-Security-Policy": "default-src 'self'; media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"})
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# The phone apps run at these two fixed addresses. No cookies are allowed from them.
app.add_middleware(CORSMiddleware, allow_origins=["https://localhost", "capacitor://localhost"],
                   allow_methods=["GET", "POST", "PUT", "DELETE"], max_age=600,
                   allow_headers=["Authorization", "Content-Type", "X-Career-App",
                                  "X-Career-Phone"])


@app.exception_handler(ai.AIProblem)
async def ai_problem(_: Request, exc: ai.AIProblem):
    return JSONResponse({"detail": str(exc)}, 503)


@app.exception_handler(ValueError)
async def bad_value(_: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)[:200]}, 400)


# --- Accounts ---------------------------------------------------------------------------------

def signed_in(request: Request) -> dict:
    email = auth.read_session(auth.token_from(request.headers, request.cookies))
    user = accounts.find(email) if email else None
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


User = Annotated[dict, Depends(signed_in)]


def may_use_ai(user: User) -> dict:
    if not db.profile(user["id"])["agreed_at"]:
        raise HTTPException(403, "Please read and accept the privacy note first.")
    return user


AIUser = Annotated[dict, Depends(may_use_ai)]


class SignUp(BaseModel):
    name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    invite: str = Field(default="", max_length=100)


class SignIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


def _start(request: Request, response: Response, user: dict) -> dict:
    person = {"name": user["name"], "email": user["email"]}
    if request.headers.get("x-career-phone") == "1":
        return person | {"token": auth.make_session(user["email"])}
    response.set_cookie(auth.COOKIE, auth.make_session(user["email"]), httponly=True,
                        samesite="strict", max_age=auth.SESSION_SECONDS,
                        secure=request.url.scheme == "https"
                        or request.headers.get("x-forwarded-proto") == "https")
    return person


def _guard(request: Request) -> str:
    client = auth.visitor(request.headers, request.client.host if request.client else "unknown")
    if auth.locked_out(client):
        raise HTTPException(429, "Too many tries. Wait 15 minutes and try again.")
    return client


@app.post("/api/signup")
def sign_up(body: SignUp, request: Request, response: Response):
    client = _guard(request)
    if auth.missing_settings():
        raise HTTPException(503, "Sign-up isn't open yet.")
    if not auth.invited(body.invite):
        auth.record_failure(client)
        raise HTTPException(403, "That invite code isn't right.")
    try:
        user = accounts.create_account(body.name, body.email, body.password)
    except accounts.AccountError:
        auth.record_failure(client)
        raise
    return _start(request, response, user)


@app.post("/api/signin")
def sign_in(body: SignIn, request: Request, response: Response):
    client = _guard(request)
    user = accounts.sign_in(body.email, body.password)
    if not user:
        auth.record_failure(client)
        raise HTTPException(401, "That email and password don't match.")
    auth.clear_failures(client)
    return _start(request, response, user)


@app.post("/api/signout")
def sign_out(response: Response):
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


class Password(BaseModel):
    password: str = Field(max_length=200)


@app.post("/api/account/delete")
def delete_account(body: Password, user: User, request: Request, response: Response):
    client = _guard(request)
    if not accounts.sign_in(user["email"], body.password):
        auth.record_failure(client)
        raise HTTPException(400, "That password isn't right.")
    accounts.delete_account(user["id"])
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


# --- Work profile and career record -------------------------------------------------------------

class Profile(BaseModel):
    role: str = Field("", max_length=120)
    company: str = Field("", max_length=120)
    work: str = Field("", max_length=1500)
    speak_language: str = Field("Any language", max_length=40)
    write_language: str = Field("English", min_length=2, max_length=40)
    job_search: bool = False
    job_roles: str = Field("", max_length=300)
    job_places: str = Field("", max_length=300)
    max_years: int = Field(2, ge=0, le=30)
    timezone: str = Field("UTC", max_length=60)
    brief_on: bool = False
    brief_time: str = Field("08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    news_topics: str = Field("", max_length=200)
    read_language: str = Field("English", min_length=2, max_length=40)
    setup_done: bool = False


@app.get("/api/me")
def me(user: User):
    return {"name": user["name"], "email": user["email"], "profile": db.profile(user["id"]),
            "facts": len(db.facts(user["id"])), "waiting": len(db.facts(user["id"], False))}


@app.post("/api/profile")
def save_profile(body: Profile, user: User):
    old, values = db.profile(user["id"]), body.model_dump()
    if body.timezone not in available_timezones():
        raise ValueError("I don't know that time zone.")
    if (old["brief_time"], old["brief_on"]) != (body.brief_time, int(body.brief_on)):
        # A time that's still to come today should still ring today, and one that has passed
        # should wait for tomorrow.
        now = plans.local_now(user["id"])
        values["last_brief"] = now.date().isoformat() \
            if now.strftime("%H:%M") >= body.brief_time else None
    with db.connect() as conn:
        conn.execute(f"UPDATE profiles SET {', '.join(f'{k}=:{k}' for k in values)} "
                     "WHERE user_id=:uid", {**values, "uid": user["id"]})
    return db.profile(user["id"])


@app.post("/api/agree")
def agree(user: User):
    db.profile(user["id"])
    with db.connect() as conn:
        conn.execute("UPDATE profiles SET agreed_at=? WHERE user_id=?", (db.now(), user["id"]))
    return {"ok": True}


Kind = Literal["work", "project", "skill", "education", "achievement"]


class NewFact(BaseModel):
    kind: Kind
    text: str = Field(min_length=2, max_length=400)
    source: Literal["typed", "chat"] = "typed"


class EditFact(BaseModel):
    kind: Kind
    text: str = Field(min_length=2, max_length=400)


@app.get("/api/facts")
def list_facts(user: User):
    return db.facts(user["id"], None)


@app.post("/api/facts")
def add_fact(body: NewFact, user: User):
    return {"id": db.add_fact(user["id"], body.kind, body.text.strip(), body.source,
                              confirmed=True)}


@app.post("/api/facts/confirm")
def confirm_all(user: User):
    with db.connect() as conn:
        return {"confirmed": conn.execute("UPDATE facts SET confirmed=1 WHERE user_id=? AND "
                                          "confirmed=0", (user["id"],)).rowcount}


@app.put("/api/facts/{fact_id}")
def edit_fact(fact_id: int, body: EditFact, user: User):
    with db.connect() as conn:
        changed = conn.execute("UPDATE facts SET kind=?,text=?,confirmed=1 WHERE id=? AND "
                               "user_id=?", (body.kind, body.text.strip(), fact_id, user["id"]))
        if not changed.rowcount:
            raise HTTPException(404, "That item isn't in your record.")
    return {"ok": True}


@app.delete("/api/facts/{fact_id}")
def delete_fact(fact_id: int, user: User):
    with db.connect() as conn:
        conn.execute("DELETE FROM facts WHERE id=? AND user_id=?", (fact_id, user["id"]))
    return {"ok": True}


@app.post("/api/resume/read")
def read_resume(user: AIUser, file: Annotated[UploadFile, File()],
                allow_ai: Annotated[bool, Form()] = False):
    content = file.file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "That file is too big. The limit is 8 MB.")
    try:
        text = resume.read_file(user, file.filename or "", content, allow_ai)
    except resume.NeedsAIReading:
        return {"picture": True}
    return resume.find_facts(user, text)


class JobText(BaseModel):
    ad: str = Field("", max_length=30_000)


@app.post("/api/resume/draft")
def draft_resume(body: JobText, user: AIUser):
    return resume.draft(user, body.ad)


class DraftLine(BaseModel):
    text: str = Field(max_length=600)
    kind: Kind


class WordFile(BaseModel):
    headline: str = Field("", max_length=200)
    summary: str = Field("", max_length=1500)
    bullets: list[DraftLine] = Field(default_factory=list, max_length=60)
    skills: list[str] = Field(default_factory=list, max_length=80)
    education: list[str] = Field(default_factory=list, max_length=20)


@app.post("/api/resume/word")
def word_resume(body: WordFile, user: User):
    return Response(resume.to_word(user, body.model_dump()), media_type="application/vnd."
                    "openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": 'attachment; filename="resume.docx"'})


# --- Say it, meetings, chat and voice -----------------------------------------------------------

class SayIt(BaseModel):
    words: str = Field(min_length=2, max_length=4000)
    language: str = Field("English", min_length=2, max_length=40)
    style: speak.Style = "chat"
    tone: speak.Tone = "professional"
    change: str = Field("", max_length=500)
    previous: str = Field("", max_length=6000)


class MeetingPlan(BaseModel):
    who: str = Field(min_length=2, max_length=200)
    minutes: int = Field(2, ge=1, le=20)
    notes: str = Field(min_length=3, max_length=4000)
    language: str = Field("English", min_length=2, max_length=40)


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@app.post("/api/listen")
def listen(user: AIUser, audio: Annotated[UploadFile, File()],
           language: Annotated[str, Form(max_length=40)] = ""):
    mime = (audio.content_type or "").split(";")[0]
    if mime not in AUDIO:
        raise HTTPException(400, "That recording type isn't supported.")
    content = audio.file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "That recording is too long.")
    return speak.listen(user, content, mime, language)


@app.post("/api/say")
def say(body: SayIt, user: AIUser):
    return speak.say_it(user, **body.model_dump())


@app.post("/api/meeting")
def meeting(body: MeetingPlan, user: AIUser):
    return speak.prepare_meeting(user, **body.model_dump())


@app.post("/api/voice")
def voice(body: Text, user: AIUser):
    return Response(ai.say_aloud(user["id"], body.text[:1500]), media_type="audio/wav")


@app.get("/api/chat")
def chat_history(user: User):
    with db.connect() as conn:
        rows = conn.execute("SELECT speaker,text FROM messages WHERE user_id=? ORDER BY id DESC "
                            "LIMIT 60", (user["id"],)).fetchall()
    return [dict(r) for r in rows[::-1]]


@app.post("/api/chat")
def chat(body: Text, user: AIUser):
    return agent.reply(user, body.text)


@app.delete("/api/chat")
def clear_chat(user: User):
    with db.connect() as conn:
        conn.execute("DELETE FROM messages WHERE user_id=?", (user["id"],))
    return {"ok": True}


# --- Today: plans, calendars, briefing and notifications -----------------------------------------

class Plan(BaseModel):
    kind: Literal["meeting", "event", "deadline", "promise", "task"]
    title: str = Field(min_length=1, max_length=200)
    person: str = Field("", max_length=100)
    notes: str = Field("", max_length=4000)
    day: str = Field(max_length=10)
    time: str = Field("", max_length=5)


class Done(BaseModel):
    done: bool


class Preparation(BaseModel):
    notes: str = Field(min_length=3, max_length=4000)
    minutes: int = Field(2, ge=1, le=20)
    language: str = Field("English", min_length=2, max_length=40)


class CalendarLink(BaseModel):
    name: str = Field("", max_length=60)
    link: str = Field(min_length=10, max_length=1000)


class Device(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: dict[Literal["p256dh", "auth"], str]


def _plan(user: dict, plan_id: int) -> dict:
    plan = plans.get(user["id"], plan_id)
    if not plan:
        raise HTTPException(404, "That plan is no longer there.")
    return plan


@app.get("/api/today")
def today(user: User):
    return plans.day_view(user["id"]) | {"briefing": briefing.read(user["id"])}


@app.post("/api/plans")
def add_plan(body: Plan, user: User):
    return {"id": plans.add(user["id"], **body.model_dump())}


@app.post("/api/plans/find")
def find_plans(body: Text, user: AIUser):
    return plans.read_text(user, body.text)


@app.post("/api/plans/{plan_id}/done")
def finish_plan(plan_id: int, body: Done, user: User):
    _plan(user, plan_id)
    with db.connect() as conn:
        conn.execute("UPDATE plans SET done=? WHERE id=?", (int(body.done), plan_id))
    return {"ok": True}


@app.delete("/api/plans/{plan_id}")
def delete_plan(plan_id: int, user: User):
    if _plan(user, plan_id)["from_calendar"]:
        raise ValueError("Delete this one in your own calendar.")
    with db.connect() as conn:
        conn.execute("DELETE FROM plans WHERE id=?", (plan_id,))
    return {"ok": True}


@app.post("/api/plans/{plan_id}/prepare")
def prepare_plan(plan_id: int, body: Preparation, user: AIUser):
    plan = _plan(user, plan_id) | {"notes": body.notes}
    return briefing.prepare(user, plan, body.minutes, body.language)


@app.post("/api/briefing")
def make_briefing(user: AIUser):
    return briefing.make(user)


@app.get("/api/briefing/audio")
def briefing_audio(user: AIUser):
    return Response(briefing.audio(user), media_type="audio/wav")


@app.get("/api/calendars")
def list_calendars(user: User):
    return calendars.listing(user["id"])


@app.post("/api/calendars")
def connect_calendar(body: CalendarLink, user: AIUser):
    return calendars.connect(user["id"], body.name, body.link)


@app.delete("/api/calendars/{calendar_id}")
def remove_calendar(calendar_id: int, user: User):
    calendars.remove(user["id"], calendar_id)
    return {"ok": True}


@app.get("/api/notify/key")
def notify_key(user: User):
    return {"key": notify.public_key()}


@app.post("/api/notify/device")
def notify_device(body: Device, user: User):
    notify.add_device(user["id"], body.endpoint, body.keys)
    return {"sent": notify.send(user["id"], "Notifications are on",
                                "I'll tell you here when your day is ready.")}


# --- Jobs ---------------------------------------------------------------------------------------

class Mark(BaseModel):
    job_id: str = Field(max_length=200)
    status: Literal["saved", "applied", "hidden", "none"]


class JobId(BaseModel):
    job_id: str = Field(max_length=200)


def _job(job_id: str) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "That job has been taken down.")
    return dict(row)


@app.get("/api/jobs")
def list_jobs(user: User):
    with db.connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    return {"jobs": jobs.shortlist(user["id"]), "checked": total, "updated": jobs.last_refresh(),
            "companies": [b[2] for b in jobs.BOARDS]}


@app.post("/api/jobs/seen")
def jobs_seen(user: User):
    with db.connect() as conn:
        conn.execute("UPDATE profiles SET jobs_seen_at=? WHERE user_id=?", (db.now(), user["id"]))
    return {"ok": True}


@app.post("/api/jobs/mark")
def mark_job(body: Mark, user: User):
    _job(body.job_id)
    with db.connect() as conn:
        if body.status == "none":
            conn.execute("DELETE FROM job_marks WHERE user_id=? AND job_id=?",
                         (user["id"], body.job_id))
        else:
            conn.execute("INSERT OR REPLACE INTO job_marks VALUES (?,?,?)",
                         (user["id"], body.job_id, body.status))
    return {"ok": True}


@app.post("/api/jobs/compare")
def compare_job(body: JobId, user: AIUser):
    job = _job(body.job_id)
    return jobs.compare(user, f"{job['title']}\n{job['description']}")


@app.post("/api/jobs/compare-text")
def compare_text(body: JobText, user: AIUser):
    if len(body.ad.split()) < 30:
        raise ValueError("Paste the whole job ad, including the requirements.")
    return jobs.compare(user, body.ad)


@app.get("/api/jobs/ad")
def job_ad(job_id: str, user: User):
    return {"ad": _job(job_id)["description"]}


# --- The website --------------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"ok": True, "invite": auth.invite_needed()}


@app.get("/{path:path}")
def website(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found.")
    target = (DIST / path).resolve()
    if path and target.is_relative_to(DIST.resolve()) and target.is_file():
        return FileResponse(target)
    index = DIST / "index.html"
    if not index.is_file():
        raise HTTPException(503, "The website isn't built yet. See the README.")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
