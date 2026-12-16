# AI Career Assistant

**Your workday, ready before you are.**

Most assistants tell you what's on your calendar. This one gets you ready for it. Before you start
work it has read your day, prepared what to say in your meetings, and remembered what you promised.

## See it work

![The full demo of the app: the day, the news, the schedule and a finished message](docs/demo.gif)

This is the full demo, and it plays by itself. You can also **[download it in full HD](https://github.com/meghnavinod144/ai-career-assistant-app/raw/main/docs/demo.mp4)**
(2 minutes, with captions, no sound). It's the real app with real AI
answers. The people, plans and news are samples, and the waiting time is shortened.

## What it does

| Screen | What you get |
|---|---|
| **Today** | Meetings, deadlines and promises, a short briefing to read or hear, news, and updates that need you |
| **Schedule** | Today and the next six days side by side. Paste a message, and it finds the plans inside |
| **News** | Up to 3 stories a day on the topics you choose, each with its source |
| **Say it** | Your words as a chat message, an email, or something to say aloud, in 20 languages. If you promise something, it offers to remind you |
| **Meeting** | A short script sized to your minutes, plus questions they may ask |
| **Chat** | An agent that knows your profile. Talk mode answers out loud |
| **Jobs** | New ads from 12 companies each day, filtered to you, with proof for every match. Hidden unless you turn it on |
| **You** | Your profile, career record, and a resume built only from facts you confirmed |

## The rule: AI writes, code checks, you decide

- A fact from a resume is dropped if its quote isn't really in the resume.
- A job requirement is dropped if its quote isn't in the ad. A match needs a fact from your record.
- A resume line is removed if it contains a number your record doesn't.
- The "what this message says" check is a separate AI call that can't see your original words, so
  it can't just repeat them.
- A briefing is dropped if it contains a number that isn't in your plans. Your plans still show.
- A news sentence is matched to its article by the exact headline, so its link is always the right one.
- The app never sends messages, changes your calendar, applies for jobs, or saves anything by itself.

## How it works

```
React website (installs on a phone)
      |
FastAPI server -- accounts, privacy, daily AI limit
      |------- Say it, Meeting, Resume ---> Gemini ---> code checks ---> you
      |------- Every minute: is anyone's briefing due?
      |          calendar --> prepare meetings --> write the briefing --> notification
      |------- Chat agent: the AI picks a tool, our code runs it
      |------- Jobs: 12 company boards ---> code filters ---> AI compares one ad when asked
      |
SQLite database
```

## Run it

You need Python 3.12, Node 22 and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # then put your key in .env
CAREER_PYTHON=.venv/bin/python ./start.sh
```

Open http://127.0.0.1:8020.

## Put it online

The `Dockerfile` works on [Railway](https://railway.com). Add a volume, so accounts survive updates, and set
`GOOGLE_API_KEY`, `CAREER_SESSION_SECRET` and `CAREER_INVITE_CODE`. On a Mac, `./online-settings.sh` makes and
copies all three. Online, nobody can join without the invite code, and sign-up stays closed if a setting is missing.

## Android and iPhone apps

`web/android` and `web/ios` are real app projects made with [Capacitor](https://capacitorjs.com). They use the
same screens as the website, plus the phone's own microphone, share sheet and morning notification.
The server must be online first.

```bash
cd web && CAREER_SERVER=https://your-app.example npm run mobile   # needs Node 24
```

Then open `web/android` in Android Studio or `web/ios/App/App.xcodeproj` in Xcode. The **phone apps** workflow
in GitHub Actions can build both without installing either. Neither app has been tested on a real phone yet.

## Tests

```bash
pip install -r requirements-dev.txt
pytest                      # free, no AI
python -m evals.run_live    # uses your Gemini quota
```

The live check uses a small set of made-up sentences in several languages. It looks for lost and
invented details; results are in [`evals/results.json`](evals/results.json). It can't judge whether a
sentence sounds natural. Latest run: 9 of 9 pass.

Only a person who speaks the language can do that.

## Limits

- AI makes mistakes. Read everything before you use it.
- On Gemini's free plan, Google may use what you send to improve its products. Emails, phone numbers,
  links and your name are hidden in text, but not in voice recordings or picture PDFs.
- A resume's summary isn't linked to single facts, so check it yourself.
- Number checks don't catch every invented claim, only invented numbers.
- The briefing needs the server to be running. On a laptop that's asleep, it's made after it wakes.
- Calendars connect with a private link, which can be a few hours behind. Gmail, Outlook mail and Slack
  aren't connected, because reading them needs approval from Google, Microsoft or a workspace owner.
- News comes from Google News feeds, which are for personal use. A public product needs a licensed source.
- Jobs come from 12 companies, not the whole market. LinkedIn doesn't allow automatic collection, so
  paste those ads in.
- The microphone and phone install need HTTPS, or localhost on a laptop.

## Built with

Python, FastAPI, SQLite, Google Gemini, React and Vite. Built with help from Claude Code.
