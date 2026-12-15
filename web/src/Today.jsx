import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { DayLine, clockTime, hourOf, nowHour, skyNow, untilText } from "./Day.jsx";
import { Script } from "./Meeting.jsx";
import Rehearse from "./Rehearse.jsx";
import { AddPlan, Icon, Language, MicButton, PLAN_KINDS, Problem, Working, playSound, useTask } from "./ui.jsx";

const dayName = (day) => new Date(`${day}T12:00`).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });

const hello = (hour = new Date().getHours()) => (hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening");

function Prepare({ plan, me, onReady }) {
  const [form, setForm] = useState({ notes: plan.notes, minutes: plan.prep?.minutes || 2, language: plan.prep?.language || me.profile.write_language });
  const { busy, problem, run } = useTask();
  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));
  const go = (e) => { e.preventDefault(); run("prepare", async () => { await api(`plans/${plan.id}/prepare`, { body: form }); onReady(); }); };
  return (
    <form className="stack" onSubmit={go}>
      <label className="field" htmlFor={`n${plan.id}`}>What will you talk about?</label>
      <div className="withmic">
        <textarea id={`n${plan.id}`} rows={3} maxLength={4000} value={form.notes} onChange={(e) => set("notes")(e.target.value)} placeholder="In any language, in any order" />
        <MicButton small onText={(t) => setForm((f) => ({ ...f, notes: f.notes ? `${f.notes} ${t}` : t }))} />
      </div>
      <div className="two">
        <label className="field">Minutes to speak<input type="number" min={1} max={20} value={form.minutes} onChange={(e) => set("minutes")(Number(e.target.value))} /></label>
        <Language label="They speak" value={form.language} onChange={set("language")} />
      </div>
      <button className="main" disabled={form.notes.trim().length < 3 || !!busy}>Prepare me</button>
      {busy && <Working text="Preparing what you'll say" />}
      <Problem text={problem} />
    </form>
  );
}


function Plan({ plan, me, late, why, past, request, onChange }) {
  const [open, setOpen] = useState("");
  const { busy, problem, run } = useTask();
  const speak = plan.kind === "meeting" || plan.kind === "event";
  const flip = (name) => setOpen(open === name ? "" : name);
  useEffect(() => { if (request?.id === plan.id && request.open) setOpen(request.open); }, [request, plan.id]);
  return (
    <li className={`plan${plan.time ? "" : " untimed"}`} id={`plan-${plan.id}`}>
      {plan.time && <span className="time">{clockTime(plan.time)}</span>}
      <input type="checkbox" aria-label={`Done: ${plan.title}`} checked={!!plan.done} disabled={!!busy}
        onChange={(e) => { const done = e.target.checked; run("done", async () => { await api(`plans/${plan.id}/done`, { body: { done } }); onChange(); }); }} />
      <div className="what">
        <p className={plan.done ? "done" : ""}><b>{plan.title}</b></p>
        <p className="note">{late && <span className="late">Was due {dayName(plan.day)}. </span>}{[PLAN_KINDS[plan.kind], plan.person].filter(Boolean).join(", ")}</p>
        {why && !plan.done && <p className="why">{why}</p>}
        {!plan.done && ((speak && !past) || plan.prep) && (
          <div className="row">
            {plan.prep && <button type="button" className="ready" aria-expanded={open === "script"} onClick={() => flip("script")}>{open === "script" ? "Close" : "See my preparation"}</button>}
            {speak && !past && <button type="button" className={plan.prep ? "link" : ""} aria-expanded={open === "form"} onClick={() => flip("form")}>{plan.prep ? "Prepare again" : "Prepare me"}</button>}
          </div>
        )}
        <Problem text={problem} />
      </div>
      {!plan.from_calendar && <button type="button" className="bin" aria-label={`Delete ${plan.title}`} title="Delete" disabled={!!busy} onClick={() => run("delete", async () => { await api(`plans/${plan.id}`, { method: "DELETE" }); onChange(); })}><Icon name="close" size={16} /></button>}
      {open && <div className="wide">
        {open === "script" && plan.prep && <div className="result"><Script plan={plan.prep} /></div>}
        {open === "form" && <Prepare plan={plan} me={me} onReady={() => { setOpen("script"); onChange(); }} />}
      </div>}
    </li>
  );
}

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
  const tomorrow = new Date(new Date(`${data.day}T12:00`).getTime() + 864e5).toLocaleDateString("sv");
  return [soon, `First ${soon.day === tomorrow ? "tomorrow" : `on ${dayName(soon.day)}`}`];
}

