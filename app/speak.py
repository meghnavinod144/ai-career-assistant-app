"""Say it: what you mean, in any language, becomes something ready to send or say.

Also: turning a voice recording into text, and preparing for a meeting.
"""
from __future__ import annotations

import unicodedata
from typing import Literal

from pydantic import BaseModel, Field

from app import ai, context, db, plans, privacy, proof

WORDS_PER_MINUTE = 130
# In our tests these heard Malayalam correctly where the newer small model wrote Tamil.
LISTENING = ["gemini-3.1-flash-lite", "gemini-flash-lite-latest"]
ALPHABETS = {"Hindi": "DEVANAGARI", "Marathi": "DEVANAGARI", "Malayalam": "MALAYALAM",
             "Tamil": "TAMIL", "Telugu": "TELUGU", "Kannada": "KANNADA", "Bengali": "BENGALI",
             "Gujarati": "GUJARATI"}
STYLES = {
    "chat": "a short work chat message (Slack or Teams). No subject line, no formal sign-off",
    "email": "a work email with a subject line first ('Subject: ...'), a greeting and a sign-off",
    "spoken": "words to say aloud. Short, natural sentences",
}
TONES = {"friendly": "warm and friendly", "professional": "polite and professional",
         "firm": "polite but firm and clear"}


class Heard(BaseModel):
    text: str = Field(description="Exactly what was said, in the language it was said in")
    language: str = Field(description="The main language spoken, in English, e.g. 'Tamil'")


class Promise(BaseModel):
    title: str = Field(description="What the user says they will do, in a few words")
    person: str = Field(description="Who they promise it to, or empty")
    day: str = Field(description="YYYY-MM-DD from the list of dates, or empty if no day is given")


class Written(BaseModel):
    text: str = Field(description="The finished message in the requested language")
    input_language: str = Field(description="Language of the user's words, e.g. 'Malayalam'")
    missing: list[str] = Field(description="At most 2 details the reader will probably need "
                                           "that the user didn't give, or words that could mean "
                                           "two things. Empty if none")
    promises: list[Promise] = Field(description="Things the user clearly says they themselves "
                                                "will do later. Empty if none")


class Meaning(BaseModel):
    meaning: str


class Question(BaseModel):
    question: str
    answer: str = Field(description="A short answer using only the given information. If it "
                                    "isn't there, say honestly that they'll check and reply")


class Meeting(BaseModel):
    opening: str
    points: list[str] = Field(description="The main points in order, as words to say")
    closing: str
    meaning: str = Field(description="One short sentence to the user, in the language of their "
                                     "notes, saying what they will cover. Write 'You will...', "
                                     "never 'The user'")
    questions: list[Question] = Field(description="3 questions the other person may ask")


def wrong_alphabet(text: str, language: str) -> bool:
    """True if, say, a Malayalam recording came back in Tamil letters. English is always fine."""
    expected = ALPHABETS.get(language)
    used = {unicodedata.name(c, "").split()[0] for c in text if c.isalpha()} - {"LATIN"}
    return bool(expected and used) and expected not in used


def listen(user: dict, audio: bytes, mime: str, language: str = "") -> Heard:
    usual = language or db.profile(user["id"])["speak_language"]
    hint = "" if usual == "Any language" else \
        (f" The speaker is speaking {usual}, perhaps mixed with English. Write it in {usual} "
         f"words and {usual} letters, even where it sounds like a related language.")
    task = ("Write down what is said in the recording, word for word. Keep "
                   "the original language in its own script (Tamil in Tamil letters, Malayalam in "
                   "Malayalam letters), and keep English words people mix in. Write numbers as "
                   "digits. Do not translate, answer or tidy up. If there is no "
                   "speech, return empty text." + hint)
    for names in (LISTENING, LISTENING[:1]):
        heard = ai.ask(user["id"], task, "The recording is attached.", Heard, [(audio, mime)],
                       names)
        if not wrong_alphabet(heard.text, usual):
            break
    else:
        raise ai.AIProblem(f"I heard that as {heard.language}, not {usual}. Try once more, or "
                           "type it.")
    if not heard.text.strip():
        raise ai.AIProblem("I couldn't hear any words. Try again, closer to the microphone.")
    return heard


