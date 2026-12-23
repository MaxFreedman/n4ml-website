"""WRTC 2030 normalization, standings, youth identification, and simulation."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

if __package__:
    from .locations import entity_for, in_primary_region, known_us_area, official_2026, station_area
else:
    from locations import entity_for, in_primary_region, known_us_area, official_2026, station_area

# Not Table 2 entry categories: IARU HQ and official stations, check logs, listeners.
INELIGIBLE = re.compile(r"\bHQ\b|^(?:AC|R[123]|CHECK ?LOG|SWL)$")


def operators_of(row: dict[str, Any]) -> list[str]:
    """Everyone credited with an entry. Multi-operator entries store a space-separated list."""
    return list(dict.fromkeys(str(row.get("operator_call") or row["callsign"]).upper().split()))


def category_tier(row: dict[str, Any], event: dict[str, Any]) -> str:
    """Map an entry to WRTC Table 5 comparison order (MM -> M2 -> MS -> SOA_HP -> SO_HP -> SOA_LP -> SO_LP)."""
    cat = str(row.get("category") or "").upper()
    power = str(row.get("power") or "HIGH").upper()
    if row.get("is_multi_op"):
        if "M/M" in cat or "MM" in cat or "MULTI-MULTI" in cat:
            return "MM"
        if "M/2" in cat or "M2" in cat or "MULTI-TWO" in cat:
            return "M2"
        return "MS"
    has_assisted_split = bool(event.get("has_assisted_split", True))
    assisted = bool(row.get("is_assisted")) and has_assisted_split
    if power in ("LOW", "QRP"):
        return "SOA_LP" if assisted else "SO_LP"
    return "SOA_HP" if assisted else "SO_HP"


def weighting_factor_for(row: dict[str, Any], event: dict[str, Any], rules: dict[str, Any]) -> float:
    """Compute WRTC 2030 v1.01 Table 2 category weighting factor."""
    weights = rules["weights"]
    cat = str(row.get("category") or "").upper()
    power = str(row.get("power") or "HIGH").upper()
    if row.get("is_multi_op"):
        if "M/M" in cat or "MM" in cat or "MULTI-MULTI" in cat:
            return float(weights.get("multi_multi", 0.75))
        if "M/2" in cat or "M2" in cat or "MULTI-TWO" in cat:
            if power == "LOW" and event.get("id", "").endswith("iaru-hf"):
                return float(weights.get("multi_two_lp", 0.80))
            return float(weights.get("multi_two", 0.85))
        if power == "LOW":
            return float(weights.get("multi_single_lp", 0.80))
        return float(weights.get("multi_single_hp", weights.get("multi_op", 0.90)))
    if power in ("LOW", "QRP"):
        return float(weights.get("so_lp", 0.90))
    return float(weights.get("so_hp", 1.00))


def event_max_points(event: dict[str, Any], call: str, qa: str, sub_area: str) -> float:
    """Contest value (Table 1), raised for entrants inside the organizer's primary region."""
    if in_primary_region(event.get("primary_region"), call, qa, sub_area):
        return float(event["primary_points"])
    return float(event.get("max_points", 1000))


def comparison_area(row: dict[str, Any], event: dict[str, Any], areas: dict[str, Any]) -> tuple[str, str]:
    """QA and Sub-Area an entry is compared in (Table 4)."""
    qa = str(row.get("qa") or "UNKNOWN").upper()
    sub_area = str(row.get("sub_area") or "").upper()
    if qa == "UNKNOWN":
        qa, sub_area = known_us_area(row["callsign"])
    allowed = areas.get(qa, {}).get("sub_areas") or []
    if sub_area not in allowed:
        inferred_qa, inferred = station_area(row["callsign"])
        sub_area = inferred if inferred_qa == qa and inferred in allowed else ""
    # Alaska stands alone only in ARRL DX; otherwise it competes with western Canada.
    if sub_area == "ALASKA" and event.get("primary_region") != "W/VE":
        sub_area = "WEST"
    return qa, sub_area


