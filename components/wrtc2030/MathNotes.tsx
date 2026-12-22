import { type Advice, areaName, forecastTop, type Outlook, powerFactor } from "./advisor";
import { compact, number, percentText } from "./format";
import { areaValue, type Benchmarks, CATEGORIES, familyOf } from "./simEngine";

const SOURCES: [group: string, items: [name: string, url: string, use: string][]][] = [
  ["Rules and standings", [
    ["WRTC 2030 Selection Rules", "https://www.wrtc2030.hr/competition/selection-rules/", "contest values, category weights, areas and limits, version 1.01"],
    ["WRTC 2026", "https://www.wrtc2026.org/", "official qualifying standings, home areas and past totals"],
  ]],
  ["Official contest results", [
    ["CQ WW", "https://cqww.com/scorescw.htm", "CW and SSB"],
    ["CQ WPX", "https://cqwpx.com/scorescw.htm", "CW and SSB"],
    ["ARRL", "https://contests.arrl.org/scores.php?cn=dxcw", "ARRL DX and IARU HF, including each station’s section"],
    ["DARC", "https://dxhf2.darc.de/~waecwlog/arch_res.cgi?form=referat&lang=en", "WAE CW and SSB"],
    ["JARL", "https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx_results_eng.html", "All Asian CW and SSB"],
    ["9A DX Contest", "https://9adx-contest.com/index.php", "mixed mode"],
  ]],
  ["Everything else", [
    ["3830 Scores", "https://www.3830scores.com/", "claimed scores this cycle, until official results replace them"],
    ["NOAA Space Weather Prediction Center", "https://www.swpc.noaa.gov/products/solar-cycle-progression", "measured and forecast solar flux, refreshed weekly"],
    ["Country Files", "https://www.country-files.com/", "countries and CQ zones from callsigns"],
  ]],
];

