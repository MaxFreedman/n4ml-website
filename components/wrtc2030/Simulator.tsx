import { useEffect, useMemo, useState } from "react";
import { apiJson } from "./api";
import { DistributionChart, SeasonPath } from "./SimCharts";
import { compact, number, percentText } from "./format";
import MathNotes from "./MathNotes";
import SeasonRace from "./SeasonRace";
import { CategoryMap, ConfidenceTag, GamePlan, SolarCard } from "./AdvicePanels";
import { advise, applyEdits, areaName, confidence, type Edit, editEntry, multiStrength, type Outlook, type Settings, strength, strengthNeeded } from "./advisor";
import {
  areaValue, Benchmarks, CATEGORIES, Category, eventLevers, familyOf, finishedEvents, Forecast, Plan, PlanEntry,
  checkedPoints, plannedPoints, quantile, requiredPercent, simulateField, simulatePlan, SimEvent
} from "./simEngine";
import "./simulator.css";

const TRIALS = 1000;
const EFFORT = [["1", "Same as past seasons"], ["1.7", "More than usual"], ["3", "Nearly every event"]];
const SPREAD = [["5", "Very steady"], ["10", "Typical"], ["18", "Up and down"]];

type SimRules = { events: SimEvent[]; qualification_areas: { code: string; name: string }[] };
type Loaded = { forecast: Forecast; benchmarks: Benchmarks; outlook: Outlook };
/** Only what the visitor chose, so everything else follows new results. */
type Saved = { answers: Partial<Settings>; byHand: Record<string, Edit> };


/** The value once it has stopped changing, so dragging a slider stays smooth. */
function useSettled<T>(value: T): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), 180);
    return () => clearTimeout(timer);
  }, [value]);
  return settled;
}

/** The answers most people would give, so nobody has to fill in a form first. */
function usualSettings({ forecast }: Loaded): Settings {
  const me = forecast.field.find((c) => c.call === forecast.call);
  const solo = me?.history.filter((r) => !r.multi) ?? [];
  return {
    contests: 14,
    lowPowerOnly: solo.length >= 3 && solo.every((r) => r.tier.endsWith("LP")),
    multi: (multiStrength(me)?.share ?? 0) >= 0.6,
    strength: null,
    area: forecast.station_area,
  };
}

export default function Simulator({ rules, call, onCall }: { rules: SimRules; call: string; onCall: (call: string) => void }) {
  const [draft, setDraft] = useState(call);
  const [race, setRace] = useState("");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      apiJson<Forecast>(`/forecast?${new URLSearchParams({ race, call })}`),
      apiJson<Benchmarks>("/benchmarks"),
    ]).then(async ([forecast, benchmarks]) => {
      const outlook = await apiJson<Outlook>(`/outlook?qa=${forecast.station_area.split("/")[0]}`);
      if (cancelled) return;
      setLoaded({ forecast, benchmarks, outlook });
      setError(null);
    }).catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Could not load past results"); });
    return () => { cancelled = true; };
  }, [race, call]);

  return (
    <div className="sim">
      <form className="wrtc-card sim-setup" onSubmit={(e) => {
        e.preventDefault();
        if (/^[A-Z0-9/]{3,16}$/.test(draft.trim())) onCall(draft.trim());
      }}>
        <label htmlFor="sim-call">Callsign
          <input id="sim-call" value={draft} onChange={(e) => setDraft(e.target.value.toUpperCase())} autoComplete="off" spellCheck={false} />
        </label>
        <button className="wrtc-btn wrtc-btn-primary" type="submit" disabled={!draft.trim() || draft.trim() === call}>Load</button>
        <label htmlFor="sim-race" className="sim-grow">Race
          <select id="sim-race" value={race} onChange={(e) => setRace(e.target.value)}>
            <option value="">{call}&rsquo;s home area</option>
            <option value="YOUTH">Youth Team Leader, worldwide</option>
            {rules.qualification_areas.map((a) => <option key={a.code} value={a.code}>{a.code}: {a.name}</option>)}
          </select>
        </label>
      </form>
      {error && <div className="wrtc-banner error" role="alert">{error}</div>}
      {!loaded && !error && <div className="wrtc-card" role="status">Loading past results…</div>}
      {loaded && !error && (loaded.forecast.season.length
        ? <Race key={`${loaded.forecast.race}:${loaded.forecast.call}`} events={rules.events} loaded={loaded} />
        : <div className="wrtc-card">Past results are still downloading. Try again in a few minutes.</div>)}
    </div>
  );
}