class EventScores:
    """Best score per category, for finding an entry's Maximum Event Score (Table 5)."""

    def __init__(self, scores: list[dict[str, Any]], rules: dict[str, Any]) -> None:
        self.tiers = {tier: i for i, tier in enumerate(rules["comparison_order"])}
        self.events = {e["id"]: e for e in rules["events"]}
        self.areas = {a["code"]: a for a in rules["qualification_areas"]}
        self.best: dict[tuple[str, str, str, int], float] = defaultdict(float)
        self.entries: list[dict[str, Any]] = []
        for row in scores:
            event = self.events.get(row["event_id"])
            if not event or INELIGIBLE.search(str(row.get("category") or "").upper()):
                continue
            qa, sub_area = comparison_area(row, event, self.areas)
            tier = category_tier(row, event)
            self.entries.append({**row, "qa": qa, "sub_area": sub_area, "comparison_tier": tier})
            score = max(float(row.get("raw_score") or 0), float(row.get("reference_score") or 0))
            # The blank Sub-Area holds the whole QA, for stations we can place only that far.
            for sub in {sub_area, ""}:
                key = (row["event_id"], qa, sub, self.tiers[tier])
                self.best[key] = max(self.best[key], score)

    def maximum(self, event_id: str, qa: str, sub_area: str, tier: str) -> float:
        return max(self.best.get((event_id, qa, sub_area, i), 0.0)
                   for i in range(self.tiers[tier], len(self.tiers)))


