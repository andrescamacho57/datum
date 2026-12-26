"""test_roads.py: a road typed behind a business's name, without a house number (decision d63).

Every business, street and number is invented, but for the kind of mistake: a contractor typed a
grocery chain and "Racetrack Road", the store stands on RACE TRACK RD, and the page found nobody.
"""

from dataclasses import replace
from datetime import date

import pytest

from datum import roads, wording
from datum.last_step import Reordered
from datum.places import FakePlaces, Found, fitting_first, nearest_first, on_typed_street, with_sites
from datum.roads import road_out_of_name, ways_to_split
from datum.search import FakeBackend, TradeName, rank
from datum.web import app, site_text
from test_places import FETCHED, MIDDLES, company, place, typed_place
from test_web_sites import MIAMI, STORE, cards, elsewhere, page_for, words

CHAIN = company("T1", "QUILLIX SUPER MARKETS INC")
SHOPS = [place("1", "QUILLIX #7", "T1", "7 OTHER BLVD"), place("2", "QUILLIX #9", "T1", "2750 RACE TRACK RD", zip5="32259", city="SAINT JOHNS")]


def split(name, street="", companies=(CHAIN,), places=SHOPS, middles=None, **typed):
    return road_out_of_name(FakeBackend(list(companies)), FakePlaces(list(places), list(companies), middles or {}), name, street, **typed)


@pytest.mark.parametrize("name, ways", [
    ("Quillix Racetrack Road", [("Quillix", "Racetrack Road")]),
    ("quillix on race track rd", [("quillix on race", "track rd"), ("quillix", "race track rd")]),
    ("quillix a1a", [("quillix", "a1a")]),
    ("quillix sr 13", [("quillix", "sr 13")]),
    ("Quillix, Racetrack Road", [("Quillix", "Racetrack Road")]),
    ("Quillix @ Racetrack Rd", [("Quillix", "Racetrack Rd")]),
    ("Quillix Supply", []),
    ("Racetrack Road", []),                                 # nothing is left for a name
    ("7 Racetrack Road", []),                               # and a number alone is none
])
def test_the_end_of_a_name_can_be_read_as_a_road_in_these_ways(name, ways):
    assert ways_to_split(name) == ways


@pytest.mark.parametrize("name", ["Quillix Racetrack Road", "quillix race track rd", "QUILLIX ON RACE TRACK ROAD", "quillix off racetrack rd"])
def test_a_road_is_taken_off_a_name_when_a_store_by_the_rest_stands_on_it(name):
    left, line = split(name)
    assert left.upper() == "QUILLIX" and on_typed_street(["2750 RACE TRACK RD"], line)


def test_the_records_and_not_the_words_say_where_a_name_ends():
    assert split("Quillix Unknown Road") == ("Quillix Unknown Road", "")                                  # no store of that name is there
    assert split("Quillix Race Street") == ("Quillix Race Street", "")                                     # nor on a street of another kind
    assert split("Fernix Racetrack Road") == ("Fernix Racetrack Road", "")
    longer = company("T2", "QUILLIX RACE TRACK ROAD LLC")
    assert split("Quillix Race Track Road", companies=[CHAIN, longer]) == ("Quillix Race Track Road", "")   # somebody goes by the whole of it
    sign = place("3", "QUILLIX RACE TRACK ROAD", None, "9 THIRD AVE")
    assert split("Quillix Race Track Road", places=[*SHOPS, sign]) == ("Quillix Race Track Road", "") and split("Quillix Racetrack Rd", places=[*SHOPS, sign]) == ("Quillix Racetrack Rd", "")
    on_it = place("4", "QUILLIX RACE TRACK ROAD", None, "9 RACE TRACK RD")
    assert split("Quillix Racetrack Rd", places=[*SHOPS, on_it]) == ("Quillix", "Racetrack Rd")            # the sign stands on that very road, so the split finds it too
    nursery = company("T3", "QUILLIX RACE LLC")
    assert split("quillix race track rd", companies=[CHAIN, replace(nursery, principal_address_1="5 TRACK RD")]) == ("quillix race", "track rd")      # the longest name that the records bear out


def test_only_a_road_from_its_first_word_to_the_last_is_one():
    for name in ("Joe's Main Street Grill", "Island A1A Surf Shop", "Florida Broadway Pizza", "The Palm Road", "The And Palm Road"):
        assert ways_to_split(name) == [], name


