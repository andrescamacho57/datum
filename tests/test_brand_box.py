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


def box(name="Fernix", zip_code="32259", city="", street="", companies=ALL, places=(AT_NORTH, AT_SOUTH, NOBODY, FAR), first=OTHER, alone=False):
    found = found_for(name, list(companies), list(places), city, zip_code, street)
    first = next(candidate for candidate in rank(list(companies), name, city, limit=None, zip_code=zip_code) if candidate.company == first)
    return brand_box(found, name, zip_code, street, first, alone)


def ids(found):
    return [site.records[0].place_id for site in found.shops]


def test_the_box_holds_the_near_locations_of_that_name_the_typed_zip_code_first():
    found = box()
    assert ids(found) == ["2", "1", "3"] and found.companies.keys() == {"L26000000001", "L26000000002"}
    in_city = replace(AT_SOUTH, place_id="13", street="25 INVENTED AVE", city="JACKSONVILLE", zip5="32223")
    assert sorted(ids(box(zip_code="", city="Jacksonville", places=(AT_NORTH, AT_SOUTH, NOBODY, FAR, in_city)))) == ["1", "13", "3"]      # with a city alone, not the next town's


@pytest.mark.parametrize("typed", [{"zip_code": ""}, {"street": "10 Invented Ave"}, {"zip_code": "99999"}, {"name": "Fernix Paper"}])
def test_there_is_no_box_without_a_place_to_measure_from_or_with_a_street_a_store_number_or_another_name(typed):
    assert box(**typed) is None


def test_beside_a_zip_code_the_city_brings_no_location_into_the_box():
    """Jacksonville is wide: a location there can be over 25 miles from the typed ZIP code. The ZIP code decides, as in the order of the list."""
    airport = [replace(AT_NORTH, place_id=at, street=f"{at} AIRPORT RD", zip5="32218", document_number=owner, latitude=30.48, longitude=-81.63) for at, owner in (("31", "L26000000001"), ("32", "L26000000002"))]
    assert box(city="Jacksonville", places=airport) is None and ids(box(city="Jacksonville", zip_code="", places=airport)) == ["31", "32"]
    assert ids(box(city="Jacksonville", places=[AT_NORTH, AT_SOUTH, *airport])) == ["2", "1"]


def test_only_the_very_name_counts():
    longer = replace(AT_NORTH, place_name="FERNIX GARDEN SUPPLY", name_key="FERNIX GARDEN SUPPLY")
    assert ids(box(places=[longer, AT_SOUTH, NOBODY, SECOND])) == ["2", "6", "3"]


def test_a_longer_name_counts_for_a_company_that_is_registered_to_trade_as_the_brand():
    """The closest V Pizza stands on its record as V PIZZA MANDARIN LLC. An owner's other business is no location of the brand."""
    longer = replace(AT_NORTH, place_name="FERNIX NORTH LLC", name_key="FERNIX NORTH")
    station = replace(AT_NORTH, place_id="8", street="80 INVENTED AVE", place_name="GAS BY FERNIX", name_key="GAS BY FERNIX")
    given = [longer, station, AT_SOUTH, SECOND]
    found = found_for("Fernix", list(ALL), given, zip_code="32259")
    assert ids(brand_box(found, "Fernix", "32259", "", found.pool[0], False)) == ["2", "6"]
    registered = replace(found, pool=[replace(one, trade_name=trade_name("FERNIX", NORTH)) if one.company == NORTH else one for one in found.pool])
    assert ids(brand_box(registered, "Fernix", "32259", "", found.pool[0], False)) == ["2", "1", "6"]


def test_a_company_is_named_only_by_a_record_of_that_location():
    """NOBODY is at another address than any settled location, so its row names no company. At the address of one, it is left out."""
    found = box()
    assert [site.document_number for site in found.shops] == ["L26000000002", "L26000000001", ""]
    assert "3" not in ids(box(places=[AT_NORTH, AT_SOUTH, replace(NOBODY, street="10 INVENTED AVE")]))
    assert box(places=[NOBODY]) is None                                   # nobody is named at all: decision d67's case, or none


def test_there_is_no_box_when_the_list_begins_with_the_one_that_was_meant():
    assert box(places=[AT_NORTH, replace(AT_NORTH, place_id="5", street="50 INVENTED AVE")], first=NORTH) is None     # one company runs them all
    assert box(first=NORTH, alone=True) is None                                                     # it alone fits, and has a location here
    named = company("P26000000004", "FERNIX, INC.")
    assert box(companies=(*ALL, named), first=named) is None                                        # registered under the very name
    assert box(first=NORTH)                                                                         # one of several
    assert box(first=OTHER, alone=True)                                                             # it alone fits, and has no location here


