import React, { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { AddPlan, KINDS, MicButton, Problem, Working, playText, useTask } from "./ui.jsx";

const IDEAS = ["What should I focus on today?", "Practise an interview with me", "How do I ask my manager for feedback?"];

// The AI writes **bold** and "* item". Show those properly, as text only, never as HTML.
const Words = ({ text }) => text.replace(/^[ \t]*[*-][ \t]+/gm, "• ").split(/\*\*(.+?)\*\*/g).map((t, i) => (i % 2 ? <b key={i}>{t}</b> : t));

export default function Chat() {
  const [messages, setMessages] = useState(null);
  const [text, setText] = useState("");
  const [aloud, setAloud] = useState(false);
  const { busy, problem, run, setProblem } = useTask();
  const end = useRef(null);

  useEffect(() => { api("chat").then(setMessages).catch((e) => { setMessages([]); setProblem(e.message); }); }, []);
  useEffect(() => { if (messages?.length) end.current?.scrollIntoView({ block: "end", behavior: "instant" }); }, [messages, busy]);

  const send = async (words) => {
    const said = words.trim();
    if (!said || busy) return;
    setText(""); setMessages((m) => [...m, { speaker: "user", text: said }]);
    const answer = await run("chat", () => api("chat", { body: { text: said } }));
    if (!answer) { setMessages((m) => m.slice(0, -1)); setText(said); return; }
    setMessages((m) => [...m, { speaker: "assistant", ...answer }]);
    if (aloud) playText(answer.text).catch((e) => setProblem(e.message));
  };
  const save = async (at, item) => {
    const saved = await run("save", () => api("facts", { body: { ...item, source: "chat" } }));
    if (saved) setMessages((m) => m.map((x, i) => (i === at ? { ...x, suggestions: x.suggestions.map((s) => (s === item ? { ...s, saved: true } : s)) } : x)));
  };
  const clear = () => window.confirm("Delete this whole conversation? You can't undo this.") && run("clear", async () => { await api("chat", { method: "DELETE" }); setMessages([]); });

  return (
    <div className="page chat">
      <header className="head">
        <label className="switch"><input type="checkbox" checked={aloud} onChange={(e) => setAloud(e.target.checked)} />Talk mode</label>
        {messages?.length > 0 && <button type="button" className="link" onClick={clear}>Clear</button>}
      </header>
      {aloud && <p>Tap the microphone and speak. I'll answer out loud.</p>}
      <div className="talk" aria-live="polite">
        {messages?.length === 0 && (
          <div className="ideas">
            {IDEAS.map((i) => <button key={i} type="button" onClick={() => send(i)}>{i}</button>)}</div>
        )}
        {messages?.map((m, i) => (
          <div key={i} className={`msg ${m.speaker}`}>
            <p>{m.speaker === "user" ? m.text : <Words text={m.text} />}</p>
            {m.reminders?.map((r) => <AddPlan key={r.title + r.day} item={r} />)}
            {m.suggestions?.map((s) => (
              <div key={s.text} className="suggest"><span><b>{KINDS[s.kind]}</b> {s.text}</span>
                <button type="button" disabled={s.saved} onClick={() => save(i, s)}>{s.saved ? "Saved" : "Save to my record"}</button></div>
            ))}
          </div>
        ))}
        {busy === "chat" && <div className="msg"><div className="think"><Working text="Thinking" /></div></div>}
        <div ref={end} />
      </div>
      <Problem text={problem} />
      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <MicButton small onText={(t) => (aloud ? send(t) : setText((v) => (v ? `${v} ${t}` : t)))} />
        <label className="sr" htmlFor="ask">Message</label>
        <textarea id="ask" rows={1} value={text} maxLength={4000} onChange={(e) => setText(e.target.value)} placeholder="Ask in any language"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text); } }} />
        <button className="main" disabled={!text.trim() || !!busy}>Send</button>
      </form>
    </div>
  );
}
