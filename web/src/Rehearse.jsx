import React, { useEffect, useRef, useState } from "react";
import { skyNow } from "./Day.jsx";
import { Icon, clock } from "./ui.jsx";

// Practise a script one line at a time, in large text, with a clock.
export default function Rehearse({ plan, onClose }) {
  const lines = [plan.opening, ...plan.points, plan.closing].filter(Boolean);
  const [at, setAt] = useState(0);
  const [seconds, setSeconds] = useState(0);
  const box = useRef(null);
  const ended = at >= lines.length;
  const limit = (plan.minutes || 2) * 60;
  useEffect(() => { box.current.showModal(); box.current.querySelector("footer .light").focus(); }, []);
  useEffect(() => {
    if (ended) return undefined;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [ended]);
  const move = (by) => setAt((n) => Math.min(lines.length, Math.max(0, n + by)));
  const keys = (e) => { if (e.key === "ArrowRight") move(1); if (e.key === "ArrowLeft") move(-1); };
  return (
    <dialog ref={box} className={`rehearse sky ${skyNow()}`} onClose={onClose} onKeyDown={keys} aria-label="Rehearse">
      <header><button type="button" className="clear" onClick={() => box.current.close()}><Icon name="back" size={20} />Back</button>
        <span className={seconds > limit ? "over" : ""}>{clock(seconds)} of {clock(limit)}</span></header>
      <div className="bar" aria-hidden="true"><i style={{ width: `${(Math.min(at, lines.length) / lines.length) * 100}%` }} /></div>
      {ended ? (
        <div className="line"><p>{seconds <= limit ? `You finished in ${clock(seconds)}. You have ${clock(limit - seconds)} to spare.` : `You took ${clock(seconds)}. Try cutting a point.`}</p></div>
      ) : (
        <div className="line" aria-live="polite"><p key={at}>{lines[at]}</p>{lines[at + 1] && <p className="soon">{lines[at + 1]}</p>}</div>
      )}
      <footer>
        {ended ? <><button type="button" className="clear" onClick={() => { setAt(0); setSeconds(0); }}>Start again</button><button type="button" className="light" onClick={() => box.current.close()}>Done</button></>
          : <><button type="button" className="clear" disabled={at === 0} onClick={() => move(-1)}>Previous</button><button type="button" className="light" onClick={() => move(1)}>{at === lines.length - 1 ? "Finish" : "Next line"}</button></>}
      </footer>
    </dialog>
  );
}
