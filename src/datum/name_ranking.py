"""name_ranking.py: the last step of the name search. It looks in the typed place first, and puts the companies in order by everything that agrees.

    the fields the model read ──▶ readings_of() ──▶ find() ──▶ measure() ──▶ in_order() ──▶ the list
                                                      ▲            ▲
                                        company_name_places     the weights

The search before this one (search.search_pool) asks which names in the state look like the
typed one, and then sorts them by rules that each look at one thing. A misspelled name in a
known town can lose there: the name is too far off to be found among 13 million, or a closer
spelling at the other end of the state stands in front of it.

This step does three things about that.
  1. It looks for names IN the typed ZIP code, town and street, where a loose comparison is
     enough (name_lookup.py), and around them when the name seems misspelled. The list that
     search_pool() made joins them, so nothing that was found before is lost.
  2. It measures every name against what was typed: how much of it agrees, by how rare the
     words are, and how close the place is. Each measure is a number from 0 to 1. The measures
     are added up, each with its own weight. The weights were fitted on 4,200 test notes whose
     company is known (evals/fit_name_ranking.py), and they are the same for every search.
  3. It puts them in order by that sum. No model is asked, and the same words always give the
     same list.

It reads only the fields the model returned, never the note itself (rule W6, question Q99).
It decides an ORDER and nothing else. What a card says about a company, its match level and
its label, is worked out from the company's records by the same code as before.
"""

import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product
from math import log, prod
from pathlib import Path
from typing import NamedTuple, Protocol

from rapidfuzz import fuzz
from rapidfuzz.distance import OSA, JaroWinkler            # OSA counts the letters that were left out, added, changed or swapped with the next one

from datum.name_lookup import core_key, town_key
from datum.places import PostgresPlaces, miles_between
from datum.search import TRADE_NAME_COLUMNS, Company, TradeName, trade_name_from_row

NAMES_COUNTED = 4_000_000                                   # about how many names the word counts were made from: it only sets the scale of "rare"
STANDS_FOR_RARE = 2                                         # what an unlisted word counts as (name_lookup.RAREST_COUNTED)
NOT_ACTIVE = 3.0                                            # what a company that is not active loses. Set by hand: the test notes were drawn from active companies, so they can't teach it
MOST_COMPANIES = 120                                        # how many companies are listed in the end, beside the ones that are never left out (in_order)
MOST_WORDS = 15                                             # of a typed name. Each one is compared with every word of every name that was found, so a note of 150 short words would take 20 seconds
MOST_OF_A_STREET = 80                                       # letters, for the same reason
FROM_BEFORE = 60                                            # how many companies of the list from before are weighed again
MILES = 25.0                                                # from here on a place counts as far (places.NEAR_MILES)

SHORT_WORDS = {                                             # words that are written in more than one way on the register, and the one way they are compared in
    "INTERNATIONAL": "INTL", "INT": "INTL", "ASSOCIATION": "ASSOC", "ASSOCIATES": "ASSOC", "ASSOCIATE": "ASSOC", "ASSN": "ASSOC", "ASSOCS": "ASSOC",
    "SERVICES": "SVC", "SERVICE": "SVC", "SVCS": "SVC", "MANAGEMENT": "MGMT", "MGT": "MGMT", "GROUP": "GRP", "BROTHERS": "BROS", "COMPANY": "CO",
    "CONSTRUCTION": "CONST", "CONSTR": "CONST", "ENTERPRISES": "ENT", "ENTERPRISE": "ENT", "ENTERTAINMENT": "ENT", "DEVELOPMENT": "DEV", "DEVELOPMENTS": "DEV",
    "PROPERTIES": "PROP", "PROPERTY": "PROP", "PROPS": "PROP", "CONDOMINIUM": "CONDO", "CONDOMINIUMS": "CONDO", "CONDOS": "CONDO", "CENTER": "CTR", "CENTRE": "CTR",
    "CONDITIONING": "COND", "MANUFACTURING": "MFG", "TECHNOLOGIES": "TECH", "TECHNOLOGY": "TECH", "PHYSICAL": "PHYS", "APARTMENTS": "APTS", "AMERICAN": "AMER",
    "SOLUTIONS": "SOLN", "SOLUTION": "SOLN", "INVESTMENTS": "INVEST", "INVESTMENT": "INVEST", "MOUNT": "MT", "SAINT": "ST", "FORT": "FT",
    "STREET": "ST", "AVENUE": "AVE", "ROAD": "RD", "DRIVE": "DR", "LANE": "LN", "COURT": "CT", "TERRACE": "TER", "TERR": "TER", "CIRCLE": "CIR", "BOULEVARD": "BLVD",
    "HIGHWAY": "HWY", "PLACE": "PL", "PARKWAY": "PKWY", "TRAIL": "TRL", "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "NORTHWEST": "NW", "NORTHEAST": "NE",
    "SOUTHWEST": "SW", "SOUTHEAST": "SE", "DOCTOR": "DR", "FLORIDA": "FL", "JACKSONVILLE": "JAX",
}
TOWNS_FOR_SHORT = {
    "JAX": "JACKSONVILLE", "ST PETE": "ST PETERSBURG", "FORT MEYERS": "FORT MYERS", "BOCA": "BOCA RATON", "DAYTONA": "DAYTONA BEACH",
    "JAX BEACH": "JACKSONVILLE BEACH", "WEST PALM": "WEST PALM BEACH",
}
STARTS_WITH_A_NUMBER = re.compile(r"^\s*(\d[\dA-Z-]*)")
HAS_A_DIGIT = re.compile(r"\d")


# --- What is compared ----------------------------------------------------------------------------

