"""descriptions.py: one plain sentence on what a company is, such as "This company is a dental practice, according to its county tax record."

    the company's tax records ─┐
    records at its own address ┼──▶ describe() ──▶ Description ──▶ the card and the report
    its contractor licenses   ─┘

The sentence is never written by a model and never guessed. Every county's property appraiser
gives a business tax account a code for the kind of business it is (NAICS, the standard list of
kinds of business). business_kinds.csv puts each code into everyday words, never narrower than
the code's official title. A code that says little, such as "all other services", has no line
there, and neither has one that a page should not say about a company, so those give no sentence.

A code can be wrong. So a sentence needs all of these, and without one of them there is none:
  1. The record is the company's: the link is CONFIRMED, or the record stands at the company's
     own principal address under its registered name or an active trade name (own_records).
  2. The name and the code don't disagree. SMITH ROOFING with the code of a restaurant gives no
     sentence (business_words.csv, told_by_names). When the name leaves it open, as SINSATIONS
     does, only a code that counties rarely get wrong is believed, or one that ten records of the
     same business give. That was measured on every account whose name states a trade:
     business_kinds.csv has, for each code, how many of those names there are and how many fit.
     The sentence then says less, too: "County tax records list it as a bar or nightclub"
     (Description.name_agrees).
  3. Two thirds of all the company's records say the same. One that says something else, or too little, counts against it.

A company without such a record can still be registered to trade under a brand, as a franchise
is. Then the records of the brand's other stores say what it is (describe_brand).
"""

import csv                                  # the two lists of words
import re                                   # takes a name apart into words
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from datum.name_lookup import core_key
from datum.places import TaxRecord, on_typed_street

HERE = Path(__file__).resolve().parent
MOST_AGREE = 2 / 3                          # the share of a company's records that have to say the same
ENOUGH_NAMES, NAMES_FIT = 60, 0.94          # when a code is believed on its own: this many names that state a trade carry it, and this share of them states a trade that fits
MANY_RECORDS, BRAND_AGREES = 10, 0.9        # how many records have to carry a brand's name, and the share of them that has to say the same
ONE_BLOCK = 100                             # house numbers of one road that are this close may be one place
NOT_THE_BRAND = {"PLAZA", "PROPERTIES", "REALTY", "HOLDINGS", "LEASING", "LAND", "BUILDING"}   # behind a brand's name these name something else: PLANET FITNESS PLAZA is a shopping center
RESTAURANT = "722511"                       # the code whose words stand for every kind of restaurant
RESTAURANT_CODES = ("72251", "7222")        # 7222 is Florida's own list of franchises
LICENSED_TRADES = (                         # DBPR's codes for a kind of contractor license (certified, registered), and the trade in everyday words
    (("CGC", "RG"), "general"), (("CBC", "RB"), "building"), (("CRC", "RR"), "residential"), (("CCC", "RC"), "roofing"),
    (("CFC", "RF"), "plumbing"), (("CAC", "RA"), "air conditioning"), (("CMC", "RM"), "mechanical"), (("CPC", "RP"), "pool and spa"),
    (("CUC", "RU"), "underground utility"), (("CVC", "RV"), "solar"),
)
WIDER_LICENSES = ("general", "building", "residential")   # each may do the work of the ones after it, so only the first is named
FITS_A_CONTRACTOR = ("23", "42", "4441", "4491", "53", "5413", "5415", "5416", "5616", "5617", "5629", "8113", "8114", "33", "3219", "4599", "2211", "517", "4841", "4842", "5324")


@dataclass(frozen=True)
class Kind:
    """What one kind of business is called."""

    one: str                                # "a dental practice"
    many: str                               # "dental practices". "" for a firm, which is one business wherever it works
    official_title: str                     # the code's title in the official list, for the report
    stands_alone: bool = False              # whether the code is believed when the name says nothing


@dataclass(frozen=True)
class NameWords:
    """Words of a name that say what a business does, and the codes that fit them."""

    words: tuple[str, ...]
    codes: tuple[str, ...]                  # beginnings of the codes that say the same as the words
    also: tuple[str, ...]                   # of codes that don't, and that a business with this name can have all the same: LUMBER on a wholesaler
    one: str                                # what the name and the code say together: PIZZA in the name of a restaurant is "a pizza restaurant". "" for most
    many: str
    only_for: tuple[str, ...]


@dataclass(frozen=True)
class Description:
    """What the sentence is made of, and the record it is read from."""

    kind: Kind
    record: TaxRecord | None = None         # None when it is read from the company's contractor licenses, which the page has already
    towns: tuple[str, ...] = ()             # where the records that say it are: a city, or a county for a place outside every city
    places: int = 0                         # how many addresses say it, counted by house number: 1 when in doubt
    records: int = 1                        # how many of the company's records say it
    trade_name: str = ""                    # the active trade name on the record, when it is not the registered name
    name_agrees: bool = False               # whether the record's name or the company's says the same as the code. The page says "is" only then
    brand_records: int = 0                  # how many records of other stores with the same name say it. 0 when the record is the company's own


