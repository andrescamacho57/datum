"""places.py: the sites of a company, beside the companies the name search finds (leg N2).

    note ──▶ search.search_pool() ──▶ with_sites() ──▶ the shortlist, each company with its sites
    note ──▶ search.address_search() ┐
         └─▶ sites_at()              ┴──▶ the page of one address

A company has one principal address on Sunbiz, which for a chain is a head office. Where its
stores are is in two other public records, the state's food store permits and the counties'
business property tax roll. The mart company_places holds one row per record. This module
reads those rows and does four things with them:

  1. puts the rows of one site together (merge): a store has a permit AND a tax account
  2. works out which site is nearest to the city or ZIP code that was typed (nearest_first)
  3. moves a company up the list when a site by the typed name supports it (with_sites)
  4. lists the businesses at a typed address, the typed unit first (sites_at)

What it never does. A site never raises a company's match level (rule S4): the level is a
claim about the company's own record. A site has a company only when its record's link is
CONFIRMED, and a record without one never borrows it from the record beside it. Nothing here
says a site is open: a record says it was on file. Distances are straight lines between
public positions, good enough to put two stores in order and shown to nobody.

It changes nothing in search.py. It takes the ordered list that module made and moves only
the companies a site supports, so every rule of that order holds for the rest.
"""

import re                                                  # takes a typed street and a store's name apart
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace          # small records, and copies of them with one field changed
from datetime import datetime, timezone
from functools import lru_cache                            # a chain's records repeat their streets, and each is taken apart once
from math import cos, hypot, radians                       # the distance between two positions
from typing import TYPE_CHECKING, Protocol

from datum import wording
from datum.name_lookup import core_key, town_key
from datum.search import (
    COMPANY_COLUMNS, ORDINAL, SHORTLIST_SIZE, TYPING_SLIP, Candidate, Company, TradeName, city_key, city_matches, company_from_row,
    holds_every_word_for_order, jaro_winkler_similarity, long_form, name_holds_every_word, name_key, place_for_order, rank, same_city, street_parts, trade_place_agreement, typed_words, zip_code_matches,
)

if TYPE_CHECKING:
    from datum.last_step import Reordered               # that module reads this one, so it is named here for the type alone

NEAR_MILES = 25                                            # a site this close to the middle of the typed ZIP code counts as being there: about the reach of one job
MOST_SITES = 5000                                          # how many records one question may bring back. The largest chains have about 1,600 permits and as many tax accounts
MOST_ADDED = 50                                            # how many companies the names of sites may add to the list
CHAIN_SITES = 3                                            # from this many sites by the typed name on, one company can be the chain behind it (chain_first)
MILES_IN_A_DEGREE = 69.0                                   # of latitude. A degree of longitude is shorter, by the cosine of the latitude


@dataclass(frozen=True)
class Place:
    """One row of company_places: what one permit or one tax account says about one site."""

    place_id: str
    source: str                             # 'fdacs' (a food store permit) or 'tax_roll' (a business property tax account)
    place_name: str                         # the business's name as that record has it
    name_key: str                           # its words for comparing: no store number, no legal ending, no apostrophe
    street: str                             # without its unit
    unit: str | None
    house_number: str | None
    city: str | None
    zip5: str | None
    zip_from: str | None                    # 'record', or which other official record of the same address gave the ZIP code (ruling R35)
    latitude: float | None
    longitude: float | None
    document_number: str | None             # the company, on a CONFIRMED link only
    source_url: str
    citation: str
    fetched_at: datetime
    fetched_at_is_approximate: bool
    near_zip5: str | None = None            # without a ZIP code: that of the nearest house number on its street (ruling R36). It measures a distance, and no page shows it

    def __post_init__(self) -> None:        # refuse a place that breaks rule 3 of CLAUDE.md, as search.Company does
        if "://" not in (self.source_url or ""):
            raise ValueError(f"{self.place_id}: a place needs a full source address, got {self.source_url!r}")
        offset = self.fetched_at.utcoffset() if isinstance(self.fetched_at, datetime) else None
        if offset is None or offset.total_seconds() != 0:
            raise ValueError(f"{self.place_id}: fetched_at must be a time-zone-aware UTC datetime")


PLACE_COLUMNS = tuple(Place.__dataclass_fields__)          # the columns are asked for in the order the fields are declared


@dataclass(frozen=True)
class TaxRecord:
    """What one business property tax account says about the kind of business at its address (descriptions.py)."""

    place_id: str
    place_name: str
    street: str
    city: str | None
    county: str
    industry_code: str                      # the county's code for the kind of business (NAICS, the standard list of kinds)
    document_number: str | None             # the company, on a CONFIRMED link only
    source_url: str
    citation: str
    fetched_at: datetime
    fetched_at_is_approximate: bool


TAX_RECORD_COLUMNS = tuple(TaxRecord.__dataclass_fields__)


@dataclass(frozen=True)
class Site:
    """One site, with every record that lists it. The first record is the one whose name and address a page shows."""

    records: tuple[Place, ...]              # a permit before a tax account: a permit has the name on the sign and a position
    miles: float | None = None              # from the middle of the typed ZIP code or city, for the order only. None when either position is unknown
    has_position: bool = False              # True when `miles` is from a position on record, and False when it is from the middle of the site's ZIP code. Only the first can make a site the nearest
    near: bool = False                      # in the typed ZIP code or city, or near the typed ZIP code (Typed.step)
    here: bool = False                      # at the typed house number and street, in whatever town: a mistyped ZIP code must not hide it
    on_road: bool = False                   # on the typed road, when no house number was typed with it, and in or near the typed place when there is one: every town has a MAIN ST

    def first(self, name: str) -> str:
        """The first of the records that has this field, or ""."""
        return next((getattr(record, name) for record in self.records if getattr(record, name)), "")

    @property
    def document_number(self) -> str:
        return self.first("document_number")


@dataclass(frozen=True)
class Found:
    """What the name search found once the sites are read."""

    pool: list[Candidate]                                  # the companies in the order they are shown
    sites: dict[str, tuple[Site, ...]] = field(default_factory=dict)   # for each company that can be on the shortlist, ALL its sites, whatever name they go by, in the order of nearest_first()
    all_named: bool = True                                 # False when more sites have the typed name than were read. No page may then count them
    all_read: bool = True                                  # False when the database holds more sites of these companies than were read. No page may then count them or call one the nearest
    by_site_alone: frozenset[str] = frozenset()            # the companies that only the name of a site brought in
    without_a_company: tuple[Site, ...] = ()               # sites by the typed name whose record names no company Datum could settle
    by_name: dict[str, tuple[Site, ...]] = field(default_factory=dict)   # for EVERY company in the list, its sites by the typed name (what_fits)
    unlisted: dict[str, tuple[Site, ...]] = field(default_factory=dict)  # the sites of the companies too far down for the shortlist, read only when a place was typed. Only a doubt comes of them (Fit.reach)
    measured_from: str = ""                                # what "nearest" is nearest to: the typed ZIP code, or the typed city when nothing is on record in that ZIP code. "" for neither
    namesake: str = ""                                     # the document number of the company that namesake_of_a_location() names (decision d67)


class PlacesBackend(Protocol):
    """Anything that can answer the questions about sites. The first three give at most MOST_SITES records, the ones in the typed ZIP code or city before the others."""

    def named(self, words: list[str], city: str, zip_code: str) -> list[Place]: ...                    # the places whose name holds every one of these words
    def of_companies(self, document_numbers: list[str], city: str, zip_code: str) -> list[Place]: ...
    def at_house_number(self, house_number: str, words: list[str]) -> list[Place]: ...                 # those whose street has at least one of these words. More may come back: sites_at() decides
    def companies(self, document_numbers: list[str]) -> list[Company]: ...
    def middles(self, zip_codes: list[str], city: str) -> dict[str, tuple[float, float]]: ...          # the middle of each ZIP code, and of the city under ""
    def tells_kinds(self) -> bool: ...                                                                 # whether the stores table holds the kinds of business. A database loaded before Dec 2026 does not
    def tax_records(self, document_number: str, house_number: str, zip_code: str) -> list[TaxRecord]: ...   # the company's own, and those without a company at this house number and ZIP code
    def tax_records_named(self, name_keys: list[str]) -> list[TaxRecord]: ...                          # those with one of these very names


# --- Names ---------------------------------------------------------------------------------------

STORE_NUMBER = re.compile(r"(?:(#| STORE| STR| NO[.]| UNIT) *#? *[A-Z]{0,3}-?[0-9].*| [0-9]{2,6})$")   # macros/place_matching.sql, sign_words(): what the mart takes off a name


@dataclass(frozen=True)
class Sign:
    """A typed business name, taken apart as the mart takes the name of a site apart."""

    words: tuple[str, ...]                  # no legal ending, no AND and no store number. An apostrophe closes up: MACY'S and MACYS are one
    number: str = ""                        # the number at its end: 1245 in "Publix #1245", 21 in "Forever 21"
    is_store_number: bool = False           # True when a # or a word such as STORE says so. A number alone can belong to the name

    @classmethod
    def read(cls, name: str) -> "Sign":
        name = re.sub("['\u2019]", "", name).upper()
        found = STORE_NUMBER.search(name)
        rest = name[:found.start()] if found else name
        if not found or name_key(rest) in ("", "STORE", "STR", "NO", "UNIT", "LOCATION"):   # a name that is only a number is kept whole
            return cls(tuple(typed_words(name_key(name))))
        return cls(tuple(typed_words(name_key(rest))), next(word for word in name_key(found.group()).split() if re.search("[0-9]", word)), bool(found.group(1)))

    def fit(self, place: Place) -> int:
        """0 when the place's name holds every word and the number, 1 when it is another store by that name, and 2 when it is another name.

        STUDIO ONE is not a store of STUDIO 54, because nothing says that 54 is a store's number.
        """
        if not self.words or not set(self.words) <= set(place.name_key.split()):
            return 2
        if not self.number or self.number in name_key(place.place_name).split():
            return 0
        return 1 if self.is_store_number else 2

    def for_order(self) -> "Sign":
        """The name without a STORE or STORES at its end. The mart takes "STORE #5406" off a sign, so for "Dollar Tree Store" the one sign that keeps the word would pass every nearer one."""
        return replace(self, words=self.words[:-1]) if self.words[1:] and self.words[-1] in ("STORE", "STORES") else self


# --- Streets -------------------------------------------------------------------------------------

