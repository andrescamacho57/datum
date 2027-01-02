"""test_places.py: offline tests for src/datum/places.py, the sites beside the name search (leg N2).

Every business, street and number is invented. No database is opened: FakePlaces holds the
places in memory, and what Postgres does with the real statements is in the leg report.

Run from ~/datum:  pytest
"""

import re
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from itertools import permutations
from time import perf_counter

import pytest

import report_fixtures as fx
from datum import places as places_module
from datum.load_postgres import REPO_ROOT, TABLES
from datum.places import (
    AT_THE_ADDRESS, DIRECTIONS, ELSEWHERE, IN_THE_PLACE, NEAR_THE_PLACE, UNDER_ANOTHER_NAME, PLACE_COLUMNS, STREET_KINDS, AtAddress,
    TAX_RECORD_COLUMNS, FakePlaces, Found, Place, PostgresPlaces, Sign, Site, Typed, address_order, at_typed_address, companies_of, merge,
    nearest_first, only_fit, place_from_row, place_typed, road, road_on_record, sites_at, split_unit, what_fits,
    with_sites, without_inactive,
)
from datum.search import COMPANY_COLUMNS, Company, TradeName, rank, street_parts
from datum.web import site_text

PIPELINE_TESTS = REPO_ROOT / "pipeline" / "tests"
FETCHED = datetime(2026, 12, 24, 4, 3, tzinfo=timezone.utc)
MIDDLES = {"32259": (30.08, -81.58), "32223": (30.16, -81.63), "33101": (25.77, -80.20), "JACKSONVILLE": (30.33, -81.66)}


def company(number, name, status="A", city="BOSTON", zip_code="02110"):
    return Company(number, name, " ".join("".join(c if c.isalnum() else " " for c in name.upper()).split()), status, "FLAL", None, "1 HEAD OFFICE RD", city, "MA" if city == "BOSTON" else "FL", zip_code,
                   FETCHED.date(), "https://search.sunbiz.org/", FETCHED, False)


def place(place_id, name, number=None, street="11112 INVENTED BLVD", unit=None, zip5="32223", city="JACKSONVILLE", at=None, source=None, key=None):
    return Place(place_id, source or ("tax_roll" if place_id.startswith("tax") else "fdacs"), name, key or " ".join(Sign.read(name).words), street, unit, street.split()[0], city, zip5, "record" if zip5 else None,
                 *(at or (None, None)), number, f"https://records.example.test/{place_id}", f"record {place_id}", FETCHED, False)


def found_for(typed_name, companies, places, city="", zip_code="", street="", more=()):
    """The whole step as the app runs it: `companies` are what the name search returned, `more` are the others the database holds."""
    return with_sites(FakePlaces(places, [*companies, *more], MIDDLES), rank(companies, typed_name, city, limit=None, zip_code=zip_code), typed_name, city, zip_code, street)


def typed_place(city="", zip_code="", street=""):
    """What place_typed() makes of a typed place: the middle of a city stands under ""."""
    return Typed(city, zip_code, street, {("" if name == city.upper() else name): middle for name, middle in MIDDLES.items()})


def order(found):
    return [candidate.company.document_number for candidate in found.pool]


# --- the record ---

def test_a_place_without_a_source_or_a_utc_fetch_time_cannot_be_made():
    good = place("p1", "QUILL & FERN")
    values = [getattr(good, column) for column in PLACE_COLUMNS]
    for column, bad in (("source_url", ""), ("source_url", "records.example.test"), ("fetched_at", None), ("fetched_at", FETCHED.replace(tzinfo=None)),
                        ("fetched_at", FETCHED.astimezone(timezone(timedelta(hours=-5))))):
        with pytest.raises(ValueError, match="p1"):
            Place(*[bad if name == column else value for name, value in zip(PLACE_COLUMNS, values)])
    for bad in (None, FETCHED.replace(tzinfo=None)):
        with pytest.raises(ValueError, match="p1"):
            place_from_row([bad if name == "fetched_at" else value for name, value in zip(PLACE_COLUMNS, values)])
    row = [value.astimezone(timezone(timedelta(hours=-5))) if name == "fetched_at" else value for name, value in zip(PLACE_COLUMNS, values)]
    assert place_from_row(row) == good and place_from_row(row).fetched_at.utcoffset() == timedelta(0)   # a row's time is converted, and nothing else is touched


# --- names ---

@pytest.mark.parametrize("typed, words, number, is_store_number", [
    ("Quill and Fern", "QUILL FERN", "", False), ("quill & fern, inc.", "QUILL FERN", "", False), ("Marlow's", "MARLOWS", "", False), ("marlow\u2019s", "MARLOWS", "", False),
    ("Quill #1245", "QUILL", "1245", True), ("quill store 1245", "QUILL", "1245", True), ("Quill No. 7", "QUILL", "7", True), ("Quill 1245", "QUILL", "1245", False), ("Quill 21", "QUILL", "21", False),
    ("7 Quill", "7 QUILL", "", False), ("Quill #1245 Jacksonville", "QUILL", "1245", True), ("Quill store AB-12", "QUILL", "12", True), ("#24726", "24726", "", False), ("Store 24726", "STORE 24726", "", False), ("!!", "", "", False),
])
def test_a_typed_name_loses_what_the_mart_takes_off_a_sites_name(typed, words, number, is_store_number):
    assert Sign.read(typed) == Sign(tuple(words.split()), number, is_store_number)


def test_a_number_behind_a_name_is_a_stores_only_when_something_says_so():
    one, two, other = place("a", "QUILL #1245"), place("b", "QUILL #7"), place("c", "FERN #1245")
    assert [Sign.read("quill #1245").fit(record) for record in (one, two, other)] == [0, 1, 2]
    assert [Sign.read("quill 1245").fit(record) for record in (one, two, other)] == [0, 2, 2]   # QUILL 21 is a brand, and QUILL #7 is none of its stores
    assert order(found_for("quill 1245", [company("T8", "QUILLER LLC")], [place("c", "QUILL #7", "T2")], more=[RUNNER])) == ["T8"]
    assert [Sign.read("quill").fit(record) for record in (one, two, other)] == [0, 0, 2]
    assert Sign.read("!!").fit(one) == 2                                   # no words are in no name


@pytest.mark.parametrize("typed", ["Quill Fern #54", "Quill Fern 54", "Quill Fern #0054", "Quill Fern store 054"])
def test_a_store_number_is_the_same_with_and_without_the_zeros_before_it(typed):
    """The state's permits write # 0054 for the store whose sign and contract say #54. The name on a card was compared without the zeros, and the search was not."""
    fits = [Sign.read(typed).fit(place(f"p{number}", f"QUILL FERN {number}", key="QUILL FERN")) for number in ("# 0054", "#54", "# 0540", "# 540", "# 5")]
    assert fits[:2] == [0, 0] and set(fits[2:]) == {1 if "#" in typed or "store" in typed else 2}


# --- streets ---

@pytest.mark.parametrize("street, line, unit", [
    ("11112 Invented Blvd #8", "11112 INVENTED BLVD", "8"), ("11112 invented blvd, ste 8b", "11112 INVENTED BLVD", "8B"), ("11112 Invented Blvd Suite # 8", "11112 INVENTED BLVD", "8"),
    ("11112 Invented Blvd unit A-1.", "11112 INVENTED BLVD", "A-1"), ("11112 Invented Blvd 8", "11112 INVENTED BLVD", "8"), ("11112-24 Invented Blvd", "11112 INVENTED BLVD", "24"),
    ("11112 Invented Blvd apt 5", "11112 INVENTED BLVD", "5"), ("11112 Invented Blvd building C", "11112 INVENTED BLVD", "C"), ("11112 Invented Blvd store 7, Tampa", "11112 INVENTED BLVD", "7"),
    ("11112 Invented Blvd", "11112 INVENTED BLVD", ""), ("9 State Rd 13", "9 STATE RD 13", ""), ("9 US Hwy 1", "9 US HWY 1", ""), ("40 Bayview Dr", "40 BAYVIEW DR", ""),
    ("40 N Bay St", "40 N BAY ST", ""), ("40 Lot Ln", "40 LOT LN", ""), ("40 N Bay St Bay 3", "40 N BAY ST", "3"), ("11112 Invented Blvd 32259", "11112 INVENTED BLVD 32259", ""), ("", "", ""),
])
def test_a_typed_street_and_its_unit(street, line, unit):
    assert split_unit(street) == (line, unit)


def at(record, typed):
    return record in at_typed_address([record], road(typed))


@pytest.mark.parametrize("one, other", [
    ("200 S.R. 13", "200 state route 13"), ("200 FL-13", "200 state hwy 13 n"), ("1930 US Highway 1 S", "1930 U.S. 1"), ("200 SR 13", "200 SR13"), ("200 County Road 13A", "200 cr13a"),
    ("200 HWY A1A", "200 A1A N"), ("200 State Road A1A", "200 SR A1A"), ("200 SR 13A", "200 State Road 13a"), ("200 Hwy 17", "200 US Highway 17"), ("200 Route 17", "200 State Rd 17"),
    ("50 NE 9 ST", "50 ne 9th street"), ("10 N St. Johns Ave", "10 Saint Johns Ave"), ("10 Plaza Dr", "10 Plaza Dr"), ("20 N ST", "20 n street"), ("11112 INVENTED BV", "11112 invented"),
])
def test_two_ways_to_write_one_road(one, other):
    assert at(one, other) and at(other, one) and road(one).is_on(road(other)) and road(one).fits(road(other))


@pytest.mark.parametrize("record, typed", [
    ("200 State Road 13", "200 County Road 13"), ("200 US 17", "200 US 1"), ("200 Hwy 17", "200 US 19"), ("Old Invented Blvd", "Old Invented Blvd"), ("200 Invented Blvd", "201 Invented Blvd"), ("200 Invented Oak Blvd", "200 Invented Blvd"),
    ("1ST AVENUE N", "1st Avenue N"), ("Invented Blvd", "Invented Blvd"), ("200", "200"), ("200 N ST", "200 Oak St"), ("10 ST JOHNS AVE", "10 JOHNS AVE"), ("10 LANE AVE S", "10 S Avenue"),
])
def test_two_roads_or_a_line_with_no_house_number_never_agree(record, typed):
    assert not at(record, typed) and not road(record).is_on(road(typed))


def test_a_typed_line_can_go_on_with_the_name_of_the_plaza_and_one_street_inside_another_is_not_it():
    assert at("11112 INVENTED BLVD", "11112 Invented Blvd Claire Lane Center") and at("11112 INVENTED BLVD N", "11112 Invented Blvd N Claire Lane")
    assert not at("11112 INVENTED BLVD S", "11112 Invented Blvd N Claire Lane")
    for record, typed in (("200 STATE ROAD 13", "200 State Road 13 Claire Lane Center"), ("200 STATE ROAD 13 N", "200 SR 13 N Claire Lane Center"), ("1930 US HIGHWAY 1 S", "1930 US Highway 1 S Saint Augustine FL 32086"),
                          ("200 HWY A1A", "200 A1A Claire Center"), ("10 BROADWAY", "10 Broadway Claire Center"), ("10 N BROADWAY", "10 Broadway Claire Center")):
        assert at(record, typed)
    assert not at("10 OAK ST", "10 Oak Ave Claire Center") and not at("10 BROADWAY ST", "10 Broadway Ave Claire Center") and not at("200 STATE ROAD 13 S", "200 SR 13 N Claire Lane Center")
    for record, typed in (("10 PARK BLVD", "10 Park Plaza Blvd"), ("10 OAK RD", "10 Oak Grove Rd")):   # the loose rule S5 takes it when nothing better is on record
        assert road(record).is_on(road(typed)) and road(record).fits(road(typed)) and not at(record, typed)


def test_a_direction_or_a_kind_of_street_that_differs_is_another_street_and_one_left_out_says_nothing():
    for one, other in (("1000 NW 7TH AVE", "1000 SW 7TH AVE"), ("1000 NW 7TH AVE", "1000 NW 7TH ST")):
        assert not road(one).fits(road(other)) and not at(one, other) and road(one).is_on(road(other))
    for other in ("1000 7TH AVE", "1000 NW 7TH"):
        assert road("1000 NW 7TH AVE").fits(road(other)) and at("1000 NW 7TH AVE", other)


