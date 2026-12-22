"""How much of a high-power score low power keeps, from operators who changed power.

Compares the same operator, contest and area at most two years apart, minus the median change among
operators who kept the same power. Going down and going back up should agree.
"""
import collections
import json
import math

import numpy as np

from common import DATA, MONTH, flux, mode, region, rows

rng = np.random.default_rng(1)
entries = collections.defaultdict(list)
for f, y, o, c, q, s, t, m, r, sh, p, b in rows():
    if not m:
        entries[o, f, q, s].append((y, t, math.log(r)))
pairs = collections.defaultdict(list)
for (o, f, q, _), v in entries.items():
    v.sort()
    for a, b in zip(v, v[1:]):
        if 0 < b[0] - a[0] <= 2:
            pairs[f, region(q), a[0], b[0]].append((o, a[1][-2:], b[1][-2:], a[2], b[2]))
switches = collections.defaultdict(list)
for (f, r, y1, y2), v in pairs.items():
    stay = [after - before for _, p1, p2, before, after in v if p1 == p2]
    if len(stay) < 30:
        continue
    drift = np.median(stay)
    for o, p1, p2, before, after in v:
        if p1 != p2:
            switches[mode(f), r, p1 == "HP"].append((after - before - drift, o, f, y1, y2))

FLUX = flux()
(DATA / "switches.json").write_text(json.dumps([
    [m, r, down, x[0] if down else -x[0], x[1], x[4], FLUX.get(f"{x[4]}-{MONTH[x[2]]}")] for (m, r, down), v in switches.items() for x in v]))


def median(d):
    d = np.array(d)
    return np.median(d), np.std([np.median(d[rng.integers(0, len(d), len(d))]) for _ in range(300)])


print("mode   area  going down   going up     keeps  switches")
for m in ("cw", "ssb", "mixed"):
    for r in ("NA", "EU", "DX"):
        (a, sa), (b, sb) = median([x[0] for x in switches[m, r, True]]), median([-x[0] for x in switches[m, r, False]])
        print(f"{m:6} {r:4} {math.exp(a):.2f} ± {sa:.2f}  {math.exp(b):.2f} ± {sb:.2f}  {math.exp((a + b) / 2):.2f}  "
              f"{len(switches[m, r, True])}/{len(switches[m, r, False])}")

print("\nshare kept, by solar flux in the later year")
for m in ("cw", "ssb"):
    v = np.array([(FLUX.get(f"{x[4]}-{MONTH[x[2]]}", 0), x[0] if down else -x[0])
                  for (mm, _, down), l in switches.items() if mm == m for x in l])
    for lo, hi in ((60, 80), (80, 110), (110, 150), (150, 300)):
        z = v[(v[:, 0] >= lo) & (v[:, 0] < hi), 1]
        print(f"{m:4} flux {lo}-{hi}: {math.exp(np.median(z)):.2f}  ({len(z)})")

# Two switches by one operator, in different years and opposite directions, share only that operator's own penalty.
by = collections.defaultdict(list)
for (m, r, down), l in switches.items():
    if m != "mixed":
        middle = np.median([x[0] for x in l])
        for x in l:
            by[x[1]].append((down, {x[3], x[4]}, np.clip((1 if down else -1) * (x[0] - middle), -1.5, 1.5)))
both = np.array([(a[2], b[2]) for v in by.values() for i, a in enumerate(v) for b in v[i + 1:] if a[0] != b[0] and not a[1] & b[1]])
spread = np.mean(both[:, 0] * both[:, 1])
print(f"\noperator-to-operator spread {spread ** .5:.2f} (log scale), from {len(both)} pairs")
