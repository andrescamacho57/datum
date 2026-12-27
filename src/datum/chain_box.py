"""chain_box.py: the box above the list for a chain whose shops in the typed city name no company (decision d67).

    "Hertz Ocala" ──▶ ways_to_split() ──▶ the records: do shops called HERTZ in Ocala name no company?
                                     ──▶ the register: is ONE active company registered under that name?

The search can't put such a chain in front: no record says that the shops are its own, and its
office is in another city. So a small company in Ocala with a longer name led the list. The box
shows what is on record, the shops and the one company of that name, and the list under it keeps
its order. Two rules that moved the chain inside the list were dropped on Dec 27, 2026, because
each let a stranger pass the right company in some search.

What was typed is compared and never kept (rule W6): nothing here is cached.
"""

import time
from collections.abc import Iterable
from dataclasses import dataclass

from datum.name_lookup import core_key, town_key
from datum.places import Place, PlacesBackend, Sign, Site, letters_of, merge, road_on_record
from datum.roads import LEADS_TO_IT, ROAD_SECONDS
from datum.search import FILLER_WORDS, Company, everyone_by_that_name, name_key, typed_words

MOST_TOWN_WORDS = 4                                         # LAUDERDALE BY THE SEA


@dataclass(frozen=True)
class ChainBox:
    """What the box shows, and who makes it needless."""

    name: str                                               # the chain's name as it was typed, without the city
    city: str
    shops: tuple[Site, ...]                                 # in that city, by exactly that name, and their records name no company
    company: Company                                        # the one active company registered under that name
    by_that_name: frozenset[str]                            # every company registered or trading under the name itself, or under the name and the city, or with a location called that in the city. With one of them first on the list, the page needs no box


def ways_to_split(text: str) -> list[tuple[str, str]]:
    """Every way to read the end of `text` as a city, the longest city first: PUBLIX and WEST PALM BEACH before PUBLIX WEST and PALM BEACH."""
    words, ways = text.split(), []
    for size in range(min(MOST_TOWN_WORDS, len(words) - 1), 0, -1):
        town, front = " ".join(words[-size:]).strip(".,;:-"), words[:-size]
        if name_key(words[-size]) in LEADS_TO_IT | {""} or not name_key(town) or any(map(str.isdigit, town)):
            continue
        while front and name_key(front[-1]) in LEADS_TO_IT | {""}:      # "publix IN ocala"
            front.pop()
        name = " ".join(front).rstrip(",;:-")
        if any(word not in FILLER_WORDS and any(map(str.isalpha, word)) for word in typed_words(name_key(name))):
            ways.append((name, town))
    return ways


def spelled(text: str) -> str:
    """A name in capital letters without its legal ending and spaces, with FORT and FT as one word and ST and SAINT too."""
    return letters_of(town_key(core_key(text)))


def at_one_address(one: Place, other: Place) -> bool:
    """Whether two records can be of one address: the house number and the road agree, and no ZIP code or town tells them apart."""
    here, there = road_on_record(one.street), road_on_record(other.street)
    if not (here.number == there.number and here.whole.agrees(there.whole) if here.number else one.street == other.street):
        return False
    if one.zip5 and one.zip5 == other.zip5:
        return True
    return town_key(one.city) == town_key(other.city) if one.city and other.city else not (one.zip5 and other.zip5)


def chain_box(search_backend, places_backend: PlacesBackend, business_name: str, city: str = "", street: str = "", listed: Iterable[Company] = ()) -> ChainBox | None:
    """The box for these typed words, or None when the records don't bear one out. A typed street says more than a name, so then there is none.

    `listed` is every company the search found. AUTO ZONE LLC is among them for a typed AutoZone, and the question by words doesn't bring it back.
    """
    if street.strip():
        return None
    began = time.monotonic()
    for name, town in [(business_name, city)] if city.strip() else ways_to_split(business_name):
        if time.monotonic() - began > ROAD_SECONDS:
            return None
        sign = Sign.read(name)
        if not sign.words or not letters_of(name):
            continue
        named = places_backend.named(list(sign.words), town, "")
        in_town = [place for place in named if town_key(place.city or "") == town_key(town)]
        by_the_name = [place for place in in_town if spelled(name) in (spelled(place.place_name), spelled(place.name_key))]     # name_key has no store number
        shops = [site for site in merge(by_the_name) if not site.document_number]
        if not shops or time.monotonic() - began > ROAD_SECONDS:
            continue
        everyone = []
        for spelling in dict.fromkeys((name, letters_of(name))):    # asked after the shops, because it is the slow question. AUTO ZONE can be AUTOZONE in another name
            found = everyone_by_that_name(search_backend, spelling)
            if found is None:                               # too many hold the words
                return None
            everyone += found
        namesakes = {company.document_number: company for company in (*(company for company, _ in everyone), *listed) if company.status_code == "A" and spelled(company.entity_name) == spelled(name)}
        if len(namesakes) != 1:
            return None
        (number, company), = namesakes.items()
        # Another record of the chain, or another one by the name, can say whose the shop at that address is.
        numbers = {road_on_record(record.street).number for site in shops for record in site.records}      # a chain can have thousands of records, and only those with one of these house numbers are compared
        settled = [place for place in (*named, *places_backend.of_companies([number], town, "")) if place.document_number and road_on_record(place.street).number in numbers]
        shops = tuple(site for site in shops if not any(at_one_address(record, place) for record in site.records for place in settled))
        if not shops:
            return None
        same = set(map(spelled, (business_name, name, f"{name} {town}", f"{name} of {town}", f"{town} {name}")))
        by_that_name = {company.document_number for company, trade in everyone if {spelled(company.entity_name), spelled(trade.trade_name) if trade else ""} & same}
        located = {place.document_number for place in in_town if place.document_number and {spelled(place.place_name), spelled(place.name_key)} & same}
        return ChainBox(name, town, shops, company, frozenset(by_that_name | located))
    return None