function NextCard({ plan, label, why, onOpen, onChange, onConnect }) {
  const [practising, setPractising] = useState(false);
  const { busy, problem, run } = useTask();
  if (!plan) return <div className="moment"><h2>Start with your calendar</h2><div className="card"><p>Your meetings appear here, and I prepare you for each one.</p><div className="row"><button type="button" className="main" onClick={onConnect}>Connect my calendar</button></div></div></div>;
  const speak = plan.kind === "meeting" || plan.kind === "event";
  return (
    <div className="moment"><h2>{label}</h2>
      <div className="card">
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
    </div>
  );
}

function Sky({ me, data, onMade, onConnect, onOpen }) {
  const { busy, problem, run } = useTask();
  const [hour, setHour] = useState(nowHour());
  useEffect(() => { const t = setInterval(() => setHour(nowHour()), 30000); return () => clearInterval(t); }, []);
  const brief = data?.briefing;
  const plans = data ? [...data.late, ...data.today, ...data.week] : [];
  const make = () => run("make", async () => { await api("briefing", { body: {} }); await onMade(); });
  const hear = () => run("hear", async () => playSound(await api("briefing/audio", { raw: true })));
  const timed = (data?.today || []).filter((p) => p.time).map((p) => ({ ...p, ready: !!p.prep }));
  const times = timed.map((p) => hourOf(p.time));
  const [next, label] = data ? pickNext(data, hour) : [null, ""];
  const finished = data?.today.length > 0 && !data.late.length && data.today.every((p) => p.done);
  const words = !data ? "" : !plans.length ? "Nothing is planned yet. Add something below and I'll keep track of it."
    : finished ? "Everything for today is done."
      : !brief ? "Your briefing isn't ready yet. Make it now, and I'll prepare your meetings too."
        : brief.summary || "Your plans are below. I couldn't write the summary this time.";
  return (
    <section className={`sky now ${skyNow(hour)}`} aria-label="Briefing"><div className="in">
      <div className="greet">
        <p className="date">{data ? dayName(data.day) : " "}</p>
        <h1><span>{hello()},</span> <span>{me.name.split(" ")[0]}</span></h1>
        <p className="lead">{words}</p>
        <div className="row">
          {brief?.spoken && <button type="button" className="light big" disabled={!!busy} onClick={hear}><Icon name="play" size={20} />{busy === "hear" ? "Getting the voice" : "Listen to my day"}</button>}
          {plans.length > 0 && <button type="button" className={brief ? "clear big" : "light big"} disabled={!!busy} onClick={make}>{busy === "make" ? "Looking at your day" : brief ? "Update" : "Make my briefing"}</button>}
        </div>
        <Problem text={problem} />
      </div>
      {data && <NextCard key={next?.id} plan={next} label={label} why={brief?.focus?.find((f) => f.plan_id === next?.id)?.why} onOpen={onOpen} onChange={onMade} onConnect={onConnect} />}
      <DayLine hours hour={hour} marks={timed} from={Math.floor(Math.min(6, ...times))} to={Math.ceil(Math.max(22, ...times))} onPick={(p) => onOpen(p)} />
    </div></section>
  );
}

