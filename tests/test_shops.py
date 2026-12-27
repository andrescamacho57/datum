"""test_shops.py: the page that asks which shop of a brand is meant (decision d67).

A contractor types a pizza brand and a ZIP code. Five companies run its shops, and the list of
companies put an office in Middleburg beside a shop in Mandarin. Now the page lists the shops,
each with its company, and the companies without one stand below. Every company, shop and record here is invented.
"""

import re
from dataclasses import replace
from datetime import date

import pytest

import report_fixtures as fx
from datum import wording
from datum.places import FakePlaces
from datum.search import TradeName, name_key
from test_web import client_for, make
from test_web_sites import words

ZIP = "33426"
MIDDLES = {"33426": (26.53, -80.08), "33462": (26.58, -80.07), "33483": (26.46, -80.07), "33401": (26.71, -80.05), "33101": (25.77, -80.20), "BOYNTON BEACH": (26.53, -80.08)}
TOWNS = {"33426": "BOYNTON BEACH", "33462": "LANTANA", "33483": "DELRAY BEACH", "33401": "WEST PALM BEACH", "33101": "MIAMI"}
BASE = next(company for company in fx.load_companies() if company.document_number == fx.LIEN_COMPANY)


def company(number, name, street="1 OFFICE WAY", zip5="33462", status="A", since=date(2015, 3, 2)):
    return replace(BASE, document_number=f"T2600000{number}", entity_name=name, name_key=name_key(name), principal_address_1=street, principal_city=TOWNS[zip5], principal_zip=zip5,
                   status_code=status, file_date=since)


def shop(number, name, street, zip5, owner=None):
    """An account of the tax roll, which has no position of its own."""
    return replace(fx.a_location(f"tax-{number}", name, owner and owner.document_number, street, zip5=zip5, city=TOWNS[zip5]), latitude=None, longitude=None)


def account(place, code="722511"):
    return fx.a_tax_record(place.place_name, code, place.document_number, place.street, place.city, place.place_id)


NORTH, SOUTH, WEST = company(701, "ZENTRIQ PIZZA NORTH LLC"), company(702, "ZENTRIQ PIZZA SOUTH LLC"), company(703, "ZENTRIQ PIZZA WEST LLC", "77 QUIET CT", since=date(2025, 12, 2))
IN_LANTANA = shop(1, "ZENTRIQ PIZZA NORTH LLC", "20 MAIN ST", "33462", NORTH)
IN_DELRAY = shop(2, "ZENTRIQ PIZZA", "30 OCEAN AVE", "33483", SOUTH)
UNSETTLED = shop(3, "ZENTRIQ PIZZA #0042", "40 PALM RD", "33401")
SHOPS = [IN_LANTANA, IN_DELRAY, UNSETTLED]


def search(places=SHOPS, companies=(NORTH, SOUTH, WEST), tax_records=None, middles=MIDDLES, codes="722511", trade_names=None, **fields):
    """The page a note gets, and the browser that can open what it links to."""
    note = {"business_name": "Zentriq Pizza", "city": "", "street": "", "zip_code": ZIP, "is_specific": True, **fields}
    records = [account(place, codes) for place in places if place.source == "tax_roll"] if tax_records is None else tax_records
    app, _ = make(extract=lambda typed: dict(note), companies=list(companies), trade_names=trade_names, places=FakePlaces(list(places), list(companies), middles, records))
    browser = client_for(app)
    return browser, browser.post("/search", data={"note": "a note"}).text


def rows(html):
    """The words of each row, in order: the shops in view, those in the fold, and then the companies."""
    return [words(row).replace(" ,", ",") for row in re.findall(r'<li>(.*?)</li>', html, flags=re.DOTALL) if 'class="row"' in row]


def is_shop_page(html):
    return "Which Zentriq Pizza do you mean?" in words(html)


def test_the_page_asks_which_shop_and_names_the_company_behind_each_one():
    _, page = search()
    text = words(page)
    assert is_shop_page(page) and "Pick your shop to see the company behind it. Shops near 33426 Closest ZIP codes first, in a straight line." in text
    assert rows(page) == [
        "20 Main St Lantana 33462 · Pizza restaurant Company: ZENTRIQ PIZZA NORTH LLC",
        "30 Ocean Ave Delray Beach 33483 · Pizza restaurant Company: ZENTRIQ PIZZA SOUTH LLC",
        "40 Palm Rd West Palm Beach 33401 · Pizza restaurant Listed as ZENTRIQ PIZZA #0042 " + wording.shop_words(wording.SHOP_NO_COMPANY, True) + " " + wording.SHOP_SEARCH_LEGAL_NAME,
        "ZENTRIQ PIZZA WEST LLC 77 Quiet Ct, Lantana 33462 On record with the state since 2025",
    ]
    assert "Other companies with this name The address here is the one the company gave the state." in text
    assert wording.shop_words(wording.SHOPS_NOTE, True) in text


