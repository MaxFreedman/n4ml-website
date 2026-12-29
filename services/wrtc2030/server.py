#!/usr/bin/env python3
"""Lightweight HTTP API server for the WRTC 2030 analysis tool.

Python 3 stdlib only, designed for a 1 CPU / 1 GiB RAM Debian VPS behind Nginx.
"""

from __future__ import annotations

import argparse
import gzip
import http.client
from datetime import date, datetime, timezone
import logging
import json
import os
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

try:
    from . import adjudication
    from .sources import fetch_event_source
    from .fetchers import parse_scores_csv, submission_details
    from .history import History
    from .locations import needs_reported_location, station_area
    from .rules import WRTC_2030_RULES
    from .scoring import compute_standings, simulate_operator
    from .store import WrtcStore
except ImportError:
    import adjudication
    from sources import fetch_event_source
    from fetchers import parse_scores_csv, submission_details  # type: ignore[no-redef]
    from history import History  # type: ignore[no-redef]
    from locations import needs_reported_location, station_area  # type: ignore[no-redef]
    from rules import WRTC_2030_RULES  # type: ignore[no-redef]
    from scoring import compute_standings, simulate_operator  # type: ignore[no-redef]
    from store import WrtcStore  # type: ignore[no-redef]

MAX_REQUEST_BYTES = 2 * 1024 * 1024


