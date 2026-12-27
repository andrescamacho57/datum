"""towns.py: a city typed behind a business's name, that the model left in the name.

    "Hertz Ocala" ──▶ ways_to_split() ──▶ the records: who by that name is in that city? ──▶ "Hertz" and "Ocala"

The model that reads the note can't always tell a city from the end of a name, and the same words
came back whole one time and taken apart the next. The records can tell, as they do for a road
(roads.py).

What was typed is compared and never kept (rule W6): nothing here is cached.
"""

import os
import time

from datum.places import PlacesBackend, Sign, letters_of
from datum.roads import LEADS_TO_IT, goes_by_the_whole
from datum.search import FILLER_WORDS, everyone_by_that_name, name_key, same_city, typed_words

MOST_TOWN_WORDS = 3
TOWN_SECONDS = 3.0


def ways_to_split(text: str) -> list[tuple[str, str]]:
    words, ways = text.split(), []
    for size in range(min(MOST_TOWN_WORDS, len(words) - 1), 0, -1):
        town, front = " ".join(words[-size:]).strip(".,;:-"), words[:-size]
        if name_key(words[-size]) in LEADS_TO_IT | {""} or any(map(str.isdigit, town)):
            continue
        while front and name_key(front[-1]) in LEADS_TO_IT | {""}:
            front.pop()
        name = " ".join(front).rstrip(",;:-")
        if any(word not in FILLER_WORDS and any(map(str.isalpha, word)) for word in typed_words(name_key(name))):
            ways.append((name, town))
    return ways


def is_in_the_town(search_backend, places_backend: PlacesBackend, name: str, town: str, zip_code: str) -> bool:
    sign = Sign.read(name)
    if sign.words and any(sign.fit(place) < 2 and same_city(town, place.city) for place in places_backend.named(list(sign.words), town, zip_code)):
        return True
    letters = letters_of(name)
    return any(company.status_code == "A" and same_city(town, company.principal_city) and letters_of(trade.trade_name if trade else company.entity_name) == letters
               for company, trade in everyone_by_that_name(search_backend, name) or ())


def is_the_whole(search_backend, places_backend: PlacesBackend, name: str) -> bool:
    if os.environ.get("TOWN_WHOLE") != "equals":
        return goes_by_the_whole(search_backend, places_backend, name)
    everyone, letters, sign = everyone_by_that_name(search_backend, name), letters_of(name), Sign.read(name)
    return everyone is None or any(letters_of(trade.trade_name if trade else company.entity_name) == letters for company, trade in everyone) or bool(sign.words) and any(
        letters_of(place.place_name) == letters or place.name_key.replace(" ", "") == letters for place in places_backend.named(list(sign.words), "", ""))


def town_out_of_name(search_backend, places_backend: PlacesBackend, business_name: str, street: str = "", city: str = "", zip_code: str = "") -> tuple[str, str]:
    if city.strip() or street.strip():
        return business_name, city
    ways, began = ways_to_split(business_name), time.monotonic()
    if not ways or is_the_whole(search_backend, places_backend, business_name):
        return business_name, city
    for name, town in ways:
        if time.monotonic() - began > TOWN_SECONDS:
            break
        if is_in_the_town(search_backend, places_backend, name, town, zip_code):
            return name, town
    return business_name, city
