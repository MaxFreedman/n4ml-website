// Season simulator: plays the remaining qualifying events thousands of times.
// Rivals are resampled from their own past results; you follow the plan on screen.

export type SimEvent = { id: string; name: string; short_name?: string; date: string };
export type Limits = { best: number; multi: number; away: number; dxcc: number };
export type PastResult = {
  family: string; year: number; callsign: string; tier: string;
  points: number; share: number; raw: number; multi: boolean; away: boolean;
  /** Best solo score that year where they operated; only sent for the operator being advised. */
  solo_best?: number;
};
export type LiveResult = {
  source?: string;
  checking?: {
    score: number; ceiling: number; leaders: [string, number][];
    model: { origin: string; n: number; retained: number[] };
  };
  event_id: string; callsign: string; points: number; multi: boolean; away: boolean;
  /** Only sent for the operator being advised. */
  raw?: number; low?: boolean; solo_best?: number;
};
export type Contender = {
  call: string; home_qa: string; country: string; dxcc: string | null;
  live: LiveResult[]; history: PastResult[];
  official_2026: { points: number; rank: number; entries: number; area: string } | null;
};
export type Forecast = {
  race: string; race_name: string; call: string; station_area: string; slots: number; limits: Limits;
  line_2026: number | null; editions: Record<string, number[]>;
  season: { family: string; year: number; date: string }[]; field: Contender[];
};
export type Benchmarks = {
  maxima: Record<string, Record<string, Record<string, number>>>;
  values: Record<string, Record<string, number>>;
};
export type Category = "SO_HP" | "SOA_HP" | "SO_LP" | "SOA_LP" | "MS" | "MS_LP" | "M2" | "MM";
/** Log of your score over the top one: a normal distribution. */
export type Edge = { mean: number; sd: number };
/** `edge` is a forecast; without it, `percent` was set by hand. */
export type PlanEntry = { on: boolean; percent: number; category: Category; area: string; edge?: Edge };
export type Plan = Record<string, PlanEntry>;
export type Entry = { points: number; multi: boolean; away: boolean };

export const CATEGORIES: Record<Category, { label: string; weight: number; tier: string; multi: boolean }> = {
  SO_HP: { label: "Single op, high power", weight: 1, tier: "SO_HP", multi: false },
  SOA_HP: { label: "Assisted, high power", weight: 1, tier: "SOA_HP", multi: false },
  SO_LP: { label: "Single op, low power", weight: 0.9, tier: "SO_LP", multi: false },
  SOA_LP: { label: "Assisted, low power", weight: 0.9, tier: "SOA_LP", multi: false },
  MS: { label: "Multi-single", weight: 0.9, tier: "MS", multi: true },
  MS_LP: { label: "Multi-single, low power", weight: 0.8, tier: "MS", multi: true },
  M2: { label: "Multi-two", weight: 0.85, tier: "M2", multi: true },
  MM: { label: "Multi-multi", weight: 0.75, tier: "MM", multi: true },
};

export const familyOf = (eventId: string) => eventId.slice(5);
export const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

