"""towns.py: a city typed behind a chain's name, when the model left it in the name (decision d68).

    "Hertz Ocala" ──▶ ways_to_split() ──▶ the records: is a location by that name in that city? ──▶ "Hertz" and "Ocala"

The model that reads the note can't always tell a city from the end of a name, and the same
words came back whole one time and taken apart the next. The records can tell, as they do for a
road (roads.py): a city is taken off the end only when a location by the rest of the name is on
record in that city, and only when nobody goes by exactly the whole.

What was typed is compared and never kept (rule W6): nothing here is cached.
"""

import time

from datum.name_lookup import town_key
from datum.places import Place, PlacesBackend, Sign, letters_of
from datum.roads import LEADS_TO_IT, ROAD_SECONDS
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


def in_letters(name: str) -> str:
    """A name without spaces, legal ending and the words that lead to a place: BEST BUY OF OCALA LLC is "Best Buy Ocala"."""
    return letters_of(" ".join(word for word in name.split() if name_key(word) not in LEADS_TO_IT)) or letters_of(name)


def goes_by_the_whole(search_backend, places: list[Place], name: str) -> bool:
    """True when a company or a location goes by exactly this name, or when too many hold its words to look at them all."""
    whole = in_letters(name)
    if any(whole in (in_letters(place.place_name), place.name_key.replace(" ", "")) for place in places):
        return True
    everyone = everyone_by_that_name(search_backend, name)
    return everyone is None or any(in_letters(trade.trade_name if trade else company.entity_name) == whole for company, trade in everyone)


def town_out_of_name(search_backend, places_backend: PlacesBackend, business_name: str, street: str = "", city: str = "", zip_code: str = "") -> tuple[str, str]:
    """The business name and the city to search with, once the records have settled where the name ends. Unchanged when they settle nothing, and when a city or a street was read.

    A location has to bear it out, and a company's own address doesn't: the search finds such a
    company by either reading, and a chain is the case that it missed. The city has to be the whole
    one on record, because SOUTH begins SOUTH MIAMI, and KEY begins KEY WEST.
    """
    if city.strip() or street.strip():
        return business_name, city
    began = time.monotonic()
    for name, town in ways_to_split(business_name):
        if time.monotonic() - began > ROAD_SECONDS:
            break
        sign = Sign.read(name)
        if sign.words and any(sign.fit(place) < 2 and town_key(place.city or "") == town_key(town) for place in places_backend.named(list(sign.words), town, zip_code)):
            whole = f"{name} {town}"                        # asked last, because it is the slow question, and most names don't end in a city where such a location is
            return (business_name, city) if goes_by_the_whole(search_backend, places_backend.named(list(Sign.read(whole).words), "", ""), whole) else (name, town)
    return business_name, city
