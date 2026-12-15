"""Job ads: collect them from public company job boards, filter with code, compare with proof.

Code does the filtering, so most ads never reach the AI. The AI compares one ad with your record
only when you ask, and code checks every quote and works out the result.
"""
from __future__ import annotations

import html
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from app import ai, db, privacy, proof

log = logging.getLogger("career.jobs")
BOARDS = [
    ("greenhouse", "databricks", "Databricks"), ("greenhouse", "stripe", "Stripe"),
    ("greenhouse", "anthropic", "Anthropic"), ("greenhouse", "gleanwork", "Glean"),
    ("greenhouse", "groww", "Groww"), ("lever", "meesho", "Meesho"), ("lever", "cred", "CRED"),
    ("lever", "paytm", "Paytm"), ("ashby", "openai", "OpenAI"), ("ashby", "sarvam", "Sarvam"),
    ("ashby", "cohere", "Cohere"), ("ashby", "elevenlabs", "ElevenLabs"),
]
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
INDIA = ("india", "bengaluru", "bangalore", "hyderabad", "mumbai", "pune", "chennai", "gurugram",
         "gurgaon", "noida", "delhi", "kochi", "trivandrum", "thiruvananthapuram", "kolkata")
SENIOR = re.compile(r"\b(senior|sr|staff|principal|lead|manager|director|head|vp|president|"
                    r"chief)\b", re.I)
YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?)?\s*(?:years|yrs)",
                   re.I)
_refreshing = threading.Lock()


def plain(text: str) -> str:
    """Turn an ad's HTML into plain text, keeping line breaks."""
    text = html.unescape(html.unescape(text or ""))
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?i)<(br|/p|/li|/h\d|/div)[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()[:14_000]


def years_needed(description: str) -> int | None:
    """The highest 'N years' the ad asks for, or None if it doesn't say."""
    found = [int(m.group(1)) for m in YEARS.finditer(description)
             if re.search(r"experience|background", description[max(0, m.start() - 60):
                                                               m.end() + 90], re.I)]
    return max((n for n in found if n <= 20), default=None)


def _read_board(kind: str, token: str, company: str) -> list[dict]:
    response = httpx.get(URLS[kind].format(token), timeout=40, follow_redirects=True,
                         headers={"User-Agent": "career-assistant/1.0"})
    response.raise_for_status()
    data = response.json()
    ads = []
    for j in data if kind == "lever" else data["jobs"]:
        if kind == "greenhouse":
            row = (j["id"], j["title"], (j.get("location") or {}).get("name"),
                   j["absolute_url"], plain(j.get("content")))
        elif kind == "lever":
            lists = " ".join(f"<p>{x.get('text', '')}</p>{x.get('content', '')}"
                             for x in j.get("lists", []))
            row = (j["id"], j["text"], (j.get("categories") or {}).get("location"),
                   j["hostedUrl"], plain(f"{j.get('description', '')}<p></p>{lists}"))
        else:
            if j.get("isListed") is False:
                continue
            more = [x.get("location", "") for x in j.get("secondaryLocations") or []]
            row = (j["id"], j["title"], "; ".join([j.get("location") or "", *more]).strip("; "),
                   j["jobUrl"], plain(j.get("descriptionHtml")))
        if str(row[3]).startswith("https://"):
            ads.append({"id": f"{kind}:{token}:{row[0]}", "company": company, "title": row[1],
                        "location": row[2] or "Not stated", "url": row[3], "description": row[4]})
    return ads


def refresh() -> dict:
    """Read every board once. One failing company doesn't stop the others."""
    if not _refreshing.acquire(blocking=False):
        return {"running": True}
    try:
        seen, failed = db.now(), []

        def read(board):
            try:
                return board, _read_board(*board)
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                log.warning("Could not read %s: %s", board[2], type(exc).__name__)
                return board, None

        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(read, BOARDS))
        total = 0
        with db.connect() as conn:
            for (kind, token, company), ads in results:
                if ads is None:
                    failed.append(company)
                    continue
                total += len(ads)
                conn.executemany(
                    "INSERT INTO jobs VALUES (:id,:company,:title,:location,:url,:description,"
                    ":years,:seen,:seen) ON CONFLICT(id) DO UPDATE SET title=excluded.title,"
                    "location=excluded.location,url=excluded.url,description=excluded.description,"
                    "min_years=excluded.min_years,last_seen=excluded.last_seen",
                    [{**a, "years": years_needed(a["description"]), "seen": seen} for a in ads])
                # Remove ads the company has taken down, but keep ones somebody saved.
                conn.execute("DELETE FROM jobs WHERE id LIKE ? AND last_seen<>? AND id NOT IN "
                             "(SELECT job_id FROM job_marks)", (f"{kind}:{token}:%", seen))
        return {"jobs": total, "failed": failed}
    finally:
        _refreshing.release()


def last_refresh() -> str | None:
    with db.connect() as conn:
        return conn.execute("SELECT MAX(last_seen) FROM jobs").fetchone()[0]


