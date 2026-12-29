import assert from "node:assert/strict";
import test from "node:test";
import { apiJson } from "../components/wrtc2030/api.ts";

test("only failed requests may have an unreadable body", async (t) => {
  const reply = (body, status) => t.mock.method(globalThis, "fetch", async () => new Response(body, { status }));
  reply('{"page":1}', 200);
  assert.deepEqual(await apiJson("/standings"), { page: 1 });
  reply('{"page":', 200);
  await assert.rejects(apiJson("/standings"), /incomplete reply/);
  reply('{"error":"A refresh is already running."}', 409);
  await assert.rejects(apiJson("/refresh"), /A refresh is already running/);
  reply("<html>", 502);
  await assert.rejects(apiJson("/standings"), /HTTP 502/);
});