def select_best_events(
    entries: list[dict[str, Any]],
    max_events: int,
    max_multi_op: int | None = None,
    max_out_of_area: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pick the highest-scoring set of events within the multi-op and outside-QA caps."""
    multi_cap = max_events if max_multi_op is None else max_multi_op
    ooa_cap = max_events if max_out_of_area is None else max_out_of_area
    ordered = sorted((e for e in entries if not e.get("is_void")), key=lambda e: (-e["wrtc_points"], e["event_id"]))
    groups: dict[tuple[bool, bool], list[dict[str, Any]]] = defaultdict(list)
    for entry in ordered:
        groups[bool(entry.get("is_multi_op")), bool(entry.get("is_out_of_area"))].append(entry)
    both, multi, ooa, plain = (groups[k] for k in ((True, True), (True, False), (False, True), (False, False)))

    # An entry can use up both caps at once, so taking the top scores in order is not always best.
    counted = ordered[:max_events]
    if len(both) + len(multi) > multi_cap or len(both) + len(ooa) > ooa_cap:
        best = (-1.0, 0)
        for b in range(min(len(both), multi_cap, ooa_cap, max_events) + 1):
            for m in range(min(len(multi), multi_cap - b, max_events - b) + 1):
                for o in range(min(len(ooa), ooa_cap - b, max_events - b - m) + 1):
                    pick = both[:b] + multi[:m] + ooa[:o] + plain[:max_events - b - m - o]
                    value = (sum(e["wrtc_points"] for e in pick), len(pick))
                    if value > best:
                        best, counted = value, pick
        counted = sorted(counted, key=lambda e: (-e["wrtc_points"], e["event_id"]))

    chosen = {id(e) for e in counted}
    lowest = min((e["wrtc_points"] for e in counted), default=0.0)
    full = len(counted) >= max_events
    multi_full = sum(bool(e.get("is_multi_op")) for e in counted) >= multi_cap
    dropped = [{**e, "drop_reason": "multiple_entries"} for e in entries if e.get("is_void")]
    for entry in ordered:
        if id(entry) in chosen:
            continue
        if full and entry["wrtc_points"] <= lowest:
            reason = "beyond_best_n"
        elif entry.get("is_multi_op") and multi_full:
            reason = "multi_op_cap"
        else:
            reason = "out_of_area_cap"
        dropped.append({**entry, "drop_reason": reason})
    return counted, dropped


def home_areas(entries: list[dict[str, Any]], events: dict[str, Any], roster: dict[str, Any]) -> dict[str, str]:
    """Provisional Home QA per operator (6.1.C).

    The area the WRTC 2026 organizers used stands until someone has entered three events under
    their own callsign from somewhere else. Newcomers get the location of their own station, then
    of a station they guest-operate in their own country, then their callsign's area.
    """
    own: dict[str, Counter[str]] = defaultdict(Counter)
    domestic: dict[str, Counter[str]] = defaultdict(Counter)
    declared: dict[str, str] = {}
    operators: dict[str, None] = {}
    for item in sorted(entries, key=lambda e: events[e["event_id"]]["date"]):
        for op in operators_of(item):
            operators[op] = None
            if item.get("home_qa"):
                declared[op] = str(item["home_qa"]).upper()
            if item["qa"] == "UNKNOWN":
                continue
            if item["callsign"].upper() == op:
                own[op][item["qa"]] += 1
            else:
                station, person = entity_for(item["callsign"]), entity_for(op)
                if station and person and station.dxcc == person.dxcc:
                    domestic[op][item["qa"]] += 1

    homes = {}
    for op in operators:
        used = own.get(op) or domestic.get(op)
        official = official_2026().get(op)
        if official and (not own.get(op) or own[op].most_common(1)[0][1] < 3):
            used = Counter([official.home_qa])
        homes[op] = (declared.get(op) or str(roster.get(op, {}).get("home_qa") or "").upper()
                     or (used.most_common(1)[0][0] if used else station_area(op)[0]))
    return homes


def limited_dxcc(op: str, home_qa: str) -> str | None:
    """DXCC entity whose Team Leader limit applies, or None for exempt US and Canadian operators."""
    entity = entity_for(op)
    if entity is None or entity.dxcc in {"K", "VE"} or re.fullmatch(r"NA[1-9]", home_qa):
        return None
    return entity.dxcc


def build_youth_lookup(youth_roster: list[dict[str, Any]], rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cutoff_birth_year = int(rules.get("youth_min_birth_year", 2005))
    lookup: dict[str, dict[str, Any]] = {}
    for row in youth_roster:
        call = str(row["callsign"]).upper()
        birth_year = row.get("birth_year")
        eligible_flag = bool(row.get("eligible", True))
        if not eligible_flag:
            lookup[call] = {**row, "is_youth": False, "youth_reason": "manual_override_excluded"}
        elif birth_year is not None and int(birth_year) < cutoff_birth_year:
            lookup[call] = {**row, "is_youth": False, "youth_reason": f"birth_year_before_{cutoff_birth_year}"}
        else:
            reason = (
                f"birth_year_{birth_year}"
                if birth_year is not None
                else str(row.get("source") or "manual")
            )
            lookup[call] = {**row, "is_youth": True, "youth_reason": reason}
    return lookup


def compute_standings(
    scores: list[dict[str, Any]],
    rules: dict[str, Any],
    youth_roster: list[dict[str, Any]] | None = None,
    qa_filter: str | None = None,
    youth_only: bool = False,
    home_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute normalized event scores, standard QA standings, and youth qualifiers."""
    index = EventScores(scores, rules)
    events_by_id, areas_by_code = index.events, index.areas
    youth_lookup = build_youth_lookup(youth_roster or [], rules)
    homes = home_areas(index.entries, events_by_id, youth_lookup)
    homes.update(home_overrides or {})

    op_youth_flag: set[str] = set()
    appearances: Counter[tuple[str, str]] = Counter()
    for item in index.entries:
        operators_here = operators_of(item)
        appearances.update((op, item["event_id"]) for op in operators_here)
        if item.get("youth_flag") and len(operators_here) == 1:
            op_youth_flag.add(operators_here[0])

    # Event Score = contest value * weighting factor * (raw score / Maximum Event Score)
    by_operator: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in index.entries:
        event = events_by_id[item["event_id"]]
        qa, sub_area = item["qa"], item["sub_area"]
        weight = weighting_factor_for(item, event, rules)
        maximum = index.maximum(item["event_id"], qa, sub_area, item["comparison_tier"])
        max_pts = event_max_points(event, item["callsign"], qa, sub_area)
        raw_val = float(item.get("raw_score") or 0)
        points = max_pts * weight * raw_val / maximum if maximum > 0 and qa in areas_by_code else 0.0
        for op in operators_of(item):
            void = appearances[op, item["event_id"]] > 1
            by_operator[op].append({
                "event_id": item["event_id"],
                "event_name": event["name"],
                "callsign": item["callsign"],
                "operator_call": op,
                "qa": qa,
                "sub_area": sub_area,
                "source": item["source"],
                "comparison_tier": item["comparison_tier"],
                "category": item["category"],
                "is_multi_op": bool(item.get("is_multi_op")),
                "is_assisted": bool(item.get("is_assisted")),
                "power": item.get("power", "HIGH"),
                "raw_score": int(item.get("raw_score") or 0),
                "qsos": int(item.get("qsos") or 0),
                "mults": int(item.get("mults") or 0),
                "weighting_factor": weight,
                "maximum_event_score": round(maximum),
                "max_points": max_pts,
                "wrtc_points": 0.0 if void else round(points, 1),
                "is_void": void,
                "is_out_of_area": "UNKNOWN" not in (homes[op], qa) and qa != homes[op],
                "source_url": item.get("source_url", ""),
                "fetched_at": item.get("fetched_at", ""),
            })

    std_max_events = int(rules.get("standard_best_n", 10))
    std_max_multi = int(rules.get("standard_max_multi_op", 3))
    std_max_ooa = int(rules.get("standard_max_out_of_area", 3))
    youth_max_events = int(rules.get("youth_best_n", 6))
    youth_max_multi = int(rules.get("youth_max_multi_op", 2))
    youth_max_ooa = int(rules.get("youth_max_out_of_area", 4))
    youth_slots = int(rules.get("youth_slots", 3))

    # Build standard standings per QA
    operators: list[dict[str, Any]] = []
    by_qa: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for op, op_entries in by_operator.items():
        hqa = homes[op]
        counted, dropped = select_best_events(
            op_entries,
            max_events=std_max_events,
            max_multi_op=std_max_multi,
            max_out_of_area=std_max_ooa,
        )
        total = round(sum(e["wrtc_points"] for e in counted), 1)
        y_counted, y_dropped = select_best_events(
            op_entries,
            max_events=youth_max_events,
            max_multi_op=youth_max_multi,
            max_out_of_area=youth_max_ooa,
        )
        y_total = round(sum(e["wrtc_points"] for e in y_counted), 1)

        roster_entry = youth_lookup.get(op)
        if roster_entry is not None:
            is_youth = bool(roster_entry["is_youth"])
            youth_reason = str(roster_entry["youth_reason"])
            youth_name = roster_entry.get("name", "")
            birth_year = roster_entry.get("birth_year")
        elif op in op_youth_flag:
            is_youth = True
            youth_reason = "sponsor_or_3830_flag"
            youth_name = ""
            birth_year = None
        else:
            is_youth = False
            youth_reason = ""
            youth_name = ""
            birth_year = None

        op_record = {
            "operator_call": op,
            "home_qa": hqa,
            "events_entered": len({e["event_id"] for e in op_entries}),
            "events_counted": len(counted),
            "total_points": total,
            "youth_events_counted": len(y_counted),
            "youth_total_points": y_total,
            "is_youth": is_youth,
            "youth_reason": youth_reason,
            "youth_name": youth_name,
            "birth_year": birth_year,
            "standard_qualifier": False,
            "dxcc_limited": False,
            "youth_qualifier": False,
            "qa_rank": None,
            "qa_slots": int(areas_by_code.get(hqa, {}).get("slots", 0)),
            "gap_to_cutoff": None,
            "counted_events": counted,
            "dropped_events": dropped,
            "youth_counted_events": y_counted,
            "youth_dropped_events": y_dropped,
            "all_events": sorted(op_entries, key=lambda e: (-e["wrtc_points"], e["event_id"])),
        }
        operators.append(op_record)
        by_qa[hqa].append(op_record)

    def standing(o: dict[str, Any]) -> tuple[Any, ...]:
        return -o["total_points"], -o["events_counted"], o["operator_call"]

    # Hand out Team Leader places from the highest score down. The DXCC limit spans QAs,
    # so all areas are filled together.
    dxcc_cap = int(rules["dxcc_max_team_leaders"])
    leaders: dict[str, list[dict[str, Any]]] = defaultdict(list)
    dxcc_leaders: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for op in sorted(operators, key=standing):
        area = op["home_qa"]
        if op["total_points"] <= 0 or len(leaders[area]) >= op["qa_slots"]:
            continue
        dxcc = limited_dxcc(op["operator_call"], area)
        if dxcc and len(dxcc_leaders[dxcc]) >= dxcc_cap:
            op["dxcc_limited"] = True
            # To qualify they would have to pass the lower of their country's two leaders.
            op["gap_to_cutoff"] = round(op["total_points"] - dxcc_leaders[dxcc][-1]["total_points"], 1)
            continue
        op["standard_qualifier"] = True
        leaders[area].append(op)
        if dxcc:
            dxcc_leaders[dxcc].append(op)

    qa_summaries: list[dict[str, Any]] = []
    for qa_code, qa_ops in sorted(by_qa.items()):
        qa_ops.sort(key=standing)
        area_info = areas_by_code.get(qa_code, {"code": qa_code, "name": qa_code, "slots": 0})
        slots = int(area_info.get("slots", 0))
        cutoff = leaders[qa_code][-1]["total_points"] if slots and len(leaders[qa_code]) == slots else None
        for idx, op in enumerate(qa_ops, start=1):
            op["qa_rank"] = idx if slots else None
            if slots and not op["dxcc_limited"]:
                op["gap_to_cutoff"] = round(op["total_points"] - cutoff, 1) if cutoff is not None else 0.0
        qa_summaries.append({
            "code": qa_code,
            "name": area_info.get("name", qa_code),
            "slots": slots,
            "operator_count": len(qa_ops),
            "cutoff_points": cutoff,
            "leader_call": qa_ops[0]["operator_call"] if qa_ops else None,
            "leader_points": qa_ops[0]["total_points"] if qa_ops else None,
        })

    # Identify Youth qualifiers: eligible youth NOT already qualifying via standard QA slots
    youth_candidates = [
        o for o in operators if o["is_youth"] and not o["standard_qualifier"]
    ]
    youth_candidates.sort(key=lambda o: (-o["youth_total_points"], -o["youth_events_counted"], o["operator_call"]))
    youth_cutoff = (
        youth_candidates[youth_slots - 1]["youth_total_points"]
        if len(youth_candidates) >= youth_slots and youth_slots > 0
        else None
    )
    for idx, op in enumerate(youth_candidates, start=1):
        op["youth_rank"] = idx
        op["youth_qualifier"] = idx <= youth_slots and op["youth_total_points"] > 0
        op["youth_gap_to_cutoff"] = round(op["youth_total_points"] - youth_cutoff, 1) if youth_cutoff is not None else 0.0

    # Apply filters for returned operator list
    filtered = operators
    if qa_filter and qa_filter.upper() != "ALL":
        target_qa = qa_filter.upper()
        filtered = [o for o in filtered if o["home_qa"] == target_qa]
    if youth_only:
        filtered = [o for o in filtered if o["is_youth"]]
        filtered.sort(key=lambda o: (-o["youth_total_points"], o["operator_call"]))
    else:
        filtered.sort(key=lambda o: (o["home_qa"], o["qa_rank"] or 9999, -o["total_points"]))

    return {
        "operators": filtered,
        "qa_summaries": qa_summaries,
        "youth_qualifiers": [o for o in youth_candidates if o["youth_qualifier"]],
        "youth_candidates_count": len(youth_candidates),
        "youth_cutoff_points": youth_cutoff,
        "total_operators": len(operators),
        "total_scores": len(scores),
    }


def simulate_operator(
    scores: list[dict[str, Any]],
    rules: dict[str, Any],
    youth_roster: list[dict[str, Any]],
    operator_call: str,
    home_qa: str | None = None,
    projected_events: list[dict[str, Any]] | None = None,
    baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a what-if simulation for an operator with projected event points/scores."""
    op_call = operator_call.strip().upper()
    if not op_call:
        raise ValueError("operator_call is required")
    projected_events = projected_events or []

    if baseline is None:
        baseline = compute_standings(scores, rules, youth_roster)
    base_op = next((o for o in baseline["operators"] if o["operator_call"] == op_call), None)
    resolved_qa = str(home_qa or (base_op["home_qa"] if base_op else station_area(op_call)[0])).upper()

    # Projections are measured against everyone else's scores.
    others = EventScores([s for s in scores if operators_of(s) != [op_call]], rules)
    projected: dict[str, dict[str, Any]] = {}
    for proj in projected_events:
        eid = str(proj.get("event_id", ""))
        event = others.events.get(eid)
        if not event:
            continue
        qa = str(proj.get("qa") or resolved_qa).upper()
        is_multi = bool(proj.get("is_multi_op", False))
        power = str(proj.get("power") or "HIGH").upper()
        is_assisted = bool(proj.get("is_assisted", False))
        row = {
            "event_id": eid,
            "source": "manual",
            "callsign": op_call,
            "operator_call": op_call,
            "qa": qa,
            "sub_area": str(proj.get("sub_area") or "").upper(),
            "category": "M/S" if is_multi else f"SOAB{power[:2]}{'A' if is_assisted else 'U'}",
            "is_multi_op": is_multi,
            "is_assisted": is_assisted,
            "power": power,
            "raw_score": 0,
            "youth_flag": bool(proj.get("youth_flag", False)),
            "fetched_at": "simulation",
        }
        if not row["sub_area"] and base_op:
            row["sub_area"] = next((e["sub_area"] for e in base_op["all_events"] if e["qa"] == qa), "")
        if proj.get("raw_score") not in (None, ""):
            row["raw_score"] = max(0, int(proj["raw_score"]))
        else:
            # With no scores posted yet, assume a leader so that 80% still earns 80%.
            _, sub_area = comparison_area(row, event, others.areas)
            leader = others.maximum(eid, qa, sub_area, category_tier(row, event)) or 1_000_000.0
            percent = max(0.0, min(150.0, float(proj.get("percent_of_leader", 100.0))))
            row["reference_score"] = leader
            row["raw_score"] = round(leader * percent / 100)
        projected[eid] = row

    sim_scores = []
    for row in scores:
        if row["event_id"] in projected and op_call in operators_of(row):
            remaining = [op for op in operators_of(row) if op != op_call]
            if not remaining:
                continue
            row = {**row, "operator_call": " ".join(remaining)}
        sim_scores.append(row)
    sim_scores.extend(projected.values())

    simulated = compute_standings(sim_scores, rules, youth_roster, home_overrides={op_call: resolved_qa})
    sim_op = next((o for o in simulated["operators"] if o["operator_call"] == op_call), None)
    qa_peers = [o for o in simulated["operators"] if o["home_qa"] == resolved_qa]
    qa_peers.sort(key=lambda o: (o["qa_rank"] or 9999, -o["total_points"]))

    # Build chronological cumulative progression timeline
    timeline: list[dict[str, Any]] = []
    running_entries: list[dict[str, Any]] = []
    by_eid = {e["event_id"]: e for e in (sim_op["all_events"] if sim_op else []) if not e["is_void"]}
    for event in rules["events"]:
        eid = event["id"]
        if eid in by_eid:
            running_entries.append(by_eid[eid])
        counted, _ = select_best_events(
            running_entries,
            max_events=int(rules.get("standard_best_n", 10)),
            max_multi_op=int(rules.get("standard_max_multi_op", 3)),
            max_out_of_area=int(rules.get("standard_max_out_of_area", 3)),
        )
        y_counted, _ = select_best_events(
            running_entries,
            max_events=int(rules.get("youth_best_n", 6)),
            max_multi_op=int(rules.get("youth_max_multi_op", 2)),
            max_out_of_area=int(rules.get("youth_max_out_of_area", 4)),
        )
        timeline.append({
            "event_id": eid,
            "event_name": event["name"],
            "date": event["date"],
            "event_points": by_eid[eid]["wrtc_points"] if eid in by_eid else None,
            "cumulative_total": round(sum(e["wrtc_points"] for e in counted), 1),
            "cumulative_youth_total": round(sum(e["wrtc_points"] for e in y_counted), 1),
            "events_counted": len(counted),
            "simulated": eid in projected,
        })

    base_total = base_op["total_points"] if base_op else 0.0
    sim_total = sim_op["total_points"] if sim_op else 0.0
    base_rank = base_op["qa_rank"] if base_op else None
    sim_rank = sim_op["qa_rank"] if sim_op else None

    return {
        "operator_call": op_call,
        "home_qa": resolved_qa,
        "baseline": base_op,
        "simulated": sim_op,
        "delta_points": round(sim_total - base_total, 1),
        "delta_rank": (base_rank - sim_rank) if (base_rank is not None and sim_rank is not None) else None,
        "qa_peers": qa_peers[:15],
        "timeline": timeline,
        "youth_cutoff_points": simulated["youth_cutoff_points"],
    }
