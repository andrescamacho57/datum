"""test_towns.py: a city typed behind a chain's name, and a chain whose local shops name no company (decision d67).

Every business and address is invented, but for the kind of mistake: "Hertz Ocala" was read as one
name, and a small company in Ocala with a longer name stood in front of the chain.
"""

from dataclasses import replace
from datetime import date

import pytest

from datum import towns
from datum.last_step import Reordered
from datum.places import FakePlaces, goes_by_exactly, group_with_namesake, merge, passed_by_a_namesake, with_sites
from datum.search import MOST_BY_ONE_NAME, Candidate, FakeBackend, TradeName, rank
from datum.towns import town_out_of_name, ways_to_split
from datum.web import site_text
from test_places import MIDDLES, company, order, place
from test_web_sites import page_for, words

CHAIN = company("T1", "THE QUILLIX CORPORATION")
SMALL = company("S1", "TEAM QUILLIX FERN, L.L.C.", city="OCALA", zip_code="34470")      # it holds the word and has its office in the city
SHOP = place("1", "QUILLIX CORPORATION", None, "7 INVENTED AVE", zip5="34471", city="OCALA")
AWAY = place("2", "QUILLIX #7", None, "9 INVENTED AVE", zip5="33101", city="MIAMI")


def trade_name(name, owner):
    return TradeName(document_number=owner.document_number, trade_name=name, registration_number="X26000900009", status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                     source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False)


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
    beach = replace(SHOP, city="WEST PALM BEACH")
    assert split("Quillix West Palm Beach", places=[beach, replace(beach, place_id="4", place_name="QUILLIX WEST", name_key="QUILLIX WEST", city="PALM BEACH")]) == ("Quillix", "West Palm Beach")


def test_only_a_location_by_the_very_name_that_names_nobody_bears_a_city_out():
    """In every other case the search finds the company by the whole. "Cafe Venice" is a name of common words, and a BLUE CAFE in Venice says nothing about it."""
    for shop in (replace(SHOP, document_number="T1"), replace(SHOP, document_number="S1"), replace(SHOP, place_name="BLUE QUILLIX", name_key="BLUE QUILLIX"), replace(SHOP, place_name="QUILLIX SUPPLY", name_key="QUILLIX SUPPLY")):
        assert split("Quillix Ocala", places=[shop]) == ("Quillix Ocala", "")
    assert split("Quillix Ocala", places=[replace(SHOP, place_name="QUILLIX #7", name_key="QUILLIX")]) == ("Quillix", "Ocala")


def test_only_one_active_company_by_the_very_name_from_another_city_bears_it_out():
    for companies in ([SMALL], [CHAIN, company("T2", "QUILLIX INC")], [replace(CHAIN, status_code="I")], [replace(CHAIN, entity_name="QUILLIX SUPPLY CORPORATION")]):
        assert split("Quillix Ocala", companies=companies) == ("Quillix Ocala", "")
    assert split("Quillix Ocala", companies=[CHAIN, replace(CHAIN, document_number="T2", status_code="I")]) == ("Quillix", "Ocala")


@pytest.mark.parametrize("typed, on_record, office", [("Ocala", "OCALA", "OCALA"), ("Cocoa Beach", "COCOA BEACH", "COCOA BCH"), ("North Miami", "NORTH MIAMI", "N MIAMI"), ("N Miami", "N MIAMI", "NORTH MIAMI"), ("St Augustine", "ST AUGUSTINE", "SAINT AUGUSTINE")])
def test_a_name_stays_whole_when_its_company_is_in_that_city(typed, on_record, office):
    """The search already puts it first, and with the city taken off another one that trades under the name could pass it."""
    shop = replace(SHOP, city=on_record)
    assert split(f"Quillix {typed}", companies=[replace(CHAIN, principal_city=office)], places=[shop]) == (f"Quillix {typed}", "")
    assert split(f"Quillix {typed}", places=[shop]) == ("Quillix", typed)