# The same lists as street_types() and street_directions() in macros/place_matching.sql, which the mart compares addresses with.
STREET_KINDS = {spelling: spellings[0] for spellings in (
    ("ST", "STREET"), ("AVE", "AVENUE", "AV"), ("RD", "ROAD"), ("BLVD", "BV", "BL", "BOULEVARD"), ("DR", "DRIVE"), ("LN", "LANE"), ("CT", "COURT"),
    ("WAY", "WY"), ("CIR", "CIRCLE"), ("HWY", "HIGHWAY"), ("PKWY", "PARKWAY"), ("PL", "PLACE"), ("TER", "TERRACE"), ("TRL", "TRAIL"),
    ("PLZ", "PLAZA"), ("SQ", "SQUARE"), ("EXPY", "EXPRESSWAY"),
) for spelling in spellings}
DIRECTIONS = {spelling: short for short, spelled_out in (
    ("N", "NORTH"), ("S", "SOUTH"), ("E", "EAST"), ("W", "WEST"), ("NE", "NORTHEAST"), ("NW", "NORTHWEST"), ("SE", "SOUTHEAST"), ("SW", "SOUTHWEST"),
) for spelling in (short, spelled_out)}

HIGHWAYS = (                                               # a highway's many names, each read as one word
    (re.compile(r"\b(?:(?:STATE ROAD|STATE RD|STATE HWY|STATE HIGHWAY|ST RD|S R|SR|US HWY|US HIGHWAY|HWY|HIGHWAY|FL) )+A1A\b"), "A1A"),
    (re.compile(r"\b(?:STATE ROAD|STATE RD|STATE HWY|STATE HIGHWAY|STATE ROUTE|STATE RTE|ST RD|S R|SR|FL) (?=[0-9]+[A-Z]?\b)"), "SR"),
    (re.compile(r"\b(?:COUNTY ROAD|COUNTY RD|COUNTY HWY|C R|CR) (?=[0-9]+[A-Z]?\b)"), "CR"),
    (re.compile(r"\b(?:US HIGHWAY|US HWY|U S HIGHWAY|U S HWY|HIGHWAY US|HWY US|U S|US) (?=[0-9]+\b)"), "US"),
    (re.compile(r"\b(?:HWY|HIGHWAY|ROUTE|RTE) (?=[0-9]+[A-Z]?\b)"), "HWY"),   # a highway of any kind
)
HIGHWAY = re.compile("(SR|CR|US|HWY)([0-9]+[A-Z]?)")
WHOLE_NAME = re.compile(f"BROADWAY|A1A|{HIGHWAY.pattern}")   # a street that needs no kind behind its name


def same_word(one: str, other: str) -> bool:
    """HWY17 is SR17, CR17 or US17, because it does not say which."""
    if one == other:
        return True
    first, second = HIGHWAY.fullmatch(one), HIGHWAY.fullmatch(other)
    return bool(first and second) and first.group(2) == second.group(2) and "HWY" in (first.group(1), second.group(1))


@dataclass(frozen=True)
class Reading:
    """One way to read a street line: its name in order, its kind and its direction."""

    name: tuple[str, ...]
    kind: str = ""                          # ST, AVE, RD ... or ""
    direction: str = ""                     # N, SW ... or ""

    @classmethod
    def of(cls, words: list[str]) -> "Reading":
        """The last kind of street goes, and a direction before the name or after it, as in the mart's street_key(). One inside the name stays: PARK PLACE BLVD is not PARK BLVD, and NORTH ST keeps its name."""
        kind = direction = ""
        if len(words) > 1 and words[-1] in DIRECTIONS:
            *words, direction = words
        if len(words) > 1 and words[-1] in STREET_KINDS:
            *words, kind = words
        if len(words) > 1 and words[0] in DIRECTIONS:
            direction, *words = words
        return cls(tuple(words), kind, direction)

    def fits(self, other: "Reading") -> bool:
        """False when both have a direction, or both a kind of street, and they differ: 1000 NW 7TH AVE and 1000 SW 7TH ST. A part that one of them leaves out says nothing."""
        return all(not one or not two or one == two for one, two in ((self.kind, other.kind), (self.direction, other.direction)))

    def agrees(self, other: "Reading") -> bool:
        """Word by word, or letter by letter: RACETRACK is RACE TRACK. Digits are never run together, because 1 17 is not 11 7."""
        one, two = "".join(self.name), "".join(other.name)
        return self.agrees_by_words(other) or one == two and one.isalpha() and self.fits(other)

    def agrees_by_words(self, other: "Reading") -> bool:
        return len(self.name) == len(other.name) and all(map(same_word, self.name, other.name)) and self.fits(other)


@dataclass(frozen=True)
class Road:
    """A street line taken apart for comparing. SAINT is ST in it, STREET too, and 7TH is 7."""

    number: str = ""                        # the house number, or ""
    whole: Reading = Reading(())            # the whole line as one street, which is what a record's line is
    others: tuple[Reading, ...] = ()        # a typed line can go on with the plaza's name, so it is also read up to each kind of street in it, and up to each highway
    said: frozenset[str] = frozenset()      # every word of the line

    def is_on(self, typed: "Road") -> bool:
        """The looser rule S5, for a line that is not typed exactly: the house number, and every word of the record's name was typed."""
        return bool(self.number) and self.number == typed.number and all(any(same_word(word, said) for said in typed.said) for word in self.whole.name)

    def fits(self, typed: "Road") -> bool:
        """False when the typed line has a direction, or a kind of street, and not the one of this record."""
        return all(not word or word in typed.said or not typed.said & set(listed) for word, listed in ((self.whole.kind, STREET_KINDS), (self.whole.direction, DIRECTIONS)))


def road(street: str) -> Road:
    """A street line without its unit (split_unit), taken apart. A line that begins with a numbered street, such as 1ST AVENUE N, has no house number, and one with a number alone is no road."""
    line = name_key(street)
    for pattern, name in HIGHWAYS:
        line = pattern.sub(name, line)
    number, *rest = line.split() or [""]
    if not number[:1].isdigit() or ORDINAL.fullmatch(number) or not rest:
        return Road()
    words = ["ST" if word == "SAINT" else STREET_KINDS.get(word) or DIRECTIONS.get(word) or (word[:-2] if ORDINAL.fullmatch(word) else word) for word in rest]
    ends = [at + 2 if words[at + 1:at + 2] and words[at + 1] in DIRECTIONS else at + 1 for at, word in enumerate(words)
            if at and word in STREET_KINDS or WHOLE_NAME.fullmatch(word) and not set(words[at + 1:at + 2]) & set(STREET_KINDS)]
    return Road(number, Reading.of(words), tuple(Reading.of(words[:end]) for end in ends if end < len(words)), frozenset(words))


@lru_cache(maxsize=50_000)
def road_on_record(street: str) -> Road:
    """road() for the street of a record, kept. Never for a typed one, because nothing that was typed stays in the app's memory."""
    return road(street)


def at_typed_address(streets: Iterable[str], typed: Road) -> set[str]:
    """Which of these lines of records are the typed address: the house number, and the longest way to read the typed line that any of them agrees with. So 10 Park Place Blvd is 10 PARK PL only when no record has the whole of it."""
    lines = {street for street in streets if typed.number and road_on_record(street).number == typed.number}
    for reading in (typed.whole, *reversed(typed.others)):
        if found := {street for street in lines if road_on_record(street).whole.agrees(reading)}:
            return {street for street in found if road_on_record(street).whole.agrees_by_words(reading)} or found      # LAKEVIEW DR before LAKE VIEW DR, when both have the number
    return set()


UNIT_IN_THE_NUMBER = re.compile(r"^\s*([0-9]+)-([0-9A-Z]{1,4})\s")                      # 6001-24 ARGYLE is house 6001, unit 24
UNIT = re.compile(r"(?:[ ,]+(?:STE|SUITE|UNIT|BLDG|BUILDING|APT|APARTMENT|RM|ROOM)(?:[ .#:]+|(?=[0-9]))|[ ,]*#\s*)((?=[A-Z-]*[0-9])[A-Z0-9-]{1,8}|[A-Z]{1,2})\b.*$"
                  r"|[ ,]+(?:BAY|LOT|SPACE|SP|STORE)[ .#:]*([0-9][A-Z0-9-]{0,7})\b.*$")   # these five are street names too (N BAY ST), so they need a number behind them
BARE_UNIT = re.compile(r"(?<= )(?:" + "|".join(word for word in STREET_KINDS if word not in ("HWY", "HIGHWAY")) + r")(?: (?:N|S|E|W|NE|NW|SE|SW))?,? +([A-Z]?[0-9]{1,4}[A-Z]?)$")   # 11112 SAN JOSE BLVD 8


def split_unit(street: str) -> tuple[str, str]:
    """(the street line without its unit, the unit or ""): "11112 San Jose Blvd #8" gives 8, as the mart's street_without_unit() and unit_of_street() do for a record."""
    line = street.upper().rstrip(" .,")
    if found := UNIT_IN_THE_NUMBER.search(line):
        return f"{found.group(1)} {line[found.end():]}", found.group(2)
    if found := UNIT.search(line):
        return line[:found.start()], found.group(1) or found.group(2)
    if (found := BARE_UNIT.search(line)) and not re.search(r"\b(?:STATE|COUNTY|CO|ST) (?:RD|ROAD)\b", line):   # 9 STATE RD 13 has no unit
        return line[:found.start(1)].rstrip(" ,"), found.group(1)
    return line, ""


def unit_key(unit: str | None) -> str:
    """A unit for comparing: A-1 is A1, and 08 is 8."""
    return re.sub("[^A-Z0-9]", "", (unit or "").upper()).lstrip("0")


# --- Sites and distances -------------------------------------------------------------------------

def same_town(one: Place, other: Place) -> bool:
    """Whether two records stand in one town: their ZIP codes agree, or their towns do, or neither can be compared (same_town() in the macros)."""
    zips, towns = {one.zip5, other.zip5}, {city_key(one.city or ""), city_key(other.city or "")}
    if None not in zips and len(zips) == 1 or "" not in towns and len(towns) == 1:
        return True
    return None in zips and "" in towns


def alike(one: Place, other: Place) -> bool:
    """True when the shorter name is the whole beginning of the longer one: QUILL FERN and QUILL FERN BOOKS. JACKSONVILLE BAGELS and JACKSONVILLE NAILS are two shops."""
    short, long = sorted((one.name_key.split(), other.name_key.split()), key=len)
    return long[:len(short)] == short or "".join(long) == "".join(short)


