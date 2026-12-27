"""test_towns.py: a city typed behind a chain's name, and a chain whose local shops name no company (decision d68).

Every business and address is invented, but for the kind of mistake: "Hertz Ocala" was read as one
name, and a small company in Ocala with a longer name stood in front of the chain.
"""

from dataclasses import replace
from datetime import date

import pytest

from datum import towns
from datum.last_step import Reordered
from datum.places import FakePlaces, group_with_namesake, namesake_of_a_location, passed_by_a_namesake, with_sites
from datum.search import MOST_BY_ONE_NAME, FakeBackend, TradeName, rank
from datum.towns import town_out_of_name, ways_to_split
from datum.web import site_text
from test_places import MIDDLES, company, order, place
from test_web_sites import page_for, words

CHAIN = company("T1", "THE QUILLIX CORPORATION")
SMALL = company("S1", "TEAM QUILLIX FERN, L.L.C.", city="OCALA", zip_code="34470")      # it holds the word and has its office in the city
SHOP = place("1", "QUILLIX CORPORATION", None, "7 INVENTED AVE", zip5="34471", city="OCALA")
AWAY = place("2", "QUILLIX #7", None, "9 INVENTED AVE", zip5="33101", city="MIAMI")


def split(name, companies=(CHAIN, SMALL), places=(SHOP, AWAY), **typed):
    return town_out_of_name(FakeBackend(list(companies)), FakePlaces(list(places), list(companies), MIDDLES), name, **typed)


@pytest.mark.parametrize("name, ways", [
    ("Quillix Ocala", [("Quillix", "Ocala")]),
    ("quillix west palm beach", [("quillix", "west palm beach"), ("quillix west", "palm beach"), ("quillix west palm", "beach")]),
    ("Quillix in Ocala", [("Quillix", "Ocala")]),
    ("Quillix, Ocala.", [("Quillix", "Ocala")]),
    ("Quillix Lauderdale by the Sea", [("Quillix", "Lauderdale by the Sea"), ("Quillix Lauderdale", "the Sea"), ("Quillix Lauderdale by the", "Sea")]),
    ("Quillix", []),
    ("7 Ocala", []),                                        # a number alone is no name
    ("The Ocala", []),
    ("Quillix 34470", []),
])
def test_the_end_of_a_name_can_be_read_as_a_city_in_these_ways(name, ways):
    assert ways_to_split(name) == ways


@pytest.mark.parametrize("name, city", [("Quillix Ocala", "Ocala"), ("QUILLIX IN OCALA", "OCALA"), ("quillix corporation ocala", "ocala"), ("quillix miami", "miami")])
def test_a_city_is_taken_off_a_name_when_a_location_by_the_rest_is_in_it(name, city):
    left, town = split(name)
    assert left.upper().startswith("QUILLIX") and town == city


def test_the_records_and_not_the_words_say_where_a_name_ends():
    assert split("Quillix Tampa") == ("Quillix Tampa", "")                                   # no location by that name is there
    assert split("Fernix Ocala") == ("Fernix Ocala", "")
    assert split("Quillix South", places=[replace(SHOP, city="SOUTH MIAMI")]) == ("Quillix South", "")      # SOUTH is only the beginning of a city
    assert split("Quillix Ft Pierce", places=[replace(SHOP, city="FORT PIERCE")]) == ("Quillix", "Ft Pierce")
    assert split("Team Quillix Fern Ocala") == ("Team Quillix Fern Ocala", "")               # only a company's own address is in the city, and the search finds it by either reading
    beach = place("3", "QUILLIX", None, zip5="33401", city="WEST PALM BEACH")
    assert split("Quillix West Palm Beach", places=[beach, replace(beach, place_id="4", place_name="QUILLIX WEST", city="PALM BEACH")]) == ("Quillix", "West Palm Beach")


