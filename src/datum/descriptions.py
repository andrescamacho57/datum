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
     does, only a code that counties rarely get wrong is believed, for a business that customers
     walk into (WALK_IN) or that has ten records with that code. How often a code is right was
     measured on every account whose name states a trade: business_kinds.csv has, for each code,
     how many of those names there are and in how many a word fits. The sentence then says less, too: "The county tax record lists it as a bar or
     nightclub" (Description.name_agrees).
  3. Two thirds of all the company's records say the same. One that says something else, or too little, counts against it.
     After a search for one of its trade names, only the records under that name count.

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
from datum.places import BRAND_TAX_OFFICE, TaxRecord, on_typed_street

HERE = Path(__file__).resolve().parent
MOST_AGREE = 2 / 3                          # the share of a company's records that have to say the same
ENOUGH_NAMES, NAMES_FIT = 60, 0.94          # when a code is believed on its own: this many names that state a trade carry it, and this share of them states a trade that fits
WALK_IN = ("4411", "62", "721", "722", "8111")   # ... and the code is of vehicle dealers, health and child care, lodging, food and drink, or auto repair. Of the others, 1 in 4 or so was wrong when checked on the web (docs/access/tax-roll.md)
MANY_RECORDS, BRAND_AGREES = 10, 0.9        # how many records have to carry a brand's name, and the share of them that has to say the same
NOT_THE_BRAND = {"PLAZA", "PROPERTIES", "REALTY", "HOLDINGS", "LEASING", "LAND", "BUILDING"}   # behind a brand's name these name something else: PLANET FITNESS PLAZA is a shopping center
BEHIND_A_BRAND = {"AT", "OF", "IN", "STORE", "NO", "RESTAURANT", "RESTAURANTS", "FRANCHISEE", "FL", "FLORIDA", "NORTH", "SOUTH", "EAST", "WEST", "CENTRAL", "DOWNTOWN", "MIDTOWN"}   # ... and these say which store it is
ENDS_OF_PLACES = {"PARK", "BEACH", "MALL", "AIRPORT", "BLVD", "ROAD", "RD", "HWY", "CROSSING", "WALK", "COMMONS", "SPRINGS", "HARBOR", "ISLAND", "VILLAGE", "VILLAGES"}   # ... as does a last word like the one of BARTRAM PARK
RESTAURANT = "722511"                       # the code whose words stand for every kind of restaurant
RESTAURANT_CODES = ("72251", "7222")        # 7222 is Florida's own list of franchises
LICENSED_TRADES = (                         # DBPR's codes for a kind of contractor license (certified, registered), the trade in everyday words, and the beginning of its code on the county's list
    (("CGC", "RG"), "general", "236"), (("CBC", "RB"), "building", "236"), (("CRC", "RR"), "residential", "236"), (("CCC", "RC"), "roofing", "238160"),
    (("CFC", "RF"), "plumbing", "238220"), (("CAC", "RA"), "air conditioning", "238220"), (("CMC", "RM"), "mechanical", "238220"), (("CPC", "RP"), "pool and spa", "238990"),
    (("CUC", "RU"), "underground utility", "2371"), (("CVC", "RV"), "solar", "238220"),
)
FITS_A_CONTRACTOR = ("23", "42", "4441", "4491", "53", "5413", "5415", "5416", "5616", "5617", "5629", "8113", "8114", "33", "3219", "4599", "2211", "517", "4841", "4842", "5324")   # a business of these kinds can hold a contractor license. A restaurant with one is two businesses under one name
WIDER_LICENSES = ("general", "building", "residential")   # each may do the work of the ones after it, so only the first is named


@dataclass(frozen=True)
class Kind:
    """What one kind of business is called."""

    one: str                                # "a dental practice"
    many: str                               # "dental practices". "" for a firm, which is one business wherever it works
    official_title: str                     # the code's title in the official list, for the report
    often_right: bool = False               # whether counties rarely get the code wrong
    stands_alone: bool = False              # whether it is believed when the name says nothing: it is often right, and of a business that customers walk into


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
    several: bool = False                   # whether they say it of places in more than one town
    records: int = 1                        # how many of the company's records say it
    trade_name: str = ""                    # the active trade name on the record, when it is not the registered name
    name_agrees: bool = False               # whether the record's name or the company's says the same as the code. The page says "is" only then
    brand_records: int = 0                  # how many records of other stores with the same name say it. 0 when the record is the company's own