def test_a_company_with_the_road_in_its_own_name_keeps_the_name_whole_however_it_is_spelled():
    owner = replace(company("T2", "FERNIX LAKE ROAD LLC"), principal_address_1="12 LAKE ROAD")
    for typed in ("Fernix Lake Road", "Fernix Lake Rd", "fernix lake rd"):
        assert split(typed, companies=[owner], places=[]) == (typed, "")
    longer = company("T3", "QUILLIX RACE TRACK ROAD GRILL LLC", status="I")
    assert split("Quillix Racetrack Rd", companies=[CHAIN, longer]) == ("Quillix Racetrack Rd", "")
    many = [replace(company(f"M{n}", f"FERNIX NUMBER {n} LLC"), principal_address_1="1 OTHER RD") for n in range(2000)]    # too many to look at, so the other spelling is asked for by itself
    shop = place("8", "FERNIX TIRES", None, "9 LAKE RD")
    assert split("Fernix Lake Rd", companies=[*many, owner], places=[shop]) == ("Fernix Lake Rd", "")
    assert split("Fernix Lake Rd", companies=many, places=[shop]) == ("Fernix", "Lake Rd")


def test_a_name_somebody_goes_by_is_not_taken_apart_for_a_street_beside_it():
    grill = company("T2", "QUILLIX MAIN STREET GRILL LLC")
    roofer = replace(company("T3", "QUILLIX ROOFING LLC"), principal_address_1="9 MAIN ST")
    assert split("Quillix Main Street Grill", "Bay St", companies=[grill, roofer]) == ("Quillix Main Street Grill", "Bay St")
    assert split("Quillix Main Street", "Bay St", companies=[grill, roofer]) == ("Quillix Main Street", "Bay St")
    race = company("T4", "QUILLIX RACE LLC")
    assert split("Quillix Race", "Track Rd", companies=[CHAIN, race]) == ("Quillix Race", "Track Rd")      # without that company the two are one road
    assert split("Quillix Race", "Track Rd") == ("Quillix", "Race Track Rd")


def test_a_road_in_another_town_takes_nothing_off_a_name():
    far = [place("1", "QUILLIX #1", "T1", "5 MAIN ST", zip5="33101", city="MIAMI")]
    office = replace(company("T2", "FERNIX PLUMBING LLC", zip_code="33101", city="MIAMI"), principal_address_1="6 MAIN ST")
    for typed in ({"city": "Jacksonville"}, {"zip_code": "32223"}, {"city": "Jacksonville", "zip_code": "32223"}):
        assert split("Quillix Main Street", places=far, middles=MIDDLES, **typed) == ("Quillix Main Street", ""), typed
        for zip_on_record in ("33101", "", None):           # an empty ZIP code was read as the typed city once
            assert split("Fernix Plumbing Main Street", companies=[replace(office, principal_zip=zip_on_record)], places=[], middles=MIDDLES, **typed) == ("Fernix Plumbing Main Street", ""), (typed, zip_on_record)
    for typed in ({"city": "Miami"}, {"zip_code": "33101"}, {}):
        assert split("Quillix Main Street", places=far, middles=MIDDLES, **typed) == ("Quillix", "Main Street"), typed
        assert split("Fernix Plumbing Main Street", companies=[office], places=[], middles=MIDDLES, **typed) == ("Fernix Plumbing", "Main Street"), typed


def test_an_address_counts_only_for_a_company_the_page_would_list():
    others = [company(f"M{n}", f"QUILLIX NUMBER {n} LLC") for n in range(6)]
    office = replace(company("T2", "QUILLIX WINDOWS LLC"), principal_address_1="6 MAIN ST")
    assert split("Quillix Main Street", companies=[*others, office], places=[]) == ("Quillix Main Street", "")
    assert split("Quillix Windows Main Street", companies=[*others, office], places=[]) == ("Quillix Windows", "Main Street")


def test_one_of_many_by_a_word_counts_when_it_has_exactly_that_name():
    others = [company(f"M{n}", f"QUILLIX NUMBER {n} LLC") for n in range(6)]
    office = replace(company("T2", "QUILLIX LLC"), principal_address_1="6 MAIN ST")
    assert split("Quillix Main Street", companies=[*others, office], places=[]) == ("Quillix", "Main Street")


def test_after_its_time_is_up_a_name_stays_as_it_was_read(monkeypatch):
    clock = iter([0.0, roads.ROAD_SECONDS + 1])
    monkeypatch.setattr(roads.time, "monotonic", lambda: next(clock))
    assert split("Quillix Racetrack Road") == ("Quillix Racetrack Road", "")


def test_the_page_of_matching_rules_says_so():
    text = " ".join(line for _, lines in site_text.MATCHING_SECTIONS for line in lines)
    assert "When the name as Datum read it ends in a road, Datum takes that road for a street if a location by the rest of the name is on record on it, in or near the place you typed" in text
    assert "An active company's principal address on that road counts too, when the company has exactly the rest of the name or few others share its words." in text
    assert "those on a road you typed without a house number come first" in text


