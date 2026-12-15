import React, { useState } from "react";
import { api } from "./api.js";
import { AddPlan, Choice, Copy, Icon, Language, Listen, MicButton, Problem, Working, showAnswer, useTask } from "./ui.jsx";

const STYLES = [["chat", "Chat"], ["email", "Email"], ["spoken", "Say aloud"]];
const TONES = [["friendly", "Friendly"], ["professional", "Professional"], ["firm", "Firm"]];

export default function Say({ me }) {
  const [words, setWords] = useState("");
  const [language, setLanguage] = useState(me.profile.write_language);
  const [speaking, setSpeaking] = useState(me.profile.speak_language);
  const [style, setStyle] = useState("chat");
  const [tone, setTone] = useState("professional");
  const [result, setResult] = useState(null);
  const [change, setChange] = useState("");
  const { busy, problem, run } = useTask();

  const write = async (extra = {}) => {
    const made = await run("write", () => api("say", { body: { words, language, style, tone, ...extra } }));
    if (made) { setResult(made); setChange(""); showAnswer(); }
  };

  return (
    <div className="page say">
      <div className="split"><div className="card">
      <form onSubmit={(e) => { e.preventDefault(); write(); }}>
        <label className="sr" htmlFor="words">Your words</label>
        <textarea id="words" rows={5} className="bigtext" value={words} maxLength={4000} onChange={(e) => setWords(e.target.value)}
          placeholder="Type it roughly, or tap the microphone. Mixing languages is fine." />
        <MicButton language={speaking} onText={(t) => setWords((w) => (w ? `${w} ${t}` : t))} />
        <div className="controls">
          <Language label="I'm speaking" value={speaking} onChange={setSpeaking} any />
          <Language label="Write it in" value={language} onChange={setLanguage} />
          <Choice label="Type of message" value={style} options={STYLES} onChange={setStyle} />
          <Choice label="Tone" value={tone} options={TONES} onChange={setTone} />
        </div>
        <button className="main wide" disabled={words.trim().length < 2 || !!busy}>Make it work-ready</button>
      </form>
      <Problem text={problem} />
      </div><div className="card answer" aria-live="polite">
      {!busy && !result && <div className="blank"><Icon name="say" size={30} /><p>Your finished message will appear here.</p></div>}
      {busy && <Working text="Writing it for you" />}
      {result && !busy && (
        <section>
          <p className="output">{result.text}</p>
          <div className="row"><Copy text={result.text} /><Listen text={result.text} /></div>
          {result.check_numbers.length > 0 && (
            <p className="warn">Check these numbers, because I didn't see them as digits in your words: <b>{result.check_numbers.join(", ")}</b></p>
          )}
          {result.meaning && (
            <div className="meaning"><h2>What this message says, in {result.input_language}</h2><p>{result.meaning}</p></div>
          )}
          {result.promises?.length > 0 && (
            <div className="meaning"><h2>{result.promises.length === 1 ? "Is this a promise? I can remind you" : "Are these promises? I can remind you"}</h2>
              {result.promises.map((p) => <AddPlan key={p.title} item={{ ...p, kind: "promise" }} />)}</div>
          )}
          {result.missing.length > 0 && (
            <div className="meaning"><h2>You may want to add</h2><ul>{result.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>
          )}
          <form className="inline" onSubmit={(e) => { e.preventDefault(); write({ change, previous: result.text }); }}>
            <label className="sr" htmlFor="change">Change something</label>
            <input id="change" value={change} maxLength={500} onChange={(e) => setChange(e.target.value)} placeholder="Change something, like “make it shorter”" />
            <button disabled={!change.trim()}>Change</button>
          </form>
        </section>
      )}
      </div></div>
    </div>
  );
}