def test_a_tap_opens_the_company_s_report_with_that_shop_first():
    browser, page = search()
    links = [link.replace("&amp;", "&") for link in re.findall(r'<a class="row" href="([^"]+)"', page)]
    assert [re.search("company/([A-Z0-9]+)", link).group(1) for link in links] == [NORTH.document_number, SOUTH.document_number, WEST.document_number]
    for link, street in zip(links, ("20 Main St", "30 Ocean Ave"), strict=False):
        report = browser.get(link)
        assert report.status_code == 200 and re.search(rf'<p class="where-label">In or near ZIP code {ZIP}</p>.{{0,2500}}{street}', report.text, flags=re.DOTALL)
    assert browser.get(links[2]).status_code == 200


def test_every_record_behind_a_row_is_in_the_fold_of_sources_with_its_day():
    _, page = search()
    fold = words(page.split("Sources for these shops and companies")[1].split(wording.FOLD_HOW_MATCHED)[0])
    for place in SHOPS:
        assert place.citation in fold
    for number in (NORTH, SOUTH, WEST):
        assert number.document_number in fold
    assert fold.count("Fetched") == 6


def test_a_company_that_uses_the_name_at_the_shop_s_address_stands_in_its_row():
    neighbor = company(704, "ZENTRIQ PIZZA LANTANA LLC", "20 MAIN STREET", "33462")
    _, page = search(companies=(NORTH, SOUTH, WEST, neighbor))
    assert "Two companies here: ZENTRIQ PIZZA NORTH LLC, ZENTRIQ PIZZA LANTANA LLC " + wording.SHOP_PICK_COMPANY in rows(page)[0]
    assert f"/company/{neighbor.document_number}?from=" in page and not re.search(rf"/company/{neighbor.document_number}\?from=[^\"]*at=", page)   # no record of the shop is its own
    at_the_unsettled = company(705, "ZENTRIQ PIZZA PALM LLC", "40 PALM RD", "33401")
    _, page = search(companies=(NORTH, SOUTH, WEST, at_the_unsettled))
    assert rows(page)[2].endswith("Company at this address: ZENTRIQ PIZZA PALM LLC")


def test_a_closed_company_at_a_listed_shop_s_address_stands_in_its_row_with_its_mark():
    closed = company(704, "ZENTRIQ PIZZA LANTANA LLC", "20 MAIN STREET", "33462", status="I")
    _, page = search(companies=(NORTH, SOUTH, WEST, closed))
    assert "Two companies here: ZENTRIQ PIZZA NORTH LLC, ZENTRIQ PIZZA LANTANA LLC (Inactive with the state)" in rows(page)[0]
    assert [row for row in rows(page) if "LANTANA LLC" in row] == rows(page)[:1]   # and not below as well, as one with no shop on record
    elsewhere = replace(closed, principal_address_1="9 GONE ST")
    _, page = search(companies=(NORTH, SOUTH, WEST, elsewhere))
    assert "LANTANA LLC" not in rows(page)[0] and "Inactive with the state" in rows(page)[-1]   # without a listed shop at its address it stands below, last


