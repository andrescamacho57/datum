"""towns.py: a city typed behind a chain's name, when the model left it in the name (decision d68).

    "Hertz Ocala" ──▶ ways_to_split() ──▶ the records: does a HERTZ in Ocala name no company? ──▶ "Hertz" and "Ocala"

The model that reads the note can't always tell a city from the end of a name, and the same
words came back whole one time and taken apart the next. The records can tell, as they do for a
road (roads.py). A city is taken off the end only for a chain whose location there names no
company, because that is the search which misses the chain.

What was typed is compared and never kept (rule W6): nothing here is cached.
"""

import time

from datum.places import LEADS_TO_IT, Place, PlacesBackend, Sign, letters_of, names_nobody, spelled_out, the_one_namesake
from datum.roads import ROAD_SECONDS
from datum.search import FILLER_WORDS, Company, TradeName, everyone_by_that_name, long_form, name_key, typed_words

MOST_TOWN_WORDS = 4                                         # LAUDERDALE BY THE SEA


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


def goes_by_the_whole(places: list[Place], everyone: list[tuple[Company, TradeName | None]], name: str, town: str) -> bool:
    """True when the name of a location or a company begins with the name and the city, or has just their words. Both hold the ones that have the words of the name."""
    whole = spelled_out(f"{name} {town}")

    def goes_by_it(text: str) -> bool:
        text = spelled_out(text)
        return letters_of(text).startswith(letters_of(whole)) or sorted(typed_words(text)) == sorted(typed_words(whole))

    return any(goes_by_it(text) for place in places for text in (place.place_name, place.name_key)) or any(goes_by_it(trade.trade_name if trade else company.entity_name) for company, trade in everyone)


def town_out_of_name(search_backend, places_backend: PlacesBackend, business_name: str, street: str = "", city: str = "", zip_code: str = "") -> tuple[str, str]:
    """The business name and the city to search with, once the records have settled where the name ends. Unchanged when they settle nothing, and when a city or a street was read.

    All of this has to hold for the city to be taken off:
      - a location by exactly the rest of the name is in exactly that city, and names nobody;
      - one active company alone is registered under exactly that name, and its office is not in that city;
      - nobody goes by the whole.
    Then the page can put that company first (places.namesake_of_a_location), and that is what
    the city is taken off for. In every other case the search finds the company by the whole.
    """
    if city.strip() or street.strip():
        return business_name, city
    began = time.monotonic()
    for name, town in ways_to_split(business_name):
        if time.monotonic() - began > ROAD_SECONDS:
            break
        sign = Sign.read(name)
        places = places_backend.named(list(sign.words), town, zip_code) if sign.words else []      # the ones in the city come first
        if not any(names_nobody(place, name, town) for place in places):
            continue
        everyone = everyone_by_that_name(search_backend, name)      # asked last, because it is the slow question. None when too many hold the words
        namesake = everyone and the_one_namesake((company for company, _ in everyone), name)
        if namesake and long_form(namesake.principal_city) != long_form(town) and not goes_by_the_whole(places, everyone, name, town):
            return name, town
    return business_name, city
