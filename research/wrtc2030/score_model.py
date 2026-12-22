"""Fit the winning-score model: solar exponents, usual category gaps and forecast error.

Writes data/score-model-<year>.json. `--through 2024` hides later results, which the 2025-26 tests need.
"""
import argparse
import collections
import json
import math

import numpy as np

from common import DATA, MONTH, SOLO, database, flux, region

parser = argparse.ArgumentParser()
parser.add_argument("--through", type=int, default=2026)
last = parser.parse_args().through
FLUX = flux()
db = database()


def at(family, year):
    return FLUX.get(f"{year}-{MONTH[family]}", -1)


raw = collections.defaultdict(list)
for f, y, q, s, t, r in db.execute("SELECT family, year, qa, sub_area, tier, raw_score FROM results WHERE raw_score > 0"):
    if t in SOLO and y <= last:
        raw[f, f"{q}/{s or ''}", t[-2:], y].append(r)
top = {k: np.mean(np.log(sorted(v)[-3:])) for k, v in raw.items() if len(v) >= 8}
marks = {}
for f, y, a, s in db.execute("SELECT family, year, area, scores FROM maxima"):
    for t, v in json.loads(s).items():
        if v and a != "/" and y <= last:
            marks[f, a, t, y] = math.log(v)


def fit(choose):
    """Exponent on flux and its year-clustered error, within area, with a trend and a 2020-21 effect."""
    units = collections.defaultdict(list)
    for (f, a, g, y), v in top.items():
        if choose(f, a, g) and at(f, y) > 0:
            units[f, a, g].append((y, math.log(at(f, y) / 100), v))
    X, Y, C = [], [], []
    for unit in units.values():
        if len(unit) < 8:
            continue
        m = np.array([[x, (y - 2016) / 10, float(y in (2020, 2021)), v] for y, x, v in unit])
        m -= m.mean(0)
        X += m[:, :3].tolist()
        Y += m[:, 3].tolist()
        C += [y for y, _, _ in unit]
    if len(Y) < 20:
        return None
    X, Y, C = np.array(X), np.array(Y), np.array(C)
    A = np.linalg.pinv(X.T @ X)
    b = A @ X.T @ Y
    e = Y - X @ b
    B = sum(np.outer(X[C == c].T @ e[C == c], X[C == c].T @ e[C == c]) for c in set(C))
    return round(float(b[0]), 2), round(float((A @ B @ A)[0, 0] ** .5), 2)


solar, typical, gaps = {}, {}, collections.defaultdict(list)
for r in ("NA", "EU", "DX"):
    for g in ("HP", "LP"):
        pool = {m: fit(lambda F, a, G: F.endswith(m) and G == g and region(a) == r) for m in ("cw", "ssb")}  # noqa: B023
        for f in MONTH:
            own = fit(lambda F, a, G: F == f and region(a) == r and G == g)  # noqa: B023
            prior = np.mean([pool[m][0] for m in pool]) if f in ("9adx", "iaru-hf") else pool[f.split("-")[1]][0]
            w = .15**2 / (.15**2 + own[1]**2 + .1**2) if own else 0
            solar.setdefault(f, {}).setdefault(r, {})[g] = round(float(max(0, w * (own[0] if own else 0) + (1 - w) * prior)), 2)
for (f, a, t, y), v in marks.items():
    if y >= 2019 and t in SOLO and (f, a, "SOA_HP", y) in marks:
        gaps[f, region(a), t].append(v - marks[f, a, "SOA_HP", y])
for (f, r, t), v in gaps.items():
    typical.setdefault(f, {}).setdefault(r, {})[t] = round(float(math.exp(np.median(v))), 3)

misses = collections.defaultdict(list)
for year in range(last - 2, last + 1):
    for (f, a, t, y), v in marks.items():
        if y != year or t not in SOLO:
            continue
        past = [q for q in range(year - 4, year) if (f, a, t, q) in marks and at(f, q) > 0]
        if len(past) >= 2:
            forecast = [marks[f, a, t, q] + solar[f][region(a)][t[-2:]] * math.log(at(f, year) / at(f, q)) for q in past]
            misses[region(a), t].append(v - np.average(forecast, weights=[.8 ** (year - q) for q in past]))
error = {}
for (r, t), v in misses.items():
    error.setdefault(r, {})[t] = round(float(1.4826 * np.median(np.abs(v))), 2)
    print(r, t, "error", error[r][t], "from", len(v))
(DATA / f"score-model-{last}.json").write_text(json.dumps({"solar": solar, "typical": typical, "error": error}))