@lru_cache
def kinds() -> dict[str, Kind]:
    with open(HERE / "business_kinds.csv", newline="", encoding="utf-8") as file:
        return {
            row["code"]: Kind(row["one"], row["many"], row["official_title"], int(row["names_checked"]) >= ENOUGH_NAMES and int(row["names_that_fit"]) >= NAMES_FIT * int(row["names_checked"]))
            for row in csv.DictReader(file)
        }


@lru_cache
def name_words() -> tuple[NameWords, ...]:
    with open(HERE / "business_words.csv", newline="", encoding="utf-8") as file:
        return tuple(NameWords(tuple(row["words"].split("|")), tuple(row["codes"].split()), tuple(row["also"].split()), row["one"], row["many"], tuple(row["only_for"].split())) for row in csv.DictReader(file))


@lru_cache(maxsize=4096)
def said_by_name(name: str) -> tuple[NameWords, ...]:
    """What the words of a name say about its business. Empty for a name that says nothing, like SINSATIONS."""
    plain = f" {' '.join(re.findall('[A-Z0-9]+', name.upper().replace(chr(39), '')))} "
    return tuple(line for line in name_words() if any(f" {words} " in plain for words in line.words))


def told_by_names(names: Iterable[str], code: str) -> bool | None:
    """Do the names say the same business as the code? True and False, and None when they leave it open.

    The first name that says anything decides, so the name on the record goes first. Words without any code mean that a
    page says nothing, whichever of the names has them: those like BEHAVIORAL are about a person's health, and those like
    INSURANCE COMPANY are an insurer's, whose offices counties list as insurance agencies.
    """
    names = tuple(names)
    if any(not line.codes and not line.also for name in names for line in said_by_name(name)):
        return False
    for name in names:
        if said := said_by_name(name):
            if any(code.startswith(line.codes) for line in said):
                return True
            return None if any(code.startswith(line.also) for line in said) else False
    return None


def kind_of(names: tuple[str, ...], code: str, many_records: bool = False) -> Kind | None:
    """What the code and the names say together, or None when the code says too little or they disagree. `many_records` is True when MANY_RECORDS or more speak for one business, which a slip in one county can't make."""
    kind = kinds().get(code)
    told = told_by_names(names, code)
    if kind is None or told is False or told is None and not (kind.stands_alone or many_records):
        return None
    for line in said_by_name(names[0]):     # of the record's own name alone: a restaurant of AL'S PIZZA PARTNERS under another sign may serve no pizza
        if line.one and code.startswith(line.only_for):
            return Kind(line.one, line.many, kind.official_title, kind.stands_alone)
    return kind


def licensed_trades(occupation_codes: Iterable[str]) -> list[str]:
    """The trades of a company's contractor licenses, of the three widest kinds only the first."""
    codes = set(occupation_codes)
    trades = [trade for both, trade in LICENSED_TRADES if codes & set(both)]
    return trades[:1] + [trade for trade in trades[1:] if trade not in WIDER_LICENSES]


def licensed_trade(occupation_codes: Iterable[str]) -> Kind | None:
    """What a company's contractor licenses call it: "a roofing and plumbing contractor". None for no license, or for a kind DBPR's file gives no words for."""
    trades = licensed_trades(occupation_codes)
    if not trades:
        return None
    joined = " and ".join(filter(None, (", ".join(trades[:-1]), trades[-1])))
    return Kind(f"{'an' if joined[0] in 'aeiou' else 'a'} {joined} contractor", "", "")


def own_records(records: Iterable[TaxRecord], entity_name: str, street: str | None, trade_names: Iterable[str]) -> list[TaxRecord]:
    """The records that are the company's: those with a CONFIRMED link, and those at its principal address under its registered name or an active trade name.

    The second kind is how SINSATIONS is found. The county writes its owner's name in a way
    that no rule links to the register, but the sign, the house number, the street and the ZIP
    code are the company's own. It describes the company here and links nothing anywhere else.
    """
    own_names = {core_key(entity_name), *map(core_key, trade_names)}
    return [record for record in records if record.document_number or (core_key(record.place_name) in own_names and street and on_typed_street([record.street], street))]


def most_say(kinds_said: list[Kind], records: int, share: float) -> Kind | None:
    """What at least this share of so many records say, those that say nothing among them. Restaurants that differ only in their food are "a restaurant" together."""
    if not kinds_said:
        return None
    kind, count = Counter(kinds_said).most_common(1)[0]
    if count / records >= share:
        return kind
    plain = kinds()[RESTAURANT]
    return plain if sum(kind.official_title in food_titles() for kind in kinds_said) / records >= share else None


def says(said_kind: Kind, kind: Kind) -> bool:
    """Whether a record's kind is a case of the one that most records say."""
    return said_kind == kind or kind == kinds()[RESTAURANT] and said_kind.official_title in food_titles()


