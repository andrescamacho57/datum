"""test_location_page.py: the page of one location, with the companies on record for it (decision d70).

The brand and its shops are the invented ones of test_brand_box.py.
"""

import re
from dataclasses import replace

import pytest

import report_fixtures as fx
from datum import wording
from datum.location_page import companies_for, uses_the_brand
from datum.places import FakePlaces
from datum.report_builder import LicenseRow
from test_brand_box import AT_NORTH, AT_SOUTH, ALL, NOBODY, NORTH, OTHER, SOUTH, box
from test_chain_box import trade_name
from test_places import MIDDLES, company, found_for
from test_web import client_for, make
from test_web_sites import words

LOCAL = replace(company("L26000000005", "FERNIX JAX LLC", city="JACKSONVILLE", zip_code="32223"), principal_address_1="30 INVENTED AVENUE", principal_state="FL")   # it runs the shop whose record names nobody
LANDLORD = replace(LOCAL, document_number="L26000000006", entity_name="INVENTED CENTER LLC")
AT_ITS_SHOP = replace(NORTH, principal_address_1="10 INVENTED AVE", principal_state="FL")
PLACES = [AT_NORTH, AT_SOUTH, NOBODY]


def shown(place_id, companies=ALL, places=PLACES, names=(), typed="Fernix"):
    """(document number, tie) of each company on the page of this location."""
    found = found_for(typed, list(companies), list(places), zip_code="32259")
    found = replace(found, pool=[replace(one, trade_name=dict(names).get(one.company.document_number)) for one in found.pool])
    made = box(name=typed, companies=companies, places=places)
    site = next(site for site in made.shops if site.records[0].place_id == place_id)
    return [(one.candidate.company.document_number, one.tie) for one in companies_for(site, made, found)[0]]


def test_the_company_of_the_locations_own_record_is_shown():
    assert shown("1") == [("L26000000001", "record")]


def test_a_local_company_at_the_address_stands_before_the_one_on_the_record():
    here = replace(LOCAL, principal_address_1="10 INVENTED AVE STE 4")
    assert shown("1", companies=(*ALL, here)) == [("L26000000005", "address"), ("L26000000001", "record")]


def test_the_company_of_the_record_stands_there_once_also_when_the_address_is_its_own():
    assert shown("1", companies=(AT_ITS_SHOP, SOUTH, OTHER)) == [("L26000000001", "record")]


def test_a_location_without_a_company_shows_the_local_one_and_only_without_it_the_brands_others():
    assert shown("3", companies=(*ALL, LOCAL)) == [("L26000000005", "address")]
    assert shown("3") == [("L26000000002", "brand"), ("L26000000001", "brand")]


def test_an_address_that_several_companies_of_the_brand_gave_says_nothing_about_any_of_them():
    """It is often an office: one on record holds over a hundred companies of its brand, most of them named for another town."""
    crowd = (LOCAL, replace(LOCAL, document_number="L26000000007", entity_name="FERNIX OF MIAMI LLC"))
    assert shown("3", companies=(*ALL, *crowd)) == [("L26000000002", "brand"), ("L26000000001", "brand")]
    here = tuple(replace(one, principal_address_1="10 INVENTED AVE") for one in crowd)
    assert shown("1", companies=(*ALL, *here)) == [("L26000000001", "record")]
    assert shown("1", companies=(AT_ITS_SHOP, SOUTH, OTHER, here[0])) == [("L26000000005", "address"), ("L26000000001", "record")]      # the location's own company is none of the several: each of the two has its own reason
    south, _, nobody = (words(answer.text) for answer in pages(companies=(*ALL, *crowd))[2])
    assert wording.LOCATION_SEVERAL in nobody and wording.LOCATION_OPEN in nobody and wording.LOCATION_SEVERAL not in south


@pytest.mark.parametrize("change", [{"entity_name": "JAX FERNIX LANDLORD LLC"}, {"status_code": "I"}, {"principal_address_1": "31 INVENTED AVE"}, {"principal_zip": "33101", "principal_city": "MIAMI"},
                                    {"principal_state": "NC"}, {"principal_zip": None, "principal_city": None}])
def test_another_name_an_inactive_company_and_another_address_do_not_count(change):
    assert ("L26000000005", "address") not in shown("3", companies=(*ALL, replace(LOCAL, **change)))


def test_a_trade_name_that_begins_with_the_brand_counts():
    other = replace(LOCAL, entity_name="JAX FERNIX HOLDINGS LLC")
    assert shown("3", companies=(*ALL, other), names=[("L26000000005", trade_name("FERNIX BEACH", other))]) == [("L26000000005", "address")]