def test_the_app_reads_every_street_and_unit_of_the_marts_own_tests_as_the_mart_does():
    """The rows of two tests of the warehouse, read by the app. A line that the two would take apart in two ways hides a store from a search."""
    pairs = re.findall(r"^\s+\('([^']*)', '([^']*)', (true|false|null)\)", (PIPELINE_TESTS / "assert_street_lines_compare_as_written.sql").read_text(encoding="utf-8"), re.M)
    differ = {(one, other) for one, other, same in pairs if at(split_unit(one)[0], split_unit(other)[0]) != (same == "true")}
    assert len(pairs) > 100 and differ == {("10 PALM ST 5 S", "10 PALM ST S")}          # a unit between the street and its direction, which nobody types
    units = re.findall(r"^\s+\('(street_without_unit|unit_of_street)', '([^']*)', (?:null|'([^']*)')\)", (PIPELINE_TESTS / "assert_names_and_units_are_read_as_written.sql").read_text(encoding="utf-8"), re.M)
    differ = {line for macro, line, expected in units if split_unit(line)[macro == "unit_of_street"] != expected}
    assert len(units) > 90 and differ == {"10 PALM RD STE 5 JANE"}                     # in a record the line may go on with a person, and a typed 5 is a 5


def test_a_typed_street_is_never_kept():
    road_on_record.cache_clear()
    nearest_first([place("a", "QUILL", street="5 OAK ST")], typed_place("", "", "77 Typed Street"))
    sites_at(FakePlaces([place("a", "QUILL", street="77 OAK ST")]), "77 Oak Street")
    kept = road_on_record.cache_info().currsize
    road_on_record("5 OAK ST"), road_on_record("77 OAK ST")
    assert kept == road_on_record.cache_info().currsize == 2


def test_a_town_is_compared_once_however_many_stores_a_chain_has_there(monkeypatch):
    # Publix has about 900 locations. Comparing the town of each one again and again took half of its search.
    asked, real = [], places_module.same_city
    monkeypatch.setattr(places_module, "same_city", lambda typed, on_record: asked.append(on_record) or real(typed, on_record))
    owner = company("P1", "QUILL FERN INC", city="TAMPA")
    found = found_for("quill fern", [owner], [place(f"p{n}", "QUILL FERN", "P1", street=f"{n} INVENTED BLVD", city="OCALA") for n in range(1, 40)], city="Miami")
    asked.clear()
    assert not what_fits(found, "quill fern", "Miami")["P1"].agrees
    assert sorted(asked) == ["OCALA", "TAMPA"]


def test_the_app_takes_streets_and_store_numbers_apart_with_the_lists_of_the_mart():
    macros = (REPO_ROOT / "pipeline" / "macros" / "place_matching.sql").read_text(encoding="utf-8")
    listed = {short: re.findall("[A-Z]+", spellings) for short, spellings in re.findall(r"'([A-Z]+)': \[([^\]]*)\]", macros)}
    for ours, theirs in ((STREET_KINDS, "street_types"), (DIRECTIONS, "street_directions")):
        block = macros[macros.index(f"macro {theirs}()"):]
        mart = {short: listed[short] for short in re.findall(r"'([A-Z]+)': \[", block[:block.index("endmacro")])}
        assert mart and {spelling: short for short, spellings in mart.items() for spelling in spellings} == ours
    assert "((#| STORE| STR| NO[.]| UNIT) *#? *[A-Z]{0,3}-?[0-9].*| [0-9]{2,6})$" in macros and "(STORE|STR|NO|UNIT|LOCATION)?" in macros   # Sign.read() copies these two


# --- one site from several records ---

def ids(sites):
    return sorted(tuple(record.place_id for record in site.records) for site in sites)


def test_a_permit_and_a_tax_account_of_one_store_are_one_site_with_the_permit_first():
    permit, account = place("z1", "QUILL & FERN BOOKS # 2683", "T1"), place("tax1", "OTHER WORDS #2683", "T1", unit="8")
    for records in ([permit, account], [account, permit]):                # the order they arrive in changes nothing
        assert ids(merge(records)) == [("z1", "tax1")]
    site = merge([account, permit])[0]
    assert (site.first("unit"), site.document_number, site.first("latitude")) == ("8", "T1", "")   # what one record lacks comes from the other


@pytest.mark.parametrize("one, other", [
    (place("p1", "QUILL FERN"), place("tax1", "Quill Fern Bookstore")), (place("p1", "WINN QUILL"), place("tax1", "WINNQUILL")),   # no company on either: one name begins the other
    (place("p1", "QUILL", "T1", unit="8"), place("tax1", "QUILL", "T1", unit="08")), (place("p1", "QUILL", "T1", unit="A-1"), place("tax1", "QUILL", "T1", unit="A1")),
    (place("p1", "QUILL", "T1", city="JACKSONVILLE"), place("tax1", "QUILL", "T1", city="SAINT JOHNS")),         # one ZIP code under two towns
    (place("p1", "QUILL", "T1", zip5="32223"), place("tax1", "QUILL", "T1", zip5="32259")),                     # one town under two ZIP codes
    (place("p1", "QUILL", "T1"), place("p2", "QUILL", "T1")), (place("p1", "QF"), place("tax1", "QF")),              # one source twice, and a short name in full
    (place("p1", "QUILL", "T1", zip5="32223"), place("tax1", "QUILL", "T1", zip5=None, city=None)), (place("p1", "QUILL", "T1"), place("tax1", "QUILL", "T1", street="11112 INVENTED BOULEVARD")),
])
def test_records_of_one_store_that_write_it_differently_are_one_site(one, other):
    assert len(merge([one, other])) == 1


def test_a_permit_that_fits_two_units_goes_to_the_same_one_whatever_order_the_records_arrive_in():
    records = [place("p1", "QUILL & FERN", "T1"), place("tax1", "QUILL & FERN", "T1", unit="8"), place("tax2", "QUILL & FERN", "T1", unit="9")]
    assert {tuple(ids(merge(list(order)))) for order in permutations(records)} == {(("p1", "tax1"), ("tax2",))}


LIQUOR, SMOKE = place("tax1", "QUILL FERN LIQUOR", "T1", unit="2"), place("tax2", "QUILL FERN SMOKE", "T1", unit="4")


def names(sites):
    return sorted(tuple(record.place_name for record in site.records) for site in sites)


@pytest.mark.parametrize("permits, shops", [
    (["QUILL FERN SMOKE"], [("QUILL FERN LIQUOR",), ("QUILL FERN SMOKE",) * 2]), (["QUILL FERN LIQUOR"], [("QUILL FERN LIQUOR",) * 2, ("QUILL FERN SMOKE",)]),       # the same name
    (["QUILL FERN SMOKE SHOP"], [("QUILL FERN LIQUOR",), ("QUILL FERN SMOKE SHOP", "QUILL FERN SMOKE")]),                                                          # a name that begins alike
    (["QUILL FERN"], [("QUILL FERN",), ("QUILL FERN LIQUOR",), ("QUILL FERN SMOKE",)]), (["OSPREY NAILS"], [("OSPREY NAILS",), ("QUILL FERN LIQUOR",), ("QUILL FERN SMOKE",)]),   # fits both or neither
    (["QUILL FERN SMOKE", "OSPREY NAILS"], [("OSPREY NAILS",), ("QUILL FERN LIQUOR",), ("QUILL FERN SMOKE",) * 2]),                                                # one shop has its permit, and the next permit is not the other's for that
    (["QUILL FERN SMOKE", "QUILL FERN"], [("QUILL FERN",), ("QUILL FERN LIQUOR",), ("QUILL FERN SMOKE",) * 2]),
    (["QUILL FERN SMOKE", "QUILL FERN LIQUOR"], [("QUILL FERN LIQUOR",) * 2, ("QUILL FERN SMOKE",) * 2]),
])
def test_a_permit_without_a_unit_goes_to_the_shop_with_its_name_and_never_renames_another(permits, shops):
    """One company runs two shops at one address. Before, the permit of the smoke shop went to the first unit, and the liquor store was gone from the page."""
    for numbers in permutations(range(len(permits))):                     # neither the numbers of the permits and accounts nor their order changes it
        for liquor, smoke in (("tax1", "tax2"), ("tax2", "tax1")):
            records = [place(f"p{number}", name, "T1") for number, name in zip(numbers, permits)] + [replace(LIQUOR, place_id=liquor), replace(SMOKE, place_id=smoke)]
            assert all(names(merge(list(order))) == shops for order in permutations(records))


@pytest.mark.parametrize("unit, permits, shops", [
    ("QUILL FERN SMOKE", ["OSPREY NAILS", "QUILL FERN SMOKE"], [("OSPREY NAILS",), ("QUILL FERN SMOKE",) * 2]), ("QUILL FERN LIQUOR", ["QUILL FERN", "QUILL FERN LIQUOR"], [("QUILL FERN",), ("QUILL FERN LIQUOR",) * 2]),
    ("QUILL FERN SMOKE", ["OSPREY NAILS", "QUILL FERN"], [("OSPREY NAILS",), ("QUILL FERN", "QUILL FERN SMOKE")]), ("QUILL FERN #1", ["QUILL FERN #2", "QUILL FERN # 001"], [("QUILL FERN # 001", "QUILL FERN #1"), ("QUILL FERN #2",)]),
    ("HOLDINGS", ["OSPREY NAILS", "QUILL FERN SMOKE"], [("HOLDINGS",), ("OSPREY NAILS",), ("QUILL FERN SMOKE",)]), ("HOLDINGS", ["OSPREY NAILS"], [("OSPREY NAILS", "HOLDINGS")])])
def test_the_one_unit_at_an_address_goes_to_the_permit_that_fits_it_best_and_to_none_of_two_that_fit_it_equally(unit, permits, shops):
    for numbers in permutations(range(len(permits))):
        records = [place("tax1", unit, "T1", unit="4")] + [place(f"p{number}", name, "T1") for number, name in zip(numbers, permits)]
        assert all(names(merge(list(order))) == shops for order in permutations(records))


def test_a_permit_is_not_kept_apart_by_a_shop_in_another_town_and_an_account_without_a_unit_hides_nobody():
    here = place("tax1", "HOLDINGS", "T1", unit="2")
    assert names(merge([place("p1", "QUILL FERN", "T1"), here, replace(here, place_id="tax2", place_name="OSPREY", name_key="OSPREY", city="TAMPA", zip5="33601")])) == [("OSPREY",), ("QUILL FERN", "HOLDINGS")]
    permits = [replace(LIQUOR, place_id="p1", source="fdacs"), replace(SMOKE, place_id="p2", source="fdacs")]
    assert names(merge([*permits, place("tax1", "HOLDINGS", "T1")])) == [("QUILL FERN LIQUOR", "HOLDINGS"), ("QUILL FERN SMOKE",)]


@pytest.mark.parametrize("why, one, other", [
    ("two companies", place("p1", "QUILL & FERN", "T1"), place("tax1", "QUILL & FERN", "T2")),
    ("a company and none", place("p1", "QUILL & FERN", "T1"), place("tax1", "QUILL & FERN")),
    ("two units", place("p1", "QUILL & FERN", "T1", unit="8"), place("tax1", "QUILL & FERN", "T1", unit="9")),
    ("two names in one source", place("p1", "QUILL & FERN", "T1"), place("p2", "QUILL & FERN LIQUORS", "T1")),
    ("two names and no company", place("p1", "QUILL & FERN"), place("tax1", "OSPREY NAILS")),
    ("two names that begin alike", place("p1", "OSPREY BAGELS"), place("tax1", "OSPREY NAILS")),
    ("a word that is only begun", place("p1", "QUILL FERN"), place("tax1", "QUILL FERNANDINA")),
    ("a short name is no proof", place("p1", "QF"), place("tax1", "QF NAILS")),
    ("two streets", place("p1", "QUILL & FERN", "T1"), place("tax1", "QUILL & FERN", "T1", street="11112 OTHER BLVD")),
    ("two directions", place("p1", "QUILL", "T1", street="1000 NW 7TH AVE"), place("tax1", "QUILL", "T1", street="1000 SW 7TH AVE")),
    ("two kinds of street", place("p1", "QUILL", "T1", street="1000 7TH AVE"), place("tax1", "QUILL", "T1", street="1000 7TH ST")),
    ("two cities", place("p1", "QUILL & FERN", "T1"), place("tax1", "QUILL & FERN", "T1", city="TAMPA", zip5="33601")),
    ("two ZIP codes and no city", place("p1", "QUILL", "T1", city=None), place("tax1", "QUILL", "T1", city=None, zip5="33601")),
    ("two ZIP codes and one city", place("p1", "QUILL", "T1"), place("tax1", "QUILL", "T1", city=None, zip5="33601")),
    ("two cities that begin alike", place("p1", "QUILL", "T1", city="JACKSONVILLE", zip5=None), place("tax1", "QUILL", "T1", city="JACKSONVILLE BEACH", zip5=None)),
])
def test_records_that_are_not_plainly_of_one_store_stay_two_sites(why, one, other):
    assert len(merge([one, other])) == 2, why


