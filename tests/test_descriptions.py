"""test_descriptions.py: the one sentence on what a company is, and the record behind it.

Every company, brand and record is invented, except where a comment says so. Run from ~/datum:  pytest
"""

import csv
import re
from dataclasses import replace
from datetime import date

import pytest

import report_fixtures as fx
from datum import descriptions, wording
from datum.descriptions import MANY_RECORDS, brand_keys, describe, describe_brand, kind_of, kinds, licensed_trade, name_words, own_records
from datum.places import FakePlaces
from datum.report_builder import LicenseRow, about_company
from test_report_builder import BANNED
from test_web import client_for, make
from test_web_sites import cards, words

BAR, RESTAURANT, DENTIST, ROOFER, LAWYER = "722410", "722511", "621210", "238160", "541110"
RARE = next(code for code, kind in kinds().items() if not kind.stands_alone and code.startswith("4"))   # a code that counties get wrong often enough to need the name's word


def said(entity_name, records, trade_names=(), matched="", licenses=()):
    """The sentence as a page prints it, or None."""
    found = describe(entity_name, trade_names, records, matched, licenses)
    return found and wording.about_text(found.kind.one, found.kind.many, found.trade_name, found.towns, found.places, from_license=found.record is None, name_agrees=found.name_agrees)


# --- The two lists of words ---------------------------------------------------------------------