class NameRow(NamedTuple):
    """One row of company_name_places, or a company of the list from before that has none because it is not active."""

    document_number: str
    source: str                                             # 'r', 't', 'm', 'c' or 'p' (name_lookup.py)
    record_id: str | None
    name: str
    name_key: str
    town: str
    zip5: str | None
    street: str | None
    active: bool = True


ROW_COLUMNS = NameRow._fields[:-1]


class Reading(NamedTuple):
    """One way to read the typed fields: a name, a town, and how the reading came about."""

    name: str
    town: str
    how: str = "as typed"


TOWN_SPLIT, MORE_IN_NAME, ADDRESS_AS_NAME = "a town taken out of the name", "the town or a number put into the name", "the address as the name"


@dataclass(frozen=True)
class Typed:
    """The fields the model returned, ready to be compared."""

    name: str
    town: str
    zip5: str
    street: str
    readings: tuple[Reading, ...] = ()
    middle: tuple[float, float] | None = None               # of the typed ZIP code or town, to measure distances from


class NameLookup(Protocol):
    """The questions this step asks of the lookup tables."""

    def in_place(self, column: str, place: str, name_key: str) -> list[NameRow]: ...      # names a little like this one. `column` is "zip5" or "town"
    def nearby(self, middle: tuple[float, float], name_key: str) -> list[NameRow]: ...    # names a little like this one, in the ZIP codes within MILES of the typed place
    def anywhere(self, name_key: str, zip5: str) -> list[NameRow]: ...                    # names much like this one, in the whole state
    def exactly(self, squeezed: str, zip5: str) -> list[NameRow]: ...                     # names with the same letters. Of too many, the ones in the postal area of the typed ZIP code
    def any_named(self, squeezed: list[str]) -> bool: ...                                 # whether an active company has one of these names, with any legal ending, by its registered name, a trade name or a location's
    def at_house(self, house_number: str, zip5: str, town: str, street: str, name_key: str) -> list[NameRow]: ...   # the ones whose street and name are most like these: one address can hold 99,000 companies
    def of_companies(self, document_numbers: list[str]) -> list[NameRow]: ...
    def towns_among(self, keys: list[str]) -> set[str]: ...
    def names_with(self, words: list[str]) -> dict[str, int]: ...                         # how many registered names hold each word
    def middles(self, zip_codes: list[str], town: str) -> dict[str, tuple[float, float]]: ...   # the town's under ""
    def trade_names(self, registrations: list[tuple[str, str]]) -> list[TradeName]: ...


def typed_town(town: str) -> str:
    key = town_key(town)
    return re.sub(r" (BCH|BECH)$", " BEACH", TOWNS_FOR_SHORT.get(key, key))


def squeezed(key: str) -> str:
    return key.replace(" ", "")


def town_splits(name: str) -> list[tuple[str, str]]:
    """(the rest of the name, a town at its end or its start) for every way to cut one to three words off."""
    words = name.split()
    cuts = [cut for size in (3, 2, 1) if len(words) > size for cut in ((words[:-size], words[-size:]), (words[size:], words[:size]))]
    return [(" ".join(rest), typed_town(" ".join(part))) for rest, part in cuts]


def readings_of(name: str, town: str, street: str, name_with_zip: str, towns: set[str]) -> tuple[Reading, ...]:
    """The ways to read the typed fields, the plainest first. `towns` are the towns among town_splits()."""
    found: dict[tuple[str, str], Reading] = {}

    def add(key: str, how: str, place: str = town) -> None:
        key = " ".join(key.split()[:MOST_WORDS])
        if key:
            found.setdefault((key, place), Reading(key, place, how))

    add(name, Reading._field_defaults["how"])
    if name and not town:
        for rest, part in town_splits(name):
            if part in towns:
                add(rest, TOWN_SPLIT, part)
    if name and town:
        add(f"{name} {town}", MORE_IN_NAME)
        add(f"{town} {name}", MORE_IN_NAME)
    if name_with_zip:
        add(core_key(name_with_zip), MORE_IN_NAME)
    if street:
        address, number = core_key(street), STARTS_WITH_A_NUMBER.match(street.upper())
        if name:
            add(f"{name} {address}", MORE_IN_NAME)
            if number:
                add(f"{name} {number.group(1)}", MORE_IN_NAME)
            add(f"{address} {name}", MORE_IN_NAME)
        else:                                               # a company can be named after its address
            add(address, ADDRESS_AS_NAME)
            if town:
                add(f"{address} {town}", ADDRESS_AS_NAME)
    return tuple(found.values())


def row_of(company: Company) -> NameRow:
    """A company's registered name as a row of the lookup table."""
    return NameRow(company.document_number, "r", None, company.entity_name, core_key(company.entity_name), town_key(company.principal_city or ""), (company.principal_zip or "")[:5] or None,
                   company.principal_address_1, company.status_code == "A")


# --- Finding names -------------------------------------------------------------------------------

READINGS_ASKED = 6
SURE = 0.97                                                 # a name this close (Jaro-Winkler) stands in the typed place or at the typed house number, so neither the places around it nor the rest of the state is asked for near names
ON_THE_STREET = 0.7
COMMON = 20_000                                             # names. SERVICES and GROUP stand in more
LONG_NAME = 10                                              # letters. From here on a typed name may hold two slips and not one (but_for_a_slip)
OWN_LETTERS = 6                                             # "TSS GROUP" has 3 of its own. Asking the whole state for something like it reads 100,000 names, takes seconds and finds other groups