def test_two_streets_without_a_house_number_are_two_sites():
    assert len(merge([place("p1", "QUILL", "T1", street="INVENTED BLVD"), place("tax1", "QUILL", "T1", street="OAK PLAZA")])) == 2
    assert len(merge([place("p1", "QUILL", "T1", street="INVENTED BLVD"), place("tax1", "QUILL", "T1", street="INVENTED BLVD")])) == 1


def test_a_third_record_has_to_be_of_one_site_with_every_record_there():
    records = [place("p1", "QUILL", "T1", street="1000 7TH AVE"), place("tax1", "QUILL", "T1", street="1000 NW 7TH AVE"), place("tax2", "QUILL", "T1", street="1000 SW 7TH AVE")]
    assert {tuple(ids(merge(list(order)))) for order in permutations(records)} == {(("p1", "tax1"), ("tax2",))}


def test_the_records_of_a_crowded_address_are_put_together_in_a_moment():
    crowd = [place(f"{source}{n}", f"SHOP{n} INVENTED", f"T{n}" if n % 2 else None, unit=str(n), key=f"S{n:04d} INVENTED") for n in range(2500) for source in ("p", "tax")]
    started = perf_counter()
    assert len(merge(crowd)) == 2500 and perf_counter() - started < 5      # comparing every record with every other took 16 seconds


# --- near and far ---

def test_the_site_at_the_typed_address_comes_first_then_the_typed_zip_code_then_the_nearest():
    here = place("a", "QUILL", "T1", street="5 OAK ST", zip5="33101", at=(25.77, -80.20))
    in_zip = place("b", "QUILL", "T1", street="6 OAK ST", zip5="32259", at=(30.20, -81.58))    # in the ZIP code, eight miles from its middle
    near = place("c", "QUILL", "T1", street="7 OAK ST", zip5="32223", at=(30.09, -81.58))      # under a mile from that middle, in the next ZIP code
    far = place("d", "QUILL", "T1", street="8 OAK ST", zip5="33101", at=(25.77, -80.20))
    nowhere = place("e", "QUILL", "T1", street="4 OAK ST", zip5=None)
    typed = typed_place("", "32259", "5 Oak Street #2")
    assert [site.records[0].place_id for site in nearest_first([nowhere, far, near, in_zip, here], typed)] == ["a", "b", "c", "d", "e"]
    assert nearest_first([nowhere], typed)[0].miles is None                # no position and no ZIP code: not in the middle of anything


def test_of_two_sites_near_the_typed_zip_code_the_nearer_comes_first():
    farther, nearer = place("a", "QUILL", "T1", at=(30.28, -81.58), street="1 OAK ST"), place("b", "QUILL", "T1", at=(30.18, -81.58), street="2 OAK ST")
    assert [site.records[0].place_id for site in nearest_first([farther, nearer], typed_place("", "32259"))] == ["b", "a"]


def test_a_position_on_record_counts_before_the_middle_of_a_zip_code():
    permit, account = place("p1", "QUILL", "T1", at=(30.28, -81.58)), place("tax1", "QUILL", "T1", zip5="32259", city="JACKSONVILLE")   # the account's ZIP code would put the store at 0 miles
    site, = nearest_first([permit, account], typed_place("", "32259"))
    assert len(site.records) == 2 and 13 < site.miles < 15 and site.has_position
    assert not nearest_first([account], typed_place("", "32259"))[0].has_position


def test_one_record_of_a_site_is_enough_to_say_where_it_is():
    permit, account = place("p1", "QUILL", "T1", zip5="32223"), place("tax1", "QUILL", "T1", zip5="32259", street="11112 N INVENTED BLVD")
    site, = nearest_first([permit, account], typed_place("", "32259", "11112 Invented Blvd"))
    assert len(site.records) == 2 and typed_place("", "32259").step(site) == 0 and typed_place("", "32259").holds(site) and typed_place("", "32223").holds(site)
    assert site.here and nearest_first([permit, account], typed_place("", "", "11112 S Invented Blvd"))[0].here       # the permit gives no direction
    assert not nearest_first([account], typed_place("", "", "11112 S Invented Blvd"))[0].here


def test_a_record_with_no_position_is_put_in_the_middle_of_its_zip_code_and_a_city_stands_in_for_a_zip_code_nothing_is_on_record_in():
    account = place("tax1", "QUILL", "T1", zip5="32223")
    assert 5 < nearest_first([account], typed_place("", "32259"))[0].miles < 7
    assert 11 < nearest_first([account], typed_place("Jacksonville", "32299"))[0].miles < 13
    assert nearest_first([account], Typed())[0].miles is None
    from_what = [typed.measured_from for typed in (typed_place("Jacksonville", "32259"), typed_place("Jacksonville", "32299"), typed_place("Jacksonville"), typed_place("", "32299"), Typed())]
    assert Typed("Nowhere", "", "", {"32223": (30.16, -81.63)}).measured_from == ""
    assert from_what == ["32259", "Jacksonville", "Jacksonville", "", ""]


def test_near_a_typed_zip_code_is_25_miles_and_a_typed_city_is_that_city():
    def step(typed, **where):
        return typed.step(nearest_first([place("a", "QUILL", "T1", **where)], typed)[0])
    typed = typed_place("Tampa", "32259")                          # with a ZIP code typed, the city is not asked
    assert [step(typed, zip5="32259"), step(typed, zip5="32223"), step(typed, zip5="33101"), step(typed, zip5=None, city="TAMPA")] == [0, 1, 2, 2]
    assert [step(typed, zip5="1", at=(30.08 + miles / 69, -81.58)) for miles in (24.9, 25.1)] == [1, 2]
    assert [step(typed, zip5="1", at=(30.08, -81.58 + east)) for east in (0.41, 0.43)] == [1, 2]   # a degree of longitude is 59.7 miles here, not 69
    assert [step(typed_place("St. Johns"), city=city) for city in ("SAINT JOHNS", "JACKSONVILLE", None)] == [1, 2, 2]
    assert step(Typed(), city="JACKSONVILLE") == 2


# --- the order of the companies ---

BRAND, RUNNER, OLD = company("T1", "QUILL & FERN COMPANY"), company("T2", "MERIDIAN EAST LLC"), company("T3", "QUILL FERN NAILS LLC", "I")


def stores(count, number="T2", name="QUILL & FERN #", **where):
    return [place(f"p{number}{at}", f"{name}{100 + at}", number, street=f"{at + 1} OAK ST", key="QUILL FERN", **where) for at in range(count)]


def test_the_company_behind_most_of_the_stores_by_the_typed_name_comes_first_with_its_nearest_store():
    found = found_for("quill and fern", [BRAND, OLD], [*stores(3, zip5="33101"), place("near", "QUILL & FERN", "T2", zip5="32223")], zip_code="32259", more=[RUNNER])
    assert order(found) == ["T2", "T1", "T3"] and found.by_site_alone == {"T2"}
    assert found.sites["T2"][0].records[0].place_id == "near" and len(found.sites["T2"]) == 4
    assert "T1" not in found.sites                                        # a company with no site on record has none, and nothing is made up
    assert not found.pool[0].found_by_registered_name and not found.pool[0].exact_name   # its card may not say its registered name was found, and rule S4 keeps its level


def test_under_three_stores_or_not_most_of_them_a_company_joins_its_group_from_behind():
    other = company("T4", "OSPREY SOUTH LLC")
    assert order(found_for("quill and fern", [BRAND, OLD], stores(2), more=[RUNNER])) == ["T1", "T3", "T2"]
    assert order(found_for("quill and fern", [BRAND, OLD], stores(3), more=[RUNNER])) == ["T2", "T1", "T3"]
    assert order(found_for("quill and fern", [BRAND], stores(3) + stores(3, "T4"), more=[RUNNER, other])) == ["T1", "T2", "T4"]   # half is not most
    assert order(found_for("quill and fern", [BRAND], stores(3) + stores(4, "T4"), more=[RUNNER, other])) == ["T4", "T1", "T2"]
    third = company("T5", "HERON NORTH LLC")
    assert order(found_for("quill and fern", [BRAND], stores(3) + stores(5, "T4") + stores(4, "T5"), more=[RUNNER, other, third])) == ["T1", "T4", "T5", "T2"]   # nobody has most: the one with more stores first


def test_a_company_with_a_store_passes_the_ones_whose_name_lacks_a_typed_word_and_a_chain_stays_in_its_group():
    near_name, local = company("T8", "QUILLER LLC"), company("T5", "QUILL FERN GARDENS LLC", city="JACKSONVILLE")
    assert order(found_for("quill and fern", [BRAND, near_name], stores(1), more=[RUNNER])) == ["T1", "T2", "T8"]
    assert order(found_for("quill and fern", [BRAND, local], stores(3, city="TAMPA"), city="Jacksonville", more=[RUNNER])) == ["T5", "T2", "T1"]


def test_a_company_that_a_site_brings_in_keeps_the_match_of_its_own_name():
    missed = company("T9", "QUILL FERN SOUTH LLC")                        # its name holds every word, and the name search's own list did not reach it
    candidate, = found_for("quill and fern", [], stores(1, "T9"), more=[missed]).pool
    assert candidate.every_word and candidate.found_by_registered_name


def test_a_store_in_the_typed_place_counts_as_the_place_agreeing_and_one_elsewhere_does_not():
    local = company("T5", "QUILL FERN GARDENS LLC", city="JACKSONVILLE")
    one_store = stores(1, city="JACKSONVILLE")
    assert order(found_for("quill and fern", [BRAND, local], one_store, city="Jacksonville", more=[RUNNER])) == ["T5", "T2", "T1"]
    assert order(found_for("quill and fern", [BRAND, local], stores(1, city="TAMPA"), city="Jacksonville", more=[RUNNER])) == ["T5", "T1", "T2"]


def test_a_company_the_name_search_found_already_is_moved_and_never_listed_twice():
    close = company("T6", "MARLOWE EAST INC")                             # a name close to the typed one, without the word MARLOWS
    found = found_for("marlows", [company("T7", "MARLOWS BARGE LLC"), close], [place("p1", "MARLOW'S #4", "T6")])
    assert order(found) == ["T7", "T6"] and not found.by_site_alone
    lower = company("T8", "MARLOWE LLC")
    assert order(found_for("marlows", [lower, close], [place("p1", "MARLOW'S #4", "T6")])) == ["T6", "T8"]
    assert order(found_for("marlows", [lower, replace(close, status_code="I")], [place("p1", "MARLOW'S #4", "T6")])) == ["T8", "T6"]   # an inactive one keeps its place


def test_when_the_stores_name_more_companies_than_can_join_the_one_in_the_typed_place_joins_and_its_own_record_is_compared_too(monkeypatch):
    monkeypatch.setattr(places_module, "MOST_ADDED", 1)
    local, big = company("T9", "MERIDIAN WEST LLC", city="JACKSONVILLE"), company("T4", "OSPREY SOUTH LLC")
    found = found_for("quill and fern", [BRAND], stores(5, "T4", city="TAMPA") + stores(1, "T9") + [place("far", "QUILL & FERN", "T9", street="90 OAK ST", city="TAMPA")], city="Jacksonville", more=[local, big])
    assert order(found) == ["T9", "T1"] and found.pool[0].city_match
    park = place("park", "QUILL & FERN", "T9", street="80 OAK ST", city="JACKSONVILLE PARK", at=(27.80, -81.66))             # a far town that begins with the typed one is the typed place here too
    assert order(found_for("quill and fern", [BRAND], stores(5, "T4", city="TAMPA") + [park], city="Jacksonville", more=[local, big])) == ["T9", "T1"]
    # The ones that could not join are no less there. T4 joins with its two stores in the ZIP code, and T9 is cut off with one: so T4 may not seem to be the only one.
    theirs = [replace(record, zip5=HERE) for record in stores(2, "T4")]
    for its_zip, alone in ((HERE, ""), (NEAR, "T4")):
        found = found_for("quill and fern", [BRAND], [*theirs, place("one", "QUILL & FERN", "T9", street="90 OAK ST", zip5=its_zip)], zip_code=HERE, more=[local, big])
        assert "T4" in order(found) and "T9" not in order(found)
        assert only_fit(found.pool, what_fits(found, "quill and fern", zip_code=HERE)) == alone, its_zip


