"""test_last_step.py: the last step inside the app's search and on its page, with invented companies.

Which company belongs first is tested in tests/test_name_ranking.py. These check what the step hands
to the page: every company with its own record, nobody lost, and the list from before when it fails.

Run from ~/datum:  pytest
"""

import pytest

import datum.last_step as step
import datum.web.app as web
from datum.last_step import last_step, put_in_order
from datum.models import Extracted
from datum.name_ranking import read_fields
from datum.places import FakePlaces, with_sites
from datum.search import FakeBackend, TradeName, rank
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


def test_a_note_with_an_address_whose_name_found_nobody_goes_on_to_the_address_unless_the_name_is_in_that_place():
    away, there = company("T1", "QUILL HARBOR LLC", city="MIAMI", zip_code="33101"), company("T2", "QUILL HARBOR WORKS LLC", city="SAINT JOHNS", zip_code="32259")
    def pool(*rows):
        lookup = FakeNameLookup(rows)
        return numbers(put_in_order(lookup, FakePlaces([], [away, there]).companies, [], read_fields(lookup, "Quill Harbor Painting", "", "32259", "814 A1A"), "Quill Harbor Painting", "", "32259").pool)
    assert pool(row("T1", away.entity_name, "33101", "MIAMI")) == []
    assert pool(row("T1", away.entity_name, "33101", "MIAMI"), row("T2", there.entity_name)) == ["T2"]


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
