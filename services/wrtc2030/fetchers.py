"""Live HTTP fetchers and parsers for 3830scores.com and contest sponsor results."""

from __future__ import annotations

import csv
import html as html_lib
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

USER_AGENT = "n4ml-wrtc2030-analyzer/1.0 (+https://n4ml.net/projects/wrtc2030/)"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 20
MIN_HOST_INTERVAL_SECONDS = 1.0

ALLOWED_HOSTS = frozenset({
    "3830scores.com",
    "www.3830scores.com",
    "cqww.com",
    "www.cqww.com",
    "cqwpx.com",
    "www.cqwpx.com",
    "contests.arrl.org",
    "www.arrl.org",
    "arrl.org",
    "www.darc.de",
    "darc.de",
    "dxhf2.darc.de",
    "www.jarl.org",
    "jarl.org",
    "www.jarl.com",
    "jarl.com",
    "www.9adx.com",
    "9adx.com",
    "www.9adx-contest.com",
    "9adx-contest.com",
    "www.hrs.hr",
    "hrs.hr",
    "www.wrtc2030.hr",
    "wrtc2030.hr",
    "iaru.org",
    "www.iaru.org",
})

_host_locks: dict[str, float] = {}
_rate_lock = threading.Lock()


def validate_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise ValueError(f"Host not in allowlist: {host}")
    if parsed.username or parsed.password:
        raise ValueError("Credentials in URLs are not permitted")
    return url