def test_a_shop_listed_under_another_name_is_found_at_the_address_of_a_company_that_uses_the_brand():
    fleming, owner = company(706, "ZENTRIQ PIZZA FLEMING LLC", "50 HARBOR RD", "33462"), company(707, "Z HARBOR LLC", "50 HARBOR RD", "33462")
    other_name = shop(6, "Z HARBOR LLC", "50 HARBOR RD", "33462", owner)
    everybody = (NORTH, SOUTH, WEST, fleming, owner)
    browser, page = search([*SHOPS, other_name], everybody)
    assert any(row.startswith("50 Harbor Rd Lantana 33462 · Restaurant Two companies here: Z HARBOR LLC, ZENTRIQ PIZZA FLEMING LLC") for row in rows(page))
    # Its name is not like the typed one, so nothing says that it is. Its report opens without a label.
    assert "Z HARBOR LLC It has a location on record at the address that ZENTRIQ PIZZA FLEMING LLC gave the state." in words(page)
    report = browser.get(re.search(rf'href="(/company/{owner.document_number}[^"]*)"', page).group(1).replace("&amp;", "&"))
    assert report.status_code == 200 and "imilar" not in words(report.text) and "50 Harbor Rd" in report.text
    # An accountant at that address is no pizza shop, and with two restaurants there nobody can say which is meant.
    records = [account(place) for place in SHOPS] + [account(other_name, "541211")]
    assert "50 Harbor Rd" not in "".join(row for row in rows(search([*SHOPS, other_name], everybody, records)[1]) if "FLEMING" not in row)
    twin = company(713, "ZENTRIQ PIZZA HARBOR LLC", "50 HARBOR RD", "33462")
    at_harbor = [row for row in rows(search([*SHOPS, other_name], (*everybody, twin))[1]) if row.startswith("50 Harbor")]
    assert len(at_harbor) == 1 and "3 companies here" in at_harbor[0]                # one row for the address, whoever leads to it
    second = shop(7, "HARBOR NOODLES", "50 HARBOR RD", "33462")
    assert "Two companies here" not in words(search([*SHOPS, other_name, second], everybody)[1])


@pytest.mark.parametrize("fields", [{"zip_code": ""}, {"street": "20 Main St"}, {"business_name": "Zentriq Pizza #0042"}, {"zip_code": "33999"}, {"zip_code": "33999", "city": "Boynton Beach"}, {"is_specific": False}])
def test_the_list_of_companies_stays_when_no_place_was_typed_or_when_the_note_says_more_than_the_brand(fields):
    assert not is_shop_page(search(**fields)[1])


HOME = replace(WEST, principal_zip=ZIP, principal_city="BOYNTON BEACH")             # the one company with the name and the typed ZIP code


def test_an_office_in_the_typed_zip_code_does_not_hide_the_shops_around_it():
    _, page = search(companies=(NORTH, SOUTH, HOME))
    assert is_shop_page(page) and len(rows(page)) == 4 and rows(page)[3].startswith("ZENTRIQ PIZZA WEST LLC")
    lane = replace(company(709, "LUCKY OAK INC", "1 OAK LN"), principal_zip=ZIP, principal_city="BOYNTON BEACH")
    trade = TradeName(lane.document_number, "ZENTRIQ PIZZA BARTRAM", "X26000900001", "active", date(2020, 1, 1), date(2031, 12, 31), "https://dos.fl.gov/sunbiz/search/", BASE.fetched_at, False)
    _, page = search(companies=(NORTH, SOUTH, lane), trade_names=[(lane, trade)])
    assert is_shop_page(page) and rows(page)[3].startswith("LUCKY OAK INC")


@pytest.mark.parametrize(("places", "home", "codes"), [
    (SHOPS, HOME, "238160"),                                                        # a roofer works from an office, so the office may well be the client's
    (SHOPS, replace(HOME, entity_name="ZENTRIQ PIZZA LLC", name_key="ZENTRIQ PIZZA LLC"), "722511"),   # the typed name is its whole name
    ([*SHOPS, shop(13, "ZENTRIQ PIZZA", "13 HOME RD", ZIP, HOME)], HOME, "722511"),   # it has a shop there
])
def test_one_clear_match_keeps_its_page(places, home, codes):
    _, page = search(places, (NORTH, SOUTH, home), codes=codes)
    assert not is_shop_page(page) and wording.ONE_COMPANY_HEADING in words(page)


LANE = replace(company(709, "LUCKY OAK INC", "1 OAK LN"), principal_zip=ZIP, principal_city="BOYNTON BEACH")
LANES_NAME = TradeName(LANE.document_number, "ZENTRIQ PIZZA BARTRAM", "X26000900001", "active", date(2020, 1, 1), date(2031, 12, 31), "https://dos.fl.gov/sunbiz/search/", BASE.fetched_at, False)


@pytest.mark.parametrize(("zip5", "code", "keeps"), [(ZIP, "722511", True), ("33462", "722511", True), (ZIP, "561110", False), ("33101", "722511", False)])
def test_a_company_with_a_restaurant_near_under_its_own_name_keeps_its_page(zip5, code, keeps):
    own = shop(37, "LUCKY OAK INC", "200 REAL SHOP RD", zip5, LANE)               # the county has the account under the legal name. An office there, or a restaurant in Miami, is no shop near
    _, page = search([*SHOPS, own], (NORTH, SOUTH, LANE), [*map(account, SHOPS), account(own, code)], trade_names=[(LANE, LANES_NAME)])
    assert is_shop_page(page) is not keeps and (wording.ONE_COMPANY_HEADING in words(page)) is keeps


