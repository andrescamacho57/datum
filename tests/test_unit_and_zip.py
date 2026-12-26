"""test_unit_and_zip.py: a typed unit or ZIP code that is on no record is said on the card and on the report.

A review of Dec 26, 2026 typed the wrong suite and got no warning at all, and a wrong ZIP code
whose warning stood above the list and was gone from the report. The lines are tested both
ways: that they are there, and that they stay away when a record may agree. Every company and
address here is invented.

Run from ~/datum:  pytest
"""

import re
from dataclasses import replace

import pytest

import report_fixtures as fx
from datum import wording
from datum.places import FakePlaces, has_unit_to_compare, shows_unit, unit_typed
from test_web import client_for, make, nobody_by_name
from test_web_sites import CHAIN, MIAMI, MIDDLES, STORE, cards, words

COMPANY = next(company for company in fx.load_companies() if company.document_number == CHAIN)          # INVENTED AIR CONDITIONING, LLC, in Boynton Beach
UNIT, ZIP, NOTICE = wording.CHECK_THE_UNIT, wording.ZIP_MAY_BE_DIFFERENT, "No address on this page has the ZIP code"


def at(line="1016 INVENTED BLVD UNIT 110", second=None, **changes):
    return replace(COMPANY, principal_address_1=line, principal_address_2=second, principal_zip="33426", **changes)


def pages(company, places=(), app=make, **typed):
    """(the results page, the report its first link opens), as text."""
    note = {"business_name": "Invented Air Conditioning", "city": "", "street": "", "is_specific": True, **typed}
    made = app(extract=lambda text: dict(note), companies=[company], places=FakePlaces(list(places), [company], MIDDLES))
    browser = client_for(made[0] if isinstance(made, tuple) else made)
    page = browser.post("/search", data={"note": "a note"}).text
    return page, browser.get(re.search(r'href="(/company/[^"]+)"', page).group(1).replace("&amp;", "&")).text


def both(*arguments, **typed):
    """The card's and the report's warnings, which have to be the same."""
    page, report = pages(*arguments, **typed)
    on_card, on_report = ([words(line) for line in re.findall(r'<p class="different">.*?</p>', html, flags=re.DOTALL)] for html in (cards(page)[0], report))
    assert on_card == on_report
    return on_card


# --- The unit ------------------------------------------------------------------------------------

@pytest.mark.parametrize("typed", [{"street": "1016 invented blvd", "unit": "suite 999"}, {"street": "1016 Invented Boulevard Suite 999"}])
def test_a_unit_that_no_address_shows_is_put_beside_the_one_on_record_on_the_card_and_on_the_report(typed):
    assert both(at(), **typed) == [f"{UNIT} You typed Suite 999. The state has 1016 Invented Blvd Unit 110."]


def test_the_line_asks_the_reader_to_check_and_calls_no_unit_another_one():
    """Four reviews of Dec 26, 2026 found a right unit doubted by every rule that judged, because records leave it out, write it in words or give a range (decision d58)."""
    assert UNIT == "Check the suite or unit."
    said, = both(at(), street="1016 invented blvd", unit="suite 999")
    assert "different" not in said and " not " not in said


@pytest.mark.parametrize("line, second", [
    ("1016 INVENTED BLVD", None), ("1016 INVENTED BLVD", "SUITE TWO"), ("1016 INVENTED BLVD", "INVENTED PLAZA"), ("1016 INVENTED BLVD BLDG 4", None), ("1016 INVENTED BLVD", "BUILDING 4"),
    ("1016-1024 INVENTED BLVD", None), ("1016-24 INVENTED BLVD", None),
])
def test_no_line_when_the_record_has_no_unit_to_compare(line, second):
    """A record that leaves the unit out says nothing about the typed one, right or wrong."""
    assert not [said for said in both(at(line, second), street="1016 invented blvd", unit="suite 2") if said.startswith(UNIT)]


@pytest.mark.parametrize("street, compared", [
    ("1016 A BLVD UNIT 110", True), ("1016 A BLVD, STE 110", True), ("1016 A BLVD BLDG 4 STE 200", True), ("1016 A BLVD UNIT 1024", False), ("1016 A BLVD UNIT 24", False), ("1016 A BLVD UNIT 8", True), ("1016 A BLVD UNIT 1001", True),
    ("1016 A BLVD UNIT A", True), ("8 A BLVD UNIT 110", True), ("1016-1024 A BLVD", False), ("1016 A BLVD BUILDING 4", False), ("1016 A BLVD", False),
])
def test_a_building_and_the_end_of_a_range_are_no_unit_to_compare(street, compared):
    """The tax roll keeps the end of 2420-2430 CONCORDE DR as a unit, so a number a little above the house number proves nothing."""
    assert has_unit_to_compare(street) is compared


