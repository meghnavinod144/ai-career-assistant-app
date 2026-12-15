import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { Problem, Working, useTask } from "./ui.jsx";

const SHOWN = { yes: "Shown", partly: "Partly", no: "Not shown" };

function Fit({ fit }) {
  return (
    <div className="fit" aria-live="polite">
      <h3>{fit.label}</h3>
      <p className="note">Your record shows {fit.shown} of {fit.total} requirements{fit.partly > 0 && `, and partly shows ${fit.partly}`}.</p>
      <ul>{fit.needs.map((n) => (
        <li key={n.job_quote} className={n.shown}>
          <b>{n.need}</b><span className="tag">{SHOWN[n.shown]}</span>{n.importance === "nice" && <span className="tag plain">Nice to have</span>}
          <p>Job ad: “{n.job_quote}”</p>{n.fact && <p>Your record: “{n.fact}”</p>}
        </li>))}
      </ul>
      <p>{fit.next_step}</p>
    </div>
  );
}

function Job({ job, onChange, onResume }) {
  const [fit, setFit] = useState(null);
  const { busy, problem, run } = useTask();
  const mark = (status) => run("mark", async () => { await api("jobs/mark", { body: { job_id: job.id, status } }); onChange(); });
  return (
    <li className="job card">
      <div>
        <h2>{job.title.trim()}{job.new && <span className="tag">New</span>}{job.status && <span className="tag plain">{job.status === "saved" ? "Saved" : "Applied"}</span>}</h2>
        <p className="note">{job.company} · {job.location}</p>
        <p className="note">{job.min_years === null ? "Experience not stated" : `${job.min_years}+ years asked`}{job.skills.length > 0 && ` · Mentions your ${job.skills.join(", ")}`}</p>
      </div>
      <div className="row">
        <button type="button" disabled={!!busy} onClick={() => run("fit", async () => setFit(await api("jobs/compare", { body: { job_id: job.id } })))}>{busy === "fit" ? "Comparing" : "Check my fit"}</button>
        <a className="button" href={job.url} target="_blank" rel="noreferrer">Open the ad</a>
        <button type="button" className="link" onClick={() => mark(job.status === "saved" ? "none" : "saved")}>{job.status === "saved" ? "Unsave" : "Save"}</button>
        <button type="button" className="link" onClick={() => mark("applied")}>I applied</button>
        <button type="button" className="link" onClick={() => mark("hidden")}>Hide</button>
      </div>
      <Problem text={problem} />
      {fit && <><Fit fit={fit} /><button type="button" onClick={() => onResume(job)}>Draft a resume for this job</button></>}
    </li>
  );
}

export default function Jobs({ me, go, onResume }) {
  const [data, setData] = useState(null);
  const [ad, setAd] = useState("");
  const [fit, setFit] = useState(null);
  const { busy, problem, run, setProblem } = useTask();
  const on = !!me.profile.job_search;
  const load = () => api("jobs").then(setData).catch((e) => setProblem(e.message));
  useEffect(() => { if (on) load().then(() => api("jobs/seen", { body: {} })).catch(() => {}); }, []);

  return (
    <div className="page">
      <Problem text={problem} />
      {!on && <div className="empty"><p>Job search is off. Turn it on whenever you're looking, and I'll check company job boards every day.</p><button type="button" className="main" onClick={() => go("you")}>Turn on job search</button></div>}
      {on && !data && !problem && <Working text="Getting today's list" />}
      {on && data && (
        <>
          <p className="note">{data.updated ? `${data.jobs.length} fit your settings, from ${data.checked.toLocaleString()} ads at ${data.companies.length} companies. Checked ${new Date(data.updated).toLocaleString()}.` : "The first job collection is still running. Come back in a minute."} <button type="button" className="link" onClick={() => go("you")}>Change settings</button></p>
          {data.updated && data.jobs.length === 0 && <div className="empty"><p>Nothing fits today. Try fewer words in your job titles, or add another place.</p></div>}
          <ul className="jobs">{data.jobs.map((j) => <Job key={j.id} job={j} onChange={load} onResume={onResume} />)}</ul>
          <details><summary>Which companies?</summary><p>{data.companies.join(", ")}</p></details>
        </>
      )}
      <section className="paste card">
        <h2>Check any job ad</h2>
        <label className="sr" htmlFor="ad">Job ad</label>
        <textarea id="ad" rows={5} maxLength={30000} value={ad} onChange={(e) => setAd(e.target.value)} placeholder="Paste a job ad from LinkedIn or anywhere else" />
        <button type="button" className="main" disabled={!ad.trim() || !!busy} onClick={() => run("ad", async () => { setFit(null); setFit(await api("jobs/compare-text", { body: { ad } })); })}>Check my fit</button>
        {busy === "ad" && <Working text="Comparing it with your record" />}
        {fit && <Fit fit={fit} />}
      </section>
    </div>
  );
}
