"""test_last_step.py: the last step inside the app's search and on its page, with invented companies.

Which company belongs first is tested in tests/test_name_ranking.py. These check what the step hands
to the page: every company with its own record, nobody lost, and the list from before when it fails.

Run from ~/datum:  pytest
"""

import re
from dataclasses import replace

import pytest

import datum.last_step as step
import datum.web.app as web
from datum import wording
from datum.last_step import last_step, put_in_order
from datum.models import Extracted
from datum.name_ranking import read_fields
from datum.places import FakePlaces, Found, label_group, what_fits, with_sites
from datum.search import FakeBackend, TradeName, rank
from datum.web import site_text
from test_name_ranking import MIDDLES, FakeNameLookup, row
from test_places import FETCHED, company, place
from test_web import client_for, make


def trade(number, name, registration, zip_code="32259", city="SAINT JOHNS"):
    known = {"document_number": number, "trade_name": name, "registration_number": registration, "status": "active", "source_url": "https://search.sunbiz.org/", "fetched_at": FETCHED,
             "mailing_zip": zip_code, "mailing_city": city, "fetched_at_is_approximate": False}
    return TradeName(**{**dict.fromkeys(TradeName.__dataclass_fields__), **known})


def again(pool, lookup, companies, name, zip_code="", city=""):
    return put_in_order(lookup, FakePlaces([], companies).companies, pool, read_fields(lookup, name, city, zip_code), name, city, zip_code)


def numbers(pool):
    return [candidate.company.document_number for candidate in pool]


def test_a_company_found_only_here_joins_with_its_own_record_and_a_stranger_does_not():
    near, stranger, far = company("T1", "QUILL & FERN LLC", zip_code="32259"), company("T2", "QUIET FARM LLC", zip_code="32259"), company("T3", "QUIL FURNITURE LLC")
    lookup = FakeNameLookup([row("T1", near.entity_name), row("T2", stranger.entity_name), row("T3", far.entity_name, "02110", "BOSTON")])
    pool = rank([far], "Quil Fern", "", limit=None, zip_code="32259")
    found = again(pool, lookup, [near, stranger, far], "Quil Fern", "32259").pool
    assert numbers(found) == ["T1", "T3"] and found[0].company is not None and found[0].company.source_url and found[0].company.fetched_at == FETCHED


@pytest.mark.parametrize("typed, town, street", [("Zorblat", "Ponte Vedra Beach", ""), ("Zorblat", "", "9 Harbor Lane Plaza"), ("Zorblat Ponte Vedra Beach", "", "")])
def test_a_company_that_shares_only_the_typed_town_or_street_is_a_stranger(typed, town, street):
    owner = company("T1", "PONTE VEDRA BEACH HARBOR LANE PLAZA REALTY LLC", city="PONTE VEDRA BEACH", zip_code="32082")
    lookup = FakeNameLookup([row("T1", owner.entity_name, "32082", "PONTE VEDRA BEACH", "9 HARBOR LANE PLAZA"), row("T1", "PONTE VEDRA BEACH", "32082", "PONTE VEDRA BEACH", source="t", record_id="G1")], [trade("T1", "PONTE VEDRA BEACH", "G1")], towns=("PONTE VEDRA BEACH",))
    assert put_in_order(lookup, FakePlaces([], [owner]).companies, [], read_fields(lookup, typed, town, "", street), typed, town).pool == []


def test_a_stranger_with_the_shopping_center_in_its_name_stays_out_and_a_slip_in_the_rarest_word_does_not():
    center, slip = company("T1", "PALM SHORES TOWN CENTER HOTEL LLC", zip_code="32259"), company("T2", "ZORBLATT PALM SHORES TOWN CENTER LLC", zip_code="32259")
    lookup = FakeNameLookup([row("T1", center.entity_name), row("T2", slip.entity_name)], common=("PALM", "SHORES", "TOWN", "CENTER", "HOTEL"))
    assert numbers(again([], lookup, [center, slip], "Zorblat Palm Shores Town Center", "32259").pool) == ["T2"]


