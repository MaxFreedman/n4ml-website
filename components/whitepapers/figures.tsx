import { type ReactNode, useState } from "react";
import { useWidth } from "../wrtc2030/SimCharts";
import results from "./results.json";

const FIRST = "#008a76", OURS = "#ab4829";
const percent = (v: number) => `${Math.round(v * 100)}%`;
const whole = (v: number) => v.toLocaleString("en-US");
const BANDS = ["Under 5%", "5% to 20%", "20% to 40%", "40% to 60%", "60% to 80%", "Over 80%"];
const MODES: Record<string, string> = { cw: "CW", ssb: "SSB", mixed: "Mixed" };
const REGIONS: Record<string, string> = { NA: "North America", EU: "Europe", DX: "Elsewhere" };

function Figure({ number, title, keys, height, label, rest, caption, draw, children }: {
  number: number; title: string; keys?: [color: string, name: string][]; height: number; label: string; rest: string; caption: ReactNode;
  draw: (width: number, tell: (text: string) => { onPointerEnter: () => void; onPointerLeave: () => void }) => ReactNode; children?: ReactNode;
}) {
  const [ref, width] = useWidth();
  const [note, setNote] = useState<string | null>(null);
  return (
    <figure className="wp-figure" id={`figure-${number}`}>
      <h4>{title}</h4>
      {keys && <div className="wp-key">{keys.map(([color, name]) => <span key={name}><i style={{ background: color }} />{name}</span>)}</div>}
      <div ref={ref}>
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
          {draw(width, (text) => ({ onPointerEnter: () => setNote(text), onPointerLeave: () => setNote(null) }))}
        </svg>
      </div>
      <p className="wp-readout" aria-hidden="true">{note ?? rest}</p>
      <figcaption><b>Figure {number}.</b> {caption}</figcaption>
      {children && <details><summary>Show the numbers</summary><div className="wp-scroll">{children}</div></details>}
    </figure>
  );
}

export function Calibration() {
  const height = 360, left = 46, bottom = 46, top = 10, right = 12;
  const series = [["Fixed activity and form", FIRST, results.bands.first], ["Variable activity and form", OURS, results.bands.ours]] as const;
  return (
    <Figure number={1} title="Forecast odds against the share who took a place" keys={[[FIRST, "Fixed activity and form"], [OURS, "Variable activity and form"]]} height={height}
      label="Calibration of rival odds. Holding activity and form fixed overstates the chances of the strongest rivals." rest="Point at a dot for its numbers."
      caption="Rival odds, 2021 to 2026. On the dashed line, odds match what happened. Points below the line indicate that the model overestimated qualification chances."
      draw={(width, tell) => {
        const x = (v: number) => left + v * (width - left - right), y = (v: number) => height - bottom - v * (height - bottom - top);
        return <>
          {[0, .25, .5, .75, 1].map((v) => <g key={v}>
            <line x1={left} x2={width - right} y1={y(v)} y2={y(v)} className="grid" />
            <text x={left - 8} y={y(v) + 5} textAnchor="end">{percent(v)}</text><text x={x(v)} y={height - bottom + 20} textAnchor="middle">{percent(v)}</text>
          </g>)}
          <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} className="ideal" />
          <text x={(left + width) / 2} y={height - 4} textAnchor="middle">Forecast odds</text>
          {series.map(([name, color, bands]) => <g key={name}>
            <polyline points={bands.map(([p, won]) => `${x(p)},${y(won)}`).join(" ")} stroke={color} className="line" />
            {bands.map(([p, won, n]) => <circle key={p} cx={x(p)} cy={y(won)} r={6} fill={color} className="dot" {...tell(`${name}: forecast ${percent(p)}, happened ${percent(won)}, ${whole(n)} forecasts`)} />)}
          </g>)}
        </>;
      }}>
      <table>
        <thead><tr><th>Forecast band</th><th>Fixed odds</th><th>Result</th><th>n</th><th>Variable odds</th><th>Result</th><th>n</th></tr></thead>
        <tbody>{BANDS.map((band, i) => <tr key={band}><td>{band}</td>{[results.bands.first[i], results.bands.ours[i]].map(([p, won, n], k) => [
          <td key={`${k}p`}>{percent(p)}</td>, <td key={`${k}w`}>{percent(won)}</td>, <td key={`${k}n`}>{whole(n)}</td>,
        ])}</tr>)}</tbody>
      </table>
    </Figure>
  );
}

