"""Selection Rules v1.01 behaviour: locations, Home QA, limits, and category handling."""
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.wrtc2030 import fetchers, sources
from services.wrtc2030.locations import STATE_AREA, US_NAMES, entity_for, official_2026, station_area
from services.wrtc2030.rules import WRTC_2030_RULES as RULES
from services.wrtc2030.scoring import compute_standings, select_best_events, simulate_operator
from services.wrtc2030.server import WrtcService


def row(call, score, qa=None, event="2026-9adx", op=None, qth="", **extra):
    area = station_area(call, qth) if qa is None else (qa, "")
    return dict(event_id=event, source="raw_3830", callsign=call, operator_call=op or call, category="SO HP",
                power="HIGH", qa=area[0], sub_area=area[1], raw_score=score, **extra)


def standings(*rows, **kwargs):
    return {o["operator_call"]: o for o in compute_standings(list(rows), RULES, **kwargs)["operators"]}


class LocationTests(unittest.TestCase):
    def check(self, cases):
        for (call, qth), expected in cases.items():
            with self.subTest(call=call, qth=qth):
                self.assertEqual(station_area(call, qth), expected)

    def test_every_full_state_name_beats_the_call_district(self):
        for name, state in US_NAMES.items():
            for text in (name, name.title(), f"Smallville, {name}", f"{name} USA"):
                with self.subTest(text=text):
                    self.assertEqual(station_area("K1ABC", text), STATE_AREA[state])

    def test_reported_us_locations(self):
        self.check({
            ("K1LT", "Ohio EM89ps"): ("NA7", ""),
            ("K2PO", "Oregon"): ("NA6", "NORTH"),
            ("WB3X", "South Carolina"): ("NA3", ""),
            ("K8O", "New York"): ("NA1", "W2"),
            ("K4ABC", "West Virginia"): ("NA7", ""),
            ("K4ABC", "Virginia Beach"): ("NA2", ""),
            ("K1ABC", "Kansas City, MO"): ("NA9", ""),
            ("K1ABC", "Washington, D.C."): ("NA1", "W3"),
            ("K1ABC", "Washington"): ("NA6", "NORTH"),
            ("NM2A", "Pulaski, NY WNY"): ("NA1", "W2"),
            ("K4EJ", "FL (WCF)"): ("NA3", ""),
            ("K4BAI", "GA/USA"): ("NA3", ""),
            ("K2MN", "NJ (Zone 08)"): ("NA1", "W2"),
            ("WQ6X", "Ramona, CA."): ("NA5", ""),
            ("WW4XX", "Atlanta"): ("NA3", ""),
            ("W4ABC", "Tennessee in the hills"): ("NA2", ""),
            ("K5ZD", "W8"): ("NA7", ""),
            ("AH7RF", "Texas"): ("NA4", ""),
            ("K1ABC", "Alaska"): ("NA10", "ALASKA"),
        })

    def test_grid_squares(self):
        self.check({
            ("AF4T", "EM86ti"): ("NA2", ""),
            ("NS4X", "EM55GD"): ("NA2", ""),
            ("N4CW", "FM05 - Zone8"): ("NA2", ""),
            ("W0PSY", "DN70ja"): ("NA9", ""),
            ("K1ABC", "FN31pr"): ("NA1", "W1"),
        })

    def test_unlocatable_w4_is_not_guessed(self):
        self.check({("W4EE", "08"): ("UNKNOWN", ""), ("N4IU", ""): ("UNKNOWN", "")})

    def test_rest_of_world_follows_tables_3_and_4(self):
        self.check({(call, ""): area for call, area in {
            "CR3A": ("AF1", "NW"), "EA8RM": ("AF1", "NW"), "ZS6A": ("AF1", "SE"), "FR4KM": ("AF1", "SE"),
            "FM5BH": ("NA11", ""), "FY5KE": ("SA2", "NORTH"), "8P5A": ("NA11", ""), "PJ2ND": ("SA2", "NORTH"),
            "CW5W": ("SA2", "SOUTH"), "CE3CT": ("SA2", "SOUTH"), "PW2K": ("SA1", ""), "OZ1AXG": ("EU3", ""),
            "ON4UN": ("EU2", ""), "HV0A": ("EU5", ""), "IT9ORA": ("EU5", ""), "EU4E": ("EU7", ""),
            "UA2FF": ("EU7", ""), "RA9P": ("AS1", ""), "RA0FF": ("AS4", ""), "UA0SR": ("AS1", ""), "RT0YAA": ("AS1", ""), "UP0L": ("AS1", ""),
            "P3X": ("AS2", ""), "TA2AA": ("AS2", ""), "BY1AA": ("AS3", ""), "9M2AA": ("AS3", ""),
            "9V1YC": ("AS3", ""), "9M6AA": ("OC1", ""), "ZM1A": ("OC2", ""), "VL4D": ("OC2", ""),
            "FP5AA": ("NA10", "EAST"), "KL7RA": ("NA10", "ALASKA"), "WP3A": ("NA11", ""), "KH6AQ": ("OC1", ""),
            "4U1UN": ("NA1", "W2"), "VP9/K1XX": ("NA11", ""), "K1XX/VP9": ("NA11", ""), "M/K1XX": ("EU8", ""),
            "M/DL1ABC/P": ("EU8", ""), "R/DL1ABC": ("EU7", ""), "DL1ABC/M": ("EU3", ""), "P/DL1ABC": ("EU3", ""),
            "ES5TV": ("EU1", "SOUTH"),
        }.items()})

    def test_canada(self):
        self.check({
            ("VE3EJ", ""): ("NA10", "EAST"), ("VE7CV", "British Columbia"): ("NA10", "WEST"),
            ("VE3XYZ", "Alberta"): ("NA10", "WEST"), ("VY2TT", ""): ("NA10", "EAST"),
            ("CZ1A", ""): ("NA10", "WEST"), ("VY1AAA", ""): ("NA10", "WEST"), ("VY0ERC", ""): ("NA10", "EAST"),
        })

    def test_guantanamo_only_for_two_letter_suffixes(self):
        self.assertEqual((entity_for("KG4AB").dxcc, entity_for("KG4USN").dxcc), ("KG4", "K"))