@pytest.mark.parametrize("name, street, joins, why", [
    ("ZORBAS SAINT JOHNS LLC", "5 OTHER RD", False, "somewhat alike and in the city: the page of the typed address is the better answer"),
    ("ZORBLATT LLC", "5 OTHER RD", True, "a letter off, in the typed place"),
    ("ZORBAS SAINT JOHNS LLC", "814 A1A", True, "at the typed address"),
])
def test_a_note_with_an_address_whose_name_found_nobody_goes_on_to_the_address(name, street, joins, why):
    there = company("T1", name, zip_code="32259")
    lookup = FakeNameLookup([row("T1", name, street=street)])
    read = read_fields(lookup, "Zorblat", "Saint Johns", "", "814 A1A")
    assert numbers(put_in_order(lookup, FakePlaces([], [there]).companies, [], read, "Zorblat", "Saint Johns").pool) == ["T1"] * joins, why
    known = rank([company("T2", "ZORBLAT FARMS LLC")], "Zorblat", "Saint Johns", limit=None)      # with somebody from before there is no address page to keep
    assert "T1" in numbers(put_in_order(lookup, FakePlaces([], [there]).companies, known, read, "Zorblat", "Saint Johns").pool)


def test_the_companies_whose_card_says_that_name_and_place_match_stand_first():
    """Zaxbys with a Gainesville ZIP code, Dec 25, 2026: the tax roll lists the shop under its owner's name, and owners with an office nearby stood before it."""
    shop, office, closed = company("T1", "HARBOR CHICKEN INC", zip_code="33101"), company("T2", "BSB OCALA LLC", city="JACKSONVILLE", zip_code="32256"), company("T3", "QUILL FERN OF OCALA INC", "I", zip_code="32259")
    trades = [trade("T1", "QUILL FERN", "G1", "33101", "MIAMI"), trade("T2", "QUILL FERN", "G2", "32256", "JACKSONVILLE")]
    lookup = FakeNameLookup([row("T2", "QUILL FERN", "32256", "JACKSONVILLE", source="t", record_id="G2"), row("T1", "QUILL FERN", "33101", "MIAMI", source="t", record_id="G1")], trades)
    stores = FakePlaces([place("91", "HARBOR CHICKEN INC", "T1", street="5 INVENTED BLVD", zip5="32256", at=MIDDLES["32256"]), place("92", "NAILS", None, zip5="32259", at=MIDDLES["32259"])], [shop, office], MIDDLES)
    backend, read = FakeBackend([]), Extracted(business_name="Quill Fern", city="", street="", is_specific=True, zip_code="32259")
    backend.name_lookup = lookup
    pool = rank([closed], "Quill Fern", "", limit=None, trade_names=[(office, trades[1]), (shop, trades[0])], zip_code="32259")
    found = with_sites(stores, pool, "Quill Fern", "", "32259", reorder=last_step(backend, stores, read, "Quill Fern", "", "32259"))
    fits = what_fits(found, "Quill Fern", "", "32259")
    assert numbers(found.pool)[0] == "T1" and fits["T1"].both and not fits["T2"].both
    assert fits["T3"].both and numbers(found.pool)[-1] == "T3"             # closed, and typed without its full name
    whole = "Quill Fern of Ocala"
    found = with_sites(stores, rank([closed, office], whole, "", limit=None, zip_code="32259"), whole, "", "32259", reorder=last_step(backend, stores, read.model_copy(update={"business_name": whole}), whole, "", "32259"))
    assert numbers(found.pool)[0] == "T3"


def test_nobody_from_before_is_lost_not_even_past_the_part_that_is_weighed(monkeypatch):
    monkeypatch.setattr(step, "FROM_BEFORE", 2)
    companies = [company(f"T{at}", f"QUILL & FERN {word} LLC") for at, word in enumerate(("ALPHA", "BRAVO", "CHARLIE", "DELTA"))]
    pool = rank(companies, "Quill Fern", "", limit=None)
    found = again(pool, FakeNameLookup([]), companies, "Quill Fern").pool
    assert sorted(numbers(found)) == ["T0", "T1", "T2", "T3"] and numbers(found)[2:] == numbers(pool)[2:]