def test_an_inactive_company_is_shown_last_with_its_store_and_passes_nobody():
    gone = company("T9", "MERIDIAN WEST LLC", "I")
    found = found_for("quill and fern", [company("T8", "QUILLER LLC")], stores(3, "T9"), more=[gone])
    assert order(found) == ["T8", "T9"] and len(found.sites["T9"]) == 3


def test_with_no_store_by_the_name_the_list_is_the_name_searchs_own():
    companies = [BRAND, OLD, company("T5", "QUILL FERN GARDENS LLC", city="JACKSONVILLE")]
    pool = rank(companies, "quill and fern", "Jacksonville", limit=None)
    found = found_for("quill and fern", companies, [place("x", "OSPREY NAILS", "T1")], city="Jacksonville")
    assert found.pool == pool
    assert [site.records[0].place_name for site in found.sites["T1"]] == ["OSPREY NAILS"]   # a company found by its own name shows the sites it has under another one

    class Refuses(FakePlaces):
        def named(self, words, city, zip_code):
            raise AssertionError("no words are in every name")
    assert with_sites(Refuses(), pool, "", "").pool == pool


def test_a_store_whose_record_names_no_company_is_kept_apart_and_never_takes_the_one_beside_it():
    alone, permit = place("p1", "QUILL & FERN", street="5 OAK ST"), place("p2", "QUILL & FERN BOOKS", street="6 OAK ST")
    account = place("tax2", "QUILL & FERN BOOKS", "T1", street="6 OAK ST")
    found = found_for("quill and fern", [BRAND], [alone, permit, account])
    assert ids(found.without_a_company) == [("p1",), ("p2",)] and ids(found.sites["T1"]) == [("tax2",)]
    miami = place("p3", "QUILL & FERN", street="7 OAK ST", zip5="33101", at=(25.77, -80.20))
    assert ids(found_for("quill and fern", [BRAND], [miami, alone], zip_code="32259").without_a_company) == [("p1",)]   # with a place typed, only the ones there
    assert ids(found_for("quill and fern", [], [miami], zip_code="32259", street="7 Oak St").without_a_company) == [("p3",)]   # and the one at the typed address, however far the ZIP code is


def test_stores_whose_company_nobody_could_settle_count_when_most_is_asked():
    unsettled = [place(f"u{n}", "QUILL & FERN", street=f"{n + 50} OAK ST") for n in range(3)]
    assert order(found_for("quill and fern", [BRAND, OLD], stores(3) + unsettled, more=[RUNNER])) == ["T1", "T3", "T2"]      # three of six
    assert order(found_for("quill and fern", [BRAND, OLD], stores(4) + unsettled, more=[RUNNER])) == ["T2", "T1", "T3"]      # four of seven


def test_all_sites_of_a_company_are_read_and_the_ones_by_the_typed_name_come_first():
    other_name = place("nails", "OSPREY NAILS", "T2", street="99 OAK ST", zip5="32259")
    found = found_for("quill and fern", [], [*stores(3), other_name], zip_code="32259", more=[RUNNER])
    assert [site.records[0].place_id for site in found.sites["T2"]] == ["pT20", "pT21", "pT22", "nails"]   # the nearest of all four is last: a page may not call the first the nearest
    numbered = found_for("quill and fern #102", [], [*stores(3), other_name], zip_code="32259", more=[RUNNER])
    assert numbered.sites["T2"][0].records[0].place_name == "QUILL & FERN #102" and order(numbered) == ["T2"]


def test_when_there_are_more_sites_than_are_read_nobody_is_moved_first_and_the_answer_says_so(monkeypatch):
    companies, places = [BRAND, OLD], [*stores(4, zip5="33101"), place("znear", "QUILL & FERN", "T2", street="80 OAK ST", zip5="32259")]
    whole = found_for("quill and fern", companies, places, more=[RUNNER])
    assert whole.all_read and whole.all_named
    monkeypatch.setattr(places_module, "MOST_SITES", 4)
    found = found_for("quill and fern", companies, places, zip_code="32259", more=[RUNNER])
    assert not found.all_read and not found.all_named and order(found)[0] == "T2" and found.sites["T2"][0].records[0].place_id == "znear"      # the ones in the typed ZIP code are read first
    assert order(found_for("quill and fern", companies, places, more=[RUNNER])) == ["T1", "T3", "T2"]                 # it has all four that were read, and nobody knows of how many


def test_the_kept_sites_hold_the_ones_by_the_typed_name_when_the_company_has_more_than_are_read(monkeypatch):
    monkeypatch.setattr(places_module, "MOST_SITES", 2)
    many = [place(f"a{n}", "OSPREY NAILS", "T2", street=f"{n + 1} ELM ST") for n in range(5)]
    found = found_for("quill and fern", [], [*many, place("z", "QUILL & FERN", "T2", street="80 OAK ST")], more=[RUNNER])
    assert [site.records[0].place_id for site in found.sites["T2"]] == ["z", "a0", "a1"] and not found.all_read


def test_a_location_with_no_city_on_record_stands_after_the_others_when_no_place_was_typed():
    nowhere, tampa = place("a", "QUILL", "T1", city=None, street="1 OAK ST"), place("b", "QUILL", "T1", city="TAMPA", street="2 OAK ST")
    assert [site.records[0].place_id for site in nearest_first([nowhere, tampa], Typed())] == ["b", "a"]


# --- the businesses at an address ---

def test_the_typed_unit_comes_first_and_the_others_follow_in_the_order_of_their_units():
    plaza = [place("p1", "OSPREY NAILS", unit="14"), place("p2", "QUILL & FERN", "T1"), place("tax2", "QUILL & FERN", "T1", unit="8"), place("p3", "HERON CAFE", unit="2"),
             place("p4", "PLAZA OWNER LLC"), place("p5", "ELSEWHERE", street="11112 INVENTED OAK BLVD"), place("p6", "FAR AWAY", city="MIAMI", zip5="33101"),
             place("p7", "OTHER TOWN NAME", city="SAINT JOHNS", unit="A")]
    backend = FakePlaces(plaza, middles=MIDDLES)
    at = sites_at(backend, "11112 Invented Boulevard #8", "Jacksonville", "32223")
    assert at.unit == "8" and ids(at.in_unit) == [("p2", "tax2")]
    assert [site.records[0].place_id for site in at.others] == ["p3", "p1", "p7", "p4"]   # 2, 14, then the unit with no number, then none
    nobody = sites_at(backend, "11112 Invented Blvd #99", "Jacksonville")
    assert nobody.unit == "99" and nobody.in_unit == () and len(nobody.others) == 5       # the unit is not on record: the page can say so and list the rest
    assert len(sites_at(backend, "11112 Invented Blvd").others) == 6                      # no place typed: every city
    assert sites_at(backend, "11112 Invented Boulevard", "Jacksonville", "32223", "suite 8") == at                      # the unit beside the street, as the extraction step hands it on
    assert sites_at(backend, "11112 Invented Blvd #14", typed_unit="#8").unit == "14" and sites_at(backend, "11112 Invented Blvd", typed_unit="").unit == ""
    assert sites_at(backend, "11112 Invented Blvd #0").in_unit == ()                      # a unit of nothing but zeros is not the lack of one


def test_an_address_lists_the_typed_town_and_another_one_only_when_nothing_is_there():
    def names(places, city="", zip_code=""):
        return {site.records[0].place_id for site in sites_at(FakePlaces(places, middles=MIDDLES), "11112 Invented Blvd", city, zip_code).others}
    here, same_block = place("here", "QUILL"), place("block", "FERN", city="SAINT JOHNS")                      # one ZIP code under two towns
    next_town, far = place("next", "OSPREY", city="SAINT JOHNS", zip5="32259"), place("far", "HERON", city="MIAMI", zip5="33101")
    everyone = [here, same_block, next_town, far]
    assert names(everyone, "Jacksonville") == names(everyone, "", "32223") == names(everyone, "Jacksonville", "32299") == {"here", "block"}
    assert names([next_town, far], "Jacksonville") == names([next_town, far], "", "32223") == {"next"}         # nothing there: what is within 25 miles
    no_zip, other_no_zip = place("here", "QUILL", zip5=None), place("other", "FERN", city="MIAMI", zip5=None)
    assert names([no_zip, other_no_zip], "Jacksonville") == {"here"}                                           # two records without a ZIP code share none
    assert names([far], "Jacksonville") == set() and names([place("nowhere", "HERON", city=None, zip5=None)], "Jacksonville") == set()


@pytest.mark.parametrize("one, other", [("RACE TRACK RD", "RACETRACK RD"), ("RED BUG LAKE RD", "REDBUG LAKE RD"), ("P G A BLVD", "PGA BLVD"), ("MC DUFF AVE S", "MCDUFF AVE"), ("PONCE DE LEON BLVD", "PONCEDELEON BLVD")])
def test_an_address_lists_the_shops_under_both_spellings_of_its_street_whichever_was_typed(one, other):
    # Decision d79. On Jan 2, 2027 the live site had 8 companies for "2750 race track rd" and 2 for "2750 racetrack rd".
    places = [place("one", "QUILL", "T1", street=f"2750 {one}"), place("other", "FERN", "T2", street=f"2750 {other}"), place("next", "HERON", "T3", street=f"2751 {one}")]
    for typed in (one, other):
        for held in (places, places[:1], places[1:2]):                         # both on record, and each alone
            at = sites_at(FakePlaces(held, middles=MIDDLES), f"2750 {typed.lower()}", "Jacksonville")
            assert {site.records[0].place_id for site in at.others} == {one.place_id for one in held} - {"next"}, (typed, len(held))
    plaza = sites_at(FakePlaces(places), f"2750 {one} Claire Center")                # the plaza's name behind the street
    assert {site.records[0].place_id for site in plaza.others} == {"one", "other"}
    wrong_kind = sites_at(FakePlaces(places), "2750 " + re.sub(" (RD|BLVD|AVE)( S)?$", " Ct", other))   # a wrong kind of street is forgiven for both spellings or for none
    assert {site.records[0].place_id for site in wrong_kind.others} == {"one", "other"}


@pytest.mark.parametrize("one, other", [("PALM A", "PALMA AVE"), ("GLEN N DR", "GLENN DR"), ("ST JOHNS AVE", "STJOHNS AVE"), ("1 17 ST", "11 7 ST"), ("1 17 ST", "117 ST"), ("1 234 ST", "12 34 ST"), ("OCEAN A", "OCEANA DR")])
def test_a_unit_letter_a_direction_and_a_kind_of_street_never_make_one_street_of_two(one, other):
    places = [place("one", "QUILL FERN", "T1", street=f"10 {one}"), place("other", "QUILL FERN", "T1", source="tax_roll", street=f"10 {other}")]
    for typed, mine, held in ((one, "one", places[1:]), (other, "other", places[:1])):
        assert [site.records[0].place_id for site in sites_at(FakePlaces(places), f"10 {typed}").others] == [mine]
        assert sites_at(FakePlaces(held), f"10 {typed}").others == ()
    assert len(merge(places)) == 2


def test_the_shops_of_two_numbered_streets_stay_apart_and_one_shop_under_both_spellings_is_one():
    streets = [place("a", "QUILL", "T1", street="9 1 17 ST"), place("b", "FERN", "T2", street="9 11 7 ST")]
    assert [site.records[0].place_id for site in sites_at(FakePlaces(streets), "9 11 7 st").others] == ["b"]
    (one,) = merge([place("p", "QUILL FERN", "T1", street="2750 RACE TRACK RD"), place("t", "QUILL FERN", "T1", source="tax_roll", street="2750 RACETRACK RD")])
    assert len(one.records) == 2
    assert len(merge([place("p", "QUILL FERN", "T1", street="2750 RACE TRACK RD"), place("t", "QUILL FERN", "T1", source="tax_roll", street="2750 RACETRACK RD", city="MIAMI", zip5="33101")])) == 2