def same_site(one: Place, other: Place) -> bool:
    """True when two records are of one site. merge() asks it only of two records with the same company, or with none, at one house number and road.

    Never when they name two units, two towns or two sides of a street, and never two
    records of one source under two names: PUBLIX and PUBLIX LIQUORS in one plaza are two
    stores. Without a company the names have to be alike.
    """
    if one.unit and other.unit and unit_key(one.unit) != unit_key(other.unit):
        return False
    if one.source == other.source and one.place_name != other.place_name:
        return False
    return road_on_record(one.street).whole.fits(road_on_record(other.street).whole) and same_town(one, other) and (bool(one.document_number) or alike(one, other))


def merge(places: list[Place]) -> list[Site]:
    """The records of each site put together. The order they arrive in changes nothing.

    A record with no company is never put with one that has a company: its own link was
    AMBIGUOUS or found nobody, and standing beside the other would settle it by a guess.
    A name of fewer than four letters is only ever put with the same name, because it
    begins too many others.
    """
    at: dict[tuple, list[list[Place]]] = {}                # each road, company and start of a name, with the sites found there so far. An address can hold hundreds of records, so only these few are compared
    for place in sorted(places, key=lambda place: (not place.unit, place.source, place.place_id)):
        where = road_on_record(place.street)
        name = "" if place.document_number else place.name_key.replace(" ", "")[:4]
        sites = at.setdefault((where.number, where.whole.name or place.street, place.document_number, name), [])
        home = next((records for records in sites if all(same_site(place, record) for record in records)), None)
        if home is None:
            sites.append([place])
        else:
            home.append(place)
    return [Site(tuple(sorted(records, key=lambda record: (record.source, record.place_id)))) for sites in at.values() for records in sites]


def miles_between(one: tuple[float, float] | None, other: tuple[float, float] | None) -> float | None:
    """A straight line on a flat map, which inside Florida is within one mile in a hundred. None when either position is unknown."""
    if one is None or other is None:
        return None
    up, across = one[0] - other[0], (one[1] - other[1]) * cos(radians((one[0] + other[0]) / 2))
    return MILES_IN_A_DEGREE * hypot(up, across)


@dataclass(frozen=True)
class Typed:
    """The place a note named, and the middles that distances are measured with."""

    city: str = ""
    zip_code: str = ""
    street: str = ""
    middles: dict[str, tuple[float, float]] = field(default_factory=dict)

    @property
    def is_given(self) -> bool:
        return bool(self.zip_code or self.city.strip())

    @property
    def measured_from(self) -> str:
        """The typed place that distances are measured from, in the words that were typed: the ZIP code, or the city when no ZIP code was typed or nothing is on record in it. "" when neither has a middle."""
        if self.zip_code and self.zip_code in self.middles:
            return self.zip_code
        return self.city.strip() if "" in self.middles else ""

    def miles(self, place: Place) -> float | None:
        """How far a record's site is. A record with no position of its own is put in the middle of its ZIP code, one without a ZIP code in the middle of its street neighbor's (ruling R36), and one with none of these is nowhere.

        Beside a typed ZIP code, one with none of these stands in the middle of the typed
        city when that is its town. With the city alone it stays nowhere, because it would
        be no mile from the middle, before stores that have a position.
        """
        from_the_zip, own = self.middles.get(self.zip_code) if self.zip_code else None, self.position(place)
        if own is None and from_the_zip and city_key(self.city) == city_key(place.city or ""):
            own = self.middles.get("")
        return miles_between(from_the_zip or self.middles.get(""), own)

    def position(self, place: Place) -> tuple[float, float] | None:
        return (place.latitude, place.longitude) if place.latitude is not None and place.longitude is not None else self.middles.get(place.zip5 or place.near_zip5)

    def in_the_city(self, place: Place) -> bool:
        """True when a record's town is the typed city, or begins with it and is not far from it: PONTE VEDRA BEACH for Ponte Vedra, and not OAKLAND PARK for Oakland, 187 miles away."""
        if not self.city.strip() or not city_matches(self.city, place.city):
            return False
        miles = miles_between(self.middles.get(""), self.position(place))
        return city_key(self.city) == city_key(place.city or "") or miles is None or miles <= NEAR_MILES

    def holds(self, site: Site) -> bool:
        """True when a record puts the site in the typed ZIP code or in the typed city."""
        return any(self.zip_code and record.zip5 == self.zip_code or self.in_the_city(record) for record in site.records)

    def step(self, site: Site) -> int:
        """Where a site puts its company in step (2) of rule S2: 0 in the typed ZIP code, 1 near it or in the typed city, 2 anywhere else (search.place_for_order)."""
        if self.zip_code:
            if any(record.zip5 == self.zip_code for record in site.records):
                return 0
            return 1 if site.miles is not None and site.miles <= NEAR_MILES else 2
        return 1 if self.holds(site) else 2

    def has_on_its_road(self, company: Company) -> bool:
        """True when a principal address is on a road that was typed without a house number, and in the typed place or within NEAR_MILES of it: every town has a MAIN ST."""
        if not on_the_road(principal_lines(company), self.street):
            return False
        zip5 = (company.principal_zip or "")[:5]
        if not self.is_given or (zip5 == self.zip_code if self.zip_code else same_city(self.city, company.principal_city)):
            return True
        if not zip5:                                       # "" is the key of the typed city, and an address with no ZIP code is nowhere
            return False
        miles = miles_between(self.middles.get(self.zip_code) or self.middles.get(""), self.middles.get(zip5))
        return miles is not None and miles <= NEAR_MILES

    def names_the_town(self, site: Site) -> bool:
        """True when a town on record is the typed city or begins with it, however far. It decides which companies and businesses a page shows, as search.city_matches does for a head office, and in_the_city() decides which of one company's sites comes first."""
        return bool(self.city.strip()) and any(city_matches(self.city, record.city) for record in site.records)

    def step_of_company(self, site: Site) -> int:
        """step() for the order of the companies. With the city alone, a town that begins with it counts at any distance, as it does for the head office of the company beside it."""
        return 1 if not self.zip_code and self.names_the_town(site) else self.step(site)


def place_typed(backend: PlacesBackend, places: list[Place], city: str, zip_code: str, street: str = "") -> Typed:
    """The typed place, with the middle of every ZIP code these records need."""
    if not (zip_code or city.strip()):
        return Typed(street=street)
    zip_codes = sorted({place.zip5 or place.near_zip5 for place in places if (place.zip5 or place.near_zip5) and place.latitude is None} | ({zip_code} if zip_code else set()))
    # Asked apart, because a search needs the middle of its one city several times, each time beside other ZIP codes, and web/ahead.py asks no question twice.
    middles = (backend.middles(zip_codes, "") if zip_codes else {}) | (backend.middles([], city) if city.strip() else {})
    return Typed(city, zip_code, street, middles)


def streets_as_typed(places: list[Place], typed: Typed, typed_road: Road) -> set[str]:
    """at_typed_address() of the records in the typed ZIP code or city and within NEAR_MILES, and of all only when none of those agrees. So 10 BEACH BLVD PLAZA in Miami does not hide 10 BEACH BLVD in Jacksonville, for a note about a plaza there."""
    def in_reach(place: Place) -> bool:
        miles = typed.miles(place)
        return typed.holds(Site((place,))) or miles is not None and miles <= NEAR_MILES
    return at_typed_address((place.street for place in places if in_reach(place)), typed_road) or at_typed_address((place.street for place in places), typed_road)


def nearest_first(places: list[Place], typed: Typed, sign: Sign = Sign(())) -> list[Site]:
    """The sites of these records: one at the typed address first, in the typed unit before the others there, then the ones by the typed name when a `sign` is given, then the ones on a road typed without a house number, then the ones in the typed ZIP code or city, then the nearest. With no place typed, by city and street."""
    (line, unit), sign = split_unit(typed.street), sign.for_order()
    here = streets_as_typed(places, typed, road(line))
    on_road = on_the_road({place.street for place in places}, line)

    def seen(site: Site) -> Site:                          # the site with what the typed place says about it
        placed = [record for record in site.records if record.latitude is not None and record.longitude is not None]
        by_zip = placed or [record for record in site.records if record.zip5] or site.records      # a neighbor's ZIP code (ruling R36) says nothing beside the site's own
        site = replace(site, miles=min((miles for miles in map(typed.miles, by_zip) if miles is not None), default=None), has_position=bool(placed))
        near = typed.step(site) < 2
        return replace(site, near=near, here=any(record.street in here for record in site.records), on_road=(near or not typed.is_given or site.miles is not None and site.miles <= NEAR_MILES) and any(record.street in on_road for record in site.records))

    def order(site: Site) -> tuple:
        other_unit = site.here and bool(unit_key(unit)) and all(unit_key(record.unit) != unit_key(unit) for record in site.records)
        return (not site.here, other_unit, min(map(sign.fit, site.records)), not site.on_road, typed.step(site), site.miles is None, site.miles or 0,
                not site.first("city"), site.first("city"), site.records[0].street, site.records[0].place_id)

    return sorted(map(seen, merge(places)), key=order)


# --- The name search with sites ------------------------------------------------------------------

