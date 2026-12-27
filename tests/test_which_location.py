"""test_which_location.py: a card asks which location is meant when several fit equally well (decision d64),
and lists a few nearby ones when the typed place can't tell them apart (decision d66).

A contractor typed a grocery chain and a ZIP code, and the card put one of six stores there in front
as if it were the one. For a ZIP code without a store, it put the one nearest to the middle in front, and theirs waited in the fold. Every company, store and record here is invented.
"""

import re
from dataclasses import replace

import pytest

import report_fixtures as fx
from datum import wording
from datum.places import FakePlaces, Site
from datum.report_builder import MOST_CHOICES, candidate_for_page, with_locations
from datum.search import rank
from test_web import client_for, make
from test_web_sites import CHAIN, MIAMI, MIDDLES, STORE, cards, elsewhere, page_for, words

ZIP = "33426"
SECOND = fx.a_location("9003", "INVENTED AIR #3", CHAIN, "20 OTHER RD")
THIRD = fx.a_location("9004", "INVENTED AIR #4", CHAIN, "30 OTHER RD", at=(26.54, -80.09))
LANTANA = fx.a_location("9007", "INVENTED AIR #7", CHAIN, "30 OTHER RD", zip5="33462", city="LANTANA", at=(26.58, -80.05))
NEXT_DOOR = fx.a_location("9008", "INVENTED AIR #8", CHAIN, "40 THIRD RD", zip5="33462", city="HYPOLUXO", at=(26.57, -80.05))
QUESTION = "This company has locations by the name you typed at {} addresses in ZIP code 33426. Which one do you mean?"


def search(*places, **fields):
    """The list a note gets, and the browser that can open what it links to."""
    note = {"business_name": "Invented Air", "city": "", "street": "", "zip_code": ZIP, "is_specific": True, **fields}
    app, _ = make(extract=lambda typed: dict(note), companies=elsewhere(), places=FakePlaces(list(places), elsewhere(), MIDDLES | {"BOYNTON BEACH": (26.53, -80.08)}))
    browser = client_for(app)
    return browser, cards(browser.post("/search", data={"note": "a note"}).text)[0]


def choices(card):
    """Each answer of the question: where it leads, and what it says."""
    return [(link.replace("&amp;", "&"), words(inside)) for link, inside in re.findall(r'<li><a href="([^"]+)">(.*?)</a></li>', card, flags=re.DOTALL)]


def streets(card):
    """The street of each row of the list, in order."""
    return [said.split(" Boynton")[0].split(" Lantana")[0].split(" Miami")[0] for _, said in choices(card)]


def test_a_card_asks_which_of_several_locations_in_the_typed_zip_code_is_meant():
    _, card = search(STORE, SECOND, THIRD, MIAMI)
    assert QUESTION.format(3) in words(card) and "Nearest location" not in words(card)
    assert sorted(streets(card)) == ["100 Invented Plaza Unit 8", "20 Other Rd", "30 Other Rd"]
    assert wording.OTHER_SITES_ONE in words(card)                                        # Miami's waits in the fold, and none is listed twice
    assert wording.LABEL_ADDRESS in words(card)                                          # the principal address stays


def test_the_count_is_the_company_s_own_when_two_companies_run_stores_by_one_name():
    one, two = (replace(elsewhere()[0], document_number=number, entity_name=name, name_key=name) for number, name in (("T26000000801", "FERN HOLDINGS LLC"), ("T26000000802", "FIR FOODS LLC")))
    stores = [fx.a_location(str(9400 + n), f"INVENTED AIR #{n}", owner.document_number, f"{n} OAK RD") for n, owner in enumerate((one, one, two, two, two), start=1)]
    page = cards(page_for(stores, companies=[one, two], zip_code=ZIP).text)
    asked = {re.search(r"<h2>.*?>([A-Z ]+)<", card).group(1): words(card) for card in page}
    assert QUESTION.format(2) in asked["FERN HOLDINGS LLC"] and QUESTION.format(3) in asked["FIR FOODS LLC"]
    assert "name is on record" not in " ".join(asked.values())                              # each count is of one company, and not of the name


