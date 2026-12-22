import { useEffect, useRef, useState } from "react";
import { number } from "./format";
import { LiveResult, quantile, Season, SimEvent } from "./simEngine";

export function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

function ticks(max: number) {
  const step = [500, 1000, 2000, 2500].find((s) => max / s <= 5) ?? 5000;
  return Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => i * step);
}

export function SeasonPath({ events, path, line, live, best }: {
  events: SimEvent[]; path: Season["path"]; line: number; live: LiveResult[]; best: number;
}) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const height = 280, left = 46, right = 14, top = 18, bottom = 28;
  const max = Math.max(1000, line * 1.12, path.at(-1)?.high ?? 0) * 1.04;
  const x = (i: number) => left + (i / (events.length - 1)) * (width - left - right);
  const y = (v: number) => top + (1 - v / max) * (height - top - bottom);
  const points = (key: "low" | "mid" | "high") => path.map((p, i) => `${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`);
  const years = events.map((e, i) => [e.date.slice(0, 4), i] as const).filter(([year], i) => !i || events[i - 1].date.slice(0, 4) !== year);
  const at = hover === null ? null : { event: events[hover], ...path[hover] };
  return (
    <div className="sim-chart" ref={ref}>
      <svg width={width} height={height} role="img"
        aria-label={`Projected total reaches ${number(path.at(-1)?.mid ?? 0)} after ${events.length} events; the line is around ${number(line)}`}
        onPointerMove={(e) => {
          const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
          setHover(Math.min(events.length - 1, Math.max(0, Math.round((px - left) / (width - left - right) * (events.length - 1)))));
        }} onPointerLeave={() => setHover(null)}>
        {ticks(max).map((t) => (
          <g key={t}><line x1={left} x2={width - right} y1={y(t)} y2={y(t)} className="grid" /><text x={left - 8} y={y(t) + 4} textAnchor="end">{number(t)}</text></g>
        ))}
        {years.map(([year, i]) => <text key={year} x={x(i)} y={height - 8} textAnchor={i ? "middle" : "start"}>{i || years[1]?.[1] !== 1 ? year : ""}</text>)}
        <polygon points={[...points("high"), ...points("low").reverse()].join(" ")} className="band" />
        <line x1={left} x2={width - right} y1={y(line)} y2={y(line)} className="rule" />
        <text x={left + 6} y={y(line) - 7} className="strong">Total to beat, about {number(line)}</text>
        <polyline points={points("mid").join(" ")} className="mine" />
        {live.map((r) => {
          const i = events.findIndex((e) => e.id === r.event_id);
          return i < 0 ? null : <circle key={r.event_id} cx={x(i)} cy={y(path[i]?.mid ?? 0)} r={5} className="dot" />;
        })}
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={top} y2={height - bottom} className="cursor" />}
      </svg>
      <p className="sim-readout">
        {at ? <><strong>After {at.event.name}:</strong> {number(at.mid)}, usually {number(at.low)} to {number(at.high)}</>
          : `Growth slows once you have ${best} counting events, because new scores only replace weaker ones.`}
      </p>
    </div>
  );
}

export function DistributionChart({ mine, line }: { mine: Float64Array; line: Float64Array }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const height = 280, left = 10, right = 10, band = 104, bins = 44;
  const all = [quantile(mine, 0.005), quantile(line, 0.005), quantile(mine, 0.995), quantile(line, 0.995)];
  const low = Math.max(0, Math.min(...all) - 300), high = Math.max(...all) + 300;
  const x = (v: number) => left + (v - low) / (high - low) * (width - left - right);
  const shape = (values: Float64Array, base: number) => {
    const counts = new Array<number>(bins).fill(0);
    for (const v of values) counts[Math.min(bins - 1, Math.max(0, Math.floor((v - low) / (high - low) * bins)))]++;
    const smooth = counts.map((c, i) => ((counts[i - 1] ?? 0) + 2 * c + (counts[i + 1] ?? 0)) / 4);
    const peak = Math.max(...smooth, 1);
    const tops = smooth.map((c, i) => `${(left + (i + 0.5) / bins * (width - left - right)).toFixed(1)},${(base - c / peak * (band - 26)).toFixed(1)}`);
    return `${left},${base} ${tops.join(" ")} ${width - right},${base}`;
  };
  const above = (values: Float64Array, v: number) => values.reduce((n, value) => n + (value > v ? 1 : 0), 0) / values.length;
  const step = [250, 500, 1000, 2000].find((s) => (high - low) / s <= width / 80) ?? 2500;
  const marks = Array.from({ length: Math.floor(high / step) + 1 }, (_, i) => i * step).filter((t) => x(t) > 22 && x(t) < width - 22 && t >= low);
  const rows = [
    { name: "Your total", values: mine, base: 126, className: "band mine-fill" },
    { name: "Total to beat", values: line, base: 246, className: "band line-fill" },
  ];
  return (
    <div className="sim-chart" ref={ref}>
      <svg width={width} height={height} role="img"
        aria-label={`Your median total is ${number(quantile(mine, 0.5))}; the median total to beat is ${number(quantile(line, 0.5))}`}
        onPointerMove={(e) => setHover(low + (e.clientX - e.currentTarget.getBoundingClientRect().left - left) / (width - left - right) * (high - low))}
        onPointerLeave={() => setHover(null)}>
        {marks.map((t) => <g key={t}><line x1={x(t)} x2={x(t)} y1={16} y2={246} className="grid" /><text x={x(t)} y={268} textAnchor="middle">{number(t)}</text></g>)}
        {rows.map(({ name, values, base, className }) => {
          const mid = quantile(values, 0.5);
          return (
            <g key={name}>
              <polygon points={shape(values, base)} className={className} />
              <line x1={left} x2={width - right} y1={base} y2={base} className="axis" />
              <line x1={x(mid)} x2={x(mid)} y1={base - band + 22} y2={base} className="median" />
              <text x={x(mid) > width * 0.6 ? x(mid) - 7 : x(mid) + 7} y={base - band + 30} textAnchor={x(mid) > width * 0.6 ? "end" : "start"} className="strong">{name}, {number(mid)}</text>
            </g>
          );
        })}
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={16} y2={246} className="cursor" />}
      </svg>
      <p className="sim-readout">
        {hover !== null
          ? <><strong>{number(hover)} points:</strong> you finish above it {Math.round(above(mine, hover) * 100)}% of the time, and it is enough for a place {Math.round((1 - above(line, hover)) * 100)}% of the time.</>
          : "Labels mark the middle season of each. Point at the chart to check any total."}
      </p>
    </div>
  );
}