class WrtcService:
    def __init__(self, db_path: str | Path) -> None:
        self.rules = {**WRTC_2030_RULES, "events": [dict(e) for e in WRTC_2030_RULES["events"]]}
        self.store = WrtcStore(db_path)
        self.history = History(Path(db_path).with_name(Path(db_path).stem + "-history.sqlite3"), self.rules)
        self._refresh_lock = threading.Lock()
        self._refresh_running = False

        # Only retain one ranking snapshot on the small VPS. Concurrent readers
        # share a single computation, including across page and QA changes.
        self._ranking_lock = threading.RLock()
        self._ranking_key = None
        self._ranking = None

    def rankings(self, source, event_id=None):
        with self._ranking_lock:
            key = (self.store.revision, source, event_id)
            if self._ranking_key != key:
                self._ranking = self._ranking_key = None
                self._ranking = compute_standings(
                    self.store.get_scores(event_id, source), self.rules, self.store.list_youth()
                )
                self._ranking_key = key
            return self._ranking

    def forecast(self, race, call):
        standings = self.rankings("best")
        forecast = self.history.forecast(race, call, standings)
        return adjudication.enrich(forecast, standings, self.rules, adjudication.profiles(self.store.matched_scores()))

    def standings_page(self, source, event_id, qa, youth_only, page, size):
        if page < 1 or not 1 <= size <= 100:
            raise ValueError("Page must be positive and pageSize must be between 1 and 100")
        ranking = self.rankings(source, event_id)
        rows = ranking["operators"]
        if qa.upper() != "ALL":
            rows = [op for op in rows if op["home_qa"] == qa.upper()]
        if youth_only:
            rows = sorted((o for o in rows if o["is_youth"]), key=lambda o: (
                o.get("youth_rank") or float("inf"), -o["youth_total_points"], o["operator_call"]))
        pages = max(1, (len(rows) + size - 1) // size)
        page = min(page, pages)
        visible = rows[(page - 1) * size:page * size]
        stages = self.store.score_stages(e for op in visible for e in op["all_events"])
        operators = [{**op, "all_events": [{**e, "stages": stages[e["event_id"], e["callsign"]]}
                                           for e in op["all_events"]]} for op in visible]
        return {**ranking, "operators": operators,
                "page": page, "page_size": size, "pages": pages, "matching_operators": len(rows),
                "source_mode": source, "event_filter": event_id, "qa_filter": qa}

    def refresh_due(self, now: datetime) -> None:
        counts = self.store.get_score_counts()
        for event in self.rules["events"]:
            age = (now.date() - date.fromisoformat(event["date"])).days
            if age < 0:
                continue
            eid = event["id"]
            if age <= 30:
                self.refresh_sources(eid, "raw_3830")
            last = self.store.last_sponsor_check(eid)
            interval = 7 if counts.get(eid, {}).get("final_sponsor") else 1
            if not last or (now - datetime.fromisoformat(last.replace("Z", "+00:00"))).days >= interval:
                if not counts.get(eid, {}).get("final_sponsor"):
                    self.refresh_sources(eid, "raw_sponsor")
                self.refresh_sources(eid, "final_sponsor")

    def auto_refresh(self, stop: threading.Event) -> None:
        """Run independently of visitors. Avoid delaying other contests for QTH lookups."""
        while not stop.is_set():
            try:
                self.refresh_due(datetime.now(timezone.utc))
            except Exception:
                logging.exception("Automatic score refresh failed")
            stop.wait(900)

    def build_history(self, stop: threading.Event) -> None:
        while not stop.is_set():
            for task in (self.history.refresh_solar, lambda: self.history.build(stop)):
                try:
                    task()
                except Exception:
                    logging.exception("Updating simulator data failed")
            stop.wait(6 * 3600)

    def close(self) -> None:
        self.store.close()
        self.history.close()

    def cache_locations(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.read_locations(stop)
            except Exception:
                logging.exception("Reading station locations failed")
            stop.wait(300)

    def read_locations(self, stop: threading.Event) -> None:
        today = datetime.now(timezone.utc).date()
        for event in self.rules["events"]:
            if not 0 <= (today - date.fromisoformat(event["date"])).days <= 30:
                continue
            locations = self.store.station_locations()
            changed = False
            for row in self.store.get_scores(event["id"], "raw_3830"):
                if stop.is_set():
                    return
                url = row["source_url"]
                known = locations.get(url)
                if known if not row["is_multi_op"] else known and known[1] is not None:
                    continue
                if not row["is_multi_op"] and not needs_reported_location(row["callsign"]):
                    continue
                try:
                    self.store.save_location(url, *submission_details(url))
                    changed = True
                except (ValueError, OSError, http.client.HTTPException):
                    logging.warning("Could not read 3830 submission for %s", row["callsign"])
            if changed:
                self.refresh_sources(event["id"], "raw_3830")

    def refresh_sources(self, event_id: str | None = None, source_filter: str = "both") -> dict[str, Any]:
        if not self._refresh_lock.acquire(blocking=False):
            return {"status": "busy", "message": "A refresh is already running."}
        self._refresh_running = True
        results: list[dict[str, Any]] = []
        try:
            events = (
                [e for e in self.rules["events"] if e["id"] == event_id]
                if event_id
                else self.rules["events"]
            )
            sources = (
                ["raw_3830", "raw_sponsor", "final_sponsor"]
                if source_filter == "both"
                else [source_filter]
            )
            today = datetime.now(timezone.utc).date().isoformat()
            for event in events:
                if event["date"] > today:
                    continue
                for src in sources:
                    if src not in ("raw_3830", "raw_sponsor", "final_sponsor"):
                        continue
                    try:
                        rows, url, message = fetch_event_source(event, src)
                        if not url:
                            self.store.record_fetch_run(event["id"], src, "skipped", 0, "", message)
                            results.append({"event_id": event["id"], "source": src, "status": "skipped", "count": 0, "message": message})
                            continue
                        if src == "raw_3830":
                            event["source_3830_url"] = url
                            locations = self.store.station_locations()
                            for row in rows:
                                qth, operators = locations.get(row["source_url"], ("", None))
                                if qth:
                                    row["qa"], row["sub_area"] = station_area(row["callsign"], qth)
                                if operators and row["is_multi_op"]:
                                    row["operator_call"] = operators
                        else:
                            claims = {r["callsign"]: r for r in self.store.get_scores(event["id"], "raw_3830")}
                            if src == "final_sponsor":
                                claims.update({r["callsign"]: r for r in self.store.get_scores(event["id"], "raw_sponsor")})
                            for row in rows:
                                claim = claims.get(row["callsign"])
                                if not claim:
                                    continue
                                if not row.get("explicit_location"):
                                    row["qa"], row["sub_area"] = claim["qa"], claim["sub_area"]
                                if row["operator_call"] == row["callsign"]:
                                    row["operator_call"] = claim["operator_call"]
                                if row["operator_call"] == claim["operator_call"]:
                                    row["youth_flag"] |= bool(claim["youth_flag"])
                        if rows:
                            count = self.store.upsert_scores(rows, replace_event_source=(event["id"], src))
                        else:
                            count = 0
                        self.store.record_fetch_run(event["id"], src, "ok", count, url, message)
                        results.append({"event_id": event["id"], "source": src, "status": "ok", "count": count, "url": url, "message": message})
                    except Exception as exc:  # noqa: BLE001
                        msg = str(exc)
                        self.store.record_fetch_run(event["id"], src, "error", 0, event.get("source_3830_url" if src == "raw_3830" else "source_sponsor_url", ""), msg)
                        results.append({"event_id": event["id"], "source": src, "status": "error", "count": 0, "message": msg})
            return {"status": "done", "results": results}
        finally:
            self._refresh_running = False
            self._refresh_lock.release()


def make_handler(service: WrtcService) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep logs quiet by default on the small VPS.
            return

        def _send(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8", extra_headers: dict[str, str] | None = None) -> None:
            encodings = {}
            for token in self.headers.get("Accept-Encoding", "").lower().split(","):
                coding, _, params = token.strip().partition(";")
                encodings[coding.strip()] = not re.fullmatch(r"\s*q\s*=\s*0(?:\.0*)?\s*", params)
            self.send_response(status)
            self.send_header("Vary", "Accept-Encoding")
            if len(body) >= 1024 and encodings.get("gzip", encodings.get("*", False)):
                body = gzip.compress(body, compresslevel=1)
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: Any) -> None:
            self._send(status, json.dumps(payload, separators=(",", ":")).encode("utf-8"))

        def _can_edit(self) -> bool:
            # Nginx sets this header on every public request, replacing any the visitor sent.
            # Only someone on the server itself, or tunnelled to it, arrives without it.
            return "X-Real-IP" not in self.headers

        def _read_body(self) -> bytes:
            length_raw = self.headers.get("Content-Length", "0")
            try:
                length = int(length_raw)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length") from exc
            if length < 0 or length > MAX_REQUEST_BYTES:
                raise ValueError(f"Request body must be between 0 and {MAX_REQUEST_BYTES} bytes")
            return self.rfile.read(length) if length else b""

        def _read_json(self) -> dict[str, Any]:
            raw = self._read_body()
            if not raw:
                return {}
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = urllib.parse.parse_qs(parsed.query)

            try:
                if path == "/api/wrtc2030/health":
                    self._send_json(200, {"ok": True, "service": "wrtc2030"})
                    return

                if path == "/api/wrtc2030/rules":
                    self._send_json(200, service.rules)
                    return

                if path == "/api/wrtc2030/events":
                    counts = service.store.get_score_counts()
                    events = [
                        {**e, "score_counts": counts.get(e["id"], {})}
                        for e in service.rules["events"]
                    ]
                    self._send_json(200, {"events": events})
                    return

                if path == "/api/wrtc2030/status":
                    self._send_json(200, {
                        "can_edit": self._can_edit(),
                        "refresh_running": service._refresh_running,
                        "score_counts": service.store.get_score_counts(),
                        "recent_runs": service.store.get_latest_fetch_runs(50),
                        "youth_count": len(service.store.list_youth()),
                    })
                    return

                if path == "/api/wrtc2030/standings":
                    qa = query.get("qa", ["ALL"])[0]
                    source = query.get("source", ["best"])[0]
                    if source not in ("best", "raw_3830", "raw_sponsor", "final_sponsor", "manual"):
                        self._send_json(400, {"error": "Invalid source parameter"})
                        return
                    event_id = query.get("event", [None])[0] or None
                    youth_only = query.get("youthOnly", ["0"])[0] in ("1", "true", "yes")
                    standings = service.standings_page(
                        source, event_id, qa, youth_only, int(query.get("page", ["1"])[0]),
                        int(query.get("pageSize", ["50"])[0]),
                    )
                    self._send_json(200, standings)
                    return

                if path == "/api/wrtc2030/forecast":
                    self._send_json(200, service.forecast(
                        query.get("race", [""])[0], query.get("call", [""])[0]))
                    return

                if path == "/api/wrtc2030/benchmarks":
                    self._send_json(200, service.history.benchmarks())
                    return

                if path == "/api/wrtc2030/outlook":
                    self._send_json(200, service.history.outlook(query.get("qa", ["NA1"])[0]))
                    return

                match_op = re.fullmatch(r"/api/wrtc2030/operator/([A-Za-z0-9/%-]+)", path)
                if match_op:
                    call = urllib.parse.unquote(match_op.group(1)).upper()
                    source = query.get("source", ["best"])[0]
                    standings = service.rankings(source)
                    found = next((o for o in standings["operators"] if o["operator_call"] == call), None)
                    if not found:
                        self._send_json(404, {"error": f"Operator {call} not found"})
                        return
                    self._send_json(200, found)
                    return

                if path == "/api/wrtc2030/youth":
                    self._send_json(200, {"youth": service.store.list_youth()})
                    return

                if path == "/api/wrtc2030/youth/export":
                    fmt = query.get("format", ["json"])[0].lower()
                    if fmt == "csv":
                        body = service.store.export_youth("csv").encode("utf-8")
                        self._send(
                            200,
                            body,
                            "text/csv; charset=utf-8",
                            {"Content-Disposition": 'attachment; filename="wrtc2030-youth-roster.csv"'},
                        )
                    else:
                        body = service.store.export_youth("json").encode("utf-8")
                        self._send(
                            200,
                            body,
                            "application/json; charset=utf-8",
                            {"Content-Disposition": 'attachment; filename="wrtc2030-youth-roster.json"'},
                        )
                    return

                self._send_json(404, {"error": "Not found"})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"

            try:
                # Visitors may ask for a refresh, which only reads the published score lists.
                if path != "/api/wrtc2030/refresh" and not self._can_edit():
                    self._read_body()
                    self._send_json(403, {"error": "Editing is only available on the server"})
                    return

                if path == "/api/wrtc2030/simulate":
                    body = self._read_json()
                    op_call = str(body.get("operator_call") or "")
                    home_qa = body.get("home_qa") or None
                    source = str(body.get("source") or "best")
                    if source not in ("best", "raw_3830", "raw_sponsor", "final_sponsor", "manual"):
                        self._send_json(400, {"error": "Invalid source"})
                        return
                    projected = body.get("projected_events") or []
                    if not isinstance(projected, list):
                        self._send_json(400, {"error": "projected_events must be a list"})
                        return
                    # Serialize simulations with cache fills on the single-core host.
                    with service._ranking_lock:
                        baseline = service.rankings(source)
                        result = simulate_operator(
                            service.store.get_scores(source_mode=source),
                            service.rules,
                            service.store.list_youth(),
                            operator_call=op_call,
                            home_qa=home_qa,
                            projected_events=projected,
                            baseline=baseline,
                        )
                    self._send_json(200, result)
                    return

                if path == "/api/wrtc2030/youth":
                    body = self._read_json()
                    entries = body.get("youth") if isinstance(body.get("youth"), list) else [body]
                    count = service.store.upsert_youth(entries)
                    self._send_json(200, {"updated": count, "youth": service.store.list_youth()})
                    return

                if path == "/api/wrtc2030/youth/import":
                    body = self._read_json()
                    content = str(body.get("content") or "")
                    fmt = str(body.get("format") or "auto")
                    count = service.store.import_youth_payload(content, fmt=fmt)
                    self._send_json(200, {"imported": count, "youth": service.store.list_youth()})
                    return

                if path == "/api/wrtc2030/scores/import":
                    body = self._read_json()
                    event_id = str(body.get("event_id") or "")
                    if not any(e["id"] == event_id for e in service.rules["events"]):
                        self._send_json(400, {"error": f"Unknown event_id: {event_id}"})
                        return
                    source = str(body.get("source") or "manual")
                    if source not in ("manual", "raw_3830", "raw_sponsor", "final_sponsor"):
                        self._send_json(400, {"error": "Invalid source"})
                        return
                    content = str(body.get("content") or "").strip()
                    if not content:
                        self._send_json(400, {"error": "Empty content"})
                        return
                    if content[0] in "[{":
                        parsed_json = json.loads(content)
                        raw_rows = parsed_json.get("scores", parsed_json) if isinstance(parsed_json, dict) else parsed_json
                        rows = [{**r, "event_id": event_id, "source": source} for r in raw_rows if isinstance(r, dict)]
                    else:
                        rows = parse_scores_csv(content, event_id, source=source)
                    count = service.store.upsert_scores(rows)
                    service.store.record_fetch_run(event_id, source, "ok", count, "manual-import", f"Imported {count} rows")
                    self._send_json(200, {"imported": count})
                    return

                if path == "/api/wrtc2030/refresh":
                    body = self._read_json()
                    event_id = body.get("event_id") or None
                    source = str(body.get("source") or "both")
                    result = service.refresh_sources(event_id=event_id, source_filter=source)
                    self._send_json(200 if result["status"] != "busy" else 409, result)
                    return

                self._send_json(404, {"error": "Not found"})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except json.JSONDecodeError as exc:
                self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": str(exc)})

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if not self._can_edit():
                self.close_connection = True
                self._send_json(403, {"error": "Editing is only available on the server"})
                return
            match = re.fullmatch(r"/api/wrtc2030/youth/([A-Za-z0-9/%-]+)", path)
            if not match:
                self._send_json(404, {"error": "Not found"})
                return
            call = urllib.parse.unquote(match.group(1)).upper()
            deleted = service.store.delete_youth(call)
            self._send_json(200 if deleted else 404, {"deleted": deleted, "callsign": call})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the WRTC 2030 analysis API server")
    parser.add_argument("--host", default=os.environ.get("WRTC2030_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("WRTC2030_PORT", "8787")))
    parser.add_argument(
        "--db",
        default=os.environ.get("WRTC2030_DB", "/var/lib/n4ml-wrtc2030/wrtc2030.sqlite3"),
    )
    parser.add_argument("--no-seed", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    service = WrtcService(args.db)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(service))
    stop = threading.Event()
    worker = threading.Thread(target=service.auto_refresh, args=(stop,), daemon=True)
    worker.start()
    locations = threading.Thread(target=service.cache_locations, args=(stop,), daemon=True)
    locations.start()
    history = threading.Thread(target=service.build_history, args=(stop,), daemon=True)
    history.start()
    print(f"WRTC 2030 API listening on http://{args.host}:{args.port} (db: {args.db})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        worker.join()
        locations.join()
        history.join()
        server.server_close()
        service.close()


if __name__ == "__main__":
    main()