def read_fields(lookup: NameLookup, business_name: str, city: str = "", zip_code: str = "", street: str = "", name_with_zip: str = "") -> Typed:
    name, town, zip5, street = core_key(business_name) if business_name.strip() else "", typed_town(city), zip_code.strip()[:5], street.strip()[:MOST_OF_A_STREET]
    splits = [part for _, part in town_splits(name)] if name and not town else []
    towns = lookup.towns_among(splits) if splits else set()
    readings = readings_of(name, town, street, name_with_zip.strip(), towns)
    place = town or next((reading.town for reading in readings if reading.town), "")
    middles = lookup.middles([zip5] if zip5 else [], place) if zip5 or place else {}
    return Typed(name, town, zip5, street, readings, middles.get(zip5) or middles.get(""))


def find(lookup: NameLookup, typed: Typed, before: Iterable[NameRow] = ()) -> list[NameRow]:
    """The names worth weighing: loosely like the typed one in the typed place, exactly it anywhere, and whoever is at the typed house number.

    When nobody in the typed place holds the typed name, not even but for a slip, and nobody found
    so far, here or on the list from `before`, holds every typed word, the name may be misspelled,
    and the places around are asked too (decision d54). A chain's nearest store is often one ZIP
    code further on, and only a loose comparison finds it, which the whole state is too large for.
    Such a name has to hold the typed one but for a slip, so that a neighbor with a somewhat
    similar name doesn't stand in front of the company that is meant.
    """
    rows: dict[tuple, NameRow] = {}
    asked, in_place = set(), set()

    def take(question: tuple, answer) -> None:
        if question not in asked:
            asked.add(question)
            found = {(row.document_number, row.source, row.name_key, row.zip5, row.town, row.street): row for row in answer()}
            rows.update(found)
            if question[0] != "exactly":
                in_place.update(row.name_key for row in found.values())

    for reading in typed.readings[:READINGS_ASKED]:
        letters = squeezed(reading.name)
        take(("exactly", letters), lambda: lookup.exactly(letters, typed.zip5))
        for column, place in (("zip5", typed.zip5), ("town", county_or_town(reading.town))):
            if place:
                take((column, place, letters), lambda: lookup.in_place(column, place, reading.name))
    number = STARTS_WITH_A_NUMBER.match(typed.street.upper())
    if number:
        take(("house",), lambda: [row for row in lookup.at_house(number.group(1), typed.zip5, typed.town, typed.street, typed.name) if street_likeness(typed.street, row.street) >= ON_THE_STREET])
    if typed.readings:
        plainest = typed.readings[0].name
        if not (typed.zip5 or typed.town or number) or max((JaroWinkler.similarity(plainest, name_key) for name_key in in_place), default=0) < SURE:
            common = lookup.names_with(plainest.split())
            if len("".join(word for word in plainest.split() if common.get(word, 0) < COMMON)) >= OWN_LETTERS:
                spelled_right = any(set(plainest.split()) <= set(row.name_key.split()) for row in (*rows.values(), *before))
                if typed.middle and not spelled_right and not any(but_for_a_slip(plainest, name_key) for name_key in in_place):
                    take(("nearby",), lambda: [row for row in lookup.nearby(typed.middle, plainest) if but_for_a_slip(plainest, row.name_key)])
                take(("anywhere",), lambda: lookup.anywhere(plainest, typed.zip5))
    return list(rows.values())


def but_for_a_slip(typed: str, name_key: str) -> bool:
    """True when the typed name stands in the name on record but for a slip: CULERS in CULVERS OF TALLAHASSEE. Spaces don't count, and the words around it are a store's number or town."""
    letters, words = squeezed(typed), name_key.split()
    slips = 1 if len(letters) < LONG_NAME else 2
    ends = range(len(letters) - slips, len(letters) + slips + 1)                # a slip can make the name longer or shorter
    return any(OSA.distance(letters, "".join(words[at:])[:end], score_cutoff=slips) <= slips for at in range(len(words)) for end in ends)


def county_or_town(town: str) -> str:
    """A county is written without the word: DUVAL COUNTY is typed, and DUVAL is on record."""
    return town.removesuffix(" COUNTY") if town != "COUNTY" else ""


STATES = ("ALABAMA|ALASKA|ARIZONA|ARKANSAS|CALIFORNIA|COLORADO|CONNECTICUT|DELAWARE|FLORIDA|FLA|FL|GEORGIA|HAWAII|IDAHO|ILLINOIS|INDIANA|IOWA|KANSAS|KENTUCKY|LOUISIANA|MAINE|MARYLAND|MASSACHUSETTS|MICHIGAN"
          "|MINNESOTA|MISSISSIPPI|MISSOURI|MONTANA|NEBRASKA|NEVADA|NEWHAMPSHIRE|NEWJERSEY|NEWMEXICO|NEWYORK|NORTHCAROLINA|NORTHDAKOTA|OHIO|OKLAHOMA|OREGON|PENNSYLVANIA|RHODEISLAND|SOUTHCAROLINA|SOUTHDAKOTA"
          "|TENNESSEE|TEXAS|UTAH|VERMONT|VIRGINIA|WASHINGTON|WESTVIRGINIA|WISCONSIN|WYOMING|PUERTORICO|USA|US")
