"""Resolve edition-specific score pages. Never import a default leaderboard."""
from __future__ import annotations

import csv
import html
import io
import re
from datetime import date
from urllib.parse import urljoin, urlsplit

if __package__:
    from . import fetchers as http
else:
    import fetchers as http

ROOT = "https://www.3830scores.com/"
NAMES = {"9adx": "9A DX Contest", "iaru-hf": "IARU HF World Championship"}
for family, name in (("arrl", "ARRL DX Contest"), ("aa", "All Asian DX Contest"),
                     ("cqww", "CQ Worldwide DX Contest"), ("wpx", "CQWW WPX Contest"),
                     ("wae", "WAE DX Contest")):
    for mode in ("cw", "ssb"):
        NAMES[family + "-" + mode] = name + ", " + mode.upper()


def plain(body):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", body)).split())


def links(body, base, path):
    for href, label in re.findall(r"""<a\b[^>]*?href=["']([^"']+)["'][^>]*>(.*?)</a>""", body, re.I | re.S):
        url = urljoin(base, html.unescape(href))
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.netloc == urlsplit(base).netloc and re.fullmatch(path, parts.path, re.I):
            yield url, plain(label)


def discover(event):
    year, key = event["id"].split("-", 1)
    name = NAMES[key]
    for url, label in links(http.polite_get(ROOT), ROOT, r"/currecscores\.php"):
        if label == name:
            yield url
    catalog = http.polite_get(ROOT + "contests.php")
    for url, label in links(catalog, ROOT, r"/listeditions\.php"):
        if label == name:
            for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", http.polite_get(url), re.I | re.S):
                if plain(row).startswith(year + " "):
                    for target, title in links(row, ROOT, r"/editionscores\.php"):
                        if title == "Scores":
                            yield target


def claims(event):
    key = event["id"][5:]
    day = date.fromisoformat(event["date"])
    heading = f"{NAMES[key]} {day.year} {day:%b} {day.day} Claimed Scores"
    initial = event.get("source_3830_url")
    seen = set()
    for candidates in ([initial], discover(event)):
        for url in candidates:
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                body = http.polite_get(url)
            except OSError:
                if url != initial:
                    raise
                continue
            if heading not in re.sub(r"\b0([1-9])\b", r"\1", plain(body)):
                continue
            rows = http.parse_3830_raw_html(body, event["id"], url)
            if not rows:
                raise ValueError("No 3830 scores parsed; retaining previous scores")
            return rows, url, f"Parsed {len(rows)} 3830 raw scores"
    return [], "", "Waiting for matching 3830 contest, date and mode"


def sponsor_url(event):
    year, key = event["id"].split("-", 1)
    base = event["source_sponsor_url"]
    mode = key.split("-")[-1].upper()
    page = http.polite_get(base)
    if key == "9adx":
        return next((url for url, _ in links(page, base, rf"/9A_DX_results_{year}\.php")), None)
    if key.startswith(("wpx-", "cqww-")):
        label = "CQ WPX" if key.startswith("wpx") else "CQ WW"
        if f"{label} {mode} - {year}" in plain(page):
            return urljoin(base, f"/exportscoretable.php?page=&yr={year}&order=score&size=5000&mode={mode}")
    elif key.startswith(("arrl-", "iaru-")):
        filename = key.replace("arrl-", "arrl-dx-") + "-" + year + ".tsv"
        if filename not in page:
            # The default page only links the latest year's download.
            eid = re.search(r'id="eid" name="eid" value="(\d+)"', page)
            iid = re.search(rf'<option[^>]*value="?(\d+)"?>{year}</option>', page)
            if not eid or not iid:
                return None
            page = http.polite_get(urljoin(base, f"/scores.php?eid={eid[1]}&iid={iid[1]}"))
        return next((url for url, title in links(page, base, r"/dbdownloads\.php") if title == filename), None)
    elif key.startswith("aa-"):
        suffix = "cw" if mode == "CW" else "ph"
        for url, _ in links(page, base, rf".*/{year}/AA{year}-index\.html"):
            index = http.polite_get(url)
            specific = next((u for u, _ in links(index, url, rf".*/(?:AA{year}{suffix}-entire|{suffix}/entire)\.html")), None)
            if specific:
                return specific
            if mode == "CW":
                return next((u for u, _ in links(index, url, rf".*/{year}/entire\.html")), None)
    elif key.startswith("wae-") and re.search(rf'<option[^>]*value="{year}">{year}</option>', page):
        return base + "&year=" + year
    return None


def score(call, category, raw, qsos, mults, ops="", qth="", youth=False):
    call = call.strip().upper().replace("Ø", "0")
    cat, multi, assisted, power = http.classify_category(category)
    operators = http.callsigns(ops)
    operator = " ".join(operators) if operators and (multi or len(operators) == 1) else call
    qa, sub = http.station_area(call, qth)
    return dict(callsign=call, operator_call=operator, category=cat, power=power,
                is_multi_op=multi, is_assisted=assisted, raw_score=http.parse_int(raw),
                qsos=http.parse_int(qsos), mults=http.parse_int(mults), qa=qa, sub_area=sub,
                youth_flag=youth, explicit_location=bool(qth))


