"""test_name_ranking.py: the last step of the name search, with invented companies and a lookup that lives in memory.

The step is judged on whole searches, never on one weight: the weights are fitted
(evals/fit_name_ranking.py), so a test that pinned one would fail at every new fit. A test here says
which company belongs first, and would fail if the code stopped looking in the typed place,
stopped weighing it, or lost what the search before had found.

Run from ~/datum:  pytest
"""

import json
import re
import time
from contextlib import contextmanager
from dataclasses import replace

import pytest
from rapidfuzz import fuzz

from datum import name_ranking as ranking
from datum.name_lookup import NAME_PLACES_COLUMNS, core_key, town_key
from datum.name_ranking import (
    MORE_IN_NAME, MOST_COMPANIES, MOST_OF_A_STREET, MOST_WORDS, TOWN_SPLIT, NameRow, PostgresNameLookup, Typed, held, in_order, read_fields, readings_of, street_likeness, weigh,
    word_likeness, words_of,
)
from datum.search import TRADE_NAME_COLUMNS, TradeName

MIDDLES = {"32259": (30.08, -81.55), "32256": (30.22, -81.55), "32110": (29.65, -81.55), "33101": (25.77, -80.20)}      # 32256 is 10 miles from 32259, and 32110 is 30


def row(number, name, zip5="32259", town="SAINT JOHNS", street="1 MAIN ST", source="r", record_id=None, active=True):
    return NameRow(number, source, record_id, name, core_key(name), town_key(town), zip5, street, active)


class FakeNameLookup:
    """The lookup tables as a list, compared the way Postgres compares them: loosely in a place, closely in the whole state."""

    def __init__(self, rows, trades=(), towns=("SAINT JOHNS", "MIAMI", "OCALA"), common=("ROOFING", "SERVICES", "GROUP", "FLORIDA")):
        self.table, self.trades, self.towns, self.common = list(rows), list(trades), {town_key(town) for town in towns}, common
        self.asked, self.conn = [], self

    @contextmanager
    def transaction(self):
        self.asked.append("savepoint")
        yield

    def like(self, rows, name_key, least):
        return [one for one in rows if fuzz.ratio(ranking.squeezed(name_key), ranking.squeezed(one.name_key)) >= least]

    def in_place(self, column, place, name_key):
        self.asked.append(column)
        return self.like([one for one in self.table if getattr(one, column) == place], name_key, 45)

    def nearby(self, middle, name_key):
        self.asked.append("nearby")
        return self.like([one for one in self.table if one.zip5 in MIDDLES and ranking.miles_between(middle, MIDDLES[one.zip5]) <= ranking.MILES], name_key, 45)

    def anywhere(self, name_key, zip5):
        self.asked.append("anywhere")
        return self.like(self.table, name_key, 75)

    def exactly(self, squeezed, zip5):
        found = sorted((one for one in self.table if ranking.squeezed(one.name_key) == squeezed), key=lambda one: (not zip5 or (one.zip5 or "")[:3] != zip5[:3], one.document_number))
        return found[:400]

    def any_named(self, squeezed):
        self.asked.append("any named")
        return any(ranking.is_one_of(one.name_key, squeezed) for one in self.table)

    def at_house(self, house_number, zip5, town, street, name_key):
        return [one for one in self.table if (one.street or "").split(" ")[0] == house_number and (not zip5 or one.zip5 == zip5)]

    def of_companies(self, document_numbers):
        return [one for one in self.table if one.document_number in document_numbers]

    def towns_among(self, keys):
        return self.towns & set(keys)

    def names_with(self, words):
        return {word: 100_000 if word in self.common else 5 for word in words}

    def middles(self, zip_codes, town):
        return {zip5: MIDDLES[zip5] for zip5 in zip_codes if zip5 in MIDDLES} or ({"": MIDDLES["33101"]} if town == "MIAMI" else {})

    def trade_names(self, registrations):
        return [trade for trade in self.trades if (trade.document_number, trade.registration_number) in registrations]


def first(rows, name="", zip_code="", city="", street="", before=()):
    """The document numbers in the new order."""
    lookup = FakeNameLookup(rows)
    typed = read_fields(lookup, name, city, zip_code, street)
    return [one.row.document_number for one in in_order(weigh(lookup, typed, [one for one in rows if one.document_number in before], list(before)))]


# --- which company stands first ---