def polite_get(url: str, timeout: int = REQUEST_TIMEOUT_SECONDS) -> str:
    validate_url(url)
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    with _rate_lock:
        now = time.monotonic()
        last = _host_locks.get(host, 0.0)
        wait = MIN_HOST_INTERVAL_SECONDS - (now - last)
        if wait > 0:
            time.sleep(wait)
        _host_locks[host] = time.monotonic()

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/csv,application/json;q=0.9,*/*;q=0.5",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        final_url = response.geturl()
        validate_url(final_url)
        data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError(f"Response exceeded {MAX_RESPONSE_BYTES} bytes limit")
        charset = response.headers.get_content_charset() or "utf-8"
        return data.decode(charset, errors="replace")


def parse_int(text: str) -> int:
    cleaned = re.sub(r"[^\d]", "", str(text or ""))
    return int(cleaned) if cleaned else 0


def parse_float(text: str) -> float | None:
    duration = re.fullmatch(r"(\d+)[:Hh]([0-5]\d)", text.strip())
    if duration:
        return int(duration[1]) + int(duration[2]) / 60
    text = text.replace(",", ".")
    match = re.search(r"\d+(?:\.\d+)?", str(text or ""))
    return float(match.group(0)) if match else None


def classify_category(cat_text: str) -> tuple[str, bool, bool, str]:
    """Infer (normalized_category, is_multi_op, is_assisted, power) from class text."""
    cat = re.sub(r"\s+", " ", str(cat_text or "")).strip().upper()
    if not cat:
        return "SOABHP", False, False, "HIGH"
    is_multi = bool(
        re.search(r"\bM/S\b|\bM/2\b|\bM/M\b|\bMS\b|\bM2\b|\bMM\b|MULTI", cat)
        and "SINGLE" not in cat
    )
    is_assisted = bool(re.search(r"ASSIST|UNLIMITED|\bSOA\b|SO\(A\)|\(\s*A\s*\)", cat))
    if "NON-ASSIST" in cat or "UNASSIST" in cat or "CLASSIC" in cat:
        is_assisted = False
    if "QRP" in cat:
        power = "QRP"
    elif re.search(r"(?:^|[\s/(\-_]|AB|SB|\d{2,3}M?)LP\b|\bLOW\b", cat):
        power = "LOW"
    else:
        power = "HIGH"
    return cat[:32], is_multi, is_assisted, power


US_AREAS = {
    ("NA1", "W1"): "ME NH VT MA CT RI EMA WMA",
    ("NA1", "W2"): "NY NJ NLI ENY WNY NNJ SNJ NYC",
    ("NA1", "W3"): "PA DE MD DC EPA WPA MDC",
    ("NA2", ""): "KY VA TN NC TENNESSEE KENTUCKY VIRGINIA",
    ("NA3", ""): "AL GA SC FL NFL SFL WCF ALABAMA GEORGIA FLORIDA",
    ("NA4", ""): "TX NM OK AR LA MS NTX STX WTX TEXAS",
    ("NA5", ""): "CA LAX ORG SDG SJV SV EB SCV SF SB",
    ("NA6", "NORTH"): "WA OR ID MT WY EWA WWA",
    ("NA6", "SOUTH"): "NV UT AZ ARIZONA NEVADA UTAH",
    ("NA7", ""): "MI OH WV",
    ("NA8", ""): "WI IL IN",
    ("NA9", ""): "ND SD MN NE IA CO KS MO",
    ("NA10", "WEST"): "AK",
    ("OC1", ""): "HI",
}

PREFIX_AREAS = (
    ("NA10", "VE|VA|VO|VY|KL7"),
    ("NA11", "V2|VP2|VP9|KP[24]|XE"),
    ("OC1", "KH6"),
    ("EU1", "ES|JW|JX|L[A-N]|LY|O[FGHI]|OJ0|OY|S[A-M]|TF|YL"),
    ("EU2", "3A|C3|F|TM|L[X]|O[NOPQRST]|P[A-I]"),
    ("EU3", "D[A-R]|OE|OK|OL|OZ|OU|OV|HB"),
    ("EU4", "C[QRSTU]|E[A-H]|ZB"),
    ("EU5", "9H|I|T7|TK"),
    ("EU6", "4O|9A|E7|LZ|S5|SV|Y[OPRTU]|Z3|Z6|ZA"),
    ("EU8", "EI|EJ|G|M|2E"),
    ("EU9", "ER|HA|HG|OM|S[N-O]|SP|SQ|3Z|HF|U[R-Z]"),
    ("AS2", "4X|4Z"),
    ("AS3", "HS|E2|VU|BY|9V|9M2"),
    ("AS4", "HL|J[A-S]|7[K-N]|8[J-N]"),
    ("OC2", "VK|ZL"),
    ("SA1", "P[P-Y]|ZP"),
    ("SA2", "LU|LW|CX|CE|HK|YV|PJ4"),
)


def station_area(call: str, qth: str = "", zone: str = "") -> tuple[str, str]:
    """Prefer reported US location over the call district, which may be portable."""
    call = call.strip().upper()
    district = re.match(r"(?:[KNW][A-Z]?|A[A-L])(\d)", call)
    if district and not call.startswith(("KL7", "KH6", "KP2", "KP4")):
        for word in reversed(re.findall("[A-Z]+", qth.upper())):
            for area, states in US_AREAS.items():
                if word in states.split():
                    return area
        digit = district[1]
        if digit in "123":
            return "NA1", "W" + digit
        return {"5": "NA4", "6": "NA5", "7": "NA6", "8": "NA7",
                "9": "NA8", "0": "NA9"}.get(digit, "UNKNOWN"), ""
    if re.match(r"^(U[A-I]|R)", call):
        if parse_int(zone) == 19:
            return "AS4", ""
        return ("AS1" if parse_int(zone) in (17, 18) or re.match(r"(U[A-I]|R[A-Z]?)[890]", call) else "EU7"), ""
    for qa, prefixes in PREFIX_AREAS:
        if re.match(prefixes, call):
            if qa == "EU1":
                return qa, "SOUTH" if call.startswith(("ES", "LY", "YL")) else "NORTH"
            if qa == "NA10":
                return qa, "WEST" if re.match(r"V[EA][4-8]|VY1|KL7", call) else "EAST"
            if qa == "SA2":
                return qa, "NORTH" if call.startswith(("HK", "YV", "PJ4")) else "SOUTH"
            return qa, ""
    return "UNKNOWN", ""


def map_call_to_qa(callsign: str, state_or_qth: str = "", zone: str = "") -> str:
    return station_area(callsign, state_or_qth, zone)[0]


class _TableExtractor(HTMLParser):
    """Extract HTML tables as lists of rows of cell strings."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._parents = []
        self._in_row = False
        self._in_cell = False
        self._current_table: list[list[str]] = []
        self._current_row: list[str] = []
        self._cell_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._parents.append((self._current_table, self._current_row, self._cell_chunks,
                                  self._in_row, self._in_cell))
            self._current_table = []
            self._in_row = self._in_cell = False
        elif tag == "tr" and self._parents:
            self._in_row = True
            self._current_row = []
        elif tag in ("td", "th") and self._in_row:
            self._in_cell = True
            self._cell_chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._in_cell:
            text = re.sub(r"\s+", " ", "".join(self._cell_chunks)).strip()
            self._current_row.append(text)
            self._in_cell = False
        elif tag == "tr" and self._in_row:
            if any(self._current_row):
                self._current_table.append(self._current_row)
            self._in_row = False
        elif tag == "table" and self._parents:
            if self._current_table:
                self.tables.append(self._current_table)
            (self._current_table, self._current_row, self._cell_chunks,
             self._in_row, self._in_cell) = self._parents.pop()


def extract_tables(html: str) -> list[list[list[str]]]:
    parser = _TableExtractor()
    parser.feed(html)
    return parser.tables


def parse_3830_raw_html(html: str, event_id: str, source_url: str = "") -> list[dict[str, Any]]:
    """Parse 3830scores.com currecscores/summary HTML tables into normalized score rows."""
    # A submission can be repeated under a Youth overlay.
    links = {
        html_lib.unescape(label).upper().replace("Ø", "0"): urllib.parse.urljoin(source_url, link)
        for link, label in re.findall(r'href="(showrumor[.]php[?]arg=[^"]+)">([^<]+)</a>', html)
    }
    tables = extract_tables(html)
    rows: list[dict[str, Any]] = []
    for table in tables:
        if len(table) < 2:
            continue
        header_idx = -1
        headers: list[str] = []
        for idx, row in enumerate(table):
            joined = " ".join(c.lower() for c in row)
            if "call" in joined and "score" in joined:
                header_idx = idx
                headers = [c.lower() for c in row]
                break
        if header_idx < 0:
            continue

        def col(*names: str) -> int | None:
            for name in names:
                for i, h in enumerate(headers):
                    if name in h:
                        return i
            return None

        c_call = col("call")
        c_score = col("score")
        c_qso = col("qso")
        c_mult = col("mult", "zone", "sec", "dx", "cty")
        c_class = col("class", "cat")
        c_hrs = col("hrs", "hour", "time")
        c_op = next((i for i, h in enumerate(headers) if h in ("op", "operator", "operators")), None)
        c_qth = col("qth", "st", "state", "cntry", "country", "dxcc")
        if c_call is None or c_score is None:
            continue

        section = table[header_idx - 1][0] if header_idx and len(table[header_idx - 1]) == 1 else ""
        for data_row in table[header_idx + 1:]:
            if len(data_row) == 1:
                section = data_row[0]
                continue
            if len(data_row) <= max(c_call, c_score):
                continue
            label = data_row[c_call].strip().upper().replace("Ø", "0")
            match = re.fullmatch(r"([A-Z0-9/]{3,16})(?:\(([^)]+)\))?", label)
            if not match:
                continue
            call, annotation = match.groups()
            score = parse_int(data_row[c_score])
            if score <= 0:
                continue
            cat_text = data_row[c_class] if c_class is not None and c_class < len(data_row) else section
            cat, is_multi, is_assisted, power = classify_category(cat_text)
            op_text = data_row[c_op].strip().upper() if c_op is not None and c_op < len(data_row) else ""
            if annotation and not annotation.startswith("@"):
                op_text = annotation.split("@")[0]
            op_call = op_text.split()[0].strip(",") if op_text else call
            if not re.match(r"^[A-Z0-9/]{3,16}$", op_call):
                op_call = call
            qth_text = data_row[c_qth] if c_qth is not None and c_qth < len(data_row) else ""
            youth_flag = bool(re.search(r"\bYOUTH\b|\bY\b", cat_text.upper()) and "YEAR" not in cat_text.upper())
            rows.append({
                "event_id": event_id,
                "source": "raw_3830",
                "callsign": call,
                "operator_call": op_call,
                "qa": station_area(call, qth_text)[0],
                "sub_area": station_area(call, qth_text)[1],
                "category": cat,
                "is_multi_op": is_multi,
                "is_assisted": is_assisted,
                "power": power,
                "raw_score": score,
                "qsos": parse_int(data_row[c_qso]) if c_qso is not None and c_qso < len(data_row) else 0,
                "mults": parse_int(data_row[c_mult]) if c_mult is not None and c_mult < len(data_row) else 0,
                "hours": parse_float(data_row[c_hrs]) if c_hrs is not None and c_hrs < len(data_row) else None,
                "youth_flag": youth_flag,
                "source_url": links.get(label, source_url),
            })
    unique = {}
    for row in rows:
        prior = unique.setdefault(row["callsign"], row)
        prior["youth_flag"] |= row["youth_flag"]
    return list(unique.values())


def parse_sponsor_results(content: str, event_id: str, source_url: str = "") -> list[dict[str, Any]]:
    """Parse sponsor final results from HTML table, CSV, or JSON payload."""
    stripped = content.strip()
    if not stripped:
        return []
    if stripped[0] in "[{":
        parsed = json.loads(stripped)
        items = parsed.get("results") or parsed.get("scores") or parsed if isinstance(parsed, dict) else parsed
        if not isinstance(items, list):
            return []
        rows: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            call = str(item.get("callsign") or item.get("call") or "").strip().upper()
            if not call:
                continue
            score = parse_int(str(item.get("score") or item.get("raw_score") or 0))
            if score <= 0:
                continue
            cat, is_multi, is_assisted, power = classify_category(str(item.get("category") or item.get("class") or ""))
            rows.append({
                "event_id": event_id,
                "source": "final_sponsor",
                "callsign": call,
                "operator_call": str(item.get("operator_call") or item.get("op") or call).strip().upper(),
                "qa": str(item.get("qa") or map_call_to_qa(call, str(item.get("qth") or item.get("state") or ""))).upper(),
                "category": cat,
                "is_multi_op": bool(item.get("is_multi_op", is_multi)),
                "is_assisted": bool(item.get("is_assisted", is_assisted)),
                "power": str(item.get("power") or power).upper(),
                "raw_score": score,
                "qsos": parse_int(str(item.get("qsos") or 0)),
                "mults": parse_int(str(item.get("mults") or 0)),
                "youth_flag": bool(item.get("youth_flag", False)),
                "source_url": source_url,
            })
        return rows

    if "<table" in stripped.lower():
        parsed_rows = parse_3830_raw_html(stripped, event_id, source_url)
        for row in parsed_rows:
            row["source"] = "final_sponsor"
        return parsed_rows

    return parse_scores_csv(stripped, event_id, source="final_sponsor", source_url=source_url)


def parse_scores_csv(
    csv_text: str,
    event_id: str,
    source: str = "manual",
    source_url: str = "",
) -> list[dict[str, Any]]:
    first_line = csv_text.splitlines()[0] if csv_text.splitlines() else ""
    delimiter = "\t" if first_line.count("\t") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(csv_text), delimiter=delimiter)
    rows: list[dict[str, Any]] = []
    for row in reader:
        norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
        call = (norm.get("callsign") or norm.get("call") or "").upper()
        if not call:
            continue
        score = parse_int(norm.get("raw_score") or norm.get("score") or "0")
        if score <= 0:
            continue
        cat_text = norm.get("category") or norm.get("class") or "SOABHP"
        cat, is_multi, is_assisted, power = classify_category(cat_text)
        op_call = (norm.get("operator_call") or norm.get("operator") or norm.get("op") or call).upper()
        qa = (norm.get("qa") or map_call_to_qa(call, norm.get("qth") or norm.get("state") or "")).upper()
        rows.append({
            "event_id": event_id,
            "source": source,
            "callsign": call,
            "operator_call": op_call,
            "qa": qa,
            "sub_area": (norm.get("sub_area") or "").upper(),
            "home_qa": (norm.get("home_qa") or "").upper(),
            "category": cat,
            "is_multi_op": is_multi,
            "is_assisted": is_assisted,
            "power": power,
            "raw_score": score,
            "qsos": parse_int(norm.get("qsos") or norm.get("qso") or "0"),
            "mults": parse_int(norm.get("mults") or norm.get("mult") or "0"),
            "hours": parse_float(norm.get("hours") or ""),
            "youth_flag": (norm.get("youth") or norm.get("youth_flag") or "").lower() in ("1", "true", "yes", "y"),
            "source_url": source_url,
        })
    return rows


def reported_qth(url: str) -> str:
    if not re.fullmatch(r"https://www[.]3830scores[.]com/showrumor[.]php[?]arg=[a-zA-Z0-9%+=/-]+", url):
        raise ValueError("Unexpected 3830 submission URL")
    match = re.search(r"QTH:\s*([^<\n]*)", polite_get(url))
    if not match:
        raise ValueError("Missing QTH field")
    return html_lib.unescape(match[1]).strip().upper()[:100]


def fetch_event_source(event: dict[str, Any], source: str) -> tuple[list[dict[str, Any]], str, str]:
    """Fetch a single event's raw_3830 or final_sponsor data.

    Returns (rows, url_used, status_message).
    """
    if source == "raw_3830":
        url = event.get("source_3830_url") or ""
        if not url:
            return [], "", "No 3830 URL configured for this event yet"
        body = polite_get(url)
        if event["id"] == "2026-9adx":
            heading = " ".join(html_lib.unescape(re.sub("<[^>]+>", " ", body)).split())
            if "9A DX Contest 2026 Dec 19 Claimed Scores" not in heading:
                raise ValueError("3830 returned a different contest or edition")
        rows = parse_3830_raw_html(body, event["id"], source_url=url)
        if not rows:
            raise ValueError("No 3830 scores parsed; retaining previous scores")
        return rows, url, f"Parsed {len(rows)} 3830 raw scores"

    if source == "final_sponsor":
        url = event.get("source_sponsor_url") or ""
        if not url:
            return [], "", "No sponsor final-results URL configured for this event yet"
        body = polite_get(url)
        rows = parse_sponsor_results(body, event["id"], source_url=url)
        return rows, url, f"Parsed {len(rows)} sponsor final scores"

    raise ValueError(f"Unsupported source: {source}")
