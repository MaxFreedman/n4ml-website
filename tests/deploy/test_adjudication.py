from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.wrtc2030 import adjudication, sources
from services.wrtc2030.server import WrtcService
from services.wrtc2030.rules import WRTC_2030_RULES

EVENTS = {e["id"][5:]: e for e in WRTC_2030_RULES["events"]}


class RawTests(unittest.TestCase):
    def fetch(self, family, pages):
        with patch.object(sources.http, "polite_get", side_effect=pages):
            return sources.fetch_event_source(dict(EVENTS[family], id="2027-" + family), "raw_sponsor")[0]

    def test_nine_youth_two_band_and_incomplete(self):
        home = '<a href="9A_DX_raw_scores_2027.php">Raw</a>'
        table = ('9A DX Contest 2027 Raw Scores 2 logs received: 1 from DX and 1 check logs'
                 '<div class="grp" id="g-all"><h4 class="dx-cat" id="g-all-09">Two bands Low Power</h4>'
                 '<tr data-score="1050" title="WRTC 2030: NA #1 W1"><td>1.</td><td>K6RO<span>YOUTH</span></td>'
                 '<td>USA</td><td>40 + 20</td><td>10</td><td>50</td><td>21</td><td>1.050</td></tr>'
                 '<h4 class="dx-cat">YOUTH</h4><tr data-score="1050"><td>1.</td><td>K6RO</td>'
                 '<td>USA</td><td>10</td><td>50</td><td>21</td><td>1.050</td></tr></div>')
        row, = self.fetch("9adx", [home, table])
        self.assertEqual((row["sub_area"], row["power"], row["raw_score"], row["youth_flag"]), ("W1", "LOW", 1050, True))
        with self.assertRaises(ValueError):
            self.fetch("9adx", [home, table.replace("2 logs", "3 logs")])

    def test_cq_year_mode_categories_and_operator(self):
        for family in ("cqww", "wpx"):
            for mode in ("cw", "ssb"):
                key = family + "-" + mode
                title = "CQ WW" if family == "cqww" else "CQ WPX"
                page = f"2027 {title} {mode.upper()} Contest Raw scores as calculated"
                data = '{"status":200,"data":[{"category":"AL ALL","callsign":"K6RO","operators":"N4ML","rawscore":"5100"}]}'
                self.assertFalse(self.fetch(key, [page.replace("2027", "2026")]))
                row, = self.fetch(key, [page, data])
                self.assertEqual((row["operator_call"], row["power"], row["is_assisted"]), ("N4ML", "LOW", True))

    def test_arrl_family_full_pages(self):
        for key, label in [("arrl-cw", "ARRL International DX CW Contest"), ("arrl-ssb", "ARRL International DX Phone Contest"),
                           ("iaru-hf", "IARU HF World Championship")]:
            title = "2027 " + label + " - Raw Scores"
            landing = title + '<caption><a href="rawscores.php?q=a">All</a></caption>'
            table = title + ('<table><tr><th>Rank</th><th>Category</th><th>Call Sign</th><th>QTH</th><th>Score</th></tr>'
                             '<tr><td>1</td><td>SOULP</td><td>W1AW</td><td>CT</td><td>1,500</td></tr></table>')
            rows = self.fetch(key, [landing, table + '<a href="rawscores.php?q=b">Next</a>', table.replace("W1AW", "K1ABC")])
            self.assertEqual(len(rows), 2)
            self.assertTrue(rows[0]["is_assisted"])
            self.assertEqual(rows[0]["power"], "LOW")

    def test_jarl_and_wae_edition_guards(self):
        for mode, label in [("cw", "CW"), ("ssb", "Phone")]:
            aa = f"ALL ASIAN DX CONTEST({label}) - 2027\nRaw scores\nJA1ABC SOABLP24 10 20 5 100"
            self.assertEqual(self.fetch("aa-" + mode, [aa])[0]["power"], "LOW")
            self.assertFalse(self.fetch("aa-" + mode, [aa.replace("2027", "2026")]))
            page = (f"<h1>(WAEDC) {mode.upper()} 2027<br>Claimed scores</h1>"
                    "<h3>Single-OP low</h3><table><tr><th>Callsign</th><th>Result</th></tr>"
                    "<tr><td>DL1ABC</td><td>10 000</td></tr></table>")
            self.assertEqual(self.fetch("wae-" + mode, [page])[0]["raw_score"], 10000)
            self.assertFalse(self.fetch("wae-" + mode, [page.replace("Claimed", "Final")]))

    def test_jarl_guest_operator(self):
        body = ('AA2026cw-entire<h4>SOABLP24 — Low Power</h4><table class="entire-results-table">'
                '<tr><th>Rank</th></tr><tr><td>1</td><td></td><td>K6RO (N4ML)</td>'
                '<td>3</td><td>5</td><td>2</td><td>10</td></tr></table>')
        row, = sources.html_scores(body, "2026", "aa-cw")
        self.assertEqual((row["callsign"], row["operator_call"], row["power"]), ("K6RO", "N4ML", "LOW"))

    def test_stages_keep_history_and_remove_missing_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = WrtcService(Path(tmp) / "scores.db")
            try:
                def put(source, call, value):
                    svc.store.upsert_scores([dict(event_id="2026-9adx", callsign=call, source=source, qa="NA1",
                        sub_area="W1", raw_score=value, source_url="https://9adx-contest.com/")])
                put("raw_3830", "K1ABC", 1200)
                put("raw_sponsor", "K1ABC", 1100)
                put("raw_sponsor", "K1XYZ", 2000)
                result = svc.forecast("NA1", "K1ABC")
                me = next(p for p in result["field"] if p["call"] == "K1ABC")
                self.assertEqual(me["live"][0]["checking"]["leaders"][0], ["K1XYZ", 2000])
                put("final_sponsor", "K1ABC", 990)
                self.assertEqual(len(svc.store.get_scores()), 1)
                self.assertEqual(len(svc.store.get_scores(source_mode="raw_sponsor")), 2)
                row = svc.standings_page("best", None, "ALL", False, 1, 50)["operators"][0]["all_events"][0]
                self.assertEqual(row["stages"], {"raw_3830": 1200, "raw_sponsor": 1100, "final_sponsor": 990})
                self.assertEqual(dict((s, v) for _, s, v in svc.store.matched_scores())["raw_sponsor"], .9)
                final = svc.forecast("NA1", "K1ABC")
                self.assertNotIn("checking", final["field"][0]["live"][0])
            finally:
                svc.close()

    def test_learning_separates_sources_and_filters_outliers(self):
        sample = [("9adx", "raw_sponsor", .9)] * 99
        self.assertFalse(adjudication.profiles(sample + [("9adx", "raw_3830", .8), ("9adx", "raw_sponsor", 20)]))
        model = adjudication.profiles(sample + sample)["9adx", "raw_sponsor"]
        self.assertEqual(model["retained"][50], .9)
        self.assertEqual(set(adjudication.baseline()["raw_3830"]), set(EVENTS))
