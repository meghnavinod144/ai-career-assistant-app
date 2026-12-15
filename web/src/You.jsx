import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { saveFile } from "./native.js";
import Connections from "./Connections.jsx";
import Morning from "./Morning.jsx";
import { KINDS, Language, Problem, Working, useTask } from "./ui.jsx";

export function Profile({ me, onSaved, label = "Save profile" }) {
  const [p, setP] = useState({ ...me.profile, job_search: !!me.profile.job_search });
  const [saved, setSaved] = useState(false);
  const { busy, problem, run } = useTask();
  const set = (k) => (e) => { setSaved(false); setP((v) => ({ ...v, [k]: e.target ? e.target.value : e })); };
  const save = (e) => { e.preventDefault(); run("save", async () => { await api("profile", { body: { ...p, max_years: Number(p.max_years) || 0 } }); setSaved(true); onSaved(); }); };
  return (
    <form className="stack" onSubmit={save}>
      <div className="two">
        <label className="field">Your role<input value={p.role} maxLength={120} onChange={set("role")} placeholder="Event planner, nurse, student" /></label>
        <label className="field">Company or college<input value={p.company} maxLength={120} onChange={set("company")} /></label>
      </div>
      <label className="field">What you do
        <textarea rows={3} maxLength={1500} value={p.work} onChange={set("work")} placeholder="Your usual work, in your own words. Leave out anything confidential." />
      </label>
      <div className="two">
        <Language label="I usually speak" value={p.speak_language} onChange={set("speak_language")} any />
        <Language label="Usually write for me in" value={p.write_language} onChange={set("write_language")} />
      </div>
      <label className="switch"><input type="checkbox" checked={p.job_search} onChange={(e) => set("job_search")(e.target.checked)} />I'm looking for a job</label>
      {p.job_search && (
        <div className="stack indent">
          <label className="field">Words in the job title<input value={p.job_roles} maxLength={300} onChange={set("job_roles")} placeholder="ai engineer, solutions architect, graduate" /></label>
          <div className="two">
            <label className="field">Places<input value={p.job_places} maxLength={300} onChange={set("job_places")} placeholder="India, or Bengaluru, Remote" /></label>
            <label className="field">Most years of experience<input type="number" min={0} max={30} value={p.max_years} onChange={set("max_years")} /></label>
          </div>
        </div>
      )}
      <div className="row"><button className="main" disabled={!!busy}>{label}</button>{saved && <span role="status">Saved</span>}</div>
      <Problem text={problem} />
    </form>
  );
}

function Fact({ fact, onChange }) {
  const [edit, setEdit] = useState(null);
  const { problem, run } = useTask();
  const save = (body) => run("save", async () => { await api(`facts/${fact.id}`, { method: "PUT", body }); setEdit(null); onChange(); });
  const remove = () => run("delete", async () => { await api(`facts/${fact.id}`, { method: "DELETE" }); onChange(); });
  return (
    <li className={fact.confirmed ? "fact" : "fact waiting"}>
      {edit ? (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); save(edit); }}>
          <label className="sr" htmlFor={`f${fact.id}`}>Fact</label>
          <textarea id={`f${fact.id}`} rows={2} maxLength={400} value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} />
          <div className="row">
            <select aria-label="Type" value={edit.kind} onChange={(e) => setEdit({ ...edit, kind: e.target.value })}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <button className="main">Save</button><button type="button" className="link" onClick={() => setEdit(null)}>Cancel</button>
          </div>
        </form>
      ) : (
        <>
          <p>{fact.text}</p>
          {!fact.confirmed && fact.quote && <p className="note">From your resume: “{fact.quote}”</p>}
          <div className="row">
            {!fact.confirmed && <button type="button" onClick={() => save({ kind: fact.kind, text: fact.text })}>That's right</button>}
            <button type="button" className="link" onClick={() => setEdit({ kind: fact.kind, text: fact.text })}>Edit</button>
            <button type="button" className="link" onClick={remove}>Remove</button>
          </div>
        </>
      )}
      <Problem text={problem} />
    </li>
  );
}