def test_the_restaurant_in_another_unit_of_the_tower_is_no_shop_of_the_brand():
    def fleming(first, second=None):
        return replace(company(706, "ZENTRIQ PIZZA FLEMING LLC", first, "33462"), principal_address_2=second)
    noodles = replace(shop(38, "HARBOR NOODLES", "50 HARBOR RD", "33462"), unit="120")
    for tower in (fleming("50 HARBOR RD STE 2500"), fleming("50 HARBOR RD", "STE 2500")):
        assert "50 Harbor Rd Unit 120" not in words(search([*SHOPS, noodles], (NORTH, SOUTH, WEST, tower))[1])
    for same in (fleming("50 HARBOR RD STE 120"), fleming("50 HARBOR RD", "STE 120"), fleming("50 HARBOR RD")):
        assert "50 Harbor Rd Unit 120" in words(search([*SHOPS, noodles], (NORTH, SOUTH, WEST, same))[1])


def test_an_office_in_another_suite_is_not_the_company_of_the_shop():
    unit = replace(UNSETTLED, unit="120")                                             # 40 Palm Rd, and nobody was settled for it
    def page(first, second=None):
        return search([IN_LANTANA, IN_DELRAY, unit], (NORTH, SOUTH, replace(company(706, "ZENTRIQ PIZZA HOLDINGS LLC", first, "33401"), principal_address_2=second)))[1]
    for office in (("40 PALM RD STE 900",), ("40 PALM RD", "STE 900")):
        shops, below = words(page(*office)).split("Other companies with this name")
        assert "40 Palm Rd Unit 120" in shops and "HOLDINGS" not in shops and "HOLDINGS" in below
    for same in (("40 PALM RD STE 120",), ("40 PALM RD", "#120"), ("40 PALM RD",)):
        assert "Company at this address: ZENTRIQ PIZZA HOLDINGS LLC" in words(page(*same))


def test_a_shop_under_another_name_is_named_beside_its_companies():
    fleming, owner = company(706, "ZENTRIQ PIZZA FLEMING LLC", "50 HARBOR RD", "33462"), company(707, "HN FOODS LLC", "50 HARBOR RD", "33462")
    page = search([*SHOPS, shop(6, "HARBOR NOODLES", "50 HARBOR RD", "33462", owner)], (NORTH, SOUTH, WEST, fleming, owner))[1]
    assert any("Listed as HARBOR NOODLES. Two companies here: HN FOODS LLC, ZENTRIQ PIZZA FLEMING LLC" in row for row in rows(page))


def test_a_search_by_name_shows_five_streets_of_companies_at_most():
    offices = [company(730 + n, f"ZENTRIQ PIZZA {n} LLC", f"{n} HOME CT") for n in range(1, 13)]
    page = words(search(companies=(NORTH, SOUTH, *offices))[1])
    assert len(set(re.findall("[0-9]+ Home Ct", page))) == 5 and "More companies use this name" in page


def test_a_page_of_shops_that_cannot_be_drawn_leaves_the_list_of_companies(monkeypatch):
    monkeypatch.setattr("datum.wording.town_text", lambda *given: 1 / 0)
    assert not is_shop_page(search()[1]) and "ZENTRIQ PIZZA NORTH LLC" in search()[1]


def test_two_restaurants_at_a_company_s_address_leave_its_shop_open():
    there = [shop(n, name, "77 QUIET CT", "33462") for n, name in ((39, "HARBOR NOODLES"), (40, "OAK GRILL"))]
    assert "77 Quiet Ct Lantana 33462 · " not in words(search([*SHOPS, *there])[1])
    # With one, the row says under which name the record is.
    assert "77 Quiet Ct Lantana 33462 · Restaurant Listed as HARBOR NOODLES. Company at this address: ZENTRIQ PIZZA WEST LLC" in rows(search([*SHOPS, there[0]])[1])


THE_BRAND = company(790, "ZENTRIQ PIZZA LLC", "9 OFFICE WAY")                      # its name is the typed one, so every list puts it first


