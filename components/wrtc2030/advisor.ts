// Chooses contests and categories: forecasts each winning score, then finds where this operator earns most.
import {
  areaValue, CATEGORIES, clamp, familyOf, simulatePlan,
  type Benchmarks, type Category, type Contender, type Edge, type Limits, type Plan, type PlanEntry, type SimEvent,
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
    /** Low-power score as a share of high power, and how much that varies between operators (log scale). */
    power: Record<Region, { cw: number; ssb: number; mixed: number }>;
    power_spread: number;
    strength: { bins: number[]; coef: number[][]; sd: number[]; mode: { gain: number; prior: number } };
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

export type Strength = { overall: number; sd: number; cw: number; ssb: number; results: number; lowRecord: number };

/**
 * Expected strength over the coming cycle: high-power score as a share of the area's best. A regression on
 * 30,867 past two-year cycles turns a record like this one into what such operators went on to do.
 */
export function strength(me: Contender | undefined, outlook: Outlook): Strength {
  const { model } = outlook;
  const log = (share: number) => clamp(Math.log(share), -7, 0.3);
  // The regression saw team results without an upper cap.
  const teamLog = (share: number) => Math.max(Math.log(share), -7);
  const newest = Math.max(0, ...Object.values(outlook.tops).flatMap((f) => Object.values(f).flatMap((years) => Object.keys(years).map(Number))));
  const solo: { value: number; recent: boolean; mode: string; low: boolean }[] = [];
  const team: number[] = [];
  const power = (low: boolean, which: "cw" | "ssb" | "mixed") => low ? model.power[region(me!.home_qa)][which] : 1;
  for (const r of me?.history ?? []) {
    if (!r.solo_best) continue;
    const which = mode(r.family);
    if (r.multi) team.push(teamLog(r.raw / r.solo_best));
    else solo.push({ value: log(r.raw / r.solo_best / power(isLow(r.tier), which)), recent: r.year > newest - 2, mode: which, low: isLow(r.tier) });
  }
  for (const r of me?.live ?? []) {
    if (!r.raw || !r.solo_best) continue;
    const which = mode(familyOf(r.event_id));
    if (r.multi) team.push(teamLog(r.raw / r.solo_best));
    else solo.push({ value: log(r.raw / r.solo_best / power(Boolean(r.low), which)), recent: true, mode: which, low: Boolean(r.low) });
  }
  const mean = (list: number[]) => list.reduce((a, b) => a + b, 0) / list.length;
  const upper = (list: number[]) => mean([...list].sort((a, b) => b - a).slice(0, Math.max(1, Math.ceil(list.length * 2 / 3))));
  const values = solo.map((x) => x.value);
  const recent = solo.filter((x) => x.recent).map((x) => x.value);
  const top = values.length ? upper(values) : 0;
  const features = [1, top, recent.length ? upper(recent) : top, values.length ? Math.max(...values) : 0, team.length ? Math.max(...team) : 0,
    team.length ? 1 : 0, Math.log1p(team.length), Math.log1p(values.length), Math.log1p(recent.length)];
  const row = model.strength.bins.findIndex((most) => values.length <= most);
  const overall = clamp(features.reduce((sum, x, i) => sum + x * model.strength.coef[row][i], 0), -6, 0.1);
  const offset = (which: string) => {
    const own = solo.filter((x) => x.mode === which).map((x) => x.value);
    const { gain, prior } = model.strength.mode;
    return own.length ? gain * own.length / (own.length + prior) * (mean(own) - mean(values)) : 0;
  };
  // Proven front-runners are more predictable, but only a long record proves it.
  const steady = values.length > 10 && overall > Math.log(0.5) ? 0.35 : Infinity;
  return {
    overall: Math.exp(overall), sd: Math.min(model.strength.sd[row], steady), results: values.length,
    lowRecord: solo.length ? solo.filter((x) => x.low).length / solo.length : 0,
    cw: Math.exp(offset("cw")), ssb: Math.exp(offset("ssb")),
  };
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

/** Low-power score as a share of high power. Within one operator it barely changes with solar flux. */
export const powerFactor = (outlook: Outlook, area: string, event: Pick<SimEvent, "id">): number =>
  outlook.model.power[region(area)][mode(familyOf(event.id))];

/** Every solo category in one contest, best first. */
export function soloOptions(input: Input, event: SimEvent): Option[] {
  const { outlook, settings, call, me } = input;
  const family = familyOf(event.id);
  const best = forecastTop(outlook, settings.area, event, "SOA_HP", call);
  if (!best) return [];
  const own = strength(me, outlook);
  const which = mode(family);
  const skill = clamp((settings.strength === null ? own.overall : settings.strength / 100) * (which === "mixed" ? 1 : own[which]), 0.002, 1.3);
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

/** What someone changed by hand in one contest. Everything else keeps following the advice. */
export type Edit = Partial<Omit<PlanEntry, "edge">>;

const optionFor = (advice: Advice[], id: string, category: Category) =>
  advice.find((a) => a.event.id === id)?.options.find((o) => o.category === category);

/** Adds a change to the earlier ones. `now` is the entry on screen. */
export function editEntry(advice: Advice[], home: string, id: string, now: PlanEntry, before: Edit | undefined, patch: Edit): Edit {
  const next = { ...before, ...patch };
  // A percentage is a share of one category's top score.
  if (patch.percent !== undefined) return { ...next, category: now.category };
  if (patch.category === undefined && patch.area === undefined) return next;
  // Places and teams outside the forecast keep the percentage by hand.
  const forecast = (patch.area ?? now.area) === home && optionFor(advice, id, patch.category ?? now.category);
  return { ...next, percent: forecast ? undefined : now.percent };
}

export function applyEdits(advised: Plan, advice: Advice[], edits: Record<string, Edit>): Plan {
  return Object.fromEntries(Object.entries(advised).map(([id, entry]) => {
    const { percent, ...edit } = edits[id] ?? {};
    const next = { ...entry, ...edit };
    if (percent !== undefined) return [id, { ...next, percent, edge: undefined }];
    if (next.category === entry.category) return [id, next];
    const option = optionFor(advice, id, next.category);
    return [id, { ...next, percent: option?.percent ?? entry.percent, edge: option?.edge }];
  }));
}

export type Confidence = { percent: number; low: number; high: number };

/** Middle of each fifth of a bell curve. */
const FIFTHS = [-1.28, -0.52, 0, 0.52, 1.28];

/**
 * How far the odds hold up given what we cannot know yet: your strength, and how much you keep on low power.
 * Both vary by measured amounts. Confidence is 100% minus the width of the middle 80% of the answers.
 */
export function confidence(input: Parameters<typeof simulatePlan>[0], trials = 500): Confidence {
  const { plan, doubt = 0, lowDoubt = 0, lowRecord = 0 } = input;
  const line = input.line.subarray(0, trials);
  const odds: [number, number][] = [];
  for (const a of doubt ? FIFTHS : [0]) for (const b of lowDoubt ? FIFTHS : [0]) {
    const shifted = Object.fromEntries(Object.entries(plan).map(([id, entry]) => {
      const shift = a * doubt + b * lowDoubt * ((isLow(entry.category) ? 1 : 0) - lowRecord);
      return [id, entry.edge
        ? { ...entry, edge: { ...entry.edge, mean: entry.edge.mean + shift } }
        : { ...entry, percent: clamp(entry.percent * Math.exp(shift), 0, 100) }];
    }));
    odds.push([simulatePlan({ ...input, plan: shifted, line, doubt: 0, lowDoubt: 0, withPath: false }).odds, 1]);
  }
  const low = weightedQuantile(odds, 0.1), high = weightedQuantile(odds, 0.9);
  return { low, high, percent: Math.round(clamp(1 - (high - low), 0.05, 0.95) * 100) };
}

/** The strength that gives an even chance, or null if even 110% does not. */
export function strengthNeeded(input: Input, simulate: (plan: Plan) => number): number | null {
  const oddsAt = (percent: number) => simulate(advise({ ...input, settings: { ...input.settings, strength: percent } }).plan);
  if (oddsAt(110) < 0.5) return null;
  let low = 1, high = 110;
  while (high - low > 1) {
    const mid = Math.floor((low + high) / 2);
    if (oddsAt(mid) >= 0.5) high = mid;
    else low = mid;
  }
  return high;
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