def with_sites(backend: PlacesBackend, pool: list[Candidate], business_name: str, city: str = "", zip_code: str = "", street: str = "", add_companies: bool = True,
               reorder: Callable[[list[Candidate]], "Reordered"] | None = None) -> Found:
    """The name search's list, with each company's sites, and with the companies that a site by the typed name supports moved up.

    `pool` is what search.search_pool() returned, in its order. A site supports a company
    when its name holds every typed word. That does what a trade name's registration does in
    rules S2 and P6, for the ORDER alone:
      - the company joins the ones whose name holds every typed word;
      - when the site is in the place typed, it joins the ones whose city agrees.
    A company moved up this way stands behind the ones that were in that group already
    (behind_its_group). One company can then pass them: the one that has most of the sites by
    the typed name (chain_first). A company that is not active is never moved.

    With add_companies=False the list keeps the companies it came with: nobody joins it
    through the name of a site, and no site without a company is handed over (decision d50).

    `reorder` is the search's last step (last_step.last_step). It gets the list that is
    made here and hands back its own order, with the companies that only it found.
    """
    sign = Sign.read(business_name)
    read = backend.named(list(sign.words), city, zip_code) if sign.words else []
    named = [place for place in read if sign.fit(place) < 2]
    typed = place_typed(backend, named, city, zip_code, street)
    by_typed_name = nearest_first(named, typed, sign)
    by_company: dict[str, list[Site]] = {}
    for site in by_typed_name:
        if site.document_number:
            by_company.setdefault(site.document_number, []).append(site)

    def in_the_city(site: Site) -> bool:                       # also when the record has FT PIERCE for a typed Fort Pierce, which step_of_company() takes for another city
        return bool(city.strip()) and not zip_code and any(town_key(record.city or "") == town_key(city) for record in site.records)

    nobodys = tuple(site for site in by_typed_name if add_companies and not site.document_number and (not typed.is_given or typed.step_of_company(site) < 2 or site.here or in_the_city(site)))

    in_pool = {candidate.company.document_number for candidate in pool}
    most_sites_first = sorted(by_company, key=lambda number: (not any(typed.step_of_company(site) < 2 for site in by_company[number]), -len(by_company[number]), number))
    missing = [number for number in most_sites_first if add_companies and number not in in_pool][:MOST_ADDED]
    added = [candidate if candidate.every_word else replace(candidate, found_by_registered_name=False)   # its card may not say that its registered name was found
             for candidate in rank(backend.companies(missing), business_name, city, limit=None, zip_code=zip_code)] if missing else []

    ordered = behind_its_group(pool, added, by_company, typed)
    if len(read) < MOST_SITES:                             # with some of the sites unread, nobody can say who has most of them
        ordered = chain_first(ordered, by_company, typed, len(by_typed_name))
    by_location = {}
    if reorder:
        again = reorder(ordered)
        ordered, by_location = again.pool, again.by_location
    # A company that stands first by a location with a similar name is meant, and no chain may pass it.
    namesake = "" if ordered and ordered[0].company.document_number in by_location else namesake_of_a_location(nobodys, [candidate.company for candidate in ordered], business_name, city, street)
    if reorder:
        if place_compared(city, zip_code, street) or whole_road(street):
            ordered = fitting_first(backend, Found(ordered, {}, by_name={number: tuple(found) for number, found in by_company.items()}, measured_from=typed.measured_from, namesake=namesake), business_name, city, zip_code, street)
    shown = [candidate.company.document_number for candidate in ordered[:SHORTLIST_SIZE]]
    of_shown = backend.of_companies(shown, city, zip_code) if shown else []
    together = {place.place_id: place for place in of_shown + [place for place in named if place.document_number in shown]}
    sites: dict[str, tuple[Site, ...]] = {}
    for site in nearest_first(list(together.values()), place_typed(backend, of_shown, city, zip_code, street), sign):
        sites[site.document_number] = sites.get(site.document_number, ()) + (site,)
    for number, place_id in by_location.items():           # found by the name of a location that is only similar: it stands first on the card, and the card says so
        if number not in by_company and (found := [site for site in sites.get(number, ()) if any(record.place_id == place_id for record in site.records)]):
            by_company[number] = found
            sites[number] = (*found, *(site for site in sites[number] if site not in found))
    unlisted: dict[str, tuple[Site, ...]] = {}
    if typed.is_given and (rest := [candidate.company.document_number for candidate in ordered[SHORTLIST_SIZE:] if candidate.company.status_code == "A"]):
        of_rest = backend.of_companies(rest, city, zip_code)
        for site in nearest_first(of_rest, place_typed(backend, of_rest, city, zip_code, street), sign):
            unlisted[site.document_number] = unlisted.get(site.document_number, ()) + (site,)
    return Found(ordered, sites, len(read) < MOST_SITES, len(of_shown) < MOST_SITES, frozenset(candidate.company.document_number for candidate in added),
                 nobodys,
                 {number: tuple(found) for number, found in by_company.items()}, unlisted, typed.measured_from, namesake)


# --- What fits what was typed (decision d42) -----------------------------------------------------

AT_THE_ADDRESS, IN_THE_PLACE, NEAR_THE_PLACE, UNDER_ANOTHER_NAME, ELSEWHERE = range(5)


@dataclass(frozen=True)
class Fit:
    """What of a typed name and place one company's records agree with. It gives a card its label, decides its group in the list (label_group) and whether a page shows one company alone."""

    name: bool                              # a name of the company holds every typed word: its registered name, the trade name the search found, or the name of a site. A name that is one
                                            # slip away is only similar, because MARTINEZ is as near to MARTIN as POOLS is to POOLZ, and no score tells the two apart
    place: int                              # how close it comes to the typed place: one of the five above. ELSEWHERE too when no place was typed. UNDER_ANOTHER_NAME when only the name of
                                            # one of its sites fits, and what the company has in the typed place is on record under another name: QUILL PIZZA in Miami, and here a nail bar or the legal name
    reach: int                              # how close the company comes by any site it has, whatever its name. Only a doubt: it keeps another company from standing alone, and never helps its own
    site: Site | None = None                # the site that decided the place, or the name when only a site has it. A report shows its record (CLAUDE.md rule 3). None when the company's own records decided both
    own_name: bool = False                  # True when the name that fits is the company's own, registered with the state, and not only on the record of a site
    by_registration: str = ""               # what a trade name's registration says of its place, when that place is the one that decided. A report cites the registration for the same reason
    registered_with: str = ""               # the same place in the few words a card has room for: "with a mailing address in ZIP code 32259"
    registered_name: bool = False           # True when the company's registered name fits, and not only its trade name
    at_street: bool = False                 # True when the principal address is at the typed house number and street, and that decided the place
    place_record: Place | None = None       # the record of `site` that decided the place. None when `site` is here for its name alone
    name_record: Place | None = None        # for a company that has the typed name on no record of its own: the record of a site whose name holds it. When none does, the one by that name that brought the company in

    @property
    def both(self) -> bool:
        return self.name and self.agrees is True

    @property
    def agrees(self) -> bool | None:
        """Whether the place agrees, as a label says it. None when it does at a site that has another name."""
        return None if self.place == UNDER_ANOTHER_NAME else self.place < UNDER_ANOTHER_NAME


def what_fits(found: Found, business_name: str, city: str = "", zip_code: str = "", street: str = "") -> dict[str, Fit]:
    """The Fit of every company the name search found, and of every company that has the typed name on a site, by document number.

    It is worked out apart from with_sites(), so that it still answers when the table of
    sites cannot be read: then the principal addresses and the trade names decide.
    """
    typed, typed_road = Typed(city, zip_code, street), road(split_unit(street)[0])
    in_city = NEAR_THE_PLACE if zip_code else IN_THE_PLACE     # the ZIP code is the more exact of the two
    from_the_zip = found.measured_from == zip_code             # with nothing on record in the typed ZIP code, distances run from the city, and "near" then says nothing about the ZIP code

    in_typed_city = lru_cache(None)(lambda town: same_city(city, town))     # for this one call, so nothing that was typed stays in the app's memory. A chain has hundreds of stores in one town

    without_apostrophes = typed_words(name_key(re.sub("['\u2019]", "", business_name)))
    closed_up = set(without_apostrophes)                       # as the mart writes a site's name: OREILLY for O'REILLY
    twice = {word: without_apostrophes.count(word) for word in closed_up if without_apostrophes.count(word) > 1}    # a typed "L & L" is not L C G

    def holds_it(name: str) -> bool:
        words = name_key(re.sub("['\u2019]", "", name)).split()
        return all(words.count(word) >= times for word, times in twice.items()) and (name_holds_every_word(business_name, name) or bool(closed_up) and closed_up <= set(words))

    def record_holds_it(record: Place) -> bool:
        return holds_it(record.place_name) or bool(closed_up) and not twice and closed_up <= set(record.name_key.split())

    def site_holds_it(site: Site) -> bool:
        return any(map(record_holds_it, site.records))

    def at_the_street(agrees: bool, zips: Iterable[str | None], near: bool = False) -> int:
        """The step of a record at the typed house number and street. The same line stands in many towns, so the town has to agree. A ZIP code alone names no town, and people get it wrong by a
        neighbor's, so one with the same first three digits, which is the post office's area, or a site near it will do. Beside a city that differs it is only near."""
        near = near or bool(zip_code) and any((one or "")[:3] == zip_code[:3] for one in zips)
        return AT_THE_ADDRESS if agrees or not typed.is_given or near and not city.strip() else NEAR_THE_PLACE if near else ELSEWHERE

    def holds(site: Site) -> bool:
        return typed.holds(site) or any(in_typed_city(record.city) for record in site.records)

    def of_site(site: Site) -> int:
        if any(zip_code and record.zip5 == zip_code for record in site.records):
            step = IN_THE_PLACE
        else:
            step = in_city if holds(site) else NEAR_THE_PLACE if site.near and from_the_zip else ELSEWHERE
        return min(step, at_the_street(holds(site), (record.zip5 for record in site.records), step < ELSEWHERE)) if site.here else step

    def deciding(site: Site, by_street: bool = False) -> Place:
        """The one record of a site that puts it in the typed place, or at the typed street address: a sentence about the place cites it, and a site's records can disagree. For a site that is only near, the one its distance is measured from."""
        def order(record: Place) -> tuple:                  # the first that is lowest
            return (by_street and not at_typed_address([record.street], typed_road), not zip_code or record.zip5 != zip_code, not holds(Site((record,))), record.latitude is None, not record.zip5)
        return min(site.records, key=order)

    def registered_place(trade: TradeName) -> tuple[int, str, str]:
        """How close the place on a trade name's registration comes, the sentence that says so, and the same place in a few words. search.rank() asks this only for a name that fits, because there it moves a company up. Here the name is judged apart."""
        if zip_code_matches(zip_code, trade.mailing_zip):
            return IN_THE_PLACE, wording.MATCHED_BY_ZIP.format(trade_name=trade.trade_name, zip_code=trade.mailing_zip), wording.MAILS_TO_ZIP.format(zip_code=trade.mailing_zip)
        if agrees := trade_place_agreement(city, trade) or (long_form(city) and long_form(city) == long_form(trade.mailing_city) and "city"):
            if agrees == "county":
                return in_city, wording.MATCHED_BY_COUNTY.format(trade_name=trade.trade_name, county=trade.registration_county), wording.NAMES_COUNTY.format(county=wording.place_title_case(trade.registration_county))
            return in_city, wording.MATCHED_BY_CITY.format(trade_name=trade.trade_name, city=trade.mailing_city), wording.MAILS_TO_CITY.format(city=wording.place_title_case(trade.mailing_city))
        return ELSEWHERE, "", ""

    def fit(candidate: Candidate) -> Fit:
        company, number = candidate.company, candidate.company.document_number
        in_the_city = in_typed_city(company.principal_city)
        by_own_name = holds_it(company.entity_name)
        named = by_own_name or candidate.trade_name is not None and holds_it(candidate.trade_name.trade_name)
        by_name = tuple(site for site in found.by_name.get(number, ()) + found.sites.get(number, ()) if site_holds_it(site))
        on_street = ELSEWHERE
        if at_typed_address([split_unit(company.principal_address_1 or "")[0]], typed_road):
            on_street = at_the_street(zip_code_matches(zip_code, company.principal_zip) or in_the_city, [company.principal_zip])
        steps = [on_street]
        if candidate.zip_match:
            steps.append(IN_THE_PLACE)
        if in_the_city:
            steps.append(in_city)
        own, (registered, sentence, words) = min(steps), registered_place(candidate.trade_name) if candidate.trade_name else (ELSEWHERE, "", "")
        sites = by_name + found.sites.get(number, ())
        # A company known here only by the name of a site gets the place of sites with that name. What its other sites say is a doubt, and a doubt is shown as one.
        ones = by_name if by_name and not named else sites
        closest, another = min(ones, key=of_site, default=None), min(sites + found.unlisted.get(number, ()), key=of_site, default=None)
        by_that_name = [record for site in ((closest,) if by_name else found.by_name.get(number, ())) for record in site.records]
        name_record = None if named or not by_that_name else next(filter(record_holds_it, by_that_name), by_that_name[0])
        place = min(own, registered, of_site(closest) if closest else ELSEWHERE)
        reach = min(place, of_site(another) if another else ELSEWHERE)
        if place == ELSEWHERE > reach:
            return Fit(True, UNDER_ANOTHER_NAME, reach, another, named, registered_name=by_own_name, place_record=deciding(another), name_record=name_record)
        if closest and of_site(closest) < min(own, registered):
            return Fit(named or bool(by_name), place, reach, closest, named, registered_name=by_own_name, place_record=deciding(closest, closest.here), name_record=name_record)
        by_trade = registered < own
        return Fit(named or bool(by_name), place, reach, closest if by_name and not named else None, named, sentence if by_trade else "", words if by_trade else "", by_own_name,
                   at_street=not by_trade and on_street == own < ELSEWHERE, name_record=name_record)

    fits = {candidate.company.document_number: fit(candidate) for candidate in found.pool}
    # A common word such as SALON stands on the stores of hundreds of companies, and MOST_ADDED of them join the list. The others fit all the same, so only_fit() has to know of them.
    cut_off = {number: min(by_name, key=of_site) for number, by_name in found.by_name.items() if number not in fits}
    return fits | {number: Fit(True, of_site(site), of_site(site), site) for number, site in cut_off.items()}