function Add({ onAdded }) {
  const [text, setText] = useState("");
  const [found, setFound] = useState(null);
  const { busy, problem, run } = useTask();
  const find = () => text.trim().length > 2 && !busy && run("find", async () => { setFound(null); const items = await api("plans/find", { body: { text } }); setFound(items); if (items.length) setText(""); });
  return (
    <section className="quick" aria-label="Add a plan">
      <form onSubmit={(e) => { e.preventDefault(); find(); }}>
        <MicButton small onText={(t) => setText((v) => (v ? `${v} ${t}` : t))} />
        <textarea aria-label="Add a plan" rows={1} maxLength={8000} value={text} onChange={(e) => setText(e.target.value)} placeholder={window.innerWidth < 600 ? "Add a plan" : "Add a plan, or paste a message and I'll find the plans in it"}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); find(); } }} />
        <button className="main" disabled={text.trim().length < 3 || !!busy}>Add</button>
      </form>
      {busy && <Working text="Finding the meetings, deadlines and promises" />}
      <Problem text={problem} />
      {found?.length === 0 && <p role="status">I didn't find a meeting, deadline or promise there. <button type="button" className="link" onClick={() => setFound([{ kind: "task", title: text.slice(0, 200), manual: true }])}>Fill it in myself</button></p>}
      {found?.map((f, i) => <AddPlan key={`${f.title}${i}`} item={f} onAdded={onAdded} />)}
    </section>
  );
}

export default function Today({ me, go }) {
  const [data, setData] = useState(null);
  const [request, setRequest] = useState(null);
  const { problem, setProblem } = useTask();
  const load = () => api("today").then((d) => { setData(d); setProblem(""); }).catch((e) => setProblem(e.message));
  useEffect(() => {
    load();
    const back = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);
  const open = (plan, what) => {
    setRequest({ id: plan.id, open: what });
    const row = document.getElementById(`plan-${plan.id}`);
    row?.classList.remove("seen");
    requestAnimationFrame(() => { row?.classList.add("seen"); row?.scrollIntoView({ block: what ? "start" : "center", behavior: "smooth" }); });
  };
  const connect = () => go("you", "connections");
  const brief = data?.briefing;
  const why = Object.fromEntries((brief?.focus || []).map((f) => [f.plan_id, f.why]));
  const list = (items, extra) => <ul className="plans">{items.map((p) => <Plan key={p.id} plan={p} me={me} why={why[p.id]} past={p.day < data.day || (p.day === data.day && !!p.time && hourOf(p.time) < nowHour())} request={request} onChange={load} {...extra} />)}</ul>;
  const days = data ? [...new Set(data.week.map((p) => p.day))] : [];
  const done = data?.today.filter((p) => p.done).length;
  return (
    <>
      <Sky me={me} data={data} onMade={load} onConnect={connect} onOpen={open} />
      <div className="page">
        <Add onAdded={load} />
        <Problem text={problem} />
        {data && <div className="board">
          <div>
            {data.late.length > 0 && <section className="list"><h2>Late</h2>{list(data.late, { late: true })}</section>}
            <section className="list"><h2>Today{data.today.length > 0 && <span>{done} of {data.today.length} done</span>}</h2>{data.today.length ? list(data.today) : <p className="note">Nothing planned. The day is yours.</p>}</section>
            {days.map((day) => <section key={day} className="list"><h2>{dayName(day)}</h2>{list(data.week.filter((p) => p.day === day))}</section>)}
          </div>
          <aside>
            {brief && me.profile.news_topics && (
              <section><h2>News in your field</h2>
                {brief.news.length ? <ul className="news">{brief.news.map((n) => <li key={n.url}><a href={n.url} target="_blank" rel="noreferrer">{n.line}</a><p className="note">{n.source || "Open the source"}</p></li>)}</ul>
                  : <p className="note">{brief.problems.includes("news") ? "I couldn't check the news this time." : "Nothing important today."}</p>}
              </section>
            )}
            {!me.profile.brief_on && <section><h2>Get this every morning</h2><p className="note">Choose a time, and your day will be ready when you wake up.</p><button type="button" onClick={() => go("you", "morning")}>Set up my morning</button></section>}
            <button type="button" className="link start" onClick={connect}>Manage connected calendars</button>
          </aside>
        </div>}
      </div>
    </>
  );
}