def _meaning(user: dict, text: str, language: str) -> str:
    """Translate the finished message back, in a separate call that can't see the original.

    If it could see the original it would simply repeat it, and a mistake would stay hidden.
    """
    return ai.ask(user["id"], f"Translate this message into everyday {language}, exactly as it "
                  "reads, including anything odd or wrong. Add nothing.", text, Meaning).meaning


def say_it(user: dict, words: str, language: str, style: str, tone: str,
           change: str = "", previous: str = "") -> dict:
    hidden, found = privacy.hide(words)
    known, now = context.about(user), plans.local_now(user["id"])
    today = now.date().isoformat()
    task = f"""The user tells you what they want to say at work, in any language or a mix. Write it
in {language} as {STYLES[style]}. Tone: {TONES[tone]}. Say only what the user said. Do not add
reasons, promises, dates, thanks for things that did not happen, or details from their profile
unless their words refer to them. Their profile only helps you understand their words. If they
say to tell or ask a named person something, that person is the reader: write to them directly
("Hi Ravi, ..."), never "let Ravi know". Someone who is only mentioned, such as a person
covering their work, is not the reader. Keep the exact direction of any change: moving something
from one time to another is not the same as holding it between two times. Give times as they
said them, without adding AM or PM. If an email needs the reader's name and it wasn't given,
write [name]; in a chat message, just leave the name out. The list of dates below is only for
the promises: in the message, say days the way the user did, such as "tomorrow". Sign emails
with [MY_NAME].
{plans.calendar_help(now)}"""
    data = f"ABOUT THE USER\n{known}\n\nWHAT THEY WANT TO SAY\n{hidden}"
    if change and previous:
        data += f"\n\nYOUR EARLIER VERSION\n{previous}\n\nTHE CHANGE THEY WANT\n{change}"
    result: Written = ai.ask(user["id"], task, data, Written)
    found["[MY_NAME]"] = user["name"]
    same = result.input_language.strip().lower() == language.strip().lower()
    meaning = "" if same else _meaning(user, result.text, result.input_language)
    text = privacy.restore(result.text, found)
    return {"text": text, "meaning": privacy.restore(meaning, found),
            "input_language": result.input_language, "missing": result.missing[:2],
            "promises": [{"title": privacy.restore(p.title, found)[:200],
                          "person": privacy.restore(p.person, found)[:100],
                          "day": p.day if plans.valid_day(p.day) and p.day >= today else ""}
                         for p in result.promises[:2] if p.title.strip()],
            "check_numbers": proof.new_numbers(text, words, known, change)}


def prepare_meeting(user: dict, who: str, minutes: int, notes: str, language: str) -> dict:
    hidden, found = privacy.hide(f"Meeting with: {who}\nWhat I want to discuss: {notes}")
    known = context.about(user)
    limit = minutes * WORDS_PER_MINUTE
    task = f"""Prepare the user to speak in a meeting. Write what they will say in {language}.
They have {minutes} minute(s) to speak, so opening, points and closing together must stay
under {limit} words; shorter is fine. Use simple sentences that are easy to say aloud. Say only
what their notes and record support. The questions and answers are also in {language}."""
    result: Meeting = ai.ask(user["id"], task, f"ABOUT THE USER\n{known}\n\nTHEIR NOTES\n{hidden}",
                             Meeting)
    back = lambda text: privacy.restore(text, found)  # noqa: E731
    script = [back(result.opening), *map(back, result.points), back(result.closing)]
    said = "\n".join(script)
    answers = [{"question": back(q.question), "answer": back(q.answer)}
               for q in result.questions[:4]]
    words = len(said.split())
    return {"opening": script[0], "points": script[1:-1], "closing": script[-1],
            "meaning": back(result.meaning), "questions": answers, "words": words,
            # Word counts only mean something in languages that put spaces between words.
            "too_long": words > limit * 1.1,
            "check_numbers": proof.new_numbers(
                said + " ".join(a["answer"] for a in answers), who, notes, known)}


Style = Literal["chat", "email", "spoken"]
Tone = Literal["friendly", "professional", "firm"]
