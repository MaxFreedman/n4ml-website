import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { advise, confidence, expectedShare, fluxAt, forecastTop, phi, soloOptions, strength } from "../components/wrtc2030/advisor.ts";
import { simulatePlan } from "../components/wrtc2030/simEngine.ts";

const model = JSON.parse(readFileSync(new URL("../services/wrtc2030/data/model.json", import.meta.url)));
const flat = Array.from({ length: 108 }, (_, i) => [`${2020 + Math.floor(i / 12)}-${String(i % 12 + 1).padStart(2, "0")}`, 145, i >= 84 ? 1 : 0]);
const families = ["cqww-cw", "cqww-ssb", "wpx-cw", "wpx-ssb"];
const events = families.map((f) => ({ id: `2027-${f}`, name: f, date: "2027-10-30" }));
const edition = (high, low, unassisted = high) => ({
  max: { SOA_HP: high, SO_HP: unassisted, SOA_LP: low, SO_LP: low },
  best: { SOA_HP: [[high, "K2A", "K2A"]], SO_HP: [[unassisted, "K2B", "K2B"]], SOA_LP: [[low * 0.9, "K2C", "K2C"]], SO_LP: [[low, "K2D", "K2D"]] },
});
const outlook = (low, unassisted, solar = flat) => ({
  qa: "NA1", model, solar,
  tops: { "NA1/W2": Object.fromEntries(families.map((f) => [f, Object.fromEntries([2024, 2025, 2026].map((y) => [y, edition(1e6, low, unassisted)]))])) },
});
const benchmarks = { maxima: {}, values: { "NA1/W2": Object.fromEntries(families.map((f) => [f, 1000])) } };
const input = (over = {}, settings = {}) => ({
  me: undefined, call: "ME", events, finished: new Set(), outlook: outlook(5e5), benchmarks,
  limits: { best: 10, multi: 3, away: 3, dxcc: 2 }, ...over,
  settings: { contests: 3, lowPowerOnly: false, multi: false, strength: 60, area: "NA1/W2", ...settings },
});

test("normal helpers match known values", () => {
  assert.ok(Math.abs(phi(0) - 0.5) < 1e-4 && Math.abs(phi(1.96) - 0.975) < 1e-3);
  assert.ok(Math.abs(expectedShare({ mean: Math.log(0.5), sd: 0.01 }) - 0.5) < 0.01);
  assert.ok(expectedShare({ mean: 5, sd: 0.5 }) > 0.999);
});

test("a soft low-power category is chosen, and an even one is not", () => {
  const picks = (low) => advise(input({ outlook: outlook(low) })).advice.map((a) => a.category);
  assert.ok(picks(5e4).every((c) => c === "SO_LP"));
  assert.ok(picks(8e5).every((c) => c === "SO_HP"));
  assert.ok(advise(input({ outlook: outlook(8e5) }, { lowPowerOnly: true })).advice.every((a) => a.category === "SO_LP"));
});

test("less flux lowers targets, and low power most", () => {
  const fading = flat.map(([m, f, p]) => [m, m >= "2027" ? 90 : f, p]);
  const change = (tier) => forecastTop(outlook(3e5, 1e6, fading), "NA1/W2", events[1], tier).mean - forecastTop(outlook(3e5), "NA1/W2", events[1], tier).mean;
  assert.ok(change("SO_LP") < change("SO_HP") && change("SO_HP") < 0);
  assert.equal(fluxAt(flat, "2024-05"), 145);
});

test("your own wins do not raise the mark against you", () => {
  const mine = outlook(5e5);
  for (const years of Object.values(mine.tops["NA1/W2"])) for (const e of Object.values(years)) e.best.SOA_HP = [[1e6, "ME", "ME"], [4e5, "K2Z", "K2Z"]];
  for (const years of Object.values(mine.tops["NA1/W2"])) for (const e of Object.values(years)) e.best.SO_HP = [[3e5, "K2B", "K2B"]];
  const top = (me) => forecastTop(mine, "NA1/W2", events[0], "SOA_HP", me).mean;
  assert.ok(top("ME") < top(""));
});

test("the plan holds the asked number of contests and respects the multi-op limit", () => {
  const past = ["cqww-cw", "wpx-cw"].map((family) => ({ family, year: 2025, tier: "MS", share: 1, raw: 1, points: 900, multi: true, away: false, callsign: "X" }));
  const me = { call: "ME", home_qa: "NA1", live: [], history: past };
  const { advice, plan } = advise(input({ me, limits: { best: 10, multi: 1, away: 3, dxcc: 2 }, outlook: outlook(8e5) }, { multi: true }));
  assert.equal(Object.values(plan).filter((e) => e.on).length, 3);
  assert.equal(advice.filter((a) => a.category === "MS").length, 1);
});

test("strength follows results but leans on 50% when there are few", () => {
  const result = (raw, n) => Array.from({ length: n }, () => ({ family: "cqww-cw", year: 2025, tier: "SO_HP", share: raw, raw, solo_best: 1, points: 0, multi: false }));
  const of = (history) => strength(history && { home_qa: "NA1", live: [], history }, "cqww-cw", outlook(5e5), benchmarks);
  assert.equal(of(undefined), 0.5);
  assert.ok(of(result(0.05, 1)) <= 0.5);
  assert.equal(of(result(0.9, 5)), 0.9);
});

test("doubt about strength pulls lopsided odds back", () => {
  const { plan } = advise(input());
  const line = new Float64Array(800).fill(1600);
  const odds = (doubt) => simulatePlan({ me: undefined, events, plan, homeArea: "NA1/W2", benchmarks, limits: input().limits, finished: new Set(), line, spread: 10, seed: 1, doubt }).odds;
  assert.ok(odds(0) > odds(0.6), `${odds(0)} ${odds(0.6)}`);
  assert.ok(soloOptions(input(), events[0]).every((o) => o.points <= 1000 && o.win >= 0 && o.win <= 1));
});

test("confidence falls when the answer depends on guesses", () => {
  const { plan } = advise(input());
  const of = (target, doubt) => confidence({
    me: undefined, events, plan, homeArea: "NA1/W2", benchmarks, limits: input().limits, finished: new Set(), spread: 10, seed: 1, doubt,
  }, [[new Float64Array(500).fill(target), 1]]);
  const close = of(1900, 0.45), steadier = of(1900, 0.05), hopeless = of(1e6, 0.45);
  assert.ok(close.percent < steadier.percent, JSON.stringify([close, steadier]));
  assert.ok(close.low < close.high);
  assert.deepEqual(hopeless, { low: 0, high: 0, percent: 95 });
});