class SelectionTests(unittest.TestCase):
    def test_two_team_leaders_per_dxcc_entity(self):
        ops = standings(row("DL1A", 400), row("DL2B", 390), row("DL3C", 380), row("OK1A", 300),
                        row("OE1A", 200), row("HB9A", 100))
        self.assertEqual([c for c, o in ops.items() if o["standard_qualifier"]], ["DL1A", "DL2B", "OK1A", "OE1A"])
        self.assertTrue(ops["DL3C"]["dxcc_limited"])
        self.assertEqual(ops["DL3C"]["qa_rank"], 3)
        self.assertLess(ops["DL3C"]["gap_to_cutoff"], 0)

    def test_dxcc_limit_exempts_us_and_canada(self):
        ops = standings(*(row(f"W1A{c}", 100, qth="MA") for c in "ABC"), *(row(f"VE3A{c}", 100) for c in "ABC"))
        self.assertTrue(all(o["standard_qualifier"] for o in ops.values()))

    def test_guest_operation_keeps_home_area(self):
        ops = standings(row("8P5A", 900, op="W2QQQ"), row("WW4XX", 100, op="LZ4QQQ", qth="Atlanta"),
                        row("K6RO", 500, op="N4ML", qth="ME"))
        self.assertEqual({c: o["home_qa"] for c, o in ops.items()}, {"W2QQQ": "NA1", "LZ4QQQ": "EU6", "N4ML": "NA1"})
        self.assertTrue(ops["W2QQQ"]["counted_events"][0]["is_out_of_area"])
        self.assertFalse(ops["N4ML"]["counted_events"][0]["is_out_of_area"])

    def test_multi_operators_are_credited_and_duplicate_appearances_void(self):
        ops = standings(row("SJ2W", 1000, op="SM2AAA SM2BBB", is_multi_op=True), row("SM2BBB", 500))
        self.assertNotIn("SJ2W", ops)
        self.assertGreater(ops["SM2AAA"]["total_points"], 0)
        self.assertEqual(ops["SM2BBB"]["total_points"], 0)
        self.assertEqual({e["drop_reason"] for e in ops["SM2BBB"]["dropped_events"]}, {"multiple_entries"})

    def test_hq_stations_neither_score_nor_set_the_maximum(self):
        ops = standings(row("DL1A", 100, event="2027-iaru-hf"),
                        {**row("DA0HQ", 9000, event="2027-iaru-hf"), "category": "HQ"})
        self.assertEqual(list(ops), ["DL1A"])
        self.assertEqual(ops["DL1A"]["total_points"], 1000)

    def test_primary_region_values(self):
        def points(call, event, **kw):
            return standings(row(call, 100, event=event, **kw))[call]["total_points"]
        self.assertEqual([points(c, "2027-arrl-cw") for c in ("W1AW", "VE3EJ", "KL7RA", "XE2B")], [900, 900, 900, 800])
        self.assertEqual([points(c, "2027-wae-cw") for c in ("DL1A", "RA9P")], [900, 800])
        self.assertEqual([points(c, "2027-aa-cw") for c in ("JA1A", "RA9P", "DL1A")], [900, 900, 800])

    def test_alaska_is_separate_only_in_arrl_dx(self):
        def alaska(event):
            return standings(row("KL7RA", 50, event=event), row("VE7CV", 100, event=event))["KL7RA"]["total_points"]
        self.assertEqual(alaska("2027-arrl-cw"), 900)
        self.assertEqual(alaska("2027-cqww-cw"), 500)

    def test_official_2026_area_settles_unlocated_and_guest_operators(self):
        ops = standings(row("N4IU", 100), row("8P5A", 900, op="W2SC"))
        self.assertGreater(ops["N4IU"]["total_points"], 0)
        self.assertEqual(ops["W2SC"]["home_qa"], official_2026()["W2SC"].home_qa)

    def test_unknown_location_earns_nothing(self):
        self.assertEqual(standings(row("W4QQQ", 100))["W4QQQ"]["total_points"], 0)

    def test_best_selection_is_optimal_when_caps_overlap(self):
        def entry(eid, points, multi, away):
            return dict(event_id=eid, wrtc_points=points, is_multi_op=multi, is_out_of_area=away)
        counted, _ = select_best_events([entry("a", 100, True, True), entry("b", 99, True, False),
                                         entry("c", 99, False, True)], 2, 1, 1)
        self.assertEqual({e["event_id"] for e in counted}, {"b", "c"})

    def test_simulated_percentage_of_a_future_leader(self):
        def total(percent, **kw):
            sim = simulate_operator(kw.pop("scores", []), RULES, [], "W1ABC", projected_events=[
                dict(event_id="2027-cqww-cw", percent_of_leader=percent, **kw)])
            self.assertEqual(sim["home_qa"], "NA1")
            return sim["simulated"]["total_points"]
        self.assertEqual(total(80), 800)
        self.assertEqual(total(80, power="LOW"), 720)
        self.assertEqual(total(130), 1000)
        self.assertEqual(total(50, scores=[row("K1ZZ", 4000, event="2027-cqww-cw", qth="ME")]), 500)