@pytest.mark.parametrize("typed, whole, city", [
    ("Quillix Ocala", "QUILLIX OCALA LLC", "OCALA"), ("Quillix Ocala", "QUILLIX DOWNTOWN OCALA LLC", "OCALA"), ("Quillix Ocala", "QUILLIX SOUTH OCALA", "OCALA"), ("Quillix Ocala", "TEAM QUILLIX OCALA LLC", "OCALA"), ("Quillix Ocala", "OCALA QUILLIX SUPPLY LLC", "OCALA"), ("Quillix Fort Pierce", "QUILLIX FORTPIERCE LLC", "FORT PIERCE"), ("Quillix Ocala", "QUILLIX OF OCALA, INC.", "OCALA"), ("Quillix of Ocala", "QUILLIX OCALA LLC", "OCALA"), ("Quillix Ocala", "OCALA QUILLIX", "OCALA"), ("Quillix Ocala", "QUILLIX OCALA SUPPLY LLC", "OCALA"),
    ("Quillix St. Augustine", "QUILLIX SAINT AUGUSTINE LLC", "SAINT AUGUSTINE"), ("Quillix Saint Augustine", "QUILLIX ST. AUGUSTINE LLC", "ST AUGUSTINE"), ("Quillix Ft Pierce", "QUILLIX FORT PIERCE LLC", "FORT PIERCE"),
    ("Quillix Fort Pierce", "QUILLIX OF FT. PIERCE LLC", "FT PIERCE"), ("Quillix Cocoa Beach", "QUILLIX COCOA BCH LLC", "COCOA BEACH"), ("Quillix N Miami", "QUILLIX NORTH MIAMI INC", "N MIAMI"), ("Quillix North Port", "QUILLIX NORTH PORT LLC", "NORTH PORT"),
])
def test_a_name_that_somebody_goes_by_as_a_whole_is_not_taken_apart(typed, whole, city):
    shop = replace(SHOP, city=city)
    assert split(typed, companies=[CHAIN], places=[shop])[0] == "Quillix"
    assert split(typed, companies=[CHAIN, company("T2", whole, city="TAMPA")], places=[shop]) == (typed, "")
    assert split(typed, companies=[CHAIN], places=[shop, place("6", whole, None, city="TAMPA")]) == (typed, "")


def test_a_name_typed_with_a_space_is_looked_up_without_it_too():
    shop, chain = replace(SHOP, place_name="QUIL LIX", name_key="QUIL LIX"), company("T1", "QUIL LIX INC")
    assert split("Quil Lix Ocala", companies=[chain], places=[shop]) == ("Quil Lix", "Ocala")
    assert split("Quil Lix Ocala", companies=[chain, company("T2", "QUILLIX OCALA LLC")], places=[shop]) == ("Quil Lix Ocala", "")
    assert split("Quil Lix Ocala", companies=[chain, company("T2", "QUILLIX LLC")], places=[shop]) == ("Quil Lix Ocala", "")
    assert split("Quil Lix Ocala", companies=[chain], places=[shop, place("6", "QUILLIX OCALA", "S2", city="TAMPA")]) == ("Quil Lix Ocala", "")
    assert split("Quil-Lix Ocala", companies=[replace(chain, entity_name="QUIL-LIX INC"), company("T2", "QUILLIX OCALA LLC")], places=[replace(shop, place_name="QUIL-LIX")]) == ("Quil-Lix Ocala", "")


def test_a_trade_name_of_the_name_and_the_city_keeps_them_together():
    owner = company("S2", "FERN HOLDINGS LLC")
    search = FakeBackend([CHAIN, owner], trade_names=[(owner, trade_name("QUILLIX OCALA", owner))])
    assert town_out_of_name(search, FakePlaces([SHOP], [CHAIN, owner], MIDDLES), "Quillix Ocala") == ("Quillix Ocala", "")


def test_another_name_that_holds_the_words_is_no_reason_to_keep_them_together():
    assert split("Quillix Ocala", companies=[CHAIN, company("T2", "OCALA SKEET AND QUILLIX CLUB INC")]) == ("Quillix", "Ocala")


