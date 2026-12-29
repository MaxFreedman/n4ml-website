"""Resolve station locations to WRTC 2030 Qualification Areas (rules v1.01, Tables 3 and 4).

Data files:
  data/cty.dat         AD1C country file (country-files.com): DXCC entity, continent, CQ zone.
  data/us_states.json  Census state outlines (via us-atlas), flattened lon/lat rings, for grid squares.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

DATA = Path(__file__).with_name("data")
UNKNOWN = ("UNKNOWN", "")


class Entity(NamedTuple):
    dxcc: str       # primary prefix of the DXCC entity
    region: str     # as dxcc, but keeps WAE/CQ-only regions such as IT9 and TA1 apart
    continent: str
    zone: int


# cty.dat marks regions that are not DXCC entities with "*".
DXCC_PARENT = {"IT9": "I", "IG9": "I", "GM/s": "GM", "JW/b": "JW", "TA1": "TA", "4U1V": "OE"}


@lru_cache(maxsize=1)
def _country_table() -> tuple[dict[str, Entity], dict[str, Entity]]:
    exact: dict[str, Entity] = {}
    prefixes: dict[str, Entity] = {}
    for record in (DATA / "cty.dat").read_text("ascii").split(";"):
        fields = record.strip().split(":")
        if len(fields) < 9:
            continue
        zone, continent, region = int(fields[1]), fields[3].strip(), fields[7].strip().lstrip("*")
        dxcc = DXCC_PARENT.get(region, region)
        for alias in "".join(fields[8].split()).split(","):
            override = re.search(r"\((\d+)\)", alias)
            other_continent = re.search(r"\{(\w\w)\}", alias)
            call = re.match(r"=?[A-Z0-9/]+", alias)
            if not call:
                continue
            entity = Entity(dxcc, region, other_continent[1] if other_continent else continent,
                            int(override[1]) if override else zone)
            if alias[0] == "=":
                exact[call[0][1:]] = entity
            else:
                prefixes[call[0]] = entity
    return exact, prefixes


def _longest_prefix(text: str) -> Entity | None:
    prefixes = _country_table()[1]
    return next((prefixes[text[:n]] for n in range(len(text), 0, -1) if text[:n] in prefixes), None)


def _operating_prefix(call: str) -> str:
    """Reduce a portable call to the part that says where it is: VP9/K1XX -> VP9, JA8RWU/1 -> JA1RWU."""
    # In front, M and R are the prefixes of England and Russia.
    parts = [p for i, p in enumerate(call.split("/"))
             if p not in {"P", "M", "A", "QRP", "R", "LH", "J"} or (i == 0 and _longest_prefix(p))]
    if len(parts) < 2:
        return parts[0] if parts else call
    if parts[-1].isdigit() and len(parts[-1]) == 1:
        return re.sub(r"\d(?=[A-Z]*$)", parts[-1], parts[0], count=1)
    first, second = parts[0], parts[1]
    return second if len(second) < len(first) and _longest_prefix(second) else first


@lru_cache(maxsize=8192)
def entity_for(call: str) -> Entity | None:
    call = call.strip().upper().replace("Ø", "0")
    if call.endswith(("/MM", "/AM")):
        return None
    exact, prefixes = _country_table()
    if re.fullmatch(r"KG4([A-Z]|[A-Z]{3})", call) and call not in exact:
        return prefixes["K"]  # Only two-letter KG4 suffixes are Guantanamo Bay.
    if call in exact:
        return exact[call]
    operating = _operating_prefix(call)
    entity = _longest_prefix(operating)
    # cty.dat leaves most of the Russian Far East on the entity's default zone. CQ splits it by region letter.
    far_east = re.match(r"[RU][A-Z]?0([A-Z])", operating)
    if entity and entity.dxcc == "UA9" and far_east:
        letter = far_east[1]
        entity = entity._replace(zone=19 if letter in "CDFIJKLQXZ" else 23 if letter == "Y" else 18)
    return entity


# --- United States -----------------------------------------------------------------------

US_STATES = {
    ("NA1", "W1"): "ME NH VT MA CT RI",
    ("NA1", "W2"): "NY NJ",
    ("NA1", "W3"): "PA DE MD DC",
    ("NA2", ""): "KY VA TN NC",
    ("NA3", ""): "AL GA SC FL",
    ("NA4", ""): "TX NM OK AR LA MS",
    ("NA5", ""): "CA",
    ("NA6", "NORTH"): "WA OR ID MT WY",
    ("NA6", "SOUTH"): "NV UT AZ",
    ("NA7", ""): "MI OH WV",
    ("NA8", ""): "WI IL IN",
    ("NA9", ""): "ND SD MN NE IA CO KS MO",
    ("NA10", "ALASKA"): "AK",
    ("NA11", ""): "PR VI",
    ("OC1", ""): "HI GU",
}
STATE_AREA = {state: area for area, states in US_STATES.items() for state in states.split()}

# ARRL sections that are not themselves state codes.
US_SECTIONS = {
    section: state for state, sections in {
        "MA": "EMA WMA", "NY": "ENY NLI NNY WNY NYC", "NJ": "NNJ SNJ", "PA": "EPA WPA", "MD": "MDC",
        "FL": "NFL SFL WCF", "TX": "NTX STX WTX", "CA": "EB LAX ORG SB SCV SDG SF SJV SV",
        "WA": "EWA WWA", "HI": "PAC", "VI": "USVI",
    }.items() for section in sections.split()
}

US_NAMES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
    "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC",
    "WASHINGTON DC": "DC", "WASHINGTON D C": "DC", "FLORIDA": "FL", "GEORGIA": "GA", "GUAM": "GU",
    "HAWAII": "HI", "HAWAI I": "HI", "IDAHO": "ID", "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA",
    "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
    "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS", "MISSOURI": "MO",
    "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV", "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ",
    "NEW MEXICO": "NM", "NEW YORK": "NY", "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH",
    "OKLAHOMA": "OK", "OREGON": "OR", "PENNSYLVANIA": "PA", "PUERTO RICO": "PR", "RHODE ISLAND": "RI",
    "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT",
    "VERMONT": "VT", "VIRGINIA": "VA", "VIRGIN ISLANDS": "VI", "WASHINGTON": "WA",
    "WASHINGTON STATE": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
    # Common long abbreviations
    "ALA": "AL", "ARIZ": "AZ", "ARK": "AR", "CALIF": "CA", "COLO": "CO", "CONN": "CT", "FLA": "FL",
    "ILL": "IL", "MASS": "MA", "MICH": "MI", "MINN": "MN", "N CAROLINA": "NC", "N DAKOTA": "ND",
    "PENN": "PA", "PENNA": "PA", "S CAROLINA": "SC", "S DAKOTA": "SD", "TENN": "TN", "TEX": "TX",
    "W VIRGINIA": "WV", "W VA": "WV", "WISC": "WI", "N Y": "NY", "N J": "NJ", "N H": "NH", "N C": "NC",
    "S C": "SC", "D C": "DC", "LONG ISLAND": "NY", "CAPE COD": "MA",
}

# Used only when no state is given. Names shared by several well-known places are left out.
US_CITIES = {
    "ATLANTA": "GA", "SAVANNAH": "GA", "MIAMI": "FL", "ORLANDO": "FL", "TAMPA": "FL", "SARASOTA": "FL",
    "TALLAHASSEE": "FL", "HUNTSVILLE": "AL", "MONTGOMERY": "AL", "CHARLOTTE": "NC", "RALEIGH": "NC",
    "GREENSBORO": "NC", "ASHEVILLE": "NC", "NASHVILLE": "TN", "MEMPHIS": "TN", "KNOXVILLE": "TN",
    "CHATTANOOGA": "TN", "LOUISVILLE": "KY", "NORFOLK": "VA", "ROANOKE": "VA", "BOSTON": "MA",
    "BALTIMORE": "MD", "PHILADELPHIA": "PA", "PITTSBURGH": "PA", "BROOKLYN": "NY", "BUFFALO": "NY",
    "DALLAS": "TX", "HOUSTON": "TX", "AUSTIN": "TX", "SAN ANTONIO": "TX", "NEW ORLEANS": "LA",
    "ALBUQUERQUE": "NM", "TULSA": "OK", "LOS ANGELES": "CA", "SAN DIEGO": "CA", "SAN FRANCISCO": "CA",
    "SACRAMENTO": "CA", "SEATTLE": "WA", "SPOKANE": "WA", "BOISE": "ID", "PHOENIX": "AZ",
    "TUCSON": "AZ", "LAS VEGAS": "NV", "SALT LAKE CITY": "UT", "DETROIT": "MI", "CLEVELAND": "OH",
    "CINCINNATI": "OH", "CHICAGO": "IL", "MILWAUKEE": "WI", "INDIANAPOLIS": "IN", "MINNEAPOLIS": "MN",
    "DENVER": "CO", "OMAHA": "NE", "ST LOUIS": "MO", "HONOLULU": "HI", "ANCHORAGE": "AK",
}

# --- Canada ------------------------------------------------------------------------------

CANADA_EAST = ("ON ONE ONN ONS GH GTA QC PQ NB NS PE PEI MAR NL NF LB NU ONTARIO QUEBEC,NEW BRUNSWICK,"
               "NOVA SCOTIA,PRINCE EDWARD ISLAND,NEWFOUNDLAND,LABRADOR,NUNAVUT")
CANADA_WEST = ("MB SK AB BC NT NWT YT YK TER,MANITOBA,SASKATCHEWAN,ALBERTA,BRITISH COLUMBIA,"
               "NORTHWEST TERRITORIES,YUKON")


def _expand(spec: str) -> list[str]:
    codes, *names = spec.split(",")
    return codes.split() + names


CANADA = {name: "EAST" for name in _expand(CANADA_EAST)} | {name: "WEST" for name in _expand(CANADA_WEST)}

# Codes that are also ordinary words only count at the end of a phrase or after punctuation.
WORD_CODES = {"IN", "OR", "ME", "OK", "HI", "ON", "PA", "MA", "LA", "DE", "CO"}
GRID = re.compile(r"\b([A-R]{2}\d{2})([A-X]{2})?(?:\d{2})?\b")


def _last_match(text: str, places: dict[str, str]) -> str | None:
    """Return the value of the right-most place mentioned, preferring the longest name at that spot."""
    phrases = [re.findall(r"[A-Z]+", part) for part in re.split(r"[,;:/()\[\]-]", text)]
    found = None
    for words in phrases:
        i = 0
        while i < len(words):
            for size in range(min(4, len(words) - i), 0, -1):
                name = " ".join(words[i:i + size])
                if name in places and not (name in WORD_CODES and i > 0 and i + size < len(words)):
                    found = places[name]
                    i += size
                    break
            else:
                i += 1
    return found


@lru_cache(maxsize=1)
def _state_outlines() -> dict[str, list[tuple[tuple[float, ...], list[float]]]]:
    outlines = json.loads((DATA / "us_states.json").read_text("ascii"))
    return {state: [((min(r[::2]), max(r[::2]), min(r[1::2]), max(r[1::2])), r) for r in rings]
            for state, rings in outlines.items()}


def _state_at(lon: float, lat: float) -> str | None:
    for state, rings in _state_outlines().items():
        inside = False
        for (west, east, south, north), ring in rings:
            if not (west <= lon <= east and south <= lat <= north):
                continue
            x1, y1 = ring[-2], ring[-1]
            for x2, y2 in zip(ring[::2], ring[1::2]):
                if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                    inside = not inside
                x1, y1 = x2, y2
        if inside:
            return state
    return None


@lru_cache(maxsize=1024)
def grid_areas(grid: str) -> frozenset[tuple[str, str]]:
    """All Qualification Areas a US Maidenhead square touches: normally one for six characters."""
    west = (ord(grid[0]) - 65) * 20 - 180 + int(grid[2]) * 2
    south = (ord(grid[1]) - 65) * 10 - 90 + int(grid[3])
    width, height, steps = 2.0, 1.0, 12
    if len(grid) >= 6:
        width, height, steps = 1 / 12, 1 / 24, 1
        west += (ord(grid[4]) - 65) * width
        south += (ord(grid[5]) - 65) * height
    states = {_state_at(west + (i + .5) * width / steps, south + (j + .5) * height / steps)
              for i in range(steps) for j in range(steps)}
    return frozenset(STATE_AREA[s] for s in states if s)


def _call_district(call: str) -> set[tuple[str, str]]:
    match = re.match(r"[A-Z]+(\d)", _operating_prefix(call))
    return {
        "1": {("NA1", "W1")}, "2": {("NA1", "W2")}, "3": {("NA1", "W3")},
        "4": {("NA2", ""), ("NA3", "")}, "5": {("NA4", "")}, "6": {("NA5", "")},
        "7": {("NA6", "NORTH"), ("NA6", "SOUTH")}, "8": {("NA7", "")}, "9": {("NA8", "")},
        "0": {("NA9", "")},
    }.get(match[1] if match else "", set())


def _single(areas: set[tuple[str, str]] | frozenset[tuple[str, str]]) -> tuple[str, str]:
    """Collapse candidates to one area, dropping the Sub-Area when only the QA is certain."""
    if len(areas) == 1:
        return next(iter(areas))
    codes = {qa for qa, _ in areas}
    return (codes.pop(), "") if len(codes) == 1 else UNKNOWN


def _us_area(call: str, entity: Entity, qth: str) -> tuple[str, str]:
    grid = GRID.search(qth)
    text = GRID.sub(" , ", qth)
    text = re.sub(r"\bZONE\s*\d+|\bU\.?\s?S\.?(?:\s?A\.?)?(?![A-Z])|\bUNITED STATES(?: OF AMERICA)?\b", " , ", text)
    text = text.replace(".", " ").replace("'", " ")
    state = _last_match(text, STATE_CODES_AND_NAMES) or _last_match(text, US_CITIES)
    if state:
        return STATE_AREA[state]
    # A home call from KH6, KP4, etc. without a reported state is taken at face value.
    district = _call_district(call) if entity.dxcc == "K" else {_zone_area(entity)}
    if grid:
        areas = grid_areas(grid[0])
        if areas:
            resolved = _single(areas)
            return resolved if resolved != UNKNOWN else _single((areas & district) or areas)
    reported = re.search(r"\bW(\d)\b", qth)
    if reported:
        return _single(_call_district("W" + reported[1]))
    return _single(district)


STATE_CODES_AND_NAMES = {code: code for code in STATE_AREA} | US_SECTIONS | US_NAMES


def _canada_area(call: str, qth: str) -> tuple[str, str]:
    side = _last_match(GRID.sub(" , ", qth).replace(".", ""), CANADA)
    if side:
        return "NA10", side
    match = re.match(r"([A-Z]+)(\d)", _operating_prefix(call))
    prefix, digit = match.groups() if match else ("", "")
    if prefix in {"VY", "CI", "CZ", "VF", "XK", "XO"}:  # Yukon, PEI, Nunavut
        return "NA10", "WEST" if digit == "1" else "EAST"
    if prefix in {"VO", "CH"}:
        return "NA10", "EAST"
    return "NA10", "WEST" if digit in "45678" and digit else "EAST"


# --- Everywhere else ---------------------------------------------------------------------

EUROPE = {region: area for area, regions in {
    ("EU1", "NORTH"): "JW JW/b JX LA OH OH0 OJ0 OY SM TF",
    ("EU1", "SOUTH"): "ES LY YL",
    ("EU2", ""): "3A C3 F LX ON PA",
    ("EU3", ""): "DL OE OK OZ HB HB0 4U1I 4U1V",
    ("EU4", ""): "CT CU EA EA6 ZB",
    ("EU5", ""): "1A 9H HV I IS IT9 T7 TK",
    # Table 3 omits European Turkey; the rules place unlisted regions geographically.
    ("EU6", ""): "4O 9A E7 LZ S5 SV SV/a SV5 SV9 TA1 YO YU Z3 Z6 ZA",
    ("EU7", ""): "EU UA UA2 R1FJ",
    ("EU8", ""): "EI G GD GI GJ GM GM/s GU GW",
    ("EU9", ""): "ER HA OM SP UR",
}.items() for region in regions.split()}

NORTH_AMERICA = {
    "4U1U": ("NA1", "W2"), "VP9": ("NA11", ""), "KL": ("NA10", "ALASKA"),
    "FP": ("NA10", "EAST"), "CY0": ("NA10", "EAST"), "CY9": ("NA10", "EAST"), "OX": ("NA10", "EAST"),
}

ZONES = {zone: area for area, zones in {
    ("NA11", ""): (6, 7, 8), ("SA2", "NORTH"): (9, 10), ("SA1", ""): (11,), ("SA2", "SOUTH"): (12, 13),
    ("AS1", ""): (16, 17, 18, 23), ("AS2", ""): (20, 21), ("AS3", ""): (22, 24, 26), ("AS4", ""): (19, 25),
    ("OC1", ""): (27, 28, 31), ("OC2", ""): (29, 30, 32),
    ("AF1", "NW"): (33, 34, 35), ("AF1", "SE"): (36, 37, 38, 39),
}.items() for zone in zones}


def _zone_area(entity: Entity) -> tuple[str, str]:
    listed = EUROPE.get(entity.region) or NORTH_AMERICA.get(entity.region)
    if listed:
        return listed
    if entity.dxcc in {"BY", "9M2", "9V"}:
        return "AS3", ""
    return ZONES.get(entity.zone, UNKNOWN)


US_ENTITY = re.compile(r"K([GHLP].*)?$")


def station_area(call: str, qth: str = "") -> tuple[str, str]:
    """Return (QA, Sub-Area) for a station, trusting its reported US or Canadian location first."""
    entity = entity_for(call)
    if entity is None:
        return UNKNOWN
    qth = " ".join(qth.upper().split())
    if US_ENTITY.fullmatch(entity.dxcc):
        return _us_area(call, entity, qth)
    if entity.dxcc == "VE":
        return _canada_area(call, qth)
    return _zone_area(entity)


class Official2026(NamedTuple):
    home_qa: str    # expressed in 2030 Qualification Areas
    area_2026: str
    rank: int
    points: int
    entries: int


@lru_cache(maxsize=1)
def official_2026() -> dict[str, Official2026]:
    """Final WRTC 2026 qualification standings published at wrtc2026.org."""
    renumbered = {"NA11": "NA10", "NA12": "NA11"}
    moved = {"EI": "EU8", "ER": "EU9"}
    standings = {}
    for line in (DATA / "wrtc2026.tsv").read_text("ascii").splitlines():
        call, area, rank, points, entries = line.split("\t")
        entity = entity_for(call)
        home = moved.get(entity.dxcc if entity else "") or renumbered.get(area, area)
        standings[call] = Official2026(home, area, int(rank), int(points), int(entries))
    return standings


def known_us_area(call: str) -> tuple[str, str]:
    """Place a US station that reported nothing usable by its WRTC 2026 area."""
    record = official_2026().get(call)
    entity = entity_for(call)
    if record and entity and entity.dxcc == "K" and re.fullmatch(r"NA[1-9]", record.home_qa):
        return record.home_qa, ""
    return UNKNOWN


def needs_reported_location(call: str) -> bool:
    entity = entity_for(call)
    return bool(entity and (entity.dxcc == "VE" or US_ENTITY.fullmatch(entity.dxcc)))


def in_primary_region(region: str | None, call: str, qa: str, sub_area: str) -> bool:
    """Whether an entry gets the 900-point value of an intercontinental contest (Table 1)."""
    entity = entity_for(call)
    if region == "W/VE":
        if qa == "NA10":  # The organizers' Example 10 gives Alaska the W/VE value too.
            return sub_area == "ALASKA" or not (entity and entity.region in NORTH_AMERICA)
        return re.fullmatch(r"NA[1-9]", qa) is not None and not (entity and entity.region == "4U1U")
    if region == "EU":
        return qa.startswith("EU")
    if region == "AS":
        return qa.startswith("AS") or (qa == "OC1" and entity is not None and entity.continent == "AS")
    return False
