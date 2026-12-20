"""WRTC 2030 normalization, standings, youth identification, and simulation."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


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


def event_max_points(event: dict[str, Any], qa: str) -> float:
    """Return max WRTC points available for an event in a given QA."""
    special = event.get("regional_points") or {}
    if qa in special:
        return float(special[qa])
    return float(event.get("max_points", 1000))


def select_best_events(
    entries: list[dict[str, Any]],
    max_events: int,
    max_multi_op: int | None = None,
    max_out_of_area: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select top scoring events while respecting multi-op and out-of-area caps.

    Also ensures at most one score per event_id counts.
    """
    best_per_event: dict[str, dict[str, Any]] = {}
    for entry in entries:
        eid = entry["event_id"]
        prev = best_per_event.get(eid)
        if prev is None or entry["wrtc_points"] > prev["wrtc_points"]:
            best_per_event[eid] = entry

    ordered = sorted(
        best_per_event.values(),
        key=lambda e: (-e["wrtc_points"], e["event_id"]),
    )

    counted: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    multi_count = 0
    ooa_count = 0

    for entry in ordered:
        is_multi = bool(entry.get("is_multi_op"))
        is_ooa = bool(entry.get("is_out_of_area"))
        if len(counted) >= max_events:
            dropped.append({**entry, "drop_reason": "beyond_best_n"})
            continue
        if max_multi_op is not None and is_multi and multi_count >= max_multi_op:
            dropped.append({**entry, "drop_reason": "multi_op_cap"})
            continue
        if max_out_of_area is not None and is_ooa and ooa_count >= max_out_of_area:
            dropped.append({**entry, "drop_reason": "out_of_area_cap"})
            continue
        counted.append(entry)
        if is_multi:
            multi_count += 1
        if is_ooa:
            ooa_count += 1

    return counted, dropped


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
) -> dict[str, Any]:
    """Compute normalized event scores, standard QA standings, and youth qualifiers."""
    youth_roster = youth_roster or []
    events_by_id = {e["id"]: e for e in rules["events"]}
    areas_by_code = {a["code"]: a for a in rules["qualification_areas"]}
    youth_lookup = build_youth_lookup(youth_roster, rules)

    comparison_order = list(rules.get("comparison_order") or ["MM", "M2", "MS", "SOA_HP", "SO_HP", "SOA_LP", "SO_LP"])
    tier_index = {tier: idx for idx, tier in enumerate(comparison_order)}

    # Filter to known events and determine grouping key (event_id, qa, sub_area, tier)
    enriched: list[dict[str, Any]] = []
    tier_max: dict[tuple[str, str, str, str], float] = defaultdict(float)

    for row in scores:
        event = events_by_id.get(row["event_id"])
        if not event:
            continue
        op = str(row.get("operator_call") or row["callsign"]).upper()
        qa = str(row.get("qa") or "UNKNOWN").upper()
        sub_area = str(row.get("sub_area") or "").upper()
        wf = weighting_factor_for(row, event, rules)
        tier = category_tier(row, event)
        raw_val = float(row.get("raw_score") or 0)
        item = {
            **row,
            "operator_call": op,
            "qa": qa,
            "sub_area": sub_area,
            "comparison_tier": tier,
            "weighting_factor": round(wf, 4),
            "weighted_score": raw_val * wf,
        }
        enriched.append(item)
        key = (row["event_id"], qa, sub_area, tier)
        if raw_val > tier_max[key]:
            tier_max[key] = raw_val

    def comparison_denominator(event_id: str, qa: str, sub_area: str, tier: str) -> float:
        """Table 5: highest published score in entrant's tier or any lower tier."""
        start_idx = tier_index.get(tier, len(comparison_order) - 1)
        best = 0.0
        for candidate_tier in comparison_order[start_idx:]:
            val = tier_max.get((event_id, qa, sub_area, candidate_tier), 0.0)
            if val > best:
                best = val
        if best > 0:
            return best
        # Fallback to parent QA if sub_area has no comparison entries
        for (eid, eqa, _esub, etier), val in tier_max.items():
            if eid == event_id and eqa == qa and tier_index.get(etier, -1) >= start_idx and val > best:
                best = val
        return best

    # Compute operator home QA (explicit override > roster > most frequent QA)
    op_qa_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    op_home_override: dict[str, str] = {}
    op_youth_flag: dict[str, bool] = defaultdict(bool)
    for item in enriched:
        op = item["operator_call"]
        if item["qa"] != "UNKNOWN":
            op_qa_counts[op][item["qa"]] += 1
        if item.get("home_qa"):
            op_home_override[op] = item["home_qa"].upper()
        if item.get("youth_flag"):
            op_youth_flag[op] = True

    def home_qa_for(op: str) -> str:
        if op in op_home_override:
            return op_home_override[op]
        roster_entry = youth_lookup.get(op)
        if roster_entry and roster_entry.get("home_qa"):
            return str(roster_entry["home_qa"]).upper()
        counts = op_qa_counts.get(op)
        if not counts:
            return "UNKNOWN"
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    # Assign normalized WRTC points using v1.01 formula:
    # event_value * weighting_factor * (entrant_raw_score / max_comparison_raw_score)
    by_operator: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in enriched:
        op = item["operator_call"]
        hqa = home_qa_for(op)
        denom = comparison_denominator(item["event_id"], item["qa"], item["sub_area"], item["comparison_tier"])
        max_pts = event_max_points(events_by_id[item["event_id"]], item["qa"])
        raw_val = float(item.get("raw_score") or 0)
        wrtc_pts = max_pts * item["weighting_factor"] * (raw_val / denom) if denom > 0 else 0.0
        is_ooa = hqa != "UNKNOWN" and item["qa"] != "UNKNOWN" and item["qa"] != hqa
        normalized = {
            "event_id": item["event_id"],
            "event_name": events_by_id[item["event_id"]]["name"],
            "callsign": item["callsign"],
            "operator_call": op,
            "qa": item["qa"],
            "sub_area": item["sub_area"],
            "source": item["source"],
            "category": item["category"],
            "is_multi_op": bool(item.get("is_multi_op")),
            "is_assisted": bool(item.get("is_assisted")),
            "power": item.get("power", "HIGH"),
            "raw_score": int(item.get("raw_score") or 0),
            "qsos": int(item.get("qsos") or 0),
            "mults": int(item.get("mults") or 0),
            "weighting_factor": item["weighting_factor"],
            "area_leader_weighted": round(denom, 1),
            "max_points": max_pts,
            "wrtc_points": round(wrtc_pts, 1),
            "is_out_of_area": is_ooa,
            "source_url": item.get("source_url", ""),
            "fetched_at": item.get("fetched_at", ""),
        }
        by_operator[op].append(normalized)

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
        hqa = home_qa_for(op)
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
        elif op_youth_flag.get(op):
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

    qa_summaries: list[dict[str, Any]] = []
    for qa_code, qa_ops in sorted(by_qa.items()):
        qa_ops.sort(key=lambda o: (-o["total_points"], -o["events_counted"], o["operator_call"]))
        area_info = areas_by_code.get(qa_code, {"code": qa_code, "name": qa_code, "slots": 0})
        slots = int(area_info.get("slots", 0))
        cutoff = qa_ops[slots - 1]["total_points"] if slots > 0 and len(qa_ops) >= slots else None
        for idx, op in enumerate(qa_ops, start=1):
            op["qa_rank"] = idx
            op["standard_qualifier"] = slots > 0 and idx <= slots
            if cutoff is not None:
                op["gap_to_cutoff"] = round(op["total_points"] - cutoff, 1)
            elif slots > 0:
                op["gap_to_cutoff"] = 0.0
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
        op["youth_qualifier"] = idx <= youth_slots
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
    events_by_id = {e["id"]: e for e in rules["events"]}

    if baseline is None:
        baseline = compute_standings(scores, rules, youth_roster)
    base_op = next((o for o in baseline["operators"] if o["operator_call"] == op_call), None)
    resolved_qa = (home_qa or (base_op["home_qa"] if base_op else "") or "NA1").upper()

    # Clone scores and replace/inject projected events for this operator
    sim_scores = list(scores)

    # Build area leaders per event so users can simulate by % of leader or raw score
    area_leader_weighted: dict[tuple[str, str], float] = defaultdict(float)
    for row in sim_scores:
        event = events_by_id.get(row["event_id"])
        if not event:
            continue
        wf = weighting_factor_for(row, event, rules)
        w = float(row.get("raw_score") or 0) * wf
        key = (row["event_id"], str(row.get("qa") or "UNKNOWN").upper())
        if w > area_leader_weighted[key]:
            area_leader_weighted[key] = w

    for proj in projected_events:
        eid = str(proj.get("event_id", ""))
        event = events_by_id.get(eid)
        if not event:
            continue
        proj_qa = str(proj.get("qa") or resolved_qa).upper()
        is_multi = bool(proj.get("is_multi_op", False))
        power = str(proj.get("power") or "HIGH").upper()
        is_assisted = bool(proj.get("is_assisted", False))
        max_pts = event_max_points(event, proj_qa)

        wf = weighting_factor_for(
            {"is_multi_op": is_multi, "power": power, "is_assisted": is_assisted},
            event,
            rules,
        )
        leader_w = area_leader_weighted.get((eid, proj_qa)) or 1_000_000.0
        if proj.get("raw_score") not in (None, ""):
            raw_score = int(proj["raw_score"])
        else:
            pct = float(proj.get("percent_of_leader", 100.0))
            pct = max(0.0, min(150.0, pct))
            target_weighted = leader_w * (pct / 100.0)
            raw_score = int(round(target_weighted / wf)) if wf > 0 else 0

        # Remove any existing score for this operator in this event so simulation replaces it cleanly
        sim_scores = [
            s for s in sim_scores
            if not (s["event_id"] == eid and str(s.get("operator_call") or s["callsign"]).upper() == op_call)
        ]
        sim_scores.append({
            "event_id": eid,
            "source": "manual",
            "callsign": op_call,
            "operator_call": op_call,
            "qa": proj_qa,
            "sub_area": str(proj.get("sub_area") or "").upper(),
            "home_qa": resolved_qa,
            "category": "M/S" if is_multi else f"SOAB{power[:2]}{'A' if is_assisted else 'U'}",
            "is_multi_op": is_multi,
            "is_assisted": is_assisted,
            "power": power,
            "raw_score": raw_score,
            "qsos": int(proj.get("qsos") or 0),
            "mults": int(proj.get("mults") or 0),
            "youth_flag": bool(proj.get("youth_flag", False)),
            "source_url": "",
            "fetched_at": "simulation",
            "_max_points": max_pts,
        })

    simulated = compute_standings(sim_scores, rules, youth_roster)
    sim_op = next((o for o in simulated["operators"] if o["operator_call"] == op_call), None)
    qa_peers = [o for o in simulated["operators"] if o["home_qa"] == resolved_qa]
    qa_peers.sort(key=lambda o: (o["qa_rank"] or 9999, -o["total_points"]))

    # Build chronological cumulative progression timeline
    timeline: list[dict[str, Any]] = []
    running_entries: list[dict[str, Any]] = []
    by_eid = {e["event_id"]: e for e in (sim_op["all_events"] if sim_op else [])}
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
            "simulated": any(p.get("event_id") == eid for p in projected_events),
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