def test_the_principal_address_of_an_active_company_counts_as_a_store_does():
    owner = replace(company("T2", "ZENTRIQ PLUMBING LLC"), principal_address_1="STE 4", principal_address_2="88 PINECREST RD STE 4")
    assert split("zentriq plumbing pinecrest rd", companies=[owner], places=[]) == ("zentriq plumbing", "pinecrest rd")
    closed = replace(owner, status_code="I")
    assert split("zentriq plumbing pinecrest rd", companies=[closed], places=[]) == ("zentriq plumbing pinecrest rd", "")


def test_what_the_model_read_as_the_street_is_put_right_with_the_name_and_an_address_is_left_alone():
    assert split("Quillix Race", "Track Rd") == ("Quillix", "Race Track Rd")
    assert split("Quillix", "Race Track Rd") == ("Quillix", "Race Track Rd")
    assert split("Quillix Race Track Rd", "2750 Race Track Rd") == ("Quillix Race Track Rd", "2750 Race Track Rd")
    assert split("Quillix Race Track Rd", "Bartram Plaza") == ("Quillix Race Track Rd", "Bartram Plaza")    # a plaza is no road
    assert split("", "Race Track Rd") == ("", "Race Track Rd")


def test_a_name_that_does_not_end_in_a_road_asks_the_database_nothing():
    class Refuses:
        def __getattr__(self, name):
            raise AssertionError(name)
    assert road_out_of_name(Refuses(), Refuses(), "Quillix Supply LLC") == ("Quillix Supply LLC", "")


def test_a_road_is_one_whether_its_name_is_written_as_one_word_or_two():
    lines = ["2750 RACE TRACK RD", "5 RACETRACK RD", "6 RACE TRACK BLVD", "7 TRACK RD"]
    assert on_typed_street(lines, "Racetrack Road") == on_typed_street(lines, "race track rd") == set(lines[:2])
    assert on_typed_street(lines, "2750 Racetrack Rd") == {"2750 RACE TRACK RD"}
    assert not on_typed_street(["9 1 17 ST"], "9 11 7 St")    # digits are never run together


def test_at_a_house_number_the_road_as_it_was_typed_wins_and_a_highway_keeps_all_its_names():
    both = ["100 LAKEVIEW DR", "100 LAKE VIEW DR"]
    assert on_typed_street(both, "100 Lakeview Dr") == {both[0]} and on_typed_street(both, "100 Lake View Drive") == {both[1]} and on_typed_street(both[:1], "100 Lake View Drive") == {both[0]}
    highway = ["1605 HWY 17", "1605 US HIGHWAY 17", "1605 SR 17"]
    assert on_typed_street(highway, "1605 Highway 17") == set(highway)


# --- the store on the road ---

def test_the_store_on_the_typed_road_comes_first_and_in_a_typed_place_only_one_that_is_there():
    def ids(sites):
        return [site.records[0].place_id for site in sites]
    assert ids(nearest_first(SHOPS, typed_place(street="Racetrack Road"))) == ["2", "1"]
    near, far = place("3", "QUILLIX", "T1", "8 MAIN ST", zip5="32223"), place("4", "QUILLIX", "T1", "9 MAIN ST", zip5="33101", city="MIAMI")
    other = place("5", "QUILLIX", "T1", "1 OTHER RD", zip5="32259", at=(30.08, -81.58))
    assert ids(nearest_first([far, other, near], typed_place("", "32259", "Main St"))) == ["3", "5", "4"]      # the one in Miami is on a MAIN ST too
    assert [site.on_road for site in nearest_first([far, other, near], typed_place("", "32259", "Main St"))] == [True, False, False]


def test_a_road_with_a_longer_or_a_shorter_name_is_another_road():
    pairs = (("A1A Beach Blvd", "1033 A1A BEACH BLVD", "3930 A1A S"), ("Park Place Blvd", "10 PARK PLACE BLVD", "10 PARK PL"), ("Port St Lucie Blvd", "9 PORT ST LUCIE BLVD", "9 PORT ST"), ("Old St Augustine Rd", "8 OLD ST AUGUSTINE RD", "8 OLD ST"))
    for typed, on_it, off_it in pairs:
        shops = [place("off", "QUILLIX #1", "T1", off_it), place("on", "QUILLIX #2", "T1", on_it)]
        assert [(site.records[0].place_id, site.on_road) for site in nearest_first(shops, typed_place(street=typed))] == [("on", True), ("off", False)], typed
        assert split(f"Quillix {typed}", places=shops) == ("Quillix", typed)
        assert split(f"Quillix {typed}", places=shops[:1]) == (f"Quillix {typed}", ""), typed


def listed(companies, places=(), typed="quill pizza", zip_code="", street="", city=""):
    """The order of the list when it came in as `companies` stand, each one a company or a (company, trade name) pair."""
    pool = [rank([], typed, city, limit=None, zip_code=zip_code, trade_names=[one])[0] if isinstance(one, tuple) else rank([one], typed, city, limit=None, zip_code=zip_code)[0] for one in companies]
    return [one.company.document_number for one in fitting_first(FakePlaces(list(places), [one.company for one in pool], MIDDLES), Found(pool, measured_from=zip_code or city), typed, city, zip_code, street)]