export function Totals() {
  const height = 400, left = 56, bottom = 46, top = 24, right = 14;
  return (
    <Figure number={2} title="Total needed for a place: forecast and actual" height={height} label="Scatter of forecast and actual qualifying totals for 145 area cycles, with 80% ranges."
      rest="Point at a dot for its numbers." caption="All 145 area cycles, 2021 to 2026. Pale bars show the 80% range. On the dashed line the forecast was exact."
      draw={(width, tell) => {
        const x = (v: number) => left + v / 10000 * (width - left - right), y = (v: number) => height - bottom - v / 10000 * (height - bottom - top);
        return <>
          {[0, 2500, 5000, 7500, 10000].map((v) => <g key={v}>
            <line x1={left} x2={width - right} y1={y(v)} y2={y(v)} className="grid" />
            <text x={left - 8} y={y(v) + 5} textAnchor="end">{whole(v)}</text><text x={x(v)} y={height - bottom + 20} textAnchor={v === 10000 ? "end" : "middle"}>{whole(v)}</text>
          </g>)}
          <line x1={x(0)} y1={y(0)} x2={x(10000)} y2={y(10000)} className="ideal" />
          <text x={(left + width) / 2} y={height - 4} textAnchor="middle">Middle forecast</text><text x={left} y={14}>Actual total</text>
          {results.totals.map(([low, mid, high], i) => <line key={i} x1={x(mid)} x2={x(mid)} y1={y(low)} y2={y(high)} stroke={FIRST} strokeWidth={2} opacity={.28} />)}
          {results.totals.map(([low, mid, high, actual], i) => <circle key={i} cx={x(mid)} cy={y(actual)} r={5} fill={OURS} className="dot" {...tell(`Forecast ${whole(mid)} (${whole(low)} to ${whole(high)}), actual ${whole(actual)}`)} />)}
        </>;
      }} />
  );
}

export function Spread() {
  const height = 330, left = 40, bottom = 64, top = 10, right = 24;
  const shares = ["0–20%", "20–40%", "40–60%", "60–80%", "80–100%"];
  const series = [["Future low power", OURS, results.mix[0]], ["Future high power", FIRST, results.mix[1]]] as const;
  return (
    <Figure number={3} title="How far future results stray from the past record" keys={[[OURS, "Future low power"], [FIRST, "Future high power"]]} height={height}
      label="Forecast spread by low-power share of the record. Low-power results become more predictable, and high-power results less, as the share rises." rest="Lower is more predictable."
      caption="Spread on a log scale, for operators with six or more past results. Cycles ending 2020 to 2026."
      draw={(width, tell) => {
        const x = (i: number) => left + 30 + i * (width - left - right - 60) / 4, y = (v: number) => height - bottom - (v - .4) / .8 * (height - bottom - top);
        return <>
          {[.4, .6, .8, 1, 1.2].map((v) => <g key={v}><line x1={left} x2={width - right} y1={y(v)} y2={y(v)} className="grid" /><text x={left - 8} y={y(v) + 5} textAnchor="end">{v.toFixed(1)}</text></g>)}
          {shares.map((s, i) => <text key={s} x={x(i)} y={height - bottom + 22} textAnchor="middle">{s}</text>)}
          <text x={(left + width) / 2} y={height - 10} textAnchor="middle">Share of past record made on low power</text>
          {series.map(([name, color, values]) => <g key={name}>
            <polyline points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} stroke={color} className="line" />
            {values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={6} fill={color} className="dot" {...tell(`${name}, ${shares[i]} of record on low power: spread ${v.toFixed(2)}`)} />)}
          </g>)}
        </>;
      }} />
  );
}

export function LowPower() {
  const row = 46, height = 9 * row + 34;
  return (
    <Figure number={4} title="Share of a high-power score kept on low power" keys={[[FIRST, "Going down to low power"], [OURS, "Going back up to high"]]} height={height}
      label="Share kept in nine mode and region groups, measured in both directions, with 95% intervals." rest="Point at a dot for its numbers."
      caption="Medians with 95% intervals from resampling operators. The two directions are separate measurements of the same thing, so they should agree."
      draw={(width, tell) => {
        const left = Math.min(170, width * .44), x = (v: number) => left + (v - .4) / .4 * (width - left - 14);
        return <>
          {[.4, .5, .6, .7, .8].map((v) => <g key={v}><line x1={x(v)} x2={x(v)} y1={0} y2={height - 28} className="grid" /><text x={x(v)} y={height - 8} textAnchor="middle">{percent(v)}</text></g>)}
          {results.lowPower.map((r, i) => {
            const middle = row * i + row / 2, name = `${MODES[r.mode]}, ${REGIONS[r.region]}`;
            return <g key={name}>
              <text x={0} y={middle + 5} className="strong">{name}</text>
              {([[r.down, r.down_interval, -7, FIRST, "going down"], [r.up, r.up_interval, 7, OURS, "going back up"]] as const).map(([v, [low, high], shift, color, way]) => <g key={way}>
                <line x1={x(low)} x2={x(high)} y1={middle + shift} y2={middle + shift} stroke={color} strokeWidth={2} />
                <circle cx={x(v)} cy={middle + shift} r={5} fill={color} className="dot" {...tell(`${name}, ${way}: keeps ${percent(v)} (${percent(low)} to ${percent(high)})`)} />
              </g>)}
            </g>;
          })}
        </>;
      }}>
      <table>
        <thead><tr><th>Mode and region</th><th>Keeps</th><th>95% interval</th><th>Switches</th><th>Operators</th><th><i>p</i>, down = up</th><th>Holm</th></tr></thead>
        <tbody>{results.lowPower.map((r) => <tr key={r.mode + r.region}>
          <td>{MODES[r.mode]}, {REGIONS[r.region]}</td><td>{percent(r.keeps)}</td><td>{percent(r.interval[0])} to {percent(r.interval[1])}</td>
          <td>{whole(r.switches[0] + r.switches[1])}</td><td>{whole(r.operators)}</td><td>{r.p.toFixed(2)}</td><td>{r.holm.toFixed(2)}</td>
        </tr>)}</tbody>
      </table>
    </Figure>
  );
}