def test_a_name_that_somebody_goes_by_as_a_whole_is_not_taken_apart():
    for name in ("QUILLIX OCALA LLC", "QUILLIX OF OCALA, INC."):
        assert split("Quillix Ocala", companies=[CHAIN, company("T2", name)]) == ("Quillix Ocala", "")
        assert split("Quillix of Ocala", companies=[CHAIN, company("T2", name)]) == ("Quillix of Ocala", "")
    assert split("Quillix Ocala", places=[SHOP, place("3", "QUILLIX OCALA", None, city="OCALA")]) == ("Quillix Ocala", "")
    assert split("Quillix Ocala", companies=[CHAIN, company("T2", "OCALA SKEET AND QUILLIX CLUB INC")]) == ("Quillix", "Ocala")       # another name that holds both words is no reason


def test_a_name_of_common_words_that_ends_in_a_city_stays_whole():
    blue = place("5", "BLUE CAFE", None, city="VENICE")
    assert split("Cafe Venice", places=[blue]) == ("Cafe Venice", "")                        # BLUE CAFE is no location by the name CAFE
    roma = replace(blue, place_name="CAFE ROMA", name_key="CAFE ROMA")
    assert split("Cafe Venice", places=[roma]) == ("Cafe", "Venice")
    for name in ("CAFE VENICE ITALIAN RESTAURANT LLC", "VENICE CAFE, INC."):                 # but here somebody goes by the whole
        assert split("Cafe Venice", companies=[company("C1", name)], places=[roma]) == ("Cafe Venice", "")
        assert split("Cafe Venice", companies=[], places=[roma, place("6", name, None, city="TAMPA")]) == ("Cafe Venice", "")


@pytest.mark.parametrize("typed, registered, city", [
    ("Cafe St. Augustine", "CAFE SAINT AUGUSTINE LLC", "SAINT AUGUSTINE"), ("Cafe Saint Augustine", "CAFE ST. AUGUSTINE LLC", "ST AUGUSTINE"), ("Cafe Ft Pierce", "CAFE FORT PIERCE LLC", "FORT PIERCE"),
    ("Cafe Fort Pierce", "CAFE OF FT. PIERCE LLC", "FT PIERCE"), ("Cafe Cocoa Beach", "CAFE COCOA BCH LLC", "COCOA BEACH"), ("Joe's Cafe N Miami", "JOES CAFE NORTH MIAMI INC", "N MIAMI"), ("Cafe North Port", "CAFE NORTH PORT LLC", "NORTH PORT"),
])
def test_a_city_with_two_spellings_is_one_city_in_a_name(typed, registered, city):
    front = typed.split(" Cafe")[0].replace("'", "").upper() + " CAFE" if " Cafe" in typed else "CAFE"
    roma = place("5", f"{front} ROMA", None, city=city)
    left, town = split(typed, companies=[], places=[roma])
    assert left != typed and town                                                            # without the company the city is taken off
    assert split(typed, companies=[company("C1", registered)], places=[roma]) == (typed, "")
    assert split(typed, companies=[], places=[roma, place("6", registered, None, city="TAMPA")]) == (typed, "")


def test_a_name_stays_whole_when_the_company_by_the_rest_of_it_is_in_that_city():
    """The search already puts it first, and with the city taken off another one that trades under the name can pass it."""
    home, shop = company("H1", "QUILLIX PAINT AND BODY LLC", city="OCALA", zip_code="34470"), replace(SHOP, place_name="QUILLIX PAINT AND BODY LLC", name_key="QUILLIX PAINT BODY", document_number="H1")
    assert split("Quillix Paint Body Ocala", companies=[home], places=[shop]) == ("Quillix Paint Body Ocala", "")
    for other in (replace(home, principal_city="TAMPA"), replace(home, status_code="I"), replace(home, entity_name="QUILLIX PAINT AND BODY SHOP LLC")):
        assert split("Quillix Paint Body Ocala", companies=[other], places=[shop]) == ("Quillix Paint Body", "Ocala")


