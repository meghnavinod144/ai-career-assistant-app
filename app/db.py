"""The database: one SQLite file. Every personal row carries the user_id it belongs to."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT '', company TEXT NOT NULL DEFAULT '',
    work TEXT NOT NULL DEFAULT '',
    speak_language TEXT NOT NULL DEFAULT 'Any language',
    write_language TEXT NOT NULL DEFAULT 'English',
    job_search INTEGER NOT NULL DEFAULT 0,
    job_roles TEXT NOT NULL DEFAULT '', job_places TEXT NOT NULL DEFAULT '',
    max_years INTEGER NOT NULL DEFAULT 2,
    agreed_at TEXT, jobs_seen_at TEXT
);
-- The career record. Only confirmed rows are ever used as proof.
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('work','project','skill','education','achievement')),
    text TEXT NOT NULL, quote TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL CHECK (source IN ('resume','typed','chat')),
    confirmed INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS facts_user ON facts(user_id, confirmed);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    speaker TEXT NOT NULL CHECK (speaker IN ('user','assistant')),
    text TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, company TEXT NOT NULL, title TEXT NOT NULL,
    location TEXT NOT NULL, url TEXT NOT NULL, description TEXT NOT NULL,
    min_years INTEGER, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_marks (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('saved','applied','hidden')),
    PRIMARY KEY (user_id, job_id)
);
CREATE TABLE IF NOT EXISTS ai_usage (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL, calls INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, day)
);
-- Everything with a date. Days and times are in the user's own time zone.
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('meeting','event','deadline','promise','task')),
    title TEXT NOT NULL, person TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL, time TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0, prep TEXT,
    calendar_id INTEGER REFERENCES calendars(id) ON DELETE CASCADE,
    calendar_key TEXT, created_at TEXT NOT NULL,
    UNIQUE (calendar_id, calendar_key)
);
CREATE INDEX IF NOT EXISTS plans_user_day ON plans(user_id, day);
-- The private link is encrypted, because anyone who has it can read the calendar.
CREATE TABLE IF NOT EXISTS calendars (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL, link TEXT NOT NULL, checked_at TEXT, problem TEXT
);
CREATE TABLE IF NOT EXISTS briefings (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL, content TEXT NOT NULL, audio BLOB, created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS devices (
    endpoint TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, keys TEXT NOT NULL
);
"""


# Columns added after version 1, so an existing database keeps its data.
NEW_PROFILE_COLUMNS = {
    "timezone": "TEXT NOT NULL DEFAULT 'UTC'", "brief_on": "INTEGER NOT NULL DEFAULT 0",
    "brief_time": "TEXT NOT NULL DEFAULT '08:00'", "news_topics": "TEXT NOT NULL DEFAULT ''",
    "read_language": "TEXT NOT NULL DEFAULT 'English'", "last_brief": "TEXT",
    "setup_done": "INTEGER NOT NULL DEFAULT 0",
}


def path() -> str:
    return os.getenv("CAREER_DB") or str(
        Path(os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or ROOT / "data") / "career.db")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    """Open the database, save on success, undo on error, and always close."""
    Path(path()).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path(), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def setup() -> None:
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        have = {r["name"] for r in conn.execute("PRAGMA table_info(profiles)")}
        for name, kind in NEW_PROFILE_COLUMNS.items():
            if name not in have:
                conn.execute(f"ALTER TABLE profiles ADD COLUMN {name} {kind}")


def profile(user_id: int) -> dict:
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO profiles (user_id) VALUES (?)", (user_id,))
        return dict(conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone())


def facts(user_id: int, confirmed: bool | None = True) -> list[dict]:
    sql, args = "SELECT * FROM facts WHERE user_id=?", [user_id]
    if confirmed is not None:
        sql, args = sql + " AND confirmed=?", [user_id, int(confirmed)]
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY id DESC", args)]


def add_fact(user_id: int, kind: str, text: str, source: str, quote: str = "",
             confirmed: bool = False) -> int:
    with connect() as conn:
        same = conn.execute("SELECT id FROM facts WHERE user_id=? AND lower(text)=lower(?)",
                            (user_id, text)).fetchone()
        if same:
            return same["id"]
        return conn.execute(
            "INSERT INTO facts (user_id,kind,text,quote,source,confirmed,created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, kind, text, quote, source, int(confirmed), now())).lastrowid