@pytest.mark.parametrize("typed, name, counts", [
    ("The Fernix Store", "THE FERNIX STORE #12", True), ("The Fernix Store", "FERNIX STORE OF JAX LLC", True), ("Bath & Fernix", "BATH AND FERNIX JAX LLC", True),
    ("Fernix's", "FERNIX'S OF JAX", True), ("Fer Nix", "FERNIX, INC.", True), ("Fernix", "FERNIXSON LLC", False), ("Fernix", "JAX FERNIX LLC", False), ("Fernix", "", False)])
def test_what_begins_with_the_typed_name(typed, name, counts):
    by_name, by_trade_name = found_for("Fernix", [replace(LOCAL, entity_name=name), replace(LOCAL, document_number="L26000000009", entity_name="HOLDINGS LLC")], []).pool
    assert uses_the_brand(by_name, typed) == uses_the_brand(replace(by_trade_name, trade_name=trade_name(name, LOCAL)), typed) == counts


def test_no_more_than_three_companies_of_other_locations_are_shown():
    more = [replace(NORTH, document_number=f"L2600000010{at}", entity_name=f"FERNIX {name} LLC") for at, name in enumerate(("EAST", "WEST", "BAY"))]
    places = [*PLACES, *(replace(AT_NORTH, place_id=f"1{at}", document_number=one.document_number, street=f"{70 + at} INVENTED AVE") for at, one in enumerate(more))]
    assert [tie for _, tie in shown("3", companies=(*ALL, *more), places=places)] == ["brand"] * 3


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
        assert re.findall(r'<h3 class="as-recorded">([^<]*)</h3>', html) == [name] and "contract shows which company is your client" in html
        assert (wording.LOCATION_ONE in html and wording.LOCATION_CHECK in html) == (html != nobody) and (wording.LOCATION_ADDRESS in html and wording.LOCATION_ADDRESS_NOTE in words(html)) == (html == nobody)
        assert wording.GLANCE_REGISTRATION in html and wording.GLANCE_LIENS in html and html.count('class="open-report"') == 1
        report = client.get(re.search(r'href="(/company/[^"]+)"', html).group(1).replace("&amp;", "&"))
        assert report.status_code == 200 and name in report.text
    assert wording.LOCATION_WHY_RECORD in words(south) and wording.LOCATION_WHY_ADDRESS in nobody and wording.LOCATION_WHY_RECORD not in words(nobody)


def test_a_location_that_no_record_settles_says_so_and_names_the_other_location():
    text = words(pages()[2][2].text)
    assert wording.LOCATION_OPEN in text and wording.LOCATION_OPEN_NOTE in text and wording.LOCATION_ONE not in text and wording.LOCATION_MANY not in text
    assert wording.LOCATION_WHY_OTHER.format(street="20 Invented Ave") in text and wording.LOCATION_WHY_OTHER.format(street="10 Invented Ave") in text
    assert wording.LOCATION_WHY_RECORD not in text


def cards(answer):
    """The words of each company's card, and the links in the sentence that says what ties it to the location."""
    return [(words(card), re.findall(r'href="(https:[^"]+)"', card.split('<dl class="at-a-glance">')[0])) for card in re.findall(r"<article>.*?</article>", answer.text, re.DOTALL)]


def test_each_sentence_about_a_tie_links_the_record_it_comes_from():
    south, north, nobody = pages(companies=(*ALL, replace(LOCAL, principal_address_1="10 INVENTED AVE")))[2]
    (local, of_local), (record, of_record) = cards(north)
    assert wording.LOCATION_WHY_ADDRESS in local and "sunbiz" in of_local[0] and wording.LOCATION_WHY_RECORD in record and of_record == ["https://records.example.test/1"]
    assert wording.LOCATION_MANY in words(north.text) and wording.LOCATION_CHECK in words(north.text)
    assert [links for _, links in cards(nobody)] == [["https://records.example.test/2"], ["https://records.example.test/1"]]     # of the other locations, in the order of the sentences above