export function Record({ onChanged }) {
  const [facts, setFacts] = useState(null);
  const [picture, setPicture] = useState(null);
  const [told, setTold] = useState("");
  const [added, setAdded] = useState({ kind: "work", text: "" });
  const { busy, problem, run, setProblem } = useTask();
  const load = () => api("facts").then((f) => { setFacts(f); onChanged(); }).catch((e) => setProblem(e.message));
  useEffect(() => { load(); }, []);

  const read = (file, allow) => run("read", async () => {
    setTold(""); setPicture(null);
    const form = new FormData(); form.append("file", file); form.append("allow_ai", allow ? "true" : "false");
    const r = await api("resume/read", { form });
    if (r.picture) return setPicture(file);
    setTold(`I found ${r.found} facts. Check each one before I use it.${r.rejected ? ` I threw away ${r.rejected} that I couldn't match to your resume.` : ""}`);
    return load();
  });
  const waiting = facts?.filter((f) => !f.confirmed) || [];
  const sure = facts?.filter((f) => f.confirmed) || [];
  return (
    <div className="stack">
      <p className="note">This is the proof I use for resumes and jobs. I only use facts you've confirmed.</p>
      <label className="upload">{busy === "read" ? "Reading your resume" : "Upload a resume (PDF or Word)"}
        <input type="file" accept=".pdf,.docx,.txt" disabled={!!busy} onChange={(e) => { const f = e.target.files[0]; e.target.value = ""; if (f) read(f, false); }} />
      </label>
      {busy === "read" && <Working text="Finding the facts and checking them against your resume" />}
      {picture && (
        <div className="warn"><p>This PDF is a picture, so hiring software probably can't read it either. Google's AI can read it for me, but it would see your contact details too.</p>
          <div className="row"><button type="button" onClick={() => read(picture, true)}>Read it with AI</button><button type="button" className="link" onClick={() => setPicture(null)}>Cancel</button></div></div>
      )}
      {told && <p role="status">{told}</p>}
      <Problem text={problem} />
      {waiting.length > 0 && (
        <section><div className="head"><h3>Check these ({waiting.length})</h3><button type="button" onClick={() => window.confirm(`Confirm all ${waiting.length} facts as true?`) && run("all", async () => { await api("facts/confirm", { body: {} }); load(); })}>All of these are right</button></div>
          <ul className="facts">{waiting.map((f) => <Fact key={f.id} fact={f} onChange={load} />)}</ul></section>
      )}
      <form className="inline" onSubmit={(e) => { e.preventDefault(); run("add", async () => { await api("facts", { body: added }); setAdded({ ...added, text: "" }); load(); }); }}>
        <select aria-label="Type" value={added.kind} onChange={(e) => setAdded({ ...added, kind: e.target.value })}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <label className="sr" htmlFor="newfact">New fact</label>
        <input id="newfact" maxLength={400} value={added.text} onChange={(e) => setAdded({ ...added, text: e.target.value })} placeholder="Add something you did or learned" />
        <button disabled={added.text.trim().length < 2}>Add</button>
      </form>
      {Object.entries(KINDS).map(([kind, name]) => {
        const items = sure.filter((f) => f.kind === kind);
        return items.length > 0 && <details key={kind} open={items.length < 6}><summary>{name} ({items.length})</summary><ul className="facts">{items.map((f) => <Fact key={f.id} fact={f} onChange={load} />)}</ul></details>;
      })}
    </div>
  );
}

function Resume({ target, clearTarget }) {
  const [draft, setDraft] = useState(null);
  const { busy, problem, run } = useTask();
  const make = () => run("draft", async () => {
    const ad = target ? (await api(`jobs/ad?job_id=${encodeURIComponent(target.id)}`)).ad : "";
    setDraft(await api("resume/draft", { body: { ad } }));
  });
  const download = () => run("word", async () => {
    const { headline, summary, bullets, skills, education } = draft;
    await saveFile(await api("resume/word", { raw: true, body: { headline, summary, skills, education, bullets: bullets.map(({ text, kind }) => ({ text, kind })) } }), "resume.docx");
  });
  return (
    <div className="stack">
      <p className="note">Built only from facts you've confirmed.{target && <> For <b>{target.title}</b> at {target.company}. <button type="button" className="link" onClick={clearTarget}>Make a general one</button></>}</p>
      <div className="row"><button type="button" className="main" disabled={!!busy} onClick={make}>{draft ? "Draft it again" : "Draft my resume"}</button>{draft && <button type="button" onClick={download}>Download Word file</button>}</div>
      {busy === "draft" && <Working text="Writing from your confirmed facts" />}
      <Problem text={problem} />
      {draft && (
        <div className="paper">
          <p><b>{draft.headline}</b></p><p>{draft.summary}</p>{draft.summary && <p className="note">Check the summary yourself. Only the lines below are linked to your record.</p>}
          {["work", "project", "achievement"].map((k) => { const b = draft.bullets.filter((x) => x.kind === k); return b.length > 0 && <div key={k}><h3>{KINDS[k]}</h3><ul>{b.map((x) => <li key={x.text}>{x.text}<details><summary>Where this comes from</summary>{x.from.map((f) => <p key={f}>{f}</p>)}</details></li>)}</ul></div>; })}
          {draft.skills.length > 0 && <><h3>Skills</h3><p>{draft.skills.join(", ")}</p></>}
          {draft.education.length > 0 && <><h3>Education</h3>{draft.education.map((e) => <p key={e}>{e}</p>)}</>}
          {draft.removed > 0 && <p className="warn">I removed {draft.removed} {draft.removed === 1 ? "line" : "lines"} that your record didn't support.</p>}
          {draft.missing.length > 0 && <div className="meaning"><h3>The job asks for these, and your record doesn't show them</h3><ul>{draft.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>}
        </div>
      )}
    </div>
  );
}

function Account({ me, onSignedOut }) {
  const [password, setPassword] = useState("");
  const { busy, problem, run } = useTask();
  return (
    <div className="stack">
      <p>{me.name}<br /><span className="note">{me.email}</span></p>
      <button type="button" onClick={() => run("out", async () => { await api("signout", { body: {} }); onSignedOut(); })}>Sign out</button>
      <details><summary>Delete my account and all my data</summary>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); if (window.confirm("Delete your account, record and chats? You can't undo this.")) run("delete", async () => { await api("account/delete", { body: { password } }); onSignedOut(); }); }}>
          <label className="field">Your password<input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          <button className="danger" disabled={!password || !!busy}>Delete everything</button>
        </form></details>
      <Problem text={problem} />
    </div>
  );
}

export default function You({ tab, onTab, go, me, reload, target, clearTarget, onSignedOut }) {
  const tabs = [["profile", "Profile"], ["connections", "Connections"], ["morning", "Morning"], ["record", me.waiting ? `Record (${me.waiting})` : "Record"], ["resume", "Resume"], ["account", "Account"]];
  return (
    <div className="page you">
      <div className="tabs" role="group" aria-label="Section">{tabs.map(([id, name]) => <button key={id} type="button" aria-pressed={tab === id} onClick={() => onTab(id)}>{name}</button>)}</div>
      <div className="card settings">
      {tab === "profile" && <Profile me={me} onSaved={reload} />}
      {tab === "connections" && <Connections go={go} />}
      {tab === "morning" && <Morning me={me} onSaved={reload} />}
      {tab === "record" && <Record onChanged={reload} />}
      {tab === "resume" && <Resume target={target} clearTarget={clearTarget} />}
      {tab === "account" && <Account me={me} onSignedOut={onSignedOut} />}
      </div>
    </div>
  );
}
