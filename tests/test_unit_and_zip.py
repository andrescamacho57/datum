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
from datum.places import FakePlaces, one_unit, unit_behind, unit_typed
from test_web import client_for, make, nobody_by_name
from test_web_sites import CHAIN, MIAMI, MIDDLES, STORE, cards, words

COMPANY = next(company for company in fx.load_companies() if company.document_number == CHAIN)          # INVENTED AIR CONDITIONING, LLC, in Boynton Beach
UNIT, ZIP, NOTICE = wording.UNIT_MAY_BE_DIFFERENT, wording.ZIP_MAY_BE_DIFFERENT, "No address on this page has the ZIP code"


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
def test_another_unit_at_the_right_street_is_said_on_the_card_and_on_the_report(typed):
    assert both(at(), **typed) == [f"{UNIT} You typed Suite 999. The state has 1016 Invented Blvd Unit 110."]


@pytest.mark.parametrize("line, second, typed", [
    ("1016 INVENTED BLVD UNIT 110", None, "suite 110"), ("1016 INVENTED BLVD #110", None, "ste 110"), ("1016 INVENTED BLVD", "SUITE 110", "#110"),
    ("1016 INVENTED BLVD BLDG 4 STE 200", None, "suite 200"), ("1016 INVENTED BLVD BLDG 4-200", None, "suite 200"), ("1016 INVENTED BLVD STE A-1", None, "suite A1"),
    ("1016 INVENTED BLVD STE 100-120", None, "suite 110"), ("1016 INVENTED BLVD STE 110 & 112", None, "suite 112"), ("1016 INVENTED BLVD", "SUITE 0110", "suite 110"),
    ("1016 INVENTED BLVD", "STE110", "suite 110"), ("1016 INVENTED BLVD UNIT110", None, "suite 110"), ("1016 INVENTED BLVD STE.110", None, "suite 110"), ("1016 INVENTED BLVD", "STE 110/112", "suite 112"),
    ("1016 INVENTED BLVD STE 110,112", None, "suite 112"), ("1016 INVENTED BLVD STE 100 THRU 120", None, "suite 110"), ("1016 INVENTED BLVD STE 110-12", None, "suite 111"), ("1016 INVENTED BLVD STE A-D", None, "suite B"),
    ("1016 INVENTED BLVD STE 110 A", None, "suite 110A"), ("1016 INVENTED BLVD STE A-01", None, "suite A1"), ("1016 INVENTED BLVD BLDG 4 STE 200", None, "suite 4-200"), ("1016 INVENTED BLVD STE 200", None, "building 4 suite 200"),
    ("1016 INVENTED BLVD", "110", "suite 110"), ("1016 INVENTED BLVD", "200B", "suite 200B"), ("1016 INVENTED BLVD", "110 BLDG 4", "suite 110"), ("1016 INVENTED BLVD STE 200", "110", "suite 110"),
    ("1016 INVENTED BLVD STE A1-A5", None, "suite A3"), ("1016 INVENTED BLVD STE 101A-101D", None, "suite 101B"), ("1016 INVENTED BLVD STE 110A-C", None, "suite 110B"), ("1016 INVENTED BLVD STE 110 A&B", None, "suite 110B"),
    ("1016 INVENTED BLVD STE #101-#105", None, "suite 103"), ("1016 INVENTED BLVD STE 5 BLDG D", None, "suite D-5"), ("1016 INVENTED BLVD STE 110", None, "suite 110-112"), ("1016 INVENTED BLVD BLDG 4 STE 5", None, "suite 5 bldg 4"),
    ("1016 INVENTED BLVD STE 110A", None, "suite 110"), ("1016 INVENTED BLVD #PH-7", None, "unit 7"), ("1016 INVENTED BLVD STE B-16", None, "suite B"), ("1016 INVENTED BLVD STE A1-B", None, "suite A1"), ("1016 INVENTED BLVD STE 110", None, "suite 110A"), ("1016 INVENTED BLVD D4", "SUITE 344", "suite D4"),   # a letter that somebody left out, and two units
    ("1016 INVENTED BLVD BLDG 4", None, "suite 200"), ("1016-1020 INVENTED BLVD", None, "suite 5"), ("1016 INVENTED BLVD STE 200", None, "building 4"),       # a building and a range of house numbers are no unit
    ("1016 INVENTED BLVD", "TOWER B SUITE 110", "suite 999"),     # the card can't show that second line, so there is nothing to put beside the typed one
    ("1016 INVENTED BLVD", None, "suite 110"),                    # a record with no unit says nothing about one
    ("1016 INVENTED BLVD UNIT 110", None, ""),                    # and nobody typed one
])
def test_no_line_when_a_record_may_have_the_unit_or_gives_none(line, second, typed):
    assert both(at(line, second), street="1016 invented blvd", unit=typed) == []