def test_no_line_beside_a_location_whose_unit_is_the_end_of_its_house_numbers():
    assert both(at("1 INVENTED WAY"), [replace(STORE, unit="130")], street="100 invented plaza", unit="suite 5") == []


@pytest.mark.parametrize("second", ["SUITE 110 SOMEBODY INVENTED", "SUITE 110 ATT: SOMEBODY INVENTED", "SUITE 110, LAW OFFICE OF SOMEBODY INVENTED", "110 SOMEBODY INVENTED"])
def test_a_name_behind_a_suite_is_on_no_card(second):
    page, _ = pages(at("1016 INVENTED BLVD", second), street="1016 invented blvd", unit="suite 999")
    assert "somebody" not in page.lower() and UNIT not in page


THERE = replace(STORE, street="1016 INVENTED BLVD", unit="8")          # another record of the company at the same street


@pytest.mark.parametrize("line, second, typed", [
    ("1016 INVENTED BLVD UNIT 110", None, "suite 110"), ("1016 INVENTED BLVD UNIT 110", None, "suite 110, 2nd floor"), ("1016 INVENTED BLVD STE 200", None, "building 4 suite 200"), ("1016 INVENTED BLVD #110", None, "ste 110"), ("1016 INVENTED BLVD", "SUITE 110", "#110"), ("1016 INVENTED BLVD", "STE110", "suite 110"),
    ("1016 INVENTED BLVD BLDG 4 STE 200", None, "suite 200"), ("1016 INVENTED BLVD BLDG 4-200", None, "suite 200"), ("1016 INVENTED BLVD STE A-1", None, "suite A1"), ("1016 INVENTED BLVD", "SUITE 0110", "suite 110"),
    ("1016 INVENTED BLVD", "110", "suite 110"), ("1016 INVENTED BLVD STE.110", None, "suite 110"), ("1016 INVENTED BLVD", "STE 110/112", "suite 112"), ("1016 INVENTED BLVD STE 101A-101D", None, "suite 101B"),
    ("1016 INVENTED BLVD INVENTED PLAZA", "SUITE 110", "suite 110"), ("1016 INVENTED BLVD OFFICE 110", None, "suite 110"), ("INVENTED PLAZA, 1016 INVENTED BLVD", "SUITE 110", "suite 110"), ("1016 INVENTED RD", "SUITE 110", "suite 110"),
    ("1016 INVENTED BLVD PH 2", None, "#2"), ("1016 INVENTED BLVD", "SUITE A & B", "suite B"), ("1016 INVENTED BLVD UNIT 110", None, ""),
])
@pytest.mark.parametrize("places", [(), (THERE,)])
def test_no_line_when_an_address_of_the_company_shows_the_unit_or_none_was_typed(line, second, typed, places):
    assert not [said for said in both(at(line, second), places, street="1016 invented blvd", unit=typed) if said.startswith(UNIT)]      # a line about the street may stand there


def test_the_line_has_the_location_the_card_begins_with():
    assert both(at("1 INVENTED WAY"), [STORE], street="100 invented plaza", unit="#9") == [f"{UNIT} You typed #9. Its location on record is at 100 Invented Plaza Unit 8."]
    assert both(at("1 INVENTED WAY"), [STORE], street="100 invented plaza", unit="#8") == []
    second = replace(STORE, place_id="9009", place_name="INVENTED AIR SUPPLY", name_key="INVENTED AIR SUPPLY", unit="9", citation="Florida food store permit 9009")
    assert both(at("100 INVENTED PLAZA UNIT 4"), [STORE, second], street="100 invented plaza", unit="#9") == []


def test_on_another_street_the_street_is_the_line_and_the_unit_is_none():
    assert [line.split(".")[0] for line in both(at(), street="950 palm rd", unit="#9")] == ["The street may be different"]


def test_a_care_of_line_is_never_printed_for_its_unit():
    page, report = pages(at("C/O SOMEBODY 1016 INVENTED BLVD UNIT 110"), street="1016 invented blvd", unit="#9")
    assert UNIT not in page and UNIT not in report


@pytest.mark.parametrize("text, unit, shown", [
    ("1016 A BLVD UNIT 110", "suite 999", False), ("110 A BLVD UNIT 5", "suite 110", False), ("8 A BLVD UNIT 110", "#1", False), ("6001-24 A BLVD", "unit 24", True), ("1016 A BLVD STE B", "suite b", True), ("1016 A BLVD STE 8", "suite 08", True),
])
def test_what_shows_a_unit(text, unit, shown):
    assert shows_unit(text, unit) is shown