def test_of_companies_by_one_name_the_one_on_the_typed_road_comes_first():
    one, two = company("ONE", "QUILL PIZZA LLC", zip_code="32259"), company("TWO", "QUILL PIZZA INC")
    shop = place("1", "QUILL PIZZA", "TWO", "11 JOSE BLVD", zip5="32223")
    office = replace(company("SIX", "QUILL PIZZA CORP", zip_code="32223"), principal_address_1="12 JOSE BLVD")
    for zip_code in ("", "32259"):                          # with a ZIP code too: the road says which shop is meant, and the ZIP code only about where
        assert listed([one, two], [shop], zip_code=zip_code, street="Jose Blvd") == ["TWO", "ONE"], zip_code
        assert listed([one, two], [shop], zip_code=zip_code) == ["ONE", "TWO"], zip_code
    assert listed([company("ONE", "QUILL PIZZA LLC"), office], zip_code="", street="jose boulevard") == ["SIX", "ONE"]
    assert listed([one, replace(office, principal_zip="33101")], zip_code="32259", street="jose boulevard") == ["ONE", "SIX"]      # on a road of that name in Miami
    assert listed([one, office], zip_code="32259", street="jose boulevard") == ["ONE", "SIX"]                                       # its label says less, and nobody leaves the group of its label
    for zip_on_record in ("", None):
        assert listed([one, replace(office, principal_city="MIAMI", principal_zip=zip_on_record)], city="Jacksonville", street="jose boulevard") == ["ONE", "SIX"]
    longer = replace(company("LONG", "QUILL PIZZA DURBIN LLC", zip_code="32259"), principal_address_1="13 JOSE BLVD")
    assert listed([one, longer], street="Jose Blvd") == ["ONE", "LONG"]                                                             # another name keeps its place, on that road or not
    closed = replace(office, document_number="OLD", status_code="I")
    assert listed([one, closed], street="Jose Blvd") == ["ONE", "OLD"]


def test_a_trade_name_and_a_name_typed_as_one_word_count_too():
    one, office = company("ONE", "QUILL PIZZA LLC"), replace(company("SIX", "FERN HOLDINGS LLC"), principal_address_1="12 JOSE BLVD")
    trade = TradeName(document_number="SIX", trade_name="QUILL PIZZA", registration_number="X1", status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=FETCHED, fetched_at_is_approximate=False)
    assert listed([one, (office, trade)], street="Jose Blvd") == ["SIX", "ONE"]
    assert listed([one, replace(office, name_key="QUILL PIZZA", entity_name="QUILL PIZZA CO")], typed="quillpizza", street="Jose Blvd") == ["SIX", "ONE"]
    pharmacy = place("1", "FERN PHARMACY", "TWO", "11 JOSE BLVD")                                                                  # by another name, so it doesn't say where the pizza is
    assert listed([one, company("TWO", "QUILL PIZZA INC")], [pharmacy], street="Jose Blvd") == ["ONE", "TWO"]


def test_the_search_itself_puts_the_one_on_the_typed_road_first():
    companies = [company("ONE", "QUILL PIZZA LLC"), replace(company("SIX", "QUILL PIZZA CORP"), principal_address_1="12 JOSE BLVD")]
    found = with_sites(FakePlaces([], companies, {}), rank(companies, "quill pizza", "", limit=None), "quill pizza", street="Jose Blvd", reorder=Reordered)
    assert [candidate.company.document_number for candidate in found.pool] == ["SIX", "ONE"]


def test_the_last_step_ranks_with_the_name_and_the_street_taken_apart(monkeypatch):
    seen = []
    monkeypatch.setattr(app, "last_step", lambda _search, _places, read, name, *_: seen.append((read.business_name, read.street, name)))
    page_for([STORE, replace(MIAMI, street="7 RACE TRACK RD")], companies=elsewhere(), business_name="Invented Air Racetrack Road")
    assert seen == [("Invented Air", "Racetrack Road", "Invented Air")]


def test_a_card_begins_with_the_store_on_the_typed_road():
    chain = elsewhere()
    here = replace(MIAMI, street="7 RACE TRACK RD")
    page = page_for([STORE, here], companies=chain, business_name="Invented Air Racetrack Road")
    card = words(cards(page.text)[0])
    assert f"{wording.SITE_ON_ROAD} 7 Race Track Rd Miami, FL 33101" in card
    assert 'the business name "Invented Air" and the street "Racetrack Road"' in words(page.text)
    unchanged = words(page_for([STORE, here], companies=chain, business_name="Invented Air").text)
    assert wording.SITE_ON_ROAD not in unchanged
