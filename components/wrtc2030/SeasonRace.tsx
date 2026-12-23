import { useEffect, useMemo, useState } from "react";
import { ConfidenceTag } from "./AdvicePanels";
import { cumulative, Entry, FieldRun, pastSeason, simulateField, simulatePlan } from "./simEngine";

const ROWS = 12;

export default function SeasonRace({ fieldInput, planInput, confidence }: {
  confidence: number;
  fieldInput: Omit<Parameters<typeof simulateField>[0], "trials" | "seed">;
  planInput: Parameters<typeof simulatePlan>[0];
}) {
  const { forecast, events } = fieldInput;
  const [mode, setMode] = useState<"future" | "past">("future");
  const [roll, setRoll] = useState(1);
  const [step, setStep] = useState(events.length - 1);
  const [playing, setPlaying] = useState(false);

  const field: FieldRun = useMemo(() => simulateField({ ...fieldInput, trials: 1, checkingOffset: roll % 1000, seed: roll * 7919 }), [fieldInput, roll]);
  const mine = simulatePlan({ ...planInput, line: new Float64Array(1), checkingOffset: roll % 1000, seed: roll * 104729 }).sample;
  const steps = mode === "future"
    ? events.map((e) => ({ name: e.name, date: e.date }))
    : forecast.season.map((e) => ({ name: `${events.find((x) => x.id.endsWith(e.family))?.name.replace(/\s*\d{4}$/, "")} ${e.year}`, date: e.date }));

  const runners = useMemo(() => {
    const list: { call: string; entries: (Entry | null)[] }[] = mode === "past"
      ? forecast.field.map((c) => ({ call: c.call, entries: pastSeason(c, forecast.season) }))
      : field.rivals.map((r, i) => ({ call: r.contender.call, entries: field.sample[i] }));
    return list.map((r) => ({ call: r.call, totals: cumulative(r.entries, forecast.limits) }));
  }, [mode, forecast, field]);
  const all = mode === "past" ? runners : [...runners, { call: forecast.call, totals: cumulative(mine, forecast.limits) }];

  const last = steps.length - 1;
  const now = Math.min(step, last);
  const final = [...all].sort((a, b) => b.totals[last] - a.totals[last]);
  const shown = new Set(final.slice(0, ROWS).map((r) => r.call));
  if (forecast.call) shown.add(forecast.call);
  const order = [...all].filter((r) => r.totals[now] > 0).sort((a, b) => b.totals[now] - a.totals[now]);
  const rank = new Map(order.map((r, i) => [r.call, i + 1]));
  const visible = all.filter((r) => shown.has(r.call)).sort((a, b) => b.totals[now] - a.totals[now]);
  const slot = new Map(visible.map((r, i) => [r.call, i]));
  const top = Math.max(1, ...all.map((r) => r.totals[last]));

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setStep((s) => {
      if (s >= last) {
        setPlaying(false);
        return last;
      }
      return s + 1;
    }), 650);
    return () => clearInterval(timer);
  }, [playing, last]);

  const play = () => {
    if (!playing && now >= last) setStep(0);
    setPlaying(!playing);
  };
  const date = new Date(`${steps[now].date}T12:00:00`).toLocaleDateString("en-US", { month: "long", year: "numeric" });

  return (
    <section className="wrtc-card">
      <h2>Watch a season unfold {mode === "future" && <ConfidenceTag percent={confidence} />}</h2>
      <p className="wrtc-sub">{mode === "future"
        ? "One randomly simulated season with your current plan. Roll again for a different one."
        : `What really happened: the last ${steps.length} official results, scored by the 2030 rules.`}</p>
      <div className="sim-race-tools">
        <div className="sim-switch" role="group" aria-label="Season to show">
          <button aria-pressed={mode === "future"} onClick={() => { setMode("future"); setPlaying(false); setStep(events.length - 1); }}>Simulated season</button>
          <button aria-pressed={mode === "past"} onClick={() => { setMode("past"); setPlaying(false); setStep(forecast.season.length - 1); }}>Real past results</button>
        </div>
        <button className="wrtc-btn wrtc-btn-primary" onClick={play}>{playing ? "Pause" : "Play"}</button>
        {mode === "future" && <button className="wrtc-btn" onClick={() => { setRoll((r) => r + 1); setStep(0); setPlaying(true); }}>Roll another season</button>}
        <input type="range" min={0} max={last} value={now} aria-label="Event in the season"
          aria-valuetext={steps[now].name} onChange={(e) => { setPlaying(false); setStep(Number(e.target.value)); }} />
      </div>
      <p className="sim-race-now"><strong>{steps[now].name}</strong> {date}, event {now + 1} of {steps.length}</p>
      <ol className="sim-race" style={{ height: visible.length * 34 }}>
        {all.filter((r) => shown.has(r.call)).map((r) => {
          const total = r.totals[now];
          const position = rank.get(r.call);
          const kind = r.call === forecast.call ? "me" : position && position <= forecast.slots ? "in" : "";
          return (
            <li key={r.call} className={kind} style={{ transform: `translateY(${(slot.get(r.call) ?? 0) * 34}px)` }}>
              <span>{position ?? "–"}</span><strong>{r.call}</strong>
              <div><i style={{ width: `${total / top * 100}%` }} /><b>{Math.round(total).toLocaleString("en-US")}</b></div>
            </li>
          );
        })}
      </ol>
      <p className="sim-key"><i className="me" />{forecast.call} <i className="in" />In the top {forecast.slots} <i />Everyone else</p>
    </section>
  );
}