@lru_cache
def kinds() -> dict[str, Kind]:
    with open(HERE / "business_kinds.csv", newline="", encoding="utf-8") as file:
        return {
            row["code"]: Kind(row["one"], row["many"], row["official_title"], often_right, often_right and row["code"].startswith(WALK_IN))
            for row in csv.DictReader(file) for often_right in [int(row["names_checked"]) >= ENOUGH_NAMES and int(row["names_that_fit"]) >= NAMES_FIT * int(row["names_checked"])]
        }


@lru_cache
def name_words() -> tuple[NameWords, ...]:
    with open(HERE / "business_words.csv", newline="", encoding="utf-8") as file:
        return tuple(NameWords(tuple(row["words"].split("|")), tuple(row["codes"].split()), tuple(row["also"].split()), row["one"], row["many"], tuple(row["only_for"].split())) for row in csv.DictReader(file))


@lru_cache(maxsize=4096)
def said_by_name(name: str) -> tuple[NameWords, ...]:
    """What the words of a name say about its business. Empty for a name that says nothing, like SINSATIONS.
    A longer phrase speaks for its words: AUTO REPAIR is not also AUTO, which could be a dealer."""
    plain = f" {' '.join(re.findall('[A-Z0-9]+', name.upper().replace(chr(39), '')))} "
    found = {words for line in name_words() for words in line.words if f" {words} " in plain}
    found -= {words for words in found if any(words != longer and f" {words} " in f" {longer} " for longer in found)}
    return tuple(line for line in name_words() if found & set(line.words))


def told_by_names(names: Iterable[str], code: str) -> bool | None:
    """Do the names say the same business as the code? True and False, and None when they leave it open.

    The first name that says anything decides, so the name on the record goes first. All its words count: ELECTRICAL
    CONTRACTORS is no building finishing contractor, though a contractor could be one. Words without any code mean that a
    page says nothing, whichever of the names has them: those like BEHAVIORAL are about a person's health, and those like
    INSURANCE COMPANY are an insurer's, whose offices counties list as insurance agencies.
    """
    names = tuple(names)
    if any(not line.codes and not line.also for name in names for line in said_by_name(name)):
        return False
    for name in names:
        if said := said_by_name(name):
            if not all(code.startswith(line.codes + line.also) for line in said):
                return False
            return any(code.startswith(line.codes) for line in said) or None
    return None


def kind_of(names: tuple[str, ...], code: str, believed: bool = False) -> Kind | None:
    """What the code and the names say together, or None when the code says too little or they disagree. `believed` is True when more than this one record says it, so that a name that says nothing is enough."""
    kind = kinds().get(code)
    told = told_by_names(names, code)
    if kind is None or told is False or told is None and not (kind.stands_alone or believed):
        return None
    for line in said_by_name(names[0]):     # of the record's own name alone: a restaurant of AL'S PIZZA PARTNERS under another sign may serve no pizza
        if line.one and code.startswith(line.only_for):
            return replace(kind, one=line.one, many=line.many)
    return kind


def often_right(code: str) -> bool:
    """Whether counties rarely get this code wrong. One that they do is wrong ten times over: ten accounts of one manufacturer list it as an office equipment rental company."""
    return code in kinds() and kinds()[code].often_right


def licensed_trades(occupation_codes: Iterable[str]) -> list[str]:
    """The trades of a company's contractor licenses, of the three widest kinds only the first."""
    codes = set(occupation_codes)
    trades = [trade for both, trade, _ in LICENSED_TRADES if codes & set(both)]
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

    A link that rests on the address of the tax bill alone is left out (ruling R41): "this
    company runs restaurants" may not be said of restaurants that another company may run.
    """
    own_names = {core_key(entity_name), *map(core_key, trade_names)}
    return [record for record in records if record.document_number and record.matched_on != BRAND_TAX_OFFICE or (core_key(record.place_name) in own_names and street and on_typed_street([record.street], street))]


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


def in_several_towns(records: list[TaxRecord]) -> bool:
    """Whether the records stand at two addresses or more in two towns or more. Only then does the page say that a company runs several places:
    in one town, 28 and 30 of a street can be two doors of one hotel, and one street can be written in two ways."""
    return len({record.city for record in records if record.city}) > 1 and len({record.street.split(" ")[0] for record in records}) > 1


def contracts(occupation_codes: Iterable[str], names: Iterable[str], records: list[TaxRecord]) -> bool:
    """Whether a contractor license may say what a company is. It says what a company may do: a chain of truck stops, a maker of electronics or a college can hold one too.
    So every name that states a trade has to state the license's, and so does every tax record, except one whose code is too vague to say anything."""
    trades = tuple(code for both, _, code in LICENSED_TRADES if set(occupation_codes) & set(both))
    return (all(not said_by_name(name) or any(told_by_names((name,), f"{code:0<6}") for code in trades) for name in names)
            and all(record.industry_code.startswith((*trades, "99")) or record.industry_code.startswith("23") and record.industry_code not in kinds() for record in records))


