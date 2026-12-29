"""SQLite storage for WRTC 2030 scores, youth roster, and fetch metadata."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def normalize_call(callsign: str) -> str:
    return callsign.strip().upper()


SCHEMA = """
CREATE TABLE IF NOT EXISTS scores (
    event_id TEXT NOT NULL,
    source TEXT NOT NULL,              -- 'raw_3830' | 'raw_sponsor' | 'final_sponsor' | 'manual'
    callsign TEXT NOT NULL,
    operator_call TEXT NOT NULL,       -- credited operator(s), space-separated for multi-op
    qa TEXT NOT NULL,                  -- Qualification Area code (e.g., NA1, EU4)
    sub_area TEXT NOT NULL DEFAULT '', -- optional sub-area code for normalization
    home_qa TEXT NOT NULL DEFAULT '',  -- operator's declared home QA if known
    category TEXT NOT NULL,            -- SOABHP, SOABLP, SOABQRP, M/S, etc.
    is_multi_op INTEGER NOT NULL DEFAULT 0,
    is_assisted INTEGER NOT NULL DEFAULT 0,
    power TEXT NOT NULL DEFAULT 'HIGH', -- HIGH | LOW | QRP
    raw_score INTEGER NOT NULL,
    qsos INTEGER NOT NULL DEFAULT 0,
    mults INTEGER NOT NULL DEFAULT 0,
    hours REAL,
    youth_flag INTEGER NOT NULL DEFAULT 0, -- set if sponsor/3830 explicitly flags youth
    source_url TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (event_id, source, callsign)
);

CREATE INDEX IF NOT EXISTS idx_scores_event ON scores(event_id, source);
CREATE INDEX IF NOT EXISTS idx_scores_station ON scores(event_id, callsign, source);
CREATE INDEX IF NOT EXISTS idx_scores_operator ON scores(operator_call);
CREATE INDEX IF NOT EXISTS idx_scores_qa ON scores(qa);