def test_an_address_keeps_the_typed_side_of_town_and_forgives_a_wrong_one_only_when_nothing_fits():
    avenue, street = place("ave", "QUILL", street="1000 NW 7TH AVE"), place("st", "FERN", street="1000 SW 7TH ST")
    def names(typed):
        return [site.records[0].place_id for site in sites_at(FakePlaces([avenue, street]), typed).others]
    assert names("1000 nw 7th avenue") == ["ave"] and names("1000 SW 7 St") == ["st"] and sorted(names("1000 7th")) == ["ave", "st"]
    assert sorted(names("1000 NE 7th Rd")) == ["ave", "st"]


def test_an_address_lists_the_street_that_was_typed_and_one_inside_its_name_only_when_that_is_all_there_is():
    park, plaza = place("park", "QUILL", street="10 PARK BLVD"), place("plaza", "FERN", street="10 PARK PLAZA BLVD")
    def names(places, typed):
        return [site.records[0].place_id for site in sites_at(FakePlaces(places), typed).others]
    assert names([park, plaza], "10 Park Plaza Blvd") == ["plaza"] and names([park, plaza], "10 park blvd") == ["park"]
    assert names([park], "10 Park Plaza Blvd") == ["park"]


@pytest.mark.parametrize("whole, part, typed", [("10 PARK PLACE BLVD", "10 PARK PL", "10 Park Place Blvd"), ("100 VILLAGE SQUARE PKWY", "100 VILLAGE SQ", "100 Village Square Pkwy Claire Center"),
                                                ("10 N ST JOHNS AVE", "10 N ST", "10 N St Johns Ave")])
def test_a_street_whose_name_begins_with_anothers_is_not_the_other_while_a_record_has_the_whole_of_it(whole, part, typed):
    places = [place("whole", "QUILL FERN", "T1", street=whole), place("part", "QUILL FERN", "T1", street=part)]
    assert [site.records[0].place_id for site in sites_at(FakePlaces(places), typed).others] == ["whole"]
    assert {site.records[0].place_id: site.here for site in nearest_first(places, typed_place("Jacksonville", street=typed))} == {"whole": True, "part": False}
    assert [site.records[0].place_id for site in sites_at(FakePlaces(places[1:]), typed).others] == ["part"]


def test_a_longer_street_name_in_another_part_of_the_state_does_not_hide_the_typed_street():
    # A note can name a plaza that no record names. Miami has a street that is really called so.
    typed = "10 Beach Blvd Plaza"
    here = place("here", "QUILL FERN", "T1", street="10 BEACH BLVD")
    far = place("far", "QUILL FERN", "T1", street="10 BEACH BLVD PLAZA", city="MIAMI", zip5="33101")
    near = place("near", "QUILL FERN", "T1", street="10 BEACH BLVD PLAZA", city="SAINT JOHNS", zip5="32259")
    def listed(places, city="", zip_code=""):
        return [site.records[0].place_id for site in sites_at(FakePlaces(places, middles=MIDDLES), typed, city, zip_code).others]
    assert listed([here, far], "Jacksonville") == listed([here, far], "", "32223") == ["here"]
    assert listed([replace(here, zip5=None, zip_from=None), far], "Jacksonville") == ["here"]   # by its town alone, with no distance
    assert listed([here, near], "Jacksonville") == ["near"]                               # 17 miles away, and the whole of what was typed
    assert listed([here, far]) == ["far"]                                                 # no place typed: the whole of what was typed wins
    assert listed([far], "Jacksonville") == []
    assert [(site.records[0].place_id, site.here) for site in nearest_first([here, far], typed_place("Jacksonville", street=typed))] == [("here", True), ("far", False)]


def test_a_theater_without_a_zip_code_is_found_by_the_zip_code_of_its_street_neighbor():
    # "Cinemark 32259", typed by Andres on Dec 24, 2026: the shopping center has no ZIP code on any record (ruling R36).
    theater = place("tax:65-1", "CINEMARK DURBIN PARK AND XD", "T1", street="435 DURBIN PAVILION DR", city="SAINT JOHNS", zip5=None)
    lent = replace(theater, near_zip5="32259")
    miami = place("tax:23-1", "CINEMARK", "T1", street="1 INVENTED AVE", city="MIAMI", zip5="33101")
    def seen(*places):
        typed = place_typed(FakePlaces(places, middles=MIDDLES), list(places), "", "32259")
        return [(site.records[0].place_id, site.miles is not None, site.near) for site in nearest_first(list(places), typed)]
    assert seen(miami, lent) == [("tax:65-1", True, True), ("tax:23-1", True, False)]
    assert seen(miami, theater) == [("tax:23-1", True, False), ("tax:65-1", False, False)]     # what the page did before
    assert typed_place(zip_code="32259").holds(Site((lent,))) is False                          # near the ZIP code, and never said to be in it


def test_a_neighbors_zip_code_says_nothing_beside_the_sites_own():
    real = place("a", "FERN CAFE", "T1", street="1 INVENTED AVE", city="MIAMI", zip5="33101")
    lent = replace(place("b", "FERN CAFE", "T1", street="1 INVENTED", city="MIAMI", zip5=None), near_zip5="32259")
    typed = place_typed(FakePlaces([real, lent], middles=MIDDLES), [real, lent], "", "32259")
    assert [(len(site.records), site.miles > 100, site.near) for site in nearest_first([real, lent], typed)] == [(2, True, False)]


def test_with_no_exact_line_the_typed_direction_still_counts():
    north, south = place("n", "QUILL", street="10 OAK BLVD N"), place("s", "FERN", street="10 OAK BLVD S")
    assert [site.records[0].place_id for site in sites_at(FakePlaces([north, south]), "10 Oak Grove Blvd N").others] == ["n"]


@pytest.mark.parametrize("stored, typed", [("200 STATE ROAD 13", "200 SR-13"), ("200 US HIGHWAY 17", "200 Hwy 17 n"), ("50 NE 9 ST", "50 ne 9th st"), ("50 NE 9TH ST", "50 ne 9 st"),
                                           ("10 PLAZA DR", "10 plaza dr"), ("10 PLAZA DR", "10 Plaza Dr Claire Lane Center"), ("20 N ST", "20 n st"), ("20 NORTH STREET", "20 n st"), ("20 N ST", "20 north street"), ("200 S OCEAN HWY A1A", "200 ocean a1a"),
                                           ("200 STATE ROAD 13", "200 SR13"), ("200 COUNTY RD 13A", "200 cr13a"), ("200 US HIGHWAY 1", "200 US1"), ("200 SR13", "200 State Road 13"), ("200 CR13A", "200 Hwy 13A"),
                                           ("10 OLD SAINT IVES RD", "10 old st ives rd"), ("10 LANE AVE S", "10 lane avenue")])
def test_the_database_is_asked_with_words_that_find_every_way_to_write_the_road(stored, typed):
    assert len(sites_at(FakePlaces([place("p1", "QUILL", street=stored)]), typed).others) == 1


@pytest.mark.parametrize("street", ["", "Invented Blvd", "11112", "11112 Blvd"])
def test_a_street_with_no_number_or_no_name_lists_nobody(street):
    at = sites_at(FakePlaces([place("p1", "OSPREY NAILS"), place("p2", "HERON CAFE", street="11112 N ST")]), street)
    assert (at.in_unit, at.others) == ((), ())


# --- Postgres ---

class Connection:
    def __init__(self, rows):
        self.rows, self.asked, self.inside = rows, [], False

    @contextmanager
    def transaction(self):                  # the savepoint a question is asked in
        self.inside = True
        yield
        self.inside = False

    def execute(self, sql, values):
        assert self.inside, "a question outside a savepoint would leave the connection unusable when it fails"
        self.asked.append((" ".join(sql.split()), values))
        return self

    def fetchall(self):
        return self.rows.pop(0)


def test_the_app_asks_for_columns_the_loader_loads_and_with_the_expression_of_its_index():
    table = next(table for table in TABLES if table.name == "company_places")
    assert set(PLACE_COLUMNS) <= {name for name, _ in table.columns}
    expression = dict(table.indexes)["name_words"].removeprefix("using gin (").removesuffix(")")
    assert f"where {expression} @> " in PostgresPlaces.NAMED_SQL          # another expression would read the whole table for every search


def test_every_question_reads_rows_into_places_and_sends_what_was_typed_as_a_parameter_only():
    good = place("p1", "QUILL & FERN", "T1")
    row = tuple(getattr(good, column) for column in PLACE_COLUMNS)
    conn = Connection([[row], [row], [row], [tuple(getattr(BRAND, column) for column in COMPANY_COLUMNS)]])
    backend = PostgresPlaces(conn)
    assert backend.named(["QUILL", "FERN"], "St. Johns", "32259") == backend.of_companies(["T1"], "", "") == backend.at_house_number("11112", ["INVENTED"]) == [good]
    assert backend.companies(["T1"]) == [BRAND]
    place_and_limit = {"cities": ["SAINT JOHNS", "ST JOHNS", "ST. JOHNS"], "zip_code": "32259", "limit": 5000}
    assert [values for _, values in conn.asked] == [{"words": ["QUILL", "FERN"], **place_and_limit}, {"numbers": ["T1"], "cities": [], "zip_code": "", "limit": 5000},
                                                    {"house_number": "11112", "words": ["INVENTED"], "limit": 5000}, {"numbers": ["T1"]}]
    for (sql, _), where in zip(conn.asked, ("where string_to_array(name_key, ' ') @> %(words)s", "where document_number = any(%(numbers)s) order by coalesce(zip5 = %(zip_code)s, false) desc, coalesce(city = any(%(cities)s), false) desc, place_id",
                                            "from company_places where house_number = %(house_number)s and ", "from company_search where document_number = any(")):
        assert where in sql
    assert all("where position_from = 'record' and" in sql for sql in (PostgresPlaces.ZIP_MIDDLES_SQL, PostgresPlaces.CITY_MIDDLE_SQL))   # a position that was itself read elsewhere moves no middle
    assert not [sql for sql, _ in conn.asked if "QUILL" in sql or "T1" in sql or "11112" in sql]


def test_the_middle_of_a_city_is_asked_for_in_every_spelling_of_saint_and_nothing_is_asked_when_nothing_was_typed():
    conn = Connection([[("32259", 30.08, -81.58)], [("", 30.1, -81.6)]])
    assert PostgresPlaces(conn).middles(["32259"], "Saint Johns") == {"32259": (30.08, -81.58), "": (30.1, -81.6)}
    assert conn.asked[1][1] == {"cities": ["SAINT JOHNS", "ST JOHNS", "ST. JOHNS"]}
    silent = Connection([])
    assert PostgresPlaces(silent).middles([], " ") == {} and silent.asked == []


def test_a_site_with_no_company_says_so_with_an_empty_number():
    assert Site((place("p1", "QUILL"),)).document_number == ""


# --- what a page and the evaluation ask besides ---

def a_site(number, unit=None):
    return Site((place(f"p{number}{unit}", "QUILL", number, unit=unit),))


def test_the_companies_of_an_address_stand_in_the_order_of_the_page_each_once():
    at = AtAddress("8", (a_site("T3", "8"), a_site(None, "8")), (a_site("T1", "2"), a_site("T4", "3"), a_site(None, "4")))
    assert address_order((company("T1", "QUILL INC"), company("T2", "FERN INC")), at) == ["T3", "T1", "T2", "T4"]
    assert companies_of(FakePlaces([], [BRAND, OLD]), at.others) == {"T1": BRAND}


def test_no_company_is_asked_for_when_no_location_names_one():
    class Refuses(FakePlaces):
        def companies(self, document_numbers):
            raise AssertionError("nothing to ask")
    assert companies_of(Refuses(), (a_site(None),)) == {}


