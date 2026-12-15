import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { Icon, Problem, Working, useTask } from "./ui.jsx";

const CALENDARS = [
  { id: "google", name: "Google Calendar", steps: ["On a computer, open Google Calendar and go to Settings.", "Choose your calendar on the left.", "Copy “Secret address in iCal format”."] },
  { id: "outlook", name: "Outlook calendar", steps: ["On outlook.com, open Settings, Calendar, then Shared calendars.", "Under Publish a calendar, choose “Can view all details”.", "Copy the ICS link."] },
  { id: "icloud", name: "iCloud calendar", steps: ["In Calendar on your iPhone, tap Calendars, then the info button next to one.", "Turn on Public Calendar and copy the link.", "Anyone with this link can see that calendar, so don't use it for private events."] },
];
const LATER = [["Gmail", "mail"], ["Outlook mail", "mail"], ["Slack", "chat"]];

export default function Connections({ go }) {
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState("");
  const [link, setLink] = useState("");
  const { busy, problem, run, setProblem } = useTask();
  const load = () => api("calendars").then(setItems).catch((e) => setProblem(e.message));
  useEffect(() => { load(); }, []);
  const connect = (e, name) => { e.preventDefault(); run("connect", async () => { await api("calendars", { body: { name, link } }); setLink(""); setOpen(""); await load(); }); };
  const remove = (c) => run("remove", async () => { await api(`calendars/${c.id}`, { method: "DELETE" }); await load(); });
  return (
    <div className="stack">
      <section>
        <h2>Calendars</h2>
        <p className="note">Your events appear in Today and in your briefing. The app can read them, never change them.</p>
        <ul className="links">
          {items?.map((c) => (
            <li key={c.id}><Icon name="meet" /><div><b>{c.name}</b><p className="note">Connected, {c.events} {c.events === 1 ? "event" : "events"} in the next month</p>{c.problem && <Problem text={c.problem} />}</div>
              <button type="button" disabled={!!busy} onClick={() => remove(c)}>Disconnect</button></li>
          ))}
          {CALENDARS.map((c) => (
            <li key={c.id}><Icon name="meet" /><div><b>{c.name}</b></div>
              <button type="button" className={open === c.id ? "" : "main"} aria-expanded={open === c.id} onClick={() => { setOpen(open === c.id ? "" : c.id); setLink(""); setProblem(""); }}>{open === c.id ? "Cancel" : "Connect"}</button>
              {open === c.id && (
                <form className="stack" onSubmit={(e) => connect(e, c.name)}>
                  <ol>{c.steps.map((s) => <li key={s}>{s}</li>)}</ol>
                  <label className="field">Paste the link here<input type="password" autoComplete="off" value={link} maxLength={1000} onChange={(e) => setLink(e.target.value)} /></label>
                  <p className="note">Treat this link like a password. Event titles and notes go to Google's AI to write your briefing, so don't connect a work calendar unless your company allows it.</p>
                  <button className="main" disabled={link.trim().length < 10 || !!busy}>Connect {c.name}</button>
                  {busy === "connect" && <Working text="Reading your calendar" />}
                  <Problem text={problem} />
                </form>
              )}</li>
          ))}
        </ul>
        {!open && <Problem text={problem} />}
      </section>
      <section>
        <h2>Email and messages</h2>
        <p className="note">These can't be connected yet. Paste an important message into Today, and I'll find the meetings, deadlines and promises in it.</p>
        <ul className="links">{LATER.map(([name, icon]) => <li key={name}><Icon name={icon} /><div><b>{name}</b></div><span className="tag plain">Not available yet</span></li>)}</ul>
        {go && <button type="button" onClick={() => go("today")}>Paste a message in Today</button>}
      </section>
    </div>
  );
}