CREATE TABLE IF NOT EXISTS youth_roster (
    callsign TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    birth_year INTEGER,
    home_qa TEXT NOT NULL DEFAULT '',
    eligible INTEGER NOT NULL DEFAULT 1, -- 1=yes, 0=manual override exclude
    source TEXT NOT NULL DEFAULT 'manual', -- 'manual' | 'import' | 'wrtc2030' | 'sponsor'
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS station_locations (
    url TEXT PRIMARY KEY,
    qth TEXT NOT NULL,
    operators TEXT                     -- NULL until read from the submission page
);

CREATE TABLE IF NOT EXISTS fetch_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL,              -- 'ok' | 'error' | 'skipped'
    records_count INTEGER NOT NULL DEFAULT 0,
    url TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fetch_runs_event ON fetch_runs(event_id, source, fetched_at);

CREATE TABLE IF NOT EXISTS operator_overrides (
    callsign TEXT PRIMARY KEY,
    home_qa TEXT NOT NULL DEFAULT '',
    exclude_standard INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
"""


class WrtcStore:
    def __init__(self, db_path: str | Path) -> None:
        self.revision = 0
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(SCHEMA)
            if "operators" not in {r["name"] for r in self._conn.execute("PRAGMA table_info(station_locations)")}:
                self._conn.execute("ALTER TABLE station_locations ADD COLUMN operators TEXT")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def upsert_scores(self, rows: list[dict[str, Any]], replace_event_source: tuple[str, str] | None = None) -> int:
        if not rows and replace_event_source is None:
            return 0
        now = utc_now_iso()
        prepared = []
        for row in rows:
            call = normalize_call(str(row.get("callsign", "")))
            if not call:
                continue
            op = normalize_call(str(row.get("operator_call") or call))
            raw_score = int(row.get("raw_score") or 0)
            if raw_score < 0:
                continue
            prepared.append((
                str(row["event_id"]),
                str(row["source"]),
                call,
                op,
                str(row.get("qa") or "UNKNOWN").upper(),
                str(row.get("sub_area") or "").upper(),
                str(row.get("home_qa") or "").upper(),
                str(row.get("category") or "SOABHP").upper(),
                1 if row.get("is_multi_op") else 0,
                1 if row.get("is_assisted") else 0,
                str(row.get("power") or "HIGH").upper(),
                raw_score,
                int(row.get("qsos") or 0),
                int(row.get("mults") or 0),
                float(row["hours"]) if row.get("hours") not in (None, "") else None,
                1 if row.get("youth_flag") else 0,
                str(row.get("source_url") or ""),
                str(row.get("fetched_at") or now),
            ))
        with self._lock, self._conn:
            if replace_event_source is not None:
                event_id, source = replace_event_source
                self._conn.execute(
                    "DELETE FROM scores WHERE event_id = ? AND source = ?",
                    (event_id, source),
                )
            self._conn.executemany(
                """
                INSERT INTO scores (
                    event_id, source, callsign, operator_call, qa, sub_area, home_qa,
                    category, is_multi_op, is_assisted, power, raw_score, qsos, mults,
                    hours, youth_flag, source_url, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id, source, callsign) DO UPDATE SET
                    operator_call = excluded.operator_call,
                    qa = excluded.qa,
                    sub_area = excluded.sub_area,
                    home_qa = excluded.home_qa,
                    category = excluded.category,
                    is_multi_op = excluded.is_multi_op,
                    is_assisted = excluded.is_assisted,
                    power = excluded.power,
                    raw_score = excluded.raw_score,
                    qsos = excluded.qsos,
                    mults = excluded.mults,
                    hours = excluded.hours,
                    youth_flag = excluded.youth_flag,
                    source_url = excluded.source_url,
                    fetched_at = excluded.fetched_at
                """,
                prepared,
            )
            self._conn.commit()
            self.revision += 1
        return len(prepared)

    def get_scores(self, event_id: str | None = None, source_mode: str = "best") -> list[dict[str, Any]]:
        """Return score rows.

        source_mode:
          - 'raw_3830': only 3830 raw/claimed scores
          - 'raw_sponsor': sponsor scores before checking
          - 'final_sponsor': only sponsor final scores
          - 'manual': only manual imported scores
          - 'best': prefer final_sponsor > manual > raw_sponsor > raw_3830 per (event_id, callsign)
        """
        conditions, params = [], []
        if event_id:
            conditions.append("s.event_id=?")
            params.append(event_id)
        if source_mode != "best":
            conditions.append("s.source=?")
            params.append(source_mode)
        else:
            # Published sponsor lists retire the whole preceding stage, including
            # missing logs and DQs. Partial manual imports override individual calls.
            conditions.append("""(s.source NOT IN ('raw_sponsor','raw_3830') OR s.event_id NOT IN (
                SELECT event_id FROM scores WHERE source='final_sponsor' AND source_url LIKE 'https://%'
            )) AND (s.source!='raw_3830' OR s.event_id NOT IN (
                SELECT event_id FROM scores WHERE source='raw_sponsor' AND source_url LIKE 'https://%'
            ))""")
            conditions.append("""NOT EXISTS (
                SELECT 1 FROM scores p INDEXED BY idx_scores_station
                WHERE p.event_id=s.event_id AND p.callsign=s.callsign
                AND ((p.source='final_sponsor' AND s.source!='final_sponsor')
                  OR (p.source='manual' AND s.source IN ('raw_3830','raw_sponsor'))
                  OR (p.source='raw_sponsor' AND s.source='raw_3830'))
            )""")
        with self._lock:
            return [dict(r) for r in self._conn.execute(
                "SELECT s.* FROM scores s WHERE " + " AND ".join(conditions), params)]

    def score_stages(self, entries):
        stages = {}
        with self._lock:
            for e in entries:
                key = e["event_id"], e["callsign"]
                if key not in stages:
                    stages[key] = dict(self._conn.execute(
                        "SELECT source,raw_score FROM scores WHERE event_id=? AND callsign=?", key))
        return stages

    def record_fetch_run(
        self,
        event_id: str,
        source: str,
        status: str,
        records_count: int = 0,
        url: str = "",
        message: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO fetch_runs (event_id, source, status, records_count, url, message, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, source, status, records_count, url, message[:500], utc_now_iso()),
            )
            self._conn.commit()

    def matched_scores(self):
        with self._lock:
            return self._conn.execute("""
                SELECT substr(p.event_id, 6), p.source, 1.0 * f.raw_score / p.raw_score
                FROM scores p JOIN scores f ON p.event_id=f.event_id AND p.callsign=f.callsign
                WHERE p.source IN ('raw_sponsor','raw_3830') AND f.source='final_sponsor'
                  AND p.raw_score>0 AND f.raw_score>0
            """).fetchall()

    def last_sponsor_check(self, event_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT fetched_at FROM fetch_runs WHERE event_id=? AND source='final_sponsor' "
                "AND url!='manual-import' ORDER BY id DESC LIMIT 1", (event_id,)
            ).fetchone()
            return row[0] if row else None

    def get_latest_fetch_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM fetch_runs ORDER BY id DESC LIMIT ?",
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    def get_score_counts(self) -> dict[str, dict[str, int]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT event_id, source, COUNT(*) AS cnt FROM scores GROUP BY event_id, source"
            )
            counts: dict[str, dict[str, int]] = {}
            for row in cur.fetchall():
                counts.setdefault(row["event_id"], {})[row["source"]] = int(row["cnt"])
            return counts

    # Youth roster management
    def list_youth(self) -> list[dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM youth_roster ORDER BY callsign ASC")
            return [dict(r) for r in cur.fetchall()]

    def upsert_youth(self, entries: list[dict[str, Any]]) -> int:
        now = utc_now_iso()
        prepared = []
        for entry in entries:
            call = normalize_call(str(entry.get("callsign", "")))
            if not call:
                continue
            birth_year_raw = entry.get("birth_year")
            birth_year = int(birth_year_raw) if birth_year_raw not in (None, "") else None
            if birth_year is not None and not (1990 <= birth_year <= 2025):
                raise ValueError(f"Invalid birth_year for {call}: {birth_year}")
            eligible = entry.get("eligible", True)
            if isinstance(eligible, str):
                eligible = eligible.strip().lower() not in ("0", "false", "no", "n")
            prepared.append((
                call,
                str(entry.get("name") or "").strip(),
                birth_year,
                str(entry.get("home_qa") or "").strip().upper(),
                1 if eligible else 0,
                str(entry.get("source") or "manual").strip().lower(),
                str(entry.get("notes") or "").strip(),
                now,
            ))
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO youth_roster (
                    callsign, name, birth_year, home_qa, eligible, source, notes, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(callsign) DO UPDATE SET
                    name = excluded.name,
                    birth_year = excluded.birth_year,
                    home_qa = excluded.home_qa,
                    eligible = excluded.eligible,
                    source = excluded.source,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                prepared,
            )
            self._conn.commit()
            self.revision += 1
        return len(prepared)

    def delete_youth(self, callsign: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM youth_roster WHERE callsign = ?",
                (normalize_call(callsign),),
            )
            self._conn.commit()
            self.revision += 1
            return cur.rowcount > 0

    def import_youth_payload(self, content: str, fmt: str = "auto") -> int:
        stripped = content.strip()
        if not stripped:
            return 0
        if fmt == "json" or (fmt == "auto" and stripped[0] in "[{"):
            parsed = json.loads(stripped)
            items = parsed.get("youth", parsed) if isinstance(parsed, dict) else parsed
            if not isinstance(items, list):
                raise ValueError("JSON youth import must be a list or { youth: [...] }")
            entries = [{**item, "source": item.get("source") or "import"} for item in items if isinstance(item, dict)]
            return self.upsert_youth(entries)

        reader = csv.DictReader(io.StringIO(stripped))
        entries = []
        for row in reader:
            norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
            call = norm.get("callsign") or norm.get("call") or ""
            if not call:
                continue
            entries.append({
                "callsign": call,
                "name": norm.get("name", ""),
                "birth_year": norm.get("birth_year") or norm.get("dob_year") or None,
                "home_qa": norm.get("home_qa") or norm.get("qa") or "",
                "eligible": norm.get("eligible") or "true",
                "source": norm.get("source") or "import",
                "notes": norm.get("notes", ""),
            })
        return self.upsert_youth(entries)

    def export_youth(self, fmt: str = "json") -> str:
        rows = self.list_youth()
        if fmt == "csv":
            buf = io.StringIO()
            fieldnames = ["callsign", "name", "birth_year", "home_qa", "eligible", "source", "notes", "updated_at"]
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k, "") for k in fieldnames})
            return buf.getvalue()
        return json.dumps({"youth": rows, "exportedAt": utc_now_iso()}, indent=2)

    def get_operator_overrides(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM operator_overrides")
            return {r["callsign"]: dict(r) for r in cur.fetchall()}

    def station_locations(self) -> dict[str, tuple[str, str | None]]:
        """Submission URL -> (reported QTH, operators or None if not read yet)."""
        with self._lock:
            return {r["url"]: (r["qth"], r["operators"])
                    for r in self._conn.execute("SELECT url, qth, operators FROM station_locations")}

    def save_location(self, url: str, qth: str, operators: str = "") -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO station_locations VALUES (?, ?, ?)", (url, qth, operators))
