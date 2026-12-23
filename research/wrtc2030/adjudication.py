"""Print the simulator's provisional-score distributions. Cache sponsor snapshots before rollover."""
import argparse
import json
import re
import sqlite3
from pathlib import Path

from common import DATA, RESULTS
from services.wrtc2030 import raw, sources
from services.wrtc2030.adjudication import distribution

parser = argparse.ArgumentParser()
parser.add_argument("--cache", type=Path, default=DATA / "checking")
parser.add_argument("--db", type=Path, default=RESULTS)
args = parser.parse_args()
args.cache.mkdir(parents=True, exist_ok=True)


def snapshot(name, url):
    path = args.cache / name
    if not path.exists():
        path.write_text(sources.http.polite_get(url))
    return path.read_text()


def match(rows, finals):
    return distribution(finals[c] / s for c, s in {r["callsign"]: r["raw_score"] for r in rows}.items()
                        if s and c in finals)


aa = snapshot("ja", "https://www.jarl.com/contest/eloglist/received-aacw.htm")
official = snapshot("ent", "https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx/2026/entire.html")
raw_aa = match(raw.asian(aa, "2026", "cw"), {r["callsign"]: r["raw_score"]
                                          for r in sources.html_scores(official, "2026", "aa-cw")})
claims = {}
db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
for key, name in sources.NAMES.items():
    path = args.cache / key
    if not path.exists():
        catalog = snapshot("catalog", sources.ROOT + "contests.php")
        url = next(u for u, title in sources.links(catalog, sources.ROOT, r"/listeditions\.php") if title == name)
        editions = sources.http.polite_get(url)
        row = next(r for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", editions, re.I | re.S)
                   if sources.plain(r).startswith("2025 "))
        snapshot(key, next(u for u, title in sources.links(row, sources.ROOT, r"/editionscores\.php") if title == "Scores"))
    body = path.read_text()
    if name + " 2025 " not in sources.plain(body) or "Claimed Scores" not in body:
        raise ValueError(key)
    rows = sources.http.parse_3830_raw_html(body, "2025-" + key, sources.ROOT)
    finals = dict(db.execute("SELECT DISTINCT callsign,raw_score FROM results WHERE year=2025 AND family=?", (key,)))
    claims[key] = match(rows, finals)
print(json.dumps({"raw_sponsor": {"aa-cw": raw_aa}, "raw_3830": claims}, indent=2))
