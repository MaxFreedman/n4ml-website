from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.wrtc2030 import fetchers  # noqa: E402
from services.wrtc2030.fetchers import (  # noqa: E402
    parse_3830_raw_html,
    parse_scores_csv,
    validate_url,
)
from services.wrtc2030.rules import WRTC_2030_RULES  # noqa: E402
from services.wrtc2030.scoring import (  # noqa: E402
    compute_standings,
    select_best_events,
    weighting_factor_for,
)
from services.wrtc2030.server import WrtcService
from services.wrtc2030.store import WrtcStore  # noqa: E402


def entry(call, qa, sub_area, score, **extra):
    return {"event_id": "2026-9adx", "source": "final_sponsor", "callsign": call, "qa": qa, "sub_area": sub_area,
            "category": "SOABHP", "raw_score": score, **extra}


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
        scores = [entry("K1SO", "NA1", "W1", 2_000_000), entry("K1SOA", "NA1", "W1", 1_000_000, is_assisted=True)]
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
        scores = [
            entry("K1DEMO", "NA1", "W1", 100), entry("N2DEMO", "NA1", "W2", 94), entry("W3DEMO", "NA1", "W3", 88),
            entry("K4DEMO", "NA2", "", 100), entry("N4DEMO", "NA2", "", 91),
            entry("S51DEMO", "EU6", "", 95, category="MS", is_multi_op=True), entry("JA1DEMO", "AS4", "", 100),
        ]
        youth = [{"callsign": call} for call in ("W3DEMO", "N4DEMO", "S51DEMO", "JA1DEMO")]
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

    def test_youth_import_defaults_a_missing_eligible_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = WrtcStore(Path(tmp) / "test.sqlite3")
            self.addCleanup(store.close)
            store.import_youth_payload("callsign,name,birth_year,home_qa,eligible\nK1AAA,Alex,2006,NA1\n"
                                       "K1BBB,Alex,2006,NA1,\nK1CCC,Alex,2006,NA1,no\n")
            self.assertEqual({y["callsign"]: y["eligible"] for y in store.list_youth()},
                             {"K1AAA": 1, "K1BBB": 1, "K1CCC": 0})

    def test_blank_operator_note_does_not_abort_the_page(self):
        cells = "".join(f"<tr><td>{call}</td><td>100</td></tr>" for call in ("N4ML( @K1XX)", "N5ML( )", "W1AW"))
        rows = parse_3830_raw_html(f"<table><tr><th>Call</th><th>Score</th></tr>{cells}</table>", "2026-9adx")
        self.assertEqual([r["operator_call"] for r in rows], ["N4ML", "N5ML", "W1AW"])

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

    def test_live_9a_layout_refresh_and_restart(self):
        header = "<tr><td>Call</td><td>OpMode</td><td>Op Time</td><td>Score</td></tr>"
        link = "showrumor.php?arg=example"
        entry = f'<tr><td><a href="{link}">K6RO(N4ML)</a></td><td>SO2R</td><td>12:30</td><td>5,190,955</td></tr>'
        html = f"""
        9A DX Contest &nbsp; 2026 &nbsp; Dec 19 &nbsp; Claimed Scores
        <table><table>
        <tr><td>SO Mixed HP</td></tr>{header}{entry}
        <tr><td>SO Mixed Youth HP</td></tr>{header}{entry}
        <tr><td>SO CW LP</td></tr>{header}
        <tr><td>W&#216;ABC(@K1XYZ)</td><td>SO2R</td><td>2</td><td>321</td></tr>
        </table>
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            service = WrtcService(path)
            self.assertEqual(service.store.get_scores(), [])
            self.assertEqual(service.store.list_youth(), [])
            service.store.save_location("https://www.3830scores.com/" + link, "ME")
            with patch("services.wrtc2030.fetchers.polite_get", return_value=html):
                result = service.refresh_sources("2026-9adx")
            self.assertEqual(result["results"][0]["count"], 2)
            self.assertEqual(result["results"][1]["status"], "skipped")
            with patch("services.wrtc2030.fetchers.polite_get", return_value=html.split("<table>")[0]):
                self.assertEqual(service.refresh_sources("2026-9adx")["results"][0]["status"], "error")
            service.close()
            service = WrtcService(path)
            rows = {r["callsign"]: r for r in service.store.get_scores()}
            service.close()
            self.assertEqual(set(rows), {"K6RO", "W0ABC"})
            row = rows["K6RO"]
            self.assertEqual((row["operator_call"], row["qa"], row["sub_area"]), ("N4ML", "NA1", "W1"))
            self.assertEqual((row["raw_score"], row["hours"], row["youth_flag"]), (5190955, 12.5, 1))
            self.assertEqual((rows["W0ABC"]["operator_call"], rows["W0ABC"]["power"]), ("W0ABC", "LOW"))

    def test_future_event_never_fetches_old_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = WrtcService(Path(tmp) / "test.db")
            service.rules = {"events": [{"id": "future", "date": "2999-12-19"}]}
            with patch("services.wrtc2030.server.fetch_event_source") as fetch:
                service.refresh_sources()
                fetch.assert_not_called()
            service.close()

    def test_allowlist_blocks_ssrf_hosts(self):
        self.assertEqual(validate_url("https://www.3830scores.com/"), "https://www.3830scores.com/")
        with self.assertRaises(ValueError):
            validate_url("http://169.254.169.254/latest/meta-data/")
        with self.assertRaises(ValueError):
            validate_url("file:///etc/passwd")

    def test_redirect_to_a_blocked_host_is_not_followed(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                if self.path == "/page":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"ok")
                    return
                host = "localhost" if self.path == "/allowed" else "127.0.0.1"
                self.send_response(302)
                self.send_header("Location", f"http://{host}:{self.server.server_port}/page")
                self.end_headers()

            def log_message(self, *args):
                pass
        http = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(http.server_close)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        base = f"http://localhost:{http.server_port}"
        with patch.object(fetchers, "ALLOWED_HOSTS", {"localhost"}), patch.object(fetchers, "MIN_HOST_INTERVAL_SECONDS", 0):
            self.assertEqual(fetchers.polite_get(base + "/allowed"), "ok")
            seen.clear()
            with self.assertRaisesRegex(ValueError, "allowlist"):
                fetchers.polite_get(base + "/blocked")
        self.assertEqual(seen, ["/blocked"])


if __name__ == "__main__":
    unittest.main()
