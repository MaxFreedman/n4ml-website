// Chooses contests and categories: forecasts each winning score, then finds where this operator earns most.
import {
  areaValue, CATEGORIES, clamp, familyOf, simulatePlan,
  type Benchmarks, type Category, type Contender, type Edge, type Limits, type Plan, type SimEvent,
} from "./simEngine.ts";

type Region = "NA" | "EU" | "DX";
type Top = [raw: number, callsign: string, operators: string];
type Edition = { max: Record<string, number>; best: Record<string, Top[]> };
export type Outlook = {
  qa: string;
  tops: Record<string, Record<string, Record<string, Edition>>>;
  model: {
    solar: Record<string, Record<Region, { HP: number; LP: number }>>;
    typical: Record<string, Record<Region, Record<string, number>>>;
    error: Record<Region, Record<string, number>>;
    power: { cw: number; ssb: number; mixed: number };
  };
  solar: [month: string, flux: number, predicted: number][];
};
export type Settings = { contests: number; lowPowerOnly: boolean; multi: boolean; strength: number | null; area: string };
export type Rival = { call: string; enters: number; beat: number };
export type Option = { category: Category; points: number; percent: number; win: number; raw: number; edge: Edge };
export type Advice = Option & { event: SimEvent; options: Option[]; top: number; low: number; high: number; rivals: Rival[]; reason: string };

export const SOLO: Category[] = ["SO_HP", "SOA_HP", "SO_LP", "SOA_LP"];
/** Tiers from lowest to highest: a score also sets the mark for every tier after it (Table 5). */
const ORDER = ["SO_LP", "SOA_LP", "SO_HP", "SOA_HP"];
/** Flux during the years the low-power ratio was measured. */
const USUAL_FLUX = 145;
const PERSONAL_SPREAD = 0.25;

const region = (area: string): Region => (area.startsWith("NA") ? "NA" : area.startsWith("EU") ? "EU" : "DX");
const isLow = (tier: string) => tier.endsWith("LP");
const mode = (family: string) => (family.endsWith("-cw") ? "cw" : family.endsWith("-ssb") ? "ssb" : "mixed");
const monthOf = (date: string) => date.slice(0, 7);
const has = (operators: string, call: string) => operators.split(" ").includes(call);

/** Normal cumulative distribution (Abramowitz and Stegun 26.2.17). */
export function phi(z: number): number {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const tail = Math.exp(-z * z / 2) * 0.3989423 * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z > 0 ? 1 - tail : tail;
}

/** Average of min(1, e^x) for a normal x: the share of the top score earned, on average. */
export function expectedShare({ mean, sd }: Edge): number {
  return phi(mean / sd) + Math.exp(mean + sd * sd / 2) * phi((-mean - sd * sd) / sd);
}

/** Solar flux for a month. NOAA's forecast is nudged towards how it has been running lately. */
export function fluxAt(solar: Outlook["solar"], month: string): number {
  const at = solar.findIndex(([m]) => m === month);
  const first = solar.findIndex(([, , predicted]) => predicted);
  const index = at < 0 ? solar.length - 1 : at;
  const [, flux, predicted] = solar[index];
  if (!predicted || first < 3) return flux;
  const recent = solar.slice(first - 3, first).reduce((sum, [, f]) => sum + f, 0) / 3;
  return flux * (recent / solar[first][1]) ** Math.exp(-(index - first) / 9);
}

/** The best score in a tier or any lower one, leaving out the operator being advised. */
function mark(edition: Edition, tier: string, me: string): number {
  const known = edition.max[tier] ?? 0;
  const counted = ORDER.slice(0, ORDER.indexOf(tier) + 1).flatMap((t) => edition.best[t] ?? []);
  if (!counted.some(([raw, , ops]) => raw === known && has(ops, me))) return known;
  return Math.max(0, ...counted.filter(([, , ops]) => !has(ops, me)).map(([raw]) => raw));
}

export function forecastTop(outlook: Outlook, area: string, event: Pick<SimEvent, "id" | "date">, tier: string, me = ""): { mean: number; sd: number } | null {
  const family = familyOf(event.id);
  const { solar, typical, error } = outlook.model;
  const where = region(area);
  const flux = fluxAt(outlook.solar, monthOf(event.date));
  const average = (t: string) => {
    let sum = 0, weight = 0;
    for (const [year, edition] of Object.entries(outlook.tops[area]?.[family] ?? {})) {
      const raw = mark(edition, t, me);
      if (!raw) continue;
      const then = fluxAt(outlook.solar, `${year}${event.date.slice(4, 7)}`);
      const w = 0.8 ** (Number(event.date.slice(0, 4)) - Number(year));
      sum += w * (Math.log(raw) + solar[family][where][isLow(t) ? "LP" : "HP"] * Math.log(flux / then));
      weight += w;
    }
    return weight ? sum / weight : null;
  };
  const best = average("SOA_HP");
  if (best === null) return null;
  const sd = error[where][tier];
  if (tier === "SOA_HP") return { mean: best, sd };
  // A few years of one category is thin evidence, so lean partly on the usual gap for the region.
  const usual = best + Math.log(typical[family]?.[where]?.[tier] ?? (isLow(tier) ? 0.35 : 0.9));
  const own = average(tier);
  return { mean: Math.min(best, own === null ? usual : 0.7 * own + 0.3 * usual), sd };
}

