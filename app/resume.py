"""Reading a resume into facts, and building a new one from confirmed facts only."""
from __future__ import annotations

import io
from typing import Literal

from docx import Document
from docx.shared import Pt
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app import ai, db, privacy, proof

PDF = "application/pdf"
MAX_CHARS = 30_000


class NeedsAIReading(Exception):
    """The PDF is a picture, so only the AI can read it."""


class Fact(BaseModel):
    kind: Literal["work", "project", "skill", "education", "achievement"]
    text: str = Field(description="One clear fact in English. Include the employer or project "
                                  "name and dates where the resume gives them")
    quote: str = Field(description="The exact words from the resume that show this, copied "
                                   "from one place without changes")


class Facts(BaseModel):
    facts: list[Fact]


class PageText(BaseModel):
    text: str


class Bullet(BaseModel):
    fact_ids: list[int]
    text: str = Field(description="One resume line starting with a strong verb")


class Draft(BaseModel):
    headline: str
    summary: str = Field(description="Two sentences")
    bullets: list[Bullet]
    missing: list[str] = Field(description="Up to 4 things the job asks for that the record "
                                           "doesn't show. Empty if there is no job ad")


def read_file(user: dict, name: str, content: bytes, allow_ai: bool = False) -> str:
    """Get the text out of a PDF, Word or text file."""
    lower = name.lower()
    try:
        if lower.endswith(".pdf"):
            reader = PdfReader(io.BytesIO(content))
            if len(reader.pages) > 10:
                raise ValueError("That PDF is too long. Use a resume of 10 pages or fewer.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            if len(text.split()) < 30:
                if not allow_ai:
                    raise NeedsAIReading
                text = ai.ask(user["id"], "Copy all the text in this document exactly, line by "
                              "line. Finish one column before starting the next.",
                              "The document is attached.", PageText, [(content, PDF)]).text
        elif lower.endswith(".docx"):
            doc = Document(io.BytesIO(content))
            rows = [c.text for t in doc.tables for r in t.rows for c in r.cells]
            text = "\n".join([p.text for p in doc.paragraphs] + rows)
        elif lower.endswith(".txt"):
            text = content.decode("utf-8", errors="replace")
        else:
            raise ValueError("Use a PDF, Word (.docx) or text file.")
    except (ValueError, NeedsAIReading, ai.AIProblem):
        raise
    except (PyPdfError, KeyError, OSError, Exception) as exc:  # damaged files fail in many ways
        raise ValueError("I couldn't open that file. Is it damaged or password-protected?") \
            from exc
    if not text.strip():
        raise ValueError("I couldn't find any text in that file.")
    return text[:MAX_CHARS]


def find_facts(user: dict, text: str) -> dict:
    """Save unconfirmed facts. Any fact whose quote isn't in the resume is thrown away."""
    hidden, _ = privacy.hide(text, user["name"])
    result: Facts = ai.ask(user["id"], "List the career facts in this resume: jobs, projects, "
                           "skills, education, achievements. One fact per item. List each skill "
                           "separately. Ignore contact details, hobbies and filler.",
                           hidden, Facts)
    kept = [f for f in result.facts[:80] if f.text.strip() and proof.quote_is_in(f.quote, hidden)]
    with db.connect() as conn:  # a new upload replaces facts still waiting from the last one
        conn.execute("DELETE FROM facts WHERE user_id=? AND confirmed=0 AND source='resume'",
                     (user["id"],))
    for fact in reversed(kept):
        db.add_fact(user["id"], fact.kind, fact.text.strip()[:400], "resume", fact.quote[:400])
    return {"found": len(kept), "rejected": len(result.facts) - len(kept)}


def draft(user: dict, job_text: str = "") -> dict:
    facts = {f["id"]: f for f in db.facts(user["id"])}
    if not facts:
        raise ValueError("Add and confirm some career facts first.")
    hide = lambda t: privacy.hide(t, user["name"])[0]  # noqa: E731
    listing = "\n".join(f"id {i} ({f['kind']}): {hide(f['text'])}" for i, f in facts.items())
    task = """Write resume content from the numbered facts. Every bullet must list the ids of
the facts it uses and say nothing they don't say. Keep the numbers, employer or project names,
dates and tools that the facts give, because they are the strongest part. Never add ones they
don't give. The summary may only name roles, tools and work that appear in the facts.
Write bullets for work, projects and achievements only; skills and education are added
separately. If there is a job ad, put the most relevant bullets first and use its wording only
where a fact truly supports it."""
    now = db.profile(user["id"])
    result: Draft = ai.ask(user["id"], task, f"CURRENT ROLE\n{now['role'] or 'not given'}, "
                           f"{now['company']}\n\nFACTS\n{listing}\n\nJOB AD\n"
                           f"{job_text[:12_000] or 'none'}", Draft)
    bullets, removed = [], 0
    for b in result.bullets:
        used = [facts[i] for i in dict.fromkeys(b.fact_ids) if i in facts
                and facts[i]["kind"] in ("work", "project", "achievement")]
        if not used or proof.new_numbers(b.text, *(f["text"] for f in used)):
            removed += 1
            continue
        bullets.append({"text": b.text, "kind": used[0]["kind"],
                        "from": [f["text"] for f in used]})
    everything = " ".join(f["text"] for f in facts.values())
    summary = result.summary
    if proof.new_numbers(summary, everything):
        summary, removed = "", removed + 1
    return {"headline": result.headline, "summary": summary, "bullets": bullets,
            "skills": [f["text"] for f in facts.values() if f["kind"] == "skill"],
            "education": [f["text"] for f in facts.values() if f["kind"] == "education"],
            "missing": result.missing[:4], "removed": removed}


def to_word(user: dict, content: dict) -> bytes:
    """A plain one-column Word file, which hiring software can read."""
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.styles["Normal"].paragraph_format.space_after = Pt(3)
    doc.add_heading(user["name"], 0)
    doc.add_paragraph(content.get("headline", ""))
    doc.add_paragraph("[Phone] | " + user["email"] + " | [LinkedIn] | [GitHub]")
    if content.get("summary"):
        doc.add_heading("Summary", 1)
        doc.add_paragraph(content["summary"])
    for kind, title in (("work", "Experience"), ("project", "Projects"),
                        ("achievement", "Achievements")):
        lines = [b["text"] for b in content.get("bullets", []) if b.get("kind") == kind]
        if lines:
            doc.add_heading(title, 1)
            for line in lines:
                doc.add_paragraph(line, style="List Bullet")
    if content.get("skills"):
        doc.add_heading("Skills", 1)
        doc.add_paragraph(", ".join(content["skills"]))
    if content.get("education"):
        doc.add_heading("Education", 1)
        for line in content["education"]:
            doc.add_paragraph(line)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