SHORT_ENDINGS = "CO|COR|COMP|L[A-Z]C|LT|LTP|PAC|PTE|SARL|ULC|SDERLDECV|NATIONALASSOCIATION|[0-9]{1,2}(?:LLC|INC|CORP)|LLC|LLP|LLLP|LL|LC|LP|PA|PC|PLLC|PLC|PSC|PS|SC|SA|NA|CA|AG|GP|BV|NV|SAS|SRL|SADECV|GMBH|PVT|PTY|CHTD|LTDA|CHARTERED|PROFE[A-Z]{3,7}L|JV|JOINTVENTURE|BUSINESSTRUST|STATUTORYTRUST"
LONG_ENDINGS = "INC|NCORP|INKORP|COO?R?PO?R|CORP|CROP|[CK][O0]MPA|COMAP|CAMPANY|LTD|L?LI*MI?T|LIMIE|LIA|PARTN[A-Z]{0,4}HIP|PARTNERSH|PA[A-Z]{2,5}ERS?H|GENERALPARTNER|LLC|NO[NT](?:FOR)?PROF|FORPROF|FOR[EI]{1,2}GN|DOMESTIC|PUBLICBEN|BENEFITCORP|SOCIALPUR|PROFESSIONALAS"
AFTER_A_NAME = f"(?:AN?(?:{STATES})|(?:AN?)?(?:{STATES})?(?:(?:{SHORT_ENDINGS})(?:(?:OF)?(?:{STATES}))?|(?:{LONG_ENDINGS})[A-Z0-9]*))*"
# What may follow a name, its spaces taken out, without making it another name: a legal ending that core_key() doesn't know, one with a slip of
# the pen, two in a row, or A CALIFORNIA CORPORATION. A word that begins as a legal one does (LONG_ENDINGS) takes all that follows it along.
# That is too wide on purpose: it keeps the sentence of question Q125 off a page, and nothing else. Python and Postgres both read it. ASSOCIATION
# and TRUST are not in it, and neither is OF FLORIDA alone, because QUILL TRUST is another name than QUILL.
A_LEGAL_WORD = re.compile(f"[A-Z]|AN|OF|{STATES}|NEW|NORTH|SOUTH|WEST|RHODE|PUERTO|NON|NOT|FOR|JOINT|VENTURE|DE|CV|{SHORT_ENDINGS}|(?:{LONG_ENDINGS})[A-Z]*")
SAME_WORD: dict[str, set[str]] = {}
for _long, _short in SHORT_WORDS.items():
    SAME_WORD.setdefault(_short, {_short}).add(_long)
MOST_ENDING_WORDS = 8                                      # Of 3.8 million active names, one or two end in more. A pattern that can read a word in two or three ways takes that many times longer with each more, and Python can't be stopped in it
MOST_SPELLINGS = 64


def without_ending(key: str) -> str:
    """A core_key() without the legal endings that core_key() leaves: QUILL ROOFING for QUILL ROOFING L P."""
    words = key.split()
    for at in range(1, len(words)):
        if all(map(A_LEGAL_WORD.fullmatch, words[at:])) and re.fullmatch(AFTER_A_NAME, "".join(words[at:])):
            return " ".join(words[:at])
    return key


def written_as(name: str) -> list[str] | None:
    """The ways a name can be written without being another name, squeezed and without a legal ending: BROS for BROTHERS, an accent or none. None when there are too many to ask for."""
    found: set[str] = set()
    for written in {name, "".join(letter for letter in unicodedata.normalize("NFKD", name) if not unicodedata.combining(letter))}:
        key = core_key(written)
        words = key.split()
        if len(words) > MOST_WORDS or len(words) > MOST_ENDING_WORDS and all(map(A_LEGAL_WORD.fullmatch, words[-MOST_ENDING_WORDS:])):
            return None
        ways = [sorted(SAME_WORD.get(short(word), {word})) for word in without_ending(key).split()]
        if prod(map(len, ways)) > MOST_SPELLINGS:
            return None
        found |= {"".join(words) for words in product(*ways)}
    return sorted(found)


def is_one_of(key: str, spellings: list[str]) -> bool:
    """Whether a name on record is one of these spellings, with any legal ending. PostgresNameLookup.any_named() asks the same of the whole register."""
    letters = squeezed(key)
    return any(letters.startswith(one) and re.fullmatch(AFTER_A_NAME, letters[len(one):]) for one in spellings)


def nobody_active_has(lookup: NameLookup, typed: Typed, business_name: str) -> bool:
    """True when the lookup tables hold no active company under the typed name, so that a page may say so (question Q125).

    The list on a page can't answer this, because it stops at five companies and the pool behind
    it at a few hundred. company_name_places holds every active company of the register. A doubt
    makes this False, and the page then says nothing. Each of these is one:

      - an active company has the name as a registered trade name, or on a location's record
      - it has the name in another spelling (written_as), which the model may have changed
        while it read the note: it writes Brothers for a typed "Bros"
      - it has the name together with the typed town, number or street, or without the town that
        the name ends in (readings_of): somebody who types "Quill Roofing Ocala" can mean
        QUILL ROOFING OCALA LLC
    """
    asked: set[str] = set()
    for name in (business_name, *(reading.name for reading in typed.readings)):
        spellings = written_as(name)
        if spellings is None:
            return False
        asked.update(spellings)
    return not lookup.any_named(sorted(asked))


# --- Measuring -----------------------------------------------------------------------------------

def short(word: str) -> str:
    return SHORT_WORDS.get(word, word)


def words_of(key: str) -> list[str]:
    """The words of a name, with single letters that stand together as one word: A B C ROOFING is ABC ROOFING."""
    found: list[str] = []
    letters = ""
    for word in key.split():
        if len(word) == 1 and word.isalpha():
            letters += word
            continue
        found += [letters, word] if letters else [word]
        letters = ""
    return found + [letters] if letters else found