# What people type for a city that is a county or a region: Florida's counties (pipeline/seeds/florida_counties.csv) with the older DADE, and the parts of the state.
# Those that are a well-known city or town too are left out: LEE, MADISON, OKEECHOBEE, PALM BEACH, SARASOTA and SEMINOLE.
AREAS = frozenset(name_key(name) for name in """
    Alachua, Baker, Bay, Bradford, Brevard, Broward, Calhoun, Charlotte, Citrus, Clay, Collier, Columbia, Miami-Dade, Dade, DeSoto, De Soto, Dixie, Duval, Escambia,
    Flagler, Franklin, Gadsden, Gilchrist, Glades, Gulf, Hamilton, Hardee, Hendry, Hernando, Highlands, Hillsborough, Holmes, Indian River, Jackson, Jefferson,
    Lafayette, Lake, Leon, Levy, Liberty, Manatee, Marion, Martin, Monroe, Nassau, Okaloosa, Orange, Osceola, Pasco, Pinellas, Polk, Putnam, St. Johns, Saint Johns,
    St. Lucie, Saint Lucie, Santa Rosa, Sumter, Suwannee, Taylor, Union, Volusia, Wakulla, Walton, Washington,
    Florida, FL, North Florida, South Florida, Central Florida, Northeast Florida, Northwest Florida, Southeast Florida, Southwest Florida, East Florida, West Florida,
    Panhandle, Florida Panhandle, Tampa Bay, Florida Keys, First Coast, Space Coast, Treasure Coast, Gold Coast, Emerald Coast, Nature Coast, Forgotten Coast, Suncoast
""".split(","))

LEADS_TO_IT = frozenset({"ON", "OFF", "AT", "NEAR", "BY", "ALONG", "IN", "OF"})     # "publix ON race track road": no part of the name
LEADS_TO_A_ROAD = re.compile(r"^(?:(?:OFF|ON|AT|NEAR|BY|ALONG) (?:OF )?)+", re.IGNORECASE)   # "off Race Track Rd"


def named_road(street: str) -> tuple[Reading, ...]:
    """The ways to read a typed line that has no house number and names a road: SAN JOSE BLVD. () for any other line. A plaza or a square is more often a shopping center than a road."""
    line = road(split_unit("1 " + LEADS_TO_A_ROAD.sub("", street.strip()))[0])
    return tuple(reading for reading in (line.whole, *line.others) if reading.kind not in ("", "PLZ", "SQ") or any(map(WHOLE_NAME.fullmatch, reading.name)))


def whole_road(street: str) -> Reading | None:
    """A typed line that is a road from its first word to its last, without a house number, or None. MAIN STREET is one, and in MAIN STREET GRILL a word is left over."""
    if road(split_unit(street)[0]).number:
        return None
    whole = road(split_unit("1 " + LEADS_TO_A_ROAD.sub("", street.strip()))[0]).whole
    return whole if whole.kind not in ("", "PLZ", "SQ") or whole.name and WHOLE_NAME.fullmatch(whole.name[-1]) else None


def on_the_road(streets: Iterable[str], street: str) -> set[str]:
    """Which of these lines of records are on a road typed without a house number, with the whole of its name: A1A BEACH BLVD is not A1A, and PARK PLACE BLVD is not PARK PL. on_typed_street() also takes the shorter ways to read a line."""
    typed = whole_road(street)
    return {line for line in streets if typed and road_on_record(line).whole.agrees(typed)}


def on_typed_street(streets: Iterable[str], street: str) -> set[str]:
    """Which of these lines of records are on the typed street: at_typed_address() for a line with a house number, and the road's name alone for one without."""
    if (typed := road(split_unit(street)[0])).number:
        return at_typed_address(streets, typed)
    return {line for line in streets if any(road_on_record(line).whole.agrees(reading) for reading in named_road(street))}


def place_compared(city: str, zip_code: str, street: str) -> bool:
    """Whether a label says anything about the place: a city, a ZIP code or a street with its house number was typed."""
    return bool(city or zip_code or street_parts(street)[0])


def label_group(label: tuple[bool, bool | str | None], candidate: Candidate, business_name: str) -> int:
    """Which group of the list a company stands in, by the label its card shows (decision d53): 0 for "Name and place match", 1 for "Name and city match" and "Name and area match", and 2 for every other label.

    A company that is not active stands in the first two only with its own full name: a closed
    shop may not pass the open ones, and somebody who types the full name of a closed company
    means it.
    """
    company = candidate.company
    if company.status_code != "A" and core_key(company.entity_name) != core_key(business_name):
        return 2
    return {(True, True): 0, (True, "city"): 1, (True, "area"): 1}.get(label, 2)


def principal_lines(company: Company) -> list[str]:
    """The lines of a principal address, each without its unit. The street can be on the second, below a suite or a building."""
    return [split_unit(line)[0] for line in (company.principal_address_1, company.principal_address_2) if line]


def has_typed_street(found: Found, candidate: Candidate, city: str, zip_code: str, street: str) -> bool | None:
    """True when a record of this company is on the typed street, and in or near the typed place. None when the note gave no street that can be compared.

    Every location Datum read for the company counts, whatever name it goes by, because one on
    the typed street explains the address. The same line in another town does not.
    """
    company, number = candidate.company, candidate.company.document_number
    if not (road(split_unit(street)[0]).number or named_road(street)):
        return None
    known = [(line, company.principal_city, company.principal_zip, False) for line in principal_lines(company)]
    for site in found.sites.get(number, ()) + found.by_name.get(number, ()) + found.unlisted.get(number, ()):
        near = site.near and found.measured_from == zip_code or any(same_city(city, record.city) for record in site.records)   # as what_fits() counts a location
        known += [(record.street, record.city, record.zip5, near) for record in site.records]
    here = on_typed_street([line for line, *_ in known], street)
    return any(line in here and (near or not (city.strip() or zip_code) or same_city(city, town) or bool(zip_code) and (zip5 or "")[:3] == zip_code[:3]) for line, town, zip5, near in known)


def on_second_line(fit: Fit, candidate: Candidate, city: str, zip_code: str, street: str) -> Fit:
    """The same Fit, or one that is at the typed house number and street when only the second line of the principal address says so.

    The search doesn't read that line, so it brings no company to the page (d47). It keeps the
    label and the reasons from saying that no record is there, and the page puts its companies
    in order by that label (label_group).
    """
    second = candidate.company.principal_address_2
    on_it = bool(second and road(split_unit(street)[0]).number and on_typed_street([split_unit(second)[0]], street))
    if fit.agrees is not False or not on_it or not has_typed_street(Found([candidate]), candidate, city, zip_code, street):
        return fit
    return replace(fit, place=AT_THE_ADDRESS, reach=AT_THE_ADDRESS, at_street=True)


def another_on_second_line(alone: str, listed: list[Candidate], found: Found, city: str, zip_code: str, street: str) -> bool:
    """Whether the second address line of another active company is on the typed street, and no record of the lone one is. Then no company stands alone (d47)."""
    lone = next((candidate for candidate in listed if candidate.company.document_number == alone), None)
    if lone is None or has_typed_street(found, lone, city, zip_code, street):
        return False
    return any(candidate is not lone and candidate.company.status_code == "A" and candidate.company.principal_address_2
               and has_typed_street(Found([]), replace(candidate, company=replace(candidate.company, principal_address_1=None)), city, zip_code, street) for candidate in listed)


def place_that_fits(found: Found, candidate: Candidate, fit: Fit, city: str = "", zip_code: str = "", street: str = "") -> bool | str:
    """How a card's label says that the place agrees: True, False, "apart" for a location under another name, or, when no record is at the typed street, "city" or "area".

    "city" stands when a record names the typed city. "area" is the rest: the ZIP code, the
    county, or a location within NEAR_MILES. It words the label and moves nobody (d47).
    """
    if fit.agrees is not True:
        return "apart" if fit.agrees is None else False
    if has_typed_street(found, candidate, city, zip_code, street) is not False:
        return True
    number = candidate.company.document_number
    towns = [candidate.company.principal_city, candidate.trade_name and candidate.trade_name.mailing_city]
    towns += [record.city for site in found.sites.get(number, ()) + found.by_name.get(number, ()) for record in site.records]
    return "city" if any(same_city(city, town) for town in towns if town) else "area"