def test_the_company_that_the_list_of_companies_puts_first_has_the_first_row():
    hers = shop(90, "ZENTRIQ PIZZA", "5 TOP RD", "33401", THE_BRAND)
    _, page = search([*SHOPS, hers], (NORTH, SOUTH, WEST, THE_BRAND))
    assert [row.split(" · ")[0] for row in rows(page)[:4]] == ["5 Top Rd West Palm Beach 33401", "20 Main St Lantana 33462", "30 Ocean Ave Delray Beach 33483", "40 Palm Rd West Palm Beach 33401"]
    assert wording.shop_words(wording.SHOPS_ORDER_BEST_FIRST, are_shops=True) in words(page) and wording.SHOPS_ORDER not in words(page)
    # Without a shop near, it would stand below shops that name nobody. The list of companies has it on top.
    nobodys = [UNSETTLED, shop(91, "ZENTRIQ PIZZA", "91 MAIN ST", "33462")]
    for places in (nobodys, [*nobodys, shop(90, "ZENTRIQ PIZZA", "5 TOP RD", "33101", THE_BRAND)]):
        _, page = search(places, (NORTH, WEST, THE_BRAND))
        assert not is_shop_page(page) and "ZENTRIQ PIZZA LLC" in page


def test_the_first_company_is_named_first_in_its_row():
    office = replace(THE_BRAND, principal_address_1="20 MAIN ST")                     # the county settled this shop for another company, and the first one gave the state its address
    assert "Two companies here: ZENTRIQ PIZZA LLC, ZENTRIQ PIZZA NORTH LLC" in rows(search([*SHOPS, shop(90, "ZENTRIQ PIZZA", "5 TOP RD", "33401", office)], (NORTH, SOUTH, office))[1])[0]


def test_without_the_list_of_shops_the_page_is_the_one_it_always_was(monkeypatch):
    lane, owner = replace(LANE, principal_zip="33462", principal_city="LANTANA"), company(711, "Z BAY LLC", "60 BAY RD", "33101")
    places = [UNSETTLED, shop(91, "ZENTRIQ PIZZA", "91 MAIN ST", "33462"), shop(92, "ZENTRIQ PIZZA", "92 MAIN ST", "33101", owner), shop(37, "LUCKY OAK INC", "200 REAL SHOP RD", "33462", lane),
              *(shop(200 + at, "ZENTRIQ PIZZA", f"{at} OAK ST", "33401") for at in range(8))]          # with that many shops near, the one in Miami is on no page of shops, and its company is on the list

    def page():
        return re.sub("(from=|results/)[A-Za-z0-9_-]+", "", search(places, (NORTH, WEST, lane, owner), trade_names=[(lane, LANES_NAME)])[1])
    for broken in ("best_first", "shops_for_page"):                                 # the gate says no, or the page of shops can't be made
        monkeypatch.setattr(f"datum.web.app.{broken}", {"best_first": lambda *given: None}.get(broken, lambda *given: 1 / 0))
        with_shops = page()
        monkeypatch.setattr("datum.web.app.shop_list", lambda *given: None)
        assert not is_shop_page(with_shops) and with_shops == page()
        monkeypatch.undo()


def test_a_company_whose_name_and_place_fit_is_not_pushed_below_the_shops():
    offices = [replace(company(n, f"ZENTRIQ PIZZA {name} LLC", f"{n} OFFICE WAY"), principal_zip=ZIP, principal_city="BOYNTON BEACH") for n, name in ((791, "EAST"), (792, "COAST"))]
    assert not is_shop_page(search(companies=(NORTH, SOUTH, *offices))[1])           # both offices are in the typed ZIP code, and neither stands alone
    its_shop = [shop(n, "ZENTRIQ PIZZA", f"{n} HOME RD", ZIP, office) for n, office in zip((93, 94), offices, strict=True)]
    assert not is_shop_page(search([*SHOPS, its_shop[0]], (NORTH, SOUTH, *offices))[1]) and is_shop_page(search([*SHOPS, *its_shop], (NORTH, SOUTH, *offices))[1])