@pytest.mark.parametrize("name, zip_code, city, street, expected, why", [
    ("Quil and Furn", "32259", "", "", "T1", "a misspelled name in the typed ZIP code beats the right spelling far away"),
    ("Quill Fern", "", "Miami", "", "T2", "the typed city decides between two companies of one name"),
    ("Quill Fern", "32256", "", "", "T1", "with nobody in the typed ZIP code, the nearer one"),
    ("Quill Fern", "", "", "77 Harbor Rd", "T2", "the typed street and house number"),
    ("Quill Fern Miami", "", "", "", "T2", "a city typed behind the name, which the model left in the name"),
    ("Fern Quill", "32259", "", "", "T1", "the words in another order"),
    ("QuillFern", "32259", "", "", "T1", "two words written as one"),
])
def test_the_company_that_agrees_most_stands_first(name, zip_code, city, street, expected, why):
    rows = [row("T2", "QUILL & FERN, INC.", "33101", "MIAMI", "77 HARBOR RD"), row("T1", "QUILL & FERN LLC"), row("T3", "QUILT FARM, LLC", "33101", "MIAMI", "5 HARBOR RD"), row("T4", "BROOK SERVICES, LLC")]
    assert first(rows, name, zip_code, city, street)[0] == expected, why


def test_a_trade_name_registered_with_a_mailing_address_in_the_typed_zip_code_beats_the_same_name_elsewhere():
    """Andres, Dec 25, 2026: a misspelled chain with its ZIP code listed the local store fifth, below four namesakes from other cities."""
    others = [row(f"T{at}", "QUIK-FERN-A", "33101", "MIAMI", source="t", record_id=f"G{at}") for at in range(1, 5)]
    local = row("T9", "QUIK-FERN-A ORANGE PARK", source="m", record_id="G9")
    assert first([*others, local], "Quic Fern A", "32259", before=("T1", "T2", "T3", "T4", "T9"))[0] == "T9"


def test_a_misspelled_chain_finds_its_store_in_a_neighboring_zip_code():
    """Decision d54: such a note listed look-alikes from other parts of the state, because no store of the chain is in the typed ZIP code."""
    store, far = row("T1", "QUILLFERN STORE #104947", "32256", "JACKSONVILLE", source="p", record_id="P1"), row("T2", "QUILTERN CARS LLC", "33101", "MIAMI")
    assert first([store, far], "Quilfern", "32259") == ["T1"]                   # the whole state is asked for closer names only, so without the places around nobody is found
    assert first([store._replace(zip5="32110"), far], "Quilfern", "32259") == []


def test_a_name_that_is_spelled_right_never_brings_its_neighbors():
    """A review of decision d54 found correct names of far companies in second place, behind one around the typed place that shares a word or most letters."""
    meant = row("T1", "QUILLFERN BROOK LLC", "33101", "MIAMI")

    def asked(name, before=()):
        lookup = FakeNameLookup([meant])
        weigh(lookup, read_fields(lookup, name, "", "32259"), list(before), [one.document_number for one in before])
        return "nearby" in lookup.asked
    assert not asked("Quillfern Brook")
    assert asked("Quillfern") and not asked("Quillfern", [meant])               # a part of the name, which only the list from before finds
    assert asked("Quilfern Brook", [meant])


def test_a_misspelled_chain_with_a_store_in_the_typed_zip_code_shows_that_store():
    """The second review of decision d54: the store one ZIP code further on stood on the card, because a store's number makes its name look less like the typed one."""
    here, around = row("T1", "QUILLFERN #6486", source="p", record_id="P1"), row("T1", "QUILLFERN #6568", "32256", "JACKSONVILLE", source="p", record_id="P2")
    lookup = FakeNameLookup([here, around])
    assert in_order(weigh(lookup, read_fields(lookup, "Quilfern", "", "32259")))[0].row == here and "nearby" not in lookup.asked


@pytest.mark.parametrize("typed, on_record, expected", [
    ("QUILFERN", "QUILLFERN OF ORANGE PARK", True), ("QUILLFERN", "BROOK QUILL FERN 12", True), ("QUILL FRN", "QUILL FERN", True), ("QUILLFRENMARKT", "QUILL FERN MARKET", True),
    ("QUILERN", "QUILL FERN", False), ("SKELDING", "ART WELDING", False), ("QUILLFERN", "QUILL", False),
])
def test_a_neighbors_name_joins_when_it_holds_the_typed_one_but_for_a_slip(typed, on_record, expected):
    assert ranking.but_for_a_slip(typed, on_record) is expected