def test_each_answer_opens_the_report_with_that_location_in_front():
    browser, card = search(STORE, SECOND, THIRD)
    for (link, _), street in zip(choices(card), streets(card), strict=True):
        report = browser.get(link).text
        front = words(report[report.index('<p class="where-label">'):])
        assert front.startswith(f"In ZIP code {ZIP}") and street in front[:120], front[:200]
        behind = words(report).split("Location on record behind this match: ")[1]
        assert street in behind[:60], behind[:80]                       # and not the location that decided the card's label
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
    ([STORE, SECOND], {"business_name": "Invented Air #99"}),                              # a number that is on no record: "this name is on record" would be false
    ([STORE, SECOND], {"street": "20 Other Rd"}),                                          # its address was typed
    ([STORE, SECOND], {"street": "25 Fourth Ave"}),                                        # and one on no record: the card compares it with one location, and says so
    ([STORE, SECOND], {"street": "Fourth Ave"}),
    ([SECOND, THIRD], {"street": "Other Rd", "zip_code": "33499", "city": "Boynton Beach"}),   # a ZIP code on no record, which the card compares too
    ([SECOND, LANTANA], {"zip_code": "", "city": "Boynton Beach", "street": "Other Rd"}),   # one on the road in the typed city, and one on it in the next town
    ([SECOND, THIRD], {"street": "Other Rd"}),                                             # a road and a ZIP code: "on the street you typed" would count others too
    ([SECOND, THIRD], {"zip_code": "", "city": "Boynton Beach", "street": "Other Rd"}),
    ([STORE, SECOND], {"zip_code": ""}),                                                   # no place at all
    ([STORE, fx.a_location("tax-1", "INVENTED AIR PHARMACY", CHAIN)], {}),                 # two records of one address are one place to go
    ([STORE, fx.a_location("9005", "SOMETHING ELSE", CHAIN, "40 OTHER RD")], {}),          # one of them has another name
])
def test_a_card_asks_nothing_when_one_location_fits_best(places, typed):
    _, card = search(*places, **typed)
    assert "Which one do you mean?" not in card and choices(card) == []


def test_a_road_with_several_locations_on_it_is_asked_about_too():
    _, card = search(STORE, SECOND, THIRD, zip_code="", street="Other Rd")
    assert "This company has locations by the name you typed at 2 addresses on a street with the name you typed. Which one do you mean?" in words(card)
    assert len(choices(card)) == 2


def test_one_store_under_two_spellings_of_its_road_is_one_address():
    permit = fx.a_location("9006", "INVENTED AIR #6", CHAIN, "100 RACE TRACK RD")
    account = fx.a_location("tax-6", "INVENTED AIR CONDITIONING INC", CHAIN, "100 RACETRACK RD")
    for typed in ({}, {"zip_code": "", "street": "Racetrack Road"}):
        assert choices(search(permit, account, **typed)[1]) == []
    assert QUESTION.format(2) in words(search(permit, account, SECOND)[1])


@pytest.mark.parametrize("city", ["Lantana", "Hypoluxo", "Jacksonville", ""])
def test_every_location_in_the_zip_code_is_offered_whatever_city_stands_beside_it(city):
    _, card = search(LANTANA, NEXT_DOOR, STORE, zip_code="33462", city=city)
    assert "at 2 addresses in ZIP code 33462." in words(card) and len(choices(card)) == 2


def test_a_first_location_whose_zip_code_is_a_neighbors_is_not_offered_and_not_lost():
    neighbors = replace(fx.a_location("9340", "INVENTED AIR #4", CHAIN, "5 OTHER RD", at=(26.53, -80.08)), zip_from="same_address")
    _, card = search(neighbors, SECOND, THIRD)
    assert len(choices(card)) == 2 and wording.OTHER_SITES_ONE in words(card) and "5 Other Rd" in words(card)


def test_a_store_word_at_the_end_of_the_name_is_no_other_name():
    assert len(choices(search(STORE, SECOND, business_name="Invented Air Store")[1])) == 2


def test_a_trade_name_with_a_store_s_number_does_not_stand_above_the_question():
    card = candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False)
    numbered = card.model_copy(update={"trade_name": card.name.model_copy(update={"text": "INVENTED AIR #1"})})
    assert with_locations(numbered, (Site((STORE,)),), "invented air", ZIP, place_given=True).trade_name
    assert with_locations(numbered, (Site((STORE,)), Site((SECOND,))), "invented air", ZIP, place_given=True).trade_name is None