@pytest.mark.parametrize("street, unit, typed", [("1 A St", "Suite 9", "Suite 9"), ("1 A St, Suite 9", "", "Suite 9"), ("1 A St #9", "", "#9"), ("6001-24 Argyle", "", "24"), ("1 A St", "", "")])
def test_the_unit_as_it_was_typed(street, unit, typed):
    assert unit_typed(street, unit) == typed


# --- The ZIP code --------------------------------------------------------------------------------

def test_a_zip_code_on_no_record_is_said_on_the_card_and_on_the_report_and_no_longer_above_them():
    page, report = pages(at(), city="Boynton Beach", zip_code="33101")
    line = f"{ZIP} You typed ZIP code 33101. The state has ZIP code 33426."
    assert line in words(cards(page)[0]) and line in words(report) and NOTICE not in words(page)
    assert "Name and place match" in words(cards(page)[0])        # the label and the order of the list are what they were (decision d58)


def test_a_wrong_zip_code_moves_no_company_behind_one_with_no_zip_code_on_record():
    """The first version gave the right company a lower label, and a longer name with nothing to compare stood before it (review of Dec 26, 2026)."""
    right = replace(at("9 PALM RD"), entity_name="INVENTED AIR CONDITIONING, LLC")
    rival = replace(right, document_number="T26000000901", entity_name="INVENTED AIR CONDITIONING SUPPLY LLC", name_key="INVENTED AIR CONDITIONING SUPPLY LLC", principal_address_1="5 OTHER RD", principal_zip=None)
    note = {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "", "is_specific": True, "zip_code": "33101"}
    page = client_for(make(extract=lambda text: dict(note), companies=[rival, right])[0]).post("/search", data={"note": "a note"}).text
    assert "9 Palm Rd" in words(cards(page)[0])


def test_the_line_gives_the_zip_code_of_the_location_the_card_begins_with():
    assert both(at(), [MIAMI], street="7 invented ave", city="miami", zip_code="33999") == [f"{ZIP} You typed ZIP code 33999. Its location on record is in ZIP code 33101."]


@pytest.mark.parametrize("company, places, zip_code", [
    (at(), (), "33426"), (at(), (MIAMI,), "33101"), (replace(at(), principal_zip="334261234"), (), "33426"),
    (replace(at(), principal_zip=None), (), "33101"),             # no ZIP code on record is no other ZIP code
])
def test_no_line_when_a_record_has_the_zip_code_or_none_has_any(company, places, zip_code):
    assert both(company, places, city="Boynton Beach", zip_code=zip_code) == []


def test_no_line_when_a_location_is_near_the_typed_zip_code():
    near = {**MIDDLES, "33427": (26.54, -80.08)}
    note = {"business_name": "Invented Air", "city": "Boynton Beach", "street": "", "is_specific": True, "zip_code": "33427"}
    page = client_for(make(extract=lambda text: dict(note), companies=[at()], places=FakePlaces([STORE], [at()], near))[0]).post("/search", data={"note": "a note"}).text
    assert ZIP not in page


def test_a_list_says_it_once_above_and_each_report_has_its_own_line():
    twins = [at(), replace(at(), document_number="T26000000901", entity_name="INVENTED AIR CONDITIONING OF BOYNTON LLC", name_key="INVENTED AIR CONDITIONING OF BOYNTON LLC")]
    note = {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "", "is_specific": True, "zip_code": "33101"}
    browser = client_for(make(extract=lambda text: dict(note), companies=twins)[0])
    page = browser.post("/search", data={"note": "a note"}).text
    assert len(cards(page)) == 2 and ZIP not in page and "33101" in re.search(r'<p class="callout">(.*?)</p>', page).group(1)
    for link in set(re.findall(r'href="(/company/[^"]+)"', page)):
        assert ZIP in browser.get(link).text


def test_when_nothing_agrees_with_the_place_the_caution_says_it_and_no_line_does():
    page, report = pages(at(), zip_code="33101")
    assert ZIP not in page and ZIP not in report and "Only the name matches" in page and wording.MATCH_CAUTIONS[True, False] in report


# --- A search by address -------------------------------------------------------------------------

SUITE = "1016 INVENTED BLVD SUITE 110"      # the search by address leaves out a SUITE and not a UNIT (question Q62)
BY_ADDRESS = {"business_name": "", "is_specific": False, "street": "1016 invented blvd"}