function weightedQuantile(items: [value: number, weight: number][], q: number): number {
  const sorted = [...items].sort((a, b) => a[0] - b[0]);
  const total = sorted.reduce((sum, [, w]) => sum + w, 0);
  let passed = 0;
  for (const [value, weight] of sorted) if ((passed += weight) >= q * total) return value;
  return sorted[sorted.length - 1][0];
}

/** Strength in a full effort: high-power score as a share of the area's best. Few results lean on 50%. */
export function strength(me: Contender | undefined, family: string, outlook: Outlook, benchmarks: Benchmarks): number {
  const items: [number, number][] = [[0.5, 2]];
  const relevance = (other: string) => (other === family ? 3 : mode(other) === mode(family) ? 1.5 : 0.75);
  for (const r of me?.history ?? []) {
    if (r.multi || !r.solo_best) continue;
    const power = isLow(r.tier) ? outlook.model.power[mode(r.family)] : 1;
    items.push([clamp(r.raw / power / r.solo_best, 0.01, 1), relevance(r.family)]);
  }
  for (const r of me?.live ?? []) {
    if (!r.multi && !r.away) items.push([clamp(r.points / areaValue(benchmarks, me!.home_qa, familyOf(r.event_id)), 0.01, 1), relevance(familyOf(r.event_id))]);
  }
  return weightedQuantile(items, 0.7);
}

/** Overall strength on one dial, for the slider. */
export function overallStrength(me: Contender | undefined, families: string[], outlook: Outlook, benchmarks: Benchmarks): number {
  const logs = families.map((f) => Math.log(strength(me, f, outlook, benchmarks)));
  return Math.exp(logs.reduce((a, b) => a + b, 0) / Math.max(1, logs.length));
}

export function multiStrength(me: Contender | undefined): { category: Category; share: number } | null {
  const past = (me?.history ?? []).filter((r) => r.multi && r.tier in CATEGORIES);
  if (!past.length) return null;
  const worth = (r: { share: number; tier: string }) => r.share * CATEGORIES[r.tier as Category].weight;
  const usual = past.sort((a, b) => worth(a) - worth(b))[Math.floor(past.length * 0.6)];
  return { category: usual.tier as Category, share: usual.share };
}

type Input = {
  me: Contender | undefined; call: string; events: SimEvent[]; finished: Set<string>;
  outlook: Outlook; benchmarks: Benchmarks; limits: Limits; settings: Settings;
};

function option(input: Input, event: SimEvent, category: Category, edge: Edge, raw: number): Option {
  const share = expectedShare(edge);
  const { weight } = CATEGORIES[category];
  return {
    category, edge, raw, percent: Math.round(share * 100), win: phi(edge.mean / edge.sd),
    points: areaValue(input.benchmarks, input.settings.area, familyOf(event.id)) * weight * share,
  };
}

/** Low-power score as a share of high power. It shrinks as the sun fades. */
export function powerFactor(outlook: Outlook, area: string, event: Pick<SimEvent, "id" | "date">): number {
  const family = familyOf(event.id);
  const slope = outlook.model.solar[family][region(area)];
  const flux = fluxAt(outlook.solar, monthOf(event.date));
  return clamp(outlook.model.power[mode(family)] * (flux / USUAL_FLUX) ** (slope.LP - slope.HP), 0.15, 1);
}

/** Every solo category in one contest, best first. */
export function soloOptions(input: Input, event: SimEvent): Option[] {
  const { outlook, settings, call, me, benchmarks } = input;
  const family = familyOf(event.id);
  const best = forecastTop(outlook, settings.area, event, "SOA_HP", call);
  if (!best) return [];
  const overall = overallStrength(me, Object.keys(benchmarks.values[settings.area] ?? { [family]: 0 }), outlook, benchmarks);
  const own = strength(me, family, outlook, benchmarks);
  const skill = clamp(settings.strength === null ? own : own / overall * settings.strength / 100, 0.01, 1.3);
  const editions = Object.values(outlook.tops[settings.area]?.[family] ?? {});
  return SOLO.flatMap((category) => {
    // Some sponsors have no assisted category; everyone is compared together there.
    if (category.startsWith("SOA") && !editions.some((e) => e.best[category])) return [];
    const top = forecastTop(outlook, settings.area, event, category, call)!;
    const raw = Math.log(skill) + best.mean + (isLow(category) ? Math.log(powerFactor(outlook, settings.area, event)) : 0);
    return [option(input, event, category, { mean: raw - top.mean, sd: Math.hypot(top.sd, PERSONAL_SPREAD) }, Math.exp(raw))];
  }).sort((a, b) => b.points - a.points);
}