@lru_cache
def food_titles() -> frozenset[str]:
    return frozenset(kind.official_title for code, kind in kinds().items() if code.startswith(RESTAURANT_CODES))


def addresses(records: list[TaxRecord]) -> int:
    """How many places these records are at, and too few when in doubt: 2520 N DIXIE FWY and 2520 N DIXIE FREEWAY are one, and so are 127 and 131 of one road, which can be two doors of one building."""
    places: list[tuple[int, set[str], str]] = []
    for record in records:
        number, *road = re.findall("[A-Z0-9]+", record.street.upper()) or [""]
        number, road = int("0" + re.sub("[^0-9]", "", number)), set(road)
        city = record.city or ""
        if not any(number == other or abs(number - other) <= ONE_BLOCK and any(len(word) > 2 for word in road & its_road) and (city == its_city or not (city and its_city)) for other, its_road, its_city in places):
            places.append((number, road, city))
    return len(places)


def titled(kind: Kind, record: TaxRecord) -> Kind:
    """The kind with the official title of the cited record's own code: "a restaurant" can stand for records with several codes."""
    return replace(kind, official_title=kinds()[record.industry_code].official_title)


def describe(entity_name: str, trade_names: Iterable[str], records: Iterable[TaxRecord], matched_trade_name: str = "", occupation_codes: Iterable[str] = ()) -> Description | None:
    """What the company's own records and its contractor licenses say it is, or None. The records under the trade name that was searched for go before the others."""
    active = {core_key(name): name for name in trade_names if core_key(name) != core_key(entity_name)}
    trade = licensed_trade(occupation_codes)
    records = list(records)
    many = Counter(record.industry_code for record in records)
    records = [record for record in records if matched_trade_name and core_key(record.place_name) == core_key(matched_trade_name)] or records
    said = [(record, kind) for record in records if (kind := kind_of((record.place_name, entity_name), record.industry_code, many[record.industry_code] >= MANY_RECORDS))]
    if not said:
        return Description(trade, name_agrees=True) if trade else None
    if trade and not any(record.industry_code.startswith(FITS_A_CONTRACTOR) for record, _ in said):
        return None                         # a restaurant with a roofing license: one of the two is not what the company does
    kind = most_say([kind for _, kind in said], len(records), MOST_AGREE)
    if kind is None:
        return None
    agreeing = [record for record, said_kind in said if says(said_kind, kind)]
    record = min(agreeing, key=lambda one: (core_key(one.place_name) not in active, one.place_id))
    trade_name = active.get(core_key(record.place_name), "")
    if core_key(trade_name) != core_key(matched_trade_name) and len({core_key(one.place_name) for one in agreeing}) > 1:
        trade_name = ""                     # the name of one of its places is not the name it runs them all under
    return Description(
        titled(kind, record), record, towns=tuple(sorted({one.city or f"{one.county} County" for one in agreeing})), places=addresses(agreeing), records=len(agreeing),
        trade_name=trade_name, name_agrees=bool(told_by_names((record.place_name, entity_name), record.industry_code)),
    )


def brand_keys(trade_name: str) -> list[str]:
    """The trade name and its shorter beginnings of two words or more, the longest first: CHICK-FIL-A BARTRAM PARK is a CHICK FIL A."""
    words = core_key(trade_name).split()
    return [" ".join(words[:end]) for end in range(len(words), 0, -1) if end == len(words) or end >= 2]


def describe_brand(entity_name: str, trade_name: str, records: Iterable[TaxRecord]) -> Description | None:
    """What the stores of a brand are, for a company that is registered to trade under it and has no tax record of its own.

    At least MANY_RECORDS records carry the brand's very name, nine in ten of them say the same, and nothing in the
    company's own two names says otherwise: PURA VIDA PAINTING is no restaurant, though the stores called PURA VIDA are.
    """
    by_name: dict[str, list[TaxRecord]] = {}
    for record in records:
        by_name.setdefault(core_key(record.place_name), []).append(record)
    for key in brand_keys(trade_name):
        behind = core_key(trade_name)[len(key):]
        if NOT_THE_BRAND & set(behind.split()):
            return None
        found = by_name.get(key, [])
        if len(found) < MANY_RECORDS or len({record.document_number for record in found}) == 1 and found[0].document_number:
            continue                        # too few, or the places of one company, which are its own and no brand's
        said = [(record, kind) for record in found if (kind := kind_of((record.place_name,), record.industry_code, many_records=True))]
        kind = most_say([kind for _, kind in said], len(found), BRAND_AGREES)
        if kind is None or any(told_by_names((behind, entity_name), record.industry_code) is False for record, _ in said):
            return None
        agreeing = [record for record, said_kind in said if says(said_kind, kind)]
        record = min(agreeing, key=lambda one: (len(one.place_name), one.place_id))
        return Description(titled(kind, record), record, trade_name=trade_name, brand_records=len(agreeing))
    return None
