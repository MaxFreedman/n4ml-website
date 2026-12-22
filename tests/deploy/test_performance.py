import gzip
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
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
