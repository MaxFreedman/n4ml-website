"""Empirical final / provisional score ratios. One observation per station, not operator."""
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path


def distribution(ratios):
    # Exclude gross mismatches (unit errors, changed logs). Keep ordinary upward corrections.
    values = sorted(x for x in ratios if 0 < x <= 1.5)
    if not values:
        raise ValueError("No matching positive scores")
    return {"n": len(values), "retained": [round(values[int((i + .5) * len(values) / 101)], 5)
                                           for i in range(101)]}


@lru_cache(maxsize=1)
def baseline():
    return json.loads(Path(__file__).with_name("data").joinpath("adjudication.json").read_text())


def profiles(pairs):
    groups = defaultdict(list)
    for family, source, ratio in pairs:
        if 0 < ratio <= 1.5:
            groups[family, source].append(ratio)
    return {key: distribution(values) for key, values in groups.items() if len(values) >= 100}


def enrich(forecast, standings, rules, learned):
    # Include challengers outside the simulated field. A different station may lead after checking.
    tiers = {tier: i for i, tier in enumerate(rules["comparison_order"])}
    provisional = {"raw_sponsor", "raw_3830"}
    scores = {}
    groups = defaultdict(dict)
    for op in standings["operators"]:
        for e in op["all_events"]:
            eid, call = e["event_id"], e["callsign"]
            if (eid, call) in scores:
                continue
            scores[eid, call] = e
            if e["source"] in provisional:
                for sub in {e["sub_area"], ""}:
                    groups[eid, e["qa"], sub][call] = e
    leaders = {}
    for person in forecast["field"]:
        for live in person["live"]:
            eid, call = live["event_id"], live["callsign"]
            e = scores[eid, call]
            source = live["source"] = e["source"]
            if source not in provisional or not e["maximum_event_score"] or not e["raw_score"]:
                continue
            family = eid[5:]
            model = learned.get((family, source))
            origin = "cycle"
            if not model:
                origin = "aa-cw 2026" if source == "raw_sponsor" else family + " 2025"
                model = baseline()[source]["aa-cw" if source == "raw_sponsor" else family]
            group = eid, e["qa"], e["sub_area"]
            tier = tiers[e["comparison_tier"]]
            if (*group, tier) not in leaders:
                eligible = [r for r in groups[group].values() if tiers[r["comparison_tier"]] >= tier]
                leaders[*group, tier] = sorted(eligible, key=lambda r: -r["raw_score"])[:5]
            top = leaders[*group, tier]
            if not top or top[0]["raw_score"] != e["maximum_event_score"]:
                continue  # A fixed manual or final result sets the maximum.
            live["checking"] = {"model": {**model, "origin": origin}, "score": e["raw_score"],
                                "ceiling": e["max_points"] * e["weighting_factor"],
                                "leaders": [[r["callsign"], r["raw_score"]] for r in top]}
    return forecast
