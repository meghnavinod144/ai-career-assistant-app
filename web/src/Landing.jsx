import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { DayLine, skyNow } from "./Day.jsx";
import { native } from "./native.js";
import { Icon, Logo, Problem, useTask } from "./ui.jsx";

// Four moments of one working day. Moving the sun shows what the app does at that time.
const MOMENTS = [
  { hour: 8, time: "8:00 AM", name: "Briefing", sky: "dawn", title: "Know your day in a minute",
    card: <><p className="lock"><Logo mark /><span><b>Your day is ready</b>2 meetings, 1 thing due. Your preparation is ready.</span></p>
      <ul className="mini"><li><b>10:00 AM</b>Client call with Northwind</li><li><b>2:30 PM</b>Design review</li><li><b>5:00 PM</b>Sign the venue contract</li></ul></> },
  { hour: 10, time: "10:00 AM", name: "Meetings", sky: "day", title: "Walk in knowing what to say",
    card: <><p><b>Thanks for joining. I have three quick updates.</b></p><ol><li>The first design is finished.</li><li>Testing starts on Monday.</li><li>I need your approval on the colours.</li></ol><p className="ask">They may ask: “When can we see it?”</p></> },
  { hour: 14.5, time: "2:30 PM", name: "Messages", sky: "day", title: "Rough thought in, finished message out",
    card: <><p className="rough">cant do 3, client call moved. 4 ok? will send deck friday</p><p>Hi Priya, my client call has moved, so I can't make 3 PM. Would 4 PM work for you? I'll send the deck on Friday.</p></> },
  { hour: 18.5, time: "6:30 PM", name: "Promises", sky: "dusk", title: "Remember what you promised",
    card: <><p>You told Priya you'd send the deck on Friday.</p><p className="kept"><Icon name="check" size={20} />Added to Friday</p><p className="ask">If Friday passes and it isn't done, your briefing says so.</p></> },
];

export function Landing() {
  const [hour, setHour] = useState(5.2);
  useEffect(() => { const t = setTimeout(() => setHour((h) => (h === 5.2 ? 8 : h)), 250); return () => clearTimeout(t); }, []);
  const at = hour < 9.2 ? 0 : hour < 12.5 ? 1 : hour < 16.8 ? 2 : 3;
  const now = MOMENTS[at];
  return (
    <div className="site">
      <section className={`hero ${now.sky}`}>
        {["dawn", "day", "dusk"].map((s) => <div key={s} className={`layer ${s}${now.sky === s ? " on" : ""}`} aria-hidden="true" />)}
        <header className="top"><Logo />
          <div className="row"><a className="button clear" href="#signin">Sign in</a><a className="button light" href="#signup">Get started</a></div>
        </header>
        <div className="pitch">
          <div>
            <h1>Your workday, ready before you are.</h1>
            <p className="lead">AI Career Assistant reads your calendar, prepares your meetings and briefs you every morning.</p>
            <a className="button light big" href="#signup">Get started</a>
          </div>
          <div className="moment" aria-live="polite" key={at}><h2>{now.title}</h2><div className="card">{now.card}</div></div>
        </div>
        <div className="scrub">
          <DayLine hour={hour} from={5} to={21.5}>
            <input type="range" min={5.2} max={21} step={0.1} value={hour} onChange={(e) => setHour(Number(e.target.value))} aria-label="Time of day" aria-valuetext={`${now.time}, ${now.name}`} />
          </DayLine>
          <div className="stops" role="group" aria-label="Moments in the day">
            {MOMENTS.map((m, i) => <button key={m.time} type="button" aria-pressed={i === at} onClick={() => setHour(m.hour)}><b>{m.name}</b>{m.time}</button>)}
          </div>
        </div>
      </section>
      <main>
        <section className="more">
          <h2>One place for the rest of your work</h2>
          <dl>
            <div><dt><Icon name="chat" />Chat that knows your work</dt><dd>Ask about your day, practise an interview or think something through, by text or voice.</dd></div>
            <div><dt><Icon name="doc" />A resume you can defend</dt><dd>Every bullet point comes from a fact you confirmed, and shows you which one.</dd></div>
            <div><dt><Icon name="today" />News from your field</dt><dd>Up to three items a day, each with a link. If nothing matters, it says so.</dd></div>
            <div><dt><Icon name="jobs" />Optional job search</dt><dd>Turn it on to see matching openings, with the reasons they fit.</dd></div>
          </dl>
        </section>
        <section id="control" className="control">
          <h2>It prepares. You decide.</h2>
          <ul>
            <li><b>It never sends anything.</b> You copy the message and send it yourself.</li>
            <li><b>It never adds things on its own.</b> You approve every plan and every fact it suggests.</li>
            <li><b>You can delete everything.</b> Remove your account and all your data at any time.</li>
          </ul>
          <p>Your words are processed by Google's Gemini AI. On its free plan, Google may use them to improve its products, so leave out confidential details.</p>
        </section>
      </main>
      <footer className="foot"><Logo /><p>AI can make mistakes. Check important details before you use them.</p><a className="button main" href="#signup">Get started</a></footer>
    </div>
  );
}

export function SignIn({ fresh, onDone }) {
  const [form, setForm] = useState({ name: "", email: "", password: "", invite: "" });
  const [invite, setInvite] = useState(false);
  const { busy, problem, run, setProblem } = useTask();
  useEffect(() => { setProblem(""); if (fresh) api("health").then((h) => setInvite(h.invite)).catch(() => {}); }, [fresh]);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const submit = (e) => { e.preventDefault(); run("go", async () => { await api(fresh ? "signup" : "signin", { body: form }); await onDone(); }); };
  return (
    <main className="door">
      <div className="doorform">
        <div className="row">{native ? <Logo /> : <a className="button quiet back" href="#home"><Icon name="back" size={20} />Back</a>}</div>
        <form onSubmit={submit} className="stack">
          {!native && <Logo />}
          <div><h1>{fresh ? "Create your account" : "Welcome back"}</h1><p className="note">{fresh ? "Setup takes about two minutes." : "Sign in to see your day."}</p></div>
          {fresh && <label className="field">Your name<input autoComplete="name" required value={form.name} onChange={set("name")} /></label>}
          <label className="field">Email<input type="email" autoComplete="email" required value={form.email} onChange={set("email")} /></label>
          <label className="field">Password<input type="password" required minLength={fresh ? 10 : 1} autoComplete={fresh ? "new-password" : "current-password"} value={form.password} onChange={set("password")} />{fresh && <span className="note">At least 10 characters</span>}</label>
          {fresh && invite && <label className="field">Invite code<input required autoComplete="off" autoCapitalize="none" value={form.invite} onChange={set("invite")} /><span className="note">Ask the person who shared this app with you</span></label>}
          <Problem text={problem} />
          <button className="main big" disabled={!!busy}>{busy ? "One moment" : fresh ? "Create account" : "Sign in"}</button>
          <p className="swap">{fresh ? "Already have an account?" : "New here?"} <a href={fresh ? "#signin" : "#signup"}>{fresh ? "Sign in" : "Create an account"}</a></p>
        </form>
      </div>
      <div className={`doorsky sky ${skyNow()}`} aria-hidden="true"><p>It's {new Date().toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", hour12: true })}.<br />{new Date().getHours() < 17 ? "Let's see what's next." : "Let's get tomorrow ready."}</p><DayLine hour={new Date().getHours() + new Date().getMinutes() / 60} /></div>
    </main>
  );
}
