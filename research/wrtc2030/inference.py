"""Significance tests and intervals for the whitepaper. Run the other scripts first.

Results inside one area, or by one operator, are not independent, so whole areas or operators are the unit throughout.
p-values are two-sided sign-flip tests; intervals are percentile bootstraps. Writes the numbers the whitepaper shows to
components/whitepapers/results.json.
"""
import json
import math

import numpy as np

from common import DATA, REPO

rng = np.random.default_rng(2030)
FLIPS, DRAWS = 100_000, 10_000


def load(name):
    return json.loads((DATA / f"{name}.json").read_text())


def grouped(keys, *columns):
    """Sums of each column by group."""
    _, index = np.unique(np.array(keys, dtype=str), return_inverse=True)
    return [np.bincount(index, weights=np.asarray(c, dtype=float)) for c in columns]


def sign_flip(diff):
    """Two-sided p for 'the difference is zero', flipping the sign of whole groups."""
    seen, hits = abs(diff.sum()), 0
    for _ in range(20):
        signs = rng.integers(0, 2, (FLIPS // 20, len(diff)), dtype=np.int8) * 2 - 1
        hits += int((abs(signs @ diff) >= seen * (1 - 1e-12)).sum())
    return (hits + 1) / (FLIPS + 1)


def bootstrap(stat, *columns, draws=DRAWS):
    """95% interval for stat(columns), resampling whole groups."""
    n, out = len(columns[0]), []
    for _ in range(draws):
        pick = rng.integers(0, n, n)
        out.append(stat(*[c[pick] for c in columns]))
    return [float(v) for v in np.quantile(out, [.025, .975])]


def ratio_drop(a, b):
    return 1 - b.sum() / a.sum()


tests, checks = [], []


def compare(claim, unit, diff, effect, interval, form):
    tests.append({"claim": claim, "n": len(diff), "unit": unit, "effect": float(effect), "interval": interval, "form": form, "p": sign_flip(diff)})


# 1. Rival odds, by area.
graded = load("graded")
areas = sorted(graded["ours"])


def column(run, key):
    return np.array([run[a][key] for a in areas])


first, ours = graded["first"], graded["ours"]
cycles = column(ours, "cycles")
for key, claim in (("logLoss", "Varying activity and form improves rival odds (log loss)"), ("brier", "Varying activity and form improves rival odds (Brier score)")):
    a, b = column(first, key), column(ours, key)
    compare(claim, "areas", a - b, ratio_drop(a, b), bootstrap(ratio_drop, a, b), "less error")

# A simple rival: odds from last cycle's rank alone, fitted on the same tuning cycles.
windows = [w for w in load("windows") if w["line"] > 0]


def table(chosen):
    return np.array([[math.log((i + 1) / w["slots"]), c["call"] in w["winners"]] for w in chosen for i, c in enumerate(w["field"])]), \
        [w["qa"] for w in chosen for _ in w["field"]]


def logit(X, y):
    b = np.zeros(X.shape[1])
    for _ in range(30):
        p = 1 / (1 + np.exp(-X @ b))
        b += np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + 1e-9 * np.eye(len(b)), X.T @ (y - p))
    return b


def design(x):
    return np.column_stack([np.ones(len(x)), x, x * x])


train, _ = table([w for w in windows if w["Y"] <= 2018])
test, where = table([w for w in windows if w["Y"] >= 2020])
p_rank = 1 / (1 + np.exp(-design(test[:, 0]) @ logit(design(train[:, 0]), train[:, 1])))


def losses(p, won):
    q = np.clip(p, .002, .995)
    return -np.where(won > 0, np.log(q), np.log(1 - q)), (p - won) ** 2


base = np.full(len(test), train[:, 1].mean())
rank_loss, rank_brier = grouped(where, *losses(p_rank, test[:, 1]))
base_loss, base_brier = grouped(where, *losses(base, test[:, 1]))
a, b = rank_loss, column(ours, "logLoss")
compare("Rival odds beat last cycle’s ranking alone (log loss)", "areas", a - b, ratio_drop(a, b), bootstrap(ratio_drop, a, b), "less error")
forecasts = len(test)
models = [["Same odds for everyone", base_loss.sum() / forecasts, base_brier.sum() / forecasts],
          ["Last cycle’s ranking only", rank_loss.sum() / forecasts, rank_brier.sum() / forecasts],
          ["Fixed activity and form", column(first, "logLoss").sum() / forecasts, column(first, "brier").sum() / forecasts],
          ["Variable activity and form", column(ours, "logLoss").sum() / forecasts, column(ours, "brier").sum() / forecasts]]

# 2. Qualifying totals, by area.
rows = [r for a in areas for r in ours[a]["range"]]
a, b = column(first, "covered"), column(ours, "covered")


def gain(a, b, n):
    return (b.sum() - a.sum()) / n.sum()


compare("Varying activity and form improves coverage of the 80% range", "areas", b - a, gain(a, b, cycles), bootstrap(gain, a, b, cycles), "points of coverage")
last = np.array([sum((r[6] - r[5]) ** 2 for r in ours[a]["range"]) for a in areas], dtype=float)
b = column(ours, "miss")


def rmse_drop(a, b):
    return 1 - math.sqrt(b.sum() / a.sum())


for a, claim in ((last, "The forecast total beats assuming last cycle’s"), (column(first, "miss"), "Varying activity and form reduces error in the qualifying total")):
    compare(claim, "areas", a - b, rmse_drop(a, b), bootstrap(rmse_drop, a, b), "less error")

# 3. Strength, by operator.
strength = [r for r in load("strength-tests") if r[2] > 0]
who, naive, model = [r[0] for r in strength], np.array([abs(r[3] - r[5]) for r in strength]), np.array([abs(r[4] - r[5]) for r in strength])
a, b = grouped(who, naive, model)
compare("The strength model beats past results alone", "operators", a - b, ratio_drop(a, b), bootstrap(ratio_drop, a, b, draws=2000), "less error")
y, p = np.array([r[5] for r in strength]), np.array([r[4] for r in strength])
r2 = 1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum()

# 4. Is a low-power record a better guide to low-power results? Compare spreads, resampling operators.
record = load("low-record")
who = {o: i for i, o in enumerate(sorted({r[3] for r in record}))}
cells = {(low, g): (np.array([r[2] for r in record if r[0] == low and r[1] == g]), np.array([who[r[3]] for r in record if r[0] == low and r[1] == g]))
         for low in (True, False) for g in (0, 4)}


def weighted_spread(v, w):
    order = np.argsort(v)
    c = np.cumsum(w[order]) / w.sum()
    v = v[order]
    return (v[np.searchsorted(c, .84)] - v[np.searchsorted(c, .16)]) / 2


def mismatch(weights):
    s = {k: weighted_spread(v, weights[o]) for k, (v, o) in cells.items()}
    return 1 - (s[True, 4] + s[False, 0]) / (s[True, 0] + s[False, 4])


seen = mismatch(np.ones(len(who)))
drawn = np.array([mismatch(np.bincount(rng.integers(0, len(who), len(who)), minlength=len(who)).astype(float)) for _ in range(2000)])
tests.append({"claim": "A record at the same power level predicts better", "n": len({o for _, v in cells.values() for o in v}), "unit": "operators", "effect": float(seen),
              "interval": [float(v) for v in np.quantile(drawn, [.025, .975])], "form": "less spread", "p": math.erfc(abs(seen / drawn.std()) / math.sqrt(2)), "normal": True})

# 5. Category choice and whole seasons, by qualification area.
played = load("seasons")
choices = []
for level in (30, 50, 75, 95):
    rows_ = [c for c in played["contests"] if c["strength"] == level]
    qa = [c["area"].split("/")[0] for c in rows_]
    entry = {"strength": level, "means": {k: float(np.mean([c[k] for c in rows_])) for k in ("SOA_HP", "SO_HP", "SO_LP", "planner", "hindsight")}}
    for other in ("SO_HP", "SO_LP"):
        d, n = grouped(qa, [c["planner"] - c[other] for c in rows_], np.ones(len(rows_)))
        entry[other] = {"effect": float(d.sum() / n.sum()), "interval": bootstrap(lambda d, n: d.sum() / n.sum(), d, n), "p": sign_flip(d)}
        if level == 50:
            tests.append({"claim": f"The planner beats always running {'high' if other == 'SO_HP' else 'low'} power, at half the area’s best", "n": len(d), "unit": "areas",
                          "form": "points a contest", **entry[other]})
    choices.append(entry)
seasons = []
for level in (30, 50, 70, 90):
    s = [c for c in played["seasons"] if c["strength"] == level]
    d, f, n = grouped([c["area"].split("/")[0] for c in s], [c["actual"] - c["forecast"] for c in s], [c["forecast"] for c in s], np.ones(len(s)))
    seasons.append({"strength": level, "forecast": float(np.mean([c["forecast"] for c in s])), "actual": float(np.mean([c["actual"] for c in s])),
                    "effect": float(d.sum() / n.sum()), "interval": bootstrap(lambda d, n: d.sum() / n.sum(), d, n), "p": sign_flip(d),
                    "scatter": float(np.std([c["actual"] - c["forecast"] for c in s], ddof=1))})

# Holm's correction across every comparison above.
order, worst = sorted(range(len(tests)), key=lambda i: tests[i]["p"]), 0
for k, i in enumerate(order):
    worst = max(worst, min(1, tests[i]["p"] * (len(tests) - k)))
    tests[i]["holm"] = worst

# 6. Calibration: does anything say the forecasts are off?


def calibration(run):
    x = {a: np.array([[math.log(q / (1 - q)), won] for p, won in run[a]["odds"] for q in [min(.995, max(.002, p))]]) for a in areas}

    def line(chosen):
        d = np.vstack([x[a] for a in chosen])
        return logit(np.column_stack([np.ones(len(d)), d[:, 0]]), d[:, 1])
    fit = line(areas)
    boot = np.array([line([areas[i] for i in rng.integers(0, len(areas), len(areas))]) for _ in range(1000)])
    return {"slope": float(fit[1]), "slope_interval": np.quantile(boot[:, 1], [.025, .975]).tolist(),
            "intercept": float(fit[0]), "intercept_interval": np.quantile(boot[:, 0], [.025, .975]).tolist(),
            "p": math.erfc(abs((fit[1] - 1) / boot[:, 1].std()) / math.sqrt(2))}


def auc(run):
    d = np.array([o for a in areas for o in run[a]["odds"]])
    won, lost = d[d[:, 1] == 1, 0], np.sort(d[d[:, 1] == 0, 0])
    return float(np.mean((np.searchsorted(lost, won, "left") + np.searchsorted(lost, won, "right")) / 2) / len(lost))


coverage = {name: {"share": float(column(run, "covered").sum() / cycles.sum()), "interval": bootstrap(lambda c, n: c.sum() / n.sum(), column(run, "covered"), cycles),
                   "p": sign_flip(column(run, "covered") - .8 * cycles)} for name, run in (("first", first), ("ours", ours))}

switches = load("switches")
low_power = []
for m, r in [(m, r) for m in ("cw", "ssb", "mixed") for r in ("NA", "EU", "DX")]:
    sets = {down: [(s[3], s[4]) for s in switches if s[0] == m and s[1] == r and s[2] == down] for down in (True, False)}
    people = {o: i for i, o in enumerate(sorted({o for v in sets.values() for _, o in v}))}
    values = {k: (np.array([v for v, _ in s]), np.array([people[o] for _, o in s])) for k, s in sets.items()}

    def middle(v, w):
        order = np.argsort(v)
        return v[order][np.searchsorted(np.cumsum(w[order]), w.sum() / 2)]
    boot = []
    for _ in range(1000):
        w = np.bincount(rng.integers(0, len(people), len(people)), minlength=len(people)).astype(float)
        boot.append([middle(v, w[o]) for v, o in (values[True], values[False])])
    boot, (down, up) = np.array(boot), [float(np.median(values[k][0])) for k in (True, False)]
    low_power.append({"mode": m, "region": r, "keeps": math.exp((down + up) / 2), "interval": np.exp(np.quantile(boot.mean(1), [.025, .975])).tolist(),
                      "down": math.exp(down), "down_interval": np.exp(np.quantile(boot[:, 0], [.025, .975])).tolist(),
                      "up": math.exp(up), "up_interval": np.exp(np.quantile(boot[:, 1], [.025, .975])).tolist(),
                      "p": math.erfc(abs((down - up) / (boot[:, 0] - boot[:, 1]).std()) / math.sqrt(2)), "switches": [len(sets[True]), len(sets[False])], "operators": len(people)})
order, worst = sorted(range(9), key=lambda i: low_power[i]["p"]), 0
for k, i in enumerate(order):
    worst = max(worst, min(1, low_power[i]["p"] * (9 - k)))
    low_power[i]["holm"] = worst

flux_trend = {}
for m in ("cw", "ssb"):  # Change in ln(share kept) per ln(flux), within region and direction, resampling years.
    s = [x for x in switches if x[0] == m and x[6]]
    x, v = np.log([a[6] for a in s]), np.clip([a[3] for a in s], -3, 3)
    cell = np.unique([f"{a[1]}{a[2]}" for a in s], return_inverse=True)[1]
    for k in range(cell.max() + 1):
        x[cell == k] -= x[cell == k].mean()
        v[cell == k] -= v[cell == k].mean()
    xy, xx = grouped([a[5] for a in s], x * v, x * x)
    slope = xy.sum() / xx.sum()
    scores = grouped([a[5] for a in s], x * (v - slope * x))[0]
    flux_trend[m] = {"slope": float(slope), "interval": bootstrap(lambda a, b: a.sum() / b.sum(), xy, xx), "p": sign_flip(xy), "years": len(xy),
                     "se": float(math.sqrt((scores ** 2).sum()) / xx.sum())}

ablation = []
for name, run in graded["without"].items():
    a, b = column(run, "logLoss"), column(ours, "logLoss")
    ablation.append({"name": name, "logLoss": float(a.sum() / forecasts), "miss": math.sqrt(column(run, "miss").sum() / cycles.sum()), "covered": float(column(run, "covered").sum() / cycles.sum()),
                     "change": float(a.sum() / b.sum() - 1), "interval": bootstrap(lambda a, b: a.sum() / b.sum() - 1, a, b), "p": sign_flip(a - b)})

confidence = np.array(load("confidence"), dtype=float)
d = confidence[:, 1] - confidence[:, 0]
sure = {"n": len(d), "first": float(confidence[:, 0].mean()), "ours": float(confidence[:, 1].mean()), "higher": int((d > 0).sum()),
        "interval": bootstrap(lambda d: d.mean(), d), "p": sign_flip(d)}



def bands(run):
    odds = np.array([o for a in areas for o in run[a]["odds"]])
    cut = [(odds[:, 0] >= lo) & (odds[:, 0] < hi) for lo, hi in ((0, .05), (.05, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01))]
    return [[*odds[c].mean(0).tolist(), int(c.sum())] for c in cut]


def spread(v):
    return float((np.quantile(v, .84) - np.quantile(v, .16)) / 2)


mix = [[spread([r[2] for r in record if r[0] == low and r[1] == g]) for g in range(5)] for low in (True, False)]
by_results = []
for lo, hi in ((0, 0), (1, 2), (3, 5), (6, 10), (11, 20), (21, 999)):
    miss = np.array([r[5] - r[4] for r in load("strength-tests") if lo <= r[2] <= hi])
    by_results.append([lo, hi, len(miss), float(np.median(miss)), spread(miss)])
result = {
    "tests": tests, "models": models, "ablation": ablation, "seasons": seasons, "choices": choices, "lowPower": low_power, "fluxTrend": flux_trend,
    "coverage": coverage, "calibration": {"first": calibration(first), "ours": calibration(ours)}, "auc": {"first": auc(first), "ours": auc(ours)},
    "miss": {"last": math.sqrt(last.sum() / cycles.sum()), "first": math.sqrt(column(first, "miss").sum() / cycles.sum()), "ours": math.sqrt(column(ours, "miss").sum() / cycles.sum())},
    "strength": {"r2": float(r2), "cycles": len(strength), "operators": len({r[0] for r in strength})}, "confidence": sure,
    "bands": {"first": bands(first), "ours": bands(ours)}, "mix": mix, "byResults": by_results,
    "totals": [[round(v) for v in r[2:6]] for r in rows],
    "shape": {"areas": len(areas), "cycles": int(cycles.sum()), "forecasts": forecasts, "places": int(test[:, 1].sum())},
}


def tidy(v):
    if isinstance(v, dict):
        return {k: tidy(x) for k, x in v.items()}
    return [tidy(x) for x in v] if isinstance(v, list) else float(f"{v:.4g}") if isinstance(v, float) else v


out = REPO / "components/whitepapers/results.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(tidy(result), ensure_ascii=False, separators=(",", ":")) + "\n")
for key, value in tidy(result).items():
    if key != "totals":
        print(f"\n{key}")
        for row in value if isinstance(value, list) else [value]:
            print("  ", json.dumps(row, ensure_ascii=False))
