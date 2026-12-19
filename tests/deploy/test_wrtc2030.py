import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.wrtc2030.fetchers import (  # noqa: E402
    parse_3830_raw_html,
    parse_scores_csv,
    validate_url,
)
from services.wrtc2030.rules import WRTC_2030_RULES, sample_seed_data  # noqa: E402
from services.wrtc2030.scoring import (  # noqa: E402
    compute_standings,
    select_best_events,
    simulate_operator,
    weighting_factor_for,
)
from services.wrtc2030.store import WrtcStore  # noqa: E402


class Wrtc2030RulesAndScoringTests(unittest.TestCase):
    def test_rules_structure_matches_v101(self):
        self.assertEqual(len(WRTC_2030_RULES["events"]), 24)
        self.assertEqual(len(WRTC_2030_RULES["qualification_areas"]), 29)
        self.assertEqual(sum(a["slots"] for a in WRTC_2030_RULES["qualification_areas"]), 50)
        self.assertEqual(WRTC_2030_RULES["youth_slots"], 3)
        self.assertEqual(WRTC_2030_RULES["youth_best_n"], 6)
        self.assertEqual(WRTC_2030_RULES["youth_max_multi_op"], 2)
        self.assertEqual(WRTC_2030_RULES["youth_max_out_of_area"], 4)

    def test_table5_lower_tier_raises_higher_tier_denominator(self):
        # SO_HP (lower in Table 5) scores 2,000,000; SOA_HP (higher) scores 1,000,000.
        # SOA_HP denominator must be 2,000,000 -> 500.0 pts, while SO_HP gets 1000.0 pts.
        scores = [
            {
                "event_id": "2026-9adx",
                "source": "final_sponsor",
                "callsign": "K1SO",
                "operator_call": "K1SO",
                "qa": "NA1",
                "sub_area": "W1",
                "home_qa": "NA1",
                "category": "SOABHP",
                "is_multi_op": False,
                "is_assisted": False,
                "power": "HIGH",
                "raw_score": 2_000_000,
            },
            {
                "event_id": "2026-9adx",
                "source": "final_sponsor",
                "callsign": "K1SOA",
                "operator_call": "K1SOA",
                "qa": "NA1",
                "sub_area": "W1",
                "home_qa": "NA1",
                "category": "SOABHP(A)",
                "is_multi_op": False,
                "is_assisted": True,
                "power": "HIGH",
                "raw_score": 1_000_000,
            },
        ]
        result = compute_standings(scores, WRTC_2030_RULES)
        by_call = {o["operator_call"]: o for o in result["operators"]}
        self.assertEqual(by_call["K1SO"]["total_points"], 1000.0)
        self.assertEqual(by_call["K1SOA"]["total_points"], 500.0)

    def test_category_weighting_factors(self):
        event = WRTC_2030_RULES["events"][0]
        self.assertEqual(weighting_factor_for({"category": "SOABHP", "power": "HIGH"}, event, WRTC_2030_RULES), 1.0)
        self.assertEqual(weighting_factor_for({"category": "SOABLP", "power": "LOW"}, event, WRTC_2030_RULES), 0.9)
        self.assertEqual(weighting_factor_for({"category": "M/S", "is_multi_op": True, "power": "HIGH"}, event, WRTC_2030_RULES), 0.9)
        self.assertEqual(weighting_factor_for({"category": "M/S", "is_multi_op": True, "power": "LOW"}, event, WRTC_2030_RULES), 0.8)
        self.assertEqual(weighting_factor_for({"category": "M/2", "is_multi_op": True, "power": "HIGH"}, event, WRTC_2030_RULES), 0.85)
        self.assertEqual(weighting_factor_for({"category": "M/M", "is_multi_op": True, "power": "HIGH"}, event, WRTC_2030_RULES), 0.75)

    def test_best_n_caps_multi_op_and_out_of_area(self):
        entries = [
            {"event_id": f"e{i}", "wrtc_points": 900.0 - i, "is_multi_op": i < 4, "is_out_of_area": i >= 2 and i < 6}
            for i in range(8)
        ]
        counted, dropped = select_best_events(entries, max_events=6, max_multi_op=2, max_out_of_area=2)
        self.assertEqual(len(counted), 6)
        self.assertLessEqual(sum(1 for e in counted if e["is_multi_op"]), 2)
        self.assertLessEqual(sum(1 for e in counted if e["is_out_of_area"]), 2)
        self.assertEqual(len(dropped), 2)

    def test_youth_excludes_standard_qualifiers(self):
        scores, youth = sample_seed_data(WRTC_2030_RULES)
        result = compute_standings(scores, WRTC_2030_RULES, youth_roster=youth)
        by_call = {o["operator_call"]: o for o in result["operators"]}
        # JA1DEMO (AS4), S51DEMO (EU6), and W3DEMO (NA1, 3 slots) qualify via standard QA slots
        self.assertTrue(by_call["JA1DEMO"]["standard_qualifier"])
        self.assertFalse(by_call["JA1DEMO"]["youth_qualifier"])
        self.assertTrue(by_call["S51DEMO"]["standard_qualifier"])
        self.assertFalse(by_call["S51DEMO"]["youth_qualifier"])
        self.assertTrue(by_call["W3DEMO"]["standard_qualifier"])
        self.assertFalse(by_call["W3DEMO"]["youth_qualifier"])
        self.assertEqual([q["operator_call"] for q in result["youth_qualifiers"]], ["N4DEMO"])

    def test_simulation_returns_delta_and_timeline(self):
        scores, youth = sample_seed_data(WRTC_2030_RULES)
        sim = simulate_operator(
            scores,
            WRTC_2030_RULES,
            youth,
            operator_call="W3DEMO",
            home_qa="NA1",
            projected_events=[{"event_id": "2027-iaru-hf", "percent_of_leader": 95, "power": "HIGH"}],
        )
        self.assertGreater(sim["delta_points"], 0)
        self.assertEqual(len(sim["timeline"]), 24)
        self.assertTrue(any(p["simulated"] for p in sim["timeline"]))