def word_likeness(one: str, other: str) -> float:
    """How alike two words are, from 0 to 1. Below 0.6 it is 0: two words that share a few letters are two words."""
    if one == other or short(one) == short(other):
        return 1.0
    if HAS_A_DIGIT.search(one) or HAS_A_DIGIT.search(other):                # one digit off is another store, or another street. Only a long number can be a slip
        return .75 if len(one) >= 4 and len(one) == len(other) and OSA.distance(one, other) == 1 else 0.0
    alike = OSA.normalized_similarity(one, other)
    if alike < .6 and max(len(one), len(other)) <= 4 and OSA.distance(one, other) == 1:
        return .6
    return alike if alike >= .6 else 0.0


class Rarity:
    """How much a word tells: the fewer names hold it, the more."""

    def __init__(self, names_with: dict[str, int]):
        self.names_with = names_with

    def of(self, word: str) -> float:
        return log(NAMES_COUNTED / (self.names_with.get(word, STANDS_FOR_RARE) + 1))


def held(words: list[str], by: list[str], rarity: Rarity, endings: Iterable[str] = (), likeness=word_likeness) -> tuple[float, float, float]:
    """How much of `words` the other name holds: by rarity, by rarity counting only exact words, and the share of words it lacks.

    Two words written as one count as held, and one written as two. `endings` are the legal
    endings of the other name, which its key leaves out: somebody typed the C of "Smith Co".
    """
    if not words:
        return 0.0, 0.0, 0.0
    pairs = {one + two for one, two in zip(by, by[1:])}
    total = close = exact = lacking = 0.0
    for at, word in enumerate(words):
        weight, alike = rarity.of(word), max((likeness(word, other) for other in by), default=0.0)
        if alike < 1:
            if word in pairs or (at + 1 < len(words) and word + words[at + 1] in by) or (at > 0 and words[at - 1] + word in by):
                alike = 1.0
            elif len(word) > 5 and pairs:
                alike = max(alike, max(likeness(word, pair) for pair in pairs) * .97)
            if alike < .6 and any(likeness(word, ending) >= .6 or OSA.distance(word, ending) == 1 for ending in endings):
                alike, weight = .9, 2.0
        total += weight
        close += weight * alike
        exact += weight * (alike == 1)
        lacking += alike == 0
    return close / total, exact / total, lacking / len(words)


def street_words(line: str | None) -> list[str]:
    words = re.sub(r"[^A-Z0-9 ]", " ", (line or "").upper().replace(".", "")).split()
    return [re.sub(r"^(\d+)(ST|ND|RD|TH)$", r"\1", short(word)) for word in words]


def street_likeness(typed: str, on_record: str | None) -> float:
    """0 when the house numbers differ, and otherwise how much of the typed street the line on record holds."""
    one, other = street_words(typed), street_words(on_record)
    if not one or not other or one[0] != other[0]:
        return 0.0
    if not one[1:]:
        return .5
    return sum(max((OSA.normalized_similarity(word, there) for there in other[1:]), default=0.0) for word in one[1:]) / len(one[1:])


def nearness(one: tuple[float, float] | None, other: tuple[float, float] | None) -> float:
    """1 at the middle of the typed place, going down to 0 at MILES away and beyond. 0 when either position is not known."""
    miles = miles_between(one, other)
    return 0.0 if miles is None else max(0.0, 1 - miles / MILES)


MEASURES = (
    "rec", "recx", "recmiss",                               # how much of the typed name the name on record holds (held)
    "prec", "precx",                                        # and how much of the name on record was typed
    "cmp", "jw", "full",                                    # the two names as letters: edits, Jaro-Winkler, and edits with the words in alphabetical order
    "exact", "prefix", "first", "swap",                     # the same letters, begins with them, the first word, the same words in another order
    "zip", "zipnear", "zipmiss",                            # the typed ZIP code is the one on record, begins with the same three digits, is another one
    "city", "cityfuzzy", "citymiss", "townin", "county",    # the same for the town, the town in the name, and the county a registration names
    "near",                                                 # how near the ZIP code on record is, when the place is not the same
    "street", "house", "housemiss",
    "town_split", "in_name", "addr_name",                   # how the reading came about
    "todayrr",                                              # one divided by the company's place on the list from before
    "noname", "allplace", "noplace",                        # whether a name was typed, every typed place agrees, no place was typed
)
TOGETHER = (                                                # two measures that say more together than each alone
    ("rec", "city"), ("rec", "zip"), ("rec", "house"), ("recmiss", "city"), ("exact", "citymiss"), ("exact", "zipmiss"), ("exact", "allplace"), ("prefix", "allplace"),
    ("prec", "allplace"), ("first", "allplace"), ("cmp", "allplace"), ("addr_name", "exact"), ("addr_name", "house"), ("addr_name", "rec"), ("noname", "house"),
    ("noname", "street"), ("noname", "todayrr"), ("noname", "exact"), ("noname", "city"), ("noname", "rec"), ("noname", "prec"), ("noplace", "todayrr"),
    ("noplace", "exact"), ("noplace", "prec"), ("housemiss", "exact"), ("zipnear", "rec"), ("rec", "rec"), ("cmp", "cmp"), ("prec", "prec"), ("jw", "jw"),
    ("townin", "rec"), ("townin", "prec"), ("near", "rec"), ("county", "rec"), ("county", "exact"),
)


class NameHeld(NamedTuple):
    """How a name on record agrees with one reading of the typed name."""

    words: float = 0.0                                      # how much of the typed words it holds, by rarity ("rec")
    letters: float = 0.0                                    # the two names as letters ("cmp")
    rarest: float = 0.0                                     # how well it holds the rarest typed word, which is mostly the one that names the business


