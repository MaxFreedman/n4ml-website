from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.wrtc2030 import sources
from services.wrtc2030.server import WrtcService


class AutomaticResultsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.service = WrtcService(Path(tmp.name) / "scores.db")
        self.addCleanup(self.service.close)
        self.event = self.service.rules["events"][0]
        self.service.rules["events"] = [self.event]

    def test_claim_discovery_rejects_wrong_year_and_finds_archive(self):
        self.event["source_3830_url"] = ""
        listing = '<a href="currecscores.php?arg=x">9A DX Contest</a>'
        catalog = '<a href="listeditions.php?arg=y">9A DX Contest</a>'
        edition = '<tr><td>2026</td><td><a href="editionscores.php?arg=z">Scores</a></td></tr>'
        body = ("9A DX Contest 2026 Dec 19 Claimed Scores<table><tr><td>Call</td><td>Score</td></tr>"
                "<tr><td>K6RO(N4ML)</td><td>5200</td></tr></table>")
        pages = [listing, body.replace("2026", "2025"), catalog, edition, body]
        with patch.object(sources.http, "polite_get", side_effect=pages):
            self.service.refresh_sources(source_filter="raw_3830")
        self.assertTrue(self.event["source_3830_url"].endswith("editionscores.php?arg=z"))
        self.assertEqual(self.service.store.get_scores()[0]["operator_call"], "N4ML")

    def test_sponsor_waits_then_overrides_claim_without_losing_operator(self):
        self.service.store.upsert_scores([dict(event_id=self.event["id"], source="raw_3830",
            callsign="K6RO", operator_call="N4ML", qa="NA1", sub_area="W1", raw_score=5200, youth_flag=True)])
        index = '<a href="9A_DX_results_2026.php">Results</a>'
        result = ('Official results of the 9A DX Contest 2026<h4 class="dx-cat">B01 – High Power</h4>'
                  '<table><tr><th>Call</th></tr><tr><td>1</td><td>K6RO</td><td>10</td>'
                  '<td>5</td><td>5.100</td></tr></table>')
        pages = [index.replace("2026", "2025"), index, result, index, result.replace("2026", "2025")]
        with patch.object(sources.http, "polite_get", side_effect=pages):
            for status, points in [("skipped", 5200), ("ok", 5100), ("error", 5100)]:
                run = self.service.refresh_sources(source_filter="final_sponsor")
                self.assertEqual(run["results"][0]["status"], status)
                row = self.service.store.get_scores()[0]
                self.assertEqual((row["raw_score"], row["operator_call"], row["sub_area"], row["youth_flag"]),
                                 (points, "N4ML", "W1", 1))

    def test_daily_sponsor_check_continues_after_claim_window(self):
        now = datetime(2027, 3, 1, tzinfo=timezone.utc)
        with patch.object(self.service, "refresh_sources") as refresh:
            self.service.refresh_due(now)
            self.assertEqual([c.args for c in refresh.call_args_list], [("2026-9adx", "raw_sponsor"), ("2026-9adx", "final_sponsor")])
            refresh.reset_mock()
            with patch.object(self.service.store, "last_sponsor_check", return_value="2027-02-28T16:00:00Z"):
                self.service.refresh_due(now)
                refresh.assert_not_called()

    def test_wae_both_table_layouts(self):
        body = '(WAEDC) CW<option selected="selected" value="2025">2025</option>'
        for call, dok in [("DL1ABC", True), ("K1ABC", False)]:
            headers = ["Place", "Callsign"] + (["DOK"] if dok else []) + ["QSOs", "Multi", "QTCs", "Result", "Club"]
            values = ["1", call] + (["A01"] if dok else []) + ["200", "50", "12", "10 600", ""]
            body += "<h3>Single-OP low</h3><table><tr>" + "".join(f"<th>{v}</th>" for v in headers)
            body += "</tr><tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr></table>"
        rows = list(sources.html_scores(body, "2025", "wae-cw"))
        self.assertEqual([(r["callsign"], r["raw_score"]) for r in rows], [("DL1ABC", 10600), ("K1ABC", 10600)])

    def test_wpx_export_and_wrong_mode(self):
        data = ("ContestDate\tContinent\tMode\tCountry\tCategory\tLate\tScore\tQSO\tMult\tOperators\tOverlayCat\n"
                "K6RO\t2027\tSSB\tNA\tW1\tSO LOW ALL\t0\t10000\t110\t40\tN4ML\tY\nCopyright 2027")
        row, = sources.tsv_scores(data, "2027", "wpx-ssb")
        self.assertEqual((row["callsign"], row["power"], row["operator_call"]), ("K6RO", "LOW", "N4ML"))
        with self.assertRaises(ValueError):
            list(sources.tsv_scores(data, "2027", "wpx-cw"))

    def test_arrl_finals_split_glued_power_codes(self):
        header = "year\tcabrillo_id\tcat\tcall\tscore\tqso\tmult\tops\tsection\n"
        for code, power, assisted in (("SOULP", "LOW", True), ("SOUHP", "HIGH", True), ("SOLP", "LOW", False)):
            with self.subTest(code=code):
                row, = sources.tsv_scores(header + f"2027\tARRL-DX-CW\t{code}\tW1AW\t9\t3\t3\t\tCT\n", "2027", "arrl-cw")
                self.assertEqual((row["power"], row["is_assisted"]), (power, assisted))