def test_after_a_while_no_other_way_to_split_is_tried(monkeypatch):
    clock = iter([0.0, towns.ROAD_SECONDS + 1])
    monkeypatch.setattr(towns.time, "monotonic", lambda: next(clock))
    assert split("Quillix Ocala") == ("Quillix Ocala", "")


def test_nothing_is_taken_apart_when_a_city_or_a_street_was_read_or_datum_cannot_look_at_every_company():
    assert split("Quillix Ocala", city="Tampa") == ("Quillix Ocala", "Tampa")
    assert split("Quillix Ocala", street="7 Invented Ave") == ("Quillix Ocala", "")
    assert split("Quillix Ocala", companies=[CHAIN, *(company(f"N{at}", f"QUILLIX {at} LLC") for at in range(MOST_BY_ONE_NAME))]) == ("Quillix Ocala", "")
    assert split("QX Ocala", companies=[company("T1", "QX LLC")], places=[replace(SHOP, place_name="QX", name_key="QX")]) == ("QX Ocala", "")     # no word of three letters


def found(companies, places, name="Quillix", city="Ocala", zip_code=""):
    pool = rank(companies, name, city, limit=None, zip_code=zip_code)
    return with_sites(FakePlaces(places, companies, MIDDLES), pool, name, city, zip_code, reorder=Reordered)


def test_the_chain_stands_in_front_when_no_record_says_whose_the_shop_in_the_city_is():
    there = found([SMALL, CHAIN], [SHOP])
    assert order(there) == ["T1", "S1"] and passed_by_a_namesake("S1", there, "Quillix", "Ocala")
    assert order(found([SMALL, CHAIN], [AWAY])) == ["S1", "T1"]                              # its shop is in another city
    assert order(found([SMALL, CHAIN], [replace(SHOP, place_name="QUILLIX SUPPLY", name_key="QUILLIX SUPPLY")])) == ["S1", "T1"]     # or goes by a longer name


def test_a_company_with_the_very_name_in_the_city_keeps_its_place_before_the_chain():
    owner = company("S2", "FERN HOLDINGS LLC")
    both = found([SMALL, CHAIN, owner], [SHOP, replace(SHOP, place_id="5", document_number="S2", street="8 OTHER AVE")])
    assert order(both) == ["S2", "T1", "S1"] and not passed_by_a_namesake("S2", both, "Quillix", "Ocala")


def test_a_trade_name_by_the_very_name_in_the_city_keeps_its_place_too():
    owner = company("S2", "FERN HOLDINGS LLC", city="OCALA", zip_code="34470")
    trade = trade_name("QUILLIX", owner)
    pool = rank([SMALL, CHAIN], "Quillix", "Ocala", limit=None, trade_names=[(owner, trade)])
    there = with_sites(FakePlaces([SHOP], [owner, SMALL, CHAIN], MIDDLES), pool, "Quillix", "Ocala", "", reorder=Reordered)
    assert order(there) == ["S2", "T1", "S1"] and not passed_by_a_namesake("S2", there, "Quillix", "Ocala")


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
        assert (there.namesake == "T1") is (first == "T1")


def test_a_company_at_the_typed_address_is_not_passed():
    small = replace(SMALL, principal_address_1="123 MAIN ST")
    for fields in ({}, {"zip_code": "34470"}):
        page = page_for([SHOP], companies=[CHAIN, small], business_name="Quillix", city="Ocala", street="123 Main St", **fields)
        assert "Is this the company you mean?" in words(page.text) and "TEAM QUILLIX FERN" in words(page.text)


@pytest.mark.parametrize("name", ["QUILLIX OCALA", "QUILLIX OF OCALA"])
def test_a_trade_name_of_the_name_and_the_city_keeps_its_place_too(name):
    owner = company("S2", "FERN COMMUNITY HOLDINGS INC", city="OCALA", zip_code="34470")
    trade = trade_name(name, owner)
    pool = rank([SMALL, CHAIN], "Quillix", "Ocala", limit=None, trade_names=[(owner, trade)])
    there = with_sites(FakePlaces([SHOP], [owner, SMALL, CHAIN], MIDDLES), pool, "Quillix", "Ocala", "", reorder=Reordered)
    assert order(there)[:2] == ["S2", "T1"] and not passed_by_a_namesake("S2", there, "Quillix", "Ocala")