def test_a_company_that_gave_another_zip_code_of_the_town_shows_it():
    text, _ = cards(pages(companies=(*ALL, replace(LOCAL, principal_zip="32256-1234")))[2][2])[0]
    assert "Gave the state 30 Invented Avenue in this town, with ZIP code 32256, as its principal address. Datum did not compare the suite or unit." in text and wording.LOCATION_WHY_ADDRESS not in text
    more = [*PLACES, replace(NOBODY, place_id="tax-3", source="tax_roll", zip5=None)]      # a second record of the shop, without a ZIP code
    north = replace(LOCAL, principal_zip="32256", principal_address_1="30 N INVENTED AVE")
    text, _ = cards(pages(companies=(*ALL, north), places=more)[2][2])[0]
    assert "Gave the state 30 N Invented Ave in this town, with ZIP code 32256" in text
    for line in ("30 INVENTED AVE %", "30 INVENTED AVE STE 4 C/O I PERSON"):       # no page repeats a line with a care-of mark (decision d80)
        text, _ = cards(pages(companies=(*ALL, replace(LOCAL, principal_zip="32256", principal_address_1=line)))[2][2])[0]
        assert "Gave the state this street address in this town, with ZIP code 32256, as its principal address." in text and "%" not in text and "person" not in text.lower()
    both = [*PLACES, replace(NOBODY, place_id="tax-3", source="tax_roll", zip5="32256")]                  # one of its records has the company's ZIP code
    assert wording.LOCATION_WHY_ADDRESS in cards(pages(companies=(*ALL, north), places=both)[2][2])[0][0]


@pytest.mark.parametrize("lines", [("10 INVENTED AVE STE 8", None), ("10 INVENTED AVE", "SUITE 8"), ("10 INVENTED AVE BLDG 4 STE 8", None), ("10-20 INVENTED AVE", None), ("10 INVENTED AVE", None)])
def test_the_page_of_a_unit_says_that_only_the_street_of_a_company_was_compared(lines):
    """Suite 8 is not unit 4, and the page said that the company there gave "this address". No unit is read out of the company's line: building 4 and the 20 of 10-20 are none."""
    the_list, made = pages(companies=(*ALL, replace(LOCAL, principal_address_1=lines[0], principal_address_2=lines[1])), places=[replace(AT_NORTH, unit="4"), AT_SOUTH, NOBODY])[1:]
    assert "see what the records say about its company" in the_list and "companies on record for it" not in the_list
    page = made[1]
    assert '<h1 class="company">10 Invented Ave Unit 4</h1>' in page.text
    assert "Gave the state this street address as its principal address. Datum did not compare the suite or unit." in cards(page)[0][0]
    assert "The companies on record at this street address" in page.text and "state this address" not in page.text and "for this location<" not in page.text


def test_a_card_shows_the_registration_the_liens_and_what_was_not_checked():
    text, _ = cards(pages()[2][0])[0]
    assert re.search(wording.GLANCE_REGISTRATION + r", as of \w+ \d+, \d{4} Active", text) and re.search(wording.GLANCE_LIENS + r"[^.]* (None|\d)", text) and wording.HEADING_NOT_CHECKED in text


def rows(html, kind):
    """The facts of a list of them, each as (its name, what it says), without the day."""
    listed = re.search(rf'<{kind}>(.*?)</dl>', html, re.DOTALL).group(1)
    return [(words(name).split(" as of ")[0].rstrip(","), words(said)) for name, said in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", listed, re.DOTALL)]


def test_a_card_says_everything_that_the_first_screen_of_the_report_says():
    """An inactive license stood on the report and not here, and a card that names only the active one reads as the whole story."""
    flags = {flag.flag_type: flag for flag in fx.load_flags()}
    lien, inactive = (replace(flags[kind], document_number=SOUTH.document_number) for kind in ("federal_tax_lien", "dbpr_license_inactive"))
    license_row = LicenseRow("CCC9900001", "CCC", "Certified Roofing Contractor", "current, active", fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 1), inactive.source_url, "Florida DBPR license CCC9900001", inactive.fetched_at, False)
    liens = [replace(lien, source_record_id=f"26FLR000000{at}", citation=f"Lien 26FLR000000{at}", status="open") for at in (1, 2)]
    for of_company, details in (([*liens, inactive], ["Newest", "1 license, inactive"]), ([liens[0]], ["Filed"]), ([inactive], ["1 license, inactive"]), ([], [])):
        client, _, made = pages(flags=of_company, report_trade_names={"licenses": {SOUTH.document_number: [license_row]}})
        here = rows(made[0].text, 'dl class="at-a-glance"')
        report = client.get(re.search(r'href="(/company/[^"]+)"', made[0].text).group(1).replace("&amp;", "&"))
        assert here == rows(report.text, r'section class="summary">\s*<dl')
        text = " ".join(said for _, said in here)
        assert "1 roofing license, current and active" in text and all(detail in text for detail in details)


def test_the_trade_name_of_a_local_company_stands_on_its_card():
    owner = replace(LOCAL, entity_name="JAX HOLDINGS LLC")
    text, links = cards(pages(companies=(*ALL, owner), trade_names=[(owner, trade_name("FERNIX BEACH", owner))])[2][2])[0]
    assert wording.LOCATION_WHY_TRADE_NAME.format(name="FERNIX BEACH") in text and links[-1] == trade_name("", owner).source_url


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