@dataclass(frozen=True)
class Weighed:
    """One name with its measures."""

    row: NameRow
    measures: dict[str, float]
    rough: float                                            # a plain sum, to choose the reading of the typed fields that fits this name
    place_before: int = 0                                   # the company's place on the list from before, from 1. 0 when it wasn't on it
    own: NameHeld = NameHeld()                              # how the name as it was typed agrees, without a town or a street put into it
    without_town: NameHeld | None = None                    # the same for the name without the town that stood in it, when there was one
    here: bool = False                                      # in the typed ZIP code, in the town of ANY reading, or at the typed house number and street. Such a company is never left out (in_order)

    @property
    def in_typed_place(self) -> bool:
        """The record names the typed ZIP code or, when none was typed, the typed town or county. Stricter than `here`, for deciding whether a stranger may join."""
        return bool(self.measures["zip"] or self.measures["zipmiss"] == 0 and (self.measures["city"] or self.measures["county"]))

    @property
    def values(self) -> list[float]:
        one = self.measures
        return [one[name] for name in MEASURES] + [one[a] * one[b] for a, b in TOGETHER]


class Measurer:
    """Measures names against one search. A chain's stores repeat their name, so each name is compared once."""

    def __init__(self, typed: Typed, rarity: Rarity, middles: dict[str, tuple[float, float]]):
        self.typed, self.rarity, self.middles = typed, rarity, middles
        self.readings = typed.readings or (Reading("", typed.town, "nothing"),)
        self.rarest = [self.rarest_word(words_of(reading.name)) for reading in self.readings]
        self.names: dict[tuple[int, str, str], dict[str, float]] = {}
        self.likeness = lru_cache(None)(word_likeness)      # for one search only: nothing that was typed stays in the app's memory

    def rarest_word(self, words: list[str]) -> str:
        """The word that fewest names hold. Not a number while there is another word: the number of a store is on few records."""
        return max([word for word in words if not HAS_A_DIGIT.search(word)] or words, key=self.rarity.of, default="")

    def name_held(self, at: int, row: NameRow, one: dict[str, float]) -> NameHeld:
        word, typed, there = self.rarest[at], words_of(self.readings[at].name), words_of(row.name_key)
        rarest = held([word], there, self.rarity, likeness=self.likeness)[0] if word else 0.0
        written_as_one = any(word in pair and "".join(pair) in there for pair in zip(typed, typed[1:]))      # QUILLFERN for "Quill Fern"
        return NameHeld(one["rec"], one["cmp"], 1.0 if one["exact"] or written_as_one else rarest)

    def name_measures(self, at: int, row: NameRow) -> dict[str, float]:
        known = self.names.get((at, row.name_key, row.name))
        if known is not None:
            return known
        reading, measures = self.readings[at], dict.fromkeys(MEASURES, 0.0)
        typed, there = words_of(reading.name), words_of(row.name_key)
        if typed:
            one, other = "".join(map(short, typed)), "".join(map(short, there))
            plain, plain_there = "".join(typed), "".join(there)
            in_key = set(row.name_key.split())
            endings = [word for word in re.sub(r"[^A-Z0-9 ]", "", row.name.upper()).split() if word not in in_key]
            measures["rec"], measures["recx"], measures["recmiss"] = held(typed, there, self.rarity, endings, self.likeness)
            measures["prec"], measures["precx"], _ = held(there, typed, self.rarity, likeness=self.likeness)
            measures["cmp"] = max(OSA.normalized_similarity(one, other), OSA.normalized_similarity(plain, plain_there))
            measures["jw"] = max(JaroWinkler.similarity(one, other), JaroWinkler.similarity(plain, plain_there))
            measures["full"] = fuzz.token_sort_ratio(" ".join(typed), " ".join(there)) / 100
            measures["exact"], measures["prefix"] = float(one == other), float(other.startswith(one))
            measures["first"] = self.likeness(typed[0], there[0]) if there else 0.0
            measures["swap"] = float(one != other and sorted(typed) == sorted(there))
        measures["town_split"], measures["in_name"], measures["addr_name"] = (float(reading.how == how) for how in (TOWN_SPLIT, MORE_IN_NAME, ADDRESS_AS_NAME))
        self.names[(at, row.name_key, row.name)] = measures
        return measures

    def of(self, row: NameRow, place_before: int = 0) -> Weighed:
        typed, best, own, without_town = self.typed, None, NameHeld(), None
        for at, reading in enumerate(self.readings):
            one = dict(self.name_measures(at, row))
            if reading.how == Reading._field_defaults["how"]:
                own = self.name_held(at, row, one)
            elif reading.how == TOWN_SPLIT:
                without_town = max(without_town or NameHeld(), self.name_held(at, row, one))
            town = reading.town
            if town and row.source == "c":
                one["county"] = float(row.town == county_or_town(town))
            elif town:
                one["city"] = float(row.town == town)
                one["cityfuzzy"] = float(not one["city"] and bool(row.town) and (JaroWinkler.similarity(town, row.town) > .92 or (len(town) > 4 and row.town.startswith(town)) or (len(row.town) > 4 and town.startswith(row.town))))
                one["townin"] = float(not one["city"] and set(town.split()) <= set(row.name_key.split()))
            one["citymiss"] = float(bool(town) and not (one["city"] or one["cityfuzzy"] or one["townin"] or one["county"]))
            one["noplace"] = float(not (typed.zip5 or town or typed.street))
            rough = (one["rec"] + one["prec"] + one["cmp"] + one["jw"] + .3 * one["exact"] - .1 * one["in_name"] - .15 * one["town_split"] - .1 * one["addr_name"]
                     + .5 * one["city"] + .3 * one["cityfuzzy"] + .3 * one["townin"] + .4 * one["county"])
            if best is None or rough > best[0]:
                best = (rough, one)
        rough, one = best
        on_street = street_likeness(typed.street, row.street) if typed.street else 0.0
        one["zip"] = float(bool(typed.zip5) and row.zip5 == typed.zip5)
        one["zipmiss"] = float(bool(typed.zip5) and not one["zip"])
        one["zipnear"] = float(bool(one["zipmiss"]) and (row.zip5 or "")[:3] == typed.zip5[:3])
        one["near"] = nearness(typed.middle, self.middles.get(row.zip5 or "")) if one["zipmiss"] or one["citymiss"] else 0.0
        one["street"], one["house"], one["housemiss"] = on_street, float(on_street >= .75), float(bool(typed.street) and on_street < .75)
        one["todayrr"] = 1 / place_before if place_before else 0.0
        one["noname"] = float(not typed.name)
        one["allplace"] = float(bool(one["city"] or one["zip"] or one["house"] or one["townin"] or one["county"]) and not one["zipmiss"] and not one["citymiss"])
        in_a_town = any(row.town == (county_or_town(reading.town) if row.source == "c" else reading.town) for reading in self.readings if reading.town)
        return Weighed(row, one, rough + .5 * one["zip"] + .3 * one["near"] + .7 * one["house"] + .4 * one["todayrr"], place_before, own, without_town, in_a_town or bool(one["zip"] or one["house"]))