def test_after_a_while_no_other_way_to_split_is_tried(monkeypatch):
    clock = iter([0.0, towns.ROAD_SECONDS + 1])
    monkeypatch.setattr(towns.time, "monotonic", lambda: next(clock))
    assert split("Quillix Ocala") == ("Quillix Ocala", "")


def test_nothing_is_taken_apart_when_a_city_or_a_street_was_read_or_too_many_hold_the_name():
    assert split("Quillix Ocala", city="Tampa") == ("Quillix Ocala", "Tampa")
    assert split("Quillix Ocala", street="7 Invented Ave") == ("Quillix Ocala", "")
    assert split("Quillix Ocala", companies=[company(f"T{at}", f"OCALA QUILLIX {at} LLC") for at in range(MOST_BY_ONE_NAME)]) == ("Quillix Ocala", "")


def found(companies, places, name="Quillix", city="Ocala", zip_code=""):
    pool = rank(companies, name, city, limit=None, zip_code=zip_code)
    return with_sites(FakePlaces(places, companies, MIDDLES), pool, name, city, zip_code, reorder=Reordered)


def test_the_chain_stands_in_front_when_no_record_says_whose_the_shop_in_the_city_is():
    there = found([SMALL, CHAIN], [SHOP])
    assert order(there) == ["T1", "S1"] and passed_by_a_namesake("S1", there, "Quillix", "Ocala", "")
    assert order(found([SMALL, CHAIN], [AWAY])) == ["S1", "T1"]                              # its shop is in another city
    assert order(found([SMALL, CHAIN], [replace(SHOP, place_name="QUILLIX SUPPLY", name_key="QUILLIX SUPPLY")])) == ["S1", "T1"]     # or goes by a longer name


def test_a_company_with_the_very_name_in_the_city_keeps_its_place_before_the_chain():
    owner = company("S2", "FERN HOLDINGS LLC")
    both = found([SMALL, CHAIN, owner], [SHOP, replace(SHOP, place_id="5", document_number="S2", street="8 OTHER AVE")])
    assert order(both) == ["S2", "T1", "S1"] and not passed_by_a_namesake("S2", both, "Quillix", "Ocala", "")


def test_a_trade_name_by_the_very_name_in_the_city_keeps_its_place_too():
    owner = company("S2", "FERN HOLDINGS LLC", city="OCALA", zip_code="34470")
    trade = TradeName(document_number="S2", trade_name="QUILLIX", registration_number="X26000900009", status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False)
    pool = rank([SMALL, CHAIN], "Quillix", "Ocala", limit=None, trade_names=[(owner, trade)])
    there = with_sites(FakePlaces([SHOP], [owner, SMALL, CHAIN], MIDDLES), pool, "Quillix", "Ocala", "", reorder=Reordered)
    assert order(there) == ["S2", "T1", "S1"] and not passed_by_a_namesake("S2", there, "Quillix", "Ocala", "")


@pytest.mark.parametrize("shop, city, zip_code", [
    (replace(SHOP, city="OAKLAND PARK", zip5="33334"), "Oakland", ""),                   # a longer name of a city, 200 miles away
    (replace(SHOP, city="BELLEVIEW", near_zip5="34470"), "Ocala", "34470"),
])
def test_a_shop_outside_the_typed_city_moves_nobody(shop, city, zip_code):
    small = company("S1", "TEAM QUILLIX FERN, L.L.C.", city=city.upper(), zip_code="34470")
    middles = MIDDLES | {"34470": (29.20, -82.09), "34471": (29.16, -82.13), "OCALA": (29.19, -82.13)}
    for there_is, first in ((shop, "S1"), (replace(shop, city=city.upper()), "T1")):
        pool = rank([small, CHAIN], "Quillix", city, limit=None, zip_code=zip_code)
        there = with_sites(FakePlaces([there_is], [small, CHAIN], middles), pool, "Quillix", city, zip_code, reorder=Reordered)
        assert there.without_a_company and order(there)[0] == first
        assert (namesake_of_a_location(there, "Quillix", city, "") == "T1") is (first == "T1")