def test_one_location_with_a_company_is_no_choice():
    assert box(places=[AT_NORTH, NOBODY]) is None and box(places=[AT_NORTH, SECOND, NOBODY])


def test_a_row_that_opens_a_report_comes_before_one_that_does_not_but_never_before_the_typed_zip_code():
    here = replace(NOBODY, place_id="7", street="70 INVENTED AVE", zip5="32259", city="ST JOHNS", latitude=30.08, longitude=-81.58)
    assert ids(box(places=[AT_NORTH, SECOND, here, replace(NOBODY, latitude=30.10, longitude=-81.60)])) == ["7", "1", "6", "3"]


def test_the_first_company_on_the_list_has_a_row_when_no_open_row_names_it():
    """In 18 of 4,927 saved searches the right company was first on the list and had no location in the box above it (Dec 27, 2026)."""
    part = page().text.split('<section class="chain-box">')[1].split("</section>")[0]
    assert wording.BRAND_LEADER in part and re.search(r'href="/company/L26000000003\?from=[^"&]+"', part)
    assert "Inactive" not in part and f"{wording.BRAND_LEADER} (Inactive" in words(page(companies=[replace(one, status_code="I") for one in ALL]).text)
    first = page(places=[AT_NORTH, replace(AT_SOUTH, city="JACKSONVILLE", zip5="32223"), NOBODY], companies=[NORTH, SOUTH], zip_code="", city="Jacksonville").text
    assert wording.BRAND_NOTE in first and wording.BRAND_LEADER not in first


def test_a_company_the_search_did_not_read_costs_the_box():
    assert box(companies=(OTHER,), places=[AT_NORTH, AT_SOUTH]) is None


def page(places=(AT_NORTH, AT_SOUTH, NOBODY, FAR), companies=ALL, **fields):
    return page_for(list(places), list(companies), MIDDLES, business_name="Fernix", **{"zip_code": "32259", **fields})


def report_links(client, html):
    """The report of each row's own company, through the page of its location (decision d70)."""
    pages = [client.get(link.replace("&amp;", "&")).text for link in re.findall(r'href="(/location\?from=[^"]*at=b\d+)"', html)]
    return [link for page in pages for link in re.findall(r'href="(/company/\w+\?from=[^"]*at=b\d+)"', page)]


def test_a_page_with_the_box_does_not_say_that_no_active_company_has_the_name(monkeypatch):
    monkeypatch.setattr(web, "only_closed_companies_have", lambda *asked: True)
    assert "No active company has" not in page().text
    monkeypatch.setattr(web, "brand_box", lambda *given: None)
    assert "No active company has" in page().text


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
    links = [(link, link.split("/")[2].split("?")[0]) for link in report_links(client, html)]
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
    monkeypatch.setattr(web, "brand_box_for_page", lambda *given: 1 / 0)
    broken = page()
    assert broken.status_code == 200 and wording.BRAND_NOTE not in broken.text


def test_a_store_number_that_was_typed_leaves_the_question_to_the_list():
    numbered = [AT_NORTH, replace(AT_SOUTH, place_name="FERNIX #1")]
    assert box(places=numbered) and box("Fernix #1", places=numbered) is None


def test_a_company_with_most_of_the_locations_needs_no_box_when_the_list_begins_with_it():
    shops = [AT_NORTH, SECOND, AT_SOUTH]
    assert box(places=shops, first=NORTH) is None and box(places=shops, first=SOUTH)
    assert box(places=[AT_NORTH, SECOND, NOBODY, replace(NOBODY, place_id="9", street="90 INVENTED AVE"), replace(NOBODY, place_id="10", street="91 INVENTED AVE")], first=NORTH) is None   # no other company is named


def test_a_location_whose_company_a_record_by_another_name_gives_is_left_out():
    assert "3" not in ids(box(places=[AT_NORTH, AT_SOUTH, NOBODY, replace(NOBODY, place_id="11", document_number="L26000000001", place_name="FERNIX NORTH LLC", name_key="FERNIX NORTH")]))
    sushi = replace(NOBODY, place_id="12", document_number="L26000000001", place_name="SUSHI", name_key="SUSHI")
    assert "3" not in ids(box(places=[AT_NORTH, AT_SOUTH, NOBODY, sushi]))


def reports(places, companies, **note):
    """The text of the report behind each row of the box."""
    from test_web import client_for, make
    note = {"business_name": "Fernix", "city": "", "street": "", "zip_code": "", "is_specific": True} | note
    client = client_for(make(extract=lambda typed: dict(note), companies=companies, places=FakePlaces(places, companies, MIDDLES))[0])
    links = report_links(client, client.post("/search", data={"note": "a note"}).text)
    return [words(client.get(link.replace("&amp;", "&")).text) for link in links]