/**
 * Unassisted is measured against the same mark as assisted or an easier one, so it is never worse.
 * Low power has to win clearly: in backtests, small forecast gains from it did not hold up.
 */
export function choose(options: Option[], lowPowerOnly: boolean): Option {
  const high = options.find((o) => o.category === "SO_HP")!;
  const low = options.find((o) => o.category === "SO_LP")!;
  return lowPowerOnly || low.points >= high.points + 40 ? low : high;
}

/** Who has led this category here lately, how often they enter it, and your chance against each. */
export function rivalsFor(input: Input, event: SimEvent, pick: Option): Rival[] {
  const { outlook, settings, call } = input;
  const family = familyOf(event.id);
  const editions = Object.entries(outlook.tops[settings.area]?.[family] ?? {});
  const flux = fluxAt(outlook.solar, monthOf(event.date));
  const slope = outlook.model.solar[family][region(settings.area)][isLow(pick.category) ? "LP" : "HP"];
  const seen = new Map<string, number[]>();
  for (const [year, edition] of editions) {
    for (const [raw, callsign, ops] of edition.best[pick.category] ?? []) {
      const name = ops.includes(" ") ? callsign : ops;
      if (has(ops, call)) continue;
      const then = fluxAt(outlook.solar, `${year}${event.date.slice(4, 7)}`);
      seen.set(name, [...seen.get(name) ?? [], Math.log(raw) + slope * Math.log(flux / then)]);
    }
  }
  return [...seen].map(([name, logs]) => {
    const mean = logs.reduce((a, b) => a + b, 0) / logs.length;
    return { call: name, enters: (logs.length + 0.25) / (editions.length + 1), beat: phi((Math.log(pick.raw) - mean) / 0.45), mean };
  }).sort((a, b) => b.enters * (1 - b.beat) - a.enters * (1 - a.beat) || b.mean - a.mean)
    .slice(0, 3).map(({ call: name, enters, beat }) => ({ call: name, enters, beat }));
}

function explain(input: Input, event: SimEvent, pick: Option, options: Option[]): string {
  const { outlook, settings, call } = input;
  const label = areaName(settings.area);
  const gain = (tier: string) => {
    const other = options.find((o) => o.category === `SO_${tier}`);
    return other ? Math.round(pick.points - other.points) : 0;
  };
  if (CATEGORIES[pick.category].multi) {
    return `A team like your past ones should earn about ${Math.round(pick.points - choose(options, settings.lowPowerOnly).points)} more points than going alone.`;
  }
  const high = forecastTop(outlook, settings.area, event, "SO_HP", call)!;
  if (isLow(pick.category)) {
    const low = forecastTop(outlook, settings.area, event, pick.category, call)!;
    const rate = Math.round(Math.exp(low.mean - high.mean) * 100);
    const you = Math.round(powerFactor(outlook, settings.area, event) * 100);
    if (settings.lowPowerOnly) return `The low-power mark in ${label} should be about ${rate}% of the high-power one.`;
    return `Low power is open in ${label}: its winner makes about ${rate}% of the high-power score, but you should keep about ${you}% of yours. Worth ${gain("HP")} more points.`;
  }
  const all = forecastTop(outlook, settings.area, event, "SOA_HP", call)!;
  const easier = Math.round((1 - Math.exp(high.mean - all.mean)) * 100);
  const power = gain("LP") >= 10 ? `High power is worth about ${gain("LP")} more points than low.` : "High and low power are about even here.";
  return easier >= 8 ? `${power} Skip assistance: the mark is about ${easier}% lower without it.` : power;
}

export const areaName = (area: string) => {
  const [qa, sub] = area.split("/");
  return !sub ? qa : /^W\d$/.test(sub) ? sub : `${qa} ${sub.toLowerCase()}`;
};

