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
    ["3830 Scores", "https://www.3830scores.com/", "voluntary claims until the sponsor posts scores"],
    ["NOAA Space Weather Prediction Center", "https://www.swpc.noaa.gov/products/solar-cycle-progression", "measured and forecast solar flux, refreshed weekly"],
    ["Country Files", "https://www.country-files.com/", "countries and CQ zones from callsigns"],
  ]],
];

const RIVAL_ODDS = [["Under 5%", "1%", "1%"], ["5% to 20%", "10%", "8%"], ["20% to 40%", "28%", "24%"], ["40% to 60%", "49%", "57%"], ["60% to 80%", "68%", "77%"]];
const SEASONS = [["30%", "7,480", "7,470"], ["50%", "8,174", "8,143"], ["70%", "8,474", "8,470"], ["90%", "8,734", "8,825"]];

export default function MathNotes({ outlook, benchmarks, area, advice, doubt, assumed }: {
  assumed: boolean; outlook: Outlook; benchmarks: Benchmarks; area: string; advice: Advice | undefined; doubt: number;
}) {
  const { power, power_spread, strength, error, solar } = outlook.model;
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
        Strength is a forecast, not a guess. A regression on 30,867 past two-year cycles by 7,985 operators turns a record like yours into what such operators did next. It reads your best results, your recent ones, your team results and how many there are, then adjusts for whether you do better on CW or SSB.
        The likely error is what operators after 2020 showed: a factor of about {Math.exp(strength.sd[1]).toFixed(1)} with one or two solo results, falling to {Math.exp(strength.sd[5]).toFixed(1)} with more than 20.
      </p>
      <p>
        From {where}, low power keeps about {percentText(power[region].cw)} of a high-power score on CW, {percentText(power[region].ssb)} on SSB and {percentText(power[region].mixed)} in mixed contests. This comes from operators who changed power in the same contest and area within two years, with each year&rsquo;s conditions taken out.
        Going down in power and going up gave matching answers. Operators differ by about {percentText(power_spread)} either way, and solar flux made little difference.
      </p>

      <h3>3. Turn it into WRTC points</h3>
      <p className="sim-formula">points = contest value × category weight × your score ÷ top score, never above 100%</p>
      <p>Your score and the top one are both uncertain, so the result is an average over a bell curve on a log scale. The chance to win is the part of that curve where you come out ahead. By the rules, a higher score in a lower category also becomes your top score to match.</p>
      {example}

      <h3>4. Choose the plan</h3>
      <p>Each contest gets its best-paying category. Low power must win by at least 40 points, because smaller gains did not hold up in testing. The highest-paying contests then fill the number you said you can do.</p>

      <h3>5. Play 1,000 seasons</h3>
      <p>
        Rivals start from how often they have entered since 2023 and repeat one of their own past results. Some have a busier or quieter cycle, some step back, and form drifts from one cycle to the next. Those with few past results vary most. The size of each effect was tuned on the 2015 to 2020 cycles.
        Your scores vary by contest, plus a shared error of about {Math.round(doubt * 100)}% on a log scale for how well your strength is known{assumed ? " (assumed, because you set it)" : ""}, and another for how much you keep on low power.
        Every season applies the real limits on counted events, multi-ops, outside areas and Team Leaders per country. Your odds are the share of seasons where you beat the last qualifying total.
      </p>

      <h3>What changes after log checking?</h3>
      <p>Standings show published scores. For a provisional result, each simulated season draws a final-to-provisional score ratio for each station. Teammates share a draw. We recalculate your WRTC points against the highest adjusted score among you and the five leading eligible stations. You can gain points even if your contest score falls.</p>
      <p>For 3830 claims we matched 8,855 entries to 2025 finals by contest, mode and station call. For sponsor raw scores we start with 1,911 matches from <a href="https://www.jarl.com/contest/eloglist/received-aacw.htm">2026 All Asian CW</a>. That is a rough proxy for other contests. Once 100 pairs are available for the same contest, mode and source this cycle, those replace the starting data.</p>
      <p>We sample 101 equally spaced percentiles of positive ratios up to 1.5. Missing logs, disqualifications and category switches are not modeled separately. We keep final scores fixed. Forecasts of future contests already use checked results.</p>

      <h3>6. Confidence</h3>
      <p className="sim-formula">confidence = 100% − width of the range your odds could fall in</p>
      <p>
        The odds are worked out again for 25 combinations of your strength and your low-power score, spread across the errors measured above. The range covers the middle 80% of those answers.
        If they run from 20% to 60%, confidence is 60%. A record made on low power already shows what you keep, so it adds no extra doubt to low-power plans. Confidence is one number for the whole simulation, kept between 5% and 95%. It says how steady the odds are, not how likely you are to win.
      </p>

      <h3>Does it work?</h3>
      <p>Each part was graded on years it had not been fitted to.</p>
      <h4>Rival odds, 2021 to 2026</h4>
      <p>Five overlapping two-year cycles in all 29 areas. A perfect model would match the two right-hand columns.</p>
      <table className="wrtc-table sim-test">
        <thead><tr><th>Rivals given about</th><th className="wrtc-right">Average odds</th><th className="wrtc-right">Took a place</th></tr></thead>
        <tbody>{RIVAL_ODDS.map(([label, said, did]) => <tr key={label}><td>{label}</td><td className="wrtc-right">{said}</td><td className="wrtc-right">{did}</td></tr>)}</tbody>
      </table>
      <p>The total needed for a place fell inside the 80% range in 88% of cases, up from 51% before this tuning. One adjustment, letting consistent rivals vary less, was added after a first look at these results, so treat them as slightly flattering.</p>
      <h4>Whole seasons, 2025 and 2026</h4>
      <p>The planner chose 14 contests in each of 36 areas using results through 2024, plus the solar flux later measured. The plan was then scored against the real top scores.</p>
      <table className="wrtc-table sim-test">
        <thead><tr><th>Operator&rsquo;s strength</th><th className="wrtc-right">Forecast total</th><th className="wrtc-right">Actual total</th></tr></thead>
        <tbody>{SEASONS.map(([label, said, did]) => <tr key={label}><td>{label}</td><td className="wrtc-right">{said}</td><td className="wrtc-right">{did}</td></tr>)}</tbody>
      </table>
      <h4>Category choice, 609 contests</h4>
      <table className="wrtc-table sim-test">
        <thead><tr><th>Average points at half the area&rsquo;s best</th><th className="wrtc-right">Points</th></tr></thead>
        <tbody>
          <tr><td>Always assisted, high power</td><td className="wrtc-right">454</td></tr>
          <tr><td>Always unassisted, high power</td><td className="wrtc-right">547</td></tr>
          <tr><td><strong>This planner</strong></td><td className="wrtc-right"><strong>714</strong></td></tr>
          <tr><td>Always unassisted, low power</td><td className="wrtc-right">723</td></tr>
          <tr><td>Perfect hindsight</td><td className="wrtc-right">759</td></tr>
        </tbody>
      </table>
      <p>At that strength, always running low power did as well. At 75% the planner led (778, against 774 for low power and 739 for high). At 95%, unassisted high power beat it, 875 to 853.</p>
      <h4>What it can&rsquo;t tell you</h4>
      <p>Past rivals were not chasing these rules. If many of them move to low power, those marks will rise and your odds will be lower than shown. Strength is measured on what people actually did, casual entries included, so a committed season may beat it.</p>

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
