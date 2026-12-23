import assert from "node:assert/strict";
import test from "node:test";
import {
  bestTotal, cumulative, eventLevers, finishedEvents, requiredPercent, simulateField, simulatePlan,
} from "../components/wrtc2030/simEngine.ts";

const limits = { best: 10, multi: 3, away: 3, dxcc: 2 };
const families = Array.from({ length: 12 }, (_, i) => `c${i}`);
const events = ["2027", "2028"].flatMap((y) => families.map((f, i) => ({
  id: `${y}-${f}`, name: f, date: `${y}-${String(i + 1).padStart(2, "0")}-10`,
})));
const benchmarks = { maxima: {}, values: { "NA1/W1": Object.fromEntries(families.map((f) => [f, 1000])) } };
const editions = Object.fromEntries(families.map((f) => [f, [2024, 2025]]));
const rival = (call, share, extra = {}) => ({
  call, home_qa: "NA1", country: "K", dxcc: null, live: [], official_2026: null,
  history: families.flatMap((family) => [2024, 2025].map((year) => ({
    family, year, callsign: call, tier: "SO_HP", points: share * 1000, share, raw: 1, multi: false, away: false,
  }))), ...extra,
});
const race = (field, extra = {}) => ({
  race: "NA1", race_name: "", call: "ME", station_area: "NA1/W1", slots: 1, limits, line_2026: null, editions, season: [], field, ...extra,
});
const me = { call: "ME", home_qa: "NA1", country: "K", dxcc: null, live: [], history: [], official_2026: null };
const plan = (percent, on = true) => Object.fromEntries(events.map((e) => [e.id, { on, percent, category: "SO_HP", area: "NA1/W1" }]));
const run = (forecast, seed = 1) => simulateField({ forecast, events, benchmarks, finished: new Set(), effort: 1, trials: 400, seed });
const input = (line, percent, extra = {}) => ({
  me, events, plan: plan(percent), homeArea: "NA1/W1", benchmarks, limits, finished: new Set(), line, spread: 5, seed: 2, ...extra,
});

test("best total respects both caps, including entries that use both", () => {
  const e = (points, multi = false, away = false) => ({ points, multi, away });
  assert.equal(bestTotal([e(100, true, true), e(99, true), e(99, false, true)], { best: 2, multi: 1, away: 1, dxcc: 2 }), 198);
  assert.equal(bestTotal(Array.from({ length: 12 }, () => e(900, true)), limits), 2700);
  assert.equal(bestTotal(Array.from({ length: 24 }, () => e(1000)), limits), 10000);
  assert.deepEqual(cumulative([e(5), null, e(7)], limits), [5, 5, 12]);
});

test("odds follow relative strength and are repeatable", () => {
  const field = run(race([me, rival("A", 0.6), rival("B", 0.3)]));
  assert.ok(simulatePlan(input(field.line, 90)).odds > 0.99);
  assert.ok(simulatePlan(input(field.line, 20)).odds < 0.01);
  const middle = simulatePlan(input(field.line, 58));
  assert.ok(middle.odds > 0.05 && middle.odds < 0.95, String(middle.odds));
  assert.deepEqual(run(race([me, rival("A", 0.6), rival("B", 0.3)])).line, field.line);
  assert.ok(field.rivals[0].places > 380); // Even a clear favourite sometimes sits a cycle out.
});

test("the line is the last place, and an empty race is open", () => {
  const field = [me, rival("A", 0.9), rival("B", 0.6), rival("C", 0.3)];
  const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  assert.ok(mean(run(race(field)).line) > mean(run(race(field, { slots: 2 })).line));
  assert.equal(mean(run(race([me])).line), 0);
});

test("the two-per-country limit raises the bar for a third operator", () => {
  const dl = { dxcc: "DL", country: "DL" };
  const field = [{ ...me, ...dl }, rival("DL1A", 0.9, dl), rival("DL2B", 0.8, dl)];
  const limited = run(race(field, { slots: 4 }));
  const open = run(race([me, ...field.slice(1)], { slots: 4 }));
  assert.ok(Math.min(...limited.line) > 0);
  assert.equal(Math.max(...open.line), 0);
});

test("levers, targets and percentiles move the right way", () => {
  const { line } = run(race([me, rival("A", 0.6)]));
  const few = Object.fromEntries(Object.entries(plan(85)).map(([id, e], i) => [id, { ...e, on: i < 6 }]));
  const levers = eventLevers(input(line, 85, { plan: few }));
  assert.ok(Object.values(levers).every((d) => d.odds >= 0 && d.points >= 0));
  const need = requiredPercent(input(line, 50), 0.5);
  assert.ok(need > 45 && need < 70, String(need));
  assert.equal(requiredPercent(input(line, 50, { plan: plan(50, false) }), 0.5), null);
  const { path } = simulatePlan(input(line, 60, { withPath: true }));
  assert.equal(path.length, 24);
  assert.ok(path.every((p, i) => p.low <= p.mid && p.mid <= p.high && (!i || p.mid >= path[i - 1].mid)));
});

test("finished events use real scores and ignore the plan", () => {
  const live = { event_id: "2027-c0", callsign: "ME", points: 500, multi: false, away: false };
  const mine = { ...me, live: [live] };
  const finished = finishedEvents(events, [mine], new Date("2027-01-12"));
  assert.deepEqual([...finished], ["2027-c0"]);
  const season = simulatePlan(input(new Float64Array(10), 100, { me: mine, finished, plan: { "2027-c0": plan(100)["2027-c0"] } }));
  assert.equal(season.totals[0], 500);
});

test("checking redraws the same station consistently on both sides and respects the event ceiling", () => {
  const row = {
    event_id: events[0].id, callsign: "K1A", points: 900, multi: false, away: false,
    checking: { score: 90, ceiling: 1000, leaders: [["K1B", 100], ["K1A", 90]], model: { retained: [.8, 1] } },
  };
  const mine = { ...me, live: [row] };
  const other = rival("B", 0, { live: [structuredClone(row)] });
  const finished = new Set(events.map(e => e.id));
  const field = simulateField({ forecast: race([mine, other]), events, benchmarks, finished, effort: 1, trials: 100, seed: 5 });
  const season = simulatePlan(input(field.line, 0, { me: mine, finished, withPath: true }));
  assert.deepEqual(season.totals, field.line);
  assert.equal(Math.max(...field.line), 1000);
  assert.equal(Math.min(...field.line), 720);
  assert.equal(field.sample[0][0].points, season.sample[0].points);
  assert.equal(row.points, 900);
});
