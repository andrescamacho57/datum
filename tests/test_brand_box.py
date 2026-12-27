"""test_brand_box.py: a brand whose locations near the typed place belong to other companies than the list begins with (decision d69).

Every business and address is invented, but for the two kinds of search: a pizza brand whose shops
are a company each, and a chain that a company with only the registered trade name stood in front of.
"""

import re
from dataclasses import replace

import pytest

from datum import wording
from datum.brand_box import brand_box
from datum.places import FakePlaces
from datum.search import rank
from datum.web import app as web
from test_chain_box import order, trade_name
from test_places import MIDDLES, company, found_for, place
from test_web_sites import page_for, words

NORTH = company("L26000000001", "FERNIX NORTH LLC", city="JACKSONVILLE", zip_code="32223")
SOUTH = company("L26000000002", "FERNIX SOUTH LLC", city="JACKSONVILLE", zip_code="32223")
OTHER = company("L26000000003", "FERNIX PAPER LLC", city="ST JOHNS", zip_code="32259")                 # it holds the word, sits in the typed ZIP code and has no shop
AT_NORTH = place("1", "FERNIX #1", "L26000000001", "10 INVENTED AVE", at=(30.16, -81.63))
AT_SOUTH = place("2", "FERNIX", "L26000000002", "20 INVENTED AVE", zip5="32259", city="ST JOHNS", at=(30.08, -81.58))
NOBODY = place("3", "FERNIX", None, "30 INVENTED AVE", at=(30.16, -81.63))
FAR = place("4", "FERNIX", "L26000000001", "40 INVENTED AVE", zip5="33101", city="MIAMI", at=(25.77, -80.20))
SECOND = replace(AT_NORTH, place_id="6", street="60 INVENTED AVE")
ALL = (NORTH, SOUTH, OTHER)


def box(name="Fernix", zip_code="32259", city="", street="", companies=ALL, places=(AT_NORTH, AT_SOUTH, NOBODY, FAR), first=OTHER, first_fits=False, alone=False):
    found = found_for(name, list(companies), list(places), city, zip_code, street)
    first = next(candidate for candidate in rank(list(companies), name, city, limit=None, zip_code=zip_code) if candidate.company == first)
    return brand_box(found, name, zip_code, street, first, first_fits, alone)


def ids(found):
    return [site.records[0].place_id for site in found.shops]


def test_the_box_holds_the_near_locations_of_that_name_the_typed_zip_code_first():
    found = box()
    assert ids(found) == ["2", "1", "3"] and found.companies.keys() == {"L26000000001", "L26000000002"}
    assert box(zip_code="", city="Jacksonville") and "4" not in ids(box(zip_code="", city="Jacksonville"))


@pytest.mark.parametrize("typed", [{"zip_code": ""}, {"street": "10 Invented Ave"}, {"name": "Fernix #1"}, {"zip_code": "99999"}, {"name": "Fernix Paper"}])
def test_there_is_no_box_without_a_place_to_measure_from_or_with_a_street_a_store_number_or_another_name(typed):
    assert box(**typed) is None


def test_only_the_very_name_counts():
    longer = replace(AT_NORTH, place_name="FERNIX GARDEN SUPPLY", name_key="FERNIX GARDEN SUPPLY")
    assert ids(box(places=[longer, AT_SOUTH, NOBODY, SECOND])) == ["2", "6", "3"]


def test_a_longer_name_counts_for_a_company_that_is_registered_to_trade_as_the_brand():
    """The closest V Pizza stands on its record as V PIZZA MANDARIN LLC. An owner's other business is no location of the brand."""
    longer = replace(AT_NORTH, place_name="FERNIX NORTH LLC", name_key="FERNIX NORTH")
    station = replace(AT_NORTH, place_id="8", street="80 INVENTED AVE", place_name="GAS BY FERNIX", name_key="GAS BY FERNIX")
    given = [longer, station, AT_SOUTH, SECOND]
    found = found_for("Fernix", list(ALL), given, zip_code="32259")
    assert ids(brand_box(found, "Fernix", "32259", "", found.pool[0], False, False)) == ["2", "6"]
    registered = replace(found, pool=[replace(one, trade_name=trade_name("FERNIX", NORTH)) if one.company == NORTH else one for one in found.pool])
    assert ids(brand_box(registered, "Fernix", "32259", "", found.pool[0], False, False)) == ["2", "1", "6"]


def test_a_company_is_named_only_by_a_record_of_that_location():
    """NOBODY is at another address than any settled location, so its row names no company. At the address of one, it is left out."""
    found = box()
    assert [site.document_number for site in found.shops] == ["L26000000002", "L26000000001", ""]
    assert "3" not in ids(box(places=[AT_NORTH, AT_SOUTH, replace(NOBODY, street="10 INVENTED AVE")]))
    assert box(places=[NOBODY]) is None                                   # nobody is named at all: decision d67's case, or none