def test_an_inactive_company_stands_behind_an_active_one_of_the_same_name_and_is_still_listed():
    rows = [row("T1", "QUILL & FERN LLC", active=False), row("T2", "QUILL & FERN, INC.")]
    assert first(rows, "Quill Fern", "32259", before=("T1", "T2")) == ["T2", "T1"]


def test_a_closed_company_leads_only_with_its_own_full_name_in_the_typed_place():
    closed, near = row("T1", "QUILL FERN LLC", active=False), row("T2", "QUILL FERN MARKET LLC", "32256", "JACKSONVILLE")
    assert first([closed, near], "Quill Fern", "32259", before=("T1", "T2"))[0] == "T1"
    assert first([closed, near], "Quill Fern", "32256", before=("T1", "T2"))[0] == "T2"


def test_two_equal_companies_keep_the_order_from_before():
    rows = [row("T1", "QUILL & FERN LLC"), row("T2", "QUILL & FERN, INC.")]
    assert first(rows, "Quill Fern", "32259", before=("T2", "T1")) == ["T2", "T1"]
    assert first(rows, "Quill Fern", "32259", before=("T1", "T2")) == ["T1", "T2"]


def test_the_order_never_depends_on_the_order_the_database_answered_in():
    rows = [row("T1", "QUILL & FERN LLC"), row("T2", "QUILL & FERN, INC."), row("T3", "QUILL FERN CORP"), row("T3", "QUILL & FERN", source="t", record_id="G1")]
    assert first(rows, "Quill Fern", "32259") == first(rows[::-1], "Quill Fern", "32259")
    assert first(rows, "Quill Fern") == first(rows[::-1], "Quill Fern")


def test_a_company_at_the_typed_house_number_is_found_by_that_alone():
    rows = [row("T1", "QUILL & FERN LLC", street="77 HARBOR RD"), row("T2", "HARBOR FERNS LLC", street="9 MAIN ST")]
    assert first(rows, "Qxill & Partners", street="77 Harbor Rd")[:1] == ["T1"]
    assert "T1" not in first(rows, "Qxill & Partners", street="78 Harbor Rd")


FAR_CHAIN = [row(f"F{at:03}", "QUILL FERN", "33101", "MIAMI", source=source, record_id=f"{source}{at}") for at in range(MOST_COMPANIES + 10) for source in "tp"]


@pytest.mark.parametrize("name, typed, local, why", [
    ("Quill Fern", {"zip_code": "32259"}, "HAGAN QUILL FERN OF THE BEACHES", "a ZIP code: Culvers in Tallahassee, Dec 25, 2026"),
    ("Quill Fern", {"city": "Saint Johns"}, "HAGAN QUILL FERN OF THE BEACHES", "a town"),
    ("Quill Fern Saint Johns", {}, "QUILL FERN OF SAINT JOHNS", "a town typed behind the name, and the shop's own name holds it too"),
    ("Quill Fern", {"zip_code": "32256", "city": "Saint Johns"}, "QUILL FERN MARKET", "the right town beside a neighboring ZIP code"),
    ("Quill Fern", {"street": "77 Harbor Rd"}, "QUILL FERN MARKET", "a street address alone"),
])
def test_the_far_stores_of_a_chain_never_push_out_the_one_in_the_typed_place(name, typed, local, why):
    """Nothing is cut before every name has its whole sum, and after that no company with a record in the typed place is."""
    shop, before = row("T1", local, street="77 HARBOR RD"), row("T2", "FERN CO", "33101", "MIAMI")
    its_others = [row("T1", "QUILL FERN", "33101", "MIAMI", source="p", record_id=f"q{at}") for at in range(6)]      # the same company's shops elsewhere, each with a closer name
    for more in ([], its_others):
        order = first([*FAR_CHAIN, *more, shop, before], name, before=("F000", "T2"), **typed)
        assert "T1" in order and {"F000", "T2"} <= set(order) and len(order) <= MOST_COMPANIES + 3, why
        if "street" not in typed:
            assert order[0] == "T1", why
    lookup = FakeNameLookup([*FAR_CHAIN, *its_others, shop])
    assert any(one.row == shop and one.here for one in weigh(lookup, read_fields(lookup, name, typed.get("city", ""), typed.get("zip_code", ""), typed.get("street", "")))), why