def test_an_address_names_no_company_that_is_not_active_and_keeps_its_sites_apart():
    at = AtAddress("8", (a_site("T1", "8"), a_site("T3", "8")), (a_site("T3", "2"), a_site(None, "3"), a_site("T9", "4")))
    left = without_inactive(at, {"T1": BRAND, "T3": OLD})                  # T3 is inactive, and T9 is not among the companies the app holds
    assert (left.unit, left.in_unit, left.others) == ("8", (a_site("T1", "8"),), (a_site(None, "3"),))
    assert left.left_out == (a_site("T3", "8"), a_site("T3", "2"), a_site("T9", "4"))


# --- What fits what was typed (decision d42) ------------------------------------------------------

def fits_for(typed_name, companies, places=(), city="", zip_code="", street="", more=()):
    """(the company a page would show alone, or "", and each company's Fit as a pair)"""
    found = found_for(typed_name, companies, list(places), city, zip_code, street, more)
    fits = what_fits(found, typed_name, city, zip_code, street)
    return only_fit(found.pool, fits), {number: (fit.name, fit.place) for number, fit in fits.items()}


HERE, NEAR, FAR = "32223", "32257", "33101"                 # MIDDLES puts the second a few miles from the first, and the third in Miami


def test_the_one_company_with_the_typed_name_and_a_place_in_the_typed_zip_code_stands_alone():
    head_office, namesake = company("F1", "QUILL AND FERN INC"), company("F2", "QUILL AND FERN SUPPLY LLC")
    store = place("1", "QUILL & FERN #4", "F1", zip5=HERE)
    assert fits_for("quill and fern", [head_office, namesake], [store], zip_code=HERE) == ("F1", {"F1": (True, IN_THE_PLACE), "F2": (True, ELSEWHERE)})
    assert fits_for("quill and fern", [head_office, namesake], [store], city="Jacksonville") == ("F1", {"F1": (True, IN_THE_PLACE), "F2": (True, ELSEWHERE)})
    # A second one that fits as closely, by its principal address this time, and neither stands alone.
    there_too = replace(namesake, principal_zip=HERE)
    assert fits_for("quill and fern", [head_office, there_too], [store], zip_code=HERE)[0] == ""
    # With no place typed, and with a name nobody has, there is nothing to stand alone on.
    assert fits_for("quill and fern", [head_office, namesake], [store])[0] == "" and fits_for("quill farm", [head_office], [store], zip_code=HERE)[0] == ""


def test_the_closest_place_decides_the_typed_address_before_the_zip_code_before_a_place_nearby():
    one, two = company("F1", "QUILL AND FERN INC"), company("F2", "QUILL AND FERN SUPPLY LLC")
    near, inside = place("1", "QUILL & FERN #1", "F1", zip5=NEAR, at=(30.20, -81.62)), place("2", "QUILL & FERN #2", "F2", street="9 OTHER RD", zip5=HERE)
    alone, fits = fits_for("quill and fern", [one, two], [near, inside], zip_code=HERE)
    assert alone == "F2" and fits == {"F1": (True, NEAR_THE_PLACE), "F2": (True, IN_THE_PLACE)}
    assert fits_for("quill and fern", [one, two], [near], zip_code=HERE)[0] == "F1"            # nobody is in it, and one is near
    alone, fits = fits_for("quill and fern", [one, two], [near, inside], zip_code=HERE, street="11112 Invented Blvd")
    assert alone == "F1" and fits["F1"] == (True, AT_THE_ADDRESS)
    # A principal address counts as a site does, and a city beside a ZIP code counts as near, because the ZIP code is the more exact.
    at_it = replace(two, principal_address_1="11112 INVENTED BLVD STE 9")
    assert fits_for("quill and fern", [one, at_it], street="11112 Invented Blvd")[0] == "F2"
    in_town = replace(two, principal_city="JACKSONVILLE", principal_state="FL", principal_zip=NEAR)
    assert fits_for("quill and fern", [in_town], city="Jacksonville", zip_code=HERE)[1] == {"F2": (True, NEAR_THE_PLACE)}


def test_a_city_of_the_same_name_in_another_state_is_not_the_typed_one():
    """Hollywood, California stood alone for a contractor who typed Hollywood (decision d76). Its ZIP code, or a location in the Florida city, still counts."""
    here = company("F1", "QUILLIX FERN INC", city="HOLLYWOOD", zip_code="33020")
    away = replace(here, principal_state="CA", principal_zip="90028")
    assert fits_for("quillix fern", [here], city="Hollywood") == fits_for("quillix fern", [replace(here, principal_state=None)], city="Hollywood") == ("F1", {"F1": (True, IN_THE_PLACE)})
    assert fits_for("quillix fern", [away], city="Hollywood") == ("", {"F1": (True, ELSEWHERE)})
    assert fits_for("quillix fern", [away], city="Hollywood", zip_code="90028")[0] == "F1"
    assert fits_for("quillix fern", [away], [place("1", "QUILLIX FERN", "F1", city="HOLLYWOOD", zip5="33020")], city="Hollywood")[0] == "F1"
    on_the_street = dict(city="Hollywood", street="1 Head Office Rd")                            # the same line on a street of another state's Hollywood
    assert fits_for("quillix fern", [here], **on_the_street) == ("F1", {"F1": (True, AT_THE_ADDRESS)})
    assert fits_for("quillix fern", [away], **on_the_street) == ("", {"F1": (True, ELSEWHERE)})


def test_a_name_one_slip_away_is_only_similar_and_never_stands_alone():
    typed_one, longer = company("F1", "MARTIN ROOFING LLC", zip_code=FAR), company("F2", "MARTINEZ ROOFING LLC", zip_code=HERE)      # no score tells this from a typing slip
    assert fits_for("martin roofing", [typed_one, longer], zip_code=HERE) == ("", {"F1": (True, ELSEWHERE), "F2": (False, IN_THE_PLACE)})
    store = place("1", "QUILLIX FERN #1", "F1", zip5=HERE)
    assert fits_for("quilix fern", [company("F1", "QUILLIX FERN INC")], [store], zip_code=HERE) == ("", {"F1": (False, IN_THE_PLACE)})


def test_every_typed_word_has_to_be_in_the_name_a_number_too():
    # Each of these, cut in front of its number, would fit a company that has nothing to do with it.
    for typed, other, own in (("a #1 roofing", "A QUILLIX SUPPLY INC", "A #1 ROOFING LLC"), ("the store 305", "THE QUILLIX LLC", "THE STORE 305 LLC"),
                              ("the unit 5", "THE QUILLIX LLC", "THE UNIT 5 LLC"), ("quillix #1 roofing", "QUILLIX HAIR LLC", "QUILLIX #1 ROOFING LLC")):
        alone, fits = fits_for(typed, [company("F1", other, zip_code=HERE), company("F2", own, zip_code=HERE)], zip_code=HERE)
        assert alone == "F2" and not fits["F1"][0], typed
    owner, store = company("F1", "LEGAL HOLDINGS LLC"), place("1", "QUILLIX #7", "F1", zip5=HERE)
    assert fits_for("quillix #7", [owner], [store], zip_code=HERE) == ("F1", {"F1": (True, IN_THE_PLACE)})
    assert fits_for("quillix #1245", [owner], [store], zip_code=HERE) == ("", {"F1": (False, IN_THE_PLACE)})      # another store: the page shows the list and says that the name is similar
    assert fits_for("osheas market", [owner], [place("1", "O'SHEA'S MARKET #4", "F1", zip5=HERE, key="OSHEAS MARKET")], zip_code=HERE)[0] == "F1"


def registered(owner, name, sites=(), **place):
    """The fit of a company that the search found by this trade name alone, with the sites it has on record."""
    trade = TradeName(document_number=owner.document_number, trade_name=name, registration_number="X26000900009", status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                      source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=owner.fetched_at, fetched_at_is_approximate=False, **place)

    def fit(typed_name, city="", zip_code=""):
        pool = rank([], typed_name, city, limit=None, zip_code=zip_code, trade_names=[(owner, trade)])
        found = what_fits(replace(found_for(typed_name, [owner], list(sites), city, zip_code), pool=pool), typed_name, city, zip_code)[owner.document_number]
        return found.name, found.place, found.by_registration
    return fit


def test_the_place_of_a_registration_is_judged_apart_from_its_name():
    fit = registered(company("F1", "LEGAL HOLDINGS LLC"), "ZENTRIQ PLUMBING", mailing_zip=HERE, mailing_city="JACKSONVILLE", registration_county="DUVAL")
    in_zip, in_city = f"The registration of the trade name ZENTRIQ PLUMBING gives a mailing address in ZIP code {HERE}.", "The registration of the trade name ZENTRIQ PLUMBING gives a mailing address in JACKSONVILLE."
    for typed, named in (("zentriq plumbing", True), ("zentriq plumbing #12", False), ("zentriq plumbng", False)):
        assert fit(typed, zip_code=HERE) == (named, IN_THE_PLACE, in_zip), typed
        assert fit(typed, city="Jacksonville") == (named, IN_THE_PLACE, in_city), typed
        assert fit(typed, city="Duval County") == (named, IN_THE_PLACE, "The registration of the trade name ZENTRIQ PLUMBING names DUVAL as its county."), typed
        assert fit(typed, city="Jacksonville", zip_code=FAR) == (named, NEAR_THE_PLACE, in_city), typed      # beside a ZIP code that is another, the city is only near


def test_a_store_of_a_company_below_fifth_place_is_a_doubt_too():
    namesakes = [company("F0", "QUILL AND FERN INC", zip_code=HERE)] + [company(f"F{n}", "QUILL AND FERN INC") for n in range(1, 6)]
    chain, one_by_name = company("F9", "LEGAL NAME HOLDINGS INC"), place("1", "QUILL & FERN #4", "F9", zip5=FAR, city="MIAMI", at=(25.77, -80.20))
    at_the_address, in_the_zip = (place("2", "NAIL BAR", "F9", street=street, zip5=HERE) for street in ("9 OTHER RD", "7 THIRD AVE"))
    typed = {"zip_code": HERE, "street": "9 Other Rd"}
    for theirs, alone in ((at_the_address, ""), (in_the_zip, "F0")):
        found = found_for("quill and fern", namesakes, [one_by_name, theirs], more=[chain], **typed)
        assert [candidate.company.document_number for candidate in found.pool].index("F9") >= 5
        assert only_fit(found.pool, what_fits(found, "quill and fern", **typed)) == alone, theirs.street
    # The last of the six has the typed name itself, and its store in the ZIP code is no more than a doubt: PUBLIX has STARBUCKS registered as a trade name, and may not hide STARBUCKS.
    found = found_for("quill and fern", namesakes, [place("2", "NAIL BAR", "F5", street="7 THIRD AVE", zip5=HERE)], **typed)
    fits = what_fits(found, "quill and fern", **typed)
    assert order(found)[5] == "F5" and fits["F5"].agrees is None and only_fit(found.pool, fits) == "F0"


def test_a_registration_in_the_typed_place_counts_before_a_store_there_that_has_another_name():
    stores = place("1", "ZENTRIQ PLUMBING #4", "F1", zip5=FAR, city="MIAMI", at=(25.77, -80.20)), place("2", "NAIL BAR", "F1", street="9 OTHER RD", zip5=HERE)
    fit = registered(company("F1", "LEGAL HOLDINGS LLC"), "ZENTRIQ PLUMBNG", stores, mailing_zip=HERE)
    assert fit("zentriq plumbing", zip_code=HERE) == (True, IN_THE_PLACE, f"The registration of the trade name ZENTRIQ PLUMBNG gives a mailing address in ZIP code {HERE}.")