class PublishedExampleTests(unittest.TestCase):
    """The organizers' Score Calculation Examples, v1.01 (18 December 2026)."""

    def check(self, event, category, entries, expected):
        rows = []
        for call, score, *other in entries:
            cat, multi, assisted, power = fetchers.classify_category(other[0] if other else category)
            rows.append({**row(call, score, event=event), "category": cat, "is_multi_op": multi,
                         "is_assisted": assisted, "power": power})
        ops = standings(*rows)
        self.assertEqual({c: round(ops[c]["total_points"], 1) for c in expected}, expected)

    def test_multi_op_and_lower_category_substitution(self):
        self.check("2027-wpx-cw", "M2", [("G4ABC", 3e6), ("G3XYZ", 4e6)], {"G4ABC": 605.6})
        self.check("2027-wpx-cw", "M2", [("G4ABC", 3e6), ("G3XYZ", 4e6), ("G5AAA", 5e6, "MS HP")], {"G4ABC": 484.5})

    def test_assisted_and_unassisted_substitution(self):
        self.check("2027-cqww-cw", "", [("YO1SOA", 10e6, "SO(A) HP"), ("9A0SO", 9e6, "SO HP")],
                   {"YO1SOA": 1000, "9A0SO": 1000})
        self.check("2027-cqww-cw", "", [("YO1SOA", 8.5e6, "SO(A) HP"), ("9A0SO", 9e6, "SO HP")],
                   {"YO1SOA": 944.4, "9A0SO": 1000})

    def test_sub_areas(self):
        for event, category, entries, expected in (
            ("2027-arrl-ssb", "SO LP", [("VE1BBB", 2e6), ("VE1MAX", 3e6), ("VE4AAA", 1e6), ("VE4MAX", 1.5e6)],
             {"VE1BBB": 540, "VE4AAA": 540}),
            ("2027-cqww-cw", "SO HP", [("CN8AA", 5e6), ("CN8MAX", 8e6), ("ZS6XYZ", 3e6), ("ZS6MAX", 4e6)],
             {"CN8AA": 625, "ZS6XYZ": 750}),
            ("2027-wpx-ssb", "SO(A) LP", [("HK3A", 6e6), ("CE3BB", 4e6), ("CE3MAX", 5e6)],
             {"HK3A": 855, "CE3BB": 684}),
            ("2027-wae-cw", "MS HP", [("OH2A", 2e6), ("OH2MAX", 4e6), ("YL2B", 3e6), ("YL2MAX", 5e6)],
             {"OH2A": 405, "YL2B": 486}),
            ("2027-iaru-hf", "SO HP", [("K1AA", 3e6), ("K1MAX", 4e6), ("N3CC", 2e6), ("N3MAX", 2.5e6)],
             {"K1AA": 750, "N3CC": 800}),
            ("2027-arrl-cw", "M2", [("VE6XX", 4e6), ("VE6MAX", 5e6), ("KL7YY", 2e6)], {"VE6XX": 612, "KL7YY": 765}),
        ):
            with self.subTest(event=event):
                self.check(event, category, entries, expected)

    def test_na6_north_and_south(self):
        rows = [{**row(call, score, event="2027-aa-cw", qth=qth), "category": "SO LP", "power": "LOW"}
                for call, score, qth in (("K7WA", 5e5, "WA"), ("K7MAX", 1e6, "WA"), ("N7NV", 8e5, "NV"))]
        ops = standings(*rows)
        self.assertEqual((ops["K7WA"]["total_points"], ops["N7NV"]["total_points"]), (360, 720))