def test_of_too_many_equal_names_the_ones_near_the_typed_zip_code_are_read():
    """The question about equal names has a limit, and a chain can have more rows than that."""
    far = [row(f"A{at:03}", "QUILL FERN", "33101", "MIAMI", source=source, record_id=f"{source}{at}") for at in range(101) for source in "tmcp"]
    assert first([*far, row("T1", "QUILL FERN", "32256", "JACKSONVILLE")], "Quill Fern", "32259")[0] == "T1"


def test_only_a_record_in_the_typed_zip_code_or_the_very_town_is_in_the_typed_place():
    def in_place(place, **typed):
        lookup = FakeNameLookup([place])
        one, = weigh(lookup, read_fields(lookup, "Quill Fern", **typed), [], ["T1"])
        return one.in_typed_place
    here = row("T1", "QUILL FERN", "32259", "SAINT JOHNS")
    assert in_place(here, zip_code="32259") and in_place(here, city="Saint Johns")
    assert not in_place(here, zip_code="32256", city="Saint Johns")
    assert not in_place(row("T1", "QUILL FERN", "32550", "MIRAMAR BEACH"), city="Miramar")      # 472 miles away


def test_a_very_long_note_is_cut_before_it_is_compared():
    lookup = FakeNameLookup([])
    typed = read_fields(lookup, "ab cd " * 80, "", "32259", "77 Harbor Rd " * 40)
    assert max(len(reading.name.split()) for reading in typed.readings) == MOST_WORDS and len(typed.street) == MOST_OF_A_STREET


def test_the_rarest_word_is_judged_apart_so_that_a_town_in_the_name_can_not_carry_a_stranger():
    lookup = FakeNameLookup([row("T1", "SAINT JOHNS ROOFING LLC"), row("T2", "ZORBLAT ROOFING LLC")])
    held = {one.row.document_number: one.own for one in weigh(lookup, read_fields(lookup, "Zorblatt Roofing", "", "32259"), [], ["T1", "T2"])}
    assert held["T1"].rarest == 0 < held["T1"].words and held["T2"].rarest > .8
    lookup = FakeNameLookup([row("T1", "QUILLFERN ROOFING LLC")])
    one, = weigh(lookup, read_fields(lookup, "Quill Fern", "", "32259"), [], ["T1"])
    assert one.own.rarest == 1                                            # written as one word on the register


def test_nothing_typed_or_nothing_found_gives_an_empty_list():
    assert first([], "Quill Fern", "32259") == []
    assert first([row("T1", "QUILL & FERN LLC")]) == []


# --- the pieces ---

def test_the_fields_are_read_in_more_than_one_way_and_the_note_is_never_one_of_them():
    plain = readings_of("QUILL FERN MIAMI", "", "", "", {"MIAMI"})
    assert [(one.name, one.town, one.how) for one in plain] == [("QUILL FERN MIAMI", "", "as typed"), ("QUILL FERN", "MIAMI", TOWN_SPLIT)]
    assert ("QUILL FERN MIAMI", MORE_IN_NAME) in [(one.name, one.how) for one in readings_of("QUILL FERN", "MIAMI", "", "", set())]
    assert readings_of("", "", "77 Harbor Rd", "", set())[0].name == core_key("77 Harbor Rd")


def test_a_word_is_like_another_only_when_it_is_nearly_the_same():
    assert word_likeness("SERVICES", "SVC") == 1
    assert .6 <= word_likeness("ROOFNG", "ROOFING") < 1
    assert word_likeness("ROOFING", "PLUMBING") == 0
    assert word_likeness("54", "55") == 0                   # another store
    assert not hasattr(word_likeness, "cache_info")         # a cache here would keep typed words in the app's memory (the privacy page says how long they stay)


def test_single_letters_that_stand_together_are_one_word():
    assert words_of("A B C ROOFING") == words_of("ABC ROOFING") == ["ABC", "ROOFING"]


def test_a_rare_word_counts_for_more_than_a_common_one():
    rarity = ranking.Rarity({"ROOFING": 100_000, "QUILLFERN": 1})
    assert held(["QUILLFERN", "ROOFING"], ["QUILLFERN"], rarity)[0] > .7 > .3 > held(["QUILLFERN", "ROOFING"], ["ROOFING"], rarity)[0]


def test_another_house_number_is_another_street():
    assert street_likeness("77 Harbor Road", "77 HARBOR RD") == 1
    assert street_likeness("77 Harbor Road", "79 HARBOR RD") == street_likeness("", "77 HARBOR RD") == 0