def test_the_typed_street_in_another_town_is_not_the_typed_place():
    same_street = company("F1", "QUILLIX NORTH LLC", city="MIAMI", zip_code=FAR)
    same_street = replace(same_street, principal_address_1="100 MAIN ST")
    in_town = replace(company("F2", "QUILLIX LLC", city="TAMPA", zip_code=HERE), principal_address_1="102 MAIN ST")
    typed = {"city": "Tampa", "zip_code": HERE, "street": "100 Main St"}
    assert fits_for("quillix", [same_street, in_town], **typed) == ("F2", {"F1": (True, ELSEWHERE), "F2": (True, IN_THE_PLACE)})
    store = place("1", "QUILLIX #1", "F1", street="100 MAIN ST", zip5=FAR, city="MIAMI", at=(25.77, -80.20))
    assert fits_for("quillix", [same_street], [store], **typed)[1] == {"F1": (True, ELSEWHERE)}
    assert fits_for("quillix", [same_street], street="100 Main St")[1] == {"F1": (True, AT_THE_ADDRESS)}   # with no town typed, the street is all there is
    # A neighboring town is near and no more, by a store or by a principal address: the company in the typed town comes first.
    next_town = place("1", "QUILLIX #1", "F1", street="100 MAIN ST", zip5=NEAR, city="ORANGE PARK", at=(30.20, -81.62))
    here = {"city": "Jacksonville", "zip_code": HERE, "street": "100 Main St"}
    assert fits_for("quillix", [same_street, replace(in_town, principal_city="JACKSONVILLE")], [next_town], **here) == ("F2", {"F1": (True, NEAR_THE_PLACE), "F2": (True, IN_THE_PLACE)})
    assert fits_for("quillix", [replace(same_street, principal_zip=NEAR)], **here)[1] == {"F1": (True, NEAR_THE_PLACE)}


def test_the_typed_street_with_a_neighboring_zip_code_and_no_city_is_the_typed_address():
    at_it = replace(company("F1", "QUILLIX LLC", city="JACKSONVILLE", zip_code=NEAR), principal_address_1="100 MAIN ST")
    supply = company("F2", "QUILLIX SUPPLY LLC", zip_code=HERE)
    typed = {"zip_code": HERE, "street": "100 Main St"}
    assert fits_for("quillix", [at_it, supply], **typed) == ("F1", {"F1": (True, AT_THE_ADDRESS), "F2": (True, IN_THE_PLACE)})
    assert fits_for("quillix", [replace(at_it, status_code="I"), supply], **typed)[0] == ""    # closed, with the very name typed: the reader has to see it
    store = place("1", "QUILLIX #1", "F1", street="100 MAIN ST", zip5=NEAR)
    assert fits_for("quillix", [replace(at_it, principal_address_1="9 FAR RD", principal_zip=FAR), supply], [store], **typed)[1]["F1"] == (True, AT_THE_ADDRESS)
    over_the_line = place("1", "QUILLIX #1", "F1", street="100 MAIN ST", zip5="32065", city="ORANGE PARK", at=(30.20, -81.62))      # other first digits, and a few miles away
    assert fits_for("quillix", [company("F1", "QUILLIX LLC")], [over_the_line], **typed)[1] == {"F1": (True, AT_THE_ADDRESS)}


def test_a_zip_code_with_nothing_on_record_in_it_makes_nobody_near():
    owner = company("F1", "QUILLIX LLC")
    near_the_city = place("1", "QUILLIX #1", "F1", zip5=NEAR, city="ORANGE PARK", at=(30.20, -81.62))
    assert fits_for("quillix", [owner], [near_the_city], city="Jacksonville", zip_code="39999")[1] == {"F1": (True, ELSEWHERE)}
    assert fits_for("quillix", [owner], [near_the_city], city="Jacksonville", zip_code=HERE)[1] == {"F1": (True, NEAR_THE_PLACE)}


def test_a_closed_company_never_stands_alone_and_one_with_the_very_name_typed_is_not_folded_away():
    closed, active = company("F1", "QUILLIX CORP", status="I", zip_code=HERE), company("F2", "QUILLIX ENTERPRISE LLC", zip_code=HERE)
    assert fits_for("quillix", [closed], zip_code=HERE)[0] == ""
    assert fits_for("quillix", [closed, active], zip_code=HERE)[0] == ""                       # the reader may well mean the closed one, and has to see it
    assert fits_for("quillix", [replace(closed, principal_zip=FAR), active], zip_code=HERE)[0] == "F2"   # it is somewhere else, as its card in the fold says
    assert fits_for("quillix", [closed, replace(active, entity_name="QUILLIX LLC", name_key="QUILLIX LLC")], zip_code=HERE)[0] == "F2"   # both have that very name: the active one
    assert fits_for("quillix", [replace(closed, entity_name="QUILLIX HAIR INC", name_key="QUILLIX HAIR INC"), active], zip_code=HERE)[0] == "F2"
    by_its_store = fits_for("quillix", [replace(closed, principal_zip=FAR), active], [place("1", "QUILLIX #1", "F1", zip5=HERE)], zip_code=HERE)
    assert by_its_store == ("", {"F1": (True, IN_THE_PLACE), "F2": (True, IN_THE_PLACE)})       # its store is still on record there
    in_the_city = replace(closed, principal_city="TAMPA", principal_state="FL", principal_zip=FAR)
    assert fits_for("quillix", [in_the_city, active], city="Tampa", zip_code=HERE)[0] == ""     # its place agrees too, though less closely
    no_status = replace(active, status_code=None)
    assert fits_for("quillix", [no_status], zip_code=HERE)[0] == ""                            # a gap in the record is not an active company


def test_a_company_the_list_does_not_show_never_stands_alone_and_still_counts_as_a_second():
    five = [company(f"F{n}", "QUILLIX LLC", zip_code=FAR) for n in range(1, 6)]
    sixth = company("F6", "QUILLIX SUPPLY LLC", zip_code=HERE)
    pool = rank(five, "quillix", "", limit=None) + rank([sixth], "quillix", "", limit=None, zip_code=HERE)
    fits = what_fits(Found(pool), "quillix", zip_code=HERE)
    assert fits["F6"].both and only_fit(pool, fits) == "" and only_fit(pool[1:], fits) == "F6"
    on_the_list = rank([company("F0", "QUILLIX INC", zip_code=HERE)], "quillix", "", limit=None, zip_code=HERE)
    fits = what_fits(Found(on_the_list + pool), "quillix", zip_code=HERE)
    assert only_fit(on_the_list + pool, fits) == "" and only_fit(on_the_list + pool[:5], {number: fit for number, fit in fits.items() if number != "F6"}) == "F0"


def test_a_company_known_by_the_name_of_one_store_does_not_get_the_place_of_its_other_stores():
    owner = company("F1", "LEGAL NAME HOLDINGS INC")
    typed_one, other = place("1", "QUILL & FERN #4", "F1", zip5=FAR, city="MIAMI", at=(25.77, -80.20)), place("2", "NAIL BAR", "F1", street="9 OTHER RD", zip5=HERE)
    assert fits_for("quill and fern", [owner], [typed_one, other], zip_code=HERE) == ("", {"F1": (True, UNDER_ANOTHER_NAME)})
    assert fits_for("quill and fern", [owner], [typed_one, other], zip_code="32399") == ("", {"F1": (True, ELSEWHERE)})      # no store of any name is there
    # Whatever name the other record has, the legal one or another sign, at the typed address or in the typed ZIP code: the name and the place stand on two records, so nobody stands alone.
    for listed, typed_street in (("NAIL BAR", "9 Other Rd"), ("LEGAL NAME HOLDINGS INC", ""), ("LEGAL NAME HOLDINGS INC", "9 Other Rd")):
        there = place("tax-1", listed, "F1", street="9 OTHER RD", zip5=HERE)
        assert fits_for("quill and fern", [owner], [typed_one, there], zip_code=HERE, street=typed_street) == ("", {"F1": (True, UNDER_ANOTHER_NAME)}), listed
        # It is a doubt too, so another company that fits both does not stand alone when this one comes closer to the typed place.
        rival, beside, at_the_door = company("F2", "OTHER VENTURES INC"), place("3", "QUILL & FERN #9", "F2", street="5 SIDE ST", zip5=HERE), place("3", "QUILL & FERN #9", "F2", street="9 OTHER RD", unit="B", zip5=HERE)
        assert fits_for("quill and fern", [owner, rival], [typed_one, there, beside], zip_code=HERE, street=typed_street)[0] == "", listed
        by_its_own_name = replace(rival, entity_name="QUILL AND FERN INC", name_key="QUILL AND FERN INC")                      # and as close is enough, unless the other one's own name is the typed one
        assert fits_for("quill and fern", [owner, by_its_own_name], [typed_one, there, beside], zip_code=HERE, street=typed_street)[0] == ("" if typed_street else "F2"), listed
        assert fits_for("quill and fern", [owner, rival], [typed_one, replace(there, street="7 THIRD AVE", house_number="7"), at_the_door], zip_code=HERE, street="9 Other Rd")[0] == "F2", listed
    nearby = replace(typed_one, zip5=NEAR, city="JACKSONVILLE", latitude=30.20, longitude=-81.62)
    also_near = replace(nearby, place_id="4", place_name="QUILL & FERN #9", document_number="F2", street="5 SIDE ST", house_number="5")
    for pair in ([nearby, other, also_near], [nearby, also_near]):                                                              # and its own store with another name doesn't bring it any closer
        assert fits_for("quill and fern", [owner, rival], pair, zip_code=HERE)[0] == "", len(pair)
    assert fits_for("quill and fern", [owner], [nearby, other], zip_code=HERE) == ("F1", {"F1": (True, NEAR_THE_PLACE)})      # as near as the store by that name, and no nearer
    assert fits_for("quill and fern", [replace(owner, principal_zip=HERE)], [typed_one, other], zip_code=HERE) == ("F1", {"F1": (True, IN_THE_PLACE)})   # its head office is there
    near_head_office = what_fits(found_for("quill and fern", [replace(owner, principal_zip=HERE)], [typed_one, other], zip_code=HERE), "quill and fern", zip_code=HERE)["F1"]
    assert near_head_office.site.records[0].place_name == "QUILL & FERN #4"                                                   # the record that has the name, for the report to cite
    assert fits_for("!!", [owner], [other], zip_code=HERE)[1] == {"F1": (False, IN_THE_PLACE)}                                # a name of signs only is in no name
    named = replace(owner, entity_name="QUILL AND FERN INC", name_key="QUILL AND FERN INC")
    assert fits_for("quill and fern", [named], [typed_one, other], zip_code=HERE) == ("F1", {"F1": (True, IN_THE_PLACE)})   # its own name: every site is its place


def test_without_the_table_of_sites_the_principal_addresses_decide():
    pool = rank([company("F1", "QUILL AND FERN INC", zip_code=HERE), company("F2", "QUILL AND FERN SUPPLY LLC")], "quill and fern", "", limit=None, zip_code=HERE)
    fits = what_fits(Found(pool), "quill and fern", zip_code=HERE)
    assert only_fit(pool, fits) == "F1" and not fits["F2"].both


# --- What the page of matching rules says (site_text.MATCHING_SECTIONS) ---

def agrees(owner, trade=None, sites=(), **typed):
    """Whether the place of this company matches what was typed, as a label says it."""
    pool = rank([owner], "Quill Pizza", typed.get("city", ""), limit=None, trade_names=[(owner, trade)] if trade else [], zip_code=typed.get("zip_code", ""))
    found = with_sites(FakePlaces(list(sites), [owner], MIDDLES), pool, "Quill Pizza", **typed)
    return what_fits(found, "Quill Pizza", **typed)[owner.document_number].agrees


