"""Past results behind the simulator: storage, seasons, rankings, and the forecast payload."""
from datetime import datetime, timedelta, timezone
from http.client import IncompleteRead
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.wrtc2030 import sources
from services.wrtc2030.history import History
from services.wrtc2030.rules import WRTC_2030_RULES as RULES

EMPTY = {"operators": []}


def result(call, score, qth="", category="SO HP", ops="", youth=False):
    return sources.score(call, category, str(score), "1", "1", ops, qth, youth)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.history = History(Path(tmp.name) / "history.db", RULES)
        self.addCleanup(self.history.close)

    def add(self, family, year, rows):
        self.history.add_edition(family, year, [{**r, "event_id": f"{year}-{family}", "source": "final_sponsor"} for r in rows])

    def contender(self, forecast, call):
        return next(c for c in forecast["field"] if c["call"] == call)

    def test_scores_past_results_by_the_2030_rules(self):
        self.add("cqww-cw", 2025, [
            result("DL1QQQ", 100), result("DL2QQQ", 50), result("DL3QQQ", 50, category="SO LP")])
        self.history.rank_people()
        forecast = self.history.forecast("", "dl2qqq", EMPTY)
        self.assertEqual((forecast["race"], forecast["slots"] > 0), ("EU3", True))
        self.assertEqual([c["call"] for c in forecast["field"][:1]], ["DL1QQQ"])
        self.assertEqual(self.contender(forecast, "DL2QQQ")["history"][0]["points"], 500)
        self.assertEqual(self.contender(forecast, "DL3QQQ")["history"][0]["points"], 900)
        self.assertEqual(self.history.benchmarks()["maxima"]["EU3/"]["cqww-cw"]["SO_HP"], 100)

    def test_past_multi_single_results_keep_their_power(self):
        for family in ("cqww-cw", "arrl-cw"):  # The 900-point ARRL value makes 0.8 look like 0.9 of 800.
            self.add(family, 2025, [result("K1AAA", 100, "MA", "MULTI-SINGLE LOW", ops="W1QQQ"),
                                    result("K1BBB", 90, "MA", "MULTI-SINGLE HIGH", ops="W1RRR")])
        self.history.rank_people()
        forecast = self.history.forecast("NA1", "W1QQQ", EMPTY)
        tiers = {c["call"]: {r["tier"] for r in c["history"]} for c in forecast["field"]}
        self.assertEqual(tiers, {"W1QQQ": {"MS_LP"}, "W1RRR": {"MS"}})

    def test_reported_section_locates_a_call_in_other_contests(self):
        self.add("arrl-cw", 2025, [result("W4QQQ", 100, "GA")])
        self.add("cqww-cw", 2025, [result("W4QQQ", 100)])
        self.history.rank_people()
        forecast = self.history.forecast("", "W4QQQ", EMPTY)
        self.assertEqual((forecast["race"], len(self.contender(forecast, "W4QQQ")["history"])), ("NA3", 2))

    def test_two_entries_in_one_contest_are_void(self):
        self.add("cqww-cw", 2025, [
            result("DL0AAA", 100, category="MULTI-ONE", ops="DL1QQQ DL2QQQ"), result("DL1QQQ", 100)])
        self.history.rank_people()
        forecast = self.history.forecast("EU3", "DL1QQQ", EMPTY)
        self.assertEqual(self.contender(forecast, "DL1QQQ")["history"], [])
        self.assertEqual(len(self.contender(forecast, "DL2QQQ")["history"]), 1)

    def test_season_keeps_the_latest_two_editions_and_reloads_replace(self):
        for year in (2023, 2024, 2025, 2025):
            self.add("cqww-cw", year, [result("DL1QQQ", 100)])
        self.assertEqual([e["year"] for e in self.history.season()], [2024, 2025])
        self.history.rank_people()
        self.assertEqual(len(self.history.forecast("", "DL1QQQ", EMPTY)["field"][0]["history"]), 3)

    def test_youth_race_leaves_out_standard_qualifiers(self):
        rows = [result(f"DL{n}QQQ", 1000 - n, youth=True) for n in range(1, 8)]
        self.add("cqww-cw", 2025, rows)
        self.history.rank_people()
        forecast = self.history.forecast("YOUTH", "", EMPTY)
        self.assertEqual((forecast["race"], forecast["slots"], forecast["limits"]["best"]), ("YOUTH", 3, 6))
        self.assertEqual([c["call"] for c in forecast["field"]], [f"DL{n}QQQ" for n in range(3, 8)])

    def test_unlocated_call_must_choose_an_area(self):
        with self.assertRaises(ValueError):
            self.history.forecast("", "W4QQQ", EMPTY)
        self.assertEqual(self.history.forecast("NA3", "W4QQQ", EMPTY)["race"], "NA3")

    def test_build_survives_failures_and_does_not_refetch(self):
        now = datetime.now(timezone.utc)

        def fetch(event, source):
            if event["id"].endswith("aa-cw"):
                raise ValueError("Down")
            return [{**result("DL1QQQ", 100), "event_id": event["id"], "source": source}], "", ""
        with patch("services.wrtc2030.history.fetch_event_source", side_effect=fetch), self.assertLogs(level="ERROR"):
            self.assertGreater(self.history.build(threading.Event(), now), 20)
        with patch("services.wrtc2030.history.fetch_event_source") as again:
            self.assertEqual(self.history.build(threading.Event(), now), 0)
            again.assert_not_called()

    def test_failed_download_of_an_older_edition_is_retried(self):
        now = datetime.now(timezone.utc)
        for error, retried in ((OSError("Down"), True), (IncompleteRead(b""), True),
                               (HTTPError("", 503, "", {}, None), True),
                               (HTTPError("", 404, "", {}, None), False), (ValueError("Unreadable"), False)):
            with self.subTest(error=error), patch("services.wrtc2030.history.fetch_event_source", side_effect=error), \
                    self.assertLogs(level="ERROR"):
                self.history._db.execute("DELETE FROM editions")
                self.history.build(threading.Event(), now)
                self.assertFalse(self.history.missing(now))
                due = self.history.missing(now + timedelta(days=2))
                self.assertEqual(any(year < now.year - 1 for _, year in due), retried)

    def test_stopping_a_build_still_ranks_what_it_loaded(self):
        stop = threading.Event()

        def fetch(event, source):
            stop.set()
            return [{**result("DL1QQQ", 100), "event_id": event["id"], "source": source}], "", ""
        with patch("services.wrtc2030.history.fetch_event_source", side_effect=fetch), \
                patch.object(self.history, "rank_people") as rank:
            self.assertEqual(self.history.build(stop), 1)
            rank.assert_called_once()

    def test_outlook_lists_winning_scores_by_category(self):
        self.add("cqww-cw", 2025, [result("W2AAA", 100, "NY"), result("W2BBB", 40, "NY", "SO LP"),
                                   result("W1AAA", 900, "MA")])
        outlook = self.history.outlook("na1")
        edition = outlook["tops"]["NA1/W2"]["cqww-cw"][2025]
        self.assertEqual((edition["max"]["SO_HP"], edition["max"]["SO_LP"]), (100, 40))
        self.assertEqual(edition["best"]["SO_LP"], [[40, "W2BBB", "W2BBB"]])
        self.assertEqual(set(outlook["model"]["solar"]), set(self.history.families))
        self.assertTrue(any(predicted for _, _, predicted in outlook["solar"]))
        with self.assertRaises(ValueError):
            self.history.outlook("XX9")

    def test_solar_forecast_refreshes_weekly_and_keeps_old_data_on_failure(self):
        observed = '[{"time-tag": "2026-11", "f10.7": 110}, {"time-tag": "2026-10", "f10.7": -1}]'
        predicted = '[{"time-tag": "2026-11", "predicted_f10.7": 120}, {"time-tag": "2026-12", "predicted_f10.7": 119}]'
        now = datetime(2026, 12, 21, tzinfo=timezone.utc)
        with patch("services.wrtc2030.history.polite_get", side_effect=[observed, predicted]):
            self.assertTrue(self.history.refresh_solar(now))
        expected = [["2026-11", 110, 0], ["2026-12", 119, 1]]
        self.assertEqual(self.history.outlook("NA1")["solar"], expected)
        self.assertFalse(self.history.refresh_solar(now))
        with patch("services.wrtc2030.history.polite_get", side_effect=[observed, "[]"]), self.assertRaises(ValueError):
            self.history.refresh_solar(now.replace(year=2027))
        self.assertEqual(self.history.outlook("NA1")["solar"], expected)

    def test_older_jarl_layout(self):
        page = ("aa2024cw-entire<table><tr>" + "".join(f"<td>{v}</td>" for v in (
            1, "AS", "JA", 1, "SOAB", "JA1QQQ", "x", 500, 900, 200, "180000")) + "</tr></table>")
        entry, = sources.html_scores(page, "2024", "aa-cw")
        self.assertEqual((entry["callsign"], entry["raw_score"], entry["power"]), ("JA1QQQ", 180000, "HIGH"))


if __name__ == "__main__":
    unittest.main()
