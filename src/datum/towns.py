"""towns.py: a city typed behind a chain's name, when the model left it in the name (decision d68).

    "Hertz Ocala" ──▶ ways_to_split() ──▶ the records: is a location by that name in that city? ──▶ "Hertz" and "Ocala"

The model that reads the note can't always tell a city from the end of a name, and the same
words came back whole one time and taken apart the next. The records can tell, as they do for a
road (roads.py): a city is taken off the end only when a location in that city has a name that
begins with the rest, and only when nobody goes by the whole (stays_whole).

What was typed is compared and never kept (rule W6): nothing here is cached.
"""

import time

from datum.name_lookup import town_key
from datum.places import LEADS_TO_IT, Place, PlacesBackend, Sign, letters_of, spelled_out
from datum.roads import ROAD_SECONDS
from datum.search import FILLER_WORDS, everyone_by_that_name, name_key, typed_words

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


def begins_with(sign: Sign, place: Place) -> bool:
    """True when a location's name begins with the typed name: QUILLIX SUPERMARKET #7 is a QUILLIX. BLUE CAFE is no CAFE, or any two words that end in a city would be taken apart."""
    return sign.fit(place) < 2 and tuple(typed_words(place.name_key)[:len(sign.words)]) == sign.words


def stays_whole(search_backend, places: list[Place], name: str, town: str) -> bool:
    """True when the city has to stay in the name, or can. `places` are the ones that hold the words of the name.

    - Somebody's name begins with the name and the city, or has just their words.
    - An active company by exactly the name has its office in the city: by the whole, the search
      already puts it first.
    - Too many companies hold the words of the name to look at them all. Those are common words.
    """
    whole = spelled_out(f"{name} {town}")

    def goes_by_it(text: str) -> bool:
        text = spelled_out(text)
        return letters_of(text).startswith(letters_of(whole)) or sorted(typed_words(text)) == sorted(typed_words(whole))

    def is_at_home(company) -> bool:
        return company.status_code == "A" and letters_of(company.entity_name) == letters_of(name) and town_key(company.principal_city or "") == town_key(town)

    if any(goes_by_it(text) for place in places for text in (place.place_name, place.name_key)):
        return True
    everyone = everyone_by_that_name(search_backend, name)
    return everyone is None or any(goes_by_it(trade.trade_name if trade else company.entity_name) or is_at_home(company) for company, trade in everyone)


def town_out_of_name(search_backend, places_backend: PlacesBackend, business_name: str, street: str = "", city: str = "", zip_code: str = "") -> tuple[str, str]:
    """The business name and the city to search with, once the records have settled where the name ends. Unchanged when they settle nothing, and when a city or a street was read.

    A location has to bear it out, and a company's own address doesn't: a chain is the case that
    the search missed. The city has to be the whole one on record, because SOUTH begins SOUTH
    MIAMI, and KEY begins KEY WEST.
    """
    if city.strip() or street.strip():
        return business_name, city
    began = time.monotonic()
    for name, town in ways_to_split(business_name):
        if time.monotonic() - began > ROAD_SECONDS:
            break
        sign = Sign.read(name)
        places = places_backend.named(list(sign.words), town, zip_code) if sign.words else []      # the ones in the city come first
        if any(begins_with(sign, place) and town_key(place.city or "") == town_key(town) for place in places):
            return (business_name, city) if stays_whole(search_backend, places, name, town) else (name, town)
    return business_name, city
