import React from "react";
import { api } from "./api.js";
import { Icon, Problem, Working, useTask } from "./ui.jsx";
import { useDay } from "./Plans.jsx";

const SHADES = ["#1f4fe0", "#0b6b48", "#a2446d", "#8a4b00", "#503889"];
const shade = (name) => SHADES[[...name].reduce((n, c) => n + c.charCodeAt(0), 0) % SHADES.length];

export function NewsList({ news }) {
  return (
    <ul className="news">{news.map((n) => (
      <li key={n.url}><span className="paperface" style={{ background: shade(n.source || "News") }} aria-hidden="true">{(n.source || "News")[0]}</span>
        <div><a href={n.url} target="_blank" rel="noreferrer">{n.line}</a><p className="note">{n.source || "Open the source"}</p></div></li>
    ))}</ul>
  );
}

export const noNews = (brief) => (!brief ? "Make your briefing, and today's news comes with it." : brief.problems.includes("news") ? "I couldn't check the news this time." : "Nothing important in your field today.");

export default function News({ me, go }) {
  const { data, load, problem } = useDay();
  const task = useTask();
  const topics = me.profile.news_topics.split(/[,;\n]/).map((t) => t.trim()).filter(Boolean).slice(0, 3);
  const brief = data?.briefing;
  const update = () => task.run("news", async () => { await api("briefing", { body: {} }); await load(); });
  return (
    <div className="page dash">
      <section className="panel newspage">
        <div className="panelhead"><div className="row">{topics.map((t) => <span key={t} className="topic">{t}</span>)}{!topics.length && <p className="note">You haven't chosen any topics yet.</p>}</div>
          <div className="row"><button type="button" onClick={() => go("you", "morning")}>{topics.length ? "Change topics" : "Choose topics"}</button>{topics.length > 0 && <button type="button" className="main" disabled={!!task.busy} onClick={update}>Check again</button>}</div></div>
        {task.busy && <Working text="Reading today's headlines" />}
        <Problem text={task.problem || problem} />
        {data && topics.length > 0 && (brief?.news.length ? <NewsList news={brief.news} /> : <p className="nothing"><Icon name="news" size={28} />{noNews(brief)}</p>)}
      </section>
    </div>
  );
}