def test_nobody_moves_without_one_active_company_registered_under_the_typed_name():
    twin, closed = company("T2", "QUILLIX INC"), replace(CHAIN, status_code="I")
    for companies in ([SMALL, CHAIN, twin], [SMALL, closed], [SMALL]):
        there = found(companies, [SHOP])
        assert there.namesake == "" and not passed_by_a_namesake("S1", there, "Quillix", "Ocala")
        assert order(there)[0] == "S1"
    assert found([SMALL, CHAIN], [SHOP], city="", zip_code="34471").namesake == ""      # the rule is for a typed city


def test_the_chain_stands_behind_an_owner_in_the_city_and_before_everybody_elsewhere():
    owner, away = company("S2", "FERN HOLDINGS LLC", city="OCALA", zip_code="34470"), company("S3", "FERN SUPPLY LLC")
    shops = [SHOP, replace(SHOP, place_id="5", document_number="S2", street="8 OTHER AVE"), replace(SHOP, place_id="6", document_number="S3", street="9 OTHER AVE", city="MIAMI", zip5="33101")]
    for pool in ([CHAIN, away, SMALL, owner], [owner, SMALL, away, CHAIN]):
        there = with_sites(FakePlaces(shops, pool, MIDDLES), rank(pool, "Quillix", "Ocala", limit=None), "Quillix", "Ocala", "", reorder=lambda ordered: Reordered(sorted(ordered, key=lambda one: pool.index(one.company))))
        assert order(there)[:2] == ["S2", "T1"]


def test_only_a_location_by_the_typed_name_keeps_its_company_in_front():
    """The last step can bring in a company with a location by another name, after the five are picked."""
    there = found([SMALL, CHAIN], [SHOP])
    small = next(one for one in there.pool if one.company.document_number == "S1")
    other = replace(there, by_name={"S1": tuple(merge([replace(SHOP, place_id="7", place_name="QUIL LIX", name_key="QUIL LIX", document_number="S1")]))})
    assert goes_by_exactly(other, small, "Quillix", "Ocala") is False


@pytest.mark.parametrize("name, traded", [("QUIL LIX OCALA LLC", ""), ("TEAM QUILLIX OCALA LLC", ""), ("OCALA QUILLIX SUPPLY LLC", ""), ("FERN HOLDINGS LLC", "QUIL LIX"), ("FERN HOLDINGS LLC", "QUIL LIX OCALA"), ("FERN HOLDINGS LLC", "TEAM QUILLIX OCALA")])
def test_a_company_in_the_city_by_the_name_is_not_passed_however_it_is_spaced(name, traded):
    owner = company("S2", name, city="OCALA", zip_code="34470")
    trades = [(owner, trade_name(traded, owner))] if traded else []
    for companies in ([owner, CHAIN], [CHAIN, owner]):
        there = with_sites(FakePlaces([SHOP], companies, MIDDLES), rank(companies, "Quillix", "Ocala", limit=None, trade_names=trades), "Quillix", "Ocala", "", reorder=Reordered)
        assert there.namesake == "T1" and order(there) == ["S2", "T1"] and not passed_by_a_namesake("S2", there, "Quillix", "Ocala")
    closed = replace(owner, status_code="I")
    there = with_sites(FakePlaces([SHOP], [closed, CHAIN], MIDDLES), rank([closed, CHAIN], "Quillix", "Ocala", limit=None), "Quillix", "Ocala", "", reorder=Reordered)
    assert there.namesake == "T1" and order(there)[0] == "T1"                                # one that is no longer active is passed


def test_a_store_number_is_no_part_of_a_name():
    owner = company("S2", "FERN HOLDINGS LLC")
    there = found([CHAIN, SMALL, owner], [SHOP, replace(SHOP, place_id="5", place_name="QUILLIX #7", document_number="S2", street="8 OTHER AVE")])
    assert order(there)[:2] == ["S2", "T1"]