def zip_on_no_record(found: Found, candidate: Candidate, zip_code: str) -> bool:
    """True when a ZIP code was typed, every one on record for this company is another, and none of its locations is near the typed one.

    A company with no ZIP code on record gives nothing to compare, so the answer is False.
    """
    number, trade = candidate.company.document_number, candidate.trade_name
    sites = found.sites.get(number, ()) + found.by_name.get(number, ()) + found.unlisted.get(number, ())
    on_record = {(code or "")[:5] for code in (candidate.company.principal_zip, trade and trade.mailing_zip, *(record.zip5 for site in sites for record in site.records))} - {""}
    return bool(zip_code and on_record) and zip_code not in on_record and not (found.measured_from == zip_code and any(site.near for site in sites))


def names_an_area(place: str) -> bool:
    """True when what was typed as a city is a county or a region, which no city on record can be compared with."""
    words = name_key(place).removeprefix("THE ")
    return "COUNTY" in words.split() or words in AREAS


def only_fit(pool: list[Candidate], fits: dict[str, Fit]) -> str:
    """The document number of the one active company that fits both the typed name and the typed place, and comes closer to that place than any other. "" when there is none.

    The whole pool is asked and not only the five a page lists, so that a tie with a company
    further down counts too. The one that wins has to be on the list, because the search put
    the others in front of it for a reason: of 7 winners from further down, measured on Dec 24,
    2026, none was right. A company that comes closer by a site under another name stops it too,
    because the records then don't say which of the two is meant. One that comes just as close
    that way stops only a company that is itself known by a site's name alone. Without that
    line, the sushi counter in a supermarket would hide the supermarket. A closed company whose
    registered name is exactly the typed one, and whose place agrees too, stops it as well,
    unless the winner has that very name: folding that company away could hide the one thing a
    contractor needs to know. The pool is what one search brings back and not the whole
    register, so a page asks stands_alone() too.
    """
    active = [candidate for candidate in pool if candidate.company.status_code == "A" and fits[candidate.company.document_number].name]
    closest = min(active, key=lambda candidate: fits[candidate.company.document_number].place, default=None)
    if closest is None or not fits[closest.company.document_number].both or closest not in pool[:SHORTLIST_SIZE]:
        return ""
    winner, in_pool = fits[closest.company.document_number], {candidate.company.document_number for candidate in pool}
    others = [fits[other.company.document_number] for other in active if other is not closest] + [fit for number, fit in fits.items() if number not in in_pool]   # no status is read for the last ones, so each is a doubt
    if any(fit.place <= winner.place or fit.reach < winner.place or fit.reach == winner.place and not winner.own_name for fit in others):
        return ""
    closed_namesake = any(candidate.exact_name and candidate.company.status_code != "A" and fits[candidate.company.document_number].both for candidate in pool)
    return "" if closed_namesake and not closest.exact_name else closest.company.document_number


def stands_alone(number: str, found: Found, fits: dict[str, Fit], everyone: list[tuple[Company, TradeName | None]] | None, middles: Callable[[list[str], str], dict[str, tuple[float, float]]],
                 business_name: str, city: str = "", zip_code: str = "", street: str = "") -> bool:
    """False when another active company with every typed word in its name may be the one that is meant, or when nobody can say.

    `everyone` is search.everyone_by_that_name()'s answer. Each of its names is judged by
    itself, by the same what_fits(), because the pool keeps one trade name of a company and
    another one may be the one registered in the typed place. Three more things are a doubt
    here, though no label says so:

      - the typed house number and street, in whatever town the record puts them
      - for a company that fits by its city: the same ZIP code as that company's, or a city but a
        typing slip away, because the state's file has PLAM BEACH and FT LAUDERDAL too
      - for a company that is only near the typed place: any other within the same NEAR_MILES,
        by the middle of its ZIP code (`middles`, PlacesBackend.middles). A store 16 miles
        away says less than a principal address 5 miles away
    """
    if everyone is None:
        return False
    place, typed_road = fits[number].place, road(split_unit(street)[0])
    winners_zip = next((candidate.company.principal_zip or "")[:5] for candidate in found.pool if candidate.company.document_number == number)
    others = [(company, trade) for company, trade in everyone if company.document_number != number and company.status_code == "A"]
    for company, trade in others:
        alike = rank([company], business_name, city, limit=None, trade_names=[(company, trade)] if trade else [], zip_code=zip_code)
        if what_fits(Found(alike), business_name, city, zip_code, street)[company.document_number].place <= place:
            return False
        if at_typed_address([split_unit(company.principal_address_1 or "")[0]], typed_road):
            return False
        if place == IN_THE_PLACE and not zip_code and (zip_code_matches(winners_zip, company.principal_zip) or jaro_winkler_similarity(long_form(city), long_form(company.principal_city)) >= TYPING_SLIP):
            return False
    if place != NEAR_THE_PLACE or not others:
        return True
    zip_codes = {on_record[:5] for company, trade in others for on_record in (company.principal_zip, trade.mailing_zip if trade else None) if on_record}
    known = middles(sorted(zip_codes | ({zip_code} if zip_code else set())), city)
    here = known.get(zip_code) or known.get("")
    distances = {one: miles_between(here, known.get(one)) for one in zip_codes}
    return here is not None and not any(miles <= NEAR_MILES if miles is not None else one[:3] == zip_code[:3] for one, miles in distances.items())   # a ZIP code of post office boxes has no middle, so its first three digits speak for it


def group_of(candidate: Candidate, by_company: dict[str, list[Site]], typed: Typed) -> tuple[bool, int]:
    """The first two steps of rule S2 with sites counted. The smaller sorts first, as in search.by_words_then_city."""
    sites = by_company.get(candidate.company.document_number, []) if candidate.company.status_code == "A" else []
    return (not (holds_every_word_for_order(candidate) or sites), min([place_for_order(candidate), *map(typed.step_of_company, sites)]))


def behind_its_group(pool: list[Candidate], added: list[Candidate], by_company: dict[str, list[Site]], typed: Typed) -> list[Candidate]:
    """The list with every company that sites lift moved to the end of the group it joins. Nobody else changes places with anybody.

    A company that only a site brought in and that is not active stands last: its store is
    on record, so it is shown when there is room, and it passes nobody.
    """
    lifted = [candidate for candidate in pool if group_of(candidate, by_company, typed) < group_of(candidate, {}, typed)]
    moving = {candidate.company.document_number for candidate in lifted}
    ordered = [candidate for candidate in pool if candidate.company.document_number not in moving]
    movers = lifted + [candidate for candidate in added if candidate.company.status_code == "A"]
    for candidate in sorted(movers, key=lambda candidate: -len(by_company[candidate.company.document_number])):   # the most sites first. sorted() keeps equals in order
        group = group_of(candidate, by_company, typed)
        after = max((place for place, other in enumerate(ordered, start=1) if group_of(other, by_company, typed) <= group), default=0)
        ordered.insert(after, candidate)
    return ordered + [candidate for candidate in added if candidate.company.status_code != "A"]


def chain_first(ordered: list[Candidate], by_company: dict[str, list[Site]], typed: Typed, total: int) -> list[Candidate]:
    """The one active company that has more than half of the `total` sites by the typed name, and at least CHAIN_SITES, moves to the top of its group.

    A chain's stores often belong to a company with a longer name than the brand's, while an
    old or idle company still has the brand's name to itself. Where many companies run a
    brand's stores, none has half of them, and this moves nobody. The sites whose company
    nobody could settle are in the total too, because they may be another company's.
    """
    for place, candidate in enumerate(ordered):
        sites = len(by_company.get(candidate.company.document_number, ()))
        if candidate.company.status_code == "A" and sites >= CHAIN_SITES and sites * 2 > total:
            group = group_of(candidate, by_company, typed)
            top = next(at for at, other in enumerate(ordered) if group_of(other, by_company, typed) == group)
            return ordered[:top] + [candidate] + ordered[top:place] + ordered[place + 1:]
    return ordered


# --- The businesses at a typed address -----------------------------------------------------------

@dataclass(frozen=True)
class AtAddress:
    unit: str = ""                          # the unit that was typed, or ""
    in_unit: tuple[Site, ...] = ()          # the sites on record in that unit
    others: tuple[Site, ...] = ()           # every other site at the address, in the order of their units
    left_out: tuple[Site, ...] = ()         # the sites whose company is not active, which a page counts and does not list (without_inactive)
    measured_from: str = ""                 # what a site is near to, as in Found


def words_on_record(line: str) -> list[str]:
    """The words of a typed street as any record may write them: 7 and 7TH, SR13 and 13, ST and SAINT. A kind of street or a direction only when the name has nothing else, because most streets share those."""
    typed = road(line)
    kinds_and_directions = set(STREET_KINDS) | set(DIRECTIONS)
    words = set(name_key(line).split()[1:]) | typed.said
    words |= {found.group(2) for word in words if (found := HIGHWAY.fullmatch(word))}
    words |= {f"{kind}{word}" for word in words if re.fullmatch("[0-9]+[A-Z]?", word) for kind in ("SR", "CR", "US", "HWY")}
    words |= {f"{word}{ending}" for word in words if word.isdigit() for ending in ("ST", "ND", "RD", "TH")}
    own = {reading.name for reading in (typed.whole, *typed.others)}
    if any(set(name) <= kinds_and_directions for name in own):   # 10 PLAZA DR and 20 N ST: the name itself is such a word
        return sorted(words | {spelling for listed in (STREET_KINDS, DIRECTIONS) for spelling, short in listed.items() if short in typed.said})
    return sorted(words - kinds_and_directions)


def sites_at(backend: PlacesBackend, street: str, city: str = "", zip_code: str = "", typed_unit: str = "") -> AtAddress:
    """The sites on record at a typed street address. The road is compared as address_search() compares one (rule S5).

    When a site is at exactly the typed address, only those are listed. Without one, the
    sites that fit the typed kind of street and direction, and then the others, for a note
    with a wrong word. Every site is shown with its own address. The town works the same way: the sites in the typed city or ZIP code, with
    those that share a ZIP code with them, because one record can say JACKSONVILLE and
    another SAINT JOHNS for the same block. When none is there, the sites within NEAR_MILES.
    `typed_unit` is the unit as the note gives it ("#8"), for a street that holds none itself.
    """
    line, unit = split_unit(street)
    unit = unit or split_unit(f"1 {typed_unit}")[1]      # read the way a record's is, with a number in front as a street line has
    typed_road = road(line)
    if not typed_road.number:
        return AtAddress(unit)
    places = [place for place in backend.at_house_number(typed_road.number, words_on_record(line)) if road_on_record(place.street).is_on(typed_road)]
    typed = place_typed(backend, places, city, zip_code)
    exactly = streets_as_typed(places, typed, typed_road)
    places = ([place for place in places if place.street in exactly]
              or [place for place in places if road_on_record(place.street).fits(typed_road)] or places)
    sites = nearest_first(places, typed)
    if typed.is_given:
        there = [site for site in sites if typed.holds(site) or typed.names_the_town(site)]
        zip_codes = {record.zip5 for site in there for record in site.records} - {None}
        sites = [site for site in sites if (site in there or any(record.zip5 in zip_codes for record in site.records) if there else site.miles is not None and site.miles <= NEAR_MILES)]

    def by_unit(site: Site) -> tuple:
        digits = re.sub("[^0-9]", "", site.first("unit"))
        return (not site.first("unit"), not digits, int(digits or 0), site.first("unit"), site.records[0].place_name, site.records[0].place_id)

    in_unit = tuple(site for site in sites if unit_key(unit) and any(unit_key(record.unit) == unit_key(unit) for record in site.records))
    return AtAddress(unit, in_unit, tuple(sorted((site for site in sites if site not in in_unit), key=by_unit)), measured_from=typed.measured_from)


