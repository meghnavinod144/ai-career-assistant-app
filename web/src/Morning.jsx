import React, { useState } from "react";
import { api } from "./api.js";
import { native, ringEveryMorning } from "./native.js";
import { Language, Problem, useTask } from "./ui.jsx";

async function turnOnNotifications() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    throw new Error("This browser can't show notifications. On an iPhone, add the app to your Home Screen first, then try there.");
  }
  if (await Notification.requestPermission() !== "granted") throw new Error("Notifications are blocked. Allow them for this site in your browser settings.");
  const { key } = await api("notify/key");
  const bytes = Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const worker = await navigator.serviceWorker.ready;
  let device;
  try { device = await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes }); } catch {
    throw new Error("Your browser couldn't turn on notifications. Check your internet and try again.");
  }
  const { endpoint, keys } = device.toJSON();
  const { sent } = await api("notify/device", { body: { endpoint, keys } });
  if (!sent) throw new Error("I couldn't send a test notification. Try again in a minute.");
}

export default function Morning({ me, onSaved, label = "Save" }) {
  const [p, setP] = useState({ ...me.profile, brief_on: !!me.profile.brief_on || !me.profile.setup_done });
  const [saved, setSaved] = useState(false);
  const [bell, setBell] = useState(false);
  const { busy, problem, run } = useTask();
  const set = (k) => (v) => { setSaved(false); setP((x) => ({ ...x, [k]: v })); };
  const save = (e) => {
    e.preventDefault();
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    run("save", async () => { await api("profile", { body: { ...p, job_search: !!p.job_search, timezone } }); await ringEveryMorning(p); setSaved(true); await onSaved(); });
  };
  return (
    <div className="stack">
      <form className="stack" onSubmit={save}>
        <h2>Your briefing</h2>
        <label className="switch"><input type="checkbox" checked={p.brief_on} onChange={(e) => set("brief_on")(e.target.checked)} />Make my briefing every day</label>
        <div className="two">
          <label className="field">At<input type="time" required value={p.brief_time} disabled={!p.brief_on} onChange={(e) => set("brief_time")(e.target.value)} /></label>
          <Language label="In" value={p.read_language} onChange={set("read_language")} />
        </div>
        <label className="field">News about<input value={p.news_topics} maxLength={200} onChange={(e) => set("news_topics")(e.target.value)} placeholder="AI agents, or event planning, or nursing" />
          <span className="note">Up to 3 topics, with commas between them. Leave it empty for no news.</span></label>
        <div className="row"><button type="button" disabled={!!busy || bell || (native && !p.brief_on)} onClick={() => run("bell", async () => { await (native ? ringEveryMorning(p, true) : turnOnNotifications()); setBell(true); })}>{bell ? "Notifications are on" : "Turn on notifications here"}</button></div>
        <p className="note">{native ? "The notification doesn't show your plans, because others can see your lock screen." : "The notification only shows counts, like “2 meetings”, because others can see your lock screen."}</p>
        <Problem text={problem} />
        <div className="row"><button className="main" disabled={!!busy}>{label}</button>{saved && <span role="status">Saved</span>}</div>
      </form>
    </div>
  );
}