function Race({ events, loaded }: { events: SimEvent[]; loaded: Loaded }) {
  const { forecast, benchmarks, outlook } = loaded;
  const storageKey = `wrtc-sim-advice:${forecast.race}:${forecast.call}`;
  const usual = useMemo(() => usualSettings(loaded), [loaded]);
  const [saved, setSaved] = useState<Saved>(() => {
    try {
      const stored = JSON.parse(localStorage.getItem(storageKey) || "{}");
      // Earlier versions saved every setting and the forecast behind each edited contest.
      const answers = stored.answers ?? Object.fromEntries(Object.entries(stored.settings ?? {})
        .filter(([key, value]) => value !== usual[key as keyof Settings]));
      const byHand = Object.fromEntries(Object.entries<PlanEntry>(stored.byHand ?? {})
        .map(([id, { edge, percent, ...edit }]) => [id, edge ? edit : { ...edit, percent }]));
      return { answers, byHand };
    } catch {
      return { answers: {}, byHand: {} };
    }
  });
  const { answers, byHand } = saved;
  const settings = useMemo<Settings>(() => ({ ...usual, ...answers }), [usual, answers]);
  const [effort, setEffort] = useState("1");
  const [spread, setSpread] = useState("10");
  const [pinned, setPinned] = useState<{ odds: number; median: number; sure: number } | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(saved));
    } catch { /* Private browsing: the plan just is not remembered. */ }
  }, [saved, storageKey]);

  const me = useMemo(() => forecast.field.find((c) => c.call === forecast.call), [forecast]);
  const checking = useMemo(() => new Map((me?.live ?? []).flatMap((row) => {
    if (!row.checking) return [];
    const { model, score } = row.checking;
    const points = Float64Array.from({ length: TRIALS }, (_, i) => checkedPoints(row, i));
    const source = model.origin === "cycle" ? "this cycle" :
      model.origin === "aa-cw 2026" ? "All Asian CW 2026" : model.origin.toUpperCase();
    const change = 100 * (model.retained[50] - 1);
    const loss = Math.abs(change) < .05 ? "no median change" : `${Math.abs(change).toFixed(1)}% median ${change < 0 ? "loss" : "gain"}`;
    return [[row.event_id, `After checking, about ${number(score * model.retained[50])} contest points (${loss}) and ${number(quantile(points, .5))} WRTC points (middle 80%: ${number(quantile(points, .1))}–${number(quantile(points, .9))}). Based on ${number(model.n)} matches from ${source}.`] as const];
  })), [me]);
  const finished = useMemo(() => finishedEvents(events, forecast.field, new Date()), [events, forecast]);
  const remaining = events.filter((e) => !finished.has(e.id));
  const fieldInput = useMemo(() => ({ forecast, events, benchmarks, finished, effort: Number(effort) }),
    [forecast, events, benchmarks, finished, effort]);
  const field = useMemo(() => simulateField({ ...fieldInput, trials: TRIALS, seed: 2030 }), [fieldInput]);
  const record = useMemo(() => strength(me, outlook), [me, outlook]);
  const auto = Math.max(1, Math.round(record.overall * 100));
  // Your own answer beats a forecast from your record. How far off people are about themselves is an assumption.
  const doubt = settings.strength !== null ? 0.2 : record.sd;
  const lowDoubt = outlook.model.power_spread;
  const lowRecord = settings.strength !== null ? 0 : record.lowRecord;
  const input = (current: Plan) => ({
    doubt, lowDoubt, lowRecord,
    me, events, plan: current, homeArea: forecast.station_area, benchmarks, limits: forecast.limits,
    finished, line: field.line, spread: Number(spread), seed: 73,
  });
  const adviceInput = useMemo(() => ({
    me, call: forecast.call, events, finished, outlook, benchmarks, limits: forecast.limits, settings,
  }), [me, forecast, events, finished, outlook, benchmarks, settings]);
  const { advice, plan: advised } = useMemo(() => advise(adviceInput), [adviceInput]);
  const plan = useMemo(() => applyEdits(advised, advice, byHand), [advised, advice, byHand]);
  const areas = Object.keys(outlook.tops);
  const calm = useSettled(adviceInput);
  const places = useMemo(() => areas.length < 2 ? [] : areas.map((area) => {
    const there = input(advise({ ...calm, settings: { ...calm.settings, area } }).plan);
    return { area, odds: simulatePlan(there).odds, sure: confidence(there).percent };
  }), [calm, field]); // eslint-disable-line react-hooks/exhaustive-deps
  // What most people do: the same contests, assisted, with as much power as they have.
  const usualWay = useMemo(() => {
    const power = settings.lowPowerOnly ? "LP" : "HP";
    const old: Plan = { ...advised };
    for (const { event, options } of advice) {
      const option = options.find((o) => o.category === `SOA_${power}`) ?? options.find((o) => o.category === `SO_${power}`)!;
      old[event.id] = { ...advised[event.id], category: option.category, percent: option.percent, edge: option.edge };
    }
    return simulatePlan(input(old)).odds;
  }, [advised, advice, field]); // eslint-disable-line react-hooks/exhaustive-deps
  const season = simulatePlan({ ...input(plan), withPath: true });
  const settled = useSettled(plan);
  /* eslint-disable react-hooks/exhaustive-deps -- input() only reads the values listed */
  const levers = useMemo(() => eventLevers(input(settled)), [settled, field, spread, doubt]);
  const sure = useMemo(() => {
    const now = input(settled);
    return {
      ...confidence(now),
      knownStrength: confidence({ ...now, doubt: 0 }).percent,
      knownPower: confidence({ ...now, lowDoubt: 0 }).percent,
    };
  }, [settled, field, spread, doubt]);
  // The same odds once your record is longer, at the same strength.
  const later = useMemo(() => {
    if (settings.strength !== null) return [];
    const { bins, sd } = outlook.model.strength;
    return bins.slice(0, -1).flatMap((most, i) => most > record.results && sd[i + 1] < doubt
      ? [{ results: most + 1, percent: confidence({ ...input(settled), doubt: sd[i + 1] }).percent }] : []);
  }, [settled, field, spread, doubt, record]);
  const target = useMemo(() => strengthNeeded(calm, (p) =>
    simulatePlan({ ...input(p), line: field.line.subarray(0, 400), doubt: 0.2 }).odds), [calm, field]);
  const need = useMemo(() => [0.5, 0.9].map((target) => requiredPercent(input(settled), target)), [settled, field, spread]);
  /* eslint-enable react-hooks/exhaustive-deps */

  const median = quantile(season.totals, 0.5);
  const low = quantile(season.totals, 0.1);
  const high = quantile(season.totals, 0.9);
  const lineMid = quantile(field.line, 0.5);
  const planned = remaining.filter((e) => plan[e.id].on);
  const answer = (patch: Partial<Settings>) => setSaved((s) => ({ answers: { ...s.answers, ...patch }, byHand: {} }));
  const change = (id: string, patch: Edit) =>
    setSaved((s) => ({ ...s, byHand: { ...s.byHand, [id]: editEntry(advice, settings.area, id, plan[id], s.byHand[id], patch) } }));
  const changeAll = (patch: (id: string) => Edit) =>
    setSaved((s) => ({ ...s, byHand: Object.fromEntries(Object.entries(plan).map(([id, e]) => [id, editEntry(advice, settings.area, id, e, s.byHand[id], patch(id))])) }));
  const bestPlace = [...places].sort((a, b) => b.odds - a.odds)[0];
  const herePlace = places.find((p) => p.area === settings.area);
  const place = forecast.slots === 1 ? "the place" : `one of the ${forecast.slots} places`;
  const seasons = Math.round(season.odds * 100);
  const topLever = remaining.filter((e) => !plan[e.id].on).sort((a, b) => levers[b.id].odds - levers[a.id].odds || levers[b.id].points - levers[a.id].points)[0];

  return (
    <>
      <section className="sim-hero" aria-label="Simulated odds">
        <div className="sim-odds">
          <h2>{forecast.call} in {forecast.race === "YOUTH" ? "the youth race" : forecast.race}</h2>
          <p className="sim-big" aria-live="polite">{percentText(season.odds)}</p>
          <p className="sim-lead">
            chance of taking {place} if you follow the plan below.
            {pinned && <> Your saved plan had {percentText(pinned.odds)}, at {pinned.sure}% confidence.</>}
          </p>
          <p className="sim-sure"><strong>{sure.percent}% confidence.</strong> {sure.high - sure.low < 0.01
            ? "The answer stays the same across everything we can't know yet."
            : <>Allowing for what we can&rsquo;t know yet, your odds are probably between {percentText(sure.low)} and {percentText(sure.high)}.</>}
            {Math.max(sure.knownStrength, sure.knownPower) >= sure.percent + 5 && (sure.knownStrength >= sure.knownPower
              ? ` Your strength is the biggest unknown. Pinning it down would give about ${sure.knownStrength}%.`
              : ` The score you keep on low power is the biggest unknown. Entering the same contest once at each power level would help show it, for up to ${sure.knownPower}%.`)}</p>
          <p>{target === null
            ? "Even matching the area's best would leave you under an even chance."
            : <>An even chance takes a strength of about <strong>{target}%</strong>.</>} {settings.strength === null
            ? `Your record points to about ${auto}%.` : `You have set ${settings.strength}%.`}</p>
          {Object.keys(byHand).length === 0 && season.odds - usualWay >= 0.02 && (
            <p>Entering the same contests {settings.lowPowerOnly ? "assisted" : "assisted with high power"} would give you {percentText(usualWay)}. The category choices make the difference.</p>
          )}
          {season.odds < 0.5 && settings.contests < 24 && <p>Spare contests raise your odds, because weak results drop out. Try &ldquo;All of them&rdquo; below.</p>}
          <button className="wrtc-btn" onClick={() => setPinned({ odds: season.odds, median, sure: sure.percent })}>Save this plan to compare</button>
        </div>
        <div className="sim-dots" role="img" aria-label={`${seasons} of 100 simulated seasons win a place`}>
          {Array.from({ length: 100 }, (_, i) => <i key={i} className={i < seasons ? "won" : ""} />)}
          <span>Each dot is one season in 100</span>
        </div>
        <dl className="sim-facts">
          <div><dt>Your likely total</dt><dd>{number(median)}</dd><dd className="sim-note">usually {number(low)} to {number(high)}
            {pinned && `, ${median >= pinned.median ? "+" : "−"}${number(Math.abs(median - pinned.median))} vs saved`}</dd></div>
          <div><dt>Total to beat</dt><dd>{number(lineMid)}</dd><dd className="sim-note">usually {number(quantile(field.line, 0.1))} to {number(quantile(field.line, 0.9))}</dd></div>
          <div><dt>Earned so far</dt><dd>{number((me?.live ?? []).reduce((sum, r) => sum + r.points, 0))}</dd><dd className="sim-note">{me?.live.length ?? 0} of {finished.size} {finished.size === 1 ? "event" : "events"} so far{checking.size > 0 && ", provisional"}</dd></div>
          <div><dt>WRTC 2026</dt><dd>{me?.official_2026 ? number(me.official_2026.points) : "None"}</dd>
            <dd className="sim-note">{me?.official_2026 ? `#${number(me.official_2026.rank)} in ${me.official_2026.area}, best 8 events` : "not in the official standings"}
              {forecast.line_2026 !== null && `. #${forecast.slots} had ${number(forecast.line_2026)}`}</dd></div>
        </dl>
      </section>

      <section className="wrtc-card sim-answers" aria-label="Your situation">
        <fieldset>
          <legend>Contests you can do by November 2028</legend>
          <div className="sim-switch">
            {[[forecast.limits.best, `${forecast.limits.best}, the minimum`], [14, "14, with spares"], [24, "All of them"]].map(([n, label]) => (
              <button key={n} aria-pressed={settings.contests === n} onClick={() => answer({ contests: n as number })}>{label}</button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend>Power you can run</legend>
          <div className="sim-switch">
            <button aria-pressed={!settings.lowPowerOnly} onClick={() => answer({ lowPowerOnly: false })}>High or low</button>
            <button aria-pressed={settings.lowPowerOnly} onClick={() => answer({ lowPowerOnly: true })}>Low only</button>
          </div>
        </fieldset>
        <fieldset>
          <legend>Can you join a strong multi-op team?</legend>
          <div className="sim-switch">
            <button aria-pressed={settings.multi} onClick={() => answer({ multi: true })}>Yes</button>
            <button aria-pressed={!settings.multi} onClick={() => answer({ multi: false })}>No</button>
          </div>
        </fieldset>
        <div>
          <label htmlFor="sim-strength">Your strength: your high-power score as a share of the area&rsquo;s best</label>
          <span className="sim-slide">
            <input id="sim-strength" type="range" min={1} max={110} value={settings.strength ?? auto} onChange={(e) => answer({ strength: Number(e.target.value) })} />
            <output htmlFor="sim-strength">{settings.strength ?? auto}%</output>
          </span>
          <small>{settings.strength !== null
            ? <>Set by you. <button className="sim-link" onClick={() => answer({ strength: null })}>Use the estimate, {auto}%</button></>
            : `Forecast from ${record.results} solo ${record.results === 1 ? "result" : "results"} and any team results. Operators with a record like this usually land between ${Math.max(1, Math.round(record.overall * 100 * Math.exp(-1.28 * record.sd)))}% and ${Math.min(110, Math.round(record.overall * 100 * Math.exp(1.28 * record.sd)))}%. Set it yourself if you know better.`}</small>
        </div>
        {places.length > 0 && (
          <fieldset className="sim-places">
            <legend>Where you operate</legend>
            <div className="sim-switch">
              {places.map((p) => <button key={p.area} aria-pressed={p.area === settings.area} onClick={() => answer({ area: p.area })}>{areaName(p.area)}, {percentText(p.odds)}<small>{p.sure}% confidence</small></button>)}
            </div>
            <small>{bestPlace && herePlace && bestPlace.odds - herePlace.odds >= 0.05
              ? `Your odds look better from ${areaName(bestPlace.area)}, if you can match the same share of its top scores.`
              : "You already have about the best spot in your area."}</small>
          </fieldset>
        )}
      </section>

      {settings.strength === null && sure.percent < 90 && (
        <section className="wrtc-card" aria-label="How to raise your confidence">
          <h2>How to raise your confidence</h2>
          <p className="wrtc-sub">A longer record makes your strength easier to predict. This is the same plan at the same strength, with more solo results on file.</p>
          <ul className="sim-raise">
            {[{ label: `Now, ${record.results} solo ${record.results === 1 ? "result" : "results"}`, percent: sure.percent },
              ...later.map((l) => ({ label: `${l.results} solo results`, percent: l.percent })),
              { label: "If your strength were known exactly", percent: sure.knownStrength }].map((row) => (
              <li key={row.label}><span>{row.label}</span><i><b style={{ width: `${row.percent}%` }} /></i><strong>{row.percent}%</strong></li>
            ))}
          </ul>
          <p className="wrtc-sub sim-foot">The quickest way is to set your strength above, if you know it. Compare a full effort of yours with the top high-power score in your area that year.</p>
        </section>
      )}

      <GamePlan confidence={sure.percent} advice={advice} plan={plan} limits={forecast.limits} edited={Object.keys(byHand).length > 0} />

      <div className="sim-pair">
        <CategoryMap outlook={outlook} area={settings.area} events={remaining} />
        <SolarCard outlook={outlook} area={settings.area} events={remaining} />
      </div>

      <div className="sim-pair">
        <section className="wrtc-card">
          <h2>Your season, event by event <ConfidenceTag percent={sure.percent} /></h2>
          <p className="wrtc-sub">Running total with the 80% range. Dots are scores already in.</p>
          <SeasonPath events={events} path={season.path} line={lineMid} live={me?.live ?? []} best={forecast.limits.best} />
        </section>
        <section className="wrtc-card">
          <h2>Where you land against the line <ConfidenceTag percent={sure.percent} /></h2>
          <p className="wrtc-sub">Final totals across all simulated seasons. You win a place when yours is higher.</p>
          <DistributionChart mine={season.totals} line={field.line} />
        </section>
      </div>

      <details className="wrtc-card sim-manual">
        <summary><h2>Change the plan by hand</h2></summary>
        <p className="wrtc-sub">
          Everything here is already filled in. Changes you make replace the advice until you reset.
          {need[0] !== null && need[1] !== null && ` An even chance takes an average of ${need[0]}% of the top score in your planned events; 90% takes ${need[1]}%.`}
          {topLever && levers[topLever.id].points >= 1 && <> Adding <strong>{topLever.name}</strong> would help most.</>}
        </p>
        <div className="sim-tools">
          <label htmlFor="sim-all">Set every percentage to
            <span className="sim-slide"><input id="sim-all" type="range" min={0} max={100} aria-label="Percent of top score for every event"
              value={planned.length ? Math.round(planned.reduce((sum, e) => sum + plan[e.id].percent, 0) / planned.length) : 0}
              onChange={(e) => changeAll(() => ({ percent: Number(e.target.value) }))} />
              <output htmlFor="sim-all">{planned.length ? Math.round(planned.reduce((sum, e) => sum + plan[e.id].percent, 0) / planned.length) : 0}%</output></span>
          </label>
          <label htmlFor="sim-cat">Category for all
            <select id="sim-cat" value="" onChange={(e) => changeAll(() => ({ category: e.target.value as Category }))}>
              <option value="" disabled>Choose…</option>
              {Object.entries(CATEGORIES).map(([key, c]) => <option key={key} value={key}>{c.label}</option>)}
            </select>
          </label>
          <label htmlFor="sim-spread">Spread of percentages
            <select id="sim-spread" value={spread} onChange={(e) => setSpread(e.target.value)}>
              {SPREAD.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
            </select>
          </label>
          <label htmlFor="sim-effort">Rivals enter
            <select id="sim-effort" value={effort} onChange={(e) => setEffort(e.target.value)}>
              {EFFORT.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
            </select>
          </label>
          <div className="sim-buttons">
            <button className="wrtc-btn" onClick={() => changeAll(() => ({ on: true }))}>Enter all</button>
            <button className="wrtc-btn" onClick={() => changeAll((id) => ({ on: Boolean(me?.history.some((r) => r.family === familyOf(id))) }))}>Only my usual</button>
            <button className="wrtc-btn" onClick={() => changeAll(() => ({ on: false }))}>Clear</button>
            <button className="wrtc-btn" onClick={() => setSaved((s) => ({ ...s, byHand: {} }))}>Back to the advice</button>
          </div>
        </div>
        <ul className="sim-plan">
          {events.map((event) => {
            const entry = plan[event.id];
            const actual = me?.live.find((r) => r.event_id === event.id);
            const done = finished.has(event.id);
            const family = familyOf(event.id);
            const top = entry.area === settings.area ? advice.find((a) => a.event.id === event.id)?.options.find((o) => o.category === entry.category)?.raw : undefined;
            const lever = levers[event.id] ?? { odds: 0, points: 0 };
            const when = new Date(`${event.date}T12:00:00`).toLocaleDateString("en-US", { month: "short", year: "numeric" });
            if (done) {
              return (
                <li key={event.id} className="done">
                  <span className="sim-event"><strong>{event.name}</strong><small>{when}</small></span>
                  <span className="sim-result">{actual ? <>
                    {number(actual.points)} points as {actual.callsign} · {actual.source === "final_sponsor" ? "final" : actual.source === "raw_sponsor" ? "sponsor raw" : actual.source === "raw_3830" ? "3830 claim" : "recorded"}
                    {checking.has(event.id) && <small style={{ display: "block" }}>{checking.get(event.id)}</small>}
                  </> : "Not entered"}</span>
                </li>
              );
            }
            return (
              <li key={event.id} className={entry.on ? "" : "off"}>
                <div className="sim-event">
                  <input id={`on-${event.id}`} type="checkbox" checked={entry.on} onChange={(e) => change(event.id, { on: e.target.checked })} />
                  <label htmlFor={`on-${event.id}`}><strong>{event.name}</strong><small>{when}, worth {areaValue(benchmarks, entry.area, family)}</small></label>
                </div>
                <span className="sim-slide">
                  <input type="range" min={0} max={100} value={entry.percent} disabled={!entry.on} aria-label={`${event.name}, percent of top score`}
                    onChange={(e) => change(event.id, { percent: Number(e.target.value) })} />
                  <output>{entry.percent}%</output>
                </span>
                <span className="sim-selects">
                  <select value={entry.category} disabled={!entry.on} aria-label={`${event.name}, category`}
                    onChange={(e) => change(event.id, { category: e.target.value as Category })}>
                    {Object.entries(CATEGORIES).map(([key, c]) => <option key={key} value={key}>{c.label}</option>)}
                  </select>
                  <select value={entry.area} disabled={!entry.on} aria-label={`${event.name}, operating from`}
                    onChange={(e) => change(event.id, { area: e.target.value })}>
                    {Object.keys(benchmarks.values).map((area) => (
                      <option key={area} value={area}>{area === forecast.station_area ? `Home, ${area.replace(/\/$/, "").replace("/", " ")}` : area.replace(/\/$/, "").replace("/", " ")}</option>
                    ))}
                  </select>
                </span>
                <span className="sim-worth">
                  <strong>{entry.on ? number(plannedPoints(entry, event.id, benchmarks)) : 0} pts</strong>
                  <small>{entry.edge && top ? `about ${compact(top)} raw` : `${entry.percent}% of the top`}</small>
                </span>
                <span className="sim-lever" title={entry.on ? "What you would lose by skipping it" : "What you would gain by entering"}>
                  <i style={{ width: `${Math.min(100, Math.max(0, lever.points) / 5)}%` }} />
                  <small>{entry.on ? "Adds" : "Would add"} {number(Math.max(0, lever.points))} to total{Math.abs(lever.odds) >= 0.005 && `, ${lever.odds > 0 ? "+" : "−"}${number(Math.abs(lever.odds) * 100)}% odds`}</small>
                </span>
              </li>
            );
          })}
        </ul>
        <p className="wrtc-sub sim-foot">Only your best {forecast.limits.best} events count, with up to {forecast.limits.multi} multi-op and {forecast.limits.away} from outside your home area.</p>
      </details>

      <SeasonRace confidence={sure.percent} fieldInput={fieldInput} planInput={input(plan)} />

      <section className="wrtc-card">
        <h2>Who you&rsquo;re up against <ConfidenceTag percent={sure.percent} /></h2>
        <p className="wrtc-sub">Chance each rival takes a place if you don&rsquo;t, based on their results since 2023.</p>
        <div className="wrtc-table-wrap">
          <table className="wrtc-table">
            <thead><tr><th>Callsign</th><th className="wrtc-right">Odds</th><th className="wrtc-right">Likely total</th><th className="wrtc-right">This cycle</th><th className="wrtc-right">WRTC 2026</th><th className="wrtc-right">You beat them</th></tr></thead>
            <tbody>
              {[...field.rivals].sort((a, b) => b.places - a.places || b.median - a.median).slice(0, 15).map(({ contender, places, median: mid, totals }) => (
                <tr key={contender.call}>
                  <td className="wrtc-mono"><strong>{contender.call}</strong></td>
                  <td className="wrtc-right">{percentText(places / TRIALS)}</td>
                  <td className="wrtc-right">{number(mid)}</td>
                  <td className="wrtc-right">{contender.live.length ? number(contender.live.reduce((s, r) => s + r.points, 0)) : "None"}</td>
                  <td className="wrtc-right">{contender.official_2026 ? number(contender.official_2026.points) : "None"}</td>
                  <td className="wrtc-right">{percentText(season.totals.reduce((n, v, t) => n + (v > totals[t] ? 1 : 0), 0) / TRIALS)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="wrtc-sub sim-foot">
          This is a model, not a prediction. Rival odds were checked against the winners of past cycles: on 2021 to 2026, rivals given about 28% took a place 24% of the time, and rivals given about half took one 57% of the time. Soft categories fill up once others notice them, new contenders can&rsquo;t be foreseen, and your scores don&rsquo;t change theirs.
          {forecast.race === "YOUTH" && " Youth rivals were flagged by contest sponsors or 3830 in the last two seasons; their ages on 20 December 2026 are not verified."}
        </p>
      </section>

      <MathNotes outlook={outlook} benchmarks={benchmarks} area={settings.area} doubt={doubt} assumed={settings.strength !== null} advice={advice.find((a) => advised[a.event.id].on && a.raw > 0)} />
    </>
  );
}
