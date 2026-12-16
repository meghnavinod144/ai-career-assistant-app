import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { hourOf, nowHour, skyNow, untilText } from "./Day.jsx";
import { native, stopRinging } from "./native.js";
import { Landing, SignIn } from "./Landing.jsx";
import { Icon, Logo, Problem, useTask } from "./ui.jsx";
import Today from "./Today.jsx";
import { Schedule } from "./Plans.jsx";
import News from "./News.jsx";
import Scene from "./Scene.jsx";
import Setup from "./Setup.jsx";
import Say from "./Say.jsx";
import Meeting from "./Meeting.jsx";
import Chat from "./Chat.jsx";
import Jobs from "./Jobs.jsx";
import You from "./You.jsx";

const PAGES = [["today", "Today"], ["schedule", "Schedule"], ["news", "News"], ["say", "Say it"], ["meet", "Meeting"], ["chat", "Chat"], ["jobs", "Jobs"], ["you", "You"]];

// A phone shows five. Schedule and News are on Today there.
const WIDE_ONLY = ["schedule", "news"];

const TITLES = {
  schedule: ["Your schedule", "Today and the next six days."], news: ["News in your field", "Up to three real stories a day, each with its source."],
  say: ["What do you want to say?", "Speak or type it roughly. You get a message you can send."],
  meet: ["Get ready for a meeting", "Give me your rough points. You get a script that fits your time."],
  chat: ["Ask me anything", "I already know your work and your plans."],
  jobs: ["Jobs that fit you"], you: ["Your settings"],
};

// The page is part of the address, so the browser's and the phone's own Back button work.
const readPage = () => {
  const [, page, part] = window.location.hash.match(/^#\/(\w+)(?:\/(\w+))?$/) || [];
  return PAGES.some(([id]) => id === page) ? [page, part || null] : ["today", null];
};

function Privacy({ onDone, onLeave }) {
  const { busy, problem, run } = useTask();
  return (
    <main className="notice card">
      <Logo />
      <h1>Before you start</h1>
      <p>To write and answer, this app sends your words and your plans to Google's Gemini AI. On the free plan, Google may use them to improve its products.</p>
      <ul>
        <li><b>Leave out company secrets,</b> client names and other people's private details.</li>
        <li>I hide emails, phone numbers, links and your name in text. I can't hide them in voice recordings.</li>
        <li>I never send messages, change your calendar or apply for jobs. You always do that yourself.</li>
        <li>AI makes mistakes. Read everything before you use it.</li>
      </ul>
      <Problem text={problem} />
      <button type="button" className="main" disabled={!!busy} onClick={() => run("agree", async () => { await api("agree", { body: {} }); await onDone(); })}>I understand</button>
      <button type="button" className="link" onClick={onLeave}>Sign out</button>
    </main>
  );
}

// Opened from a phone's home screen, people want to sign in, not read about the product.
const installed = window.matchMedia("(display-mode: standalone)").matches;

export default function App() {
  const [me, setMe] = useState(undefined);
  const [next, setNext] = useState(null);
  const moves = useRef(0);
  const [target, setTarget] = useState(null);
  const [problem, setProblem] = useState("");
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const moved = () => { const h = window.location.hash; setHash(h); if (!h.startsWith("#/you")) setTarget(null); if (h !== "#control") window.scrollTo({ top: 0, behavior: "instant" }); };
    window.addEventListener("hashchange", moved);
    return () => window.removeEventListener("hashchange", moved);
  }, []);
  const load = useCallback(() => api("me").then(setMe).catch((e) => (e.status === 401 ? setMe(null) : setProblem(e.message))), []);
  useEffect(() => { load(); }, [load]);
  const [page, part] = readPage();
  const go = (id, section) => { moves.current += 1; window.location.hash = `#/${id}${section ? `/${section}` : ""}`; };
  const back = () => { if (moves.current > 0) { moves.current -= 1; window.history.back(); } else window.location.replace("#/today"); };
  const enter = async () => { moves.current = 0; window.location.replace("#/today"); await load(); };
  const leave = async () => { await api("signout", { body: {} }).catch(() => {}); stopRinging(); window.location.replace("#home"); setMe(null); };
  const ready = !!me?.profile.setup_done;
  useEffect(() => {
    if (!ready) return;
    api("today").then((d) => setNext(d.today.find((p) => p.time && !p.done && hourOf(p.time) >= nowHour()) || null)).catch(() => {});
  }, [ready, hash]);

  if (me === undefined) return problem ? <main className="notice card"><Logo /><Problem text={problem} /><button type="button" className="main" onClick={() => { setProblem(""); load(); }}>Try again</button></main> : null;
  if (me === null) {
    const form = hash === "#signin" || hash === "#signup" || native || (installed && hash !== "#home");
    return form ? <SignIn fresh={hash === "#signup"} onDone={enter} /> : <Landing />;
  }
  if (!me.profile.agreed_at) return <Privacy onDone={load} onLeave={leave} />;
  if (!me.profile.setup_done) return <Setup me={me} reload={load} onLeave={leave} />;
  const pages = PAGES.filter(([id]) => id !== "jobs" || me.profile.job_search);
  return (
    <div className={`shell ${skyNow()} on-${page}`}>
      <Scene />
      <header className="topbar"><div className="in">
        {page === "today" ? <Logo /> : <><button type="button" className="clear back phone" onClick={back}><Icon name="back" size={20} />Back</button><span className="desk"><Logo /></span></>}
        <nav aria-label="Main" className="menu">
          {pages.map(([id, name]) => (
            <button key={id} type="button" className={id === "you" ? "phone" : WIDE_ONLY.includes(id) ? "desk" : ""} aria-current={page === id ? "page" : undefined} onClick={() => go(id)}><Icon name={id === "schedule" ? "week" : id} /><span>{name}</span></button>
          ))}
        </nav>
        {next && page !== "today" && <button type="button" className="nextchip" title={next.title} onClick={() => go("today")}><span>Next {untilText(next.time)}</span><b className="desk">{next.title}</b></button>}
        <button type="button" className="who desk" aria-current={page === "you" ? "page" : undefined} aria-label="Your settings" onClick={() => go("you")}><span className="face">{me.name[0].toUpperCase()}</span><span className="desk">{me.name.split(" ")[0]}</span></button>
      </div></header>
      <main>
        {page !== "today" && <header className="band"><div className="in">
          <button type="button" className="clear back desk" onClick={back}><Icon name="back" size={20} />Back</button>
          <h1>{TITLES[page][0]}</h1>{TITLES[page][1] && <p>{TITLES[page][1]}</p>}</div></header>}
        {page === "today" && <Today me={me} go={go} />}
        {page === "schedule" && <Schedule me={me} go={go} />}
        {page === "news" && <News me={me} go={go} />}
        {page === "say" && <Say me={me} />}
        {page === "meet" && <Meeting me={me} />}
        {page === "chat" && <Chat />}
        {page === "jobs" && <Jobs me={me} go={go} onResume={(job) => { go("you", "resume"); setTarget(job); }} />}
        {page === "you" && <You tab={part || (target ? "resume" : "profile")} onTab={(id) => go("you", id)} go={go} me={me} reload={load} target={target} clearTarget={() => setTarget(null)} onSignedOut={() => { stopRinging(); window.location.replace("#home"); setMe(null); }} />}
      </main>
    </div>
  );
}