def names_a_store(behind: str, records: list[TaxRecord]) -> bool:
    """Whether the words behind a brand's name say which store it is: a number, a town or county where the brand has stores, or a place like BARTRAM PARK. FIVE GUYS PREMIER ROTTWEILERS is no restaurant."""
    towns = {word for record in records for word in re.findall("[A-Z]+", f"{record.city or ''} {record.county}".upper())}
    words = behind.split()
    return not words or words[-1] in ENDS_OF_PLACES or all(word.isdigit() or word in BEHIND_A_BRAND or word in towns for word in words)


def titled(kind: Kind, record: TaxRecord) -> Kind:
    """The kind with the official title of the cited record's own code: "a restaurant" can stand for records with several codes."""
    return replace(kind, official_title=kinds()[record.industry_code].official_title)


def describe(entity_name: str, trade_names: Iterable[str], records: Iterable[TaxRecord], matched_trade_name: str = "", occupation_codes: Iterable[str] = ()) -> Description | None:
    """What the company's own records and its contractor licenses say it is, or None. The records under the trade name that was searched for go before the others."""
    active = {core_key(name): name for name in trade_names if core_key(name) != core_key(entity_name)}
    trade = licensed_trade(occupation_codes)
    every = list(records)
    many = Counter(record.industry_code for record in every)
    records = [record for record in every if matched_trade_name and core_key(record.place_name) == core_key(matched_trade_name)] or every
    said = [(record, kind) for record in records if (kind := kind_of((record.place_name, entity_name), record.industry_code, many[record.industry_code] >= MANY_RECORDS and often_right(record.industry_code)))]
    if not said:
        return Description(trade, name_agrees=True) if trade and contracts(occupation_codes, (entity_name, *active.values()), every) else None
    if trade and not any(record.industry_code.startswith(FITS_A_CONTRACTOR) for record, _ in said):
        return None                         # a restaurant with a roofing license: one of the two is not what the company does
    kind = most_say([kind for _, kind in said], len(records), MOST_AGREE)
    if kind is None:
        return None
    agreeing = [record for record, said_kind in said if says(said_kind, kind)]
    record = min(agreeing, key=lambda one: (core_key(one.place_name) not in active, one.place_id))
    if told_by_names((matched_trade_name,), record.industry_code) is False:
        return None                         # no record is under the trade name that was searched for, and that name says another trade than the records do
    trade_name = active.get(core_key(record.place_name), "")
    if core_key(trade_name) != core_key(matched_trade_name) and len({core_key(one.place_name) for one in agreeing}) > 1:
        trade_name = ""                     # the name of one of its places is not the name it runs them all under
    return Description(
        titled(kind, record), record, several=in_several_towns(agreeing), records=len(agreeing),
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
        if not said_by_name(key) and (" " not in key or not names_a_store(behind, found)):
            return None                     # HAMPTON INN says itself what it is, whatever follows. FIVE GUYS doesn't, and one word like REBEL can be anybody's
        said = [(record, kind) for record in found if (kind := kind_of((record.place_name,), record.industry_code, believed=True))]
        kind = most_say([kind for _, kind in said], len(found), BRAND_AGREES)
        if kind is None or any(told_by_names((behind, entity_name), record.industry_code) is False for record, _ in said):
            return None
        agreeing = [record for record, said_kind in said if says(said_kind, kind)]
        record = min(agreeing, key=lambda one: (len(one.place_name), one.place_id))
        return Description(titled(kind, record), record, trade_name=trade_name, brand_records=len(agreeing))
    return None