def test_the_page_never_says_that_a_company_has_no_shop_on_record():
    """Whether one of the records is its shop is often not settled: its row can be cut, its name can be on an unlinked record, or two restaurants can be at its address."""
    many, palm = [shop(100 + n, "ZENTRIQ PIZZA", f"{n} LONG RD", "33462", None if n > 1 else THE_BRAND) for n in range(1, 31)], company(705, "ZENTRIQ PIZZA PALM LLC", "40 PALM RD", "33401")
    for places, companies in ((SHOPS, (NORTH, SOUTH, WEST)), ([*many, UNSETTLED], (THE_BRAND, palm)), ([*SHOPS, shop(34, "ZENTRIQ PIZZA WEST LLC", "99 ELM ST", "33462")], (NORTH, SOUTH, WEST))):
        text = words(search(places, companies)[1])
        assert "Other companies with this name The address here is the one the company gave the state." in text and "no shop on record" not in text.lower()


def test_one_clear_match_keeps_its_page_when_its_own_row_would_be_cut():
    many = [shop(100 + n, "ZENTRIQ PIZZA", f"{n} LONG RD", "33462") for n in range(1, 36)]
    home = replace(company(705, "ZENTRIQ PIZZA PALM LLC", "40 PALM RD", "33401"), principal_city="BOYNTON BEACH")
    own = replace(shop(3, "ZENTRIQ PIZZA #0042", "40 PALM RD", "33401"), city="BOYNTON BEACH")
    _, page = search([*many, own], (NORTH, SOUTH, home), zip_code="", city="Boynton Beach")
    assert not is_shop_page(page) and wording.ONE_COMPANY_HEADING in words(page)


def test_a_company_whose_row_is_cut_stands_below():
    owners = [company(730 + n, f"ZENTRIQ PIZZA {n} LLC", f"{n} LONG RD") for n in range(1, 36)]
    many = [shop(100 + n, "ZENTRIQ PIZZA", f"{n} LONG RD", ZIP if n < 6 else "33462", owner) for n, owner in enumerate(owners, start=1)]
    _, page = search([*many[:33], IN_DELRAY], (*owners[:33], SOUTH))
    in_view = words(page.split("Sources for these")[0])
    assert "29 more shops nearby" in in_view and "4 more not listed here" in in_view
    assert "30 Ocean Ave" not in in_view and "ZENTRIQ PIZZA SOUTH LLC" in in_view.split("Other companies with this name")[1]
    assert not is_shop_page(search([*many[5:], shop(90, "ZENTRIQ PIZZA", "5 TOP RD", "33401", THE_BRAND)], (THE_BRAND, *owners[5:]))[1])   # the first one is never cut


def test_unlike_businesses_whose_names_begin_alike_are_no_brand():
    unlike = [shop(n, f"ZENTRIQ PIZZA {name}", f"{n} MAIN ST", "33462", NORTH if n == 14 else None) for n, name in ((14, "SUPPLY INC"), (15, "INSURANCE LLC"), (16, "MUSIC SCHOOL"))]
    assert not is_shop_page(search(unlike, tax_records=[account(place, code) for place, code in zip(unlike, ("423440", "524210", "611610"), strict=True)])[1])
    assert is_shop_page(search(unlike, tax_records=[account(place, code) for place, code in zip(unlike, ("722511", "722513", "611610"), strict=True)])[1])   # two of three are places to eat
    for told in (0, 1):                      # a kind that is not known, or known of one in three, does not make them alike
        assert not is_shop_page(search(unlike, tax_records=[account(place) for place in unlike[:told]])[1])
    # Two shops by the brand's own name, and the county filed one under another kind.
    assert is_shop_page(search([IN_DELRAY, UNSETTLED], tax_records=[account(IN_DELRAY), account(UNSETTLED, "484210")])[1])


@pytest.mark.parametrize("place", [{}, {"zip_code": "", "city": "Boynton Beach"}])
@pytest.mark.parametrize("on_record", [{}, {"zip5": None, "zip_from": None}, {"zip5": None, "zip_from": None, "near_zip5": "33101"}, {"zip_from": "same_parcel"}])
def test_a_shop_too_far_away_is_never_called_near(on_record, place):
    miami, owner = company(710, "ZENTRIQ PIZZA MIAMI LLC", "60 BAY RD", "33101"), company(711, "Z BAY LLC", "60 BAY RD", "33101")
    far = replace(shop(17, "Z BAY LLC", "60 BAY RD", "33101", owner), **on_record)
    near = [shop(n, "ZENTRIQ PIZZA", f"{n} HOME RD", ZIP) for n in (31, 32)]
    _, page = search([*near, *SHOPS, far], (NORTH, SOUTH, WEST, miami, owner), **place)
    assert is_shop_page(page) and "Z BAY LLC" not in page and any(row.startswith("ZENTRIQ PIZZA MIAMI LLC 60 Bay Rd, Miami 33101") for row in rows(page))


