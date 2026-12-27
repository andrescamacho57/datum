"""test_location_page.py: the page of one location, with the companies on record for it (decision d70).

The brand and its shops are the invented ones of test_brand_box.py.
"""

import re
from dataclasses import replace

import pytest

from datum import wording
from datum.location_page import companies_for
from datum.places import FakePlaces
from test_brand_box import AT_NORTH, AT_SOUTH, ALL, NOBODY, NORTH, OTHER, SOUTH, box
from test_chain_box import trade_name
from test_places import MIDDLES, company, found_for
from test_web import client_for, make
from test_web_sites import words

LOCAL = replace(company("L26000000005", "FERNIX JAX LLC", city="JACKSONVILLE", zip_code="32223"), principal_address_1="30 INVENTED AVENUE")   # it runs the shop whose record names nobody
LANDLORD = replace(LOCAL, document_number="L26000000006", entity_name="INVENTED CENTER LLC")
PLACES = [AT_NORTH, AT_SOUTH, NOBODY]


def shown(place_id, companies=ALL, places=PLACES, names=()):
    """(document number, tie) of each company on the page of this location."""
    found = found_for("Fernix", list(companies), list(places), zip_code="32259")
    found = replace(found, pool=[replace(one, trade_name=dict(names).get(one.company.document_number)) for one in found.pool])
    made = box(companies=companies, places=places)
    site = next(site for site in made.shops if site.records[0].place_id == place_id)
    return [(one.candidate.company.document_number, one.tie) for one in companies_for(site, made, found)[0]]


def test_the_company_of_the_locations_own_record_is_shown():
    assert shown("1") == [("L26000000001", "record")]


def test_a_local_company_at_the_address_stands_before_the_one_on_the_record():
    here = replace(LOCAL, principal_address_1="10 INVENTED AVE STE 4")
    assert shown("1", companies=(*ALL, here)) == [("L26000000005", "address"), ("L26000000001", "record")]


def test_the_company_of_the_record_stands_there_once_also_when_the_address_is_its_own():
    assert shown("1", companies=(replace(NORTH, principal_address_1="10 INVENTED AVE"), SOUTH, OTHER)) == [("L26000000001", "record")]


def test_a_location_without_a_company_shows_the_local_one_and_only_without_it_the_brands_others():
    assert shown("3", companies=(*ALL, LOCAL)) == [("L26000000005", "address")]
    assert shown("3") == [("L26000000002", "brand"), ("L26000000001", "brand")]


def test_an_address_that_several_companies_of_the_brand_gave_says_nothing_about_any_of_them():
    """It is often an office: one on record holds over a hundred companies of its brand, most of them named for another town."""
    crowd = (LOCAL, replace(LOCAL, document_number="L26000000007", entity_name="FERNIX OF MIAMI LLC"))
    assert shown("3", companies=(*ALL, *crowd)) == [("L26000000002", "brand"), ("L26000000001", "brand")]
    here = tuple(replace(one, principal_address_1="10 INVENTED AVE") for one in crowd)
    assert shown("1", companies=(*ALL, *here)) == [("L26000000001", "record")]
    south, _, nobody = (words(answer.text) for answer in pages(companies=(*ALL, *crowd))[2])
    assert wording.LOCATION_SEVERAL in nobody and wording.LOCATION_OPEN in nobody and wording.LOCATION_SEVERAL not in south


@pytest.mark.parametrize("change", [{"entity_name": "THE FERNIX LANDLORD LLC"}, {"status_code": "I"}, {"principal_address_1": "31 INVENTED AVE"}, {"principal_zip": "33101", "principal_city": "MIAMI"}])
def test_another_name_an_inactive_company_and_another_address_do_not_count(change):
    assert ("L26000000005", "address") not in shown("3", companies=(*ALL, replace(LOCAL, **change)))


def test_a_trade_name_that_begins_with_the_brand_counts():
    other = replace(LOCAL, entity_name="JAX FERNIX HOLDINGS LLC")
    assert shown("3", companies=(*ALL, other), names=[("L26000000005", trade_name("FERNIX BEACH", other))]) == [("L26000000005", "address")]