def test_nothing_is_counted_or_asked_when_not_every_location_was_read():
    card = candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False)
    sites = (Site((STORE,)), Site((SECOND,)))
    assert len(with_locations(card, sites, "invented air", ZIP, place_given=True).sites.choices) == 2
    assert with_locations(card, sites, "invented air", ZIP, place_given=True, all_read=False).sites.choices == ()


def test_two_towns_and_two_sides_of_a_city_are_two_addresses():
    towns = [fx.a_location(str(9300 + n), f"INVENTED AIR #{n}", CHAIN, street, zip5=zip5, city=city)
             for n, (street, zip5, city) in enumerate((("100 MAIN ST", ZIP, "BOYNTON BEACH"), ("100 MAIN ST", "33101", "MIAMI"), ("200 MAIN ST", "33601", "TAMPA")), start=1)]
    assert len(choices(search(*towns, zip_code="", street="Main St")[1])) == 3 and len(choices(search(*towns[:2], zip_code="", street="Main St")[1])) == 2
    assert "at 2 addresses on a street with the name you typed." in words(search(*towns[:2], zip_code="", street="Main St")[1])      # two towns have two streets of that name
    sides = [fx.a_location("9310", "INVENTED AIR #7", CHAIN, "100 NW 7TH AVE"), fx.a_location("9311", "INVENTED AIR #8", CHAIN, "100 SW 7TH ST")]
    assert len(choices(search(*sides)[1])) == 2


def test_the_name_of_one_location_does_not_stand_above_the_question():
    pharmacy = fx.a_location("9005", "INVENTED AIR PHARMACY", CHAIN, "10 OTHER RD")
    assert "Trades as" not in words(search(pharmacy, SECOND)[1])
    same = [fx.a_location(str(9330 + n), "INVENTED AIR EXPRESS", CHAIN, f"{n} OTHER RD") for n in (1, 2)]
    assert "Trades as INVENTED AIR EXPRESS" in words(search(*same)[1])


def test_a_long_list_is_cut_and_the_card_says_how_many_are_left():
    many = [fx.a_location(str(9100 + n), f"INVENTED AIR #{n}", CHAIN, f"{n} OTHER RD") for n in range(10, 10 + MOST_CHOICES + 2)]
    _, card = search(*many)
    assert QUESTION.format(MOST_CHOICES + 2) in words(card) and len(choices(card)) == MOST_CHOICES
    assert "Not in this list: 2 more." in words(card) and "2 other Florida locations found on record" in words(card)


# --- A few nearby ones (decision d66) -------------------------------------------------------------

EMPTY_ZIP = "33435"                                                                        # a ZIP code with a middle, and with no location in it
AROUND = MIDDLES | {EMPTY_ZIP: (26.53, -80.06), "BOYNTON BEACH": (26.53, -80.08)}
NONE_THERE = f"No location of this company found with ZIP code {EMPTY_ZIP} on record. Some nearby:"


def nearby(*places, companies=None, **typed):
    """The card for a ZIP code that none of these locations is in, or for the place in `typed`."""
    page = page_for(list(places), companies=companies or elsewhere(), middles=AROUND, **{"zip_code": EMPTY_ZIP, **typed})
    return cards(page.text)[0]


def test_a_zip_code_without_a_location_gets_three_nearby_ones_and_the_rest_wait_in_the_fold():
    card = nearby(STORE, SECOND, THIRD, LANTANA, MIAMI)
    text = words(card)
    assert NONE_THERE in text and "Which one do you mean?" not in text and "earest" not in text
    assert len(choices(card)) == 3 and "30 Other Rd" in streets(card) and "7 Invented Ave" not in streets(card)
    assert text.index(NONE_THERE) < text.index(wording.OTHER_SITES_MANY.format(count=2)) < text.index(wording.LABEL_ADDRESS)     # as in the drawing Andres said yes to
    assert " mile" not in text


def test_a_nearby_row_says_the_town_first_and_leaves_out_a_name_the_card_has_already():
    legal = [replace(place, place_name="INVENTED AIR CONDITIONING, LLC") for place in (STORE, SECOND)]
    assert sorted(said for _, said in choices(nearby(*legal))) == ["100 Invented Plaza Unit 8 Boynton Beach, FL 33426", "20 Other Rd Boynton Beach, FL 33426"]
    assert "20 Other Rd Boynton Beach, FL 33426 · INVENTED AIR #3" in [said for _, said in choices(nearby(STORE, SECOND))]


