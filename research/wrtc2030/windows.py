"""Rebuild every past two-year cycle as the simulator would have seen it. Writes data/windows.json."""
import collections
import json

from common import DATA, MONTH, RULES, rows
from services.wrtc2030.scoring import limited_dxcc, select_best_events

areas = {a["code"]: a["slots"] for a in RULES["qualification_areas"]}
operators, editions = collections.defaultdict(list), collections.defaultdict(set)
for f, y, o, c, q, s, t, m, r, sh, p, b in rows():
    if f not in ("9adx", "aa-cw", "aa-ssb"):  # Too few years of results.
        operators[o].append((f, y, q, t, m, r, sh, p, c))
        editions[f].add(y)


def total(entries, home):
    scored = [{"event_id": f"{y}-{f}", "wrtc_points": p, "is_multi_op": bool(m), "is_out_of_area": q != home}
              for f, y, q, t, m, r, sh, p, c in entries]
    return sum(e["wrtc_points"] for e in select_best_events(scored, 10, 3, 3)[0])


windows = []
for year in range(2014, 2025):
    events = [(f, y) for f in editions for y in (year + 1, year + 2) if y in editions[f]]
    by_area = collections.defaultdict(list)
    for o, v in operators.items():
        past, future = [e for e in v if year - 3 <= e[1] <= year], [e for e in v if year < e[1] <= year + 2]
        if not past and not future:
            continue
        home = collections.Counter(e[2] for e in (past or future)).most_common(1)[0][0]
        if home in areas:
            by_area[home].append((o, total([e for e in past if e[1] > year - 2], home), total(future, home), past))
    for q, l in by_area.items():
        l.sort(key=lambda x: -x[1])
        field = [x for x in l[:40] if x[3]]
        used, winners = collections.Counter(), []
        for o, _, points, _ in sorted(l, key=lambda x: -x[2]):
            country = limited_dxcc(o, q)
            if country and used[country] >= 2:
                continue
            if len(winners) < areas[q] and points > 0:
                winners.append((o, points))
            if country:
                used[country] += 1
        windows.append({
            "Y": year, "qa": q, "slots": areas[q], "events": [{"id": f"{y}-{f}", "name": f, "date": f"{y}-{MONTH[f]}-01"} for f, y in events],
            "editions": {f: [y for y in sorted(editions[f]) if year - 3 <= y <= year] for f in editions},
            "line": winners[-1][1] if len(winners) == areas[q] else 0, "winners": [o for o, _ in winners],
            "prevline": l[areas[q] - 1][1] if len(l) >= areas[q] else 0,
            "field": [{"call": o, "home_qa": q, "dxcc": limited_dxcc(o, q), "country": "", "live": [], "official_2026": None,
                       "history": [{"family": f, "year": y, "callsign": c, "tier": t, "points": p, "share": sh, "raw": r,
                                    "multi": bool(m), "away": away != q} for f, y, away, t, m, r, sh, p, c in past]}
                      for o, _, _, past in field],
        })
(DATA / "windows.json").write_text(json.dumps(windows))
print(len(windows), "area cycles")
