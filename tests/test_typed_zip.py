"""test_typed_zip.py: a typed ZIP code that is on no record is said on the card and on the report.

A review of Dec 26, 2026 typed a wrong ZIP code whose warning stood above the list and was gone
from the report. The line is tested both ways: that it is there, and that it stays away when a
record may agree. Every company and address here is invented.

Run from ~/datum:  pytest
"""

import re
from dataclasses import replace

import pytest

import report_fixtures as fx
from datum import wording
from datum.places import FakePlaces
from test_web import client_for, make, nobody_by_name
from test_web_sites import CHAIN, MIAMI, MIDDLES, STORE, cards, words

COMPANY = next(company for company in fx.load_companies() if company.document_number == CHAIN)          # INVENTED AIR CONDITIONING, LLC, in Boynton Beach
ZIP, NOTICE = wording.ZIP_MAY_BE_DIFFERENT, "No address on this page has the ZIP code"


def at(line="1016 INVENTED BLVD UNIT 110"):
    return replace(COMPANY, principal_address_1=line, principal_zip="33426")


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
    (replace(at(), principal_zip="00000"), (), "33101"), (replace(at(), principal_zip="M5V 2T6"), (), "33101"),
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


def address_report(company, places, link=0, **typed):
    """The report opened from an address page."""
    app = make(extract=lambda text: {**BY_ADDRESS, "city": "", **typed}, companies=[company], places=FakePlaces(list(places), [company], MIDDLES))[0]
    browser = client_for(app)
    page = browser.post("/search", data={"note": "a note"}).text
    return words(browser.get(re.findall(r'href="(/company/[^"]+)"', page)[link].replace("&amp;", "&")).text)


@pytest.mark.parametrize("zip5, typed, middles", [("33436", "33426", {}), ("33426", "33427", {"33427": (26.54, -80.08)})])
def test_a_picked_location_gets_no_zip_line_when_the_company_has_the_typed_one_or_it_is_near(zip5, typed, middles, monkeypatch):
    for zip_code, middle in middles.items():
        monkeypatch.setitem(MIDDLES, zip_code, middle)
    assert ZIP not in address_report(at("100 INVENTED PLAZA UNIT 8"), [replace(STORE, zip5=zip5)], link=-1, street="100 invented plaza", unit="#8", zip_code=typed)


def test_a_company_opened_from_an_address_page_has_the_line_for_its_principal_address():
    assert f"{ZIP} You typed ZIP code 33101. The state has ZIP code 33426." in address_report(at(SUITE), [], zip_code="33101")
    assert ZIP not in address_report(at(SUITE), [], zip_code="33426")


def test_no_line_beside_one_that_shows_two_cities():
    said, = both(at(), street="1016 invented blvd", city="tampa", zip_code="33601")
    assert said.startswith("The city may be different")


def test_a_location_opened_from_an_address_page_has_its_own_line():
    _, report = pages(at("1 INVENTED WAY"), [STORE], **{**BY_ADDRESS, "street": "100 invented plaza"}, unit="#9", city="Boynton Beach", zip_code="33101")
    assert f"{ZIP} You typed ZIP code 33101. Its location on record is in ZIP code 33426." in words(report)


def test_a_name_that_nobody_has_is_said_on_the_report_too():
    page, report = pages(at(SUITE), app=nobody_by_name, business_name="Xylo Zephyr Roofing", street="1016 invented blvd")
    assert "No company with a name close to that was found" in words(page)
    assert 'No company with a name close to "Xylo Zephyr Roofing" was found. This company is here by its address alone. Check that this is the company you mean.' in words(report)


def test_what_was_typed_is_escaped_in_every_new_line():
    page, report = pages(at(SUITE), app=nobody_by_name, business_name="<b>Xylo</b>", street="1016 invented blvd")
    assert "<b>Xylo" not in page + report