def test_after_an_address_search_the_report_shows_both_units_and_the_page_judges_none():
    """The page can't list every record at an address, so a sentence on it about the unit could doubt a right one."""
    page, report = pages(at(SUITE), **BY_ADDRESS, unit="suite 999")
    assert UNIT not in page and f"{UNIT} You typed Suite 999. The state has 1016 Invented Blvd Suite 110." in words(report)
    _, report = pages(at(SUITE), **BY_ADDRESS, unit="suite 110")
    assert UNIT not in report


def test_no_line_when_only_the_principal_address_shows_the_unit():
    """The tax roll often leaves the unit out, or has another one. The report shows the principal address too."""
    home = at("100 INVENTED PLAZA UNIT 9")
    for unit_on_the_roll in (None, "8"):
        assert UNIT not in pages(home, [replace(STORE, unit=unit_on_the_roll)], **{**BY_ADDRESS, "street": "100 invented plaza"}, unit="suite 9")[1]
    assert UNIT in pages(home, [replace(STORE, unit="8")], **{**BY_ADDRESS, "street": "100 invented plaza"}, unit="suite 10")[1]


def test_no_line_when_another_location_on_the_same_report_shows_the_unit():
    """The search by address keeps the lines written as the typed one, and the report lists the others too."""
    pair = replace(STORE, place_id="9009", street="100 INVENTED PLAZA 110 & 112", unit=None, citation="Florida food store permit 9009")
    assert UNIT not in address_report(at("1 INVENTED WAY"), [STORE, pair], street="100 invented plaza", unit="suite 112")
    assert UNIT in address_report(at("1 INVENTED WAY"), [STORE, pair], street="100 invented plaza", unit="suite 113")


def address_report(company, places, link=0, **typed):
    """The report opened from an address page, with the search as the database answers it: it doesn't read the second address line, and only the report does."""
    short = replace(company, principal_address_2=None)
    app = make(extract=lambda text: {**BY_ADDRESS, "city": "", **typed}, companies=[company], by_name=[short], places=FakePlaces(list(places), [short], MIDDLES))[0]
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"}).text
    return words(browser.get(re.findall(r'href="(/company/[^"]+)"', page)[link].replace("&amp;", "&")).text)


def test_the_report_reads_the_second_address_line_that_the_search_by_address_leaves_out():
    assert UNIT not in address_report(at("100 INVENTED PLAZA", "SUITE 9"), [STORE], street="100 invented plaza", unit="suite 9")
    assert f"{UNIT} You typed Suite 999. The state has 1016 Invented Blvd, Suite 110." in address_report(at("1016 INVENTED BLVD", "SUITE 110"), [], unit="suite 999")


@pytest.mark.parametrize("zip5, typed, middles", [("33436", "33426", {}), ("33426", "33427", {"33427": (26.54, -80.08)})])
def test_a_picked_location_gets_no_zip_line_when_the_company_has_the_typed_one_or_it_is_near(zip5, typed, middles, monkeypatch):
    for zip_code, middle in middles.items():
        monkeypatch.setitem(MIDDLES, zip_code, middle)
    assert ZIP not in address_report(at("100 INVENTED PLAZA UNIT 8"), [replace(STORE, zip5=zip5)], link=-1, street="100 invented plaza", unit="#8", zip_code=typed)


def test_a_location_opened_from_an_address_page_has_its_own_lines():
    _, report = pages(at("1 INVENTED WAY"), [STORE], **{**BY_ADDRESS, "street": "100 invented plaza"}, unit="#9", city="Boynton Beach", zip_code="33101")
    text = words(report)
    assert f"{UNIT} You typed #9. Its location on record is at 100 Invented Plaza Unit 8." in text and f"{ZIP} You typed ZIP code 33101. Its location on record is in ZIP code 33426." in text


def test_a_name_that_nobody_has_is_said_on_the_report_too():
    page, report = pages(at(SUITE), app=nobody_by_name, business_name="Xylo Zephyr Roofing", street="1016 invented blvd")
    assert "No company with a name close to that was found" in words(page)
    assert 'No company with a name close to "Xylo Zephyr Roofing" was found. This company is here by its address alone. Check that this is the company you mean.' in words(report)


def test_what_was_typed_is_escaped_in_every_new_line():
    page, report = pages(at(SUITE), app=nobody_by_name, business_name="<b>Xylo</b>", street="1016 invented blvd", unit="#9<i>")
    assert "<b>Xylo" not in page + report and "<i>" not in page + report
