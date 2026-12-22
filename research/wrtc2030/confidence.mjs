// Confidence for four operators in each area, in the first version of the simulator and in this one.
// Needs the API running: python3 services/wrtc2030/server.py --port 8787
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import * as path from "node:path";
import { Advisor, Engine, load, mean, save, seeded, shipped } from "./common.mjs";

const API = process.env.WRTC2030_API_URL || "http://127.0.0.1:8787";
const FIRST = "67c21fb"; // The commit before the measured model.
const root = path.resolve(import.meta.dirname, "../..");
const old = path.join(import.meta.dirname, "data/first-version");
const show = (file) => execFileSync("git", ["show", `${FIRST}:${file}`], { cwd: root, encoding: "utf8" });
mkdirSync(old, { recursive: true });
for (const f of ["simEngine.ts", "advisor.ts"]) writeFileSync(path.join(old, f), show(`components/wrtc2030/${f}`));
const Old = { Engine: await import(`${old}/simEngine.ts`), Advisor: await import(`${old}/advisor.ts`), model: JSON.parse(show("services/wrtc2030/data/model.json")) };

const benchmarks = load("benchmarks"), outlooks = load("outlooks"), rules = load("rules");
const get = async (query) => (await fetch(`${API}/api/wrtc2030/forecast?${new URLSearchParams(query)}`)).json();
const next = seeded(4);
const rows = [];
for (const { code } of rules.qualification_areas) {
  const calls = (await get({ race: code })).field.filter((c) => c.home_qa === code).map((c) => c.call);
  for (let i = 0; i < 4 && calls.length; i++) {
    const forecast = await get({ call: calls.splice(Math.floor(next() * calls.length), 1)[0] });
    const me = forecast.field.find((c) => c.call === forecast.call);
    const solo = me.history.filter((r) => !r.multi), results = solo.length + me.live.filter((r) => !r.multi).length;
    const sure = ({ Engine: E, Advisor: A, model }, first) => {
      const finished = E.finishedEvents(rules.events, forecast.field, new Date());
      const field = { forecast, events: rules.events, benchmarks, finished, trials: 500, seed: 2030 };
      const outlook = { ...outlooks[forecast.station_area.split("/")[0]], model };
      const { plan } = A.advise({
        me, call: forecast.call, events: rules.events, finished, outlook, benchmarks, limits: forecast.limits,
        settings: {
          contests: 14, strength: null, area: forecast.station_area, multi: (A.multiStrength(me)?.share ?? 0) >= 0.6,
          lowPowerOnly: solo.length >= 3 && solo.every((r) => r.tier.endsWith("LP")),
        },
      });
      const line = E.simulateField({ ...field, effort: 1 }).line;
      const input = { me, events: rules.events, plan, homeArea: forecast.station_area, benchmarks, limits: forecast.limits, finished, line, spread: 10, seed: 73 };
      if (first) {
        const busier = E.simulateField({ ...field, effort: 1.7 }).line;
        return A.confidence({ ...input, doubt: results >= 8 ? 0.2 : results >= 4 ? 0.3 : 0.45 }, [[line, 0.7], [busier, 0.3]]).percent;
      }
      const own = A.strength(me, outlook);
      return A.confidence({ ...input, doubt: own.sd, lowDoubt: model.power_spread, lowRecord: own.lowRecord }).percent;
    };
    rows.push([sure(Old, true), sure({ Engine, Advisor, model: shipped }, false)]);
  }
}
console.log(`${rows.length} operators: first version ${mean(rows.map((r) => r[0])).toFixed(0)}%, this version ${mean(rows.map((r) => r[1])).toFixed(0)}%, higher for ${rows.filter((r) => r[1] > r[0]).length}`);
save("confidence", rows);