def test_each_rule_about_a_place_on_the_page_of_matching_rules_is_what_the_code_does():
    (rules,) = [paragraphs for heading, paragraphs in site_text.MATCHING_SECTIONS if heading == "When a place matches"]
    own = replace(company("T1", "QUILL PIZZA LLC", city="PONTE VEDRA BEACH", zip_code="32082"), principal_address_1="100 MAIN ST")
    away = company("T1", "QUILL PIZZA LLC")
    trade = TradeName("T1", "QUILL PIZZA", "X26000900001", "active", date(2020, 1, 1), date(2031, 12, 31), "https://dos.fl.gov/sunbiz/search/", FETCHED, False, registration_county="DUVAL", mailing_city="PONTE VEDRA BEACH", mailing_zip="32082")
    store = place("p1", "QUILL PIZZA", "T1", "100 MAIN ST", zip5="32082", city="PONTE VEDRA BEACH")

    assert "when it is in the ZIP code, in the city, or at the house number and street you typed. The city on record may be longer, so Ponte Vedra also finds Ponte Vedra Beach." in rules[1]
    for typed in ({"zip_code": "32082"}, {"city": "Ponte Vedra Beach"}, {"city": "Ponte Vedra"}, {"street": "100 main st"}):
        assert agrees(own, **typed) and agrees(away, sites=[store], **typed) and not agrees(away, **typed), typed
    assert "With a ZIP code, a location within 25 miles of it matches too, when Datum knows where that ZIP code is." in rules[1]
    near, far = place("p1", "QUILL PIZZA", "T1", zip5=None, city="", at=(30.08, -81.58)), place("p1", "QUILL PIZZA", "T1", zip5=None, city="", at=(28.0, -81.58))
    assert agrees(away, sites=[near], zip_code="32223") and not agrees(away, sites=[far], zip_code="32223")
    assert not agrees(away, sites=[near], zip_code="32222")                 # MIDDLES has no middle for this one

    assert rules[2].startswith("When you typed a city or a ZIP code, the same house number and street in another town matches in two cases only: its ZIP code begins with the same three digits as the one you typed, or it is a location within those 25 miles.")
    assert not agrees(own, street="100 main st", city="Miami") and not agrees(own, street="100 main st", zip_code="32250")     # a principal address is never measured in miles
    assert agrees(replace(own, principal_zip="32259"), street="100 main st", zip_code="32223") and not agrees(replace(own, principal_zip="32259"), zip_code="32223")
    assert agrees(away, sites=[replace(store, zip5="32223")], street="100 main st", zip_code="32259") and not agrees(away, sites=[replace(store, zip5="33101")], street="100 main st", zip_code="32259")

    assert rules[3] == "The registration of a trade name matches when its mailing address is in the ZIP code or the city you typed, or when it names that city as its county."
    for typed, matches in (({"zip_code": "32082"}, True), ({"city": "Ponte Vedra Beach"}, True), ({"city": "Duval"}, True), ({"city": "Ponte Vedra"}, False), ({"street": "100 main st"}, False)):
        assert bool(agrees(away, trade, **typed)) is matches, typed
    assert len(rules) == 4                                                 # a fifth rule needs its own lines here


def test_the_page_of_matching_rules_gives_the_reason_a_label_leaves_the_place_out_as_the_app_decides_it():
    # A street without a house number is a place that was typed and cannot be compared, so the page may not say that none was typed.
    (labels,) = [paragraphs for heading, paragraphs in site_text.MATCHING_SECTIONS if heading == "What the labels mean"]
    assert labels[-1] == "Name matches, and Similar name: you gave no house number, city or ZIP code to compare, so only the name was compared."
    assert labels[1].endswith("The card shows the typed street beside the one on record when the record has a street line it can show. "
                              "\"Check the street\" on a card means that the typed street was not matched, and that the card can't show the street line on record.")     # the cases stand in test_web_sites.py (decision d49)
    assert not street_parts("Beach Blvd")[0] and street_parts("10 Beach Blvd")[0] == "10"   # what app.py asks before it lets a label speak of a place


# --- question Q163: four cases in which the order of a company's sites was off ---

def in_order(places, typed, name=""):
    return [site.records[0].place_id for site in nearest_first(places, typed, Sign.read(name) if name else Sign(()))]


def test_a_site_in_the_typed_city_with_no_zip_code_stands_in_the_middle_of_that_city():
    nowhere = place("p1", "QUILL", "D1", "1 INVENTED ST", zip5=None, city="JACKSONVILLE")
    near, far = place("p2", "QUILL", "D1", "2 INVENTED ST", zip5="32259", city="SAINT JOHNS"), place("p3", "QUILL", "D1", "3 INVENTED ST", zip5="33101", city="MIAMI")
    assert in_order([far, near, nowhere], typed_place("jacksonville", "32223")) == ["p2", "p1", "p3"]          # 6 miles, 12 miles and 317
    assert in_order([far, near, nowhere], typed_place("", "32223")) == ["p2", "p3", "p1"]                       # with no city typed nothing places it
    assert in_order([far, near, replace(nowhere, city="JACKSONVILLE BEACH")], typed_place("jacksonville", "32223")) == ["p2", "p3", "p1"]     # nor when its town only begins with the city
    known = place("p4", "QUILL", "D1", "4 INVENTED ST", at=(30.34, -81.66))
    edge = replace(known, place_id="p5", street="0 INVENTED ST", zip5="32226", latitude=30.60)
    assert in_order([edge, nowhere], typed_place("jacksonville", "32223")) == ["p1", "p5"]                 # one with a position keeps its own, 30 miles from the ZIP code's middle
    assert in_order([nowhere, known], typed_place("jacksonville")) == ["p4", "p1"]                              # with the city alone it doesn't pass one that has a position


def test_a_town_whose_name_only_begins_with_the_typed_city_counts_when_it_is_near():
    typed = Typed("jacksonville", "", "", {"": MIDDLES["JACKSONVILLE"]})
    beach = place("p1", "QUILL", "D1", "1 INVENTED ST", city="JACKSONVILLE BEACH", at=(30.29, -81.40))     # 16 miles
    park = place("p2", "QUILL", "D1", "2 INVENTED ST", city="JACKSONVILLE PARK", at=(27.80, -81.66))       # 175 miles, as OAKLAND PARK is from Oakland
    other = place("p3", "QUILL", "D1", "3 INVENTED ST", city="ORANGE PARK", at=(30.20, -81.70))            # 9 miles, in another town
    assert in_order([park, other, beach], typed) == ["p1", "p3", "p2"]
    assert [typed.holds(Site((one,))) for one in (beach, park, other)] == [True, False, False]
    assert typed.holds(Site((replace(park, city="JACKSONVILLE"),)))                                        # the very city counts at any distance
    assert typed.holds(Site((replace(park, latitude=None, longitude=None, zip5=None),))) and Typed("jacksonville").holds(Site((park,)))      # and so does one that nothing places


def test_the_word_store_at_the_end_of_a_typed_name_puts_no_sign_before_a_nearer_one():
    # The mart takes "STORE # 5406" off a sign, and one that is QUILL TREE STORE alone keeps the word. Neither may pass a nearer store of the other kind.
    for here, away in (("QUILL TREE STORE # 5406", "QUILL TREE # 06887"), ("QUILL TREE # 1", "QUILL TREE STORE"), ("QUILL TREE # 1", "QUILL TREE STORE # 2")):
        near, far = place("p2", here, "D1", "1 INVENTED ST"), place("p1", away, "D1", "2 INVENTED ST", zip5="33101")
        assert in_order([far, near], typed_place("", "32223"), "Quill Tree Store") == ["p2", "p1"], here
    other = place("p0", "FERN", "D1", "3 INVENTED ST")
    assert in_order([other, far], typed_place("", "32223"), "Quill Tree Store") == ["p1", "p0"]            # the name still goes before the place
    assert Sign.read("Quill Tree Store").fit(near) == 2                                                    # but no page says that this sign holds every typed word
    assert in_order([place("p1", "FERN", "D1", "0 INVENTED ST"), near], typed_place("", "32223"), "Quill Tree Stores") == ["p2", "p1"]     # as a chain's registered name writes it
    assert Sign.read("Store").for_order().words == ("STORE",) and Sign.read("Store Quill").for_order().words == ("STORE", "QUILL")


def test_a_far_town_that_begins_with_the_typed_one_still_counts_for_the_order_of_the_companies():
    """The head office of the closed namesake counts there at any distance, so the chain's store has to as well. Between the stores of one company the nearer town leads."""
    chain, closed = company("D1", "FERN HOLDINGS LLC"), company("D2", "QUILL LLC", status="I", city="JACKSONVILLE PARK", zip_code="33101")
    park = place("p1", "QUILL # 1", "D1", "1 INVENTED ST", city="JACKSONVILLE PARK", zip5="33101", at=(27.80, -81.66))
    nobodys = replace(park, place_id="p3", document_number=None, street="3 INVENTED ST")
    here = place("p2", "QUILL # 2", "D1", "2 INVENTED ST")
    found = found_for("Quill", [closed], [park, nobodys], city="jacksonville", more=[chain])
    assert order(found) == ["D2", "D1"] and [site.records[0].place_id for site in found.without_a_company] == ["p3"]
    idle = company("D3", "QUILL FERN LLC", city="MIAMI")
    assert order(found_for("Quill", [idle, chain], [park], city="jacksonville"))[0] == "D1"
    assert [(site.records[0].place_id, site.near) for site in found_for("Quill", [chain], [park, here], city="jacksonville").sites["D1"]] == [("p2", True), ("p1", False)]
    typed = typed_place("jacksonville")
    assert [typed.step(Site((park,))), typed.step_of_company(Site((park,)))] == [2, 1]
    assert typed_place("jacksonville", "32223").step_of_company(replace(Site((park,)), miles=175.0)) == 2          # a typed ZIP code is measured from


def test_an_address_in_a_far_town_that_begins_with_the_typed_one_is_still_found():
    park = place("p1", "QUILL", "D1", "10 INVENTED ST", city="JACKSONVILLE PARK", zip5="33101", at=(27.80, -81.66))
    assert [site.records[0].place_id for site in sites_at(FakePlaces([park], middles=MIDDLES), "10 Invented St", "jacksonville", "").others] == ["p1"]


def test_the_typed_unit_stands_before_the_others_at_that_address():
    units = [place(f"p{unit}", "QUILL", "D1", "11112 INVENTED BLVD", unit=unit) for unit in ("210", "230", "250")] + [place("p0", "QUILL", "D1", "9 INVENTED ST")]
    assert in_order([replace(one, place_name="FERN", name_key="FERN") if one.unit == "250" else one for one in units], typed_place("", "32223", "11112 Invented Blvd #250"), "Quill") == ["p250", "p210", "p230", "p0"]     # under another name too
    account = place("tax1", "QUILL", "D1", "11112 INVENTED BLVD")
    assert in_order([units[2], account, replace(units[0], document_number="D2")], typed_place("", "32223", "11112 Invented Blvd #250"))[0] == "p250"                 # a record of that store without a unit takes nothing away
    elsewhere = [place("p1", "FERN", "D1", "9 INVENTED ST"), place("p2", "QUILL", "D1", "8 INVENTED ST"), place("p3", "FERN", "D1", "7 INVENTED ST", unit="250")]
    assert in_order(elsewhere, typed_place("", "32223", "11112 Invented Blvd #250"), "Quill") == ["p2", "p3", "p1"]      # a unit at another address says nothing
    whole = place("p9", "QUILL", "D1", "11112 INVENTED BLVD")
    assert in_order([units[0], replace(whole, place_name="FERN", name_key="FERN")], typed_place("", "32223", "11112 Invented Blvd"), "Quill") == ["p210", "p9"]     # nor does a missing one when none was typed
    assert in_order(units, typed_place("", "32223", "11112 Invented Blvd #250")) == ["p250", "p210", "p230", "p0"]
    assert in_order(units, typed_place("", "32223", "11112 Invented Blvd #999")) == in_order(units, typed_place("", "32223", "11112 Invented Blvd")) == ["p210", "p230", "p250", "p0"]


def test_the_questions_about_the_kind_of_business_read_only_records_that_have_one_and_are_asked_only_of_a_table_that_holds_it():
    record = fx.a_tax_record("QUILL & FERN", "722511", "T1")
    row = tuple(getattr(record, column) for column in TAX_RECORD_COLUMNS)
    conn = Connection([[(True,)], [row], [row]])
    backend = PostgresPlaces(conn)
    assert backend.tells_kinds() and backend.tells_kinds()                # a table's columns are asked for once
    assert backend.tax_records("T1", "11112", "32259") == backend.tax_records_named(["QUILL AND FERN MIAMI", "QUILL AND FERN"]) == [record]
    assert [values for _, values in conn.asked[1:]] == [{"number": "T1", "house_number": "11112", "zip_code": "32259", "limit": 5000},
                                                        {"name_keys": ["QUILL AND FERN MIAMI", "QUILL AND FERN"], "shortest": "QUILL AND FERN", "limit": 5000}]
    assert all("where industry_code is not null and " in sql and "T1" not in sql and "QUILL" not in sql for sql, _ in conn.asked[1:])
    table = next(table for table in TABLES if table.name == "company_places")
    assert set(TAX_RECORD_COLUMNS) <= {name for name, _ in table.columns}
    assert dict(table.indexes)["name_words"].removeprefix("using gin (").removesuffix(")") + " @> " in PostgresPlaces.TAX_RECORDS_NAMED_SQL
    assert PostgresPlaces(silent := Connection([])).tax_records_named([]) == [] and silent.asked == []
    assert not FakePlaces().tells_kinds() and FakePlaces(tax_records=[]).tells_kinds()
