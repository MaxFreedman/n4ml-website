"""Past contest results, re-scored under the WRTC 2030 rules, for the season simulator."""

from __future__ import annotations

import functools
import http.client
import json
import logging
import sqlite3
import threading
import urllib.error
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if __package__:
    from .locations import entity_for, official_2026, station_area
    from .scoring import EventScores, event_max_points, limited_dxcc, select_best_events, weighting_factor_for
    from .fetchers import polite_get
    from .sources import fetch_event_source
else:
    from locations import entity_for, official_2026, station_area
    from scoring import EventScores, event_max_points, limited_dxcc, select_best_events, weighting_factor_for
    from fetchers import polite_get
    from sources import fetch_event_source

FIRST_YEAR = 2023
FIELD_SIZE = 40
DATA = Path(__file__).with_name("data")
NOAA = "https://services.swpc.noaa.gov/json/solar-cycle/"
# These results name each US and Canadian station's section, which locates it in the others.
SECTION_FAMILIES = ("arrl-cw", "arrl-ssb", "iaru-hf")

SCHEMA = """
CREATE TABLE IF NOT EXISTS editions (id TEXT PRIMARY KEY, family TEXT, year INTEGER, entries INTEGER, checked TEXT);
CREATE TABLE IF NOT EXISTS results (
    family TEXT, year INTEGER, op TEXT, callsign TEXT, qa TEXT, sub_area TEXT, tier TEXT,
    is_multi_op INTEGER, raw_score INTEGER, share REAL, points REAL
);
CREATE INDEX IF NOT EXISTS results_op ON results(op);
CREATE TABLE IF NOT EXISTS maxima (family TEXT, year INTEGER, area TEXT, scores TEXT, PRIMARY KEY (family, year, area));
CREATE TABLE IF NOT EXISTS places (callsign TEXT PRIMARY KEY, qa TEXT, sub_area TEXT, seen INTEGER);
CREATE TABLE IF NOT EXISTS youth (op TEXT, year INTEGER, PRIMARY KEY (op, year));
CREATE TABLE IF NOT EXISTS people (
    op TEXT PRIMARY KEY, home_qa TEXT, total REAL, youth_total REAL, qualified INTEGER, youth INTEGER
);
CREATE INDEX IF NOT EXISTS results_edition ON results(family, year, qa);
CREATE TABLE IF NOT EXISTS solar (month TEXT PRIMARY KEY, flux REAL, predicted INTEGER, fetched TEXT);
CREATE INDEX IF NOT EXISTS people_home ON people(home_qa, total);
"""


@functools.lru_cache(maxsize=1)
def fitted_model() -> dict[str, Any]:
    return json.loads((DATA / "model.json").read_text())