def test_the_card_carries_the_trade_name_that_brought_the_company_here():
    owner = company("T1", "BROOK HOLDINGS LLC")
    lookup = FakeNameLookup([row("T1", "QUILL FERN SOUTH", source="m", record_id="G2")], [trade("T1", "HARBOR CAFE", "G1"), trade("T1", "QUILL FERN SOUTH", "G2")])
    joined, = again([], lookup, [owner], "Quil Fern South", "32259").pool
    assert joined.trade_name.registration_number == "G2" and not joined.found_by_registered_name
    held_before = rank([], "Quil Fern South", "", limit=None, trade_names=[(owner, trade("T1", "HARBOR CAFE", "G1"))])
    kept, = again(held_before, lookup, [owner], "Quil Fern South", "32259").pool
    assert kept.trade_name.registration_number == "G2"
    lookup = FakeNameLookup([row("T1", "QUIL FERN S", source="t", record_id="G4")], [trade("T1", "QUIL FERN S", "G4")])
    whole = rank([], "Quill Fern South", "", limit=None, trade_names=[(owner, trade("T1", "QUILL FERN SOUTH MARKET", "G3"))])
    kept, = again(whole, lookup, [owner], "Quill Fern South", "32259").pool
    assert kept.trade_name.registration_number == "G3"                    # it holds every typed word, and the other doesn't
    named = rank([company("T1", "QUILL FERN SOUTH LLC")], "Quill Fern South", "", limit=None)
    kept, = again(named, lookup, [owner], "Quill Fern South", "32259").pool
    assert kept.trade_name is None                                        # so does the registered name


def test_a_company_whose_record_is_gone_since_the_lookup_table_was_built_is_left_out():
    assert again([], FakeNameLookup([row("T1", "QUILL & FERN LLC"), row("T2", "QUILL FERN SOUTH", source="t", record_id="G2")]), [company("T2", "BROOK HOLDINGS LLC")], "Quill Fern", "32259").pool == []


def test_a_company_found_by_the_name_of_a_location_shows_that_location_first():
    owner = company("T1", "BROOK HOLDINGS LLC")
    places = [place("90", "HARBOR CAFE", "T1", zip5="33101"), place("91", "QUILL FERN MARKET", "T1", street="5 INVENTED BLVD", zip5="32259")]
    lookup, read = FakeNameLookup([row("T1", "QUILL FERN MARKET", source="p", record_id="91")]), Extracted(business_name="Quil Fern Market", city="", street="", is_specific=True, zip_code="32259")
    backend = FakeBackend([])
    backend.name_lookup = lookup
    stores = FakePlaces(places, [owner], MIDDLES)
    found = with_sites(stores, [], read.business_name, "", "32259", "", reorder=last_step(backend, stores, read, read.business_name, "", "32259"))
    assert numbers(found.pool) == ["T1"] and found.sites["T1"][0].records[0].place_id == "91" and not found.pool[0].found_by_registered_name
    assert lookup.asked[0] == "savepoint"
    # A company that the list from before held already keeps its nearest location first.
    pool = rank([company("T1", "QUILL FERN HOLDINGS LLC")], read.business_name, "", limit=None, zip_code="32259")
    stores = FakePlaces([places[1], place("92", "QUILL FERN HOLDINGS", "T1", street="7 INVENTED BLVD", zip5="32256")], [company("T1", "QUILL FERN HOLDINGS LLC")], MIDDLES)
    lookup.table = [row("T1", "QUILL FERN MARKET", "32256", source="p", record_id="92")]
    kept = with_sites(stores, pool, read.business_name, "", "32259", "", reorder=last_step(backend, stores, read, read.business_name, "", "32259"))
    assert kept.sites["T1"][0].records[0].place_id == "91"


# --- the page ---

def page(lookup, companies, places=(), **fields):
    note = {"business_name": "", "city": "", "street": "", "is_specific": True, **fields}
    app, _ = make(extract=lambda typed: note, companies=companies, places=FakePlaces(places, companies, MIDDLES))
    app.state.search_backend.name_lookup = lookup
    return client_for(app).post("/search", data={"note": "a note"})


def test_the_page_lists_the_companies_in_the_new_order():
    far, near = company("L20000000001", "QUILL FERNS LLC"), company("L20000000002", "QUILL FERN SOUTH LLC", city="SAINT JOHNS", zip_code="32259")
    lookup = FakeNameLookup([row(far.document_number, far.entity_name, "02110", "BOSTON"), row(near.document_number, near.entity_name)])
    text = page(lookup, [far, near], business_name="Quil Fern", zip_code="32259").text
    assert 0 < text.index(near.entity_name) < text.index(far.entity_name)