class Wrtc2030StoreAndFetcherTests(unittest.TestCase):
    def test_youth_roster_import_export_and_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = WrtcStore(Path(tmp) / "test.sqlite3")
            try:
                imported = store.import_youth_payload(
                    "callsign,name,birth_year,home_qa,eligible,notes\nK1YTH,Alex,2006,NA1,true,YOTA\n"
                )
                self.assertEqual(imported, 1)
                exported = json.loads(store.export_youth("json"))
                self.assertEqual(exported["youth"][0]["callsign"], "K1YTH")
                self.assertIn("K1YTH", store.export_youth("csv"))
                self.assertTrue(store.delete_youth("K1YTH"))
                self.assertEqual(store.list_youth(), [])
            finally:
                store.close()

    def test_3830_html_and_arrl_tsv_parsers(self):
        html = """
        <table>
          <tr><th>Call</th><th>Class</th><th>QSOs</th><th>Mults</th><th>Hrs</th><th>Score</th><th>QTH</th></tr>
          <tr><td>K1TEST</td><td>SOABHP</td><td>1200</td><td>300</td><td>24.0</td><td>1,234,567</td><td>MA</td></tr>
        </table>
        """
        rows = parse_3830_raw_html(html, "2026-9adx", "https://www.3830scores.com/")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["callsign"], "K1TEST")
        self.assertEqual(rows[0]["raw_score"], 1234567)
        self.assertEqual(rows[0]["qa"], "NA1")

        tsv = "callsign\tcategory\tscore\tqsos\tmults\tqth\nN4TEST\tSOABLP\t850000\t900\t210\tNC\n"
        trows = parse_scores_csv(tsv, "2027-arrl-cw", source="final_sponsor")
        self.assertEqual(len(trows), 1)
        self.assertEqual(trows[0]["callsign"], "N4TEST")
        self.assertEqual(trows[0]["power"], "LOW")

    def test_allowlist_blocks_ssrf_hosts(self):
        self.assertEqual(validate_url("https://www.3830scores.com/"), "https://www.3830scores.com/")
        with self.assertRaises(ValueError):
            validate_url("http://169.254.169.254/latest/meta-data/")
        with self.assertRaises(ValueError):
            validate_url("file:///etc/passwd")


if __name__ == "__main__":
    unittest.main()