def test_a_company_with_a_shop_stands_in_the_row_of_its_own_address_too():
    north = replace(NORTH, principal_address_1="40 PALM RD", principal_zip="33401", principal_city="WEST PALM BEACH")
    _, page = search(companies=(north, SOUTH, WEST))
    assert "Company: ZENTRIQ PIZZA NORTH LLC" in rows(page)[0] and rows(page)[2].endswith("Company at this address: ZENTRIQ PIZZA NORTH LLC")


def test_the_office_of_a_company_with_a_shop_is_not_searched_for_another():
    north, neighbor = replace(NORTH, principal_address_1="5 ELM ST"), shop(33, "HARBOR NOODLES", "5 ELM ST", "33462")
    assert "5 Elm St" not in search([*SHOPS, neighbor], (north, SOUTH, WEST))[1]


def test_a_city_search_does_not_claim_the_order_of_a_shop_without_a_zip_code():
    near = [shop(n, "ZENTRIQ PIZZA", f"{n} HOME RD", ZIP) for n in (31, 32)]
    lost = replace(shop(35, "ZENTRIQ PIZZA", "35 HOME RD", ZIP), zip5=None, zip_from=None)
    text = words(search([*near, IN_LANTANA, lost], zip_code="", city="Boynton Beach")[1])
    assert "35 Home Rd" in text and wording.SHOPS_ORDER not in text


def test_a_shop_without_a_zip_code_is_placed_by_the_one_its_company_gave_the_state():
    palm = company(712, "ZENTRIQ PIZZA PALM VALLEY LLC", "70 CANAL BLVD", "33483")
    unplaced = replace(shop(18, "ZENTRIQ PIZZA", "70 CANAL BLVD", "33483", palm), city="DELRAY", zip5=None, zip_from=None, near_zip5=None)
    everybody = (NORTH, SOUTH, WEST, palm)
    _, page = search([*SHOPS, unplaced], everybody)
    assert [row.split(" Company")[0] for row in rows(page)][1:3] == ["30 Ocean Ave Delray Beach 33483 · Pizza restaurant", "70 Canal Blvd Delray · Pizza restaurant"]
    assert wording.SHOPS_ORDER in words(page) and page.count("70 Canal Blvd</span>") == 2      # one row, and one line of the sources
    elsewhere = replace(palm, principal_address_1="1 OFFICE WAY")                    # an office says nothing about where the shop is
    text = words(search([*SHOPS, unplaced], (NORTH, SOUTH, WEST, elsewhere))[1])
    assert "1 other shop with this name 70 Canal Blvd" in text and "farther away" not in text      # nobody knows how far it is


def test_the_brand_itself_stands_before_a_longer_name_in_the_same_zip_code():
    copies = shop(19, "ZENTRIQ PIZZA BOXES INC", "1 ABLE ST", "33462")
    plain = shop(20, "ZENTRIQ PIZZA #7", "90 ZED ST", "33462")
    assert rows(search([copies, plain, *SHOPS[1:]])[1])[1].startswith("90 Zed St Lantana")       # below the one shop that names the first company


def test_a_chain_that_one_company_runs_keeps_its_card():
    several = [shop(n, "ZENTRIQ PIZZA", f"{n} CHAIN RD", "33462", NORTH) for n in range(11, 15)]
    assert not is_shop_page(search([*several, IN_DELRAY, UNSETTLED])[1])          # four of six
    assert is_shop_page(search([*several[:2], IN_DELRAY, UNSETTLED])[1])          # two of four
    assert is_shop_page(search([*several[:2], IN_DELRAY])[1])                        # two of three is no chain yet
    assert not is_shop_page(search(several[:2])[1])                                  # but both of two are one company's
    assert not is_shop_page(search([IN_LANTANA])[1])                                 # one address is no question


def test_a_name_that_only_holds_the_words_is_no_shop_of_the_brand():
    bright = shop(8, "BRIGHT ZENTRIQ PIZZA", "80 OAK RD", "33462")
    _, page = search([*SHOPS, bright])
    assert is_shop_page(page) and "BRIGHT" not in page
    assert not is_shop_page(search([IN_LANTANA, bright])[1])


