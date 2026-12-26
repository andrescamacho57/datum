"""test_which_location.py: a card asks which location is meant when several fit equally well (decision d64).

A contractor typed a grocery chain and a ZIP code, and the card put one of six stores there in front
as if it were the one. Every company, store and record here is invented.
"""

import re

import pytest

import report_fixtures as fx
from datum import wording
from datum.places import FakePlaces
from datum.report_builder import MOST_CHOICES
from test_web import client_for, make
from test_web_sites import CHAIN, MIAMI, MIDDLES, STORE, cards, elsewhere, words

ZIP = "33426"
SECOND = fx.a_location("9003", "INVENTED AIR #3", CHAIN, "20 OTHER RD")
THIRD = fx.a_location("9004", "INVENTED AIR #4", CHAIN, "30 OTHER RD", at=(26.54, -80.09))
QUESTION = "This name is on record at {} addresses in ZIP code 33426. Which one do you mean?"


def search(*places, **fields):
    """The list a note gets, and the browser that can open what it links to."""
    note = {"business_name": "Invented Air", "city": "", "street": "", "zip_code": ZIP, "is_specific": True, **fields}
    app, _ = make(extract=lambda typed: dict(note), companies=elsewhere(), places=FakePlaces(list(places), elsewhere(), MIDDLES))
    browser = client_for(app)
    return browser, cards(browser.post("/search", data={"note": "a note"}).text)[0]


def choices(card):
    """Each answer of the question: where it leads, and what it says."""
    return [(link.replace("&amp;", "&"), words(inside)) for link, inside in re.findall(r'<li><a href="([^"]+)">(.*?)</a></li>', card, flags=re.DOTALL)]


def test_a_card_asks_which_of_several_locations_in_the_typed_zip_code_is_meant():
    _, card = search(STORE, SECOND, THIRD, MIAMI)
    assert QUESTION.format(3) in words(card) and "Nearest location" not in words(card)
    assert sorted(said.split(" INVENTED")[0] for _, said in choices(card)) == ["100 Invented Plaza Unit 8", "20 Other Rd", "30 Other Rd"]
    assert wording.OTHER_SITES_ONE in words(card)                                        # Miami's waits in the fold, and none is listed twice
    assert wording.LABEL_ADDRESS in words(card)                                          # the principal address stays


def test_each_answer_opens_the_report_with_that_location_in_front():
    browser, card = search(STORE, SECOND, THIRD)
    for link, said in choices(card):
        report = browser.get(link).text
        front = words(report[report.index('<p class="where-label">'):])
        assert front.startswith(f"In ZIP code {ZIP}") and said.split(" INVENTED")[0] in front[:120], front[:200]
    unpicked = re.search(r'<h2><a href="([^"]+)"', card).group(1)
    assert f"In ZIP code {ZIP}" not in words(browser.get(unpicked).text)                    # nobody said which, so the report puts none forward


def test_every_location_the_card_asks_about_has_its_source_on_the_card():
    _, card = search(STORE, SECOND, THIRD)
    folded = re.search(r'<details class="fold more-sources">.*?</details>', card, flags=re.DOTALL).group(0)
    for place in (STORE, SECOND, THIRD):
        assert place.source_url in folded
    assert "20 Other Rd Florida food store permit 9003" in words(folded)


@pytest.mark.parametrize("places, typed", [
    ([STORE, MIAMI], {}),                                                                  # one in the ZIP code
    ([STORE, SECOND], {"business_name": "Invented Air #3"}),                               # its number was typed
    ([STORE, SECOND], {"street": "20 Other Rd"}),                                          # its address was typed
    ([STORE, SECOND], {"zip_code": "", "city": "Boynton Beach"}),                          # a city holds too many to ask about
    ([STORE, SECOND], {"zip_code": ""}),                                                   # no place at all
    ([STORE, fx.a_location("tax-1", "INVENTED AIR PHARMACY", CHAIN)], {}),                 # two records of one address are one place to go
    ([STORE, fx.a_location("9005", "SOMETHING ELSE", CHAIN, "40 OTHER RD")], {}),          # one of them has another name
])
def test_a_card_asks_nothing_when_one_location_fits_best(places, typed):
    _, card = search(*places, **typed)
    assert "Which one do you mean?" not in card and choices(card) == []


def test_a_road_with_several_locations_on_it_is_asked_about_too():
    _, card = search(STORE, SECOND, THIRD, zip_code="", street="Other Rd")
    assert "This name is on record at 2 addresses on the street you typed. Which one do you mean?" in words(card)
    assert len(choices(card)) == 2


def test_a_long_list_is_cut_and_the_card_says_how_many_are_left():
    many = [fx.a_location(str(9100 + n), f"INVENTED AIR #{n}", CHAIN, f"{n} OTHER RD") for n in range(10, 10 + MOST_CHOICES + 2)]
    _, card = search(*many)
    assert QUESTION.format(MOST_CHOICES + 2) in words(card) and len(choices(card)) == MOST_CHOICES
    assert wording.WHICH_ONE_MORE.format(count=2) in words(card) and "2 other Florida locations found on record" in words(card)