def is_stale(hours: int = 20) -> bool:
    last = last_refresh()
    return not last or datetime.fromisoformat(last) < datetime.now(timezone.utc) - \
        timedelta(hours=hours)


def _words(text: str) -> list[str]:
    return [w.strip() for w in re.split(r"[,;\n]", text.lower()) if w.strip()]


def _has(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None


def place_fits(location: str, places: list[str]) -> bool:
    if not places:
        return True
    where = location.lower()
    wanted = {city for p in places for city in (INDIA if p == "india" else (p,))}
    return any(_has(w, where) for w in wanted)


def shortlist(user_id: int, limit: int = 40) -> list[dict]:
    """Jobs that pass the filters, best first. No AI is used here."""
    p = db.profile(user_id)
    roles, places = _words(p["job_roles"]), _words(p["job_places"])
    skills = [f["text"] for f in db.facts(user_id) if f["kind"] == "skill"]
    with db.connect() as conn:
        marks = dict(conn.execute("SELECT job_id, status FROM job_marks WHERE user_id=?",
                                  (user_id,)).fetchall())
        rows = conn.execute("SELECT * FROM jobs").fetchall()
    chosen = []
    for job in rows:
        status = marks.get(job["id"])
        title, text = job["title"].lower(), job["description"].lower()
        if status == "hidden":
            continue
        if not status:
            if roles and not any(all(_has(w, title) for w in r.split()) for r in roles):
                continue
            if not place_fits(job["location"], places):
                continue
            if job["min_years"] is not None and job["min_years"] > p["max_years"]:
                continue
            if p["max_years"] < 5 and SENIOR.search(title):
                continue
        shared = [s for s in skills if _has(s.lower(), text)]
        chosen.append({k: job[k] for k in ("id", "company", "title", "location", "url",
                                           "min_years", "first_seen")}
                      | {"skills": shared[:8], "status": status,
                         "new": bool(p["jobs_seen_at"]) and job["first_seen"] > p["jobs_seen_at"],
                         "rank": len(shared) + (2 if job["min_years"] is not None else 0)})
    chosen.sort(key=lambda j: (j["new"], j["rank"], j["first_seen"]), reverse=True)
    return chosen[:limit]


class Need(BaseModel):
    need: str = Field(description="One requirement, in a few words")
    job_quote: str = Field(description="Exact words from the job ad, copied without changes")
    importance: Literal["must", "nice"]
    shown: Literal["yes", "partly", "no"]
    fact_id: int | None = Field(description="The id of the fact that proves it, or null")


class Comparison(BaseModel):
    needs: list[Need]
    next_step: str = Field(description="One honest, practical sentence of advice")


def judge(needs: list[dict]) -> dict:
    """Turn checked requirements into a result. Must-haves count three times as much."""
    worth = {"yes": 1.0, "partly": 0.5, "no": 0.0}
    weights = [3 if n["importance"] == "must" else 1 for n in needs]
    share = sum(w * worth[n["shown"]] for w, n in zip(weights, needs, strict=True)) / sum(weights)
    missing = sum(n["importance"] == "must" and n["shown"] == "no" for n in needs)
    if len(needs) < 3:
        label = "Not enough detail in the ad"
    elif share >= 0.7 and missing <= 1:
        label = "Strong fit"
    elif share >= 0.4:
        label = "Possible fit"
    else:
        label = "Not a fit yet"
    return {"label": label, "shown": sum(n["shown"] == "yes" for n in needs),
            "partly": sum(n["shown"] == "partly" for n in needs), "total": len(needs),
            "missing_must": missing}


def compare(user: dict, ad: str) -> dict:
    facts = {f["id"]: f for f in db.facts(user["id"])}
    if not facts:
        raise ValueError("Add and confirm some career facts first, so there's something to "
                         "compare.")
    record = privacy.hide("\n".join(f"id {i} ({f['kind']}): {f['text']}"
                                    for i, f in facts.items()), user["name"])[0]
    result: Comparison = ai.ask(
        user["id"], "Compare the job ad with the person's confirmed facts. List up to 10 real "
        "requirements (skills, experience, education), most important first. Skip company "
        "marketing, benefits and personality traits. Mark 'yes' only if one fact clearly proves "
        "it, 'partly' if a fact is related but weaker, otherwise 'no'. Judge years of experience "
        "strictly: study and personal projects are not work experience.",
        f"CONFIRMED FACTS\n{record}\n\nJOB AD\n{ad[:14_000]}", Comparison)
    needs, removed = [], 0
    for n in result.needs[:12]:
        if not proof.quote_is_in(n.job_quote, ad):
            removed += 1
            continue
        fact = facts.get(n.fact_id) if n.fact_id is not None else None
        needs.append({"need": n.need, "job_quote": n.job_quote, "importance": n.importance,
                      "shown": n.shown if fact else "no",
                      "fact": fact["text"] if fact and n.shown != "no" else None})
    if not needs:
        raise ai.AIProblem("I couldn't find clear requirements in that ad.")
    return judge(needs) | {"needs": needs, "next_step": result.next_step, "removed": removed}