def test_every_line_of_the_lists_can_be_used():
    with open(descriptions.HERE / "business_kinds.csv", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len({row["code"] for row in rows}) == len(kinds()) > 300
    for row in rows:
        assert re.fullmatch(r"\d{6}", row["code"]) and row["official_title"], row
        assert row["one"].split()[0] in ("a", "an") and (row["one"].split()[0] == "an") == (row["one"].split()[1][0] in "aeiou" and not row["one"].startswith("a used") or row["one"].startswith("an RV")), row
        assert 0 <= int(row["names_that_fit"]) <= int(row["names_checked"]), row
    codes = tuple(kinds())
    for line in name_words():
        assert all(re.fullmatch(r"[A-Z0-9]+( [A-Z0-9]+)*", part) for part in line.words), line      # a sign or a small letter would never be found in a name
        assert all(part.isdigit() for part in (*line.codes, *line.also, *line.only_for)), line
        assert bool(line.one) == bool(line.only_for) and (not line.one or any(code.startswith(line.only_for) for code in codes)), line


def test_no_words_for_a_business_break_rule_w4_or_say_something_a_page_should_not():
    phrases = [phrase for kind in kinds().values() for phrase in (kind.one, kind.many)] + [phrase for line in name_words() for phrase in (line.one, line.many)]
    phrases += [licensed_trade(codes).one for codes, _ in descriptions.LICENSED_TRADES]
    for phrase in phrases:
        assert not BANNED.findall(phrase), phrase
        assert not re.search(r"strip club|adult|escort|gentlemen|abortion|rehab|addiction|bail|gun", phrase, re.IGNORECASE), phrase


# --- When a sentence is given -------------------------------------------------------------------

@pytest.mark.parametrize("name, code, one", [
    ("QUILL FAMILY DENTISTRY LLC", DENTIST, "a dental practice"),               # the name and the code say the same
    ("QUILL HOLDINGS LLC", BAR, "a bar or nightclub"),                          # the name says nothing, and counties rarely get this code wrong
    ("QUILL HOLDINGS LLC", RARE, None),                                         # ... and this one they do
    ("QUILL ROOFING LLC", RESTAURANT, None),                                    # the two disagree
    ("QUILL PIZZA LLC", RESTAURANT, "a pizza restaurant"),                      # the name says it more closely, for a restaurant alone
    ("QUILL DENTAL LLC", "999999", None),                                       # a code without words
    ("QUILL BEHAVIORAL HEALTH LLC", "621111", None),                            # nobody is told what a clinic treats
])
def test_a_code_is_believed_only_when_the_name_agrees_or_counties_rarely_get_it_wrong(name, code, one):
    kind = kind_of((name,), code)
    assert (kind and kind.one) == one


def test_many_records_of_one_business_are_believed_where_one_is_not():
    assert kind_of(("QUILL",), RARE) is None and kind_of(("QUILL",), RARE, many_records=True) == kinds()[RARE]
    assert kind_of(("QUILL ROOFING",), RESTAURANT, many_records=True) is None


def test_the_sentence_says_is_only_when_the_name_says_so_too():
    assert said("QUILL DENTAL LLC", [fx.a_tax_record("QUILL DENTAL LLC", DENTIST, "T1")]) == "This company is a dental practice, according to its county tax record."
    assert said("QUILL HOLDINGS LLC", [fx.a_tax_record("QUILL HOLDINGS LLC", BAR, "T1")]) == "The county tax record lists this company as a bar or nightclub."
    assert said("FERN CORPORATION, INC.", [fx.a_tax_record("ZENTRIQ", BAR)], ["ZENTRIQ"]) == "This company trades as Zentriq. The county tax record lists it as a bar or nightclub."
    assert said("FERN CORPORATION, INC.", [fx.a_tax_record("ZENTRIQ DENTAL", DENTIST)], ["ZENTRIQ DENTAL"]) == "This company trades as Zentriq Dental, a dental practice, according to its county tax record."


def test_several_places_are_told_as_several_and_a_firm_is_one_wherever_it_works():
    stores = [fx.a_tax_record(f"QUILL GRILL #{n}", RESTAURANT, "T1", f"{n} INVENTED WAY", city, f"tax-{n}") for n, city in ((1, "MIAMI"), (2, "TAMPA"))]
    assert said("QUILL GRILL LLC", stores) == "This company runs restaurants in Florida, according to its county tax records."
    assert said("QUILL GRILL LLC", [stores[0], replace(stores[1], city="MIAMI")]) == "This company runs restaurants in Miami, according to its county tax records."
    offices = [replace(store, place_name="QUILL LAW", industry_code=LAWYER) for store in stores]
    assert said("QUILL LAW PA", offices) == "This company is a law firm, according to its county tax records."


def test_records_that_say_different_things_give_no_sentence():
    records = [fx.a_tax_record("QUILL", code, "T1", place_id=f"tax-{n}") for n, code in enumerate((BAR, DENTIST))]
    assert said("QUILL LLC", records) is None
    assert said("QUILL LLC", [*records, replace(records[0], place_id="tax-9")]) is not None                     # two of three
    foods = [fx.a_tax_record(name, RESTAURANT, "T1", f"{n} INVENTED WAY", place_id=f"tax-{n}") for n, name in enumerate(("QUILL PIZZA", "QUILL SUSHI"))]
    assert said("QUILL LLC", foods).startswith("This company runs restaurants")                                  # different foods are restaurants together


def test_the_records_under_the_trade_name_that_was_typed_go_before_the_others():
    records = [fx.a_tax_record("ZENTRIQ", BAR, "T1"), fx.a_tax_record("FERN DENTAL", DENTIST, "T1", place_id="tax-2")]
    assert "bar or nightclub" in said("QUILL LLC", records, ["ZENTRIQ", "FERN DENTAL"], matched="ZENTRIQ")
    assert "dental practice" in said("QUILL LLC", records, ["ZENTRIQ", "FERN DENTAL"], matched="FERN DENTAL")


def test_a_record_without_a_company_counts_only_at_the_companys_own_address_and_under_its_own_name():
    there = fx.a_tax_record("ZENTRIQ", BAR, street="2560 INVENTED ST")
    def own(record, street="2560 INVENTED STREET", trade_names=("ZENTRIQ",)):
        return own_records([record], "FERN CORPORATION, INC.", street, trade_names)
    assert own(there) == [there]
    assert own(there, trade_names=()) == own(there, street="2560 OTHER STREET") == own(there, street=None) == own(replace(there, place_name="ZENTRIQ NAILS")) == []
    linked = replace(there, document_number="T1", place_name="SOMETHING ELSE", street="9 FAR AWAY RD")
    assert own(linked) == [linked]                                                                              # a CONFIRMED link needs neither


# --- Licenses and brands ------------------------------------------------------------------------

@pytest.mark.parametrize("codes, one", [(["CCC"], "a roofing contractor"), (["RC", "CFC"], "a roofing and plumbing contractor"), (["CAC"], "an air conditioning contractor"),
                                        (["CGC", "CBC", "CCC"], "a general and roofing contractor"), (["CRC", "CBC"], "a building contractor")])
def test_a_contractor_is_called_what_its_licenses_say(codes, one):
    assert licensed_trade(codes).one == one


def test_a_license_speaks_when_no_tax_record_does_and_never_against_one():
    assert licensed_trade([]) is licensed_trade(["XX"]) is None
    assert said("QUILL LLC", [], licenses=["CCC"]) == "This company is a roofing contractor, according to its state contractor license."
    assert said("QUILL GRILL LLC", [fx.a_tax_record("QUILL GRILL", RESTAURANT, "T1")], licenses=["CCC"]) is None
    assert "roofing contractor, according to its county tax record" in said("QUILL ROOFING LLC", [fx.a_tax_record("QUILL ROOFING", ROOFER, "T1")], licenses=["CCC"])


def stores(name="ZENTRIQ GRILL", code=RESTAURANT, count=MANY_RECORDS, start=0):
    return [fx.a_tax_record(name, code, f"T{n}", f"{n} INVENTED WAY", place_id=f"tax-{n:03}") for n in range(start, start + count)]


def test_a_franchise_is_told_by_the_other_stores_of_its_brand():
    assert brand_keys("ZENTRIQ GRILL BARTRAM PARK") == ["ZENTRIQ GRILL BARTRAM PARK", "ZENTRIQ GRILL BARTRAM", "ZENTRIQ GRILL"] and brand_keys("ZENTRIQ") == ["ZENTRIQ"]
    found = describe_brand("FERN LANE, INC.", "ZENTRIQ GRILL BARTRAM PARK", stores())
    assert found.kind.one == "a restaurant" and found.brand_records == MANY_RECORDS and found.trade_name == "ZENTRIQ GRILL BARTRAM PARK"
    assert describe_brand("FERN LANE, INC.", "ZENTRIQ GRILL", stores(count=MANY_RECORDS - 1)) is None                       # too few to be a brand
    assert describe_brand("FERN LANE, INC.", "ZENTRIQ GRILL", stores() + stores(code=DENTIST, count=2, start=50)) is None   # not nine in ten
    for other in ("ZENTRIQ GRILL PAINTING", "ZENTRIQ GRILL PLAZA"):                                                         # a painter, and the shopping center it stands in
        assert describe_brand("FERN LANE, INC.", other, stores()) is None
    assert describe_brand("FERN PAINTING, INC.", "ZENTRIQ GRILL", stores()) is None


# --- What a page is given -----------------------------------------------------------------------

COMPANY = next(company for company in fx.load_companies() if company.document_number == fx.LIEN_COMPANY)     # INVENTED AIR CONDITIONING, LLC
COOLING = "238220"


def about(records, company=COMPANY, trade_names=(), licenses=(), matched=""):
    return about_company(FakePlaces(tax_records=records), company, list(trade_names), list(licenses), fx.BUILT_ON, matched)


def test_every_sentence_cites_the_record_it_is_read_from():
    record = fx.a_tax_record("INVENTED AIR CONDITIONING", COOLING, fx.LIEN_COMPANY)
    fact = about([record])["about"]
    assert (fact.source_url, fact.citation, fact.fetched_at, fact.fetched_at_is_approximate, fact.opens) == (record.source_url, record.citation, record.fetched_at, True, wording.TAX_ROLL_PAGE_LINK)
    assert COOLING in fact.detail and kinds()[COOLING].official_title in fact.detail
    own_page = about([replace(record, source_url="https://example.com/account/1")])["about"]
    assert own_page.source_url == "https://example.com/account/1" and own_page.opens == ""                    # Jacksonville has a page for each account
    brand = about(stores(), trade_names=["ZENTRIQ GRILL MIAMI"], company=replace(COMPANY, entity_name="FERN LANE, INC."))["about"]
    assert brand.text == "This company trades as Zentriq Grill Miami. County tax records list Zentriq Grill as a restaurant."
    assert brand.citation == "10 business property tax accounts under the name Zentriq Grill" and brand.source_url == wording.TAX_ROLL_PAGE


def test_a_license_that_has_run_out_says_nothing_and_a_current_one_is_cited():
    license = LicenseRow("CCC0000000", "CCC", "certified roofing contractor", "current, active", date(2028, 8, 31), "https://example.com/license", "DBPR license CCC0000000", stores()[0].fetched_at, False)
    quill = replace(COMPANY, entity_name="QUILL LLC")
    fact = about([], quill, licenses=[license])["about"]
    assert fact.text == "This company is a roofing contractor, according to its state contractor license." and "CCC0000000" in fact.citation
    assert about([], quill, licenses=[replace(license, expiration_date=date(2020, 1, 1))]) == {"no_about": wording.NO_ABOUT}


def test_nothing_is_said_about_an_inactive_company_or_by_a_database_without_the_codes():
    record = fx.a_tax_record("INVENTED AIR CONDITIONING", COOLING, fx.LIEN_COMPANY)
    assert about([record], replace(COMPANY, status_code="I")) == {} == about_company(FakePlaces(), COMPANY, [], [], fx.BUILT_ON)
    assert about([]) == {"no_about": wording.NO_ABOUT} and not BANNED.findall(wording.NO_ABOUT)


def pages(tax_records):
    app, _ = make(places=FakePlaces(tax_records=tax_records))
    browser = client_for(app)
    return browser.post("/search", data={"note": "a note"}).text, browser.get("/company/" + fx.LIEN_COMPANY).text


def test_the_card_and_the_report_say_it_with_its_source():
    listed, report = pages([fx.a_tax_record("INVENTED AIR CONDITIONING", COOLING, fx.LIEN_COMPANY)])
    card = next(card for card in cards(listed) if fx.LIEN_COMPANY in card)
    sentence = "This company is a plumbing, heating or air conditioning contractor, according to its county tax record."
    assert sentence in words(card) and "tax account tax-1, 2026 roll" in words(card)
    assert sentence in words(report) and wording.FOLD_ABOUT in words(report) and kinds()[COOLING].official_title in words(report)


def test_that_nothing_is_known_is_said_once_and_a_failed_read_costs_only_the_line():
    listed, report = pages([])
    assert len(cards(listed)) > 1 and words(listed).count(wording.NO_ABOUT) == 1 and wording.NO_ABOUT in words(cards(listed)[0]) and wording.NO_ABOUT in words(report)
    listed, report = pages(None)
    assert wording.NO_ABOUT not in listed + report and 'class="about' not in listed + report

    class Broken(FakePlaces):
        def tells_kinds(self):
            raise ConnectionError("the database is gone")
    app, _ = make(places=Broken())
    browser = client_for(app)
    assert [words(card) for card in cards(browser.post("/search", data={"note": "a note"}).text)] == [words(card) for card in cards(listed)] and browser.get("/company/" + fx.LIEN_COMPANY).status_code == 200


def test_the_line_moves_no_company():
    order = [re.findall(r"/company/(T\d+)\?", listed) for listed, _ in (pages(None), pages([fx.a_tax_record("INVENTED AIR CONDITIONING", COOLING, number) for number in (fx.LIEN_COMPANY, fx.NEW_COMPANY)]))]
    assert order[0] and order[0] == order[1]