@pytest.mark.parametrize("trouble", ["no table", "slow"])
def test_the_page_shows_the_list_from_before_when_the_step_fails(trouble, caplog):
    """A merge reaches the live app before the lookup tables are loaded there."""
    class Broken(FakeNameLookup):
        def towns_among(self, keys):
            raise web.limits.SearchTookTooLong if trouble == "slow" else RuntimeError("relation company_name_places does not exist")
    one, other = company("L20000000001", "QUILL FERN LLC"), company("L20000000002", "QUILL FERN SOUTH LLC")
    stores = [place("91", "QUILL FERN MARKET", one.document_number, street="5 INVENTED BLVD", zip5="32259")]
    before, after = page(None, [one, other], stores, business_name="Quill Fern"), page(Broken([]), [one, other], stores, business_name="Quill Fern")
    assert after.status_code == 200 and one.entity_name in after.text and "5 Invented Blvd" in after.text      # the step alone is left out, and the locations stay
    assert [after.text.index(it.entity_name) < after.text.index(that.entity_name) for it, that in ((one, other),)] == [before.text.index(one.entity_name) < before.text.index(other.entity_name)]
    assert "company_name_places" not in caplog.text and "Quill" not in caplog.text


STRANGER_SAYS = {"nowhere": "Only the name matches", "city": "Name and city match", "area": "Name and area match"}


@pytest.mark.parametrize("fields, second_line, stranger, why", [
    ({"street": "814 A1A"}, False, "nowhere", "a street address alone, without a city or a ZIP code"),
    ({"street": "814 A1A", "zip_code": "32259"}, True, "nowhere", "the street stands on the second address line, which only the page reads"),
    ({"zip_code": "32256"}, False, "nowhere", "a ZIP code alone"),
    ({"street": "814 A1A", "city": "Jacksonville"}, False, "city", "the strangers are in the typed city, on another street"),
    ({"street": "814 A1A", "zip_code": "32256"}, False, "area", "the strangers are in the typed ZIP code, on another street"),
    ({"street": "814 A1A", "city": "Jacksonville"}, True, "city", "the same, and the street stands on the second address line"),
])
def test_the_page_groups_its_companies_by_the_labels_it_prints(fields, second_line, stranger, why):
    """Four reviews in a row found a kind of note where the order was made by another question than the label. Now it is made from the labels themselves."""
    of_strangers = {"city": "JACKSONVILLE" if stranger == "city" else "BOSTON", "zip_code": {"city": "32210", "area": "32256"}.get(stranger, "02110")}
    strangers = [company(f"L1000000000{at}", f"QUILL FERN {word} LLC", **of_strangers) for at, word in enumerate(("ALPHA", "BRAVO") if second_line else ("ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT"), start=1)]
    two = [replace(company(f"L2000000000{at}", f"QUILL FERN SHOP {word} LLC", city="JACKSONVILLE", zip_code="32258"), principal_address_1="SUITE 5" if second_line else "1 HEAD OFFICE RD", principal_address_2="814 A1A" if second_line else None)
           for at, word in enumerate(("ONE", "TWO"), start=1)]
    stores = [] if second_line else [place(f"9{at}", "QUILL FERN SHOP", one.document_number, street="814 A1A", zip5="32256") for at, one in enumerate(two)]
    # The step's own order puts the strangers first, so that only the labels can move the two.
    lookup = FakeNameLookup([row(one.document_number, "QUILL FERN", one.principal_zip, one.principal_city) for one in strangers] + [row(one.document_number, "QUILL FERN AND MANY MORE WORDS", "02110", "BOSTON") for one in two])
    text = page(lookup, [*strangers, *two], stores, business_name="Quill Fern", **fields).text
    cards = [text.index(one.entity_name) for one in two] + [text.index(one.entity_name) for one in strangers if one.entity_name in text]
    assert max(cards[:2]) < min(cards[2:]), why
    labels = re.findall("|".join(["Name and place match", *STRANGER_SAYS.values()]), text[min(cards):])
    assert labels[:2] == ["Name and place match"] * 2 and STRANGER_SAYS[stranger] in labels[2:], why


