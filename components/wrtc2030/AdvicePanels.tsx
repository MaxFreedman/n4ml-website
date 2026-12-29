import { useState } from "react";
import { type Advice, areaName, categoryMap, fluxAt, type Outlook, solarChange } from "./advisor";
import { compact, number, percentText } from "./format";
import { useWidth } from "./SimCharts";
import { CATEGORIES, familyOf, type Limits, type Plan, type SimEvent } from "./simEngine";

export const when = (date: string) => new Date(`${date}T12:00:00`).toLocaleDateString("en-US", { month: "short", year: "numeric" });

/** Shown beside every simulated result. */
export const ConfidenceTag = ({ percent }: { percent: number }) => (
  <span className="sim-tag" title="How well the odds hold up if the model’s guesses are off. See the math below.">{percent}% confidence</span>
);

export function GamePlan({ advice, plan, limits, edited, confidence }: { confidence: number; advice: Advice[]; plan: Plan; limits: Limits; edited: boolean }) {
  const chosen = advice.filter((a) => plan[a.event.id].on);
  const skipped = advice.filter((a) => !plan[a.event.id].on);
  const [open, setOpen] = useState<string | null>(null);
  return (
    <section className="wrtc-card">
      <h2>Your game plan <ConfidenceTag percent={confidence} /></h2>
      <p className="wrtc-sub">
        {chosen.length} contests, each in the category that should earn you the most. Your best {limits.best} will count.
        {edited && " You have changed some of these by hand."}
      </p>
      <ol className="sim-advice">
        {chosen.map((a, i) => {
          const entry = plan[a.event.id];
          const own = entry.category === a.category && entry.edge?.mean === a.edge.mean;
          const option = own ? a : a.options.find((o) => o.category === entry.category && entry.edge);
          const shown = open === a.event.id;
          return (
            <li key={a.event.id} className={i === 0 ? "next" : ""}>
              <button aria-expanded={shown} onClick={() => setOpen(shown ? null : a.event.id)}>
                <span className="sim-what"><small>{i === 0 ? `Next up, ${when(a.event.date)}` : when(a.event.date)}</small><strong>{a.event.name}</strong></span>
                <span className="sim-cat">{CATEGORIES[entry.category].label}</span>
                <span className="sim-num"><strong>{option?.raw ? compact(option.raw) : CATEGORIES[entry.category].multi ? "Team" : "—"}</strong><small>score to aim for</small></span>
                <span className="sim-num"><strong>{option ? number(option.points) : `${entry.percent}%`}</strong><small>{option ? "expected points" : "of the top, by hand"}</small></span>
                <span className="sim-num"><strong>{option ? percentText(option.win) : ""}</strong><small>{option ? "chance to win it" : ""}</small></span>
              </button>
              {shown && (
                <div className="sim-why">
                  {own ? <p>{a.reason}</p> : <p>You set this one by hand. The advice was {CATEGORIES[a.category].label.toLowerCase()}, for {number(a.points)} points.</p>}
                  {own && a.raw > 0 && <p>The top score here should be about <strong>{compact(a.top)}</strong>, and usually between {compact(a.low)} and {compact(a.high)}.</p>}
                  {own && a.rivals.length > 0 && (
                    <table className="wrtc-table">
                      <thead><tr><th>Likely rival</th><th className="wrtc-right">Enters this category</th><th className="wrtc-right">You beat them</th></tr></thead>
                      <tbody>{a.rivals.map((r) => <tr key={r.call}><td><strong>{r.call}</strong></td><td className="wrtc-right">{percentText(r.enters)}</td><td className="wrtc-right">{percentText(Math.min(r.beat, 0.99))}</td></tr>)}</tbody>
                    </table>
                  )}
                  <p className="sim-options">{a.options.map((o) => <span key={o.category}>{CATEGORIES[o.category].label} <strong>{number(o.points)}</strong></span>)}</p>
                </div>
              )}
            </li>
          );
        })}
      </ol>
      {skipped.length > 0 && <p className="wrtc-sub sim-foot">The other {skipped.length} should add the least. You can turn them on under &ldquo;Change the plan by hand&rdquo;.</p>}
    </section>
  );
}