def weigh(lookup: NameLookup, typed: Typed, before: list[NameRow] | None = None, order_before: list[str] | None = None) -> list[Weighed]:
    """Every name that was found, with its measures, the best by the rough sum first. None is left out here: only the whole sum can tell which ones matter.

    `order_before` is the document numbers of the list from before, and `before` their
    registered names: the rows of the ones that are not active come from there, because the
    lookup table holds active companies only.
    """
    order_before = (order_before or [])[:FROM_BEFORE]
    rows = find(lookup, typed, before or ())
    seen = set(rows)
    if order_before:
        rows += [row for row in lookup.of_companies(order_before) if row not in seen]
        have = {row.document_number for row in rows}
        wanted = set(order_before)
        rows += [row for row in before or [] if row.document_number in wanted and row.document_number not in have]
    if not rows:
        return []
    words = {word for row in rows for word in words_of(row.name_key)} | {word for reading in typed.readings for word in words_of(reading.name)}
    middles = lookup.middles(sorted({row.zip5 for row in rows if row.zip5}), "") if typed.middle else {}
    measurer = Measurer(typed, Rarity(lookup.names_with(sorted(words))), middles)
    places = {number: place for place, number in enumerate(order_before, start=1)}
    return sorted((measurer.of(row, places.get(row.document_number, 0)) for row in rows), key=by_rough_sum)


def by_rough_sum(one: Weighed) -> tuple:
    """The best first, and always in one order: a tie is settled by the record itself, never by the order the database answered in."""
    return -one.rough, one.row.document_number, one.row.source, one.row.record_id or ""


# --- The order -----------------------------------------------------------------------------------

WEIGHTS_FILE = Path(__file__).with_name("name_ranking_weights.json")


@lru_cache(1)
def weights() -> tuple[float, ...]:
    """The fitted weights, in the order of Weighed.values. A name that is missing or new in the file is an error, never a guess."""
    kept = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))["weights"]
    names = [*MEASURES, *("*".join(two) for two in TOGETHER)]
    if set(kept) != set(names):
        raise ValueError(f"{WEIGHTS_FILE.name} and MEASURES differ: {sorted(set(kept) ^ set(names))}")
    return tuple(kept[name] for name in names)


def score(one: Weighed, by: tuple[float, ...] | None = None) -> float:
    return sum(weight * value for weight, value in zip(weights() if by is None else by, one.values)) - (0 if one.row.active else NOT_ACTIVE)


def in_order(weighed: list[Weighed], by: tuple[float, ...] | None = None) -> list[Weighed]:
    """One name for each company, the best first: MOST_COMPANIES of them, and further down only companies of the list from before and ones with a record `here`.

    The score decides, in steps of a tenth. Among equals a registered name stands first,
    because it is the company's own record, then the list from before decides, and then the
    number. Whether a company fits what was typed is not judged here but where its card is made.
    """
    best: dict[str, tuple[tuple, Weighed]] = {}
    for one in weighed:
        number = one.row.document_number
        key = (-round(score(one, by), 1), one.row.source != "r", one.place_before or FROM_BEFORE + 1, number, one.row.source, one.row.record_id or "")
        if number not in best or key < best[number][0]:
            best[number] = (key, one)
    ranked = [one for _, one in sorted(best.values(), key=lambda pair: pair[0])]
    never_left_out = {one.row.document_number for one in weighed if one.here or one.place_before}
    return ranked[:MOST_COMPANIES] + [one for one in ranked[MOST_COMPANIES:] if one.row.document_number in never_left_out]


# --- Postgres ------------------------------------------------------------------------------------

LIKE_ENOUGH, LIKE_ENOUGH_ANYWHERE = 0.3, 0.55               # pg_trgm's similarity: how many of the three-letter pieces two names share
SHORT_NAME = 8                                              # letters. Shorter names share too few pieces, so they are compared letter by letter