def test_the_whole_state_is_asked_only_when_the_typed_place_gave_no_close_name_and_the_name_has_letters_of_its_own():
    rows = [row("T1", "QUILL & FERN LLC")]

    def asked(name, zip_code=""):
        lookup = FakeNameLookup(rows)
        ranking.find(lookup, read_fields(lookup, name, "", zip_code))
        return "anywhere" in lookup.asked
    assert asked("Quill Fern") and asked("Brook Harbor", "32259")
    assert asked("Quill Fern", "33101"), "the exact name far away says nothing about the names near the typed place"
    assert not asked("Quill Fern", "32259")
    assert not asked("TSS Group"), "a question about one short word and a common one reads 100,000 names"


def test_the_places_around_are_asked_only_when_the_typed_place_gave_no_close_name():
    rows = [row("T1", "QUILL & FERN LLC")]

    def asked(name, zip_code="", city=""):
        lookup = FakeNameLookup(rows)
        ranking.find(lookup, read_fields(lookup, name, city, zip_code))
        return "nearby" in lookup.asked
    assert asked("Quilt Farm", "32256") and asked("Quilt Farm", city="Miami")
    assert not asked("Quil Fern", "32259"), "a close name stands in the typed ZIP code"
    assert not asked("Quill Fern", "32256"), "a company has this very name, so it is not misspelled"
    assert not asked("Quilt Farm"), "no place was typed"
    assert not asked("Quilt Farm", "99999"), "nobody knows where this ZIP code is"
    assert not asked("TSS Group", "32259"), "a short word and a common one read too many names"


def test_the_weights_file_holds_one_weight_for_each_measure():
    kept = json.loads(ranking.WEIGHTS_FILE.read_text(encoding="utf-8"))["weights"]
    assert list(kept) == [*ranking.MEASURES, *("*".join(pair) for pair in ranking.TOGETHER)]
    assert len(ranking.weights()) == len(kept) and kept["todayrr"] >= 0


# --- Postgres ---

class Connection:
    """Records what is asked and answers with nothing."""

    def __init__(self):
        self.asked = []

    def execute(self, sql, values=()):
        self.asked.append((sql, values))
        return self

    def fetchall(self):
        return []

    @contextmanager
    def transaction(self):
        yield


def test_nothing_typed_is_ever_part_of_a_question_and_every_column_is_one_the_loader_fills():
    conn = Connection()
    lookup, typed = PostgresNameLookup(conn), "ZQX'; DROP"
    for ask in (lambda: lookup.in_place("zip5", typed, typed), lambda: lookup.in_place("town", typed, "ZQX"), lambda: lookup.anywhere(typed, typed), lambda: lookup.exactly(typed, typed), lambda: lookup.at_house(typed, typed, "", typed, typed),
                lambda: lookup.at_house(typed, "", typed, typed, typed), lambda: lookup.of_companies([typed]), lambda: lookup.towns_among([typed]), lambda: lookup.names_with([typed]), lambda: lookup.middles([typed], ""), lambda: lookup.middles([], typed),
                lambda: lookup.trade_names([(typed, typed)])):
        assert not ask()
    assert all(" order by " in sql for sql, _ in conn.asked if " limit " in sql)     # rows that are cut off are cut in one order
    assert "expiration_date >= (fetched_at at time zone 'UTC')::date" in conn.asked[-1][0]                       # decision d51: a name that had run out when the list was read is not shown
    assert conn.asked and all("ZQX" not in sql and (sql.count("%s") or len(set(re.findall(r"%\((\w+)\)s", sql)))) == len(values) for sql, values in conn.asked)
    assert set(ranking.ROW_COLUMNS) <= {column for column, *_ in NAME_PLACES_COLUMNS}
    assert set(TRADE_NAME_COLUMNS) <= set(TradeName.__dataclass_fields__)


