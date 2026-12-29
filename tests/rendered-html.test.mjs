import assert from "node:assert/strict";
import { readFile, readdir, stat } from "node:fs/promises";
import test, { after, before } from "node:test";
import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { createServer } from "vite";

let vite;
before(async () => {
  vite = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: "custom", logLevel: "error" });
});
after(() => vite.close());

const render = async (path, props, name = "default") => {
  const page = await vite.ssrLoadModule(path);
  // React marks where separate strings meet, which would split sentences.
  return renderToString(createElement(page[name], props)).replaceAll("<!-- -->", "");
};

test("the home page renders its projects, whitepaper and links", async () => {
  const html = await render("/app/page.tsx");
  assert.match(html, /<h1[^>]*>Hi, I(&#x27;|')m <em>Max\.<\/em><\/h1>/);
  assert.match(html, /<a class="n4-project-link" href="\/projects\/mb4x-radio-archive\/"[^>]*>Explore the archive/);
  assert.match(html, /<a class="n4-project-link" href="\/projects\/wrtc2030\/"[^>]*>Open analyzer/);
  assert.match(html, /<h3><a href="\/whitepapers\/wrtc-2030-forecast\/">Who will qualify for WRTC 2030\?<\/a><\/h3>/);
  assert.match(html, /<a href="mailto:/);
  assert.match(html, /3Y0K Bouvet Island expedition/);
});

test("the archive renders its loading state", async () => {
  assert.match(await render("/components/radio-archive/ArchivePage.tsx"), /<main class="loading">.*Indexing 4,606 contacts/);
});

test("the WRTC page renders its sections before any data arrives", async () => {
  const html = await render("/components/wrtc2030/Wrtc2030Page.tsx");
  const tabs = [...html.matchAll(/<button class="wrtc-tab[^"]*">([^<]*)<\/button>/g)].map(([, label]) => label);
  assert.deepEqual(tabs, ["Standings", "Simulator", "Youth Qualifiers (0)", "Sources &amp; Refresh"]);
  assert.match(html, /Loading WRTC 2030 standings/);
});

test("the whitepaper renders its results from the study", async () => {
  const [html, results] = await Promise.all([render("/components/whitepapers/ForecastPaper.tsx"),
    readFile(new URL("../components/whitepapers/results.json", import.meta.url), "utf8").then(JSON.parse)]);
  assert.match(html, /<h1[^>]*>Who will qualify for WRTC 2030\?/);
  assert.match(html, /Print or save as PDF<\/button>/);
  assert.ok((html.match(/<table/g) ?? []).length >= 7);
  assert.ok(results.seasons.every((s) => html.includes(s.forecast.toLocaleString("en-US"))));
});

test("a contest changed by hand only aims for a team score when the category is a team", async () => {
  const event = { id: "2027-wpx-cw", name: "CQ WW WPX CW 2027", date: "2027-05-29" };
  const aim = async (category) => {
    const html = await render("/components/wrtc2030/AdvicePanels.tsx", {
      confidence: 80, edited: true, limits: { best: 10 }, advice: [{ event, category: "SO_LP", edge: { mean: 0 }, options: [] }],
      plan: { [event.id]: { on: true, percent: 40, category, area: "NA1/W2" } },
    }, "GamePlan");
    return html.match(/<strong>([^<]*)<\/strong><small>score to aim for/)[1];
  };
  assert.equal(await aim("SO_HP"), "—");
  assert.equal(await aim("M2"), "Team");
});

test("static export contains the personal home and MB4X project", async () => {
  const [home, archive, wrtc] = await Promise.all([
    readFile(new URL("../dist/index.html", import.meta.url), "utf8"),
    readFile(new URL("../dist/projects/mb4x-radio-archive/index.html", import.meta.url), "utf8"),
    readFile(new URL("../dist/projects/wrtc2030/index.html", import.meta.url), "utf8"),
  ]);
  assert.deepEqual((await readdir(new URL("../dist/projects/", import.meta.url))).sort(),
    ["mb4x-radio-archive", "wrtc2030"]);
  assert.match(home, /<title>Max Freedman \/ N4ML<\/title>/i);
  assert.match(home, /src="\/assets\/[^"]+\.js"/i);
  const homeSource = await readFile(new URL("../app/page.tsx", import.meta.url), "utf8");
  assert.match(homeSource, /3Y0K Bouvet Island expedition/i);
  assert.match(homeSource, /href: "\/projects\/mb4x-radio-archive\/"/);
  assert.match(homeSource, /href: "\/projects\/wrtc2030\/"/);
  assert.match(home, /amateur radio, contesting, DXpeditions/i);
  const html = archive;
  assert.match(html, /<title>MB4X Radio Archive<\/title>/i);
  assert.match(wrtc, /<title>WRTC 2030 Analysis/i);
  assert.doesNotMatch(home + archive + wrtc, /maxfreedman\.github\.io/i);
});

test("the first whitepaper ships, is linked from home, and quotes its own results", async () => {
  const read = (path) => readFile(new URL(path, import.meta.url), "utf8");
  const [html, home, paper, results] = await Promise.all([read("../dist/whitepapers/wrtc-2030-forecast/index.html"), read("../app/page.tsx"),
    read("../components/whitepapers/ForecastPaper.tsx"), read("../components/whitepapers/results.json").then(JSON.parse)]);
  assert.match(html, /<title>Who will qualify for WRTC 2030\?/);
  assert.match(home, /href: "\/whitepapers\/wrtc-2030-forecast\/"/);
  // The abstract and results are prose, so rerunning the study must not leave it behind.
  const [fixed, , ranking] = results.tests;
  const said = (value) => `${(value * 100).toFixed(0)}%`;
  assert.ok(paper.includes(`reduced log loss by ${said(fixed.effect)} compared with keeping them fixed`) && paper.includes(`<i>p</i> = ${fixed.holm.toFixed(3)})`));
  assert.ok(paper.includes(`reduced log loss by ${said(ranking.effect)} compared with predicting qualification`) && paper.includes(`<i>p</i> = ${ranking.holm.toFixed(3)})`));
  assert.equal(results.tests.filter((t) => t.holm < 0.05).length, 8);
});

test("contact index and audio timeline stay aligned", async () => {
  const [contactData, manifest, page] = await Promise.all([
    readFile(new URL("../public/data/contacts.json", import.meta.url), "utf8").then(JSON.parse),
    readFile(new URL("../public/data/manifest.json", import.meta.url), "utf8").then(JSON.parse),
    readFile(new URL("../components/radio-archive/ArchivePage.tsx", import.meta.url), "utf8"),
  ]);
  assert.equal(contactData.contacts.length, 4606);
  assert.equal(contactData.summary.byRadio[0] + contactData.summary.byRadio[1], 4606);
  assert.ok(contactData.contacts.every((contact) => Number.isFinite(Date.parse(contact.timestamp))));
  assert.equal(manifest.chunks.length, 8);
  assert.equal(manifest.audioStart, "2026-07-11T11:45:37.000Z");
  assert.equal(manifest.audioEnd, "2026-07-12T11:59:40.669Z");
  assert.equal(manifest.recorderClock, "Europe/London (BST, UTC+1)");
  assert.deepEqual(manifest.channelMap, { "0": "right", "1": "left" });
  assert.equal(Date.parse(contactData.contacts[0].timestamp) - Date.parse(manifest.audioStart), 863000);
  const unmapped = contactData.contacts.filter((contact) => !manifest.chunks.some((chunk) => {
    const contactTime = Date.parse(contact.timestamp);
    const chunkStart = Date.parse(chunk.start);
    return contactTime >= chunkStart && contactTime < chunkStart + chunk.duration * 1000;
  }));
  assert.deepEqual(unmapped.map((contact) => contact.id), [4606]);
  const estimated = contactData.contacts.filter((contact) => contact.estimatedTimestamp);
  assert.equal(estimated.length, 4605);
  assert.ok(estimated.every((contact) => Date.parse(contact.cueTimestamp) <= Date.parse(contact.estimatedTimestamp)));
  assert.match(page, /R0 solo/);
  assert.match(page, /R1 solo/);
  assert.match(page, /Swap L\/R/);
});

test("all eight audio recordings ship in the static build", async () => {
  const files = Array.from({ length: 8 }, (_, index) =>
    `recording-${String(index + 1).padStart(2, "0")}.mp3`
  );
  const sizes = await Promise.all(files.map((file) =>
    stat(new URL(`../dist/audio/${file}`, import.meta.url)).then((entry) => entry.size)
  ));
  assert.ok(sizes.every((size) => size > 10_000_000));
});
