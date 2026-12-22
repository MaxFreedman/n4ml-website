// Rival odds and qualifying totals on past cycles.
//   node rivals.mjs tune   try settings on the 2015-2020 cycles (about a minute)
//   node rivals.mjs        grade the shipped settings on 2021-2026, which tuning never sees
import { availableParallelism } from "node:os";
import { isMainThread, parentPort, Worker, workerData } from "node:worker_threads";
import { Engine, limits, load, mean, save, seeded } from "./common.mjs";

const benchmarks = load("benchmarks");
const windows = load("windows").filter((w) => w.line > 0);
const STILL = { quit: 0, keen: 0, form: 0, push: 1, tide: 0, steady: 0 };

function grade(window, dynamics, trials) {
  const run = Engine.simulateField({
    forecast: { ...window, call: "", race: window.qa, limits, season: [] }, events: window.events, benchmarks,
    finished: new Set(), effort: 1, trials, seed: 7, dynamics,
  });
  const [low, mid, high] = [0.1, 0.5, 0.9].map((q) => Engine.quantile(run.line, q));
  const odds = run.rivals.map((r) => [r.places / trials, Number(window.winners.includes(r.contender.call))]);
  return {
    range: [[window.qa, window.Y, low, mid, high, window.line, window.prevline]], odds, forecasts: odds.length, cycles: 1, miss: (mid - window.line) ** 2, covered: Number(low <= window.line && window.line <= high),
    brier: odds.reduce((sum, [p, won]) => sum + (p - won) ** 2, 0),
    logLoss: odds.map(([p, won]) => [Math.min(0.995, Math.max(0.002, p)), won]).reduce((sum, [p, won]) => sum - Math.log(won ? p : 1 - p), 0),
  };
}
const add = (list) => list.reduce((a, b) => Object.fromEntries(Object.keys(a).map((k) => [k, Array.isArray(a[k]) ? [...a[k], ...b[k]] : a[k] + b[k]])));
const summary = (s) => ({
  logLoss: s.logLoss / s.forecasts, brier: s.brier / s.forecasts, miss: Math.sqrt(s.miss / s.cycles), covered: s.covered / s.cycles,
});
const text = (s) => Object.entries(s).map(([k, v]) => `${k} ${v < 10 ? v.toFixed(4) : v.toFixed(0)}`).join("  ");

/** Runs jobs on half the cores. */
const share = async (kind, jobs) => {
  const cores = Math.min(jobs.length, Math.max(1, Math.floor(availableParallelism() / 2)));
  const done = await Promise.all(Array.from({ length: cores }, (_, n) => new Promise((resolve, reject) => {
    new Worker(new URL(import.meta.url), { workerData: { kind, jobs: jobs.filter((_, i) => i % cores === n) } }).on("message", resolve).on("error", reject);
  })));
  return jobs.map((_, i) => done[i % cores][Math.floor(i / cores)]);
};
const test = windows.filter((w) => w.Y >= 2020);
const areas = [...new Set(test.map((w) => w.qa))];

if (!isMainThread && workerData.kind === "test") {
  parentPort.postMessage(workerData.jobs.map((dynamics) =>
    Object.fromEntries(areas.map((qa) => [qa, add(test.filter((w) => w.qa === qa).map((w) => grade(w, dynamics, 600)))]))));
} else if (!isMainThread) {
  const train = windows.filter((w) => w.Y <= 2018);
  parentPort.postMessage(workerData.jobs.map((dynamics) => [summary(add(train.map((w) => grade(w, dynamics, 150)))), dynamics]));
} else if (process.argv[2] === "tune") {
  const settings = [];
  for (const quit of [0.2, 0.35]) for (const keen of [0.9, 1.3]) for (const form of [0.3, 0.45, 0.6]) for (const tide of [0.05, 0.1]) for (const steady of [0.5, 1, 1.5]) {
    settings.push({ quit, keen, form, push: 1.3, tide, steady });
  }
  const tried = (await share("tune", settings)).sort((a, b) => a[0].logLoss - b[0].logLoss);
  for (const [score, dynamics] of tried.slice(0, 10)) console.log(text(score), JSON.stringify(dynamics));
} else {
  // Also leave each effect out in turn, to see what it is worth.
  const off = Object.keys(STILL);
  const [before, now, ...left] = await share("test", [STILL, Engine.RIVALS, ...off.map((k) => ({ ...Engine.RIVALS, [k]: STILL[k] }))]);
  const scored = { "first version": before, "this version": now };
  for (const name of Object.keys(scored)) {
    const all = add(Object.values(scored[name]));
    console.log(`${name}: ${all.cycles} area cycles, ${all.forecasts} forecasts\n  ${text(summary(all))}`);
    for (const [from, to] of [[0, 0.05], [0.05, 0.2], [0.2, 0.4], [0.4, 0.6], [0.6, 0.8], [0.8, 1.01]]) {
      const band = all.odds.filter(([p]) => p >= from && p < to);
      if (band.length) console.log(`  forecast ${mean(band.map((x) => x[0])).toFixed(3)}  took a place ${mean(band.map((x) => x[1])).toFixed(3)}  (${band.length})`);
    }
  }
  left.forEach((run, i) => console.log(`without ${off[i]}: ${text(summary(add(Object.values(run))))}`));
  save("graded", { first: before, ours: now, without: Object.fromEntries(left.map((run, i) => [off[i], run])) });
  console.log(`last cycle's total, unchanged: miss ${Math.sqrt(mean(test.map((w) => (w.prevline - w.line) ** 2))).toFixed(0)}`);
  // Cycles overlap within an area, so resample whole areas.
  const next = seeded(1);
  const gains = Array.from({ length: 4000 }, () => {
    const picked = areas.map(() => areas[Math.floor(next() * areas.length)]);
    const total = (name, key) => picked.reduce((sum, qa) => sum + scored[name][qa][key], 0);
    return ["logLoss", "brier"].map((key) => 1 - total("this version", key) / total("first version", key));
  });
  ["log loss", "Brier score"].forEach((name, i) => {
    const sorted = gains.map((g) => g[i]).sort((a, b) => a - b);
    console.log(`${name} reduced ${(mean(sorted) * 100).toFixed(0)}%, 95% interval ${(sorted[100] * 100).toFixed(0)}% to ${(sorted[3900] * 100).toFixed(0)}%`);
  });
}