def test_a_card_keeps_the_trade_name_registered_in_the_typed_place():
    """A company with one trade name in the typed ZIP code and a closer one elsewhere: the second may not take the place agreement from the card."""
    owner = company("T1", "BROOK HOLDINGS LLC")
    trades = [trade("T1", "QUILL FERN MARKET CAFE", "G1"), trade("T1", "QUILL FERN", "G2", "32256", "JACKSONVILLE")]
    lookup = FakeNameLookup([row("T1", trades[1].trade_name, "32256", "JACKSONVILLE", source="m", record_id="G2"), row("T1", trades[0].trade_name, source="m", record_id="G1")], trades, common=("MARKET", "CAFE"))
    for pool in (rank([], "Quill Fern", "", limit=None, trade_names=[(owner, trades[0])], zip_code="32259"), []):      # on the list from before, and found only here
        kept, = again(pool, lookup, [owner], "Quill Fern", "32259").pool
        assert kept.trade_name.registration_number == "G1" and what_fits(Found([kept]), "Quill Fern", "", "32259")["T1"].both


@pytest.mark.parametrize("name", ["Quil Fern", "Quill Fern Restaurant"])
@pytest.mark.parametrize("zip_code, city", [("32259", ""), ("", "Saint Johns")])
def test_a_card_never_takes_an_unrelated_trade_name_because_it_is_registered_in_the_typed_place(name, zip_code, city):
    """An owner of two brands: the one that was typed is registered elsewhere, and the other one in the typed place."""
    typed_one, other = trade("T1", "QUILL FERN", "G1", "32256", "JACKSONVILLE"), trade("T1", "HARBOR CAFE", "G2")
    lookup = FakeNameLookup([row("T1", "HARBOR CAFE", source="m", record_id="G2"), row("T1", "QUILL FERN", "32256", "JACKSONVILLE", source="m", record_id="G1")], [typed_one, other], common=("RESTAURANT", "CAFE"))
    owner = company("T1", "BROOK HOLDINGS LLC")
    kept, = again(rank([], name, city, limit=None, trade_names=[(owner, typed_one)], zip_code=zip_code), lookup, [owner], name, zip_code, city).pool
    assert kept.trade_name.registration_number == "G1" and what_fits(Found([kept]), name, city, zip_code)["T1"].agrees is False
    by_name = company("T1", "QUILL FERN LLC")
    kept, = again(rank([by_name], name, city, limit=None, zip_code=zip_code), lookup, [by_name], name, zip_code, city).pool
    assert kept.trade_name is None or kept.trade_name.registration_number == "G1"


def test_a_company_found_only_here_is_judged_by_its_best_name_and_not_by_an_unrelated_one_at_the_typed_address():
    owner, listed = company("T1", "BROOK HOLDINGS LLC"), company("T2", "ZORBLAT FARMS LLC")
    trades = [trade("T1", "ZORBLATT GRILL", "G1", "33101", "MIAMI"), trade("T1", "HARBOR GRILL", "G2")]
    lookup = FakeNameLookup([row("T1", "HARBOR GRILL", street="814 A1A", source="t", record_id="G2"), row("T1", "ZORBLATT GRILL", "33101", "MIAMI", "5 OTHER RD", source="t", record_id="G1")], trades)
    read = read_fields(lookup, "Zorblat Grill", "", "32259", "814 A1A")
    pool = rank([listed], "Zorblat Grill", "", limit=None, zip_code="32259")
    found = {one.company.document_number: one for one in put_in_order(lookup, FakePlaces([], [owner]).companies, pool, read, "Zorblat Grill", "", "32259").pool}
    assert found["T1"].trade_name.registration_number == "G1"


def test_the_page_of_matching_rules_tells_the_order_as_the_code_makes_it():
    active, closed = rank([company("T1", "QUILL FERN SHOP LLC"), company("T2", "QUILL FERN MARKET LLC", "I")], "Quill Fern", "", limit=None)
    groups = {label: label_group(label, active, "Quill Fern") for label in wording.MATCH_LABELS}
    first, second = ([wording.MATCH_LABELS[label] for label, group in groups.items() if group == at] for at in (0, 1))
    assert (first, second) == (["Name and place match"], ["Name and city match", "Name and area match"])
    text = " ".join(line for _, lines in site_text.MATCHING_SECTIONS for line in lines)
    assert 'First come the active companies labeled "Name and place match", then the ones labeled "Name and city match" or "Name and area match", and then all the others.' in text
    assert "A company that is not active joins the first two groups only when you typed its full name." in text
    assert label_group((True, True), closed, "Quill Fern") == 2 and label_group((True, True), closed, "Quill Fern Market") == 0