def tsv_scores(body, year, key):
    reader = csv.reader(io.StringIO(body), delimiter="\t")
    header = next(reader, [])
    if key.startswith(("arrl-", "iaru-")):
        expected = key.replace("arrl-", "arrl-dx-").upper()
        for fields in reader:
            if not fields:
                continue
            row = dict(zip(header, fields))
            if row["year"] != year or row["cabrillo_id"] != expected:
                raise ValueError("Wrong ARRL edition")
            cat = row["cat"].replace("SOU", "SO(A) ").replace("MSHP", "MS HP").replace("MSLP", "MS LP")
            yield score(row["call"], cat.replace("SOLP", "SO LP"), row["score"], row["qso"],
                        row["mult"], row["ops"], row["section"])
    else:
        wpx = key.startswith("wpx-")
        # WPX exports currently omit the callsign heading and swap the geographic headings.
        if wpx and header[:2] == ["ContestDate", "Continent"]:
            header = ["Callsign", "ContestDate", "Mode", "Continent", "Country"] + header[4:]
        for fields in reader:
            if not fields or (len(fields) == 1 and fields[0].startswith(("File created by ", "Copyright "))):
                continue
            row = dict(zip(header, fields))
            if row["ContestDate"] != year or row["Mode"] != key.split("-")[1].upper():
                raise ValueError("Wrong CQ edition")
            mults = row["Mult"] if wpx else http.parse_int(row["MultZ"]) + http.parse_int(row["MultC"])
            yield score(row["Callsign"], row["Category"], row["Score"], row["QSO"], mults,
                        row["Operators"], youth="Y" in row.get("OverlayCat", ""))


def html_scores(body, year, key):
    if key == "9adx":
        if f"Official results of the 9A DX Contest {year}" not in plain(body):
            raise ValueError("Waiting for official 9A results")
        sections = re.split(r'<h4 class="dx-cat">(.*?)</h4>', body, flags=re.S)
        youth = set()
        entries = []
        for heading, section in zip(sections[1::2], sections[2::2]):
            category = plain(heading)
            if category == "SWL":
                continue
            for table in http.extract_tables(section):
                for cells in table[1:]:
                    if len(cells) != 5:
                        continue
                    _, call, qsos, mults, total = cells
                    if "younger" in category.lower():
                        youth.add(call)
                    elif re.match(r"[AB]\d+", category):
                        entries.append(score(call, category.split("–")[-1], total, qsos, mults))
        for row in entries:
            row["youth_flag"] = row["callsign"] in youth
            yield row
    elif key.startswith("wae-"):
        if (f'(WAEDC) {key[4:].upper()}' not in plain(body) or
                f'<option selected="selected" value="{year}">{year}</option>' not in body):
            raise ValueError("Wrong WAE edition")
        for category, table in re.findall(r"<h3>([^<]+)</h3>\s*(<table.*?</table>)", body, re.S):
            if category not in {"Single-OP low", "Single-OP high", "Multi-OP"}:
                continue
            # European stations have an extra DOK column.
            header, *entries = http.extract_tables(table)[0]
            for cells in entries:
                fields = dict(zip(header, cells))
                yield score(fields["Callsign"], category, fields["Result"], fields["QSOs"], fields["Multi"])
    else:
        suffix = "cw" if key == "aa-cw" else "ph"
        if f"aa{year}{suffix}-entire" not in body.lower():
            raise ValueError("Wrong JARL edition")
        if 'class="entire-results-table"' in body:
            for cat, table in re.findall(r'<h4>([A-Z0-9]+) [^<]*</h4>\s*(<table class="entire-results-table".*?</table>)', body, re.S):
                for cells in http.extract_tables(table)[0][1:]:
                    _, _, call, qsos, _, mults, total = cells
                    # Guest operators and portable call-area notes follow the station call.
                    operator = re.search(r"\(([^)]+)\)", call)
                    yield score(call.split()[0], cat.replace("LP24", "LP 24"), total, qsos, mults,
                                operator[1] if operator else "")
            return
        for table in http.extract_tables(body):
            for cells in table:
                if len(cells) == 11:  # Through 2024: no power class, so everyone counts as high power.
                    yield score(cells[5], cells[4] if cells[4][:2] in ("MS", "MM") else "SO HP",
                                cells[10], cells[7], cells[9])
                elif len(cells) == 13:
                    cat = cells[6]
                    group = cat[:2] if cat.startswith(("MS", "MM")) else "SO"
                    category = group + (" LP" if cat.removesuffix("24").endswith("L") else " HP")
                    yield score(cells[7], category, cells[12], cells[9], cells[11])


def fetch_event_source(event, source):
    if source == "raw_3830":
        return claims(event)
    if source == "raw_sponsor":
        if __package__:
            from .raw import fetch_raw
        else:
            from raw import fetch_raw
        return fetch_raw(event)
    if source != "final_sponsor":
        raise ValueError("Unsupported source")
    url = sponsor_url(event)
    if not url:
        return [], "", "Waiting for sponsor results for this edition"
    year, key = event["id"].split("-", 1)
    parser = html_scores if key.startswith(("9adx", "wae-", "aa-")) else tsv_scores
    rows = {}
    for row in parser(http.polite_get(url), year, key):
        call = row["callsign"]
        if not re.fullmatch(r"[A-Z0-9/]{3,16}", call) or not row["raw_score"]:
            continue
        row.update(source="final_sponsor", event_id=event["id"], source_url=url)
        rows[call] = row
    if not rows:
        raise ValueError("No final scores parsed; retaining previous scores")
    return list(rows.values()), url, f"Parsed {len(rows)} sponsor final scores"