def test_each_nearby_row_opens_the_report_with_that_location_in_front_and_calls_none_the_nearest():
    note = {"business_name": "Invented Air", "city": "", "street": "", "zip_code": EMPTY_ZIP, "is_specific": True}
    app, _ = make(extract=lambda typed: dict(note), companies=elsewhere(), places=FakePlaces([STORE, SECOND, LANTANA], elsewhere(), AROUND))
    browser = client_for(app)
    card = cards(browser.post("/search", data={"note": "a note"}).text)[0]
    assert len(choices(card)) == 3
    for (link, _), street in zip(choices(card), streets(card), strict=True):
        report = browser.get(link).text
        front = words(report[report.index('<p class="where-label">'):])
        assert front.startswith(f"In or near ZIP code {EMPTY_ZIP}") and street in front[:120], front[:200]


def test_a_city_gets_a_few_of_its_locations_and_no_word_on_a_zip_code():
    card = nearby(STORE, SECOND, THIRD, MIAMI, zip_code="", city="Boynton Beach")
    assert "Some locations on record in or near Boynton Beach:" in words(card) and "7 Invented Ave" not in streets(card) and len(choices(card)) == 3


def test_every_nearby_location_has_its_source_on_the_card():
    folded = re.search(r'<details class="fold more-sources">.*?</details>', nearby(STORE, SECOND, LANTANA), flags=re.DOTALL).group(0)
    assert all(place.source_url in folded for place in (STORE, SECOND, LANTANA))


HEAD_OFFICE_THERE = [replace(elsewhere()[0], principal_zip=EMPTY_ZIP, principal_city="BOYNTON BEACH")]


@pytest.mark.parametrize("places, typed", [
    ([STORE, MIAMI], {}),                                                                                             # one nearby, and one far away
    ([STORE, SECOND, fx.a_location("9010", "INVENTED AIR #10", CHAIN, "9 OAK RD", zip5=EMPTY_ZIP)], {}),              # one is in the ZIP code
    ([STORE, SECOND, fx.a_location("9011", "SOMETHING ELSE", CHAIN, "9 OAK RD", zip5=EMPTY_ZIP)], {}),                # and one there by another name: "no location" would be false
    ([STORE, SECOND, replace(fx.a_location("9012", "INVENTED AIR #12", CHAIN, "9 OAK RD", zip5=None), near_zip5=EMPTY_ZIP)], {}),   # and one that may be there
    ([STORE, SECOND, fx.a_location("9013", "INVENTED AIR #13", CHAIN, "9 OAK RD", zip5=None)], {}),                   # on the map near it, and with no ZIP code
    ([STORE, SECOND, fx.a_location("9014", "INVENTED AIR #14", CHAIN, "9 OAK RD", zip5=None, at=(None, None))], {"city": "Boynton Beach"}),   # in the typed town, and nowhere on the map
    ([STORE, SECOND], {"companies": HEAD_OFFICE_THERE}),                                                              # the principal address is there
    ([STORE, SECOND], {"business_name": "Invented Air #3"}),                                                          # a store's number was typed
    ([STORE, SECOND], {"business_name": "Invented Air #99"}),
    ([STORE, SECOND], {"street": "20 Other Rd"}),                                                                     # an address, and a road
    ([STORE, SECOND], {"street": "Other Rd"}),
    ([STORE, SECOND], {"zip_code": "33499", "city": "Boynton Beach"}),                                                # a ZIP code Datum can't place: the card compares it
    ([STORE, fx.a_location("tax-1", "INVENTED AIR PHARMACY", CHAIN)], {}),                                            # two records of one address
    ([STORE, fx.a_location("9005", "SOMETHING ELSE", CHAIN, "40 OTHER RD")], {}),                                     # the other has another name
])
def test_a_card_lists_no_nearby_locations_when_one_fits_best_or_the_sentence_would_be_false(places, typed):
    card = nearby(*places, **typed)
    assert choices(card) == [] and "Some nearby" not in card and "Some locations" not in card


