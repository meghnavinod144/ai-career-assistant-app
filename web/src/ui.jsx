import React, { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

const PATHS = {
  today: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2.500v2M12 19.500v2M2.500 12h2M19.500 12h2M5.300 5.300l1.400 1.400M17.300 17.300l1.400 1.400M5.300 18.700l1.400-1.400M17.300 6.700l1.400-1.400",
  say: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
  meet: "M4 5h16v14H4zM4 9.5h16M8 3v4M16 3v4M8 14h5",
  chat: "M4 5h16v11H10l-5 4v-4H4z",
  jobs: "M3.5 8h17v11h-17zM9 8V5h6v3M3.5 13h17",
  you: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20c1-4 4-5.5 7.5-5.5s6.500 1.500 7.500 5.500",
  mail: "M3.500 6h17v12h-17zM4 6.500l8 6.500 8-6.500",
  doc: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  stop: "M7 7h10v10H7z",
  play: "M5 9.500v5h3.500L13 18V6L8.500 9.500zM16 9.500c1.300 1.500 1.300 3.500 0 5",
  back: "M15 5l-7 7 7 7",
  check: "M5 12.500l4.500 4.500L19 7.500",
  news: "M4 5h13v14H6a2 2 0 0 1-2-2zM17 9h3v8a2 2 0 0 1-2 2h-1M7.500 9h6M7.500 12.500h6M7.500 16h4",
  clock: "M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17ZM12 7.500V12l3 2",
  week: "M4 5h16v14H4zM4 9.500h16M9.300 9.500V19M14.700 9.500V19M8 3v4M16 3v4",
  close: "M6 6l12 12M18 6 6 18",
};
export const Icon = ({ name, size = 22 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
);

export const Logo = ({ mark }) => (
  <span className="logo"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><rect width="30" height="30" rx="8" fill="#1f4fe0" /><path d="M7.500 18.500a7.500 7.500 0 0 1 15 0z" fill="#ffc24b" /><path d="M6 22h18" stroke="#fff" strokeWidth="2.200" strokeLinecap="round" /></svg>{!mark && <b>AI Career Assistant</b>}</span>
);

export const LANGUAGES = ["English", "Hindi", "Malayalam", "Tamil", "Telugu", "Kannada", "Bengali", "Marathi",
  "Gujarati", "Urdu", "Arabic", "French", "German", "Italian", "Japanese", "Korean", "Mandarin Chinese",
  "Portuguese", "Russian", "Spanish"];

export const Language = ({ label, value, onChange, any }) => (
  <label className="field">{label}
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {(any ? ["Any language", ...LANGUAGES] : LANGUAGES).map((l) => <option key={l}>{l}</option>)}
    </select>
  </label>
);

export const Choice = ({ label, value, options, onChange }) => (
  <div className="choice" role="group" aria-label={label}>
    {options.map(([id, text]) => (
      <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>{text}</button>
    ))}
  </div>
);

export const Problem = ({ text }) => (text ? <p className="problem" role="alert">{text}</p> : null);
export const Working = ({ text }) => <p className="working" role="status"><i /><i /><i />{text}</p>;

// Runs one request at a time and keeps track of "working" and any problem.
export function useTask() {
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const run = async (label, job) => {
    setBusy(label); setProblem("");
    try { return await job(); } catch (e) { setProblem(e.message); return undefined; } finally { setBusy(""); }
  };
  return { busy, problem, setProblem, run };
}

// Records speech, then asks the server to write it down.
export function useRecorder(onText, language) {
  const [state, setState] = useState("idle");
  const [seconds, setSeconds] = useState(0);
  const [problem, setProblem] = useState("");
  const recorder = useRef(null);
  const gone = useRef(false);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      recorder.current?.stream.getTracks().forEach((t) => t.stop());
    };
  }, []);
  useEffect(() => {
    if (state !== "recording") return undefined;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [state]);
  useEffect(() => { if (seconds >= 120) recorder.current?.stop(); }, [seconds]);

  const toggle = async () => {
    if (state === "recording") return recorder.current.stop();
    if (state !== "idle") return undefined;
    setProblem(""); setSeconds(0);
    if (!navigator.mediaDevices || !window.MediaRecorder) return setProblem("This browser can't record here. Type instead.");
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch {
      return setProblem("The microphone is blocked. Allow it in your browser settings, or type instead.");
    }
    const type = ["audio/webm", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const pieces = [];
    rec.ondataavailable = (e) => e.data.size && pieces.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      if (gone.current) return;
      setState("reading");
      try {
        const form = new FormData();
        form.append("audio", new Blob(pieces, { type: rec.mimeType.split(";")[0] }), "speech");
        if (language) form.append("language", language);
        const heard = await api("listen", { form });
        if (!gone.current) onText(heard.text);
      } catch (e) { setProblem(e.message); }
      if (!gone.current) setState("idle");
    };
    recorder.current = rec;
    rec.start();
    return setState("recording");
  };
  return { state, seconds, problem, toggle };
}