class History:
    def __init__(self, path: str | Path, rules: dict[str, Any]) -> None:
        self.rules = rules
        self.families: dict[str, dict[str, Any]] = {}
        for event in rules["events"]:
            self.families.setdefault(event["id"][5:], event)
        self.cycle = {event["id"] for event in rules["events"]}
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock, self._db:
            self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _all(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # --- Building --------------------------------------------------------------------

    def _edition_date(self, family: str, year: int) -> date:
        """Contest weekends move a few days between years; close enough to order a season."""
        return date.fromisoformat(self.families[family]["date"]).replace(year=year)

    def missing(self, now: datetime) -> list[tuple[str, int]]:
        checked = {r["id"]: r for r in self._all("SELECT * FROM editions")}
        due = []
        for family in sorted(self.families, key=lambda f: f not in SECTION_FAMILIES):
            for year in range(FIRST_YEAR, now.year + 1):
                eid = f"{year}-{family}"
                if eid in self.cycle or self._edition_date(family, year) > now.date():
                    continue
                seen = checked.get(eid)
                # Results appear within a year or so; an older edition we could not read never will.
                # No entry count means the download failed, which says nothing about the edition.
                if seen and (seen["entries"] or (seen["entries"] is not None and now.year - year > 1)
                             or now - datetime.fromisoformat(seen["checked"]) < timedelta(days=1)):
                    continue
                due.append((family, year))
        return due

    def build(self, stop: threading.Event, now: datetime | None = None) -> int:
        """Fetch editions we do not have yet. Sponsors publish some of them months later."""
        added = 0
        for family, year in self.missing(now or datetime.now(timezone.utc)):
            if stop.is_set():
                break
            event = {**self.families[family], "id": f"{year}-{family}"}
            try:
                rows = fetch_event_source(event, "final_sponsor")[0]
            except Exception as error:  # noqa: BLE001 - one sponsor being down must not stop the rest
                logging.exception("Could not load %s", event["id"])
                absent = isinstance(error, urllib.error.HTTPError) and error.code in (404, 410)
                if isinstance(error, (OSError, http.client.HTTPException)) and not absent:
                    with self._lock, self._db:
                        self._db.execute("INSERT OR REPLACE INTO editions VALUES (?,?,?,NULL,?)",
                                         (event["id"], family, year, datetime.now(timezone.utc).isoformat()))
                    continue
                rows = []
            self.add_edition(family, year, rows)
            added += bool(rows)
        if added or not self._all("SELECT 1 FROM people LIMIT 1"):
            self.rank_people()
        return added

    def add_edition(self, family: str, year: int, rows: list[dict[str, Any]]) -> None:
        eid = f"{year}-{family}"
        event = {**self.families[family], "id": eid}
        places = {r["callsign"]: (r["qa"], r["sub_area"]) for r in self._all("SELECT * FROM places")}
        found = {}
        for row in rows:
            if row.get("explicit_location") and row["qa"] != "UNKNOWN":
                found[row["callsign"]] = (row["qa"], row["sub_area"])
            elif row["callsign"] in places:
                row["qa"], row["sub_area"] = places[row["callsign"]]

        index = EventScores(rows, {**self.rules, "events": [event]})
        appearances: dict[str, int] = defaultdict(int)
        for entry in index.entries:
            for op in set(entry["operator_call"].split()):
                appearances[op] += 1
        results, youth = [], set()
        for entry in index.entries:
            maximum = index.maximum(eid, entry["qa"], entry["sub_area"], entry["comparison_tier"])
            if entry["qa"] not in index.areas or maximum <= 0:
                continue
            value = event_max_points(event, entry["callsign"], entry["qa"], entry["sub_area"])
            share = entry["raw_score"] / maximum
            points = round(value * weighting_factor_for(entry, event, self.rules) * share, 1)
            operators = set(entry["operator_call"].split())
            if entry.get("youth_flag") and len(operators) == 1:
                youth |= operators
            results += [(family, year, op, entry["callsign"], entry["qa"], entry["sub_area"],
                         entry["comparison_tier"], int(bool(entry["is_multi_op"])), entry["raw_score"],
                         round(share, 4), points) for op in operators if appearances[op] == 1]
        maxima = []
        for qa, sub in {(e["qa"], e["sub_area"]) for e in index.entries if e["qa"] in index.areas}:
            best = {tier: round(index.maximum(eid, qa, sub, tier)) for tier in index.tiers}
            maxima.append((family, year, f"{qa}/{sub}", json.dumps(best)))

        with self._lock, self._db:
            for table in ("results", "maxima"):
                self._db.execute(f"DELETE FROM {table} WHERE family=? AND year=?", (family, year))
            self._db.executemany("INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?)", results)
            self._db.executemany("INSERT INTO maxima VALUES (?,?,?,?)", maxima)
            self._db.executemany("INSERT OR IGNORE INTO youth VALUES (?,?)", [(op, year) for op in youth])
            self._db.executemany(
                "INSERT INTO places VALUES (?,?,?,?) ON CONFLICT(callsign) DO UPDATE SET qa=excluded.qa, "
                "sub_area=excluded.sub_area, seen=excluded.seen WHERE excluded.seen >= places.seen",
                [(call, qa, sub, year) for call, (qa, sub) in found.items()])
            self._db.execute("INSERT OR REPLACE INTO editions VALUES (?,?,?,?,?)",
                             (eid, family, year, len(rows), datetime.now(timezone.utc).isoformat()))

    def refresh_solar(self, now: datetime | None = None) -> bool:
        """Weekly copy of NOAA's observed and predicted monthly solar flux."""
        now = now or datetime.now(timezone.utc)
        last = self._all("SELECT MAX(fetched) AS at FROM solar")[0]["at"]
        if last and now - datetime.fromisoformat(last) < timedelta(days=7):
            return False
        observed = [(r["time-tag"], r["f10.7"], 0) for r in json.loads(polite_get(NOAA + "observed-solar-cycle-indices.json"))
                    if r["time-tag"] >= "2020" and r["f10.7"] > 0]
        newest = max(r[0] for r in observed)
        predicted = [(r["time-tag"], r["predicted_f10.7"], 1) for r in json.loads(polite_get(NOAA + "predicted-solar-cycle.json"))
                     if newest < r["time-tag"] < "2029" and r["predicted_f10.7"] > 0]
        if not predicted:
            raise ValueError("NOAA forecast is empty; keeping the previous one")
        with self._lock, self._db:
            self._db.execute("DELETE FROM solar")
            self._db.executemany("INSERT INTO solar VALUES (?,?,?,?)", [(*r, now.isoformat()) for r in observed + predicted])
        return True

    def outlook(self, qa: str) -> dict[str, Any]:
        """Winning scores by contest, year and category in one area, with what predicts the next ones."""
        area = next((a for a in self.rules["qualification_areas"] if a["code"] == qa.upper()), None)
        if not area:
            raise ValueError("Unknown Qualification Area")
        tops: dict[str, Any] = {f"{area['code']}/{sub}": defaultdict(dict) for sub in area["sub_areas"] or [""]}
        for r in self._all("SELECT * FROM maxima WHERE area LIKE ?", (f"{area['code']}/%",)):
            if r["area"] in tops:
                tops[r["area"]][r["family"]][r["year"]] = {"max": json.loads(r["scores"]), "best": {}}
        rows = self._all(
            "SELECT * FROM (SELECT family, year, sub_area, tier, callsign, raw_score, GROUP_CONCAT(op, ' ') AS ops, "
            "ROW_NUMBER() OVER (PARTITION BY family, year, sub_area, tier ORDER BY raw_score DESC) AS place "
            "FROM results WHERE qa=? GROUP BY family, year, callsign) WHERE place <= 3 ORDER BY place", (area["code"],))
        for r in rows:
            edition = tops.get(f"{area['code']}/{r['sub_area']}", {}).get(r["family"], {}).get(r["year"])
            if edition:
                edition["best"].setdefault(r["tier"], []).append([r["raw_score"], r["callsign"], r["ops"]])
        solar = [[r["month"], r["flux"], r["predicted"]] for r in self._all("SELECT * FROM solar ORDER BY month")]
        return {"qa": area["code"], "tops": tops, "model": fitted_model(),
                "solar": solar or json.loads((DATA / "solar.json").read_text())}

    def season(self) -> list[dict[str, Any]]:
        """The latest two published editions of each contest: a full 24-event qualifying season."""
        editions = defaultdict(list)
        for row in self._all("SELECT family, year FROM editions WHERE entries > 0 ORDER BY year DESC"):
            if len(editions[row["family"]]) < 2:
                editions[row["family"]].append(row["year"])
        season = [{"family": family, "year": year, "date": self._edition_date(family, year).isoformat()}
                  for family, years in editions.items() for year in years]
        return sorted(season, key=lambda e: e["date"])

    def home(self, op: str, places: dict[str, str]) -> str:
        official = official_2026().get(op)
        return official.home_qa if official else places.get(op) or station_area(op)[0]

    def rank_people(self) -> None:
        """Total every operator's latest season and award its Team Leader places."""
        season = {(e["family"], e["year"]) for e in self.season()}
        places = {r["callsign"]: r["qa"] for r in self._all("SELECT callsign, qa FROM places")}
        latest = max((year for _, year in season), default=0)
        youth = {r["op"] for r in self._all("SELECT op FROM youth WHERE year >= ?", (latest - 1,))}
        rules, entries = self.rules, defaultdict(list)
        for r in self._all("SELECT op, family, year, qa, is_multi_op, points FROM results"):
            if (r["family"], r["year"]) in season:
                entries[r["op"]].append((f"{r['year']}-{r['family']}", r["qa"], r["is_multi_op"], r["points"]))
        people = []
        for op in list(entries):
            home = self.home(op, places)
            rows = [{"event_id": e, "wrtc_points": p, "is_multi_op": m, "is_out_of_area": qa != home}
                    for e, qa, m, p in entries.pop(op)]
            totals = [sum(e["wrtc_points"] for e in select_best_events(
                rows, rules[f"{kind}_best_n"], rules[f"{kind}_max_multi_op"], rules[f"{kind}_max_out_of_area"])[0])
                for kind in ("standard", "youth")]
            people.append([op, home, round(totals[0], 1), round(totals[1], 1), 0, int(op in youth)])

        slots = {a["code"]: a["slots"] for a in rules["qualification_areas"]}
        dxcc_used: dict[str, int] = defaultdict(int)
        for person in sorted(people, key=lambda p: -p[2]):
            dxcc = limited_dxcc(person[0], person[1])
            if slots.get(person[1], 0) > 0 and person[2] > 0 and not (dxcc and dxcc_used[dxcc] >= rules["dxcc_max_team_leaders"]):
                person[4] = 1
                slots[person[1]] -= 1
                if dxcc:
                    dxcc_used[dxcc] += 1
        with self._lock, self._db:
            self._db.execute("DELETE FROM people")
            self._db.executemany("INSERT INTO people VALUES (?,?,?,?,?,?)", people)

    # --- Serving ---------------------------------------------------------------------

    def benchmarks(self) -> dict[str, Any]:
        """Average Maximum Event Score over the latest two editions, and contest values, by area."""
        season = {(e["family"], e["year"]) for e in self.season()}
        scores: dict[str, dict[str, dict[str, list[int]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        for r in self._all("SELECT * FROM maxima"):
            if (r["family"], r["year"]) in season:
                for tier, best in json.loads(r["scores"]).items():
                    if best:
                        scores[r["area"]][r["family"]][tier].append(best)
        areas = [f"{a['code']}/{sub}" for a in self.rules["qualification_areas"] for sub in a["sub_areas"] or [""]]
        return {
            "maxima": {area: {f: {t: round(sum(v) / len(v)) for t, v in tiers.items()} for f, tiers in fams.items()}
                       for area, fams in scores.items()},
            "values": {area: {f: event_max_points(e, "", *area.split("/")) for f, e in self.families.items()}
                       for area in areas},
        }

    def forecast(self, race: str, call: str, live: dict[str, Any]) -> dict[str, Any]:
        """Everything the browser needs to simulate one race: an area's, or the worldwide youth one."""
        call = call.strip().upper()
        areas = {a["code"]: a for a in self.rules["qualification_areas"]}
        live_ops = {o["operator_call"]: o for o in live["operators"]}
        places = {}
        mine = live_ops.get(call)
        if call:
            places = {r["callsign"]: r["qa"] for r in self._all("SELECT * FROM places WHERE callsign=?", (call,))}
        home = mine["home_qa"] if mine and mine["home_qa"] in areas else self.home(call, places) if call else ""
        youth_race = race.upper() == "YOUTH"
        area = home if race.upper() in ("", "AUTO", "YOUTH") else race.upper()
        if area not in areas:
            if call and not youth_race:
                raise ValueError(f"No Qualification Area known for {call}. Choose one.")
            area = "NA1"

        if youth_race:
            ranked = self._all("SELECT * FROM people WHERE youth=1 AND qualified=0 ORDER BY youth_total DESC LIMIT ?",
                               (FIELD_SIZE,))
            current = [o for o in live["operators"] if o["is_youth"] and not o["standard_qualifier"]]
            current.sort(key=lambda o: -o["youth_total_points"])
        else:
            ranked = self._all("SELECT * FROM people WHERE home_qa=? ORDER BY total DESC LIMIT ?", (area, FIELD_SIZE))
            current = sorted((o for o in live["operators"] if o["home_qa"] == area), key=lambda o: -o["total_points"])
        names = [r["op"] for r in ranked if youth_race or r["op"] not in live_ops or live_ops[r["op"]]["home_qa"] == area]
        names = list(dict.fromkeys(names + [o["operator_call"] for o in current[:15]] + ([call] if call else [])))

        history = defaultdict(list)
        marks = ",".join("?" * len(names))
        for r in self._all(f"SELECT * FROM results WHERE op IN ({marks}) ORDER BY year", tuple(names)):
            history[r["op"]].append(r)
        # The best solo score in each area and year, to measure an operator against.
        best = {(r["area"], r["family"], r["year"]): json.loads(r["scores"]).get("SOA_HP", 0)
                for r in self._all("SELECT * FROM maxima")} if call else {}
        solo_live: dict[tuple, int] = defaultdict(int)
        for e in (e for o in live["operators"] for e in o["all_events"] if call and not e["is_void"] and not e["is_multi_op"]):
            key = (e["event_id"], e["qa"], e["sub_area"])
            solo_live[key] = max(solo_live[key], e["raw_score"])
        people = {r["op"]: r for r in self._all(f"SELECT * FROM people WHERE op IN ({marks})", tuple(names))}
        def tier(r):
            # Results keep one tier for both powers of multi-single. Low power earned 0.8 of the contest value, not 0.9.
            value = event_max_points(self.families[r["family"]], r["callsign"], r["qa"], r["sub_area"])
            return "MS_LP" if r["tier"] == "MS" and r["points"] < 0.85 * value * r["share"] else r["tier"]
        field = []
        for op in names:
            person, now, official = people.get(op), live_ops.get(op), official_2026().get(op)
            op_home = now["home_qa"] if now else person["home_qa"] if person else home if op == call else area
            if op == call and not youth_race:
                op_home = area
            entity = entity_for(op)
            field.append({
                "call": op,
                "home_qa": op_home,
                "dxcc": None if youth_race else limited_dxcc(op, op_home),
                "country": entity.dxcc if entity else "",
                "live": [{"event_id": e["event_id"], "callsign": e["callsign"], "points": e["wrtc_points"],
                          "multi": e["is_multi_op"], "away": e["qa"] != op_home,
                          **({"raw": e["raw_score"], "low": e["power"] != "HIGH",
                              "solo_best": solo_live[(e["event_id"], e["qa"], e["sub_area"])]} if op == call else {})}
                         for e in (now["all_events"] if now else []) if not e["is_void"]],
                "history": [{"family": r["family"], "year": r["year"], "callsign": r["callsign"], "tier": tier(r),
                             "points": r["points"], "share": r["share"], "raw": r["raw_score"],
                             "multi": bool(r["is_multi_op"]), "away": r["qa"] != op_home,
                             **({"solo_best": best.get((f"{r['qa']}/{r['sub_area']}", r["family"], r["year"]), 0)}
                                if op == call else {})} for r in history[op]],
                "official_2026": official and {"points": official.points, "rank": official.rank,
                                               "entries": official.entries, "area": official.area_2026},
            })

        kind = "youth" if youth_race else "standard"
        slots = self.rules["youth_slots"] if youth_race else areas[area]["slots"]
        sub_area = station_area(call)[1] if call else ""
        last = next((r for r in history.get(call, [])[::-1] if r["qa"] == area), None)
        if mine:
            sub_area = next((e["sub_area"] for e in mine["all_events"] if e["qa"] == area), sub_area)
        if sub_area not in areas[area]["sub_areas"]:
            sub_area = last["sub_area"] if last else (areas[area]["sub_areas"] or [""])[0]
        line_2026 = sorted((o.points for o in official_2026().values() if o.home_qa == area), reverse=True)
        editions = defaultdict(list)
        for r in self._all("SELECT family, year FROM editions WHERE entries > 0 ORDER BY year"):
            editions[r["family"]].append(r["year"])
        return {
            "race": "YOUTH" if youth_race else area,
            "race_name": "Youth Team Leader, worldwide" if youth_race else areas[area]["name"],
            "call": call,
            "station_area": f"{area}/{sub_area}",
            "slots": slots,
            "limits": {"best": self.rules[f"{kind}_best_n"], "multi": self.rules[f"{kind}_max_multi_op"],
                       "away": self.rules[f"{kind}_max_out_of_area"], "dxcc": self.rules["dxcc_max_team_leaders"]},
            "line_2026": None if youth_race or len(line_2026) < slots else line_2026[slots - 1],
            "editions": editions,
            "season": self.season(),
            "field": field,
        }