def test_nobody_passes_a_company_that_stands_first_by_a_location_with_a_similar_name():
    owner = company("S2", "FERN HOLDINGS LLC")
    similar = place("7", "QUILLYX OCALA", "S2", "8 OTHER AVE", zip5="34471", city="OCALA")
    def last_step(ordered):
        return Reordered([Candidate(owner, 0, False, False, False), *ordered], {"S2": "7"})
    there = with_sites(FakePlaces([SHOP, similar], [SMALL, CHAIN, owner], MIDDLES), rank([SMALL, CHAIN], "Quillix", "Ocala", limit=None), "Quillix", "Ocala", "", reorder=last_step)
    assert there.namesake == "" and order(there).index("T1") > order(there).index("S1")


def test_the_groups_of_the_labels_stay_in_their_order_behind_the_chain():
    there = found([SMALL, CHAIN], [SHOP])
    small, chain = (next(one for one in there.pool if one.company.document_number == number) for number in ("S1", "T1"))
    groups = [group_with_namesake(label, small, "Quillix", "Ocala", there) for label in ((True, True), (True, "city"), (True, False))]
    assert group_with_namesake((True, False), chain, "Quillix", "Ocala", there) < groups[0] < groups[1] < groups[2]


def test_the_page_reads_the_city_and_puts_the_chain_first():
    companies, shop = [CHAIN, SMALL], replace(SHOP, source_url="https://records.example.test/1")
    for fields in ({"business_name": "Quillix Ocala"}, {"business_name": "Quillix", "city": "Ocala"}):
        page = page_for([shop], companies=companies, **fields)
        text = words(page.text)
        assert "Read as: Quillix, Ocala" in text and text.index("THE QUILLIX CORPORATION") < text.index("TEAM QUILLIX FERN")
        assert "Which company do you mean?" in text and "7 Invented Ave" in text
    assert "Read as: Quillix Tampa" in words(page_for([shop], companies=companies, business_name="Quillix Tampa").text)


@pytest.mark.parametrize("typed, shop, more", [
    ({"business_name": "Quillix Ocala", "zip_code": "32259"}, SHOP, []),                    # the shop is far from the typed ZIP code
    ({"business_name": "Quillix Ocala"}, SHOP, [company("T2", "QUIL LIX INC")]),              # two companies by those letters
])
def test_the_name_is_searched_as_it_was_read_when_the_chain_would_not_stand_in_front(typed, shop, more):
    """Without the city in the name, the small company in it would fit alone."""
    small = replace(SMALL, principal_zip="32259")
    text = words(page_for([shop], companies=[CHAIN, small, *more], **typed).text)
    assert "Read as: Quillix Ocala" in text and "Is this the company you mean?" not in text


@pytest.mark.parametrize("typed, on_record", [("Fort Pierce", "FT PIERCE"), ("Ft Pierce", "FORT PIERCE")])
def test_a_shop_whose_record_shortens_the_city_counts(typed, on_record):
    small = replace(SMALL, principal_city=typed.upper())
    for fields in ({"business_name": f"Quillix {typed}"}, {"business_name": "Quillix", "city": typed}):
        text = words(page_for([replace(SHOP, city=on_record)], companies=[CHAIN, small], **fields).text)
        assert f"Read as: Quillix, {typed}" in text and "7 Invented Ave" in text and text.index("THE QUILLIX CORPORATION") < text.index("TEAM QUILLIX FERN")


def test_the_last_step_gets_the_name_without_the_city_too(monkeypatch):
    handed = []
    monkeypatch.setattr("datum.web.app.last_step", lambda search, places, read, *rest: handed.append((read.business_name, read.city, read.name_with_zip, *rest)))
    page_for([SHOP], companies=[CHAIN, SMALL], business_name="Quillix Ocala", zip_code="34471", name_with_zip="Quillix Ocala 34471")
    assert handed == [("Quillix", "Ocala", "", "Quillix", "Ocala", "34471")]


def test_the_page_about_matching_tells_both_rules():
    said = " ".join(line for _, lines in site_text.MATCHING_SECTIONS for line in lines)
    assert "A city typed behind a name" in said and "no record says whose" in said