# --- the line under closed companies of the typed name (question Q125) ---

CLOSED_LINE = "No active company has the exact name &#34;Quill Roofing&#34; in the state&#39;s register as of Oct 7, 2026."


def closed_page(active=(), name="Quill Roofing", status="I", pool=(), places=(), **fields):
    """The page for a name that a closed company has, and a longer one that is active. `active` is what the register holds of other active companies. They are not on the list."""
    closed, longer = company("L20000000001", "QUILL ROOFING LLC", status), company("L20000000002", "QUILL ROOFING & REPAIR LLC")
    lookup = FakeNameLookup([row(longer.document_number, longer.entity_name), *active])
    return page(lookup, [closed, longer, *pool], places, business_name=name, **fields).text


def test_a_list_that_begins_with_closed_companies_of_the_typed_name_says_that_no_active_one_has_it():
    text = closed_page()
    cards = text.rindex("</article>")
    assert text.index("QUILL ROOFING LLC") < text.index("QUILL ROOFING &amp; REPAIR LLC") < cards < text.index(CLOSED_LINE)     # the order stays, and the line is under the list
    assert "company records" in text[text.index(CLOSED_LINE):][:600] and "fetched about 2026-10-22" in text[text.index(CLOSED_LINE):][:600]


def test_the_line_stands_under_the_list_too_when_a_typed_town_lifts_the_longer_name():
    text = closed_page(city="Miami")                       # seen live on Jan 1, 2027: the closed company of the typed name came fourth
    assert text.index("QUILL ROOFING &amp; REPAIR LLC") < text.index("QUILL ROOFING LLC") < text.index(CLOSED_LINE)


def test_a_page_with_one_company_alone_does_not_have_the_line():
    closed, here = company("L20000000001", "QUILL ROOFING LLC", "I"), company("L20000000002", "QUILL ROOFING & REPAIR LLC", city="OCALA")
    lookup = FakeNameLookup([row(here.document_number, here.entity_name, "34470", "OCALA")])
    text = page(lookup, [closed, here], business_name="Quill Roofing", city="Ocala").text
    assert web.wording.ONE_COMPANY_HEADING in text and "No active company has" not in text


@pytest.mark.parametrize("number, name, kept", [(None, "QUILL ROOFING #7", False), ("L20000000002", "QUILL ROOFING", False), ("L20000000001", "QUILL ROOFING", True), (None, "QUILL ROOFING SUPPLY", True)])
def test_a_location_by_the_typed_name_keeps_the_line_away_unless_it_is_a_closed_company_s(number, name, kept):
    assert (CLOSED_LINE in closed_page(places=[place("91", name, number)])) == kept


@pytest.mark.parametrize("held, fields, why", [
    (row("X1", "QUILL ROOFING INC", "33101", "MIAMI"), {}, "the same name with another legal ending, and it did not make the list"),
    (row("X1", "THE QUILLROOFING LIMITED LIABILITY COMPANY"), {}, "without the space, and with its ending written out"),
    (row("X1", "QUILL ROOFING", source="t", record_id="G1"), {}, "a registered trade name of a company with another name"),
    (row("X1", "QUILL ROOFING", source="p", record_id="91"), {}, "the name of a location"),
    (row("X1", "QUILL ROOFING OCALA LLC"), {"city": "Ocala"}, "the name as it was typed, with the town in it"),
    *((row("X1", f"QUILL ROOFING{ending}"), {}, f"a legal ending that core_key() leaves: {ending}") for ending in
      (", L.P.", " L.L.P.", ", LTD., L.L.L.P.", ", P.C.", " PROFESSIONAL CORPORATION", " PROFESSIONAL ASSOCIATION", " COMPANY, A LIMITED PARTNERSHIP", " GENERAL PARTNERSHIP", " CHTD", " COMPANY, CHARTERED", " LL.C.", " S.A.", " SA DE CV LLC", " JV LLC",
       ", LLC, A FLORIDA LIMITED LIABILITY COMPANY", ", INC., A DELAWARE CORPORATION", ", A CALIFORNIA CORPORATION", " AN IOWA CORPORATION", ", LLC A TEXAS LIMITED LIABILITY COMPANY", ", INC. (SC)", ", INC., A NON-PROFIT CORPORATION",
       ", A NONPROFIT CORPORATION", " INC., A PROFESSIONAL CORPORATION", " P.A. LIMITED LIABILITY COMPANY", " L.P., LIMITED PARTNERSHIP", " LIMITED PARTNERSHIP, L.L.L.P.", " LIMITED LIABILTIY COMPANY", " INCOPORATED", " INCORP")),
])
def test_an_active_company_that_may_have_the_typed_name_keeps_the_line_away(held, fields, why):
    assert "No active company has" not in closed_page([held], **fields), why


