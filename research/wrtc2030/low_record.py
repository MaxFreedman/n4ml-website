"""Does a record made on low power predict low-power results better than a high-power record does?"""
import collections
import json
import math

import numpy as np

from common import DATA, MODEL, mode, region, rows

results = collections.defaultdict(list)
for f, y, o, c, q, s, t, m, r, sh, p, b in rows():
    if not m:
        low = t.endswith("LP")
        results[o].append((y, max(-7, min(.3, math.log(r / b) - (math.log(MODEL["power"][region(q)][mode(f)]) if low else 0))), low))


def upper(v):
    return float(np.mean(sorted(v, reverse=True)[:max(1, math.ceil(len(v) * 2 / 3))]))


def spread(z):
    return (np.quantile(z, .84) - np.quantile(z, .16)) / 2


groups = collections.defaultdict(list)
for year in range(2018, 2025):
    for o, v in results.items():
        past = [x for x in v if year - 4 < x[0] <= year]
        if len(past) < 6:
            continue
        share, before = np.mean([x[2] for x in past]), upper([x[1] for x in past])
        for low in (True, False):
            future = [x[1] for x in v if year < x[0] <= year + 2 and x[2] == low]
            if len(future) >= 4:
                groups[low, min(4, int(share * 5))].append((upper(future) - before, o))
for low in (True, False):
    for g in range(5):
        d = [x[0] for x in groups[low, g]]
        print(f"future {'low' if low else 'high'} power, {g * 20}-{g * 20 + 20}% of record on low: spread {spread(d):.2f} from {len(d)}")
(DATA / "low-record.json").write_text(json.dumps([[low, g, *x] for (low, g), v in groups.items() for x in v]))
