"""Download official results for 2008-2026 and NOAA's flux history, then write the study's inputs.

Slow on purpose: one request at a time per sponsor. Safe to stop and restart. `--inputs` skips the downloads.
"""
import json
import sys
import time

from common import DATA, RESULTS, RULES
from services.wrtc2030.fetchers import polite_get
from services.wrtc2030.history import NOAA, SECTION_FAMILIES, History
from services.wrtc2030.sources import fetch_event_source

DATA.mkdir(exist_ok=True)
history = History(RESULTS, RULES)
if "--inputs" not in sys.argv:
    (DATA / "flux.json").write_text(json.dumps(json.loads(polite_get(NOAA + "observed-solar-cycle-indices.json"))))
    have = {r["id"] for r in history._all("SELECT id FROM editions WHERE entries > 0")}
    # Newest first, and contests that report sections first: they locate stations in the others.
    for year in range(2026, 2007, -1):
        for family in sorted(history.families, key=lambda f: f not in SECTION_FAMILIES):
            eid = f"{year}-{family}"
            if eid in have or eid in history.cycle:
                continue
            try:
                found = fetch_event_source({**history.families[family], "id": eid}, "final_sponsor")[0]
            except Exception as error:  # noqa: BLE001 - many old editions were never published
                print(eid, "not available:", str(error)[:100], flush=True)
                continue
            if found:
                history.add_edition(family, year, found)
            print(eid, len(found), flush=True)
            time.sleep(1)

outlooks = {}
for area in RULES["qualification_areas"]:
    outlook = history.outlook(area["code"])
    # The simulator only ever sees results from 2023 on.
    outlook["tops"] = {a: {f: {y: e for y, e in years.items() if y >= 2023} for f, years in fams.items()}
                       for a, fams in outlook["tops"].items()}
    outlooks[area["code"]] = outlook
(DATA / "outlooks.json").write_text(json.dumps(outlooks))
(DATA / "benchmarks.json").write_text(json.dumps(history.benchmarks()))
(DATA / "rules.json").write_text(json.dumps(RULES))
history.close()