@pytest.mark.parametrize("name", ["QUILL ROOFING TRUST", "QUILL ROOFING ASSOCIATION", "QUILL ROOFING OF FLORIDA LLC", "QUILL ROOFING & REPAIR LIMITED LIABILITY COMPANY", "QUILL ROOFING PARTNERS LLC", "QUILL LLC", "QUILL ROOF INC"])
def test_an_active_company_with_another_name_does_not_keep_the_line_away(name):
    assert CLOSED_LINE in closed_page([row("X1", name)])


@pytest.mark.parametrize("ending", ["Limited Liability Company", "L.P.", "Professional Corporation", "Incorporation", "Company, a Limited Partnership", "LLC, a Florida Limited Liability Company", "an Iowa Corporation"])
def test_an_ending_written_out_in_the_note_hides_no_active_company(ending):
    """Typed as the closed company writes its name, while the active one has the name with LLC."""
    closed, typed = company("L20000000001", f"QUILL ROOFING {ending.upper()}", "I"), f"Quill Roofing {ending}"
    assert "No active company has the exact name" in page(FakeNameLookup([]), [closed], business_name=typed).text
    assert "No active company has" not in page(FakeNameLookup([row("X1", "QUILL ROOFING LLC")]), [closed], business_name=typed).text


def test_a_location_s_name_is_compared_in_its_other_spellings_too():
    for name, typed in (("QUILLROOFING", "Quill Roofing"), ("QUILL BROTHERS ROOFING", "Quill Bros Roofing"), ("ROOFING QUILL BROTHERS #7", "Quill Bros Roofing")):
        closed = company("L20000000001", f"{typed.upper()} LLC", "I")
        assert step.on_a_location(Found(rank([closed], typed), without_a_company=with_sites(FakePlaces([place("91", name)], [], MIDDLES), [], name, "", "").without_a_company), typed), name


def test_the_line_is_not_shown_when_the_locations_could_not_all_be_read(monkeypatch):
    assert CLOSED_LINE in closed_page()
    monkeypatch.setattr(web, "with_sites", lambda *asked, **more: 1 / 0)
    text = closed_page()
    assert "QUILL ROOFING LLC" in text and "No active company has" not in text
    assert step.on_a_location(Found([], all_named=False), "Quill Roofing")


def test_the_line_says_nothing_when_it_cannot_know():
    assert "No active company has" not in closed_page(status=None)                                  # no status on record is not "inactive"
    assert "No active company has" not in closed_page(name="Quill Roofng")                          # a slip: nobody has that name, closed or not
    assert "No active company has" not in closed_page(name="Quill Roofing Repair")                  # the closed company has another name
    closed = company("L20000000001", "QUILL ROOFING LLC", "I")
    assert "No active company has" not in page(None, [closed], business_name="Quill Roofing").text   # without the lookup tables the register was not asked
    app, _ = make(extract=lambda typed: {"business_name": "Quill Roofing", "city": "", "street": "", "is_specific": True}, companies=[closed], sources=[])
    app.state.search_backend.name_lookup = FakeNameLookup([])
    text = client_for(app).post("/search", data={"note": "a note"}).text
    assert closed.entity_name in text and "No active company has" not in text                       # how old the register is, is not known


def test_a_failed_question_costs_the_page_the_line_alone():
    class Broken(FakeNameLookup):
        def any_named(self, squeezed):
            raise RuntimeError("no such table")
    text = page(Broken([]), [company("L20000000001", "QUILL ROOFING LLC", "I")], business_name="Quill Roofing").text
    assert "QUILL ROOFING LLC" in text and "No active company has" not in text
