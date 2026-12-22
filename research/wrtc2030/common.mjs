import { readFileSync, writeFileSync } from "node:fs";
export * as Engine from "../../components/wrtc2030/simEngine.ts";
export * as Advisor from "../../components/wrtc2030/advisor.ts";

export const load = (name) => JSON.parse(readFileSync(new URL(`data/${name}.json`, import.meta.url)));
/** Raw outcomes, for the tests in inference.py. */
export const save = (name, value) => writeFileSync(new URL(`data/${name}.json`, import.meta.url), JSON.stringify(value));
export const shipped = JSON.parse(readFileSync(new URL("../../services/wrtc2030/data/model.json", import.meta.url)));
/** The shipped model with its score forecasts refitted on results through 2024. */
export const before2025 = () => ({ ...shipped, ...load("score-model-2024") });
export const limits = { best: 10, multi: 3, away: 3, dxcc: 2 };
export const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;
export const seeded = (state) => () => (state = state * 16807 % 2147483647) / 2147483647;
