"""roads.py: a road typed behind a business's name, without a house number (decision d63).

    "Publix Racetrack Road" ──▶ ways_to_split() ──▶ the records: who by that name is on that road? ──▶ "Publix" and "Racetrack Road"

People name a shop by its road. The model that reads the note can't always tell such a road from
the business's name, and the same words came back whole one time and taken apart the next. No rule
about words can tell either, because PALM COAST ROAD LLC is a name. The records can: a road is
taken off the end of a name only when a company or a location by the rest of the name is on
record on that road, in or near the typed place, and only when nobody goes by the whole.

What was typed is compared and never kept (rule W6): nothing here is cached.
"""

import time

from datum.places import STREET_KINDS, PlacesBackend, Reading, Sign, Typed, named_road, nearest_first, place_typed, road, split_unit, whole_road
from datum.name_lookup import core_key
from datum.search import FILLER_WORDS, SHORTLIST_SIZE, Company, everyone_by_that_name, name_key, typed_words

LEADS_TO_IT = frozenset({"ON", "OFF", "AT", "NEAR", "BY", "ALONG", "IN", "OF"})     # "publix ON race track road": no part of the name
SPELLED_OUT = {kind: max((spelling for spelling, one in STREET_KINDS.items() if one == kind), key=len) for kind in STREET_KINDS.values()}     # RD is ROAD
MOST_ROAD_WORDS = 7                                         # NORTH DR MARTIN LUTHER KING JR BLVD
ROAD_SECONDS = 3.0                                          # after this much time no other way to split a name is tried, and the search goes on with the name as it was read


def ways_to_split(text: str) -> list[tuple[str, str]]:
    """Every way to read the end of `text` as a road, the one with the longest name in front first. A road has a kind behind its name (RD, BLVD), or is a highway with its number."""
    words, ways = text.split(), []
    for at in range(len(words) - 1, max(0, len(words) - 1 - MOST_ROAD_WORDS), -1):
        line, front = " ".join(words[at:]), words[:at]
        if name_key(words[at]) in LEADS_TO_IT | {""}:              # the same road, once more
            continue
        while front and name_key(front[-1]) in LEADS_TO_IT | {""}:      # a sign alone, such as @, is no word either
            front.pop()
        name = " ".join(front).rstrip(",;:-")
        if whole_road(line) and any(word not in FILLER_WORDS and any(map(str.isalpha, word)) for word in typed_words(name_key(name))):
            ways.append((name, line))
    return ways


def goes_by_the_whole(search_backend, places_backend: PlacesBackend, name: str) -> bool:
    """True when a company or a location has every word of this name, or when too many do to look at them all."""
    everyone = everyone_by_that_name(search_backend, name)
    sign = Sign.read(name)
    return everyone is None or bool(everyone) or bool(sign.words) and any(sign.fit(place) < 2 for place in places_backend.named(list(sign.words), "", ""))


def with_its_kind_spelled(line: str) -> list[str]:
    """The road with its last word in each of its usual spellings: LAKE RD is LAKE ROAD in LAKE ROAD PLUMBING LLC."""
    *words, last = name_key(line).split()
    return [" ".join([*words, spelling]) for spelling, kind in STREET_KINDS.items() if kind == STREET_KINDS.get(last) and spelling != last and spelling in (kind, SPELLED_OUT[kind])]


def names_the_road(name: str, typed_road: Reading) -> bool:
    """True when a road like the typed one stands in a company's name: QUILLIX RACE TRACK ROAD LLC for "quillix racetrack rd"."""
    words = core_key(name).split()
    return any(reading.agrees(typed_road) for at in range(1, len(words)) for reading in named_road(" ".join(words[at:])))


def is_on_the_road(search_backend, places_backend: PlacesBackend, name: str, line: str, city: str, zip_code: str) -> bool:
    """True when a location by this name, or the principal address of an active company by it, is on this road, in or near the typed place, and no company has the road in its name."""
    sign, typed_road = Sign.read(name), whole_road(line)
    by_the_name = [place for place in places_backend.named(list(sign.words), city, zip_code) if sign.fit(place) < 2] if sign.words else []
    everyone = everyone_by_that_name(search_backend, name)
    names = [(company, trade.trade_name if trade else company.entity_name) for company, trade in everyone or ()]
    sites = nearest_first(by_the_name, place_typed(places_backend, by_the_name, city, zip_code, line))
    if not any(site.on_road for site in sites) and not has_its_office_there(places_backend, names, name, line, city, zip_code):
        return False
    named = [one for _, one in names] + [record.place_name for site in sites if not site.on_road for record in site.records]      # a sign that names its own road takes nothing away
    return not any(names_the_road(one, typed_road) for one in named) and not any(goes_by_the_whole(search_backend, places_backend, f"{name} {spelled}") for spelled in with_its_kind_spelled(line))


def has_its_office_there(places_backend: PlacesBackend, names: list[tuple[Company, str]], name: str, line: str, city: str, zip_code: str) -> bool:
    """is_on_the_road() for the principal addresses. A company counts only when the page would then list it: it goes by exactly this name, or few active ones hold its words."""
    active = {company.document_number: company for company, _ in names if company.status_code == "A"}
    exact = {company.document_number for company, one in names if core_key(one) == core_key(name)}
    on_it = [company for number, company in active.items() if (len(active) <= SHORTLIST_SIZE or number in exact) and Typed(street=line).has_on_its_road(company)]
    if not on_it or not (city.strip() or zip_code):
        return bool(on_it)
    zip_codes = sorted({(company.principal_zip or "")[:5] for company in on_it} - {""} | ({zip_code} if zip_code else set()))
    middles = places_backend.middles(zip_codes, "") | (places_backend.middles([], city) if city.strip() else {})
    return any(Typed(city, zip_code, line, middles).has_on_its_road(company) for company in on_it)


def road_out_of_name(search_backend, places_backend: PlacesBackend, business_name: str, street: str = "", city: str = "", zip_code: str = "") -> tuple[str, str]:
    """The business name and the street to search with, once the records have settled where the name ends and a road begins. Unchanged when they settle nothing.

    A street with its house number is an address, and stays as it was read. When the model
    did find a road, a word of it can still stand in the name ("Publix Lithia" and "Pinecrest
    Rd"), so the two are read together.
    """
    if not business_name.strip() or road(split_unit(street)[0]).number or street.strip() and not whole_road(street):
        return business_name, street
    as_read = business_name, street
    ways, began = ways_to_split(f"{business_name} {street}".strip()), time.monotonic()
    if not ways or ways == [as_read] or goes_by_the_whole(search_backend, places_backend, business_name):
        return as_read
    for way in ways:
        if time.monotonic() - began > ROAD_SECONDS:
            break
        if is_on_the_road(search_backend, places_backend, *way, city, zip_code):
            return way
    return as_read
