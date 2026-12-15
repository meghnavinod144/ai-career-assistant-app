import React from "react";

// The day, drawn as the path of the sun. This is the one picture the whole product is built around.
export const hourOf = (time) => Number(time.slice(0, 2)) + Number(time.slice(3)) / 60;
export const clockTime = (time) => new Date(`2000-01-01T${time}`).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", hour12: true });
export const nowHour = () => { const d = new Date(); return d.getHours() + d.getMinutes() / 60; };
export const skyNow = (hour = nowHour()) => (hour < 5 || hour >= 20 ? "night" : hour < 9 ? "dawn" : hour < 17 ? "day" : "dusk");
const spot = (p) => ({ left: `${4 + p * 92}%`, top: `${92 - Math.sin(Math.PI * p) * 78}%` });
const LINE = `M${Array.from({ length: 61 }, (_, i) => { const p = i / 60; return `${(4 + p * 92).toFixed(2)} ${(92 - Math.sin(Math.PI * p) * 78).toFixed(2)}`; }).join("L")}`;

export function DayLine({ hour, marks = [], from = 6, to = 22, onPick, hours, children }) {
  const inDay = hour >= from && hour <= to;
  const p = Math.min(1, Math.max(0, (hour - from) / (to - from)));
  const gap = window.innerWidth < 900 ? 0.24 : 0.14; // keeps the time labels from touching
  let labelled = -1;
  return (
    <div className="dayline">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d={LINE} vectorEffect="non-scaling-stroke" />
        {p > 0 && <path className="past" d={LINE} vectorEffect="non-scaling-stroke" style={{ clipPath: `inset(0 ${96 - p * 92}% 0 0)` }} />}</svg>
      <span className="sun" style={spot(p)} aria-hidden="true" />
      {marks.map((m) => {
        const at = (hourOf(m.time) - from) / (to - from);
        const roomy = at - labelled > gap && Math.abs(at - p) > 0.09; if (roomy) labelled = at;
        return (
          <button key={m.id} type="button" className={`mark${m.ready ? " ready" : ""}${m.done || hourOf(m.time) < hour ? " gone" : ""}`} style={spot(at)}
            onClick={() => onPick(m)} aria-label={`${clockTime(m.time)}, ${m.title}`} title={`${clockTime(m.time)}, ${m.title}`}>{roomy && <span>{clockTime(m.time)}<b>{m.title}</b></span>}</button>
        );
      })}
      {hours && [0, 0.25, 0.5, 0.75, 1].map((x) => { const h = Math.round(from + x * (to - from)) % 24; return <span key={x} className="hour" style={{ left: `${4 + x * 92}%` }}>{h % 12 || 12} {h < 12 ? "am" : "pm"}</span>; })}
      {children}
    </div>
  );
}

export function untilText(time) {
  const left = Math.round((hourOf(time) - nowHour()) * 60);
  if (left < 1) return "now";
  return left < 60 ? `in ${left} min` : `in ${Math.floor(left / 60)} h${left % 60 ? ` ${left % 60} min` : ""}`;
}