def companies_of(backend: PlacesBackend, sites: tuple[Site, ...]) -> dict[str, Company]:
    """The companies that run these sites, each under its document number."""
    numbers = sorted({site.document_number for site in sites} - {""})
    return {company.document_number: company for company in backend.companies(numbers)} if numbers else {}


def without_inactive(at: AtAddress, companies: dict[str, Company]) -> AtAddress:
    """The address without the sites whose company is not active, and those apart. A search by address lists active companies and counts the others (rule S6)."""
    def stays(site: Site) -> bool:
        return not site.document_number or site.document_number in companies and companies[site.document_number].status_code == "A"
    in_unit, others = tuple(filter(stays, at.in_unit)), tuple(filter(stays, at.others))
    left_out = tuple(site for site in at.in_unit + at.others if not stays(site))
    return AtAddress(at.unit, in_unit, others, left_out, at.measured_from)


def address_order(active: tuple[Company, ...], at: AtAddress) -> list[str]:
    """The companies an address page can open, top to bottom: the ones in the typed unit, the ones with that principal address, and the ones that run another site there."""
    numbers = [site.document_number for site in at.in_unit] + [company.document_number for company in active] + [site.document_number for site in at.others]
    return list(dict.fromkeys(filter(None, numbers)))


# --- Postgres ------------------------------------------------------------------------------------

def place_from_row(row) -> Place:
    """One row in PLACE_COLUMNS order, its fetch time in UTC. A time with no zone is left as it is, and Place refuses it."""
    values = list(row)
    at = PLACE_COLUMNS.index("fetched_at")
    if isinstance(values[at], datetime) and values[at].tzinfo is not None:
        values[at] = values[at].astimezone(timezone.utc)
    return Place(*values)


def tax_record_from_row(row) -> TaxRecord:
    *values, fetched_at, is_approximate = row
    return TaxRecord(*values, fetched_at.astimezone(timezone.utc), is_approximate)


def spellings_of(city: str) -> list[str]:
    """A typed city as the records may write it: ST JOHNS, ST. JOHNS and SAINT JOHNS."""
    saint = city_key(city)
    return sorted({city.strip().upper(), saint, saint.replace("SAINT ", "ST "), saint.replace("SAINT ", "ST. ")} - {""})


def fitting_first(backend: PlacesBackend, found: Found, business_name: str, city: str, zip_code: str, street: str) -> list[Candidate]:
    """The list with the companies in front that fit the typed name and place (label_group). Inside a group the order stays, but for a typed road (on_the_road_first) and for companies that share a registration (nearest_of_one_registration).

    This decides who is among the few a page shows. The page then asks label_group() once more
    with the labels it prints, so its order and its labels can't tell two stories.
    """
    numbers = [candidate.company.document_number for candidate in found.pool if candidate.company.status_code == "A"]
    places = backend.of_companies(numbers, city, zip_code) if numbers else []
    sites: dict[str, tuple[Site, ...]] = {}
    typed = place_typed(backend, places, city, zip_code, street)
    for site in nearest_first(places, typed, Sign.read(business_name)):
        sites[site.document_number] = sites.get(site.document_number, ()) + (site,)
    read = replace(found, sites=sites)
    fits = what_fits(read, business_name, city, zip_code, street)

    def group(candidate: Candidate) -> int:
        fit = fits[candidate.company.document_number]
        return group_with_namesake((fit.name, place_that_fits(read, candidate, fit, city, zip_code, street)), candidate, business_name, city, found)
    in_front = on_the_road_first(backend, sorted(found.pool, key=group), group, read, typed, business_name)
    return nearest_of_one_registration(in_front, group, read, typed, business_name) if len(places) < MOST_SITES else in_front      # with some of the sites unread, nobody can say which is the nearest


def letters_of(name: str) -> str:
    """A name without its legal ending and its spaces: V PIZZA, LLC and "vpizza" are one."""
    return core_key(name).replace(" ", "")


def spelled_out(name: str) -> str:
    """A name as it is compared here: without the words that lead to a place, and with the words of a city written out. CAFE OF ST. AUGUSTINE is CAFE SAINT AUGUSTINE."""
    return " ".join(word for word in long_form(re.sub("['\u2019]", "", name)).split() if word not in LEADS_TO_IT)


def goes_by_both(text: str, business_name: str, city: str) -> bool:
    """True when a name on record holds the typed name and the typed city side by side, or begins with the name and holds the city further on. Spaces don't count.

    For "Quillix" and "Ocala" these do: QUIL LIX OCALA, QUILLIX DOWNTOWN OCALA LLC, TEAM QUILLIX
    OF OCALA and OCALA QUILLIX INC. OCALA SKEET AND QUILLIX CLUB doesn't, because its words stand apart.
    """
    on_record, name, town = (letters_of(spelled_out(one)) for one in (text, business_name, city))
    return bool(name and town) and (name + town in on_record or town + name in on_record or on_record.startswith(name) and town in on_record[len(name):])


def goes_by_exactly(found: Found, candidate: Candidate, business_name: str, city: str) -> bool:
    """True when a company goes by the typed name, or by the name and the typed city (goes_by_both): with its registered name, the trade name the search found, or the name of a location of its own. Legal endings don't count."""
    names = [candidate.company.entity_name, *([candidate.trade_name.trade_name] if candidate.trade_name else [])]
    sign = Sign.read(business_name)                        # with_sites() adds sites to by_name after the order is made, some by another name. Only those by the typed name count, so the page and the order ask about the same ones
    names += [name for site in found.by_name.get(candidate.company.document_number, ()) for record in site.records if sign.fit(record) < 2 for name in (record.place_name, record.name_key)]     # name_key has no store number
    return any(letters_of(name) == letters_of(business_name) or goes_by_both(name, business_name, city) for name in names)


def names_nobody(record: Place, business_name: str, city: str) -> bool:
    """True when this record is of a location by exactly this name in exactly this city, and names no company. One nearby, or in OAKLAND PARK for a typed Oakland, doesn't count."""
    letters, town = letters_of(business_name), town_key(city)
    return bool(letters and town) and not record.document_number and letters in map(letters_of, (record.place_name, record.name_key)) and town_key(record.city or "") == town


def the_one_namesake(companies: Iterable[Company], business_name: str) -> Company | None:
    """The one active company registered under exactly this name, but for a legal ending, or None when there is none or more than one."""
    letters = letters_of(business_name)
    namesakes = {company.document_number: company for company in companies if company.status_code == "A" and letters_of(company.entity_name) == letters}
    return next(iter(namesakes.values())) if len(namesakes) == 1 else None


def namesake_of_a_location(without_a_company: Iterable[Site], companies: Iterable[Company], business_name: str, city: str, street: str) -> str:
    """The document number of the_one_namesake() among these companies, when a location in the typed city names nobody (decision d67), or "".

    Two shops in Ocala go by HERTZ, and their records name no company. A small company in Ocala
    with a longer name fitted by name and place, so it stood in front of THE HERTZ CORPORATION. A
    typed street says more than that, and a company at that very address must not be passed by a
    chain, so then there is no namesake.
    """
    if street.strip() or not any(names_nobody(record, business_name, city) for site in without_a_company for record in site.records):
        return ""
    namesake = the_one_namesake(companies, business_name)
    return namesake.document_number if namesake else ""


def group_with_namesake(label: tuple[bool, bool | str | None], candidate: Candidate, business_name: str, city: str, found: Found) -> int:
    """label_group(), with room for the namesake of a location: behind the active companies that fit the place and go by the typed name, however it is spaced, and in front of all others. Its label doesn't change, because no record says that the location is its own."""
    group = label_group(label, candidate, business_name)
    if not found.namesake:
        return group
    if (group < 2 or label[1] and candidate.company.status_code == "A") and goes_by_exactly(found, candidate, business_name, city):
        return min(group, 1)
    return 2 if candidate.company.document_number == found.namesake else 3 + group


def passed_by_a_namesake(alone: str, found: Found, business_name: str, city: str) -> bool:
    """True when the one company that a page would show alone has only a longer name, and the namesake of a location may be meant."""
    return found.namesake not in ("", alone) and not any(candidate.company.document_number == alone and goes_by_exactly(found, candidate, business_name, city) for candidate in found.pool)


def on_the_road_first(backend: PlacesBackend, ordered: list[Candidate], group: Callable[[Candidate], int], found: Found, typed: Typed, business_name: str) -> list[Candidate]:
    """The list with the ones on a road typed without a house number first, among the active companies that go by exactly the typed name (decision d63).

    Each owner of a chain's restaurants is a company, and then the name says nothing about which
    is meant, but the road does. The companies by the name trade places inside their group, and
    nobody else moves. A location by the typed name counts, and so does the principal address.
    """
    letters, sign = letters_of(business_name), Sign.read(business_name)
    if not letters or not whole_road(typed.street):
        return ordered

    def sites_by_the_name(candidate: Candidate) -> list[Site]:
        return [site for site in found.sites.get(candidate.company.document_number, ()) if min(map(sign.fit, site.records)) < 2]

    def goes_by_it(candidate: Candidate) -> bool:
        names = [candidate.company.entity_name, *([candidate.trade_name.trade_name] if candidate.trade_name else [])]
        sites = found.sites.get(candidate.company.document_number, ()) + found.by_name.get(candidate.company.document_number, ())
        return letters in map(letters_of, names) or any(record.name_key.replace(" ", "") == letters for site in sites for record in site.records)     # name_key has no store number

    alike: dict[int, list[int]] = {}                       # for each group, where on the list the companies by the typed name stand
    for at, candidate in enumerate(ordered):
        if candidate.company.status_code == "A" and goes_by_it(candidate):
            alike.setdefault(group(candidate), []).append(at)
    tied = [at for places in alike.values() if len(places) > 1 for at in places]
    offices = {(ordered[at].company.principal_zip or "")[:5] for at in tied if on_the_road(principal_lines(ordered[at].company), typed.street)} - {""}
    missing = sorted(offices - set(typed.middles)) if typed.is_given else []
    measured = replace(typed, middles=typed.middles | backend.middles(missing, "")) if missing else typed

    def is_on_it(at: int) -> bool:
        return any(site.on_road for site in sites_by_the_name(ordered[at])) or measured.has_on_its_road(ordered[at].company)

    again = list(ordered)
    for places in alike.values():
        for at, best in zip(places, sorted(places, key=lambda at: not is_on_it(at)) if len(places) > 1 else places):      # sorted() keeps equals in order
            again[at] = ordered[best]
    return again