export function random(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Key draws by station and trial, independent of plan seeds. The same log always
// gets the same correction whether it belongs to a rival, a teammate or the leader.
function stationSeed(event: string, call: string) {
  let hash = 2166136261;
  for (const char of event + ":" + call) hash = Math.imul(hash ^ char.charCodeAt(0), 16777619);
  return hash;
}

const checked = new WeakMap<LiveResult, Float64Array>();
export function checkedPoints(row: LiveResult, trial: number): number {
  const c = row.checking;
  if (!c) return row.points;
  let values = checked.get(row);
  if (!values || trial >= values.length) {
    values = new Float64Array(Math.max(1000, trial + 1, 2 * (values?.length ?? 0)));
    const ratios = c.model.retained;
    const mine = random(stationSeed(row.event_id, row.callsign));
    const leaders = c.leaders.map(([call, score]) => ({ score, next: random(stationSeed(row.event_id, call)) }));
    for (let i = 0; i < values.length; i++) {
      const score = c.score * ratios[Math.floor(mine() * ratios.length)];
      let best = score;
      for (const leader of leaders) best = Math.max(best, leader.score * ratios[Math.floor(leader.next() * ratios.length)]);
      values[i] = best > 0 ? c.ceiling * score / best : 0;
    }
    checked.set(row, values);
  }
  return values[trial];
}

function normal(next: () => number) {
  return Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
}

const sumTop = (sorted: number[], count: number) => {
  let total = 0;
  for (let i = 0; i < count && i < sorted.length; i++) total += sorted[i];
  return total;
};

/** Highest legal total: best N events within the multi-op and outside-QA caps. */
export function bestTotal(entries: Entry[], limits: Limits): number {
  const plain: number[] = [], multi: number[] = [], away: number[] = [], both: number[] = [];
  for (const e of entries) (e.multi ? (e.away ? both : multi) : e.away ? away : plain).push(e.points);
  const down = (a: number, b: number) => b - a;
  if (both.length + multi.length <= limits.multi && both.length + away.length <= limits.away) {
    return sumTop(entries.map((e) => e.points).sort(down), limits.best);
  }
  for (const group of [plain, multi, away, both]) group.sort(down);
  let best = 0;
  for (let b = 0; b <= Math.min(both.length, limits.multi, limits.away, limits.best); b++) {
    for (let m = 0; m <= Math.min(multi.length, limits.multi - b, limits.best - b); m++) {
      for (let a = 0; a <= Math.min(away.length, limits.away - b, limits.best - b - m); a++) {
        best = Math.max(best, sumTop(both, b) + sumTop(multi, m) + sumTop(away, a) + sumTop(plain, limits.best - b - m - a));
      }
    }
  }
  return best;
}

/** Events that already happened: scores are in, or a week has passed. */
export function finishedEvents(events: SimEvent[], field: Contender[], now: Date): Set<string> {
  const scored = new Set(field.flatMap((c) => c.live.map((r) => r.event_id)));
  return new Set(events.filter((e) => scored.has(e.id) || +new Date(e.date) + 7 * 864e5 < +now).map((e) => e.id));
}

/** Chance of entering a contest, from how often they did before. `effort` > 1 means a harder push. */
export function entryChance(past: PastResult[], family: string, editions: Record<string, number[]>, effort: number) {
  const held = Object.values(editions).reduce((sum, years) => sum + years.length, 0);
  const usual = past.length / Math.max(1, held);
  const entered = past.filter((r) => r.family === family).length;
  const chance = (entered + usual) / ((editions[family]?.length ?? 0) + 1);
  return 1 - (1 - clamp(chance, 0, 0.98)) ** effort;
}

export type FieldRun = {
  trials: number;
  /** Total you must beat in each trial to take a place. */
  line: Float64Array;
  /** Per rival: total in each trial, and in how many trials they hold a place without you. */
  rivals: { contender: Contender; totals: Float64Array; places: number; median: number }[];
  /** One full season, event by event, for the race view. */
  sample: (Entry | null)[][];
};

/**
 * What makes a rival's whole cycle differ from their record: some stop, some get busier or keener, some
 * improve. Tuned on the 2015-2020 cycles and checked on 2021-2026.
 */
export type Dynamics = { quit: number; keen: number; form: number; push: number; tide: number; steady: number };
export const RIVALS: Dynamics = { quit: 0.35, keen: 1.3, form: 0.6, push: 1.3, tide: 0.1, steady: 0.5 };

type FieldInput = {
  dynamics?: Dynamics; checkingOffset?: number;
  forecast: Forecast; events: SimEvent[]; benchmarks: Benchmarks; finished: Set<string>;
  effort: number; trials: number; seed: number;
};

export function simulateField({ forecast, events, benchmarks, finished, effort, trials, seed, checkingOffset = 0, dynamics = RIVALS }: FieldInput): FieldRun {
  const { limits, slots } = forecast;
  const field = forecast.field.filter((c) => c.call !== forecast.call);
  const next = random(seed);
  const shared = random(seed ^ 0x2c1b3c6d);
  const tide = Float64Array.from({ length: trials }, () => dynamics.tide * normal(shared));
  const totals = field.map(() => new Float64Array(trials));
  const sample: (Entry | null)[][] = field.map(() => []);

  field.forEach((rival, index) => {

    const live = new Map(rival.live.map((r, i) => [r.event_id, i]));
    // Recent years count double.
    const newest = Math.max(...rival.history.map((r) => r.year));
    const values = Object.fromEntries(Object.keys(forecast.editions).map((f) => [f, areaValue(benchmarks, rival.home_qa, f)]));
    const weighted = rival.history.flatMap((r) => (r.year >= newest - 1 ? [r, r] : [r]));
    const ahead = events.filter((e) => !finished.has(e.id)).map((event) => {
      const family = familyOf(event.id);
      return {
        id: event.id,
        chance: rival.history.length ? entryChance(rival.history, family, forecast.editions, effort * dynamics.push) : 0,
        same: weighted.filter((r) => r.family === family),
        value: values[family] ?? 1000,
      };
    });
    // Someone who enters nearly everything rarely stops, and their form is well known.
    const held = Object.values(forecast.editions).reduce((sum, years) => sum + years.length, 0);
    const loose = (1 - Math.min(0.95, rival.history.length / Math.max(1, held))) ** dynamics.steady;
    for (let t = 0; t < trials; t++) {
      const entries = rival.live.map((row) => ({
        points: checkedPoints(row, t + checkingOffset), multi: row.multi, away: row.away,
      }));
      const drawn = new Map<string, Entry>();
      const mood = Math.exp(3 * tide[t] + dynamics.keen * loose * normal(shared)) * (shared() < dynamics.quit * loose ? 0.15 : 1);
      const form = Math.exp(tide[t] + dynamics.form * loose * normal(shared));
      for (const event of ahead) {
        if (next() >= 1 - (1 - event.chance) ** mood) continue;
        const pool = event.same.length ? event.same : weighted;
        const past = pool[Math.floor(next() * pool.length)];
        // A result from another contest carries over as the same share of this one's value.
        const scale = event.same.length ? 1 : event.value / (values[past.family] ?? 1000);
        const points = clamp(past.points * scale * form * (1 + 0.08 * normal(next)), 0, event.value * weightOf(past.tier));
        const entry = { points, multi: past.multi, away: past.away };
        entries.push(entry);
        if (t === 0) drawn.set(event.id, entry);
      }
      totals[index][t] = bestTotal(entries, limits);
      if (t === 0) sample[index] = events.map((e) => live.has(e.id) ? entries[live.get(e.id)!] : drawn.get(e.id) ?? null);
    }
  });

  const me = forecast.field.find((c) => c.call === forecast.call);
  const line = new Float64Array(trials);
  const places = new Array<number>(field.length).fill(0);
  const order = field.map((_, i) => i);
  for (let t = 0; t < trials; t++) {
    order.sort((a, b) => totals[b][t] - totals[a][t]);
    const used = new Map<string, number>();
    let filled = 0;
    let bar = 0;
    for (const i of order) {
      if (filled >= slots || totals[i][t] <= 0) break;
      const country = field[i].dxcc;
      const already = country ? used.get(country) ?? 0 : 0;
      if (country && already >= limits.dxcc) continue;
      if (country) used.set(country, already + 1);
      filled++;
      places[i]++;
      if (filled === slots) bar = Math.max(bar, totals[i][t]);
      if (country && country === me?.dxcc && already + 1 === limits.dxcc) bar = Math.max(bar, totals[i][t]);
    }
    line[t] = bar;
  }
  const rivals = field.map((contender, i) => ({
    contender, totals: totals[i], places: places[i], median: quantile(totals[i], 0.5),
  }));
  return { trials, line, rivals, sample };
}

/** Contest value for an area, whichever Sub-Area it is listed under. */
export function areaValue(benchmarks: Benchmarks, area: string, family: string): number {
  const exact = benchmarks.values[area] ?? benchmarks.values[Object.keys(benchmarks.values).find((k) => k.startsWith(`${area}/`)) ?? ""];
  return exact?.[family] ?? 1000;
}

const weightOf = (tier: string) => (CATEGORIES[tier as Category] ?? CATEGORIES.SO_HP).weight;

export type Season = {
  totals: Float64Array;
  /** Share of simulated seasons in which you take a place. */
  odds: number;
  /** Running total after each event: 10th, 50th and 90th percentiles. */
  path: { low: number; mid: number; high: number }[];
  sample: (Entry | null)[];
};

type PlanInput = {
  checkingOffset?: number;
  me: Contender | undefined; events: SimEvent[]; plan: Plan; homeArea: string; benchmarks: Benchmarks;
  limits: Limits; finished: Set<string>; line: Float64Array; spread: number; seed: number; withPath?: boolean;
  /** How unsure we are of your strength overall (log scale). A wrong guess is wrong in every contest. */
  doubt?: number;
  /** The same for how much of your score you keep on low power. */
  lowDoubt?: number;
  /** Share of your record made on low power. That part already shows what you keep. */
  lowRecord?: number;
};

export function plannedPoints(entry: PlanEntry, eventId: string, benchmarks: Benchmarks, percent = entry.percent): number {
  return areaValue(benchmarks, entry.area, familyOf(eventId)) * CATEGORIES[entry.category].weight * clamp(percent, 0, 100) / 100;
}

/** Play your plan against the line. The same seed gives the same luck, so plans compare fairly. */
export function simulatePlan(input: PlanInput): Season {
  const { me, events, plan, homeArea, benchmarks, limits, finished, line, spread, seed, withPath, doubt = 0, lowDoubt = 0, lowRecord = 0 } = input;
  const trials = line.length;
  const live = new Map((me?.live ?? []).map((r) => [r.event_id, r]));
  const area = homeArea.split("/")[0];
  const steps = events.map((event) => {
    const entry = plan[event.id];
    const actual = live.get(event.id);
    const planned = !actual && !finished.has(event.id) && entry?.on;
    return {
      actual,
      planned,
      top: planned ? plannedPoints(entry, event.id, benchmarks, 100) : 0,
      percent: entry?.percent ?? 0,
      edge: entry?.edge,
      low: Boolean(entry?.category.endsWith("LP")),
      multi: planned ? CATEGORIES[entry.category].multi : false,
      away: planned ? entry.area.split("/")[0] !== area : false,
    };
  });
  const totals = new Float64Array(trials);
  const running = events.map(() => new Float64Array(withPath ? trials : 0));
  let sample: (Entry | null)[] = [];
  let wins = 0;
  const next = random(seed);
  const form = random(seed ^ 0x5f3759df);
  for (let t = 0; t < trials; t++) {
    const entries: Entry[] = [];
    const shift = doubt * normal(form);
    const lowShift = lowDoubt * normal(form);
    const drawn = steps.map((step) => {
      const luck = normal(next); // Always drawn, so switching one event leaves the others' luck alone.
      if (step.actual) return { ...step.actual, points: checkedPoints(step.actual, t + (input.checkingOffset ?? 0)) };
      if (!step.planned) return null;
      const share = step.edge ? Math.min(1, Math.exp(step.edge.mean + shift + lowShift * ((step.low ? 1 : 0) - lowRecord) + step.edge.sd * luck)) : clamp(step.percent + luck * spread, 0, 100) / 100;
      return { points: step.top * share, multi: step.multi, away: step.away };
    });
    drawn.forEach((entry, i) => {
      if (entry) entries.push(entry);
      if (withPath) running[i][t] = entry || !i ? bestTotal(entries, limits) : running[i - 1][t];
    });
    totals[t] = withPath && events.length ? running[events.length - 1][t] : bestTotal(entries, limits);
    if (totals[t] > line[t]) wins++;
    if (t === 0) sample = drawn;
  }
  return {
    totals, sample, odds: trials ? wins / trials : 0,
    path: withPath ? running.map((r) => ({ low: quantile(r, 0.1), mid: quantile(r, 0.5), high: quantile(r, 0.9) })) : [],
  };
}

/** How much each remaining event moves your odds and average total: entering it if it is off, skipping it if it is on. */
export function eventLevers(input: PlanInput): Record<string, { odds: number; points: number }> {
  const run = (plan: Plan) => {
    const { odds, totals } = simulatePlan({ ...input, withPath: false, plan });
    return { odds, points: totals.reduce((sum, t) => sum + t, 0) / Math.max(1, totals.length) };
  };
  const base = run(input.plan);
  const levers: Record<string, { odds: number; points: number }> = {};
  for (const event of input.events) {
    const entry = input.plan[event.id];
    if (!entry || input.finished.has(event.id)) continue;
    const other = run({ ...input.plan, [event.id]: { ...entry, on: !entry.on } });
    const sign = entry.on ? 1 : -1;
    levers[event.id] = { odds: sign * (base.odds - other.odds), points: sign * (base.points - other.points) };
  }
  return levers;
}

/** Average % of the top score needed in every planned event to reach the target odds, or null. */
export function requiredPercent(input: PlanInput, target: number): number | null {
  const oddsAt = (percent: number) => simulatePlan({
    ...input, withPath: false,
    plan: Object.fromEntries(Object.entries(input.plan).map(([id, e]) => [id, { ...e, percent, edge: undefined }])),
  }).odds;
  if (oddsAt(100) < target) return null;
  let low = 0, high = 100;
  while (high - low > 1) {
    const mid = Math.floor((low + high) / 2);
    if (oddsAt(mid) >= target) high = mid;
    else low = mid;
  }
  return high;
}

export function quantile(values: ArrayLike<number>, q: number): number {
  if (!values.length) return 0;
  const sorted = Float64Array.from(values).sort();
  return sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
}

/** Typical share of the top score in a contest, falling back to all contests, then to live scores. */
export function usualPercent(me: Contender | undefined, family: string, benchmarks: Benchmarks): number | null {
  if (!me) return null;
  const mean = (list: number[]) => (list.length ? Math.round(clamp(list.reduce((a, b) => a + b, 0) / list.length * 100, 1, 100)) : null);
  const past = me.history;
  const live = me.live.map((r) => r.points / areaValue(benchmarks, me.home_qa, familyOf(r.event_id)));
  return mean(past.filter((r) => r.family === family).map((r) => r.share)) ?? mean([...past.map((r) => r.share), ...live]);
}

/** Running legal totals event by event, for the race view. */
export function cumulative(entries: (Entry | null)[], limits: Limits): number[] {
  const so: Entry[] = [];
  return entries.map((entry) => {
    if (entry) so.push(entry);
    return bestTotal(so, limits);
  });
}

/** What really happened over the latest season of official results. */
export function pastSeason(contender: Contender, season: Forecast["season"]): (Entry | null)[] {
  return season.map(({ family, year }) => contender.history.find((r) => r.family === family && r.year === year) ?? null);
}