/** The best category for every remaining contest, and the contests worth entering. */
export function advise(input: Input): { advice: Advice[]; plan: Plan } {
  const { me, events, finished, limits, settings } = input;
  const team = settings.multi ? multiStrength(me) ?? { category: "MS" as Category, share: 0.75 } : null;
  const rows = events.filter((e) => !finished.has(e.id)).flatMap((event) => {
    const options = soloOptions(input, event);
    if (!options.length) return [];
    const multi = team && option(input, event, team.category, { mean: Math.log(clamp(team.share, 0.05, 1)), sd: 0.35 }, 0);
    return [{ event, options, multi, pick: choose(options, settings.lowPowerOnly) }];
  });
  // Spend the few multi-op places where a team helps most.
  const used = (me?.live ?? []).filter((r) => r.multi).length;
  rows.filter((r) => r.multi && r.multi.points > r.pick.points + 25)
    .sort((a, b) => (b.multi!.points - b.pick.points) - (a.multi!.points - a.pick.points))
    .slice(0, Math.max(0, limits.multi - used)).forEach((r) => { r.pick = r.multi!; });
  const chosen = new Set([...rows].sort((a, b) => b.pick.points - a.pick.points)
    .slice(0, Math.max(0, settings.contests - (me?.live.length ?? 0))).map((r) => r.event.id));
  const advice = rows.map(({ event, options, pick }) => {
    const top = forecastTop(input.outlook, settings.area, event, SOLO.includes(pick.category) ? pick.category : "SOA_HP", input.call)!;
    return {
      ...pick, event, options, top: Math.exp(top.mean), low: Math.exp(top.mean - top.sd), high: Math.exp(top.mean + top.sd),
      rivals: pick.raw ? rivalsFor(input, event, pick) : [], reason: explain(input, event, pick, options),
    };
  });
  const plan: Plan = Object.fromEntries(events.map((e) => [e.id, { on: false, percent: 50, category: "SO_HP" as Category, area: settings.area }]));
  for (const a of advice) {
    plan[a.event.id] = { on: chosen.has(a.event.id), percent: a.percent, category: a.category, area: settings.area, edge: a.edge };
  }
  return { advice, plan };
}

export type Confidence = { percent: number; low: number; high: number };

/**
 * How far the odds hold up when the model's guesses are wrong. Replays the plan with your strength, the
 * low-power penalty and rivals' activity each off by a plausible amount. Confidence is 100% minus the
 * width of the range that covers the middle 80% of those answers.
 */
export function confidence(input: Omit<Parameters<typeof simulatePlan>[0], "line">, lines: [line: Float64Array, weight: number][]): Confidence {
  const odds: [number, number][] = [];
  const steps: [number, number][] = [[-1, 0.25], [0, 0.5], [1, 0.25]];
  for (const [strengthStep, w1] of steps) for (const [powerStep, w2] of steps) {
    const plan = Object.fromEntries(Object.entries(input.plan).map(([id, entry]) => {
      const shift = strengthStep * (input.doubt ?? 0) * 1.2 + (isLow(entry.category) ? powerStep * 0.25 : 0);
      return [id, entry.edge
        ? { ...entry, edge: { ...entry.edge, mean: entry.edge.mean + shift } }
        : { ...entry, percent: clamp(entry.percent * Math.exp(shift), 0, 100) }];
    }));
    for (const [line, w3] of lines) odds.push([simulatePlan({ ...input, plan, line, doubt: 0, withPath: false }).odds, w1 * w2 * w3]);
  }
  const low = weightedQuantile(odds, 0.1), high = weightedQuantile(odds, 0.9);
  return { low, high, percent: Math.round(clamp(1 - (high - low), 0.05, 0.95) * 100) };
}

/** Each category's winning score next to the best high-power one, here and in the region as a whole. */
export function categoryMap(outlook: Outlook, area: string, events: SimEvent[]) {
  const seen = new Set<string>();
  return events.filter((e) => !seen.has(familyOf(e.id)) && seen.add(familyOf(e.id))).flatMap((event) => {
    const best = forecastTop(outlook, area, event, "SOA_HP");
    if (!best) return [];
    const family = familyOf(event.id);
    const editions = Object.values(outlook.tops[area][family]);
    return [{ event, cells: ["SO_HP", "SOA_LP", "SO_LP"].map((tier) => {
      if (tier === "SOA_LP" && !editions.some((e) => e.best[tier])) return { tier, share: null, usual: null };
      return {
        tier, share: Math.exp(forecastTop(outlook, area, event, tier)!.mean - best.mean),
        usual: outlook.model.typical[family]?.[region(area)]?.[tier] ?? null,
      };
    }) }];
  });
}

/** Change in a typical winning score from the last solar peak years to one event. */
export function solarChange(outlook: Outlook, area: string, event: Pick<SimEvent, "id" | "date">, since: string) {
  const slope = outlook.model.solar[familyOf(event.id)][region(area)];
  const ratio = fluxAt(outlook.solar, monthOf(event.date)) / fluxAt(outlook.solar, since);
  return { flux: fluxAt(outlook.solar, monthOf(event.date)), high: ratio ** slope.HP - 1, low: ratio ** slope.LP - 1 };
}
