import type { ReactNode } from "react";
import SiteHeader from "../../app/SiteHeader";
import "../../app/home.css";
import { Calibration, LowPower, Spread, Totals } from "./figures";
import results from "./results.json";
import "./whitepaper.css";

const REPO = "https://github.com/MaxFreedman/n4ml-website/tree/main/research/wrtc2030";
const LINK = "https://n4ml.net/whitepapers/wrtc-2030-forecast/";
const SECTIONS = [["abstract", "Abstract"], ["introduction", "1. Introduction"], ["data", "2. Data"], ["methods", "3. Methods"], ["results", "4. Results"],
  ["robustness", "5. Robustness"], ["limitations", "6. Limitations"], ["conclusion", "7. Conclusion"], ["statements", "Statements"], ["references", "References"]];

const whole = (v: number) => Math.round(v).toLocaleString("en-US");
const signed = (v: number, text: string) => `${v < 0 ? "−" : "+"}${text}`;
const pValue = (p: number) => (p < .0001 ? "<0.0001" : p < .001 ? p.toFixed(4) : p.toFixed(3));
const points = (v: number, digits = 0) => {
  const text = Math.abs(v).toFixed(digits);
  return Number(text) ? signed(v, text) : text;
};

function effect(form: string, v: number) {
  return form === "points a contest" ? points(v) : signed(form === "points of coverage" ? v : -v, `${Math.abs(v * 100).toFixed(0)}${form === "points of coverage" ? " pts" : "%"}`);
}
const interval = (form: string, range: number[]) => range.map((v) => effect(form, v)).join(" to ");

function Table({ number, title, head, rows, note }: { number: number; title: string; head: ReactNode[]; rows: ReactNode[][]; note?: ReactNode }) {
  return (
    <div className="wp-table" id={`table-${number}`}>
      <p className="wp-table-title"><b>Table {number}.</b> {title}</p>
      <div className="wp-scroll">
        <table>
          <thead><tr>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, k) => <td key={k}>{c}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {note && <p className="wp-note">{note}</p>}
    </div>
  );
}
const Cite = ({ n }: { n: number }) => <>{"\u2060"}<a className="wp-cite" href={`#ref-${n}`} aria-label={`Reference ${n}`}>[{n}]</a></>;
const Formula = ({ n, children }: { n: number; children: ReactNode }) => <div className="wp-formula"><span>{children}</span><span aria-label={`Equation ${n}`}>({n})</span></div>;

const CONTESTS = [["CQ WW CW", "2008–2025", 18, 147363, 33696], ["CQ WW SSB", "2008–2025", 18, 177955, 57052], ["CQ WPX CW", "2008–2026", 19, 91067, 25021], ["CQ WPX SSB", "2008–2026", 19, 129971, 47379],
  ["ARRL DX CW", "2010–2026", 17, 79796, 20830], ["ARRL DX SSB", "2010–2026", 17, 71664, 26478], ["IARU HF", "2010–2026", 17, 81306, 30231], ["WAE CW", "2014–2025", 12, 15184, 5820], ["WAE SSB", "2014–2025", 12, 13265, 6534],
  ["All Asian CW", "2024–2025", 2, 3560, 2666], ["All Asian SSB", "2024–2025", 2, 2707, 2114], ["9A DX", "2023–2025", 3, 4610, 3154]] as const;
const EFFECTS: Record<string, string> = {
  quit: "Some operators step back", keen: "Activity varies", form: "Form varies", push: "Everyone enters more", tide: "Shared drift", steady: "Consistent operators vary less",
};
const { coverage, calibration, miss, confidence, fluxTrend } = results;

