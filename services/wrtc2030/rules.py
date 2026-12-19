"""WRTC 2030 official Selection Rules v1.01 (December 18, 2026).

Source: https://www.wrtc2030.hr/competition/selection-rules/
"""

from __future__ import annotations

from typing import Any

QUALIFICATION_AREAS: list[dict[str, Any]] = [
    {"code": "EU1", "name": "Northern Europe (ES, JW, JX, LA, LY, OH, OH0, OJ0, OY, SM, TF, YL)", "slots": 2, "sub_areas": ["NORTH", "SOUTH"]},
    {"code": "EU2", "name": "Western Europe (3A, C3, F, LX, ON, PA)", "slots": 2, "sub_areas": []},
    {"code": "EU3", "name": "Central Europe (DL, OE, OK, OZ, HB9, HB0)", "slots": 4, "sub_areas": []},
    {"code": "EU4", "name": "Iberia (CT, CU, EA, EA6, ZB)", "slots": 2, "sub_areas": []},
    {"code": "EU5", "name": "Italy & Med (9H, I, IS0, T7, TK, HV)", "slots": 2, "sub_areas": []},
    {"code": "EU6", "name": "SE Europe (4O, 9A, E7, LZ, S5, SV, SV5, SV9, YO, YU, Z3, Z6, ZA)", "slots": 4, "sub_areas": []},
    {"code": "EU7", "name": "EU Russia & Belarus (EU, UA1-6, UA2)", "slots": 2, "sub_areas": []},
    {"code": "EU8", "name": "UK & Ireland (EI, G, GD, GI, GJ, GM, GU, GW)", "slots": 2, "sub_areas": []},
    {"code": "EU9", "name": "East-Central Europe (ER, HA, OM, SP, UR)", "slots": 3, "sub_areas": []},
    {"code": "NA1", "name": "US Northeast (W1, W2, W3, 4U1UN)", "slots": 3, "sub_areas": ["W1", "W2", "W3"]},
    {"code": "NA2", "name": "W4 North (KY, VA, TN, NC)", "slots": 1, "sub_areas": []},
    {"code": "NA3", "name": "W4 South (AL, GA, SC, FL)", "slots": 1, "sub_areas": []},
    {"code": "NA4", "name": "US South-Central (W5: TX, NM, OK, AR, LA, MS)", "slots": 1, "sub_areas": []},
    {"code": "NA5", "name": "California (W6)", "slots": 2, "sub_areas": []},
    {"code": "NA6", "name": "US Northwest & Southwest (W7)", "slots": 1, "sub_areas": ["NORTH", "SOUTH"]},
    {"code": "NA7", "name": "US Great Lakes East (W8: MI, OH, WV)", "slots": 1, "sub_areas": []},
    {"code": "NA8", "name": "US Midwest (W9: WI, IL, IN)", "slots": 1, "sub_areas": []},
    {"code": "NA9", "name": "US Plains (W0: ND, SD, MN, NE, IA, CO, KS, MO)", "slots": 1, "sub_areas": []},
    {"code": "NA10", "name": "Canada, Alaska & FP (VE, KL7, FP)", "slots": 3, "sub_areas": ["EAST", "WEST"]},
    {"code": "NA11", "name": "CQ Zones 6-8 & VP9", "slots": 1, "sub_areas": []},
    {"code": "AS1", "name": "CQ Zones 17, 18, 23 (ex BY) + UA9 Zone 16", "slots": 1, "sub_areas": []},
    {"code": "AS2", "name": "Asia Zone 20 & Zone 21", "slots": 1, "sub_areas": []},
    {"code": "AS3", "name": "CQ Zones 22, 24, 26, BY Zone 23, 9M2, 9V", "slots": 1, "sub_areas": []},
    {"code": "AS4", "name": "CQ Zones 19 & 25 (HL, JA)", "slots": 2, "sub_areas": []},
    {"code": "AF1", "name": "Africa (CQ Zones 33-39)", "slots": 2, "sub_areas": ["NW", "SE"]},
    {"code": "SA1", "name": "CQ Zone 11 (PY-ZP)", "slots": 1, "sub_areas": []},
    {"code": "SA2", "name": "CQ Zones 9, 10, 12, 13", "slots": 1, "sub_areas": ["NORTH", "SOUTH"]},
    {"code": "OC1", "name": "CQ Zones 27, 28, 31 (ex 9M2/9V)", "slots": 1, "sub_areas": []},
    {"code": "OC2", "name": "CQ Zones 29, 30, 32", "slots": 1, "sub_areas": []},
]