def pages(companies=ALL, places=PLACES, **more):
    """The search's page and the page behind each row of its box, with the client that opened them."""
    note = {"business_name": "Fernix", "city": "", "street": "", "zip_code": "32259", "is_specific": True}
    client = client_for(make(extract=lambda typed: dict(note), companies=list(companies), places=FakePlaces(list(places), list(companies), MIDDLES), **more)[0])
    html = client.post("/search", data={"note": "a note"}).text
    links = [link.replace("&amp;", "&") for link in re.findall(r'href="(/location\?from=[^"]*at=b\d+)"', html)]
    return client, html, [client.get(link) for link in links]


def test_every_row_opens_the_page_of_its_location_with_its_companies_and_sources():
    client, _, made = pages(companies=(*ALL, LOCAL))
    assert [answer.status_code for answer in made] == [200, 200, 200]
    south, north, nobody = (answer.text for answer in made)
    for html, street, name, record in ((south, "20 Invented Ave", "FERNIX SOUTH LLC", "2"), (north, "10 Invented Ave", "FERNIX NORTH LLC", "1"), (nobody, "30 Invented Ave", "FERNIX JAX LLC", "3")):
        assert f'<h1 class="company">{street}</h1>' in html and f"https://records.example.test/{record}" in html
        assert re.findall(r'<h3 class="as-recorded">([^<]*)</h3>', html) == [name] and wording.LOCATION_ONE in html and wording.LOCATION_CHECK in html
        assert wording.GLANCE_REGISTRATION in html and wording.GLANCE_LIENS in html and html.count('class="open-report"') == 1
        report = client.get(re.search(r'href="(/company/[^"]+)"', html).group(1).replace("&amp;", "&"))
        assert report.status_code == 200 and name in report.text
    assert wording.LOCATION_WHY_RECORD in words(south) and wording.LOCATION_WHY_ADDRESS in nobody and wording.LOCATION_WHY_RECORD not in words(nobody)


def test_a_location_that_no_record_settles_says_so_and_names_the_other_location():
    text = words(pages()[2][2].text)
    assert wording.LOCATION_OPEN in text and wording.LOCATION_OPEN_NOTE in text and wording.LOCATION_ONE not in text and wording.LOCATION_MANY not in text
    assert wording.LOCATION_WHY_OTHER.format(street="20 Invented Ave") in text and wording.LOCATION_WHY_OTHER.format(street="10 Invented Ave") in text
    assert wording.LOCATION_WHY_RECORD not in text


def test_the_page_opens_only_from_a_list_that_is_kept():
    client, html, _ = pages()
    token = re.search(r"/location\?from=([^&\"]+)", html).group(1)
    for address in ("/location", "/location?at=b1", f"/location?from={token}", f"/location?from={token}&at=b99", "/location?from=nobodys&at=b1"):
        answer = client.get(address)
        assert answer.status_code == 404 and wording.LOCATION_GONE in answer.text, address


def test_a_record_with_markup_is_escaped_and_no_id_stands_twice():
    html = pages(companies=[replace(NORTH, entity_name="NORTH <S>LLC"), SOUTH, OTHER], places=[replace(AT_NORTH, street="10 <I>INVENTED AVE", city="<B>TOWN", place_name="FERNIX #1<U>", name_key="FERNIX"), AT_SOUTH, NOBODY])[2][1].text
    assert "&lt;" in html and not re.search(r"<(b|i|u|s)>", html, re.IGNORECASE)
    found = re.findall(r'\bid="([^"]+)"', html)
    assert len(found) == len(set(found))


def test_a_database_that_cannot_answer_gives_a_plain_message(monkeypatch):
    from datum.web import app as web
    monkeypatch.setattr(web.ReportBuilder, "build", lambda *given: 1 / 0)
    assert [answer.status_code for answer in pages()[2]] == [503] * 3
