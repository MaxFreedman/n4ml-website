from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from http.client import IncompleteRead
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.wrtc2030 import server


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.service = server.WrtcService(Path(tmp.name) / "test.db")
        self.store = self.service.store
        self.addCleanup(self.service.close)
        self.rows = [dict(callsign=f"K1X{i}", qa="NA1", event_id="2026-9adx",
                          source="manual", raw_score=1000-i) for i in range(105)]
        self.store.upsert_scores(self.rows)

    def test_cache_shares_pages_and_invalidates_on_writes(self):
        page = self.service.standings_page
        with patch.object(server, "compute_standings", wraps=server.compute_standings) as compute:
            a = page("best", None, "ALL", False, 1, 50)
            b = page("best", None, "NA1", False, 2, 50)
            c = page("best", None, "ALL", False, 99, 50)
            self.assertEqual(compute.call_count, 1)
            self.assertEqual(c["page"], 3)
            self.assertEqual(c["matching_operators"], 105)
            self.assertEqual([r["qa_rank"] for r in a["operators"] + b["operators"] + c["operators"]],
                             list(range(1, 106)))
            self.store.upsert_youth([{"callsign": "K1X104", "birth_year": 2005}])
            youth = page("best", None, "ALL", True, 1, 50)
            self.assertEqual(youth["operators"][0]["qa_rank"], 105)
            self.store.delete_youth("K1X104")
            self.assertEqual(page("best", None, "ALL", True, 1, 50)["matching_operators"], 0)
            self.store.upsert_scores([{**self.rows[-1], "raw_score": 2000}])
            self.assertEqual(page("best", None, "ALL", False, 1, 50)["operators"][0]["operator_call"], "K1X104")
            self.assertFalse(self.service.rankings("raw_3830")["operators"])
            self.assertFalse(self.service.rankings("best", "2027-arrl-cw")["operators"])
            self.assertEqual(compute.call_count, 6)
        for number, size in [(0, 50), (1, 101), (1, 0)]:
            with self.assertRaises(ValueError):
                page("best", None, "ALL", False, number, size)

    def test_public_requests_cannot_edit(self):
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.service, "test-token"))
        self.addCleanup(http.server_close)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        self.store.upsert_youth([{"callsign": "K1Y"}])

        def send(method, path, body=None, public=True, token="test-token"):
            headers = {"X-Real-IP": "127.0.0.1"} if public else {}
            headers["Authorization"] = "Bearer " + token
            url = f"http://127.0.0.1:{http.server_port}/api/wrtc2030{path}"
            try:
                with urlopen(Request(url, body and json.dumps(body).encode(), headers, method=method)) as response:
                    return response.status, json.load(response)
            except HTTPError as error:
                with error:
                    return error.code, json.load(error)
        scores = {"event_id": "2026-9adx", "source": "final_sponsor",
                  "content": json.dumps([{"callsign": "X1X", "raw_score": 9, "source_url": "https://x"}])}
        edits = [("POST", "/youth", {"callsign": "K2Y"}),
                 ("POST", "/youth/import", {"content": "callsign\nK3Y"}),
                 ("POST", "/scores/import", scores), ("DELETE", "/youth/K1Y", None)]
        before = self.store.get_scores()
        for edit in edits:
            self.assertEqual(send(*edit)[0], 403, edit)
        self.assertEqual([y["callsign"] for y in self.store.list_youth()], ["K1Y"])
        self.assertEqual(self.store.get_scores(), before)
        self.assertFalse(send("GET", "/status")[1]["can_edit"])
        with patch.object(self.service, "refresh_sources", return_value={"status": "done"}):
            self.assertEqual(send("POST", "/refresh", {})[0], 403)
            self.assertEqual(send("POST", "/refresh", {}, public=False, token="wrong")[0], 403)
            self.assertEqual(send("POST", "/refresh", {}, public=False)[0], 200)
        with self.service._refresh_lock:
            self.assertEqual(send("POST", "/refresh", {}, public=False), (409, {"status": "busy", "error": "A refresh is already running."}))

        self.assertTrue(send("GET", "/status", public=False)[1]["can_edit"])
        for edit in edits:
            self.assertEqual(send(*edit, public=False)[0], 200, edit)
        self.assertEqual([y["callsign"] for y in self.store.list_youth()], ["K2Y", "K3Y"])

    def test_location_reader_survives_cut_off_and_unexpected_failures(self):
        today = datetime.now(timezone.utc).date().isoformat()
        event = self.service.rules["events"][0]
        event["date"] = today
        rows = [dict(callsign=call, qa="UNKNOWN", event_id=event["id"], source="raw_3830", raw_score=1,
                     is_multi_op=True, source_url=f"https://www.3830scores.com/showrumor.php?arg={call}")
                for call in ("K1A", "K1B")]
        self.store.upsert_scores(rows)
        with patch.object(server, "submission_details", side_effect=[IncompleteRead(b""), ("CT", "K1Z")]), \
                patch.object(self.service, "refresh_sources"), self.assertLogs(level="WARNING"):
            self.service.read_locations(threading.Event())
        self.assertEqual(len(self.store.station_locations()), 1)

        stop = threading.Event()
        calls = []

        def read(event):
            calls.append(event)
            if len(calls) == 1:
                raise RuntimeError("Database locked")
            stop.set()
        with patch.object(self.service, "read_locations", side_effect=read), \
                patch.object(stop, "wait"), self.assertLogs(level="ERROR"):
            self.service.cache_locations(stop)
        self.assertEqual(len(calls), 2)

    def test_http_compression_and_pagination(self):
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.service))
        self.addCleanup(http.server_close)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        url = f"http://127.0.0.1:{http.server_port}/api/wrtc2030/standings?page=2"
        with urlopen(Request(url, headers={"Accept-Encoding": "gzip;q=0, *"})) as response:
            plain = response.read()
            self.assertIsNone(response.headers.get("Content-Encoding"))
        with urlopen(Request(url, headers={"Accept-Encoding": "br, gzip"})) as response:
            compressed = response.read()
            self.assertEqual(response.headers["Vary"], "Accept-Encoding")
            self.assertEqual(response.headers["Content-Encoding"], "gzip")
            self.assertEqual(gzip.decompress(compressed), plain)
            self.assertLess(len(compressed), len(plain))
            self.assertEqual(json.loads(plain)["operators"][0]["qa_rank"], 51)