STEP_MILES = 5                                             # distances are compared in steps this long, because a ZIP code's middle says no more than that


def nearest_of_one_registration(ordered: list[Candidate], group: Callable[[Candidate], int], found: Found, typed: Typed, business_name: str) -> list[Candidate]:
    """The list with the nearest location first among active companies that share one registration of the typed name (decision d65). They trade places inside their group, and nobody else moves.

    Five companies can own one registration of V PIZZA. It has one mailing address, so the score
    saw all five equally near to the typed place, and a shop 15 miles away stood above one 7
    miles away. Their locations by that name tell them apart: those with one in the typed place
    come first, then the others in steps of STEP_MILES.

    Nothing else moves a company. An owner's gas station or head office doesn't say where the
    pizza is, so a company with no location by the name stays where the score put it. So does
    one whose registered name is the typed name, because it has more than the shared
    registration to stand on. A road typed without a house number says more than a distance,
    and leaves the list alone here.
    """
    letters = letters_of(business_name)
    if not typed.is_given or not letters or whole_road(typed.street):
        return ordered

    by_zip = bool(typed.zip_code) and typed.zip_code in typed.middles      # with a city typed too, the ZIP code decides, unless Datum has no position for it

    def step(candidate: Candidate) -> int | None:
        sign = Sign.read(candidate.trade_name.trade_name)  # the typed name with the spaces of the registration
        sites = [site for site in found.sites.get(candidate.company.document_number, ())
                 if any(sign.fit(record) < 2 or record.name_key.replace(" ", "") == letters for record in site.records)]
        if any(typed.step(site) == 0 if by_zip else typed.holds(site) for site in sites):
            return 0
        miles = min((site.miles for site in sites if site.miles is not None), default=None)
        return None if miles is None else 1 + int(miles // STEP_MILES)

    owners: dict[tuple[int, str], dict[int, int]] = {}     # for each group and registration, the step of each owner that has one, by its place on the list
    for at, candidate in enumerate(ordered):
        company, trade = candidate.company, candidate.trade_name
        if company.status_code == "A" and trade and letters_of(trade.trade_name) == letters != letters_of(company.entity_name) and (near := step(candidate)) is not None:
            owners.setdefault((group(candidate), trade.registration_number), {})[at] = near
    again = list(ordered)
    for steps in owners.values():
        for at, nearest in zip(steps, sorted(steps, key=steps.__getitem__)):       # sorted() keeps equals in order
            again[at] = ordered[nearest]
    return again


class PostgresPlaces:
    """The questions, asked of the app's database. Every value travels as a parameter."""

    SELECT = f"select {', '.join(PLACE_COLUMNS)} from company_places "
    TYPED_PLACE_FIRST = "order by coalesce(zip5 = %(zip_code)s, false) desc, coalesce(city = any(%(cities)s), false) desc, place_id limit %(limit)s"
    NAMED_SQL = SELECT + f"where string_to_array(name_key, ' ') @> %(words)s::text[] {TYPED_PLACE_FIRST}"   # the expression of the loader's index name_words
    OF_COMPANIES_SQL = SELECT + f"where document_number = any(%(numbers)s) {TYPED_PLACE_FIRST}"
    AT_HOUSE_NUMBER_SQL = SELECT + "where house_number = %(house_number)s and regexp_split_to_array(upper(street), '[^A-Z0-9]+') && %(words)s::text[] order by place_id limit %(limit)s"
    COMPANIES_SQL = f"select {', '.join(COMPANY_COLUMNS)} from company_search where document_number = any(%(numbers)s) order by document_number"
    TAX_RECORD = f"select {', '.join(TAX_RECORD_COLUMNS)} from company_places where industry_code is not null and "
    TAX_RECORDS_SQL = TAX_RECORD + ("(document_number = %(number)s or document_number is null and house_number = %(house_number)s and zip5 = %(zip_code)s) "
                                    "order by place_id limit %(limit)s")
    # The first words are the shortest of the names, which each longer one holds as well, so the index name_words finds them all.
    TAX_RECORDS_NAMED_SQL = TAX_RECORD + "string_to_array(name_key, ' ') @> string_to_array(%(shortest)s, ' ') and name_key = any(%(name_keys)s) order by place_id limit %(limit)s"
    HAS_KINDS_SQL = "select exists (select from information_schema.columns where table_name = 'company_places' and column_name = 'industry_code')"
    MIDDLE = ("percentile_cont(0.5) within group (order by latitude), percentile_cont(0.5) within group (order by longitude) "
              "from company_places where position_from = 'record' and ")
    ZIP_MIDDLES_SQL = f"select zip5, {MIDDLE} zip5 = any(%(zip_codes)s) group by zip5"
    CITY_MIDDLE_SQL = f"select '', {MIDDLE} city = any(%(cities)s) having count(*) > 0"
    # percentile_cont(0.5) is the median, so one record with a wrong position does not move a middle.

    def __init__(self, conn):
        self.conn = conn                    # the connection of a search.PostgresBackend, which sets UTC
        self.has_kinds: bool | None = None  # whether the stores table holds the kind of business. None until somebody asks

    def rows(self, sql: str, **values) -> list:
        """The rows of one question, asked inside a savepoint: when it fails, such as before the table is loaded, the connection can still answer the questions after it."""
        with self.conn.transaction():
            return self.conn.execute(sql, values).fetchall()

    def places(self, sql: str, **values) -> list[Place]:
        return [place_from_row(row) for row in self.rows(sql, limit=MOST_SITES, **values)]

    def named(self, words: list[str], city: str, zip_code: str) -> list[Place]:
        return self.places(self.NAMED_SQL, words=words, cities=spellings_of(city), zip_code=zip_code)

    def of_companies(self, document_numbers: list[str], city: str, zip_code: str) -> list[Place]:
        return self.places(self.OF_COMPANIES_SQL, numbers=document_numbers, cities=spellings_of(city), zip_code=zip_code)

    def at_house_number(self, house_number: str, words: list[str]) -> list[Place]:
        return self.places(self.AT_HOUSE_NUMBER_SQL, house_number=house_number, words=words)

    def companies(self, document_numbers: list[str]) -> list[Company]:
        return [company_from_row(row) for row in self.rows(self.COMPANIES_SQL, numbers=document_numbers)]

    def tells_kinds(self) -> bool:
        if self.has_kinds is None:          # a merge reaches the live app before the table is loaded again
            self.has_kinds = bool(self.rows(self.HAS_KINDS_SQL)[0][0])
        return self.has_kinds

    def tax_records(self, document_number: str, house_number: str, zip_code: str) -> list[TaxRecord]:
        return [tax_record_from_row(row) for row in self.rows(self.TAX_RECORDS_SQL, number=document_number, house_number=house_number, zip_code=zip_code, limit=MOST_SITES)]

    def tax_records_named(self, name_keys: list[str]) -> list[TaxRecord]:
        return [tax_record_from_row(row) for row in self.rows(self.TAX_RECORDS_NAMED_SQL, name_keys=name_keys, shortest=min(name_keys, key=len), limit=MOST_SITES)] if name_keys else []

    def middles(self, zip_codes: list[str], city: str) -> dict[str, tuple[float, float]]:
        rows = self.rows(self.ZIP_MIDDLES_SQL, zip_codes=zip_codes) if zip_codes else []
        rows = rows + self.rows(self.CITY_MIDDLE_SQL, cities=spellings_of(city)) if city.strip() else rows
        return {name: (latitude, longitude) for name, latitude, longitude in rows}


class FakePlaces:
    """The questions for the tests: places and companies held in memory, and a middle for each place name. It answers as the statements above do, the limit included."""

    def __init__(self, places: list[Place] | None = None, companies: list[Company] | None = None, middles: dict[str, tuple[float, float]] | None = None,
                 tax_records: list[TaxRecord] | None = None):
        self.held_records = tax_records     # None for a database that holds no kinds of business
        self.held, self.held_companies, self.held_middles = list(places or []), list(companies or []), dict(middles or {})   # a city's middle stands under one of spellings_of(city)

    def typed_place_first(self, places: list[Place], city: str, zip_code: str) -> list[Place]:
        return sorted(places, key=lambda place: (place.zip5 != zip_code, place.city not in spellings_of(city), place.place_id))[:MOST_SITES]

    def named(self, words: list[str], city: str, zip_code: str) -> list[Place]:
        return self.typed_place_first([place for place in self.held if set(words) <= set(place.name_key.split())], city, zip_code)

    def of_companies(self, document_numbers: list[str], city: str, zip_code: str) -> list[Place]:
        return self.typed_place_first([place for place in self.held if place.document_number in document_numbers], city, zip_code)

    def at_house_number(self, house_number: str, words: list[str]) -> list[Place]:
        return [place for place in self.held if place.house_number == house_number and set(re.split("[^A-Z0-9]+", place.street.upper())) & set(words)][:MOST_SITES]

    def companies(self, document_numbers: list[str]) -> list[Company]:
        return [company for company in self.held_companies if company.document_number in document_numbers]

    def middles(self, zip_codes: list[str], city: str) -> dict[str, tuple[float, float]]:
        found = {zip_code: self.held_middles[zip_code] for zip_code in zip_codes if zip_code in self.held_middles}
        return found | {"": self.held_middles[name] for name in spellings_of(city) if name in self.held_middles}

    def tells_kinds(self) -> bool:
        return self.held_records is not None

    def tax_records(self, document_number: str, house_number: str, zip_code: str) -> list[TaxRecord]:
        """Every record without a company at this house number, whatever its ZIP code: a TaxRecord has none, and own_records() looks at the street."""
        return [record for record in self.held_records if record.document_number == document_number or record.document_number is None and record.street.split(" ")[0] == house_number]

    def tax_records_named(self, name_keys: list[str]) -> list[TaxRecord]:
        return [record for record in self.held_records if core_key(record.place_name) in name_keys]