export default function ForecastPaper() {
  return (
    <div className="n4-home wp">
      <a className="n4-skip" href="#content">Skip to content</a>
      <SiteHeader home="/" />
      <main id="content" className="n4-container" tabIndex={-1}>
        <header className="wp-title">
          <p className="wp-series"><a href="/#whitepapers">Whitepapers</a> / No. 1</p>
          <h1>Who will qualify for WRTC 2030?</h1>
          <p className="wp-subtitle">Measured odds from 18 years of contest results</p>
          <p className="wp-by"><b>Max Freedman, N4ML</b><br />Version 1.0, 22 December 2026. Not peer reviewed.</p>
          <div className="wp-actions">
            <button type="button" onClick={() => window.print()}>Print or save as PDF</button>
            <a href={REPO}>Code</a><a href="/projects/wrtc2030/">Try the simulator</a>
          </div>
        </header>

        <div className="wp-body">
          <nav className="wp-contents" aria-label="Contents"><b>Contents</b><ol>{SECTIONS.map(([id, name]) => <li key={id}><a href={`#${id}`}>{name}</a></li>)}</ol></nav>
          <article>
            <section id="abstract" className="wp-abstract">
              <h2>Abstract</h2>
              <p><b>Background.</b> The World Radiosport Team Championship (WRTC) picks most team leaders by their ten best contest results over two years, compared within 29 areas. Operators must choose contests and categories without knowing what a place will cost.</p>
              <p><b>Methods.</b> I scored 818,448 official results from 2008 to 2026 under the 2030 rules and used them to model winning scores, operator strength, the cost of low power and the behavior of rivals. The rival model was tuned on cycles through 2020 and graded on 5,800 forecasts from 2021 to 2026. Tests resample whole areas or operators, and ten comparisons share one Holm correction.</p>
              <p><b>Results.</b> The model reduced log loss by 9% compared with predicting qualification from the previous cycle&rsquo;s ranking alone (95% interval 3% to 14%, adjusted <i>p</i> = 0.011). The predicted 80% range contained the qualifying total in 88% of cases. Operators switching to low power retained 54% to 71% of their high-power score, depending on region and mode. At half the area&rsquo;s best score, the planner offered no clear advantage over always using low power.</p>
              <p><b>Conclusion.</b> Contest history helps estimate both the competition for a place and the points a plan might earn. Personal odds depend heavily on how well an operator&rsquo;s record reflects a full effort. The study cannot predict how operators will adapt to the 2030 rules.</p>
              <p className="wp-keywords"><b>Keywords:</b> amateur radio, contesting, WRTC, probabilistic forecasting, calibration, Monte Carlo simulation</p>
            </section>

            <section id="introduction">
              <h2>1. Introduction</h2>
              <p>WRTC 2030 qualification compares operators within 29 areas. A result earns points for how close it came to the area&rsquo;s best score in that category, multiplied by the contest&rsquo;s value and a category weight. The ten best results count.<Cite n={1} /> The total needed for a place is unknown until the last contest is scored.</p>
              <p>An operator choosing between high and low power faces a trade-off. Low power usually reduces the contest score, but it can also lower the score used for comparison. To find out which choice gives the operator a better chance of qualifying, I simulate two years of contests for the operator and the rest of the field. I evaluate the approach with four questions.</p>
              <ol>
                <li>Do the simulated odds for rivals match what happens, and do they beat simpler methods?</li>
                <li>How well can the total needed for a place be forecast?</li>
                <li>How much score does low power cost the same operator?</li>
                <li>Does choosing categories by forecast earn more points than a fixed habit?</li>
              </ol>
            </section>

            <section id="data">
              <h2>2. Data</h2>
              <p>The data are official results published by contest sponsors, one row per operator and entry, so a multi-operator entry appears once for each operator. Each result was assigned to an area and scored under version 1.01 of the 2030 rules. Monthly 10.7 cm solar flux comes from NOAA.<Cite n={2} /></p>
              <Table number={1} title="Results by contest" head={["Contest", "Years", "Editions", "Results", "Operators"]}
                rows={[...CONTESTS.map(([name, years, editions, n, operators]) => [name, years, editions, whole(n), whole(operators)]), [<b key="t">All</b>, "2008–2026", "", <b key="n">818,448</b>, <b key="o">95,734</b>]]}
                note="Operators who entered several contests are counted once in the total. All Asian and 9A DX have too few years for the rival tests and are left out of them." />
              <p>Some older editions were never published in a usable form. Operators are identified by callsign, so someone who changed callsigns can appear as two people.</p>
            </section>

            <section id="methods">
              <h2>3. Methods</h2>
              <h3>3.1 Winning scores</h3>
              <p>For each contest, region and power level, I regressed the log of the area&rsquo;s top scores on log solar flux, comparing each area with itself and allowing for a trend and the 2020 and 2021 seasons. Past top scores are then moved to the flux expected for the coming contest:</p>
              <Formula n={1}><i>Ŝ</i> = exp( Σ<sub>k</sub> <i>w<sub>k</sub></i> [ ln <i>S<sub>k</sub></i> + <i>b</i> ln(<i>F</i> / <i>F<sub>k</sub></i>) ] ), &nbsp; <i>w<sub>k</sub></i> ∝ 0.8<sup>age</sup></Formula>
              <p>Here <i>S<sub>k</sub></i> is a past top score, <i>F<sub>k</sub></i> its flux and <i>b</i> the fitted exponent. The model then gives 70% weight to this figure and 30% to the region&rsquo;s usual gap between categories.</p>

              <h3>3.2 Operator strength</h3>
              <p>Strength is a high-power score as a share of the area&rsquo;s best. For 30,867 operator-cycles by 7,985 operators, a robust linear regression<Cite n={3} /> predicts log strength over the next two years from the last four: top results, recent results, team results and how many of each. Outcomes are the average of the best two thirds of results, for operators with at least eight. There are six models, one for each range of solo results on record.</p>

              <h3>3.3 The cost of low power</h3>
              <p>Comparing low-power operators with high-power ones mixes skill with power. I instead followed operators who changed power in the same contest and area within two years, and subtracted the median change among those who did not:</p>
              <Formula n={2}>ln(share kept) = median( Δ ln <i>S</i> | switched ) − median( Δ ln <i>S</i> | stayed )</Formula>
              <p>Moves down and moves back up give two separate estimates of the same quantity, with the sign reversed for moves up. Agreement between them is a check on the method.</p>

              <h3>3.4 How often rivals enter and how well they score</h3>
              <p>A rival who has more time for radio may enter several extra contests in the same season. A station upgrade may lift scores across the whole cycle. To capture these patterns, I draw contest results from each rival&rsquo;s last four years and let two factors vary across simulated cycles. Activity <i>A</i> changes how often the rival enters. Form <i>Q</i> scales the scores they earn.</p>
              <Formula n={3}><i>P</i>(enter) = 1 − (1 − <i>c</i>)<sup>1.3<i>A</i></sup>, &nbsp; <i>A</i> = <i>R</i> exp(3<i>τ</i> + 1.3<i>uz</i><sub>1</sub>), &nbsp; <i>Q</i> = exp(<i>τ</i> + 0.6<i>uz</i><sub>2</sub>)</Formula>
              <p>The usual chance of entering is <i>c</i>. The shared drift <i>τ</i> has standard deviation 0.1, and <i>z</i><sub>1</sub> and <i>z</i><sub>2</sub> are standard normal draws. With probability 0.35<i>u</i> an operator steps back and <i>R</i> = 0.15; otherwise <i>R</i> = 1. The factor <i>u</i> is the square root of the share of contests an operator skipped, so consistent operators vary less. The settings had the lowest log loss of 72 combinations tried on the cycles from 2015 to 2020.</p>

              <h3>3.5 Your odds and confidence</h3>
              <p>A plan takes the best-paying category in each contest and fills a chosen number of contests with the highest forecasts. One thousand simulated seasons then apply every limit in the rules. The odds are the share of seasons in which the plan beats the total needed. I define confidence as</p>
              <Formula n={4}>confidence = 100% − ( <i>q</i><sub>0.9</sub> − <i>q</i><sub>0.1</sub> )</Formula>
              <p>where <i>q</i> are quantiles of the odds over 25 combinations of strength and low-power skill, spread by the errors measured in this paper. This is a measure of how steady the odds are. It is not a statistical confidence level.</p>

              <h3>3.6 Evaluation</h3>
              <Table number={2} title="Which years fitted each part, and which graded it" head={["Part", "Fitted on", "Graded on"]} rows={[
                ["Rival settings", "2015–2020", "2021–2026"], ["Operator strength", "Outcomes through 2020", "Outcomes 2022–2026"], ["Category and season plans", "Results through 2024", "2025–2026"], ["Low-power cost", "2008–2026", "Agreement of the two directions"]]} />
              <p>Rival odds are graded by log loss and the Brier score,<Cite n={4} /> both of which reward honest probabilities.<Cite n={5} /> Log loss is the average of −ln(<i>p</i>) for those who took a place and −ln(1 − <i>p</i>) for those who did not, with <i>p</i> held between 0.002 and 0.995. A calibration slope<Cite n={6} /> of 1 means the odds are neither too bold nor too timid.</p>
              <p>I compare the forecasts with three alternatives. The simplest assigns everyone the same probability. The second uses only the previous cycle&rsquo;s rank, with a logistic regression fitted on the tuning years. The third draws results from each rival&rsquo;s record but keeps their entry probabilities and form fixed across cycles. Individual contests still vary. This last comparison tests whether modeling changes across a whole cycle improves the forecasts.</p>

              <h3>3.7 Statistical tests</h3>
              <p>Rivals in one area compete for the same places, and test cycles overlap. Treating 5,800 forecasts as independent would overstate the evidence. The area is therefore the unit of analysis (<i>n</i> = 29), or the operator where results are individual.</p>
              <ul>
                <li><b>Null hypothesis:</b> the two methods being compared are equally good.</li>
                <li><b><i>p</i>-values:</b> two-sided sign-flip tests with 100,000 draws. The test of low-power records compares spreads, so it uses a bootstrap standard error and a normal approximation.</li>
                <li><b>Intervals:</b> 95% percentile bootstrap, resampling whole areas or operators 2,000 to 10,000 times.</li>
                <li><b>Multiple comparisons:</b> Holm&rsquo;s method<Cite n={7} /> across the ten comparisons in Table 3, at a 5% significance level.</li>
              </ul>
              <p>These tests were chosen after the main results were known and were not preregistered. The <i>p</i>-values describe how surprising the data would be if there were no difference. They do not give the probability that a claim is true.<Cite n={8} /></p>
            </section>

            <section id="results">
              <h2>4. Results</h2>
              <Table number={3} title="The ten comparisons" head={["Claim", "Effect", "95% interval", <i key="n">n</i>, <i key="p">p</i>, <>Holm <i>p</i></>, "Significant"]}
                rows={results.tests.map((t) => [t.claim, effect(t.form, t.effect), interval(t.form, t.interval), `${whole(t.n)} ${t.unit}`, pValue(t.p), pValue(t.holm), t.holm < .05 ? <b key="s">Yes</b> : "No"])}
                note="Negative percentages are reductions in error or spread. The last two rows are WRTC points a contest. With 100,000 draws, sign-flip p-values below 0.0001 are not told apart." />

              <h3>4.1 Odds for rivals</h3>
              <p>In one group of 44 forecasts, the average predicted chance of qualifying was 68%. Operators qualified in 34 of those cases (77%). Figure 1 shows how closely the forecasts matched outcomes across the full range of odds. The top band contains only seven forecasts, so a single outcome changes the observed rate by about 14 percentage points.</p>
              <p>Allowing activity and form to vary across cycles reduced log loss by 17% compared with keeping them fixed (95% interval 11% to 22%, adjusted <i>p</i> = 0.002).</p>
              <Table number={4} title="Accuracy of rival odds, 2021 to 2026" head={["Method", "Log loss", "Brier score"]} rows={results.models.map(([name, loss, brier]) => [name === "Variable activity and form" ? <b key="b">{name}</b> : name, Number(loss).toFixed(4), Number(brier).toFixed(4)])}
                note="Lower is better. 5,800 forecasts in 145 area cycles. Of the 250 places, 17 went to operators who were not among the rivals tracked." />
              <Calibration />
              <p>The calibration slope was {calibration.ours.slope.toFixed(2)} (95% interval {calibration.ours.slope_interval.map((v) => v.toFixed(2)).join(" to ")}), consistent with a slope of 1 (<i>p</i> = {calibration.ours.p.toFixed(2)}). Given a randomly selected qualifier and nonqualifier, the model assigned higher odds to the qualifier {(results.auc.ours * 100).toFixed(0)}% of the time.</p>

              <h3>4.2 The total needed</h3>
              <Totals />
              <p>The model predicted the qualifying total with a root mean square error of {whole(miss.ours)} points. Using the previous cycle&rsquo;s total gave an error of {whole(miss.last)} points. Holding activity and form fixed gave an error of {whole(miss.first)} points. The difference between the two simulations fell short of statistical significance after correction (adjusted <i>p</i> = 0.054).</p>
              <p>Allowing activity and form to vary made the biggest difference to the forecast range. The share of qualifying totals inside the predicted 80% range rose from {(coverage.first.share * 100).toFixed(0)}% to {(coverage.ours.share * 100).toFixed(0)}% (95% interval {coverage.ours.interval.map((v) => `${(v * 100).toFixed(0)}%`).join(" to ")}). The range was slightly too wide, covering more than the intended 80% (<i>p</i> = {coverage.ours.p.toFixed(3)}).</p>

              <h3>4.3 Operator strength</h3>
              <p>In later years the regression explained {(results.strength.r2 * 100).toFixed(0)}% of the variance in log strength among operators with a solo record. Its average error was 7% smaller than carrying forward past results. Even so, one operator&rsquo;s forecast is loose unless the record is long.</p>
              <Table number={5} title="Forecast error by length of record" head={["Solo results in four years", "Operator-cycles", "Median error (log)", "Spread (log)", "Typical factor either way"]}
                rows={results.byResults.map(([low, high, n, bias, spread]) => [low === high ? "None" : high > 100 ? "More than 20" : `${low} to ${high}`, whole(n), points(bias, 2), spread.toFixed(2), `${Math.exp(spread).toFixed(1)}×`])}
                note="Spread is half the distance from the 16th to the 84th percentile. Positive median errors mean operators did better than forecast." />
              <Spread />
              <p>A record also speaks mainly for the power level it was made on. Spread was 35% smaller when past and future power matched than when they did not.</p>

              <h3>4.4 The cost of low power</h3>
              <LowPower />
              <p>Low power kept between 54% (mixed mode, North America) and 71% (CW, Europe) of a high-power score. The two directions agreed: none of the nine gaps was significant after correction, and the largest was SSB outside North America and Europe (70% against 62%, <i>p</i> = 0.04 alone, 0.40 corrected).</p>
              <p>I found no trend with solar flux on CW (slope {points(fluxTrend.cw.slope, 2)}, {fluxTrend.cw.interval.map((v) => points(v, 2)).join(" to ")}, <i>p</i> = {fluxTrend.cw.p.toFixed(2)}) or SSB ({points(fluxTrend.ssb.slope, 2)}, {fluxTrend.ssb.interval.map((v) => points(v, 2)).join(" to ")}, <i>p</i> = {fluxTrend.ssb.p.toFixed(2)}), over 18 years.</p>

              <h3>4.5 Choosing categories</h3>
              <Table number={6} title="Average points a contest, 609 area contests in 2025 and 2026" head={["Strength", "Always high power", "Always low power", "Planner", "Hindsight", "Planner − high", "Planner − low"]}
                rows={results.choices.map((c) => [`${c.strength}%`, whole(c.means.SO_HP), whole(c.means.SO_LP), <b key="p">{whole(c.means.planner)}</b>, whole(c.means.hindsight),
                  ...[c.SO_HP, c.SO_LP].map((d, i) => <span key={i}>{points(d.effect)} <small>({d.interval.map((v) => points(v)).join(" to ")})</small></span>)])}
                note="Unassisted single operator in both fixed habits. Strength is a share of the area’s best high-power score, and is assumed known." />
              <p>The planner is not best at every level. At half the area&rsquo;s best it earned 167 more points a contest than high power, but 9 fewer than always running low power. At 95%, high power beat it by 22. Its value is in avoiding the wrong habit: it stayed within 22 to 46 points of hindsight at every level tested, while high power fell 288 short at 30% strength and low power 82 short at 95%.</p>

              <h3>4.6 Whole seasons</h3>
              <Table number={7} title="Season totals, average of 36 areas and sub-areas" head={["Strength", "Forecast", "Actual", "Difference", "95% interval", <i key="p">p</i>, "Scatter between areas"]}
                rows={results.seasons.map((s) => [`${s.strength}%`, whole(s.forecast), whole(s.actual), points(s.effect), s.interval.map((v) => points(v)).join(" to "), pValue(s.p), `±${whole(s.scatter)}`])}
                note="Differences and tests group sub-areas into the 29 areas. Actual totals use real top scores, with the simulator’s own contest-to-contest scatter." />
              <p>Average forecasts were close for operators from 30% to 70%. At 90% strength the model was too low by about 90 points, a small but statistically clear bias. Single areas miss by much more than the average.</p>

              <h3>4.7 How sensitive are personal odds to strength?</h3>
              <p>Across {confidence.n} operators drawn from all 29 areas, the mean confidence score was {confidence.ours.toFixed(0)}%. By equation 4, that corresponds to an average gap of {(100 - confidence.ours).toFixed(0)} percentage points between the low and high estimates of qualification odds. The measured spread in strength on a log scale ranged from 35% for strong operators with long records to 95% for those with only one or two solo results.</p>
            </section>

            <section id="robustness">
              <h2>5. Robustness</h2>
              <p>To see which parts of the rival model matter, I removed one at a time and graded the rest on 2021 to 2026.</p>
              <Table number={8} title="The rival model with one effect removed" head={["Removed", "Log loss", "Change", "95% interval", <i key="p">p</i>, "Total missed by", "Range coverage"]}
                rows={[[<b key="n">Nothing</b>, results.models[3][1], "", "", "", whole(miss.ours), `${(coverage.ours.share * 100).toFixed(0)}%`],
                  ...results.ablation.map((a) => [EFFECTS[a.name], a.logLoss.toFixed(4), points(a.change * 100, 1) + "%", a.interval.map((v) => points(v * 100, 1) + "%").join(" to "), pValue(a.p), whole(a.miss), `${(a.covered * 100).toFixed(0)}%`])]}
                note="Positive changes mean the model got worse without that effect. These p-values are exploratory and uncorrected." />
              <p>Varying form and steadier regulars carry most of the gain. Varying activity and shared drift add little to the odds. Raising everyone&rsquo;s entry rate made the odds slightly worse in the graded years, although it improved the forecast total from 932 to 887. I kept the settings chosen on the tuning years. Changing them now would use up the test years.</p>
            </section>

            <section id="limitations">
              <h2>6. Limitations</h2>
              <ul>
                <li><b>The rules may change behavior.</b> Past rivals were not chasing the 2030 rules. If many move to low power, those marks will rise and everyone&rsquo;s odds will fall. This is the largest untested risk.</li>
                <li><b>The test years were seen.</b> One effect, steadier regulars, was added after a first look at the graded years, though the same pattern was present in the tuning years. The best model tuned without it had a log loss of 0.103, against 0.102 with it. Its <i>p</i>-value in Table 8 is therefore optimistic.</li>
                <li><b>One era.</b> The five test cycles overlap and cover a single stretch of history, including the pandemic&rsquo;s aftermath. Resampling areas does not capture how a different era might behave.</li>
                <li><b>Observational data.</b> Operators choose when to change power. I remove yearly drift but not reasons such as a new station or a planned casual effort.</li>
                <li><b>Strength includes casual entries.</b> A committed season may beat a forecast based on what someone usually does.</li>
                <li><b>Large samples find small effects.</b> With thousands of operators, a tiny <i>p</i>-value says little about importance. The effect and its interval matter more.</li>
                <li><b>Not finding a difference is not proof of none.</b> This applies to the agreement of the two power directions, the flux trends and the season totals.</li>
                <li><b>The full forecast is untested.</b> Its parts were graded separately. Nobody has yet followed the planner through a cycle.</li>
              </ul>
            </section>

            <section id="conclusion">
              <h2>7. Conclusion</h2>
              <p>In historical contests, an operator&rsquo;s recent scores and participation predicted qualification more accurately than rank alone. Allowing rivals to have stronger or weaker seasons helped explain why the points needed for a place varied so much from cycle to cycle.</p>
              <p>For operators scoring less than about three quarters of their area&rsquo;s best, the lower comparison score on low power often outweighed the loss of contest points. Near the top of the field, high power was more competitive. An operator can use the <a href="/projects/wrtc2030/">simulator</a> to compare those choices across a plausible range of personal strength. A plan that works across that range is a better guide than a single estimate of the odds.</p>
            </section>

            <section id="statements">
              <h2>Statements</h2>
              <h3>Data and code</h3>
              <p>All scripts are in the <a href={REPO}>study folder on GitHub</a>, including the one that produces every <i>p</i>-value and interval here. The dataset is about 120 MB and is not redistributed. A script downloads it from the sponsors, whose later revisions can shift the numbers slightly.</p>
              <h3>Use of AI</h3>
              <p>Claude, an AI model made by Anthropic, wrote the analysis code, ran the tests and drafted this paper for the author.</p>
              <h3>Competing interests</h3>
              <p>The author built the simulator, competed at WRTC 2026 as MB4X and enters contests studied here. The author also works for ARRL, which sponsors three of the twelve contests.</p>
              <h3>Cite this paper</h3>
              <p className="wp-citation">Freedman, M. (2026). <i>Who will qualify for WRTC 2030? Measured odds from 18 years of contest results</i> (N4ML Whitepaper No. 1, version 1.0). {LINK}</p>
            </section>

            <section id="references">
              <h2>References</h2>
              <ol className="wp-references">
                <li id="ref-1">WRTC 2030. <a href="https://www.wrtc2030.hr/competition/selection-rules/">Selection Rules</a>, version 1.01.</li>
                <li id="ref-2">NOAA Space Weather Prediction Center. <a href="https://www.swpc.noaa.gov/products/solar-cycle-progression">Solar cycle progression</a>.</li>
                <li id="ref-3">Huber, P. J. (1964). Robust estimation of a location parameter. <i>Annals of Mathematical Statistics</i>, 35(1), 73–101.</li>
                <li id="ref-4">Brier, G. W. (1950). Verification of forecasts expressed in terms of probability. <i>Monthly Weather Review</i>, 78(1), 1–3.</li>
                <li id="ref-5">Gneiting, T., &amp; Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. <i>Journal of the American Statistical Association</i>, 102(477), 359–378.</li>
                <li id="ref-6">Cox, D. R. (1958). Two further applications of a model for binary regression. <i>Biometrika</i>, 45(3/4), 562–565.</li>
                <li id="ref-7">Holm, S. (1979). A simple sequentially rejective multiple test procedure. <i>Scandinavian Journal of Statistics</i>, 6(2), 65–70.</li>
                <li id="ref-8">Wasserstein, R. L., &amp; Lazar, N. A. (2016). The ASA statement on <i>p</i>-values: context, process, and purpose. <i>The American Statistician</i>, 70(2), 129–133.</li>
              </ol>
              <p>Contest results: <a href="https://cqww.com/scorescw.htm">CQ WW</a>, <a href="https://cqwpx.com/scorescw.htm">CQ WPX</a>, <a href="https://contests.arrl.org/">ARRL DX and IARU HF</a>, <a href="https://dxhf2.darc.de/~waecwlog/arch_res.cgi?form=referat&amp;lang=en">WAE</a>, <a href="https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx_results_eng.html">All Asian</a>, <a href="https://9adx-contest.com/index.php">9A DX</a>. Callsign locations: <a href="https://www.country-files.com/">Country Files</a>.</p>
            </section>
          </article>
        </div>
      </main>
      <footer className="n4-footer"><div className="n4-container n4-footer-inner"><span>© 2026 Max Freedman · N4ML</span><a href="/#whitepapers">All whitepapers</a></div></footer>
    </div>
  );
}
