"""Predict an operator's next two years from the past four. Fitted on cycles through 2020, graded from 2021.

Writes data/strength.json, which goes into services/wrtc2030/data/model.json.
"""
import collections
import json
import math

import numpy as np

from common import DATA, MODEL, MONTH, flux, mode, region, rows

KEEPS = {"cw": .69, "ssb": .62, "mixed": .58}  # World averages from low_power.py.
ENOUGH = 8  # Solo results needed in the next two years to say what someone's strength was.
BINS = [(0, 0), (1, 2), (3, 5), (6, 10), (11, 20), (21, 999)]
FLUX = flux()
results = list(rows())
best = {(f, q, s, y): math.log(b) for f, y, _, _, q, s, *_, b in results}


def lnflux(f, y):
    return math.log(FLUX.get(f"{y}-{MONTH[f]}", 100))


# One year's best score is noisy, so outcomes are measured against a smoothed one.
usual = {}
for (f, q, s, y) in best:
    slope = MODEL["solar"][f][region(q)]["HP"]
    near = [(best[f, q, s, z] + slope * (lnflux(f, y) - lnflux(f, z)), .8 ** abs(z - y)) for z in range(y - 3, y + 4) if (f, q, s, z) in best]
    usual[f, q, s, y] = sum(v * w for v, w in near) / sum(w for _, w in near)
solo, team = collections.defaultdict(list), collections.defaultdict(list)
for f, y, o, c, q, s, t, m, r, sh, p, b in results:
    if m:
        team[o].append((y, max(-7, math.log(r / b))))
    else:
        power = math.log(KEEPS[mode(f)]) if t.endswith("LP") else 0
        solo[o].append((y, max(-7, math.log(r) - usual[f, q, s, y] - power), f, max(-7, min(.3, math.log(r / b) - power))))


def upper(v):
    """Mean of the best two thirds."""
    return float(np.mean(sorted(v, reverse=True)[:max(1, math.ceil(len(v) * 2 / 3))]))


def features(past, teams, year):
    v = [x[3] for x in past]
    recent = [x[3] for x in past if x[0] > year - 2]
    top = upper(v) if v else 0
    return [1, top, upper(recent) if recent else top, max(v, default=0), max((x[1] for x in teams), default=0), float(bool(teams)),
            math.log1p(len(teams)), math.log1p(len(v)), math.log1p(len(recent))]


cycles = []
for year in range(2012, 2025):
    for o, v in solo.items():
        future = [x for x in v if year < x[0] <= year + 2]
        if len(future) >= ENOUGH:
            past = [x for x in v if year - 4 < x[0] <= year]
            cycles.append((year, o, past, future, features(past, [x for x in team.get(o, []) if year - 4 < x[0] <= year], year)))
X = np.array([c[4] for c in cycles])
Y = np.array([upper([x[1] for x in c[3]]) for c in cycles])
N = np.array([len(c[2]) for c in cycles])
C = np.array([c[0] for c in cycles])
train, test = C <= 2018, C >= 2021
print(len(cycles), "operator-cycles by", len({c[1] for c in cycles}), "operators")


def robust(A, y):
    """Huber regression with a small ridge penalty."""
    w = np.ones(len(y))
    for _ in range(15):
        G = (A * w[:, None]).T
        b = np.linalg.solve(G @ A + 2 * np.eye(A.shape[1]), G @ y)
        e = y - A @ b
        w = np.minimum(1, 1.5 * 1.48 * np.median(abs(e)) / np.maximum(1e-6, abs(e)))
    return b


def spread(z):
    return float((np.quantile(z, .84) - np.quantile(z, .16)) / 2)


P, coef, sd = np.zeros(len(Y)), [], []
for lo, hi in BINS:
    here = (N >= lo) & (N <= hi)
    b = robust(X[train & here], Y[train & here])
    P[here] = X[here] @ b
    e = (Y - P)[test & here]
    coef.append([round(float(c), 3) for c in b])
    sd.append(round(spread(e), 2))
    print(f"{lo}-{hi} past results: bias {np.median(e):+.2f}, spread {sd[-1]:.2f}, from {len(e)}")
for lo, hi in ((.05, .15), (.15, .3), (.3, .5), (.5, 2)):
    e = (Y - P)[test & (N > 10) & (np.exp(P) >= lo) & (np.exp(P) < hi)]
    print(f"over 10 results and forecast strength {lo}-{hi}: spread {spread(e):.2f}, from {len(e)}")

# Do operators who are better on CW stay better on CW?
offsets = []
for (year, _, past, future, _), forecast in zip(cycles, P):
    for m in ("cw", "ssb"):
        after, before = [x[1] for x in future if x[2].endswith(m)], [x[3] for x in past if x[2].endswith(m)]
        if len(after) >= 3 and past:
            offsets.append((year, upper(after) - forecast, np.mean(before) - np.mean([x[3] for x in past]) if before else 0, len(before)))
A = np.array(offsets)
fit, held = A[:, 0] <= 2018, A[:, 0] >= 2021
shift = A[:, 2] * A[:, 3] / (A[:, 3] + 2)
gain = float(shift[fit] @ A[fit, 1] / (shift[fit] @ shift[fit]))
print(f"mode offset: gain {gain:.2f}, held-out spread {spread(A[held, 1]):.3f} without it, {spread(A[held, 1] - gain * shift[held]):.3f} with it")
(DATA / "strength.json").write_text(json.dumps({"bins": [b[1] for b in BINS], "coef": coef, "sd": sd, "mode": {"gain": round(gain, 2), "prior": 2}}))
(DATA / "strength-tests.json").write_text(json.dumps([
    [c[1], c[0], len(c[2]), c[4][1], float(p), float(y)] for c, p, y in zip(cycles, P, Y) if c[0] >= 2021]))
