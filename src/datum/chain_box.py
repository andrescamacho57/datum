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
from dataclasses import dataclass

from datum.name_lookup import town_key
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
    by_that_name: frozenset[str]                            # every company that goes by the name itself, or by the name and the city. With one of them first on the list, the page needs no box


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


def where(site: Site) -> tuple:
    """The house number and the road of a location, as they are compared."""
    road = road_on_record(site.records[0].street)
    return road.number, road.whole.name or site.records[0].street


def chain_box(search_backend, places_backend: PlacesBackend, business_name: str, city: str = "", street: str = "") -> ChainBox | None:
    """The box for these typed words, or None when the records don't bear one out. A typed street says more than a name, so then there is none."""
    if street.strip():
        return None
    began = time.monotonic()
    for name, town in [(business_name, city)] if city.strip() else ways_to_split(business_name):
        if time.monotonic() - began > ROAD_SECONDS:
            return None
        sign = Sign.read(name)
        if not sign.words or not letters_of(name):
            continue

        def by_the_name(place: Place) -> bool:              # name_key has no store number
            return letters_of(name) in (letters_of(place.place_name), letters_of(place.name_key))
        in_town = merge([place for place in places_backend.named(list(sign.words), town, "") if town_key(place.city or "") == town_key(town)])
        shops = [site for site in in_town if any(map(by_the_name, site.records))]
        settled = {where(site) for site in in_town if site.document_number}      # another record can name the company at the same address, and merge() keeps the two apart
        nobodys = tuple(site for site in shops if not site.document_number and where(site) not in settled)
        if not nobodys:
            continue
        everyone = everyone_by_that_name(search_backend, name)      # asked last, because it is the slow question. None when too many hold the words
        namesakes = {company.document_number: company for company, _ in everyone or () if company.status_code == "A" and letters_of(company.entity_name) == letters_of(name)}
        if len(namesakes) != 1:
            return None
        same = set(map(letters_of, (name, f"{name} {town}", f"{name} of {town}", f"{town} {name}")))
        by_that_name = {company.document_number for company, trade in everyone if {letters_of(company.entity_name), letters_of(trade.trade_name if trade else "")} & same}
        return ChainBox(name, town, nobodys, *namesakes.values(), frozenset(by_that_name | {site.document_number for site in shops if site.document_number}))
    return None