def test_with_a_location_that_could_not_be_placed_the_card_still_speaks_only_of_the_zip_codes_on_record():
    nowhere = fx.a_location("9015", "INVENTED AIR #15", CHAIN, "9 OAK RD", zip5=None, city="LANTANA", at=(None, None))
    assert NONE_THERE in words(nearby(STORE, SECOND, nowhere)) and "on record" in NONE_THERE   # never that none is there: this one may be


def test_a_store_word_at_the_end_of_the_name_is_no_other_name_nearby_either():
    assert len(choices(nearby(STORE, SECOND, business_name="Invented Air Store"))) == 2


def test_a_row_keeps_a_name_that_nothing_above_it_says():
    card = candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False)
    registered = card.model_copy(update={"trade_name": card.name.model_copy(update={"text": "INVENTED AIR OF FLORIDA"})})
    sites = tuple(Site((replace(place, place_name="INVENTED AIR EXPRESS"),), miles=2.0, near=True) for place in (STORE, SECOND))
    def said_above(card):
        return {site.name_above for site in with_locations(card, sites, "invented air", EMPTY_ZIP, place_given=True, measured_from=EMPTY_ZIP).sites.choices}
    assert said_above(card) == {True} and said_above(registered) == {False}                 # the pill says it, or another name


def test_the_report_of_a_row_keeps_the_location_s_name_where_nothing_above_says_it():
    same = [fx.a_location(str(9330 + n), "INVENTED AIR EXPRESS", CHAIN, f"{n} OTHER RD") for n in (1, 2)]
    browser, card = search(*same)
    assert "INVENTED AIR EXPRESS" not in choices(card)[0][1]
    assert words(browser.get(choices(card)[0][0]).text).split("Location on record behind this match: ")[1].startswith("INVENTED AIR EXPRESS")


def test_a_typed_city_is_text_on_the_page_and_never_markup():
    town = "<B>MIAMI"
    stores = [replace(MIAMI, place_id=f"94{n}", street=f"{n} INVENTED AVE", city=town) for n in (1, 2)]
    page = page_for(stores, companies=elsewhere(), middles={town: (25.77, -80.20)}, city=town).text
    assert "Some locations on record in or near &lt;" in page and "<b>miami" not in page.lower()


@pytest.mark.parametrize("typed, kept", [("Invented 21", True), ("Invented", False)])
def test_a_name_with_a_number_stands_above_the_list_only_when_the_number_was_typed(typed, kept):
    stores = [fx.a_location(str(9340 + n), "INVENTED 21", CHAIN, f"{n} OTHER RD") for n in (1, 2)]
    card = candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False)
    registered = card.model_copy(update={"trade_name": card.name.model_copy(update={"text": "INVENTED 21"})})
    sites = tuple(Site((place,), miles=2.0, near=True) for place in stores)
    shown = with_locations(registered, sites, typed, EMPTY_ZIP, place_given=True, measured_from=EMPTY_ZIP)
    assert len(shown.sites.choices) == 2 and bool(shown.trade_name) is kept
    without = with_locations(card, sites, typed, EMPTY_ZIP, place_given=True, measured_from=EMPTY_ZIP)
    assert bool(without.sites.trades_as) is kept                                           # and so it is with the name on the locations alone


def test_the_registered_name_of_one_store_does_not_stand_above_others_when_the_chain_has_that_number_in_its_name():
    card = candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False)
    registered = card.model_copy(update={"trade_name": card.name.model_copy(update={"text": "5 FELLOWS #5"})})
    sites = tuple(Site((fx.a_location(str(9350 + n), f"5 FELLOWS #{n}", CHAIN, f"{n} OTHER RD"),), miles=2.0, near=True) for n in (8, 9))
    shown = with_locations(registered, sites, "5 Fellows", EMPTY_ZIP, place_given=True, measured_from=EMPTY_ZIP)
    assert len(shown.sites.choices) == 2 and shown.trade_name is None


def test_nothing_nearby_is_listed_when_not_every_location_was_read():
    card = candidate_for_page(rank(elsewhere(), "invented air", "", limit=None)[0], "Possible", False)
    sites = tuple(Site((place,), miles=2.0, near=True) for place in (STORE, SECOND))
    def listed(**changes):
        return with_locations(card, sites, "invented air", EMPTY_ZIP, place_given=True, measured_from=EMPTY_ZIP, **changes).sites.choices
    assert len(listed()) == 2 and listed(all_read=False) == ()