def test_the_places_around_are_the_zip_codes_within_the_miles_and_nothing_typed_is_part_of_the_question():
    class Middles(Connection):
        def fetchall(self):
            return [(zip5, *position) for zip5, position in MIDDLES.items()] if "company_zip_middles" in self.asked[-1][0] else []
    conn = Middles()
    assert PostgresNameLookup(conn).nearby(MIDDLES["32259"], "ZQX'; DROP") == []
    middles, *questions = conn.asked
    assert [values[0] for _, values in questions] == [["32259", "32256"]] * 2   # Miami is 300 miles away
    assert [values[1] for _, values in questions] == ["ZQX'; DROP", "ZQX';DROP"]
    assert all("ZQX" not in sql and sql.count("%s") == len(values) and " desc, source <> 'p', " in sql for sql, values in questions)     # among equal names a store's own record comes before the limit
    assert not PostgresNameLookup(conn).nearby((0.0, 0.0), "QUILL FERN") and len(conn.asked) == 4       # with no ZIP code around, only the middles are read


def test_the_loose_comparison_of_the_whole_state_is_put_back_for_the_questions_after_it():
    conn = Connection()
    PostgresNameLookup(conn).anywhere("QUILL FERN", "")
    assert [values for sql, values in conn.asked if "similarity_threshold" in sql] == [("0.55",), ("0.3",)]

    class Slow(Connection):
        def execute(self, sql, values=()):
            super().execute(sql, values)
            if "name_key %%" in sql:
                raise TimeoutError
            return self
    conn = Slow()
    with pytest.raises(TimeoutError):
        PostgresNameLookup(conn).anywhere("QUILL FERN", "")
    assert conn.asked[-1][1] == ("0.3",)


def test_a_typed_place_is_two_things_at_once():
    lookup = FakeNameLookup([])
    typed = read_fields(lookup, "Quill Fern", "Jax", "32259-1234", "")
    assert (typed.town, typed.zip5, typed.middle) == ("JACKSONVILLE", "32259", MIDDLES["32259"])
    assert read_fields(lookup, "Quill Fern", "", "", "32615 US Hwy 19 N").zip5 == ""        # a house number, and also a ZIP code 150 miles from that house
    assert isinstance(typed, Typed) and replace(typed, zip5="").zip5 == ""


def test_a_name_is_written_in_the_ways_that_are_still_that_name():
    ways = ranking.written_as("Quill Brothers' Peña Roofing, LLC")
    assert {"QUILLBROSPENAROOFING", "QUILLBROTHERSPENAROOFING"} <= set(ways) and "QUILLPENAROOFING" not in ways
    assert ranking.written_as("Services " * 12) is None                                     # 4 ** 12 spellings are not asked for
    assert ranking.written_as("Quill Fern Co., a Limited Liability Company") == ["QUILLFERN"] and ranking.written_as("L.P.") == ["LP"]      # a name that is only an ending stays
    assert ranking.without_ending("QUILL COMPANY FERN") == "QUILL COMPANY FERN" and ranking.without_ending("QUILL FLORIDA") == "QUILL FLORIDA"
    assert ranking.is_one_of("QUILL BROS PENA ROOFING A TEXAS LIMITED LIABILITY", ways) and not ranking.is_one_of("QUILL BROS PENA ROOFING REPAIR", ways)


@pytest.mark.parametrize("typed", ["Quill " + "LLLP " * 90 + "NEW", "Quill " + "ＬＬＬＰ " * 90 + "ＮＥＷ", "Quill " + "LLLP" * 120 + "NEW"])
def test_a_strange_note_does_not_keep_the_server_busy(typed):
    """The wide letters are not in core_key(), so the name can still be a closed company's. Twenty of them took 20 seconds on Jan 1, 2027."""
    started = time.monotonic()
    assert ranking.written_as(typed) is None or " " not in typed[6:]
    for word in ("LLLP", "PROFELLLLLLLL", "PAPA", "SAS", "L L C", "INC", "PARTNERSHIP", "A", "FLORIDA", "US", "COCO", *ranking.SHORT_ENDINGS.split("|")):
        ranking.written_as("Quill " + f"{word} " * (MOST_WORDS - 2) + "NEW")
        ranking.written_as("Quill Fern" + f" {word}" * (ranking.MOST_ENDING_WORDS - 2) + " NEW")
    assert time.monotonic() - started < 2


def test_the_names_to_look_for_are_one_value_of_the_question():
    class Answer(Connection):
        def fetchone(self):
            return (True,)
    conn = Answer()
    assert PostgresNameLookup(conn).any_named(["QUILL'FERN", "QUILLFERNS"]) is True
    [(sql, values)] = conn.asked
    assert "QUILL" not in sql and sql.count("%s") == 2 and values == (["QUILL'FERN", "QUILLFERNS"], f"^{ranking.AFTER_A_NAME}$")
