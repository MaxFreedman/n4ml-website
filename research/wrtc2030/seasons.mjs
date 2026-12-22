// Plans made on results through 2024, scored against the real top scores of 2025 and 2026.
import { Advisor, before2025, Engine, limits, load, mean, save, seeded } from "./common.mjs";

const benchmarks = load("benchmarks"), outlooks = load("outlooks"), rules = load("rules"), model = before2025();
const next = seeded(11);
const bell = () => Array.from({ length: 12 }, next).reduce((a, b) => a + b) - 6;
const points = (area, family, category) => Engine.areaValue(benchmarks, area, family) * Engine.CATEGORIES[category].weight;

const seasons = [];
for (const window of load("windows").filter((w) => w.Y === 2024 && w.line > 0)) {
  for (const [area, tops] of Object.entries(outlooks[window.qa].tops)) {
    const known = Object.fromEntries(Object.entries(tops).map(([f, years]) => [f, Object.fromEntries(Object.entries(years).filter(([y]) => y <= 2024))]));
    const outlook = { ...outlooks[window.qa], model, tops: { [area]: known } };
    for (const strength of [30, 50, 70, 90]) {
      const { plan, advice } = Advisor.advise({
        me: undefined, call: "", events: window.events, finished: new Set(), outlook, benchmarks, limits,
        settings: { contests: 14, lowPowerOnly: false, multi: false, strength, area },
      });
      const { totals } = Engine.simulatePlan({
        me: undefined, events: window.events, plan, homeArea: area, benchmarks, limits, finished: new Set(),
        line: new Float64Array(1000), spread: 10, seed: 73,
      });
      const entered = advice.filter((a) => plan[a.event.id].on).flatMap((a) => {
        const family = Engine.familyOf(a.event.id), actual = tops[family]?.[a.event.id.slice(0, 4)];
        if (!actual) return [];
        const best = Math.max(actual.max.SOA_HP ?? 0, actual.max.SO_HP ?? 0), mark = actual.max[a.category];
        const power = a.category.endsWith("LP") ? Advisor.powerFactor(outlook, area, a.event) : 1;
        return [[points(area, family, a.category), mark ? strength / 100 * power * best / mark : 1]];
      });
      // The same contest-to-contest scatter the simulator assumes.
      const actual = mean(Array.from({ length: 200 }, () => entered.map(([p, share]) => p * Math.min(1, share * Math.exp(0.25 * bell())))
        .sort((a, b) => b - a).slice(0, 10).reduce((a, b) => a + b, 0)));
      if (entered.length >= 12) seasons.push({ area, strength, forecast: Engine.quantile(totals, 0.5), actual });
    }
  }
}
for (const strength of [30, 50, 70, 90]) {
  const s = seasons.filter((x) => x.strength === strength);
  console.log(`season at ${strength}%: forecast ${mean(s.map((x) => x.forecast)).toFixed(0)}, actual ${mean(s.map((x) => x.actual)).toFixed(0)}, ${s.length} areas`);
}

const contests = [];
const events = [...new Map(rules.events.map((e) => [Engine.familyOf(e.id), e])).values()];
for (const strength of [30, 50, 75, 95]) {
  const earned = {};
  let row;
  const note = (name, value) => { (earned[name] ??= []).push(value); row[name] = value; };
  for (const base of Object.values(outlooks)) for (const area of Object.keys(base.tops)) for (const e of events) for (const year of [2025, 2026]) {
    const family = Engine.familyOf(e.id), editions = base.tops[area][family] ?? {}, actual = editions[year];
    const past = Object.fromEntries(Object.entries(editions).filter(([y]) => y < year));
    if (!actual || !Object.keys(past).length) continue;
    const event = { ...e, id: `${year}-${family}`, date: year + e.date.slice(4) };
    const outlook = { ...base, model, tops: { ...base.tops, [area]: { ...base.tops[area], [family]: past } } };
    const options = Advisor.soloOptions({
      me: undefined, call: "", events: [event], finished: new Set(), outlook, benchmarks, limits,
      settings: { contests: 1, lowPowerOnly: false, multi: false, strength, area },
    }, event);
    if (!options.length) continue;
    const earns = (category) => {
      const raw = strength / 100 * actual.max.SOA_HP * (category.endsWith("LP") ? Advisor.powerFactor(outlook, area, event) : 1);
      return points(area, family, category) * Math.min(1, raw / (actual.max[category] || raw));
    };
    contests.push(row = { area, strength });
    note("planner", earns(Advisor.choose(options, false).category));
    for (const category of ["SOA_HP", "SO_HP", "SO_LP"]) note(category, earns(category));
    note("hindsight", Math.max(...["SOA_HP", "SO_HP", "SOA_LP", "SO_LP"].map(earns)));
  }
  console.log(`points a contest at ${strength}%: ${Object.entries(earned).map(([k, v]) => `${k} ${mean(v).toFixed(0)}`).join(", ")} (${earned.planner.length} contests)`);
}
save("seasons", { seasons, contests });
