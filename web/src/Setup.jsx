import React, { useState } from "react";
import { api } from "./api.js";
import Connections from "./Connections.jsx";
import Morning from "./Morning.jsx";
import { Profile, Record } from "./You.jsx";
import { Icon, Logo, Problem, useTask } from "./ui.jsx";

// Four short steps, shown once. Everything here can be changed later in You.
export default function Setup({ me, reload, onLeave }) {
  const [step, setStep] = useState(1);
  const { problem, run } = useTask();
  const next = async () => { await reload(); setStep((s) => s + 1); window.scrollTo(0, 0); };
  const finish = () => run("finish", async () => {
    const { profile } = await api("me");
    await api("profile", { body: { ...profile, setup_done: true, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC" } });
    await reload();
  });
  return (
    <main className="setup">
      <div className="head"><button type="button" className="quiet back" onClick={step > 1 ? () => setStep(step - 1) : onLeave}><Icon name="back" size={20} />{step > 1 ? "Back" : "Sign out"}</button><Logo /></div>
      <p className="steps"><span>Step {step} of 4</span>{[1, 2, 3, 4].map((n) => <i key={n} className={n <= step ? "on" : ""} />)}</p>
      <div className="card">
      {step === 1 && <><h1>What do you do?</h1><Profile me={me} onSaved={next} label="Next" /></>}
      {step === 2 && <><h1>Add your resume, if you have one</h1><Record onChanged={reload} /><div className="row"><button type="button" className="main" onClick={next}>Next</button></div></>}
      {step === 3 && <><h1>Connect your calendar</h1><Connections /><div className="row"><button type="button" className="main" onClick={next}>Next</button></div></>}
      {step === 4 && <><h1>How should your morning start?</h1><Morning me={me} onSaved={finish} label="Finish" /></>}
      <Problem text={problem} />
      </div>
      <div className="row"><button type="button" className="link" onClick={finish}>Skip setup</button></div>
    </main>
  );
}