THERE = replace(STORE, street="1016 INVENTED BLVD", unit="8")          # another record of the company at the same street


@pytest.mark.parametrize("line, second, typed", [
    ("1016 INVENTED BLVD INVENTED PLAZA", "SUITE 110", "suite 110"), ("1016 INVENTED BLVD OFFICE 110", None, "suite 110"), ("1016 INVENTED BLVD NO 110", None, "suite 110"), ("1016 INVENTED BLVD S-110", None, "suite 110"),
    ("1016 INVENTED BLVD SUITES 110-112", None, "suite 111"), ("1016 INVENTED BLVD SUTE 110", None, "suite 110"), ("INVENTED PLAZA, 1016 INVENTED BLVD", "SUITE 110", "suite 110"), ("1016 INVENTED RD", "SUITE 110", "suite 110"),
    ("1016 INVENTED BLVD., 110", None, "suite 110"), ("1016 INVENTED BLVD PH 2", None, "#2"), ("1016 INVENTED BLVD SUITE TWO", None, "suite 2"), ("1016 INVENTED BLVD", "SUITE TWO", "suite 2"), ("1016 INVENTED BLVD", "SUITE A & B", "suite B"),
    ("1016 INVENTED BLVD", "110", "suite 110"), ("1016 INVENTED BLVD", "SUITE 110", "suite 110"), ("1016 INVENTED BLVD STE A1-A5", None, "suite A3"),
])
def test_a_right_unit_is_not_doubted_beside_another_record_at_the_same_street(line, second, typed):
    """The third review of Dec 26, 2026 found these: the principal address could not be read, and the line then quoted the location's unit 8."""
    assert both(at(line, second), [THERE], street="1016 invented blvd", unit=typed) == []


def test_a_wrong_unit_gets_the_line_beside_another_record_at_the_same_street():
    assert both(at("1016 INVENTED BLVD", "SUITE 110"), [THERE], street="1016 invented blvd", unit="suite 999") == [f"{UNIT} You typed Suite 999. Its location on record is at 1016 Invented Blvd Unit 8."]


def test_a_foreign_postal_code_is_no_zip_code_to_quote():
    assert ZIP not in pages(replace(at(), principal_zip="M5V 2T6"), city="Boynton Beach", zip_code="33101")[1]


def test_a_typed_range_of_house_numbers_is_no_unit():
    assert not any(line.startswith(UNIT) for line in both(at("1016 INVENTED BLVD STE 5"), street="1016-1020 invented blvd"))


@pytest.mark.parametrize("line, typed", [("1016 INVENTED BLVD STE 110A", "suite 110B"), ("1016 INVENTED BLVD STE A1", "suite B1"), ("1016 INVENTED BLVD STE110", "suite 11"), ("1016 INVENTED BLVD APT B", "#C")])
def test_another_plain_unit_gets_the_line(line, typed):
    assert [said.startswith(UNIT) for said in both(at(line), street="1016 invented blvd", unit=typed)] == [True]


def test_a_unit_on_the_second_address_line_is_the_one_that_is_compared():
    assert both(at("1016 INVENTED BLVD", "SUITE 110"), street="1016 invented blvd", unit="#999") == [f"{UNIT} You typed #999. The state has 1016 Invented Blvd, Suite 110."]