W_VE_QAS = {"NA1", "NA2", "NA3", "NA4", "NA5", "NA6", "NA7", "NA8", "NA9", "NA10"}
ASIA_QAS = {"AS1", "AS2", "AS3", "AS4"}
WAE_EU_QAS = {"EU1", "EU2", "EU3", "EU4", "EU5", "EU6", "EU7", "EU8", "EU9"}

EVENTS: list[dict[str, Any]] = [
    {"id": "2026-9adx", "name": "9A DX Contest (Mixed) 2026", "short_name": "9A DX 26", "date": "2026-12-19", "max_points": 1000, "has_assisted_split": True, "source_3830_url": "https://www.3830scores.com/currecscores.php?arg=Rv7J0izV7nnneU", "source_sponsor_url": "https://9adx-contest.com/logs_received_2026.php"},
    {"id": "2027-arrl-cw", "name": "ARRL International DX CW 2027", "short_name": "ARRL CW 27", "date": "2027-02-20", "max_points": 800, "regional_points": {q: 900 for q in W_VE_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://contests.arrl.org/scores.php?cn=dxcw"},
    {"id": "2027-arrl-ssb", "name": "ARRL International DX SSB 2027", "short_name": "ARRL SSB 27", "date": "2027-03-06", "max_points": 800, "regional_points": {q: 900 for q in W_VE_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://contests.arrl.org/scores.php?cn=dxph"},
    {"id": "2027-wpx-ssb", "name": "CQ WW WPX SSB 2027", "short_name": "WPX SSB 27", "date": "2027-03-27", "max_points": 950, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqwpx.com/scoresph.htm"},
    {"id": "2027-wpx-cw", "name": "CQ WW WPX CW 2027", "short_name": "WPX CW 27", "date": "2027-05-29", "max_points": 950, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqwpx.com/scorescw.htm"},
    {"id": "2027-aa-cw", "name": "All Asian DX CW 2027", "short_name": "AA CW 27", "date": "2027-06-19", "max_points": 800, "regional_points": {q: 900 for q in ASIA_QAS}, "has_assisted_split": False, "source_3830_url": "", "source_sponsor_url": "https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx_results_eng.html"},
    {"id": "2027-iaru-hf", "name": "IARU HF World Championship 2027", "short_name": "IARU HF 27", "date": "2027-07-10", "max_points": 1000, "has_assisted_split": False, "source_3830_url": "", "source_sponsor_url": "https://contests.arrl.org/scores.php?cn=iaruhf"},
    {"id": "2027-wae-cw", "name": "WAE DX CW 2027", "short_name": "WAE CW 27", "date": "2027-08-14", "max_points": 800, "regional_points": {q: 900 for q in WAE_EU_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://dxhf2.darc.de/~waecwlog/arch_res.cgi?form=referat&lang=en"},
    {"id": "2027-aa-ssb", "name": "All Asian DX SSB 2027", "short_name": "AA SSB 27", "date": "2027-09-04", "max_points": 800, "regional_points": {q: 900 for q in ASIA_QAS}, "has_assisted_split": False, "source_3830_url": "", "source_sponsor_url": "https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx_results_eng.html"},
    {"id": "2027-wae-ssb", "name": "WAE DX SSB 2027", "short_name": "WAE SSB 27", "date": "2027-09-11", "max_points": 800, "regional_points": {q: 900 for q in WAE_EU_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://dxhf2.darc.de/~waessblog/arch_res.cgi?form=referat&lang=en"},
    {"id": "2027-cqww-ssb", "name": "CQ WW DX SSB 2027", "short_name": "CQWW SSB 27", "date": "2027-10-30", "max_points": 1000, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqww.com/scoresph.htm"},
    {"id": "2027-cqww-cw", "name": "CQ WW DX CW 2027", "short_name": "CQWW CW 27", "date": "2027-11-27", "max_points": 1000, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqww.com/scorescw.htm"},
    {"id": "2027-9adx", "name": "9A DX Contest (Mixed) 2027", "short_name": "9A DX 27", "date": "2027-12-18", "max_points": 1000, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://9adx-contest.com/index.php"},
    {"id": "2028-arrl-cw", "name": "ARRL International DX CW 2028", "short_name": "ARRL CW 28", "date": "2028-02-19", "max_points": 800, "regional_points": {q: 900 for q in W_VE_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://contests.arrl.org/scores.php?cn=dxcw"},
    {"id": "2028-arrl-ssb", "name": "ARRL International DX SSB 2028", "short_name": "ARRL SSB 28", "date": "2028-03-04", "max_points": 800, "regional_points": {q: 900 for q in W_VE_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://contests.arrl.org/scores.php?cn=dxph"},
    {"id": "2028-wpx-ssb", "name": "CQ WW WPX SSB 2028", "short_name": "WPX SSB 28", "date": "2028-03-25", "max_points": 950, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqwpx.com/scoresph.htm"},
    {"id": "2028-wpx-cw", "name": "CQ WW WPX CW 2028", "short_name": "WPX CW 28", "date": "2028-05-27", "max_points": 950, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqwpx.com/scorescw.htm"},
    {"id": "2028-aa-cw", "name": "All Asian DX CW 2028", "short_name": "AA CW 28", "date": "2028-06-17", "max_points": 800, "regional_points": {q: 900 for q in ASIA_QAS}, "has_assisted_split": False, "source_3830_url": "", "source_sponsor_url": "https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx_results_eng.html"},
    {"id": "2028-iaru-hf", "name": "IARU HF World Championship 2028", "short_name": "IARU HF 28", "date": "2028-07-08", "max_points": 1000, "has_assisted_split": False, "source_3830_url": "", "source_sponsor_url": "https://contests.arrl.org/scores.php?cn=iaruhf"},
    {"id": "2028-wae-cw", "name": "WAE DX CW 2028", "short_name": "WAE CW 28", "date": "2028-08-12", "max_points": 800, "regional_points": {q: 900 for q in WAE_EU_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://dxhf2.darc.de/~waecwlog/arch_res.cgi?form=referat&lang=en"},
    {"id": "2028-aa-ssb", "name": "All Asian DX SSB 2028", "short_name": "AA SSB 28", "date": "2028-09-02", "max_points": 800, "regional_points": {q: 900 for q in ASIA_QAS}, "has_assisted_split": False, "source_3830_url": "", "source_sponsor_url": "https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx_results_eng.html"},
    {"id": "2028-wae-ssb", "name": "WAE DX SSB 2028", "short_name": "WAE SSB 28", "date": "2028-09-09", "max_points": 800, "regional_points": {q: 900 for q in WAE_EU_QAS}, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://dxhf2.darc.de/~waessblog/arch_res.cgi?form=referat&lang=en"},
    {"id": "2028-cqww-ssb", "name": "CQ WW DX SSB 2028", "short_name": "CQWW SSB 28", "date": "2028-10-28", "max_points": 1000, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqww.com/scoresph.htm"},
    {"id": "2028-cqww-cw", "name": "CQ WW DX CW 2028", "short_name": "CQWW CW 28", "date": "2028-11-25", "max_points": 1000, "has_assisted_split": True, "source_3830_url": "", "source_sponsor_url": "https://cqww.com/scorescw.htm"},
]

WRTC_2030_RULES: dict[str, Any] = {
    "title": "WRTC 2030 Selection Rules v1.01",
    "version": "1.01 (2026-12-18)",
    "cycle": "Dec 19, 2026 – Nov 26, 2028",
    "source_url": "https://www.wrtc2030.hr/competition/selection-rules/",
    "standard_best_n": 10,
    "standard_max_multi_op": 3,
    "standard_max_out_of_area": 3,
    "youth_best_n": 6,
    "youth_max_multi_op": 2,
    "youth_max_out_of_area": 4,
    "youth_slots": 3,
    "youth_min_birth_year": 2002,
    "youth_dob_cutoff": "2001-12-20",
    "weights": {
        "so_hp": 1.00,
        "so_hp_assisted": 1.00,
        "so_lp": 0.90,
        "so_lp_assisted": 0.90,
        "so_qrp": 0.90,
        "multi_single_hp": 0.90,
        "multi_single_lp": 0.80,
        "multi_two": 0.85,
        "multi_two_lp": 0.80,
        "multi_multi": 0.75,
        "multi_op": 0.90,
    },
    "comparison_order": ["MM", "M2", "MS", "SOA_HP", "SO_HP", "SOA_LP", "SO_LP"],
    "qualification_areas": QUALIFICATION_AREAS,
    "events": EVENTS,
    "notes": [
        "Official WRTC points are computed from sponsor final results; 3830/raw scores are provisional.",
        "Table 5 hierarchy: MM -> M2 -> MS -> SOA HP -> SO HP -> SOA LP -> SO LP (lower categories can raise denominators for higher categories).",
        "Youth applicants must be under 25 on Dec 20, 2026 (born after Dec 20, 2001).",
    ],
}


def sample_seed_data(rules: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate small, clearly-labeled illustrative demo entries if the DB is empty."""
    sample_events = ["2026-9adx", "2027-arrl-cw", "2027-wpx-ssb", "2027-iaru-hf"]
    demo_ops = [
        ("K1DEMO", "NA1", "W1", "SOABHP", 1.0, False, False, "HIGH", False),
        ("N2DEMO", "NA1", "W2", "SOABHP", 0.94, False, True, "HIGH", False),
        ("W3DEMO", "NA1", "W3", "SOABLP", 0.88, False, False, "LOW", True),
        ("K4DEMO", "NA2", "", "SOABHP", 1.0, False, False, "HIGH", False),
        ("N4DEMO", "NA2", "", "SOABHP", 0.91, False, True, "HIGH", True),
        ("DL1DEMO", "EU3", "", "SOABHP", 1.0, False, False, "HIGH", False),
        ("9A1DEMO", "EU6", "", "SOABHP", 1.0, False, False, "HIGH", False),
        ("S51DEMO", "EU6", "", "MS", 0.95, True, True, "HIGH", True),
        ("JA1DEMO", "AS4", "", "SOABHP", 1.0, False, False, "HIGH", True),
    ]
    scores: list[dict[str, Any]] = []
    for idx, eid in enumerate(sample_events):
        base = 2_000_000 + idx * 450_000
        for call, qa, sub, cat, ratio, is_m, is_a, pwr, _is_y in demo_ops:
            if eid == "2027-iaru-hf" and call == "W3DEMO":
                continue
            scores.append({
                "event_id": eid,
                "source": "raw_3830",
                "callsign": call,
                "operator_call": call,
                "qa": qa,
                "sub_area": sub,
                "home_qa": qa,
                "category": cat,
                "is_multi_op": is_m,
                "is_assisted": is_a,
                "power": pwr,
                "raw_score": int(base * ratio),
                "qsos": int(1400 * ratio + idx * 120),
                "mults": int(310 * ratio + idx * 20),
                "youth_flag": False,
                "source_url": "",
                "fetched_at": "demo-seed",
            })
    youth = [
        {"callsign": "W3DEMO", "name": "Demo Youth NA1", "birth_year": 2005, "home_qa": "NA1", "eligible": True, "source": "manual", "notes": "Illustrative demo entry"},
        {"callsign": "N4DEMO", "name": "Demo Youth NA2", "birth_year": 2004, "home_qa": "NA2", "eligible": True, "source": "manual", "notes": "Illustrative demo entry"},
        {"callsign": "S51DEMO", "name": "Demo Youth EU6", "birth_year": 2003, "home_qa": "EU6", "eligible": True, "source": "manual", "notes": "Illustrative demo entry"},
        {"callsign": "JA1DEMO", "name": "Demo Youth AS4", "birth_year": 2006, "home_qa": "AS4", "eligible": True, "source": "manual", "notes": "Illustrative demo entry"},
    ]
    return scores, youth