def test_five_shops_stand_in_view_and_one_fold_counts_the_rest():
    many = [shop(n, "ZENTRIQ PIZZA", f"{n} LONG RD", "33401") for n in range(21, 30)]
    _, page = search([*SHOPS, *many])
    in_view, fold = page.split("7 more shops nearby")
    assert len(rows(in_view)) == 5 and rows(fold)[7].startswith("ZENTRIQ PIZZA WEST LLC")
    _, page = search([*SHOPS, shop(9, "ZENTRIQ PIZZA", "9 BAY DR", "33101", NORTH)])
    assert "1 shop farther away 9 Bay Dr Miami 33101" in words(page)                # nothing near is left to list, so the few others are


def test_the_order_is_by_zip_code_and_is_not_claimed_when_a_row_can_not_be_placed():
    typed = shop(10, "ZENTRIQ PIZZA", "10 HOME RD", ZIP)
    assert rows(search([*SHOPS, typed])[1])[1].startswith("10 Home Rd Boynton Beach 33426")   # behind the first company's shop and before a shop as far as that one
    lost = replace(shop(12, "ZENTRIQ PIZZA", "12 LOST RD", "33462"), zip5=None, zip_from=None, near_zip5="33462")
    _, page = search([*SHOPS, lost])
    assert "12 Lost Rd Lantana" in words(page) and wording.SHOPS_ORDER not in words(page)


def test_a_city_works_like_a_zip_code():
    next_town = [shop(n, "ZENTRIQ PIZZA", f"{n} LONG RD", "33462") for n in range(51, 62)]
    for in_town in (1, 2, 6):                 # the next town is 3.5 miles away, and Miami more than 25
        places = [*(shop(n, "ZENTRIQ PIZZA", f"{n} HOME RD", ZIP) for n in range(31, 31 + in_town)), IN_LANTANA, *next_town, shop(62, "ZENTRIQ PIZZA", "62 BAY RD", "33101")]
        by_city, by_zip = (rows(search(places, **typed)[1]) for typed in ({"zip_code": "", "city": "Boynton Beach"}, {}))
        assert len([row for row in by_city if "Long Rd" in row]) == 11 and by_city == by_zip and "62 Bay Rd" not in " ".join(by_city)
    here = [shop(n, "ZENTRIQ PIZZA", f"{n} HOME RD", ZIP) for n in (31, 32)]
    text = words(search([*here, IN_LANTANA], zip_code="", city="Boynton Beach")[1])
    assert "Shops in or near Boynton Beach" in text and "31 Home Rd Boynton Beach 33426" in text


def test_a_business_that_is_no_store_and_no_restaurant_has_locations_and_no_shops():
    text = words(search(codes="621210")[1])
    assert "Pick your location to see the company behind it. Locations near 33426" in text and "shop" not in text.lower()


def test_a_company_with_shops_far_away_stands_below():
    chain = company(708, "ZENTRIQ PIZZA USA LLC")
    far = [shop(n, "ZENTRIQ PIZZA", f"{n} FAR RD", "33101", chain) for n in range(41, 53)]
    _, page = search([*SHOPS, *far], (NORTH, SOUTH, WEST, chain))
    text = words(page)
    assert is_shop_page(page) and "Other companies with this name The address here is the one the company gave the state." in text


def test_a_company_known_by_its_trade_name_says_which_name_it_registered():
    lane = company(709, "LUCKY OAK INC", "1 OAK LN", "33462")
    trade = TradeName(lane.document_number, "ZENTRIQ PIZZA BARTRAM", "X26000900001", "active", date(2020, 1, 1), date(2031, 12, 31), "https://dos.fl.gov/sunbiz/search/", BASE.fetched_at, False)
    _, page = search(companies=(NORTH, SOUTH, lane), trade_names=[(lane, trade)])
    assert "Registered the name ZENTRIQ PIZZA BARTRAM" in words(page)


def test_the_page_falls_back_to_the_list_of_companies_when_a_read_fails():
    class Broken(FakePlaces):
        def tax_records_named(self, name_keys):
            raise ConnectionError
    note = {"business_name": "Zentriq Pizza", "city": "", "street": "", "zip_code": ZIP, "is_specific": True}
    everybody = [NORTH, SOUTH, WEST]
    app, _ = make(extract=lambda typed: dict(note), companies=everybody, places=Broken(SHOPS, everybody, MIDDLES, []))
    page = client_for(app).post("/search", data={"note": "a note"}).text
    assert not is_shop_page(page) and "ZENTRIQ PIZZA NORTH LLC" in page