def test_a_unit_is_compared_with_the_location_the_card_begins_with():
    assert both(at("1 INVENTED WAY"), [STORE], street="100 invented plaza", unit="#9") == [f"{UNIT} You typed #9. Its location on record is at 100 Invented Plaza Unit 8."]
    assert both(at("1 INVENTED WAY"), [STORE], street="100 invented plaza", unit="#8") == []


def test_no_line_when_another_location_of_the_company_there_has_the_unit():
    second = replace(STORE, place_id="9009", place_name="INVENTED AIR SUPPLY", name_key="INVENTED AIR SUPPLY", unit="9", citation="Florida food store permit 9009")
    assert both(at("100 INVENTED PLAZA UNIT 4"), [STORE, second], street="100 invented plaza", unit="#9") == []


def test_on_another_street_the_street_is_the_line_and_the_unit_is_none():
    assert [line.split(".")[0] for line in both(at(), street="950 palm rd", unit="#9")] == ["The street may be different"]


def test_a_care_of_line_is_never_printed_for_its_unit():
    page, report = pages(at("C/O SOMEBODY 1016 INVENTED BLVD UNIT 110"), street="1016 invented blvd", unit="#9")
    assert UNIT not in page and UNIT not in report


@pytest.mark.parametrize("text, key", [
    ("Suite 110", "110"), ("STE.110", "110"), ("ste110", "110"), ("#0110", "110"), ("Unit A-01", "A1"), ("apt b", "B"), ("STE 110A", "110A"),
    ("STE 110-112", None), ("STE A1-A5", None), ("STE 110A&B", None), ("BLDG 4", None), ("SUITE 5 BLDG D", None), ("suite no. 5", None), ("110", None), ("2ND FLOOR", None), ("TOWER B SUITE 110", None),
])
def test_only_a_plain_unit_is_compared(text, key):
    assert one_unit(text) == key


@pytest.mark.parametrize("address, key", [("1016 A Blvd", ""), ("1016 A Blvd, Suite 110", "110"), ("1016 A Blvd BLDG 4 STE 200", None), ("6001-24 A BLVD", None), ("1016 A BLVD 110", None), ("9 STATE RD 13", "")])
def test_what_an_address_has_behind_its_street(address, key):
    assert unit_behind(address) == key


@pytest.mark.parametrize("street, unit, typed", [("1 A St", "Suite 9", "Suite 9"), ("1 A St, Suite 9", "", "Suite 9"), ("1 A St #9", "", "#9"), ("6001-24 Argyle", "", "24"), ("1 A St", "", "")])
def test_the_unit_as_it_was_typed(street, unit, typed):
    assert unit_typed(street, unit) == typed


# --- The ZIP code --------------------------------------------------------------------------------

def test_a_zip_code_on_no_record_is_said_on_the_card_and_on_the_report_and_no_longer_above_them():
    page, report = pages(at(), city="Boynton Beach", zip_code="33101")
    line = f"{ZIP} You typed ZIP code 33101. The state has ZIP code 33426."
    assert line in words(cards(page)[0]) and line in words(report) and NOTICE not in words(page)
    assert "Name and place match" in words(cards(page)[0])        # the label and the order of the list are what they were (decision d57)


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


@pytest.mark.parametrize("unit_on_the_roll", ["", "8"])
def test_a_right_unit_gets_no_line_when_only_the_principal_address_has_it(unit_on_the_roll):
    """The tax roll often leaves the unit out, or has another one. The report shows the principal address too."""
    home, there = at("100 INVENTED PLAZA UNIT 9"), replace(STORE, unit=unit_on_the_roll or None)
    assert UNIT not in pages(home, [there], **{**BY_ADDRESS, "street": "100 invented plaza"}, unit="suite 9")[1]
    assert (UNIT in pages(home, [there], **{**BY_ADDRESS, "street": "100 invented plaza"}, unit="suite 10")[1]) is bool(unit_on_the_roll)      # the line is about the location that was opened, so without a unit of its own there is none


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