class CategoryTests(unittest.TestCase):
    def test_sponsor_and_3830_categories(self):
        cases = {  # text: (multi, assisted, power)
            "MULTI-SINGLE HIGH": (True, False, "HIGH"), "MULTI-SINGLE LOW": (True, False, "LOW"),
            "MULTI-TWO": (True, False, "HIGH"), "SA HIGH ALL": (False, True, "HIGH"),
            "SO LOW 15M": (False, False, "LOW"), "M2LP": (True, False, "LOW"), "MSHP": (True, False, "HIGH"),
            "SOU-MIX-LP": (False, True, "LOW"), "SO SSB LP": (False, False, "LOW"), "M/S HP": (True, False, "HIGH"),
            "SO2BAND LP": (False, False, "LOW"), "SO(A)AB HP": (False, True, "HIGH"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(fetchers.classify_category(text)[1:], expected)

    def test_sponsor_multi_op_lists_every_operator(self):
        entry = sources.score("CR3A", "M2LP", "100", "1", "1", "OM2ADM, OM3RM @CR3DX (Youth)")
        self.assertEqual((entry["operator_call"], entry["qa"]), ("OM2ADM OM3RM", "AF1"))


class SubmissionTests(unittest.TestCase):
    URL = "https://www.3830scores.com/showrumor.php?arg=abc"

    def test_submission_page(self):
        page = ('Operator(s): <a href="findcall.php?call=OM2ADM">OM2ADM</a> <a href="x">OM3RM</a> <br/>'
                "Class: M/S<br/>QTH: Porto Moniz<br/>")
        with patch.object(fetchers, "polite_get", return_value=page):
            self.assertEqual(fetchers.submission_details(self.URL), ("PORTO MONIZ", "OM2ADM OM3RM"))

    def test_old_location_cache_is_upgraded_and_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            old = sqlite3.connect(path)
            old.execute("CREATE TABLE station_locations (url TEXT PRIMARY KEY, qth TEXT NOT NULL)")
            old.execute("INSERT INTO station_locations VALUES (?, 'Ohio')", (self.URL,))
            old.commit()
            old.close()
            service = WrtcService(path)
            self.addCleanup(service.close)
            self.assertEqual(service.store.station_locations(), {self.URL: ("Ohio", None)})
            service.store.save_location(self.URL, "OHIO", "K1LT K8AAA")
            entry = row("K1LT", 100, qa="NA1", source_url=self.URL, is_multi_op=True)
            with patch("services.wrtc2030.server.fetch_event_source", return_value=([entry], "x", "ok")):
                service.refresh_sources("2026-9adx", "raw_3830")
            saved, = service.store.get_scores()
            self.assertEqual((saved["qa"], saved["sub_area"], saved["operator_call"]), ("NA7", "", "K1LT K8AAA"))