@dataclass
class PostgresNameLookup:
    """The questions, asked of the lookup tables. Every value travels as a parameter, and nothing typed is ever part of the SQL."""

    conn: object
    AREA_FIRST = "coalesce(left(zip5, 3) = %s, false) desc"  # the first three digits are the post office's area. A limit then cuts the far ones
    sql: str = field(default=f"select {', '.join(ROW_COLUMNS)} from company_name_places where ", init=False)

    def rows(self, where: str, *values) -> list[NameRow]:
        return [NameRow(*row) for row in self.conn.execute(self.sql + where, values).fetchall()]

    def in_place(self, column: str, place: str, name_key: str) -> list[NameRow]:
        assert column in ("zip5", "town")                   # the one piece of these questions that is not a value
        letters = squeezed(name_key)
        found = self.rows(f"{column} = %s and name_key %% %s order by similarity(name_key, %s) desc, document_number, source, record_id limit 60", place, name_key, name_key)
        if len(letters) >= 4:
            found += self.rows(f"{column} = %s and squeezed %% %s order by similarity(squeezed, %s) desc, document_number, source, record_id limit 25", place, letters, letters)
        if len(letters) <= SHORT_NAME:
            starts = " and left(squeezed, 1) = any(%s)" if column == "town" else ""     # a town can hold tens of thousands of short names
            more = self.rows(f"{column} = %s and length(squeezed) <= {SHORT_NAME} and length(squeezed) between %s and %s{starts} order by document_number, source, record_id", place, len(letters) - 1, len(letters) + 1,
                             *([[letters[0], letters[1:2] or letters[0]]] if starts else []))
            found += [row for row in more if OSA.distance(squeezed(row.name_key), letters) <= (1 if len(letters) <= 5 else 2)]
        return found

    def nearby(self, middle: tuple[float, float], name_key: str) -> list[NameRow]:
        around = [zip5 for zip5, *position in self.conn.execute("select zip5, latitude, longitude from company_zip_middles order by zip5").fetchall() if miles_between(middle, tuple(position)) <= MILES]
        letters = squeezed(name_key)
        stores_first = "source <> 'p', document_number, source, record_id"      # a store stands where its record says. A trade name's mailing address can be its owner's home
        return (self.rows(f"zip5 = any(%s) and name_key %% %s order by similarity(name_key, %s) desc, {stores_first} limit 60", around, name_key, name_key)
                + self.rows(f"zip5 = any(%s) and squeezed %% %s order by similarity(squeezed, %s) desc, {stores_first} limit 40", around, letters, letters)) if around else []

    def anywhere(self, name_key: str, zip5: str) -> list[NameRow]:
        self.like_enough(LIKE_ENOUGH_ANYWHERE)
        try:
            return self.rows(f"name_key %% %s order by similarity(name_key, %s) desc, {self.AREA_FIRST}, document_number, source, record_id limit 60", name_key, name_key, zip5[:3])
        finally:
            self.like_enough(LIKE_ENOUGH)

    def like_enough(self, threshold: float) -> None:
        self.conn.execute("select set_config('pg_trgm.similarity_threshold', %s, false)", (str(threshold),))

    def exactly(self, squeezed: str, zip5: str) -> list[NameRow]:
        return self.rows(f"squeezed = %s order by {self.AREA_FIRST}, document_number, source, record_id limit 400", squeezed, zip5[:3])

    def any_named(self, squeezed: list[str]) -> bool:
        # Between the two bounds the index holds the names that begin with a spelling. They are capital letters and digits alone, so every collation puts them in the same order.
        return self.conn.execute(
            "select exists (select 1 from unnest(%s::text[]) as asked (name), lateral (select 1 from company_name_places"
            " where squeezed >= asked.name and squeezed <= asked.name || 'ZZZZZZ' and substr(squeezed, length(asked.name) + 1) ~ %s limit 1) as held)", (squeezed, f"^{AFTER_A_NAME}$")).fetchone()[0]

    def at_house(self, house_number: str, zip5: str, town: str, street: str, name_key: str) -> list[NameRow]:
        where, place = ("zip5 = %s", [zip5]) if zip5 else ("town = %s", [town]) if town else ("true", [])
        return self.rows(f"house_number = %s and {where} order by similarity(upper(street), %s) + similarity(name_key, %s) desc, document_number, source, record_id limit 1000", house_number, *place, street.upper(), name_key)

    def of_companies(self, document_numbers: list[str]) -> list[NameRow]:
        return self.rows("document_number = any(%s) order by document_number, source, record_id", document_numbers)

    def towns_among(self, keys: list[str]) -> set[str]:
        return {key for key, in self.conn.execute("select key from company_name_words where kind = 'town' and key = any(%s)", (keys,)).fetchall()}

    def names_with(self, words: list[str]) -> dict[str, int]:
        return dict(self.conn.execute("select key, names from company_name_words where kind = 'word' and key = any(%s)", (words,)).fetchall())

    def middles(self, zip_codes: list[str], town: str) -> dict[str, tuple[float, float]]:
        found = {zip5: (latitude, longitude) for zip5, latitude, longitude in
                 self.conn.execute("select zip5, latitude, longitude from company_zip_middles where zip5 = any(%s)", (zip_codes,)).fetchall()} if zip_codes else {}
        return found or (PostgresPlaces(self.conn).middles([], town) if town else {})       # of the stores in the town: its names on record are hundreds of thousands in a large city

    def trade_names(self, registrations: list[tuple[str, str]]) -> list[TradeName]:
        """The full rows of these (document number, registration number) pairs, each with its source. One that had run out when the state's list was read is no name to show (decision d51)."""
        rows = self.conn.execute(
            f"select {', '.join(TRADE_NAME_COLUMNS)} from company_trade_names join unnest(%s::text[], %s::text[]) as asked (document_number, registration_number) "
            "using (document_number, registration_number) where status = 'active' and expiration_date >= (fetched_at at time zone 'UTC')::date", ([number for number, _ in registrations], [registration for _, registration in registrations]))
        return [trade_name_from_row(row) for row in rows.fetchall()]
