import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { DayLine, clockTime, hourOf, nowHour, untilText } from "./Day.jsx";
import Rehearse from "./Rehearse.jsx";
import { NewsList, noNews } from "./News.jsx";
import { Add, PlanList, Week, dayName, daysFrom, spotlight, useDay } from "./Plans.jsx";
import { Icon, PLAN_KINDS, Problem, playSound, useTask } from "./ui.jsx";

const hello = (hour = new Date().getHours()) => (hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening");

// The one thing to look at now: the next meeting, then what's due, then what comes after today.
function pickNext(data, hour) {
  const left = data.today.filter((p) => !p.done);
  const timed = left.find((p) => p.time && hourOf(p.time) >= hour);
  if (timed) return [timed, `Next, ${untilText(timed.time)}`];
  const focus = (data.briefing?.focus || []).map((f) => [...data.late, ...left].find((p) => p.id === f.plan_id)).find((p) => p && !p.time);
  const due = focus || left.find((p) => !p.time) || data.late[0];
  if (due) return [due, due.day < data.day ? "Still waiting for you" : "Still to do today"];
  const soon = data.week.find((p) => !p.done);
  if (!soon) return [null, ""];
  return [soon, `First ${soon.day === daysFrom(data.day, 1) ? "tomorrow" : `on ${dayName(soon.day)}`}`];
}

function NextCard({ plan, label, why, onOpen, onChange, onConnect }) {
  const [practising, setPractising] = useState(false);
  const { busy, problem, run } = useTask();
  if (!plan) return <section className="panel next"><h2>Start with your calendar</h2><div><p>Your meetings appear here, and I prepare you for each one.</p><div className="row"><button type="button" className="main" onClick={onConnect}>Connect my calendar</button></div></div></section>;
  const speak = plan.kind === "meeting" || plan.kind === "event";
  return (
    <section className="panel next"><h2>{label}</h2>
      <div>
        <p className="big">{plan.title}</p>
        <p className="note">{[plan.time && clockTime(plan.time), plan.person, PLAN_KINDS[plan.kind]].filter(Boolean).join(", ")}</p>
        {plan.prep ? <p className="open"><span>Your opening line</span>{plan.prep.opening}</p> : why && <p className="open">{why}</p>}
        <div className="row">
          {plan.prep ? <><button type="button" className="main" onClick={() => setPractising(true)}>Rehearse it</button><button type="button" onClick={() => onOpen(plan, "script")}>See everything</button></>
            : speak ? <button type="button" className="main" onClick={() => onOpen(plan, "form")}>Prepare me</button>
              : <button type="button" className="main" disabled={!!busy} onClick={() => run("done", async () => { await api(`plans/${plan.id}/done`, { body: { done: true } }); onChange(); })}>Mark as done</button>}
        </div>
        <Problem text={problem} />
      </div>
      {practising && <Rehearse plan={plan.prep} onClose={() => setPractising(false)} />}
    </section>
  );
}

function Hello({ me, data, load, go }) {
  const { busy, problem, run } = useTask();
  const brief = data?.briefing;
  const plans = data ? [...data.late, ...data.today, ...data.week] : [];
  const make = () => run("make", async () => { await api("briefing", { body: {} }); await load(); });
  const hear = () => run("hear", async () => playSound(await api("briefing/audio", { raw: true })));
  const finished = data?.today.length > 0 && !data.late.length && data.today.every((p) => p.done);
  const words = !data ? "" : !plans.length ? "Nothing is planned yet. Add something below and I'll keep track of it."
    : finished ? "Everything for today is done."
      : !brief ? "Your briefing isn't ready yet. Make it now, and I'll prepare your meetings too."
        : brief.summary || "Your plans are below. I couldn't write the summary this time.";
  return (
    <header className="hello">
      <div><p className="date">{data ? dayName(data.day) : " "}</p><h1>{hello()}, {me.name.split(" ")[0]}</h1><p className="lead">{words}</p></div>
      <div className="row">
        {brief?.spoken && <button type="button" className="light" disabled={!!busy} onClick={hear}><Icon name="play" size={20} />{busy === "hear" ? "Getting the voice" : "Listen to my day"}</button>}
        {plans.length > 0 && <button type="button" className={brief ? "clear" : "light"} disabled={!!busy} onClick={make}>{busy === "make" ? "Looking at your day" : brief ? "Update" : "Make my briefing"}</button>}
      </div>
      <Problem text={problem} />
    </header>
  );
}

function Tiles({ data, me, go, toPlans }) {
  const left = data.today.filter((p) => !p.done), speak = (p) => p.kind === "meeting" || p.kind === "event";
  const tiles = [
    ["meet", left.filter(speak).length, "Meetings today", toPlans], ["check", left.filter((p) => !speak(p)).length, "Due today", toPlans],
    ["clock", data.late.length, "Late", toPlans, data.late.length > 0 && "red"], ["doc", left.filter((p) => p.prep).length, "Prepared", toPlans, "green"],
    ["news", data.briefing?.news.length || 0, "News for you", () => go("news"), "sun"],
  ];
  return <div className="tiles">{tiles.map(([icon, n, name, act, tone]) => <button key={name} type="button" className={`tile ${tone || ""}`} onClick={act}><span><Icon name={icon} size={20} /></span><b>{n}</b>{name}</button>)}</div>;
}

// Small things worth knowing. Every line comes from the plans themselves, never from the AI.
function Updates({ data, me, onOpen, go }) {
  const tomorrow = data.week.find((p) => p.day === daysFrom(data.day, 1));
  const lines = [
    ...data.late.map((p) => ["red", "clock", `${p.title} is late`, p.person ? `You owe this to ${p.person}` : "It's still waiting for you", () => onOpen(p)]),
    ...data.today.filter((p) => p.prep && !p.done).map((p) => ["green", "doc", `${p.title} is prepared`, `${p.prep.points.length} points to say, ${p.prep.questions?.length || 0} likely questions`, () => onOpen(p, "script")]),
    tomorrow && ["", "meet", `Tomorrow starts with ${tomorrow.title}`, [tomorrow.time && clockTime(tomorrow.time), tomorrow.person].filter(Boolean).join(", ") || PLAN_KINDS[tomorrow.kind], () => go("schedule")],
    me.profile.brief_on ? ["", "today", "Next briefing is set", `Tomorrow at ${clockTime(me.profile.brief_time)}`, () => go("you", "morning")] : ["", "today", "Get this every morning", "Choose a time for your briefing", () => go("you", "morning")],
  ].filter(Boolean).slice(0, 5);
  return <section className="panel"><h2>Updates</h2><ul className="updates">{lines.map(([tone, icon, title, text, act]) => <li key={title}><button type="button" onClick={act}><span className={`dot ${tone}`}><Icon name={icon} size={18} /></span><span><b>{title}</b>{text}</span></button></li>)}</ul></section>;
}

export default function Today({ me, go }) {
  const { data, load, problem } = useDay();
  const [request, setRequest] = useState(null);
  const [hour, setHour] = useState(nowHour());
  useEffect(() => { const t = setInterval(() => setHour(nowHour()), 30000); return () => clearInterval(t); }, []);
  const open = (plan, what) => { if (plan.day > data.day) { go("schedule"); return; } setRequest({ id: plan.id, open: what }); spotlight(plan.id, !!what); };
  const brief = data?.briefing;
  const timed = (data?.today || []).filter((p) => p.time).map((p) => ({ ...p, ready: !!p.prep }));
  const times = timed.map((p) => hourOf(p.time));
  const [next, label] = data ? pickNext(data, hour) : [null, ""];
  const done = data?.today.filter((p) => p.done).length;
  const toPlans = () => document.getElementById("plans")?.scrollIntoView({ block: "start", behavior: "smooth" });
  return (
    <div className="page dash">
      <Hello {...{ me, data, load, go }} />
      <Problem text={problem} />
      {data && <>
        <div className="first">
          <section className="glass" aria-label="Your day"><DayLine hours hour={hour} marks={timed} from={Math.floor(Math.min(6, ...times))} to={Math.ceil(Math.max(22, ...times))} onPick={(p) => open(p)} /></section>
          <NextCard key={next?.id} plan={next} label={label} why={brief?.focus?.find((f) => f.plan_id === next?.id)?.why} onOpen={open} onChange={load} onConnect={() => go("you", "connections")} />
        </div>
        <Tiles {...{ data, me, go, toPlans }} />
        <Add onAdded={load} />
        <div className="board">
          <section className="panel" id="plans"><h2>Your plans today{data.today.length > 0 && <span>{done} of {data.today.length} done</span>}</h2>
            {data.late.length > 0 && <PlanList {...{ data, me, load, request }} items={data.late} late />}
            {data.today.length ? <PlanList {...{ data, me, load, request }} items={data.today} /> : <p className="note">Nothing planned. The day is yours.</p>}</section>
          <div className="stack">
            <section className="panel"><h2>News in your field<button type="button" className="link" onClick={() => go("news")}>See all</button></h2>
              {!me.profile.news_topics ? <><p className="note">Choose your topics, and I'll bring up to three stories each morning.</p><div className="row"><button type="button" onClick={() => go("you", "morning")}>Choose topics</button></div></>
                : brief?.news.length ? <NewsList news={brief.news} /> : <p className="note">{noNews(brief)}</p>}</section>
            <Updates {...{ data, me, go }} onOpen={open} />
          </div>
        </div>
        <section className="panel"><h2>Your week<button type="button" className="link" onClick={() => go("schedule")}>Open schedule</button></h2><Week data={data} onPick={open} /></section>
      </>}
    </div>
  );
}
