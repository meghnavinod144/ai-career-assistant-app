import React, { useState } from "react";
import { api } from "./api.js";
import Rehearse from "./Rehearse.jsx";
import { Copy, Icon, Language, Listen, MicButton, Problem, Working, showAnswer, useTask } from "./ui.jsx";

export function Script({ plan }) {
  const [practising, setPractising] = useState(false);
  const script = [plan.opening, ...plan.points, plan.closing].join("\n\n");
  return (
    <>
      <h2>What to say</h2>
      <div className="script"><p>{plan.opening}</p><ol>{plan.points.map((p) => <li key={p}>{p}</li>)}</ol><p>{plan.closing}</p></div>
      <p className="note">{plan.words} words, for {plan.minutes} {plan.minutes === 1 ? "minute" : "minutes"}.{plan.too_long && " This is too long. Cut a point or allow more time."}</p>
      {plan.check_numbers.length > 0 && <p className="warn">Check these numbers, because I didn't see them as digits in your notes: <b>{plan.check_numbers.join(", ")}</b></p>}
      <div className="row"><button type="button" className="main" onClick={() => setPractising(true)}>Rehearse it</button><Copy text={script} plain /><Listen text={script} /></div>
      <div className="meaning"><h2>In short</h2><p>{plan.meaning}</p></div>
      <h2>They may ask</h2>
      {plan.questions.map((q) => <details key={q.question}><summary>{q.question}</summary><p>{q.answer}</p></details>)}
      {practising && <Rehearse plan={plan} onClose={() => setPractising(false)} />}
    </>
  );
}

export default function Meeting({ me }) {
  const [form, setForm] = useState({ who: "", minutes: 2, notes: "", language: me.profile.write_language });
  const [plan, setPlan] = useState(null);
  const { busy, problem, run } = useTask();
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));

  const prepare = async (e) => {
    e.preventDefault();
    const made = await run("plan", () => api("meeting", { body: form }));
    if (made) { setPlan({ ...made, minutes: form.minutes }); showAnswer(); }
  };
  return (
    <div className="page">
      <div className="split"><div className="card">
      <form onSubmit={prepare} className="stack">
        <label className="field">Who is it with?
          <input value={form.who} maxLength={200} onChange={(e) => set("who")(e.target.value)} placeholder="My manager, today at 4 PM" />
        </label>
        <div>
          <label className="field" htmlFor="notes">What do you need to talk about?</label>
          <div className="withmic">
            <textarea id="notes" rows={4} maxLength={4000} value={form.notes} onChange={(e) => set("notes")(e.target.value)} placeholder="In any language, in any order" />
            <MicButton small onText={(t) => setForm((f) => ({ ...f, notes: f.notes ? `${f.notes} ${t}` : t }))} />
          </div>
        </div>
        <div className="two">
          <label className="field">Minutes to speak
            <input type="number" min={1} max={20} value={form.minutes} onChange={(e) => set("minutes")(Number(e.target.value))} />
          </label>
          <Language label="They speak" value={form.language} onChange={set("language")} />
        </div>
        <button className="main wide" disabled={form.who.trim().length < 2 || form.notes.trim().length < 3 || !!busy}>Prepare me</button>
      </form>
      <Problem text={problem} />
      </div><div className="card answer" aria-live="polite">
      {!busy && !plan && <div className="blank"><Icon name="meet" size={30} /><p>Your script and likely questions will appear here.</p></div>}
      {busy && <Working text="Preparing what you'll say" />}
      {plan && !busy && (
        <section>
          <Script plan={plan} />
        </section>
      )}
      </div></div>
    </div>
  );
}