export default function MathNotes({ outlook, benchmarks, area, advice, doubt }: {
  outlook: Outlook; benchmarks: Benchmarks; area: string; advice: Advice | undefined; doubt: number;
}) {
  const { power, error, solar } = outlook.model;
  const region = area.startsWith("NA") ? "NA" : area.startsWith("EU") ? "EU" : "DX";
  const where = { NA: "North America", EU: "Europe", DX: "the rest of the world" }[region];
  const drop = (slope: number) => `${Math.round((1 - 0.9 ** slope) * 100)}%`;
  const example = advice && advice.raw > 0 ? workedExample(outlook, benchmarks, area, advice) : null;
  return (
    <details className="wrtc-card sim-manual sim-math">
      <summary><h2>The math and the sources</h2></summary>

      <h3>1. Forecast the winning score</h3>
      <p>Each contest starts from the area&rsquo;s official top scores since 2023. Every year back counts 20% less, and each score is adjusted for the change in solar flux:</p>
      <p className="sim-formula">adjusted score = past score × (forecast flux ÷ flux that month)<sup>b</sup></p>
      <p>
        The exponent <i>b</i> comes from a regression on official results from 2008 to 2026, comparing each area with itself over time. It also allows for long-term trends and for the 2020 and 2021 pandemic seasons.
        In {where}, a 10% drop in flux lowers top CQ WW scores by about {drop(solar["cqww-cw"][region].HP)} on CW and {drop(solar["cqww-ssb"][region].HP)} on SSB with high power, or {drop(solar["cqww-cw"][region].LP)} and {drop(solar["cqww-ssb"][region].LP)} with low power.
        All Asian and 9A had too few years, so they borrow from the other contests.
      </p>
      <p>A few years of one category is thin evidence, so its forecast is 70% the area&rsquo;s own record and 30% the usual gap for the region. A typical forecast is still off by a factor of about {Math.exp(error[region].SO_HP).toFixed(1)} for high power and {Math.exp(error[region].SO_LP).toFixed(1)} for low power.</p>

      <h3>2. Estimate your score</h3>
      <p className="sim-formula">your score = your strength × area&rsquo;s top high-power score × power factor</p>
      <p>
        Strength is near your best past form, the 70th percentile of your solo results, with the same contest and mode counting most. Two made-up results at 50% keep one odd score from deciding it.
        Low power keeps about {percentText(power.cw)} of a high-power score on CW, {percentText(power.ssb)} on SSB and {percentText(power.mixed)} in mixed contests, and less as flux falls. That is a judgment based on operators who have entered both, who vary widely, so treat it as the weakest number here.
      </p>

      <h3>3. Turn it into WRTC points</h3>
      <p className="sim-formula">points = contest value × category weight × your score ÷ top score, never above 100%</p>
      <p>Your score and the top one are both uncertain, so the result is an average over a bell curve on a log scale. The chance to win is the part of that curve where you come out ahead. By the rules, a higher score in a lower category also becomes your top score to match.</p>
      {example}

      <h3>4. Choose the plan</h3>
      <p>Each contest gets its best-paying category. Low power must win by at least 40 points, because smaller gains did not hold up in testing. The highest-paying contests then fill the number you said you can do.</p>

      <h3>5. Play 1,000 seasons</h3>
      <p>
        Rivals enter each contest about as often as they have since 2023 and repeat one of their own past results, give or take 8%. The last two years count double. Your scores vary by contest, plus a shared error of about {Math.round(doubt * 100)}% for how well your strength is known.
        Every season applies the real limits on counted events, multi-ops, outside areas and Team Leaders per country. Your odds are the share of seasons where you beat the last qualifying total.
      </p>

      <h3>6. Confidence</h3>
      <p className="sim-formula">confidence = 100% − width of the range your odds could fall in</p>
      <p>
        The odds are worked out again with your strength off by about {Math.round(doubt * 120)}%, the low-power estimate off by about 25%, and rivals entering more or fewer contests, in every combination. The range covers the middle 80% of those answers.
        If they range from 20% to 60%, confidence is 60%. It is one number for the whole simulation, kept between 5% and 95%. It says how steady the odds are, not how likely you are to win, and it can&rsquo;t cover surprises such as new rivals.
      </p>

      <h3>Does it work?</h3>
      <p>The model was refitted on results through 2024, then tested on 609 area contests from 2025 and 2026, using the measured solar flux. For an operator at half the area&rsquo;s top score:</p>
      <table className="wrtc-table sim-test">
        <thead><tr><th>Category choice</th><th className="wrtc-right">Average points</th></tr></thead>
        <tbody>
          <tr><td>Always assisted, high power</td><td className="wrtc-right">454</td></tr>
          <tr><td>Always unassisted, high power</td><td className="wrtc-right">547</td></tr>
          <tr><td><strong>This planner</strong></td><td className="wrtc-right"><strong>698</strong></td></tr>
          <tr><td>Always unassisted, low power</td><td className="wrtc-right">705</td></tr>
          <tr><td>Perfect hindsight</td><td className="wrtc-right">749</td></tr>
        </tbody>
      </table>
      <p>At that strength, simply always running low power did as well. The planner matters more for stronger operators: near the top of an area, always running low power costs points, and the planner about matches unassisted high power. These figures depend on the low-power estimate in step 2.</p>

      <h3>Sources</h3>
      <div className="sim-sources">
        {SOURCES.map(([group, items]) => (
          <div key={group}>
            <h4>{group}</h4>
            <ul>{items.map(([name, url, use]) => <li key={name}><a href={url} target="_blank" rel="noreferrer">{name}</a>: {use}</li>)}</ul>
          </div>
        ))}
      </div>
    </details>
  );
}

function workedExample(outlook: Outlook, benchmarks: Benchmarks, area: string, advice: Advice) {
  const best = forecastTop(outlook, area, advice.event, "SOA_HP");
  if (!best) return null;
  const { weight, label } = CATEGORIES[advice.category];
  const factor = advice.category.endsWith("LP") ? powerFactor(outlook, area, advice.event) : 1;
  const value = areaValue(benchmarks, area, familyOf(advice.event.id));
  return (
    <div className="sim-example">
      <strong>Your next planned contest: {advice.event.name} from {areaName(area)}, {label.toLowerCase()}</strong>
      <p>
        Your score: {compact(advice.raw / factor)} on high power{factor < 1 && <> × {percentText(factor)} for low power = {compact(advice.raw)}</>}.
        The top score to match: about {compact(advice.top)}.
      </p>
      <p>Points: {value} × {weight} × an average {percentText(advice.points / value / weight)} of the top = <strong>{number(advice.points)}</strong>. Chance to win: {percentText(advice.win)}.</p>
    </div>
  );
}