// On a phone the answer is below the form, so bring it into view.
export const showAnswer = () => setTimeout(() => document.querySelector(".answer")?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 50);

export const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

export function MicButton({ onText, small, language }) {
  const { state, seconds, problem, toggle } = useRecorder(onText, language);
  const label = state === "recording" ? "Stop recording" : state === "reading" ? "Writing it down" : "Speak";
  return (
    <div className={small ? "mic small" : "mic"}>
      <button type="button" className={state} onClick={toggle} disabled={state === "reading"} aria-label={label}>
        <Icon name={state === "recording" ? "stop" : "say"} size={small ? 20 : 34} />
      </button>
      {(!small || state !== "idle") && (
        <span role="status">{state === "recording" ? `Listening ${clock(seconds)}` : state === "reading" ? "Writing it down" : language && language !== "Any language" ? `Tap and speak in ${language}` : "Tap and speak, in any language"}</span>
      )}
      <Problem text={problem} />
    </div>
  );
}

let playing = null;
export const playText = async (text) => playSound(await api("voice", { body: { text: text.slice(0, 1500) }, raw: true }));
export async function playSound(sound) {
  playing?.pause();
  const url = URL.createObjectURL(sound);
  playing = new Audio(url);
  playing.onended = () => URL.revokeObjectURL(url);
  await playing.play();
}

export function Listen({ text }) {
  const { busy, problem, run } = useTask();
  return (
    <>
      <button type="button" className="quiet" disabled={!!busy} onClick={() => run("voice", () => playText(text))}>
        <Icon name="play" size={18} />{busy ? "Getting the voice" : "Listen"}
      </button>
      <Problem text={problem} />
    </>
  );
}

export function Copy({ text, plain }) {
  const [done, setDone] = useState("");
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setDone("Copied"); } catch { setDone("Select the text to copy it"); }
    setTimeout(() => setDone(""), 2000);
  };
  return <button type="button" className={plain ? "" : "main"} onClick={copy}>{done || "Copy"}</button>;
}

export const KINDS = { work: "Work", project: "Project", skill: "Skill", education: "Education", achievement: "Achievement" };
export const PLAN_KINDS = { meeting: "Meeting", event: "Event", deadline: "Deadline", promise: "Promise", task: "Task" };

// Shows something the app noticed. It's only added when the person presses Add.
export function AddPlan({ item, onAdded }) {
  const [plan, setPlan] = useState({ notes: "", time: "", person: "", day: "", ...item });
  const [done, setDone] = useState(false);
  const { busy, problem, run } = useTask();
  const set = (k) => (e) => setPlan((p) => ({ ...p, [k]: e.target.value }));
  const add = (e) => {
    e.preventDefault();
    const { kind, title, person, notes, day, time } = plan;
    run("add", async () => { await api("plans", { body: { kind, title, person, notes, day, time } }); setDone(true); onAdded?.(); });
  };
  if (done) return <p className="addplan" role="status">Added “{plan.title}” to your plans.</p>;
  return (
    <form className="addplan" onSubmit={add}>
      <input aria-label="Title" required maxLength={200} value={plan.title} onChange={set("title")} />
      <div className="row">
        <select aria-label="Type" value={plan.kind} onChange={set("kind")}>{Object.entries(PLAN_KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input aria-label="Day" type="date" required value={plan.day} onChange={set("day")} />
        <input aria-label="Time, if there is one" type="time" value={plan.time} onChange={set("time")} />
        <button className="main" disabled={!!busy}>Add</button>
      </div>
      {!plan.day && <p className="note">Choose the day to add this.</p>}
      <Problem text={problem} />
    </form>
  );
}