def test_a_company_at_the_typed_address_is_not_passed():
    small = replace(SMALL, principal_address_1="123 MAIN ST")
    for fields in ({}, {"zip_code": "34470"}):
        page = page_for([SHOP], companies=[CHAIN, small], business_name="Quillix", city="Ocala", street="123 Main St", **fields)
        assert "Is this the company you mean?" in words(page.text) and "TEAM QUILLIX FERN" in words(page.text)


@pytest.mark.parametrize("name", ["QUILLIX OCALA", "QUILLIX OF OCALA"])
def test_a_trade_name_of_the_name_and_the_city_keeps_its_place_too(name):
    owner = company("S2", "FERN COMMUNITY HOLDINGS INC", city="OCALA", zip_code="34470")
    trade = TradeName(document_number="S2", trade_name=name, registration_number="X26000900009", status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False)
    pool = rank([SMALL, CHAIN], "Quillix", "Ocala", limit=None, trade_names=[(owner, trade)])
    there = with_sites(FakePlaces([SHOP], [owner, SMALL, CHAIN], MIDDLES), pool, "Quillix", "Ocala", "", reorder=Reordered)
    assert order(there)[:2] == ["S2", "T1"] and not passed_by_a_namesake("S2", there, "Quillix", "Ocala", "")


def test_nobody_moves_without_one_active_company_registered_under_the_typed_name():
    twin, closed = company("T2", "QUILLIX INC"), replace(CHAIN, status_code="I")
    for companies in ([SMALL, CHAIN, twin], [SMALL, closed], [SMALL]):
        there = found(companies, [SHOP])
        assert namesake_of_a_location(there, "Quillix", "Ocala", "") == "" and not passed_by_a_namesake("S1", there, "Quillix", "Ocala", "")
        assert order(there)[0] == "S1"
    assert namesake_of_a_location(found([SMALL, CHAIN], [SHOP], city="", zip_code="34471"), "Quillix", "", "") == ""      # the rule is for a typed city


def test_the_groups_of_the_labels_stay_in_their_order_behind_the_chain():
    there = found([SMALL, CHAIN], [SHOP])
    small, chain = (next(one for one in there.pool if one.company.document_number == number) for number in ("S1", "T1"))
    groups = [group_with_namesake(label, small, "Quillix", "Ocala", there, "T1") for label in ((True, True), (True, "city"), (True, False))]
    assert group_with_namesake((True, False), chain, "Quillix", "Ocala", there, "T1") < groups[0] < groups[1] < groups[2]


def test_the_page_reads_the_city_and_puts_the_chain_first():
    companies, shop = [CHAIN, SMALL], replace(SHOP, source_url="https://records.example.test/1")
    for fields in ({"business_name": "Quillix Ocala"}, {"business_name": "Quillix", "city": "Ocala"}):
        page = page_for([shop], companies=companies, **fields)
        text = words(page.text)
        assert "Read as: Quillix, Ocala" in text and text.index("THE QUILLIX CORPORATION") < text.index("TEAM QUILLIX FERN")
        assert "Which company do you mean?" in text and "7 Invented Ave" in text
    assert "Read as: Quillix Tampa" in words(page_for([shop], companies=companies, business_name="Quillix Tampa").text)


def test_the_last_step_gets_the_name_without_the_city_too(monkeypatch):
    handed = []
    monkeypatch.setattr("datum.web.app.last_step", lambda search, places, read, *rest: handed.append((read.business_name, read.city, read.name_with_zip, *rest)))
    page_for([SHOP], companies=[CHAIN, SMALL], business_name="Quillix Ocala", zip_code="34471", name_with_zip="Quillix Ocala 34471")
    assert handed == [("Quillix", "Ocala", "", "Quillix", "Ocala", "34471")]


def test_the_page_about_matching_tells_both_rules():
    said = " ".join(line for _, lines in site_text.MATCHING_SECTIONS for line in lines)
    assert "A city typed behind a name" in said and "no record says whose" in said
