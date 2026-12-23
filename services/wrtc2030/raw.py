"""Provisional sponsor scores. Never interpret an unverified default edition as current."""
import json
import re
from urllib.parse import urljoin

if __package__:
    from .sources import http, links, plain, score
else:
    from sources import http, links, plain, score


def nine(body, year):
    if f"9A DX Contest {year} Raw Scores" not in plain(body):
        raise ValueError("Wrong 9A raw edition")
    section = body.split('id="g-all"', 1)[1].split('<div class="grp"', 1)[0]
    groups = re.split(r'<h4 class="dx-cat"[^>]*>(.*?)</h4>', section, flags=re.S)
    entries, youth = {}, set()
    for heading, table in zip(groups[1::2], groups[2::2]):
        for attrs, cells in re.findall(r'<tr ([^>]*data-score="\d+"[^>]*)>(.*?)</tr>', table, re.S):
            fields = [plain(value) for value in re.findall(r'<td[^>]*>(.*?)</td>', cells, re.S)]
            call = fields[1]
            qsos, _, mults, total = fields[-4:]
            call = call.removesuffix(" YOUTH")
            if "YOUTH" in heading.upper():
                youth.add(call)
                continue
            row = score(call, plain(heading), total, qsos, mults)
            area = re.search(r'WRTC 2030: ([A-Z]+) #(\d+)\s*([^"]*)', attrs)
            if area:
                sub = area[3].upper()
                sub = {"NORTH/WEST": "NW", "SOUTH/EAST": "SE"}.get(sub, sub)
                if sub.startswith("VE"):
                    sub = "EAST" if sub.startswith("VE1") else "WEST"
                row.update(qa=area[1]+area[2], sub_area=sub, explicit_location=True)
            entries[call] = row
    count = re.search(r'([\d.]+) logs received: .*?and ([\d.]+) check logs', plain(body))
    if count and len(entries) != http.parse_int(count[1]) - http.parse_int(count[2]):
        raise ValueError("Incomplete 9A raw table")
    for call, row in entries.items():
        row["youth_flag"] = call in youth
        yield row


def asian(body, year, mode):
    label = "CW" if mode == "cw" else "Phone"
    if f"ALL ASIAN DX CONTEST({label}) - {year}" not in body or "Raw scores" not in body:
        return
    for line in body.splitlines():
        fields = line.split()
        if len(fields) == 6 and fields[2].isdigit() and fields[1].startswith(("SO", "MS", "MM")):
            call, cat, qsos, _, mults, total = fields
            yield score(call, cat.replace("LP24", "LP 24"), total, qsos, mults)


def cq(body):
    data = json.loads(body)
    if data["status"] != 200:
        raise ValueError("CQ raw export unavailable")
    for item in data["data"]:
        cat = item["category"].upper()
        short = cat.split()[0]
        if re.fullmatch("[AS][HLQ]", short):
            cat = ("SOA " if short[0] == "A" else "SO ") + dict(H="HP", L="LP", Q="QRP")[short[1]] + cat[2:]
        else:
            cat = {"MSH": "MS HP", "MSL": "MS LP", "MD": "MM Distributed"}.get(cat, cat)
        yield score(item["callsign"], cat, item["rawscore"], 0, 0, item.get("operators") or "")


def arrl(page, url, title):
    # The landing page shows only top tens. Follow each full category and its pagination.
    seen = set()
    for caption in re.findall(r"<caption>(.*?)</caption>", page, re.S):
        target = next(u for u, _ in links(caption, url, r"/rawscores\.php") if "?q=" in u)
        while target:
            if target in seen or len(seen) >= 160:
                raise ValueError("Invalid ARRL pagination")
            seen.add(target)
            body = http.polite_get(target)
            if title not in plain(body):
                raise ValueError("Wrong ARRL raw edition")
            tables = [t for t in http.extract_tables(body) if t and t[0][:3] == ["Rank", "Category", "Call Sign"]]
            if not tables:
                raise ValueError("Missing ARRL raw table")
            for fields in tables[0][1:]:
                item = dict(zip(tables[0][0], fields))
                cat = item["Category"].replace("SOU", "SO(A) ").replace("SOLP", "SO LP")
                yield score(item["Call Sign"], cat, item["Score"], 0, 0, qth=item.get("QTH", ""))
            target = next((u for u, label in links(body, url, r"/rawscores\.php") if label.startswith("Next")), None)
            pages = re.search(r"Page (\d+) of (\d+)", plain(body))
            if pages and int(pages[1]) < int(pages[2]) and not target:
                raise ValueError("Incomplete ARRL pagination")


def wae(body, year, mode):
    heading = re.search(r'<h1>(.*?)</h1>', body, re.S)
    if not heading or not re.search(rf'\(WAEDC\) {mode.upper()} {year} (?:raw|claimed|preliminary) (?:scores|results)', plain(heading[1]), re.I):
        return
    for category, table in re.findall(r"<h3>([^<]+)</h3>\s*(<table.*?</table>)", body, re.S):
        if category not in {"Single-OP low", "Single-OP high", "Multi-OP"}:
            continue
        header, *rows = http.extract_tables(table)[0]
        for fields in rows:
            item = dict(zip(header, fields))
            total = item.get("Claimed") or item.get("Score") or item["Result"]
            yield score(item["Callsign"], category, total, item.get("QSOs"), item.get("Multi"))


def fetch_raw(event):
    year, key = event["id"].split("-", 1)
    base = event["source_sponsor_url"]
    mode = key.split("-")[-1]
    waiting = [], "", "Waiting for sponsor raw scores for this edition"
    if key == "9adx":
        url = next((u for u, _ in links(http.polite_get(base), base, rf"/9A_DX_raw_scores_{year}\.php")), None)
        if not url:
            return waiting
        rows = nine(http.polite_get(url), year)
    elif key.startswith("aa-"):
        suffix = "cw" if mode == "cw" else "ph"
        url = f"https://www.jarl.com/contest/eloglist/received-aa{suffix}.htm"
        rows = asian(http.polite_get(url), year, mode)
    elif key.startswith(("cqww-", "wpx-")):
        suffix = "cw" if mode == "cw" else "ph"
        label = "CQ WW" if key.startswith("cqww") else "CQ WPX"
        url = urljoin(base, "/raw.htm?mode=" + suffix)
        page = plain(http.polite_get(url))
        if f"{year} {label} {mode.upper()} Contest" not in page or "Raw scores as calculated" not in page:
            return waiting
        rows = cq(http.polite_get(urljoin(base, f"/api/get/raw/{suffix}/category/*")))
    elif key.startswith("wae-"):
        url = urljoin(base, "user.cgi?fc=loglist&form=referat&lang=en")
        rows = wae(http.polite_get(url), year, mode)
    else:
        url = base.replace("/scores.php", "/rawscores.php")
        page = http.polite_get(url)
        title = year + " " + {"arrl-cw": "ARRL International DX CW Contest", "arrl-ssb": "ARRL International DX Phone Contest",
                              "iaru-hf": "IARU HF World Championship"}[key] + " - Raw Scores"
        if title not in plain(page):
            return waiting
        rows = arrl(page, url, title)
    unique = {}
    for row in rows:
        if re.fullmatch(r"[A-Z0-9/]{3,16}", row["callsign"]) and row["raw_score"] > 0:
            row.update(source="raw_sponsor", event_id=event["id"], source_url=url)
            unique[row["callsign"]] = row
    if not unique:
        if key.startswith(("aa-", "wae-")):
            return waiting
        raise ValueError("No sponsor raw scores parsed")
    return list(unique.values()), url, f"Parsed {len(unique)} sponsor raw scores"