export function CategoryMap({ outlook, area, events }: { outlook: Outlook; area: string; events: SimEvent[] }) {
  const rows = categoryMap(outlook, area, events);
  return (
    <section className="wrtc-card">
      <h2>Where {areaName(area)} is soft</h2>
      <p className="wrtc-sub">Expected top score in each category, as a share of the best solo score. Soft means well below what is usual across the region.</p>
      <div className="wrtc-table-wrap">
        <table className="wrtc-table sim-map">
          <thead><tr><th>Contest</th><th className="wrtc-right">Unassisted high</th><th className="wrtc-right">Assisted low</th><th className="wrtc-right">Unassisted low</th></tr></thead>
          <tbody>{rows.map(({ event, cells }) => (
            <tr key={event.id}><td>{event.name.replace(/\s*\d{4}$/, "")}</td>{cells.map((c) => <Share key={c.tier} share={c.share} usual={c.usual} />)}</tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}

function Share({ share, usual }: { share: number | null; usual: number | null }) {
  if (share === null) return <td className="wrtc-right">No category</td>;
  const ratio = usual ? share / usual : 1;
  const word = ratio < 0.75 ? "soft" : ratio > 1.33 ? "strong" : "";
  return <td className={`wrtc-right ${word}`}>{share < 0.01 ? "<1" : Math.round(share * 100)}%{word && <small>{word}</small>}</td>;
}

export function SolarCard({ outlook, area, events }: { outlook: Outlook; area: string; events: SimEvent[] }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const months = outlook.solar.map(([month, , predicted]) => ({ month, predicted, flux: fluxAt(outlook.solar, month) }));
  const height = 230, left = 38, right = 12, top = 14, bottom = 26, max = 260, min = 60;
  const x = (i: number) => left + i / (months.length - 1) * (width - left - right);
  const y = (v: number) => top + (max - v) / (max - min) * (height - top - bottom);
  const first = months.findIndex((m) => m.predicted);
  const line = (from: number, to: number) => months.slice(from, to).map((m, i) => `${x(from + i).toFixed(1)},${y(m.flux).toFixed(1)}`).join(" ");
  const since = (event: SimEvent) => `2025${event.date.slice(4, 7)}`;
  const last = [...new Map(events.map((e) => [familyOf(e.id), e])).values()].filter((e) => /cqww|arrl/.test(e.id));
  const at = hover === null ? null : months[hover];
  return (
    <section className="wrtc-card">
      <h2>The sun is fading</h2>
      <p className="wrtc-sub">Solar flux, with NOAA&rsquo;s forecast dashed. Score targets above already allow for it.</p>
      <div className="sim-chart" ref={ref}>
        <svg width={width} height={height} role="img" aria-label={`Solar flux falls from ${Math.round(Math.max(...months.map((m) => m.flux)))} at its peak to a forecast ${Math.round(months[months.length - 1].flux)} in late 2028`}
          onPointerMove={(e) => setHover(Math.min(months.length - 1, Math.max(0, Math.round((e.clientX - e.currentTarget.getBoundingClientRect().left - left) / (width - left - right) * (months.length - 1)))))}
          onPointerLeave={() => setHover(null)}>
          {[100, 150, 200, 250].map((t) => <g key={t}><line x1={left} x2={width - right} y1={y(t)} y2={y(t)} className="grid" /><text x={left - 7} y={y(t) + 4} textAnchor="end">{t}</text></g>)}
          {months.map((m, i) => m.month.endsWith("-01") && <text key={m.month} x={x(i)} y={height - 6} textAnchor={i ? "middle" : "start"}>{m.month.slice(0, 4)}</text>)}
          <polyline points={line(0, first < 0 ? months.length : first)} className="mine" />
          {first > 0 && <polyline points={line(first - 1, months.length)} className="mine ahead" />}
          {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={top} y2={height - bottom} className="cursor" />}
        </svg>
        <p className="sim-readout">{at ? <><strong>{when(`${at.month}-15`)}:</strong> flux {Math.round(at.flux)}{at.predicted ? ", forecast" : ""}</> : "When flux drops, SSB suffers more than CW, and low power more than high."}</p>
      </div>
      <table className="wrtc-table">
        <thead><tr><th>Top scores by 2028, against 2025</th><th className="wrtc-right">High power</th><th className="wrtc-right">Low power</th></tr></thead>
        <tbody>{last.map((e) => {
          const change = solarChange(outlook, area, e, since(e));
          const text = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(Math.round(v * 100))}%`;
          return <tr key={e.id}><td>{e.name}</td><td className="wrtc-right">{text(change.high)}</td><td className="wrtc-right">{text(change.low)}</td></tr>;
        })}</tbody>
      </table>
    </section>
  );
}
