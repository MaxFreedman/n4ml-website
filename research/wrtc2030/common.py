"""Shared paths and loaders for the WRTC 2030 study."""
import json
import math
import sqlite3
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
REPO = HERE.parents[1]
DATA = HERE / "data"
RESULTS = DATA / "results.sqlite3"
sys.path.insert(0, str(REPO))

from services.wrtc2030.rules import WRTC_2030_RULES as RULES  # noqa: E402

MODEL = json.loads((REPO / "services/wrtc2030/data/model.json").read_text())
SOLO = ["SOA_HP", "SO_HP", "SOA_LP", "SO_LP"]
MONTH = {e["id"][5:]: e["date"][5:7] for e in RULES["events"]}


def region(area):
    return area[:2] if area[:2] in ("NA", "EU") else "DX"


def mode(family):
    return "cw" if family.endswith("cw") else "ssb" if family.endswith("ssb") else "mixed"


def flux():
    """Monthly mean 10.7 cm flux, by 'YYYY-MM'."""
    return {r["time-tag"]: r["f10.7"] for r in json.loads((DATA / "flux.json").read_text())}


def upper(v):
    """Mean of the best two thirds."""
    return float(np.mean(sorted(v, reverse=True)[:max(1, math.ceil(len(v) * 2 / 3))]))


def spread(z):
    """Half the width of the middle 68%, which is one standard deviation of a bell curve."""
    return float((np.quantile(z, .84) - np.quantile(z, .16)) / 2)


def database():
    return sqlite3.connect(f"file:{RESULTS}?mode=ro", uri=True)


def rows():
    """family, year, op, callsign, area, sub-area, tier, multi, raw, share, points, best solo score there."""
    db = database()
    best = {(f, y, a): json.loads(s).get("SOA_HP", 0) for f, y, a, s in db.execute("SELECT family, year, area, scores FROM maxima")}
    for f, y, o, c, q, s, t, m, r, sh, p in db.execute(
            "SELECT family, year, op, callsign, qa, sub_area, tier, is_multi_op, raw_score, share, points FROM results WHERE raw_score > 0"):
        b = best.get((f, y, f"{q}/{s or ''}"), 0)
        if b:
            yield f, y, o, c, q, s or "", t, m, r, sh, p, b


