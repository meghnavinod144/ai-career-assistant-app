import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { clockTime, hourOf, nowHour } from "./Day.jsx";
import { Script } from "./Meeting.jsx";
import { AddPlan, Icon, Language, MicButton, PLAN_KINDS, Problem, Working, useTask } from "./ui.jsx";

const dateOf = (day) => new Date(`${day}T12:00`);
export const dayName = (day) => dateOf(day).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
export const daysFrom = (day, n) => new Date(dateOf(day).getTime() + n * 864e5).toLocaleDateString("sv");

// Today, Schedule and News all show the same day, so they read it the same way.
export function useDay() {
  const [data, setData] = useState(null);
  const { problem, setProblem } = useTask();
  const load = () => api("today").then((d) => { setData(d); setProblem(""); }).catch((e) => setProblem(e.message));
  useEffect(() => {
    load();
    const back = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);
  return { data, load, problem };
}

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

export function PlanList({ items, data, me, load, request, late }) {
  const why = Object.fromEntries((data.briefing?.focus || []).map((f) => [f.plan_id, f.why]));
  const past = (p) => p.day < data.day || (p.day === data.day && !!p.time && hourOf(p.time) < nowHour());
  return <ul className="plans">{items.map((p) => <Plan key={p.id} plan={p} me={me} why={why[p.id]} past={past(p)} late={late} request={request} onChange={load} />)}</ul>;
}

export function Add({ onAdded }) {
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

export function Week({ data, onPick, most = 3 }) {
  const all = [...data.today, ...data.week];
  return (
    <ol className="week">
      {[0, 1, 2, 3, 4, 5, 6].map((n) => {
        const day = daysFrom(data.day, n), items = all.filter((p) => p.day === day);
        return (
          <li key={day} className={n ? "" : "first-day"} aria-label={dayName(day)}>
            <p className="dayhead"><span>{n ? dateOf(day).toLocaleDateString(undefined, { weekday: "short" }) : "Today"}</span><b>{dateOf(day).getDate()}</b></p>
            {items.slice(0, most).map((p) => <button key={p.id} type="button" className={`slot ${p.kind}${p.done ? " done" : ""}`} onClick={() => onPick(p)}>{p.time && <span>{clockTime(p.time)}</span>}{p.title}</button>)}
            {items.length > most && <p className="note">{items.length - most} more</p>}
            {!items.length && <p className="note free">Free</p>}
          </li>
        );
      })}
    </ol>
  );
}

export function Schedule({ me, go }) {
  const { data, load, problem } = useDay();
  const [request, setRequest] = useState(null);
  const show = (p) => { setRequest({ id: p.id }); spotlight(p.id); };
  const days = data ? [...new Set(data.week.map((p) => p.day))] : [];
  return (
    <div className="page dash">
      <Add onAdded={load} />
      <Problem text={problem} />
      {data && <>
        <section className="panel"><Week data={data} onPick={show} most={5} /></section>
        <div className="pair">
          {data.late.length > 0 && <section className="panel"><h2>Late</h2><PlanList {...{ data, me, load, request }} items={data.late} late /></section>}
          {data.today.length > 0 && <section className="panel"><h2>Today</h2><PlanList {...{ data, me, load, request }} items={data.today} /></section>}
          {days.map((day) => <section key={day} className="panel"><h2>{dayName(day)}</h2><PlanList {...{ data, me, load, request }} items={data.week.filter((p) => p.day === day)} /></section>)}
          <section className="panel"><h2>Your calendars</h2><p className="note">Connect Google, Outlook or iCloud, and your events appear here by themselves.</p><div className="row"><button type="button" onClick={() => go("you", "connections")}>Manage calendars</button></div></section>
        </div>
      </>}
    </div>
  );
}

export function spotlight(id, top) {
  const row = document.getElementById(`plan-${id}`);
  row?.classList.remove("seen");
  requestAnimationFrame(() => { row?.classList.add("seen"); row?.scrollIntoView({ block: top ? "start" : "center", behavior: "smooth" }); });
}