def test_a_row_and_its_report_agree_that_the_place_matches():
    """/matching: a location matches in the typed ZIP code, within 25 miles of it, or in the typed city. So with a city alone, one in the next town has no row."""
    away = [replace(one, principal_city="TAMPA", principal_zip="33602") for one in ALL]
    here = [AT_NORTH, replace(AT_SOUTH, city="JACKSONVILLE", zip5="32223")]
    next_town = [replace(shop, city="ORANGE PARK", latitude=30.17, longitude=-81.70) for shop in here]
    assert reports(next_town, away, city="Jacksonville") == []
    for said in (*(in_city := reports(here, away, city="Jacksonville")), *(by_zip := reports(next_town, away, zip_code="32223"))):
        assert "name and place match" in said and "nothing Datum compared" not in said
    assert len(in_city) == len(by_zip) == 2


@pytest.mark.parametrize("registered, pills", [(("FERNIX #202", "FERNIX #303"), 0), (("FERNIX 1 INVENTED", "FERNIX #303"), 0), (("FERNIX", "FERNIX"), 4)])
def test_no_report_puts_the_number_of_one_store_above_another(registered, pills):
    """Each company registered the name of its first store. So a report opened from the box has a trade name only when it is the brand itself (decision d56)."""
    from test_web import TradeNameRow, client_for, make
    owners = [replace(NORTH, entity_name="SUNNY FOODS LLC"), replace(SOUTH, entity_name="MOON EATS LLC")]
    typed_zip, next_zip = AT_SOUTH, AT_NORTH
    shops = [replace(where, place_id=str(number), place_name=f"FERNIX #{number}", document_number=owner.document_number, street=f"{at} INVENTED AVE")
             for at, (where, number, owner) in enumerate(((typed_zip, 202, owners[0]), (next_zip, 101, owners[0]), (typed_zip, 303, owners[1]), (next_zip, 404, owners[1])), start=1)]
    names = [(owner, trade_name(name, owner, number)) for owner, name, number in zip(owners, registered, ("X26000900001", "X26000900002"))]
    rows = {owner.document_number: [TradeNameRow(name.registration_number, name.trade_name, name.source_url, name.fetched_at, False, name.expiration_date)] for owner, name in names}
    note = {"business_name": "Fernix", "city": "", "street": "", "zip_code": "32259", "is_specific": True}
    client = client_for(make(extract=lambda typed: dict(note), companies=owners, trade_names=names, report_trade_names={"trade_names": rows}, places=FakePlaces(shops, owners, MIDDLES))[0])
    links = report_links(client, client.post("/search", data={"note": "a note"}).text)
    said = [words(client.get(link.replace("&amp;", "&")).text) for link in links]
    assert len(said) == 4
    assert sum("Trades as" in text for text in said) == pills


def test_markup_in_a_record_is_escaped_in_every_part_of_a_row():
    odd = [replace(AT_NORTH, city="<B>TOWN", street="10 <I>INVENTED AVE", place_name="FERNIX #1<U>", name_key="FERNIX"), AT_SOUTH, SECOND]
    part = page(places=odd, companies=[replace(NORTH, entity_name="NORTH <S>LLC"), SOUTH, OTHER]).text.split('<section class="chain-box">')[1].split("</section>")[0]
    assert part.count("&lt;") >= 4 and not re.search(r"<(b|i|u|s)>", part, re.IGNORECASE)


def test_an_inactive_company_says_so_and_near_locations_silence_the_line_about_the_zip_code():
    far = [company(f"L2600000009{at}", f"FERNIX {word} LLC", city="MIAMI", zip_code="33101") for at, word in enumerate(("RED", "BLUE", "TEAL", "GOLD", "GRAY"))]
    text = words(page(places=[AT_NORTH, replace(AT_SOUTH, zip5="32223")], companies=[replace(NORTH, status_code="I"), replace(SOUTH, status_code="I"), *far]).text)
    assert "FERNIX NORTH LLC ( Inactive" in text.replace("(Inactive", "( Inactive") and "No address on this page" not in text


def test_there_is_no_box_when_some_locations_were_not_read_or_distance_runs_from_the_city_instead_of_the_typed_zip_code():
    found = found_for("Fernix", list(ALL), [AT_NORTH, AT_SOUTH], city="Jacksonville", zip_code="32259")
    first = found.pool[0]
    assert found.all_named and brand_box(found, "Fernix", "32259", "", first, False)
    assert brand_box(replace(found, all_named=False), "Fernix", "32259", "", first, False) is None
    assert brand_box(replace(found, measured_from="JACKSONVILLE"), "Fernix", "32259", "", first, False) is None