def test_there_is_no_box_when_the_list_begins_with_the_one_that_was_meant():
    assert box(places=[AT_NORTH, replace(AT_NORTH, place_id="5", street="50 INVENTED AVE")], first=NORTH) is None     # one company runs them all
    assert box(first=NORTH, first_fits=True, alone=True) is None                                                     # it alone fits, and has a location here
    named = company("P26000000004", "FERNIX, INC.")
    assert box(companies=(*ALL, named), first=named, first_fits=True) is None                                        # registered under the very name
    assert box(first=NORTH, first_fits=True)                                                                         # one of several


def test_one_location_with_a_company_is_no_choice():
    assert box(places=[AT_NORTH, NOBODY]) is None and box(places=[AT_NORTH, SECOND, NOBODY])


def test_a_row_that_opens_a_report_comes_before_one_that_does_not_but_never_before_the_typed_zip_code():
    here = replace(NOBODY, place_id="7", street="70 INVENTED AVE", zip5="32259", city="ST JOHNS", latitude=30.08, longitude=-81.58)
    assert ids(box(places=[AT_NORTH, SECOND, here, replace(NOBODY, latitude=30.10, longitude=-81.60)])) == ["7", "1", "6", "3"]


def test_the_first_company_on_the_list_has_a_row_when_no_open_row_names_it():
    """In 18 of 4,927 saved searches the right company was first on the list and had no location in the box above it (Dec 27, 2026)."""
    part = page().text.split('<section class="chain-box">')[1].split("</section>")[0]
    assert wording.BRAND_LEADER in part and re.search(r'href="/company/L26000000003\?from=[^"&]+"', part)
    first = page(places=[AT_NORTH, AT_SOUTH, NOBODY], companies=[NORTH, SOUTH], zip_code="", city="Jacksonville").text
    assert wording.BRAND_NOTE in first and wording.BRAND_LEADER not in first


def test_a_company_the_search_did_not_read_costs_the_box():
    assert box(companies=(OTHER,), places=[AT_NORTH, AT_SOUTH]) is None


def page(places=(AT_NORTH, AT_SOUTH, NOBODY, FAR), companies=ALL, **fields):
    return page_for(list(places), list(companies), MIDDLES, business_name="Fernix", **{"zip_code": "32259", **fields})


def test_the_page_shows_the_box_above_the_list_and_the_list_keeps_its_order(monkeypatch):
    shown = page()
    text = words(shown.text)
    assert shown.status_code == 200 and wording.brand_heading("Fernix", "32259", "") in text and wording.BRAND_NO_COMPANY in text
    assert text.index("20 Invented Ave") < text.index("10 Invented Ave") < text.index("30 Invented Ave") < text.index(wording.BOX_LIST)
    assert text.count("30 Invented Ave") == 1 + text.split("Sources")[1].count("30 Invented Ave")         # in the box, and not a second time under the list
    monkeypatch.setattr(web, "brand_box", lambda *given: None)
    without = page()
    assert wording.BRAND_NOTE not in words(without.text) and wording.BOX_LIST not in words(without.text)
    assert order(shown.text) == order(without.text) != []


def test_a_row_opens_the_report_of_its_own_company_with_that_location_first():
    from test_web import client_for, make
    note = {"business_name": "Fernix", "city": "", "street": "", "zip_code": "32259", "is_specific": True}
    app, _ = make(extract=lambda typed: dict(note), companies=list(ALL), places=FakePlaces([AT_NORTH, AT_SOUTH, NOBODY], list(ALL), MIDDLES))
    client = client_for(app)
    html = client.post("/search", data={"note": "a note"}).text
    links = re.findall(r'href="(/company/(\w+)\?from=[^"]*at=b\d+)"', html)
    assert [number for _, number in links] == ["L26000000002", "L26000000001"]
    for (link, _), (mine, name) in zip(links, (("20 Invented Ave", "FERNIX SOUTH LLC"), ("10 Invented Ave", "FERNIX NORTH LLC"))):
        report = client.get(link.replace("&amp;", "&"))
        assert report.status_code == 200 and name in report.text and mine in words(report.text)


def test_every_statement_in_the_box_has_its_source_and_no_id_stands_twice():
    html = page().text
    part = html.split('<section class="chain-box">')[1].split("</section>")[0]
    assert all(f"https://records.example.test/{number}" in part for number in "123") and "https://search.sunbiz.org/" in part
    found = re.findall(r'\bid="([^"]+)"', html)
    assert len(found) == len(set(found))


def test_the_box_shows_five_and_folds_the_rest_and_a_box_that_fails_costs_the_page_nothing(monkeypatch):
    many = [replace(AT_NORTH, place_id=str(10 + at), street=f"{at} OTHER AVE") for at in range(1, 5)]
    html = page([AT_NORTH, AT_SOUTH, *many, NOBODY]).text
    assert wording.BRAND_MORE_MANY.format(count=2) in html
    assert "<script>" not in page(places=[replace(AT_NORTH, place_name="FERNIX", city="<script>"), AT_SOUTH]).text
    monkeypatch.setattr(web, "brand_box_for_page", lambda *given: 1 / 0)
    broken = page()
    assert broken.status_code == 200 and wording.BRAND_NOTE not in broken.text
