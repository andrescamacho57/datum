"""test_search.py: offline tests for src/datum/search.py, the search the web app uses.

Nothing here opens a database. The retrieve step is played by FakeBackend, which holds a few
invented companies in memory, and the rerank step, the match level, the evidence and the tie
count run for real. The Jaro-Winkler function is checked against scores captured from Snowflake
(tests/fixtures/search/jarowinkler_pairs.csv, with its origin in the README next to it).

Every company below is invented. Run from ~/datum:  pytest
"""

import csv                                  # reads the fixture of name pairs
from contextlib import contextmanager       # turns a function into something a `with` line can open
from dataclasses import replace             # a copy of a frozen dataclass with one field changed
from datetime import date, datetime, timedelta, timezone   # a company's dates and its UTC fetch time
from pathlib import Path                    # file paths

import pytest                               # the test runner; parametrize runs one test body over several cases

import report_fixtures as fx                # tests/report_fixtures.py: the real cases' rows
from datum.search import (
    ADDRESS_FETCH, CANDIDATE_POOL, COMPANY_COLUMNS, DIRECTIONS, HOME_UNIT_WORDS, IGNORED_STREET_WORDS, MOST_AT_AN_ADDRESS, OFFICE_UNIT_PATTERN, OFFICE_UNIT_WORDS, STREET_TYPES, SUFFIX_PATTERN,
    TRADE_NAME_COLUMNS, Company, FakeBackend, fits_but_for_the_apostrophe, PostgresBackend, signs_restored, TradeName,
    RANK_ORDER, address_search, best_trade_names, by_city_then_words, by_similarity_then_city, by_words_then_city, city_in_name, city_key, city_matches, company_from_row, evidence, fits_but_for_the_and, fits_the_typed_name, has_zip_code, holds_every_word, jaro_winkler_similarity, match_level, name_key, name_or_zip_code, name_similarity, rank, readings, same_name, search,
    search_kind, search_pool, shortlist, similarity_for_order, street_matches, street_parts, street_pieces, street_spellings, through_a_trade_name_alone, trade_name_evidence, trade_name_from_row, may_still_be_registered, typed_words, without_office_units, city_agrees_for_order, place_for_order, place_key, trade_place_agreement, trade_place_evidence, trade_zip_evidence, words_as_written,
    ACTIVE_FIRST_WITHIN, active_before_inactive, one_letter_apart, companies_that_go_by,
    TRADE_NAME_FIRST_WITHIN, typed_trade_names_first,
)
from datum import wording

PAIRS = Path(__file__).parent / "fixtures" / "search" / "jarowinkler_pairs.csv"
FETCHED = datetime(2026, 10, 22, 19, 31, 31, tzinfo=timezone.utc)


STILL_LISTED = (                            # the date test of the two trade-name queries, word for word (decision d51)
    "(expiration_date >= current_date or (select own.fetched_at < own.expiration_date + 1 from company_trade_names as own "
    "where own.document_number = narrow.document_number and own.registration_number = narrow.registration_number))"
)


def company(document_number, entity_name, city="JACKSONVILLE", status="A", address="1 INVENTED WAY"):
    """An invented company with the fields the search reads. The document numbers use a prefix (T) the state does not."""
    return Company(
        document_number=document_number, entity_name=entity_name, name_key=name_key(entity_name),
        status_code=status, filing_type="FLAL", file_date=date(2020, 1, 15),
        principal_address_1=address, principal_city=city, principal_state="FL", principal_zip="32256",
        published_on=date(2026, 10, 7), source_url="https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber",
        fetched_at=FETCHED, fetched_at_is_approximate=True,
    )


def read_pairs():
    with PAIRS.open(newline="") as handle:
        return [(row["left"], row["right"], int(row["snowflake_score"])) for row in csv.DictReader(handle)]


def test_the_fixture_has_every_pair():
    assert len(read_pairs()) == 61                                        # a fixture that lost rows would make the next test weaker without failing it


@pytest.mark.parametrize("left,right,snowflake_score", read_pairs())
def test_jaro_winkler_gives_the_score_snowflake_gives(left, right, snowflake_score):
    assert jaro_winkler_similarity(left, right) == snowflake_score


def test_jaro_winkler_details_each_have_a_pair_that_needs_them():
    # Each line fails if one detail of the function is changed. The expected numbers are Snowflake's, from the fixture.
    assert jaro_winkler_similarity("ABCDEF", "ABCXXX") == 66              # cut down, not rounded: the exact value is 66.67
    assert jaro_winkler_similarity("ABCDEF", "AXXXXX") == 44              # no bonus below 0.7: with the bonus it would be 50
    assert jaro_winkler_similarity("ABCDEF", "ABCDEX") == jaro_winkler_similarity("ABCDEX", "ABCDEF") == 93   # the bonus counts 4 letters, not 5
    assert jaro_winkler_similarity("acme roofing", "ACME ROOFING") == 100   # case does not count
    assert jaro_winkler_similarity("", "") == 0                           # two empty texts are not "the same name"
    assert jaro_winkler_similarity("A", "AB") == 85                       # exactly 0.85: floating-point arithmetic would give 84


def test_name_key_simplifies_a_name_the_way_the_mart_does():
    assert name_key("Acme, L.L.C.") == "ACME L L C"
    assert name_key("  ferguson   a/c & refrigeration ") == "FERGUSON A C REFRIGERATION"
    assert name_key("...") == ""


def test_rank_orders_by_similarity_then_city_then_document_number():
    pool = [
        company("T00000000003", "ACME ROOFING LLC", city="ORLANDO"),
        company("T00000000002", "ACME ROOFING LLC", city="JACKSONVILLE"),
        company("T00000000001", "ACME ROOFING LLC", city="ORLANDO"),
        company("T00000000004", "ACME ROOFING AND SIDING INC", city="JACKSONVILLE"),
        company("T00000000005", "ZEBRA PAINTING INC", city="JACKSONVILLE"),
    ]
    ranked = rank(pool, "acme roofing", city="jacksonville", order=by_similarity_then_city)   # search version 1's order, the app's until leg D3
    assert [c.company.document_number for c in ranked] == [
        "T00000000002",                                                   # same similarity as 1 and 3, and in the given city
        "T00000000001", "T00000000003",                                   # then the document number decides
        "T00000000004",                                                   # a lower similarity loses to all three, although its city matches
        "T00000000005",
    ]
    assert [c.similarity for c in ranked] == [95, 95, 95, 88, 56]
    assert [c.city_match for c in ranked] == [True, False, False, True, True]


def test_rank_orders_by_every_word_then_city_then_similarity_then_document_number():
    # Working rule S2, which leg D1 built and leg D3 switched on (Phase D rule S13). rank() is called with NO order here, so this
    # is the order the app uses, and the test fails if RANK_ORDER goes back to search version 1's. Each company below is placed by a
    # different part of the rule. Version 1's order (similarity first, the city only to break an exact tie) puts T3 and T4 above
    # T2, and T6 above all of them.
    pool = [
        company("T00000000004", "ACME ROOFING LLC", city="ORLANDO"),               # every word, another city, similarity 95
        company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"),          # every word, the city given, similarity 95
        company("T00000000003", "ACME ROOFING LLC", city="ORLANDO"),               # the same as T4: the document number decides
        company("T00000000002", "ACME ROOFING AND SIDING OF DUVAL INC", city="JACKSONVILLE"),   # every word, the city given, a long name: similarity 86
        company("T00000000006", "ACME ROOFINGS", city="ORLANDO"),                  # ROOFINGS is not the word ROOFING. Similarity 98, the highest here
        company("T00000000005", "ACME ROOFERS INC", city="JACKSONVILLE"),          # not every word, but the city given
    ]
    ranked = rank(pool, "acme roofing", city="jacksonville")
    assert ranked == rank(pool, "acme roofing", city="jacksonville", order=by_words_then_city)   # the app's order IS rule S2
    assert [c.company.document_number for c in ranked] == [
        "T00000000001",                                                   # 1 and 2: every word and the city. The higher similarity comes first
        "T00000000002",                                                   # the long name in the right city now beats the short names in Orlando
        "T00000000003", "T00000000004",                                   # every word, another city: equal in everything, so the document number decides
        "T00000000005",                                                   # not every word: the city given comes before ...
    ]
    assert rank(pool, "acme roofing", city="jacksonville", limit=None)[-1].company.document_number == "T00000000006"   # ... the highest similarity of all, which is last
    assert [c.every_word for c in ranked] == [True, True, True, True, False]
    assert [c.city_match for c in ranked] == [True, True, False, False, True]
    assert [c.similarity for c in ranked] == [95, 86, 95, 95, 92]
    assert [c.company.document_number for c in rank(pool, "acme roofing", city="jacksonville", order=by_similarity_then_city)][:2] == ["T00000000006", "T00000000001"]   # version 1's order, for contrast: the near-miss ROOFINGS first
    # The one variant rule S3 allows: the city before the words. T5, in the city without every word, moves above T3 and T4.
    swapped = rank(pool, "acme roofing", city="jacksonville", order=by_city_then_words)
    assert [c.company.document_number for c in swapped] == ["T00000000001", "T00000000002", "T00000000005", "T00000000003", "T00000000004"]


def test_a_long_legal_name_that_holds_the_typed_trade_name_ranks_above_a_shorter_namesake_elsewhere():
    # The shape of the failure Andres found on Nov 24, with invented companies: a short trade name and a city.
    pool = [
        company("T00000000001", "Q PIZZA WP LLC", city="WINTER PARK", status="I"),             # a short name: similarity first would put it on top
        company("T00000000002", "Q PIZZA DURBIN, LLC", city="SAINT JOHNS"),
        company("T00000000003", "Q PIZZA LAKE BUENA VISTA LLC", city="ORLANDO"),               # the one in the city given, with the longest name
    ]
    ranked = rank(pool, "Q Pizza", city="Orlando")                         # no order passed: the app's own, which since leg D3 is rule S2 (rule S13)
    assert [c.company.document_number for c in ranked] == ["T00000000003", "T00000000001", "T00000000002"]
    assert ranked[0].similarity < ranked[1].similarity and ranked[0].similarity < ranked[2].similarity   # it is first with the LOWEST similarity of the three
    # Status never outranks a clearly nearer name. With no city given, the inactive company keeps the place its name gives it, which is
    # first: its similarity is 90 and the next company's is 87, more than ACTIVE_FIRST_WITHIN apart.
    assert [c.company.document_number for c in rank(pool, "Q Pizza")] == ["T00000000001", "T00000000002", "T00000000003"]
    assert [c.company.document_number for c in rank(pool, "Q Pizza", city="Orlando", order=by_similarity_then_city)][0] == "T00000000001"   # version 1's order: the short name first, as on Nov 24
    active_twin = [company("T00000000001", "Q PIZZA WP LLC", status="I"), company("T00000000002", "Q PIZZA WP LLC", status="A")]
    assert [c.company.document_number for c in rank(active_twin, "Q Pizza")] == ["T00000000002", "T00000000001"]   # since Dec 17, 2026 the active twin comes first (question Q113). Until then the document number decided
    assert [c.company.document_number for c in rank(active_twin, "Q Pizza", order=by_similarity_then_city)] == ["T00000000001", "T00000000002"]   # version 1's order is kept as it was measured


Q_PIZZAS = [
    company("T00000000001", "Q PIZZA WP LLC", city="WINTER PARK", status="I"),                 # the shortest name: the highest similarity to "Q Pizza"
    company("T00000000002", "Q PIZZA DURBIN, LLC", city="SAINT JOHNS"),
    company("T00000000003", "Q PIZZA LAKE BUENA VISTA LLC", city="ORLANDO"),                   # the place is in its NAME, and its principal city is Orlando
    company("T00000000004", "Q PIZZA TAMPA LLC", city="TAMPA"),
]
# Invented companies in the shape of checked case 12. A contractor types the brand and the place the shop is in.


@pytest.mark.parametrize("business_name,city", [
    ("Q Pizza", "Lake Buena Vista"),                                      # the place read as the city: what the saved extraction of checked case 12 holds
    ("Q Pizza Lake Buena Vista", ""),                                     # the place left in the business name
    ("Q Pizza", "Buena Vista"),                                           # a third reading, which a live call returned on Nov 25, 2026, with the street "Lake"
])
def test_a_place_in_the_company_name_reaches_the_same_company_whichever_way_the_note_was_read(business_name, city):
    # Phase D rule S14 (leg D3). The extraction step read one note two ways on two calls, so the search has to put the same company
    # first for both. Before rule S14 the first reading failed: no principal city begins with "Lake Buena Vista", so nothing
    # agreed on the city, and the shortest name came first on similarity.
    ranked = rank(Q_PIZZAS, business_name, city=city)
    assert ranked[0].company.document_number == "T00000000003"
    if city:
        assert (ranked[0].city_match, ranked[0].city_in_name) == (False, True)   # its PRINCIPAL city does not agree. The place is in its name
        assert ranked[0].similarity < ranked[1].similarity                # and it is first although the next company's name is closer
        assert [c.city_in_name for c in ranked[1:]] == [False, False, False]
        without_the_rule = sorted(ranked, key=lambda c: (not c.every_word, not c.city_match, -c.similarity, c.company.document_number))   # rule S2 before rule S14
        assert without_the_rule[0].company.document_number == "T00000000001"   # the inactive namesake in Winter Park, as on Nov 24


def test_a_city_is_found_in_a_name_by_whole_words_and_legal_endings_are_not_a_place():
    assert city_in_name("Lake Buena Vista", "Q PIZZA LAKE BUENA VISTA LLC") is True
    assert city_in_name("lake  buena-vista", "Q PIZZA LAKE BUENA VISTA LLC") is True       # the city is simplified the way a name is
    assert city_in_name("Buena Vista Lake", "Q PIZZA LAKE BUENA VISTA LLC") is True        # every word, in any order: exactly what the reason says
    assert city_in_name("Lake Buena", "Q PIZZA LAKE BUENA VISTA LLC") is True              # a shorter place whose words are all there
    assert city_in_name("Lake Mary", "Q PIZZA LAKE BUENA VISTA LLC") is False              # one word missing
    assert city_in_name("Lakeland", "Q PIZZA LAKE BUENA VISTA LLC") is False               # LAKE is not the word LAKELAND
    assert city_in_name("", "Q PIZZA LAKE BUENA VISTA LLC") is False and city_in_name("  ", "Q PIZZA LLC") is False   # no city given: nothing is in the name
    assert city_in_name("Co", "ACME ROOFING CO") is False                 # a trailing legal ending is not a word of the name, so it is never a place
    # The principal city still counts on its own, and a company that has both is ordered as a company that has one.
    both, name_only, city_only, neither = rank([
        company("T00000000001", "ACME ROOFING OF TAMPA INC", city="TAMPA"), company("T00000000002", "ACME ROOFING OF TAMPA LLC", city="MIAMI"),
        company("T00000000003", "ACME ROOFING AND SIDING INC", city="TAMPA"), company("T00000000004", "ACME ROOFING AND SIDING LLC", city="MIAMI"),
    ], "acme roofing", city="tampa", limit=None)
    assert [(c.city_match, c.city_in_name) for c in (both, name_only, city_only, neither)] == [(True, True), (False, True), (True, False), (False, False)]
    assert by_words_then_city(name_only)[:2] == by_words_then_city(city_only)[:2] == by_words_then_city(both)[:2] == (False, 1)
    assert by_words_then_city(neither)[:2] == (False, 2)
    # Rule S14 amends step (2) of rule S2 and nothing else. The variant leg D1 measured and search version 1's order read the principal city alone.
    assert by_city_then_words(name_only)[:2] == (True, False) and by_city_then_words(city_only)[:2] == (False, False)
    assert by_similarity_then_city(name_only)[1] is True and by_similarity_then_city(city_only)[1] is False


def test_a_place_that_is_both_in_the_typed_name_and_read_as_the_city_stops_the_principal_city_breaking_the_tie():
    # Rule S14 as written, on a shape round 1 of the review pointed out. The saved extraction of checked case 5 has it: the place is
    # in the business name AND came back as the city. Then every company that holds the typed words also holds the city's words, so
    # all of them "agree on the city", and the principal city no longer tells them apart. Similarity decides. This test pins that
    # on purpose, so that a change is a decision and not an accident: whether it SHOULD be so is question Q59, and it is Andres's.
    pool = [
        company("T00000000001", "CORAL COVE HOMES OF NAPLES LLC", city="CORAL COVE"),   # the principal city IS the city given
        company("T00000000002", "CORAL COVE HOMES GROUP LLC", city="MIAMI"),            # another principal city, and a name a little closer
    ]
    in_the_city, elsewhere = pool
    ranked = rank(pool, "Coral Cove Homes", city="Coral Cove")
    assert [(c.every_word, c.city_match, c.city_in_name) for c in ranked] == [(True, False, True), (True, True, True)]
    assert ranked[0].company.document_number == "T00000000002" and ranked[0].similarity > ranked[1].similarity   # the closer name first, whatever its principal city
    assert rank(pool, "Coral Cove Homes", city="Coral Cove", order=by_city_then_words)[0].company.document_number == "T00000000001"   # the principal city alone would put this one first
    assert [match_level(c, city_given=True) for c in ranked] == ["Possible", "Likely"]   # the levels still read the principal city (rule S4)


def test_the_reason_about_a_place_in_the_name_is_given_only_when_it_applies_and_never_changes_the_level():
    # Rules S14 and S4. The line is one more reason for a company's PLACE. The level is worked out from the name and the principal city, as before.
    line = "every word of the city you gave is in the company's name"   # typed out, not read from wording.py
    in_name, elsewhere = rank(Q_PIZZAS[2:], "Q Pizza", city="Lake Buena Vista")
    assert evidence(in_name, city_given=True) == [
        "name is similar (85/100)", "principal city on record is ORLANDO, and that spelling does not begin with the city you gave", line, "ACTIVE"]
    assert line not in evidence(elsewhere, city_given=True)               # TAMPA: the place is not in its name
    assert line not in evidence(rank(Q_PIZZAS[2:], "Q Pizza")[0], city_given=False)   # no city given: nothing to find in a name
    assert match_level(in_name, city_given=True) == match_level(replace(in_name, city_in_name=False), city_given=True) == "Possible"   # the same level with and without it
    assert match_level(elsewhere, city_given=True) == "Possible"          # and the same level as a namesake whose name does not hold the place
    exact = rank([company("T00000000009", "Q PIZZA LAKE BUENA VISTA LLC", city="ORLANDO")], "Q Pizza Lake Buena Vista", city="Lake Buena Vista")[0]
    assert (exact.exact_name, exact.city_in_name, match_level(exact, city_given=True)) == (True, True, "Likely")   # the exact name in another principal city stays Likely, not Strong
    # A company whose principal city agrees AND whose name holds the place gets both lines, each saying what was compared.
    both = rank([company("T00000000008", "ACME ROOFING OF TAMPA INC", city="TAMPA")], "acme roofing", city="tampa")[0]
    assert evidence(both, city_given=True)[1:3] == ["principal city on record begins with the city you gave", line]


def test_every_word_compares_whole_words_and_leaves_legal_suffixes_out_of_both_names():
    assert holds_every_word("V PIZZA", "V PIZZA LAKE BUENA VISTA LLC") is True
    assert holds_every_word("V PIZZA", "VA PIZZA LLC") is False            # V is not the word VA
    assert holds_every_word("ACME ROOFING", "ACME ROOFINGS") is False     # nor is ROOFING the word ROOFINGS
    assert holds_every_word("PIZZA V", "V PIZZA DURBIN LLC") is True      # the order of the words does not count
    assert holds_every_word("ACME ROOFING INC", "ACME ROOFING LLC") is True   # INC and LLC are legal suffixes: neither is a word of the name
    assert holds_every_word("ACME CO ROOFING", "ACME ROOFING LLC") is False   # CO in the MIDDLE of what was typed is a word like any other
    assert holds_every_word("LLC", "ACME ROOFING LLC") is False and holds_every_word("LLC", "LLC") is True   # a name that is only a suffix keeps its word
    assert holds_every_word("", "ACME ROOFING LLC") is False              # nothing typed holds nothing
    one = rank([company("T00000000001", "ACME ROOFING LLC")], "acme roofing")[0]
    assert by_words_then_city(one) == (False, 2, False, -95, -95, "T00000000001") and by_city_then_words(one) == (True, False, -95, "T00000000001")   # the two sort keys themselves. Since leg F2 rule S2's key has two more parts: whether the company is there through a trade name alone, and the registered name's own similarity a second time
    assert by_similarity_then_city(one) == (-95, True, "T00000000001")     # search version 1's key, kept for the evaluation
    assert RANK_ORDER is by_words_then_city                               # Phase D rule S13: the app's order is rule S2


def test_a_typed_and_or_the_is_not_a_word_the_company_name_must_hold():
    # The review of Nov 26, 2026, with invented companies. name_key() turns "&" into a space, so "A&B" never holds a typed AND, and a
    # registered name often has no THE. Because the every-word test comes before the city, each pool below put the name that spells
    # the word out first, in another city, until typed_words() left AND and THE out of the test.
    and_pool = [
        company("T00000000001", "ALPHA AND BRAVO ROOFING A B HOLDINGS OF NORTH FLORIDA INC", city="OCALA"),   # spells out AND, elsewhere
        company("T00000000002", "A&B ROOFING LLC", city="TAMPA"),                                            # the company meant, in the city given
    ]
    assert rank(and_pool, "A and B Roofing", city="Tampa")[0].company.document_number == "T00000000002"
    the_pool = [
        company("T00000000003", "THE ACME GROUP OF NORTH FLORIDA INC", city="OCALA"),                      # spells out THE, elsewhere
        company("T00000000004", "ACME GROUP LLC", city="JACKSONVILLE"),                                     # the company meant, in the city given
    ]
    assert rank(the_pool, "The Acme Group", city="Jacksonville")[0].company.document_number == "T00000000004"
    assert holds_every_word("A AND B ROOFING", "A B ROOFING LLC") and holds_every_word("THE ACME GROUP", "ACME GROUP LLC")
    assert not holds_every_word("THE ACME GROUP", "ACME LLC")                # leaving THE out does not drop the other words
    assert typed_words("BANK OF THE WEST INC") == ["BANK", "OF", "WEST"]      # anywhere in the name, and the legal suffix goes too
    assert typed_words("THE AND") == ["THE", "AND"]                          # nothing else typed: the words are kept, as a lone legal suffix is
    conn = RecordingConnection()
    PostgresBackend(conn).nearest("A AND B ROOFING LLC", 200)
    assert conn.asked[-1][1]["words"] == ["A", "B", "ROOFING"]              # the query's every-word term reads the same words
    assert conn.asked[-1][1]["key"] == "A AND B ROOFING"                     # and the nearness to the typed name still reads all of it


def test_a_typed_the_or_and_no_longer_keeps_an_exact_name_above_a_near_name_that_lacks_it():
    # The cost of question Q63, found by the High-tier review of its fix on Nov 26, 2026, with invented companies. With AND and THE
    # left out of the every-word test, a near name that lacks the typed word joins the exact name in the first group, and with no city
    # the similarity decides, which counts the legal ending. This pins what the code does today, so that a change is a decision:
    # Andres answered question Q64 on Nov 27, 2026: keep this order until a checked case shows the problem. On Dec 24, 2026 he answered
    # Q152 for AND: it is the same word as "&", so the second pair below is two companies of one name. THE stays as it was.
    pool = [
        company("T00000000005", "LORDS OF THE LAWN L.L.C."),                # the exact name, legal ending aside
        company("T00000000006", "LORDS OF LAWN"),                           # a near name that lacks the typed THE
    ]
    ranked = rank(pool, "Lords of the Lawn")
    assert [c.company.document_number for c in ranked] == ["T00000000006", "T00000000005"]
    assert [(c.every_word, c.exact_name, match_level(c, city_given=False)) for c in ranked] == [(True, False, "Possible"), (True, True, "Strong")]
    assert ranked[0].similarity > ranked[1].similarity                      # the near name is first by similarity alone
    and_pool = [
        company("T00000000007", "GATOR HEATING AND AIR CORPORATION"),       # the exact name, legal ending aside
        company("T00000000008", "GATOR HEATING & AIR INC"),                 # the same name with "&", and a shorter legal ending
    ]
    ranked = rank(and_pool, "Gator Heating and Air")
    assert [c.company.document_number for c in ranked] == ["T00000000008", "T00000000007"]
    assert [(c.every_word, c.exact_name, match_level(c, city_given=False)) for c in ranked] == [(True, True, "Strong"), (True, True, "Strong")]


def test_city_is_a_tie_break_and_never_a_filter():
    pool = [company("T00000000001", "ACME ROOFING LLC", city="TAMPA")]
    (only,) = rank(pool, "acme roofing", city="jacksonville")             # the company in another city is still returned
    assert only.city_match is False
    assert rank(pool, "acme roofing")[0].city_match is False              # no city given: nothing can match it


def test_city_matches_on_the_start_of_the_registered_city():
    pool = [company("T00000000001", "HUGHES FINANCIAL PARTNERS INC", city="Ponte Vedra Beach")]
    assert rank(pool, "hughes financial", city="ponte vedra")[0].city_match is True
    assert rank(pool, "hughes financial", city="vedra")[0].city_match is False
    assert rank([company("T00000000002", "X LLC", city=None)], "x", city="tampa")[0].city_match is False   # a company with no city on record


@pytest.mark.parametrize("given", ["St. Augustine", "ST AUGUSTINE", "Saint Augustine", "st augustine", "St.Augustine", "saint aug"])
@pytest.mark.parametrize("on_record", ["ST AUGUSTINE", "ST. AUGUSTINE", "SAINT AUGUSTINE", "ST  AUGUSTINE"])
def test_st_and_saint_are_one_word_in_a_city_and_punctuation_is_read_as_a_space(given, on_record):
    # Question Q41, answered by Andres: St, St. and Saint count as one word in a city. Before it, the full stop alone made the
    # right company drop from Strong to Likely.
    found = rank([company("T00000000001", "INVENTED MARINE LLC", city=on_record)], "invented marine", city=given)[0]
    assert found.city_match is True and match_level(found, city_given=True) == "Strong"


@pytest.mark.parametrize("given, on_record, agrees", [
    ("port st. lucie", "PORT SAINT LUCIE", True),            # Saint in the middle of a city
    ("Winter-Park", "WINTER PARK", True),                   # any punctuation is read as a space
    ("fort lauderdale", "FORT  LAUDERDALE", True),          # compared as words, so two spaces are one
    ("ponte vedra", "PONTE VEDRA BEACH", True),             # the start of the city still counts, as before
    ("ponte ved", "PONTE VEDRA BEACH", True),               # and so does the start of a word
    ("st augustine", "AUGUSTINE", False),                   # Saint is a word of the city, not one to leave out
    ("augustine", "ST AUGUSTINE", False),
    ("st", "STUART", True),                                 # the spelling as it stands still counts, so nothing that agreed before stops agreeing
    ("st", "SAINT JOHNS", True),                            # and ST is also Saint
    ("port st", "PORT ST LUCIE", True),
    ("stuart", "STUART", True),
    ("winterpark", "WINTER PARK", False),                   # punctuation is read as a space, never as nothing
    ("Miamí", "MIAMI BEACH", False),                        # a letter with an accent is a letter: the word is not cut at it
    ("Miamí", "MIAMÍ", True),
    ("Kissimmeé", "KISSIMMEE", False),                      # and it is not the same letter without the accent, as before
    ("São José", "SÃO JOSÉ", True),
    ("sainte", "SAINT AUGUSTINE", False),                   # only ST and SAINT are the same word
    ("street", "ST AUGUSTINE", False),
    (" . ", "ST AUGUSTINE", False),                         # punctuation alone is no city
    ("st augustine", None, False),                          # a company with no city on record
])
def test_the_city_comparison_as_question_q41_left_it(given, on_record, agrees):
    assert city_matches(given, on_record) is agrees


def test_a_city_key_is_capitals_with_one_space_between_words_and_one_spelling_of_saint():
    assert [city_key(text) for text in ("St. Augustine", " saint   augustine ", "ST.AUGUSTINE")] == ["SAINT AUGUSTINE"] * 3
    assert city_key("Port St. Lucie") == "PORT SAINT LUCIE" and city_key("Stuart") == "STUART" and city_key(" . ") == ""
    assert city_key("Miamí") == "MIAMÍ" and city_key("o'brien-park") == "O BRIEN PARK"   # an accent stays, and any punctuation is a space
    assert city_key("Route 1a") == "ROUTE 1A" and city_key("29 Palms") == "29 PALMS"      # a digit is kept, and it does not cut a word


def test_the_short_way_to_a_city_key_gives_what_the_long_way_gives():
    # A town of letters and spaces alone is not read letter by letter. Fails if the two ways part, for a space of another kind, a digit or an empty text.
    for text in ("Fort  Lauderdale", " ocala ", "", "  ", "ST\tJOHNS", "ST\u00a0JOHNS", "29 Palms", "Straße", "O'Brien", "Miamí", "st. pete"):
        letter_by_letter = "".join(letter if letter.isalnum() else " " for letter in text.upper()).split()
        assert city_key(text) == " ".join("SAINT" if word in ("ST", "SAINT") else word for word in letter_by_letter), repr(text)


def test_no_city_that_agreed_before_question_q41_stops_agreeing():
    # The comparison used to be: the record's city, in capitals, begins with what was typed. That reading still counts on its
    # own, so the new one can only add matches. Every pair below agreed before the change.
    for given, on_record in [("st", "STUART"), ("st", "STARKE"), ("ste", "STE GENEVIEVE"), ("st.", "ST. AUGUSTINE"), ("ponte vedra", "PONTE VEDRA BEACH"),
                             ("fort  l", "FORT  LAUDERDALE"), ("o'", "O'BRIEN"), ("MIAMÍ", "miamí beach"), ("st aug", "ST AUGUSTINE")]:
        assert on_record.upper().startswith(given.strip().upper())        # the old rule, written out, so the list cannot hold a pair it did not match
        assert city_matches(given, on_record) is True, (given, on_record)


def test_the_reason_beside_a_city_is_true_for_the_cases_question_q41_changed():
    # What a page says beside the comparison, for the pairs that changed. "Begins with the city you gave" now also stands beside
    # a record spelled another way (question Q41's decision 2 in the pull request: the sentence is Andres's to reword).
    def reasons(given, on_record):
        return evidence(rank([company("T00000000001", "INVENTED MARINE LLC", city=on_record)], "invented marine", city=given)[0], city_given=True)
    for given, on_record in [("Saint Augustine", "ST. AUGUSTINE"), ("St. Augustine", "SAINT AUGUSTINE"), ("Fort Lauderdale", "FORT  LAUDERDALE"), ("st", "STUART")]:
        assert reasons(given, on_record)[1] == "principal city on record begins with the city you gave", (given, on_record)
    # The other sentence is said only when neither reading agrees, so "that spelling does not begin with" stays true of the spelling shown.
    assert reasons("augustine", "ST AUGUSTINE")[1] == "principal city on record is ST AUGUSTINE, and that spelling does not begin with the city you gave"
    assert reasons("Miamí", "MIAMI BEACH")[1] == "principal city on record is MIAMI BEACH, and that spelling does not begin with the city you gave"


def test_a_city_in_a_companys_name_reads_st_and_saint_as_one_word():
    # Rule S14 looks for the city's words in a company's NAME. Question Q41's answer holds there too, on both sides.
    assert city_in_name("Saint Augustine", name_key("ST AUGUSTINE ROOFING LLC")) is True
    assert city_in_name("St. Augustine", name_key("SAINT AUGUSTINE ROOFING LLC")) is True
    assert city_in_name("St Augustine", name_key("ST AUGUSTINE ROOFING LLC")) is True     # as before
    assert city_in_name("Saint Augustine", name_key("AUGUSTINE ROOFING LLC")) is False   # Saint is a word that has to be there
    assert city_in_name("Saint Cloud", name_key("MAIN STREET CLOUD CAFE LLC")) is False  # STREET is not Saint
    # The cost of reading ST as Saint in a name, pinned so that changing it is a decision (question Q102): a name's ST can be a street,
    # and such a name then counts as holding the city. "St Marks" already did this before the change. "Saint Marks" is what is new.
    assert city_in_name("Saint Marks", name_key("12 E MARKS ST LLC")) is True and city_in_name("St Marks", name_key("12 E MARKS ST LLC")) is True


def test_the_address_search_reads_a_city_the_same_way():
    # The search by address filters by the city with the same function, so "St. Augustine" must find a company on record in ST AUGUSTINE.
    backend = FakeBackend([company("T00000000001", "INVENTED MARINE LLC", city="ST AUGUSTINE", address="12 INVENTED WAY")])
    assert [c.document_number for c in address_search(backend, "12 invented way", "St. Augustine").active] == ["T00000000001"]
    assert address_search(backend, "12 invented way", "Saint Johns").active == ()


def test_rank_keeps_the_best_five():
    pool = [company(f"T0000000000{n}", "ACME ROOFING LLC") for n in range(9)]
    assert len(rank(pool, "acme roofing")) == 5
    assert len(rank(pool, "acme roofing", limit=3)) == 3


def test_exact_name_ignores_trailing_legal_suffixes_on_both_sides():
    pool = [
        company("T00000000001", "SADLER HOLDINGS, INC."),
        company("T00000000002", "SADLER HOLDINGS GROUP, INC."),
        company("T00000000003", "SADLER HOLDINGS CO., L.L.C."),
    ]
    by_number = {c.company.document_number: c for c in rank(pool, "Sadler Holdings Inc")}
    assert by_number["T00000000001"].exact_name is True
    assert by_number["T00000000002"].exact_name is False                  # GROUP is part of the name, not a legal suffix
    assert by_number["T00000000003"].exact_name is True                   # CO and L L C are both removed
    # What wording.NAME_IGNORING tells a contractor has to be what happens here, both ways.
    spaced = {c.company.document_number: c for c in rank([company("T00000000004", "A.B.C. ROOFING, LLC"), company("T00000000005", "ABC ROOFING LLC")], "a b c roofing")}
    assert spaced["T00000000004"].exact_name is True                      # capitals ignored, and each full stop read as a space
    assert spaced["T00000000005"].exact_name is False                     # A B C is not ABC: a space is kept, it is not ignored


def test_a_city_is_compared_by_its_spelling_and_the_reason_says_so():
    # "Jville" against JACKSONVILLE: a nickname the comparison does not know, so it fails. The reason may not then say the company is in
    # another city. Until question Q41 was built this test used "St. Augustine" against ST AUGUSTINE, which now agree.
    found = rank([company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE")], "Acme Roofing", "Jville")[0]
    assert found.city_match is False
    reasons = evidence(found, city_given=True)
    assert reasons[1] == "principal city on record is JACKSONVILLE, and that spelling does not begin with the city you gave"
    assert not [reason for reason in reasons if "not the city you gave" in reason]


def test_search_asks_the_backend_for_a_pool_and_reranks_it():
    backend = FakeBackend([company("T00000000002", "ZEBRA PAINTING INC"), company("T00000000001", "ACME ROOFING LLC")])
    found = search(backend, "Acme Roofing")
    assert backend.calls == [("ACME ROOFING", CANDIDATE_POOL)]            # the simplified name, and the pool size
    assert [c.company.document_number for c in found] == ["T00000000001", "T00000000002"]   # the backend's order does not survive the rerank


def test_a_name_with_nothing_to_search_for_returns_nothing_and_asks_nobody():
    backend = FakeBackend([company("T00000000001", "ACME ROOFING LLC")])
    assert search(backend, " ... ") == []
    assert backend.calls == []                                            # an empty key would match the whole table


def test_match_level_follows_the_three_rules():
    # Working rule S4: a level never depends on the order of the candidates. These are the four companies and the five expected
    # levels this test has had since leg C2. They are looked up by document number, so the test holds under any order, and the
    # last lines run it under rule S2 and its variant too.
    by_number = {c.company.document_number: c for c in rank([
        company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"),
        company("T00000000002", "ACME ROOFING INC", city="TAMPA"),
        company("T00000000003", "ACME ROOFING AND SIDING INC", city="JACKSONVILLE"),
        company("T00000000004", "ACME ROOFERS OF TAMPA INC", city="TAMPA"),
    ], "acme roofing", city="jacksonville")}
    exact_in_city, exact_elsewhere, similar_in_city, similar_elsewhere = (by_number[f"T0000000000{n}"] for n in (1, 2, 3, 4))
    assert (exact_in_city.exact_name, exact_elsewhere.exact_name, similar_in_city.exact_name, similar_elsewhere.exact_name) == (True, True, False, False)
    assert match_level(exact_in_city, city_given=True) == "Strong"        # the same name and the city agrees
    assert match_level(exact_elsewhere, city_given=True) == "Likely"      # the same name, another city
    assert match_level(similar_in_city, city_given=True) == "Likely"      # a similar name, the right city
    assert match_level(similar_elsewhere, city_given=True) == "Possible"  # only a similar name
    assert match_level(exact_elsewhere, city_given=False) == "Strong"     # no city was given, so there is no city to disagree
    # Holding every typed word is a reason for a company's PLACE and never for its level. This company holds both words, is in
    # another city and has a longer name, and it is still only Possible.
    longer = rank([company("T00000000005", "ACME ROOFING AND SIDING INC", city="TAMPA")], "acme roofing", city="jacksonville")[0]
    assert longer.every_word is True and match_level(longer, city_given=True) == "Possible"
    # Nor is a place in the name (rule S14): this company is moved up the list by it, and its level is still Possible.
    place_in_name = rank([company("T00000000006", "ACME ROOFING OF JACKSONVILLE INC", city="TAMPA")], "acme roofing", city="jacksonville")[0]
    assert place_in_name.city_in_name is True and match_level(place_in_name, city_given=True) == "Possible"
    for order in (by_words_then_city, by_city_then_words):
        again = {c.company.document_number: match_level(c, city_given=True) for c in rank([
            company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"), company("T00000000002", "ACME ROOFING INC", city="TAMPA"),
            company("T00000000003", "ACME ROOFING AND SIDING INC", city="JACKSONVILLE"), company("T00000000004", "ACME ROOFERS OF TAMPA INC", city="TAMPA"),
        ], "acme roofing", city="jacksonville", order=order)}
        assert again == {"T00000000001": "Strong", "T00000000002": "Likely", "T00000000003": "Likely", "T00000000004": "Possible"}


def test_evidence_says_what_the_level_rests_on():
    exact, similar = rank([
        company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"),
        company("T00000000002", "ACME ROOFING AND SIDING INC", city="TAMPA"),
    ], "acme roofing", city="jacksonville")
    assert evidence(exact, city_given=True) == ["name matches (ignoring capitals and legal endings such as LLC, INC or CORP, counting the word AND and the sign & as the same, and JOE'S and JOES too, and reading anything else that is not a letter A to Z or a digit as a space)", "principal city on record begins with the city you gave", "ACTIVE"]
    assert evidence(similar, city_given=True) == ["name is similar (88/100)", "principal city on record is TAMPA, and that spelling does not begin with the city you gave", "ACTIVE"]
    assert evidence(similar, city_given=False) == ["name is similar (88/100)", "ACTIVE"]   # no city given: the city is not mentioned


def test_evidence_ends_with_the_status_of_an_active_company_and_never_guesses_one():
    active, inactive, unknown = (
        rank([company("T00000000001", "ACME ROOFING LLC", status=status)], "acme roofing")[0] for status in ("A", "I", None)
    )
    assert evidence(active, city_given=False)[-1] == "ACTIVE"
    assert evidence(inactive, city_given=False)[-1] == "INACTIVE with the state"   # as it has been since October: a report's line and the terminal's question keep it
    assert evidence(unknown, city_given=False)[-1] == "status not on record"   # a missing status is not "inactive" (CLAUDE.md rule 3)
    # Working rule S10 (leg D2): a SHORTLIST marks an inactive company beside its name, and so asks for the reasons without that status.
    reasons = evidence(inactive, city_given=False, status_marked=True)
    assert len(reasons) == 1 and reasons[0].startswith("name matches (") and not [reason for reason in reasons if "nactive" in reason or "NACTIVE" in reason]
    assert len(evidence(inactive, city_given=True, status_marked=True)) == 2   # the name and the city, and no status
    assert evidence(active, city_given=False, status_marked=True)[-1] == "ACTIVE"   # only an INACTIVE company's status is left out: nothing marks the others
    assert evidence(unknown, city_given=False, status_marked=True)[-1] == "status not on record"


def test_evidence_does_not_print_a_missing_city():
    (no_city,) = rank([company("T00000000001", "ACME ROOFING LLC", city=None)], "acme roofing", city="tampa")
    assert evidence(no_city, city_given=True)[1] == "no principal city on record for this company"


def test_a_tie_at_the_top_level_is_counted():
    # Working rule W7: when more than one company shares the top level, the shortlist has to say so.
    ranked = rank([
        company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"),
        company("T00000000002", "ACME ROOFING INC", city="TAMPA"),
        company("T00000000003", "ACME ROOFING AND SIDING INC", city="TAMPA"),
    ], "acme roofing")
    listed = shortlist(ranked, city_given=False)
    assert listed.levels == ("Strong", "Strong", "Possible")
    assert listed.tied_at_top == 2                                        # two companies are equally good answers


def test_an_exact_name_company_that_misses_the_list_is_still_counted_in_the_tie():
    # The first review round of leg C2 found this case. Five other companies outrank a second exact-name company, so it is not
    # among the five shown, and a count over those five alone would report no tie. All seven hold both typed words and are in the
    # city given, so rule S2 orders them by similarity, as search version 1 did.
    backend = FakeBackend([
        company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"),           # exact name, similarity 95: fifth by rank
        company("T00000000002", "ACME ROOFING CORPORATION", city="JACKSONVILLE"),   # exact name, similarity 90: sixth by rank
        company("T00000000003", "ACME ROOFING 3", city="JACKSONVILLE"),             # 97
        company("T00000000004", "ACME ROOFING 1", city="JACKSONVILLE"),             # 97
        company("T00000000005", "ACME ROOFING 2", city="JACKSONVILLE"),             # 97
        company("T00000000006", "ACME ROOFING FL", city="JACKSONVILLE"),            # 96
    ])
    listed = shortlist(search_pool(backend, "Acme Roofing", city="Jacksonville"), city_given=True)
    assert (listed.top_level, listed.tied_at_top, listed.tied_not_shown) == ("Strong", 2, 1)   # two share the name and city, and one is not listed
    assert listed.levels == ("Likely", "Likely", "Likely", "Likely", "Strong")   # rank order (rule S12): the exact name is fifth, and it is shown fifth
    assert listed.candidates[-1].company.document_number == "T00000000001" and listed.lower_level_above_higher is True
    assert [c.company.document_number for c in listed.not_shown] == ["T00000000002"]


def test_the_shortlist_shows_exactly_the_five_the_evaluation_scores():
    # The second review round of leg C2 found that levelling the whole pool let weak names in the right city push out better-ranked
    # companies. Nobody is brought in from further down the pool: the list is the first five by rank, in that order (rule S12).
    backend = FakeBackend(
        [company(f"T0000000001{n}", f"ACME ROOFING {n}", city="TAMPA") for n in range(4)]          # both typed words, another city: Possible
        + [company(f"T0000000002{n}", f"ACME ROOFERS OF JAX {n}", city="JACKSONVILLE") for n in range(6)]   # weaker names, right city: Likely
    )
    scored = search(backend, "Acme Roofing", city="Jacksonville")
    listed = shortlist(search_pool(backend, "Acme Roofing", city="Jacksonville"), city_given=True)
    assert [c.company.document_number for c in listed.candidates] == [c.company.document_number for c in scored]   # the same five, in the same order
    assert listed.levels == ("Possible", "Possible", "Possible", "Possible", "Likely")   # one Likely company fits. The other five do not push anybody out
    assert (listed.top_level, listed.tied_at_top, listed.tied_not_shown) == ("Likely", 1, 0)


def test_a_tie_below_strong_is_counted_among_the_candidates_shown_only():
    # With no exact-name match, a count over the whole pool would be the size of the pool, which says nothing about the companies.
    pool = rank([company(f"T00000000{n:03d}", f"ACME ROOFERS {n}") for n in range(40)], "acme roofing", limit=None)
    listed = shortlist(pool, city_given=False)
    assert (listed.top_level, listed.tied_at_top, listed.tied_not_shown) == ("Possible", 5, 0)


def test_a_tie_wider_than_the_shortlist_is_counted_in_full():
    pool = rank([company(f"T0000000000{n}", "ACME ROOFING LLC") for n in range(8)], "acme roofing", limit=None)
    listed = shortlist(pool, city_given=False)
    assert len(listed.candidates) == 5
    assert (listed.tied_at_top, listed.tied_not_shown) == (8, 3)          # five are shown, all eight are counted, three are not listed


def test_an_exact_name_company_outside_the_list_makes_the_top_level_strong_even_when_none_is_shown():
    backend = FakeBackend(
        [company(f"T0000000001{n}", f"ACME ROOFING {n}", city="TAMPA") for n in range(5)]          # 97 each: the five shown
        + [company("T00000000001", "ACME ROOFING CORPORATION", city="TAMPA")]                      # exact name, 90: sixth
    )
    listed = shortlist(search_pool(backend, "Acme Roofing"), city_given=False)
    assert listed.levels == ("Possible",) * 5
    assert (listed.top_level, listed.tied_at_top, listed.tied_not_shown) == ("Strong", 1, 1)
    (unlisted,) = listed.not_shown                                        # the company itself is carried, not only a count of it
    assert unlisted.company.document_number == "T00000000001"
    assert unlisted.company.source_url.startswith("https://") and unlisted.company.fetched_at == FETCHED   # so a page can name it AND cite it


def test_every_company_counted_in_a_tie_can_be_reached_from_the_shortlist():
    # The third review round found that the count covered companies the shortlist did not hold: a number with no source behind it.
    pool = rank([company(f"T0000000000{n}", "ACME ROOFING LLC") for n in range(8)], "acme roofing", limit=None)
    listed = shortlist(pool, city_given=False)
    strong_shown = [c for c, level in zip(listed.candidates, listed.levels) if level == listed.top_level]
    reachable = {c.company.document_number for c in strong_shown} | {c.company.document_number for c in listed.not_shown}
    assert len(reachable) == listed.tied_at_top == 8
    assert [c.company.document_number for c in listed.not_shown] == ["T00000000005", "T00000000006", "T00000000007"]   # in rank order


def test_one_candidate_at_the_top_level_is_not_a_tie():
    ranked = rank([
        company("T00000000001", "ACME ROOFING LLC", city="JACKSONVILLE"),
        company("T00000000002", "ACME ROOFING INC", city="TAMPA"),
    ], "acme roofing", city="jacksonville")
    listed = shortlist(ranked, city_given=True)
    assert listed.levels == ("Strong", "Likely")
    assert listed.tied_at_top == 1


def test_a_tie_among_possible_matches_is_still_a_tie():
    ranked = rank([company("T00000000001", "ACME ROOFERS INC"), company("T00000000002", "ACME ROOFS INC")], "acme roofing")
    assert shortlist(ranked, city_given=False).tied_at_top == 2           # the best level present is Possible, and two share it


def test_the_shortlist_shows_its_companies_in_rank_order_each_with_its_level():
    # Phase D rule S12 (leg D3). Until then the five were re-sorted with the best level first, so this list read T3, T1, T2 and the
    # company at the top of a page was not always the first by rank. This test fails on that order.
    ranked = rank([
        company("T00000000001", "ACME ROOFING AND SIDING INC", city="JACKSONVILLE"),   # similarity 88, right city: Likely
        company("T00000000002", "ACME ROOFINGS", city="TAMPA"),                        # similarity 98, wrong city: Possible
        company("T00000000003", "ACME ROOFING LLC", city="TAMPA"),                     # similarity 95, exact name, wrong city: Likely
    ], "acme roofing", city="jacksonville", order=by_similarity_then_city)
    assert [c.company.document_number for c in ranked] == ["T00000000002", "T00000000003", "T00000000001"]   # rank order: by similarity
    listed = shortlist(ranked, city_given=True)
    assert [c.company.document_number for c in listed.candidates] == ["T00000000002", "T00000000003", "T00000000001"]   # the same order on the list
    assert listed.levels == ("Possible", "Likely", "Likely")              # each company keeps its own level beside it
    assert (listed.top_level, listed.tied_at_top) == ("Likely", 2)        # the BEST level on the list, and not the first card's
    assert listed.lower_level_above_higher is True                        # a Possible stands above a Likely, so a page says the list is in search order
    in_level_order = shortlist(ranked[1:], city_given=True)               # Likely, Likely: nothing stands above a better level
    assert in_level_order.levels == ("Likely", "Likely") and in_level_order.lower_level_above_higher is False
    # The first card can already have the best level and the list still be out of order further down. Round 1 of the review found
    # that no test had such a list, so a rule that looked only at the first card passed them all.
    second_out_of_place = shortlist([ranked[1], ranked[0], ranked[2]], city_given=True)
    assert second_out_of_place.levels == ("Likely", "Possible", "Likely") and second_out_of_place.lower_level_above_higher is True
    assert shortlist([ranked[1], ranked[2], ranked[0]], city_given=True).lower_level_above_higher is False   # Likely, Likely, Possible: best to worst


FIVE_OUT_OF_LEVEL_ORDER = [
    company("T00000000001", "ACME ROOFING AND SIDING INC", city="TAMPA"),          # holds every typed word, another city, similarity 88: Possible
    company("T00000000002", "ACME ROOFERS INC", city="JACKSONVILLE"),              # a near-miss name in the city given, 92: Likely
    company("T00000000003", "ACME ROOFER INC", city="JACKSONVILLE"),               # the same, 93: Likely
    company("T00000000004", "ACME ROOFINGS", city="TAMPA"),                        # a near-miss name elsewhere, 98: Possible
    company("T00000000005", "ACME ROOFERS OF TAMPA INC", city="TAMPA"),            # a near-miss name elsewhere, 82: Possible
]
# Five invented companies whose levels come out Possible, Likely, Likely, Possible, Possible in rank order, typed as "acme roofing" in
# Jacksonville. They do so under BOTH orders, with a different company on top: by similarity T4 (98) leads, and under rule S2 T1
# leads, because it is the only one that holds both typed words.


@pytest.mark.parametrize("order,first", [(by_similarity_then_city, "T00000000004"), (by_words_then_city, "T00000000001")])
def test_a_tie_reads_the_best_level_on_the_list_when_a_lower_level_is_shown_first(order, first):
    # Rule S12 keeps rule W7's count: with no Strong company anywhere, the tie is counted at the best level AMONG THE FIVE. The first
    # card here is Possible. A count that read the first card's level would say "3 companies ... at the level Possible".
    pool = rank(FIVE_OUT_OF_LEVEL_ORDER, "acme roofing", city="jacksonville", limit=None, order=order)
    listed = shortlist(pool, city_given=True)
    assert listed.candidates[0].company.document_number == first
    assert listed.levels == ("Possible", "Likely", "Likely", "Possible", "Possible")
    assert (listed.top_level, listed.tied_at_top, listed.tied_not_shown) == ("Likely", 2, 0)
    assert listed.lower_level_above_higher is True


def test_an_empty_shortlist_has_no_tie():
    empty = shortlist([], city_given=False)
    assert (empty.candidates, empty.top_level, empty.tied_at_top, empty.not_shown) == ((), None, 0, ())


def test_the_postgres_query_sends_what_was_typed_as_a_value_never_as_sql():
    # Nothing typed by a contractor may be pasted into the SQL text. The query holds four placeholders and no other gap. Its only
    # quotes are the three fixed pairs of rule S11's term: one holds nothing and two hold a single space.
    sql = PostgresBackend.NEAREST_SQL
    assert [sql.count(f"%({name})s") for name in ("key", "suffixes", "words", "limit")] == [2, 1, 2, 1]
    assert sql.count("%(") == 6 and "{" not in sql                        # no placeholder besides those six uses, and no gap left by an f-string
    assert sql.count("'") == 6 and sql.count("' ') @>") == 2 and "%(suffixes)s, '')" in sql


def test_the_postgres_query_finds_names_in_the_narrow_table_and_reads_every_company_from_company_search():
    # The narrow table has no source address and no fetch time, so nothing a Company holds may be read from it.
    sql = PostgresBackend.NEAREST_SQL
    subquery = sql[sql.index("(select"):sql.index(") as nearest")]
    assert subquery.startswith("(select document_number from company_search_names where %(key)s <%% name_key ")   # only the number leaves the narrow table
    assert subquery.endswith("limit %(limit)s")                           # the pool is cut BEFORE the join, so at most `limit` full rows are fetched
    assert sql.endswith(") as nearest join company_search as c using (document_number)")
    selected = sql[len("select "):sql.index(" from (")].split(", ")
    assert selected == ["c." + column for column in COMPANY_COLUMNS]      # every field, source_url and fetched_at included, comes from company_search


def test_the_first_step_keeps_the_names_that_hold_every_typed_word_before_the_nearest_names():
    # Phase D rule S11 (leg D3). The rule lives in the query, and no offline test can RUN a query, so its text is pinned word for
    # word, as the address query's is. Before leg D3 the ORDER BY began with the trigram distance, and this test fails on that text.
    # What the term DOES is measured on the real data in the leg report: it brought checked case 11's company from "not among 200" to 17th.
    sql = PostgresBackend.NEAREST_SQL
    assert sql == (
        "select " + ", ".join("c." + column for column in COMPANY_COLUMNS) + " "
        "from (select document_number from company_search_names "
        "where %(key)s <%% name_key "
        "order by not (case when string_to_array(name_key, ' ') @> %(words)s::text[] "
        "then string_to_array(regexp_replace(name_key, %(suffixes)s, ''), ' ') @> %(words)s::text[] "
        "else false end), "
        "name_key <-> %(key)s, document_number "
        "limit %(limit)s) as nearest "
        "join company_search as c using (document_number)"
    )
    # Reading the pinned text: the every-word term comes first, THEN the nearest names, then a fixed order. Inside the term, the
    # answer is the test on the name WITHOUT its legal endings. The cheaper test on the whole name stands in front of it only so
    # that the pattern match runs on few names, and "else false" is right because a name that fails the first fails the second.
    # The two values the term reads are the ones holds_every_word() compares: the typed words with the legal endings, AND and THE left out, and
    # the one list of legal endings. A name that is nothing but a legal ending keeps its word, as it does in holds_every_word().
    conn = RecordingConnection()
    backend = PostgresBackend(conn)
    backend.nearest("V PIZZA LLC", 200)
    assert conn.asked[-1][1] == {"key": "V PIZZA", "limit": 200, "words": ["V", "PIZZA"], "suffixes": SUFFIX_PATTERN.pattern}
    backend.nearest("LLC", 200)
    assert conn.asked[-1][1]["words"] == ["LLC"]
    assert holds_every_word("V PIZZA LLC", "V PIZZA LAKE BUENA VISTA LLC") and not holds_every_word("V PIZZA LLC", "PIZZA QVILLA INC")   # the Python rule the term copies


class RecordingConnection:
    """Stands in for a psycopg connection: it keeps everything it was asked and answers a search with one invented row."""

    def __init__(self):
        self.asked = []                                                   # every (sql, params), in order

    def execute(self, sql, params=None):
        self.asked.append((sql, params))
        return self

    def fetchall(self):
        c = company("T00000000001", "ACME ROOFING LLC")
        return [(c.document_number, c.entity_name, c.name_key, c.status_code, c.filing_type, c.file_date, c.principal_address_1,
                 c.principal_city, c.principal_state, c.principal_zip, c.published_on, c.source_url, c.fetched_at, c.fetched_at_is_approximate)]


def test_the_register_is_asked_for_the_typed_words_as_values_inside_a_savepoint():
    class Savepoints(RecordingConnection):
        @contextmanager
        def transaction(self):
            self.asked.append("savepoint")
            yield

    conn = Savepoints()
    assert [company.document_number for company, trade in PostgresBackend(conn).registered_with("O QUILL BUILDERS LLC", 7, "O QUILL") if trade is None] == ["T00000000001"]
    before, (sql, values) = conn.asked[-2:]
    assert before == "savepoint" and values == {"words": ["O", "QUILL", "BUILDERS"], "limit": 7, "like_0": "%O%", "like_1": "%QUILL%", "like_2": "%BUILDERS%", "like_3": "%O QUILL%"}
    assert "QUILL" not in sql and "{" not in sql and sql.count("name_key like %(like_") == 4 and "string_to_array(name_key, ' ') @> %(words)s::text[] limit %(limit)s" in sql


def test_a_trade_name_whose_registration_ran_out_is_not_among_everyone():
    assert f" and {STILL_LISTED} limit %(limit)s)" in PostgresBackend.TRADING_WITH_SQL


def test_the_postgres_backend_passes_the_key_and_limit_as_parameters():
    conn = RecordingConnection()
    rows = PostgresBackend(conn).nearest("ACME'; DROP TABLE company_search; --", 200)
    sql, params = conn.asked[-1]
    assert params["key"] == "ACME'; DROP TABLE company_search; --" and params["limit"] == 200
    assert params["words"] == ["ACME';", "DROP", "TABLE", "company_search;", "--"]   # the typed words travel as a value too, whatever they hold
    assert "DROP TABLE" not in sql
    assert rows == [company("T00000000001", "ACME ROOFING LLC")]          # the columns map onto Company's fields in order


def test_the_postgres_backend_leaves_the_legal_suffix_out_of_the_index_lookup():
    conn = RecordingConnection()
    backend = PostgresBackend(conn)
    backend.nearest("ACME ROOFING CO LLC", 200)
    assert conn.asked[-1][1]["key"] == "ACME ROOFING"                     # LLC and CO are in millions of names and tell nothing apart
    backend.nearest("LLC", 200)
    assert conn.asked[-1][1]["key"] == "LLC"                              # a name that is only a suffix is sent as typed, never as an empty key


def test_the_postgres_backend_sets_its_three_settings_for_its_own_connection_only():
    conn = RecordingConnection()
    PostgresBackend(conn)
    assert [params for _, params in conn.asked] == [("0.75",), ("64MB",), ("UTC",)]
    assert all("set_config" in sql and "false" in sql for sql, _ in conn.asked)   # false = this session, not the whole server


def test_a_company_cannot_be_built_without_a_source_address_and_a_utc_fetch_time():
    # CLAUDE.md rule 3: a fact type that can be built without both is a bug in the type. One test per way to break it.
    good = company("T00000000001", "ACME ROOFING LLC")
    with pytest.raises(ValueError, match="full source address"):
        replace(good, source_url="")
    with pytest.raises(ValueError, match="full source address"):
        replace(good, source_url=None)
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        replace(good, fetched_at=datetime(2026, 10, 22, 19, 31, 31))                       # no time zone
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        replace(good, fetched_at=datetime(2026, 10, 22, 14, 31, 31, tzinfo=timezone(timedelta(hours=-5))))   # a zone that is not UTC
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        replace(good, fetched_at=None)


def test_a_fetch_time_that_arrives_in_local_time_is_converted_to_utc():
    # Postgres hands a moment back in the connection's zone. On the Mac that is Eastern time unless the connection asks for UTC.
    c = company("T00000000001", "ACME ROOFING LLC")
    eastern = FETCHED.astimezone(timezone(timedelta(hours=-5)))            # the same moment, written as 14:31 -05:00
    row = (c.document_number, c.entity_name, c.name_key, c.status_code, c.filing_type, c.file_date, c.principal_address_1,
           c.principal_city, c.principal_state, c.principal_zip, c.published_on, c.source_url, eastern, c.fetched_at_is_approximate)
    built = company_from_row(row)
    assert built.fetched_at == FETCHED and built.fetched_at.utcoffset() == timedelta(0)
    naive = row[:12] + (datetime(2026, 10, 22, 19, 31, 31),) + row[13:]
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        company_from_row(naive)                                           # a time with no zone is never guessed to be UTC


# --- The search by address (Phase D, leg D1; working rules S5 to S8) ---------------------------------

def test_a_street_is_cut_into_a_house_number_and_the_words_that_are_compared():
    assert street_parts("8586 palm pwwy") == ("8586", ("PALM", "PWWY"))   # the mistyped street type stays a word. Nothing has to match it
    assert street_parts("8586 Palm Pkwy.") == ("8586", ("PALM",))         # PKWY is a street type: left out
    assert street_parts("77 N. Quartz Rd") == ("77", ("QUARTZ",))   # a direction and a street type: both left out
    assert street_parts("12 US-1 N") == ("12", ("US", "1"))               # punctuation becomes a space, as it does in a name
    assert street_parts("123A Main Street, Suite 4") == ("123A", ("MAIN",))   # a number with a letter is the whole house number. The suite and its number are left out (rule S15)
    assert street_parts("123A Main Street, Apt 4") == ("123A", ("MAIN", "APT", "4"))   # an apartment is not: it is still compared
    assert street_parts("115 SE 1st St") == ("115", ("1ST",))             # SE is a direction since rule S15
    for no_number in ("Race Track Rd", "race track rd 12", "PO Box 12", "One Main St", "", "   "):
        assert street_parts(no_number) == (None, ()), no_number           # a street that does not BEGIN with a digit has no house number here
    for numbered_street in ("4th st south", "1st ave", "2ND STREET N", "3rd Ave", "101st street", "22nd"):
        assert street_parts(numbered_street) == (None, ()), numbered_street   # 4TH is the street's name, not a house on it (rule S7). Round 1 of the review found this
    assert street_parts("12 4th st south") == ("12", ("4TH",))                   # the same street WITH a house number. SOUTH is a direction since rule S15
    assert street_parts("4 th st") == ("4", ("TH",)) and street_parts("1 st") == ("1", ())   # a number standing alone is a house number, whatever follows it
    assert {"PKWY", "PARKWAY", "ST", "STREET", "AVE", "AVENUE", "RD", "ROAD", "BLVD", "DR", "DRIVE", "LN", "CT", "WAY", "CIR", "HWY"} <= STREET_TYPES   # the sixteen the brief names
    assert DIRECTIONS == {"N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST", "NE", "NW", "SE", "SW"}   # the twelve of rule S15
    assert IGNORED_STREET_WORDS == STREET_TYPES | DIRECTIONS and not (set(OFFICE_UNIT_WORDS) | set(HOME_UNIT_WORDS)) & IGNORED_STREET_WORDS   # a unit word is never simply ignored


def test_a_stored_street_matches_when_all_its_words_were_typed_whatever_the_street_type():
    typed = street_parts("8586 palm pwwy")[1]
    assert street_matches("PALM PKWY", typed) and street_matches("PALM PARKWAY", typed) and street_matches("N PALM AVE", typed)   # the type and the direction are ignored
    assert not street_matches("PALM BEACH PKWY", typed)                   # BEACH is a word of the stored street that was not typed
    assert not street_matches("PALMETTO PKWY", typed)                     # whole words are compared
    assert street_matches("PALM PKWY STE 200", typed)                     # a suite on the record no longer has to be typed (rule S15). Until leg D4 this was a miss
    assert street_matches("PALM PKWY STE 200", street_parts("8586 palm pkwy ste 200")[1])
    assert not street_matches("PALM PKWY APT 200", typed)                 # an apartment on the record that was not typed is still a miss
    assert not street_matches("", typed) and not street_matches("N ST", typed) and not street_matches("PKWY", typed)   # nothing left to compare matches nothing
    assert not street_matches("PALM PKWY", ())                            # and nothing typed matches nothing
    assert not street_matches("ZEBRA GLASS MEMORIAL HWY", street_parts("12 w zebra glass hwy")[1])   # one word of the stored street left out: a miss


def test_an_office_unit_is_left_out_on_both_sides_and_an_apartment_a_unit_or_a_lot_is_still_compared():
    # Phase D rule S15 (leg D4). Until then every word of the stored street had to be typed, a suite included, and only N, S, E and W
    # were directions, so the lines about a stored STE, another suite, a building and the new directions were misses, and this test
    # fails on that behavior. The line about a typed SUITE was already true before leg D4, because a typed word the record lacks was
    # always allowed (round 1 of the review): the line under it checks the typed side's own cut, which did not exist before.
    def matches(stored, note):
        return street_matches(stored, street_parts(note)[1])

    assert matches("OCEAN DR STE 200", "100 ocean dr")                    # a stored STE matches a note without it
    assert matches("OCEAN DR", "100 ocean dr suite 200")                  # a note with SUITE matches a stored address without it
    assert street_parts("100 ocean dr suite 200") == ("100", ("OCEAN",))  # because the typed suite and its number are left out too (rule S15, the typed side)
    assert matches("OCEAN DR STE 200", "100 ocean dr suite 300")          # and another suite of the same building: the suites are one address now
    assert not matches("OCEAN DR APT 305", "100 ocean dr")                # a stored APT still needs the note's APT
    assert matches("OCEAN DR APT 305", "100 ocean dr apt 305") and not matches("OCEAN DR APT 305", "100 ocean dr apt 306")
    assert not matches("OCEAN DR BLDG 2 APT 305", "100 ocean dr") and not matches("OCEAN DR BLDG 2 APT 305", "100 ocean dr bldg 2")   # BLDG 2 goes, APT 305 stays
    assert matches("OCEAN DR BLDG 2 APT 305", "100 ocean dr apt 305")     # and the note need not say which building
    assert not matches("OCEAN DR UNIT 7", "100 ocean dr") and not matches("OCEAN DR LOT 7", "100 ocean dr")   # UNIT and LOT are compared like APT
    assert not matches("OCEAN DR 200", "100 ocean dr")                    # a number that stood after a # sign is a plain word, and it is compared
    assert matches("SOUTH OCEAN DR", "100 s ocean dr") and matches("S OCEAN DR", "100 ocean dr se")   # a stored SOUTH matches a typed S: all twelve are directions
    assert matches("OCEAN DR NW", "100 west ocean drive") and not matches("OCEAN DR", "100 dr nw")   # directions alone never make a street


def test_the_cut_of_an_office_unit_takes_the_unit_word_and_the_one_word_after_it():
    def cut(street):
        return " ".join(without_office_units(street.split()))

    assert cut("PALM PKWY STE 200") == "PALM PKWY" and cut("PALM PKWY SUITE B") == "PALM PKWY"
    assert cut("OCEAN DR BLDG 2 APT 305") == "OCEAN DR APT 305"           # the rule's own example
    assert cut("MAIN ST FL STE 300") == "MAIN ST"                         # a unit word is never another unit word's number: FL goes alone, then STE 300
    assert cut("MAIN ST BLDG APT 5") == "MAIN ST APT 5"                   # nor is APT, UNIT or LOT swallowed as a building's number
    assert cut("MAIN ST 2ND FL") == "MAIN ST 2ND"                         # the known gap the rule names: the ordinal stays
    assert cut("MAIN ST FLOOR 3 RM 12 ROOM 4") == "MAIN ST" and cut("MAIN ST STE") == "MAIN ST"   # every office unit word, and one at the very end
    assert cut("FLOORING WAY") == "FLOORING WAY" and cut("SUITES BLVD") == "SUITES BLVD"   # whole words only
    assert cut("STE 5 MAIN ST") == "MAIN ST" and cut("") == ""
    assert OFFICE_UNIT_WORDS == ("STE", "SUITE", "BLDG", "FL", "FLOOR", "RM", "ROOM") and HOME_UNIT_WORDS == ("APT", "UNIT", "LOT")   # the rule's two lists
    for street in ("PALM PKWY STE 200", "OCEAN DR BLDG 2 APT 305", "MAIN ST FL STE 300", "STE STE 5 FL", "MAIN ST 2ND FL"):
        once = without_office_units(street.split())
        assert without_office_units(once) == once and not set(once) & set(OFFICE_UNIT_WORDS), street   # cutting twice changes nothing: the loader cuts, and street_matches() cuts again


def test_the_loaders_pattern_and_the_python_rule_cut_every_street_the_same_way():
    # The loader cuts the stored streets with OFFICE_UNIT_PATTERN, inside Postgres, and the search cuts a typed street with
    # without_office_units(). If the two disagreed, a street would be stored one way and looked for another. Python can run the
    # pattern too, so this test does, on every street of up to four words made from a small vocabulary and on every five-word
    # street of unit words: 71,048 in all. FARM and ESTE END in a unit word, so a pattern without its leading space fails here.
    # The two are compared as TEXT, spaces included, and not as lists of words: AT_HOUSE_NUMBER_SQL splits a stored street on
    # single spaces, so a doubled or trailing space would be an empty word to it (round 1 of leg D4's review).
    # (Postgres reads the pattern with its own engine, which this test cannot run. Leg D4's report, check 3, runs these same
    # streets through Postgres, and compares the two on real addresses.)
    import itertools
    import re
    vocabulary = ("STE", "FL", "FLOOR", "BLDG", "APT", "LOT", "MAIN", "2ND", "200", "A", "ST", "N", "FLOORING", "FARM", "ESTE")
    streets = [list(words) for size in range(5) for words in itertools.product(vocabulary, repeat=size)]
    streets += [list(words) for words in itertools.product(("STE", "SUITE", "RM", "ROOM", "UNIT", "MAIN", "5"), repeat=5)]
    assert len(streets) == 71_048
    for words in streets:
        by_pattern = re.sub(OFFICE_UNIT_PATTERN, "", " " + " ".join(words)).lstrip(" ")   # the loader's expression: a space in front, the pattern, then ltrim
        assert by_pattern == " ".join(without_office_units(words)), words


def test_a_note_gets_the_name_search_the_address_search_or_a_question():
    # Working rules S5 and S7. Before leg D1 every note that named no business was asked for more, whatever its street.
    assert search_kind("", "8586 palm pwwy", False) == "address"          # no business, and the street begins with a house number
    assert search_kind("<UNKNOWN>", "8586 palm pwwy", False) == "address"   # what the extraction step puts in the name when there is none does not count
    assert search_kind("", "8586 palm pwwy", True) == "address"           # "specific", and no name at all: it names no business
    assert search_kind("   ", "8586 palm pwwy", True) == "address"
    assert search_kind("Pool", "Race Track Rd", False) == "ask"           # rule S7: a street with no house number still asks ("the pool guy off race track rd")
    assert search_kind("", "", False) == "ask" and search_kind("Pool", "", False) == "ask"
    assert search_kind("", "4th st south", False) == "ask" and search_kind("", "1st ave", False) == "ask"   # a numbered street is a street with no house number
    assert search_kind("", "12 parkway", False) == "ask" and search_kind("", "12", False) == "ask"   # a house number with no street name: nothing could be compared
    assert search_kind("Q Pizza", "12 made up ave", True) == "name"   # a note that names a business gets the name search, house number or not
    assert search_kind("V Pizza", "", True) == "name"


def at(document_number, name, address, city="ORLANDO", status="A"):
    return company(document_number, name, city=city, status=status, address=address)


AT_ONE_ADDRESS = [
    at("T00000000004", "QUARTZ TILE INC.", "8586 PALM PARKWAY", status="I"),
    at("T00000000002", "INVENTED HOLDINGS OF ORLANDO LLC", "8586 Palm Pkwy.", status="I"),
    at("T00000000001", "Q PIZZA LAKE BUENA VISTA LLC", "8586 PALM PKWY"),
    at("T00000000003", "ZEBRA GLASS OF TAMPA LLC", "8586 PALM RIVER RD", city="TAMPA"),   # the same number, another street
    at("T00000000005", "CORAL ELECTRIC LLC", "8587 PALM PKWY"),                           # the same street, the house next door
    at("T00000000006", "DUNE ROOFING LLC", "8586 PALM AVE", city="MIAMI"),                # the same number and street name in another city
]


def test_an_address_search_lists_the_active_companies_and_only_counts_the_inactive_ones():
    # Working rules S5 and S6, on the shape of Andres's case: one active company and two inactive ones at "8586 palm pwwy" in Orlando.
    backend = FakeBackend(AT_ONE_ADDRESS)
    found = address_search(backend, "8586 palm pwwy", "Orlando")
    assert [c.document_number for c in found.active] == ["T00000000001"]  # the one active company whose principal address this is
    assert [c.document_number for c in found.inactive] == ["T00000000002", "T00000000004"]   # carried, in document-number order, so that a page can count them
    assert (found.house_number, found.street_words, found.no_status, found.too_many) == ("8586", ("PALM", "PWWY"), (), False)
    (number, sent, limit), = backend.address_calls
    assert (number, limit) == ("8586", ADDRESS_FETCH) and sent[:3] == ("PALM", "PWWY", "PALMPWWY") and backend.calls == []   # one lookup by house number, and no name search
    # With no city given, the company with the same number and street name in Miami matches too. Document-number order, whatever the city.
    assert [c.document_number for c in address_search(backend, "8586 palm pwwy").active] == ["T00000000001", "T00000000006"]
    assert address_search(backend, "8586 palm pwwy", "Tampa").active == ()   # a city that no match is in: the Tampa company is on another street
    assert [c.document_number for c in address_search(backend, "8587 palm parkway").active] == ["T00000000005"]   # the house number must be the same
    assert address_search(backend, "858 palm pkwy").active == () and address_search(backend, "8586 pkwy").active == ()   # a shorter number, and no street name


# One street, written two ways (decision d79). On Jan 2, 2027 the active companies at 2,706 addresses were split like this, and a search found one part of them.
ONE_STREET = [("RACE TRACK RD", "racetrack rd"), ("RED BUG LAKE RD", "redbug lake rd"), ("PONCE DE LEON BLVD", "ponce deleon blvd"), ("P G A BLVD", "pga blvd"), ("LAS O LAS BLVD", "las olas blvd"),
              ("MC DUFF AVE S", "mcduff ave"), ("O BRIEN ST", "obrien st"), ("E LAKE SHORE DR STE 4", "lakeshore dr"), ("LAKE SHORE DR APT 4", "lakeshore dr apt 4"),
              ("PONCE DE LEON BLVD", "poncedeleon blvd"), ("RED BUG LAKE RD", "redbuglake rd"), ("REDBUG LAKE RD", "red buglake rd"), ("M L KING BLVD", "mlking blvd"),
              ("LA VIA DEL MAR", "laviadelmar"), ("MEADOW BROOK HILLS DR", "meadowbrookhills dr"), ("TOWN SQUARE BLVD", "townsquare blvd")]
TWO_STREETS = [("PALM AVE A", "palma ave"), ("PALM A", "palma"), ("1 17 ST", "11 7 st"), ("11 7 ST", "117 st"), ("PARK WAY", "parkway dr"), ("RACE TRACK RD", "race rd"), ("RACE TRACK RD", "trackrace rd"),
               ("LAKE SHORE DR APT 4", "lakeshore dr"), ("LAKE RD", "lakeshore rd"), ("TRACK RD", "racetrack rd"), ("SOUTH SIDE BLVD", "southside blvd"), ("UNIT B", "unitb"), ("GLEN N DR", "glenn dr"), ("ST JOHNS AVE", "stjohns ave"), ("OCEAN A", "oceana dr"), ("1 17 ST", "117 st"), ("1 234 ST", "12 34 st"),
               ("PALM LOT AB", "palm lotab")]


def handed_over(stored, typed):
    """Whether the database would hand a stored street over: AT_HOUSE_NUMBER_SQL's own conditions, on the very values that are sent."""
    conn = RecordingConnection()
    conn.fetchall = lambda: []
    address_search(PostgresBackend(conn), "2750 " + typed)
    sent, words = conn.asked[-1][1], without_office_units(stored.split())
    holds_one = any(pattern.strip("%") in "".join(words) for pattern in sent["holding"])
    return (set(words) <= set(sent["allowed"]) or set(words) <= set(sent["pieces"]) and holds_one) and not set(words) <= set(sent["ignored"])


@pytest.mark.parametrize("one, other", ONE_STREET)
def test_a_street_written_as_one_word_or_as_two_is_one_street(one, other):
    for stored, typed in ((one, other), (other.upper(), one.lower())):
        backend = FakeBackend([at("T00000000001", "INVENTED CO 1 LLC", "2750 " + stored), at("T00000000002", "INVENTED CO 2 LLC", "2751 " + stored)])
        assert [c.document_number for c in address_search(backend, "2750 " + typed).active] == ["T00000000001"], (stored, typed)
        assert handed_over(stored, typed), (stored, typed)


def test_a_street_named_with_a_piece_of_the_typed_one_never_uses_up_the_lookups_limit():
    # Round 3 of the review: a thousand companies on ORANGE AVE made "orangewood dr" an address with too many companies to list.
    for stored, typed in (("N ORANGE AVE", "orangewood dr"), ("MAIN ST", "maine ave"), ("LINCOLN RD", "lincolnshire blvd"), ("TRACK RD", "racetrack rd"), ("RACE ST", "racetrack rd")):
        assert not handed_over(stored, typed), (stored, typed)


@pytest.mark.parametrize("one, other", TWO_STREETS)
def test_a_number_a_unit_and_a_part_of_a_name_never_make_two_streets_one(one, other):
    for stored, typed in ((one, other), (other.upper(), one.lower())):
        if (stored, typed) in (("LAKESHORE DR", "lake shore dr apt 4"), ("RACE RD", "race track rd"), ("LAKE RD", "lake shore rd")):   # fewer words than were typed: rule S5 takes it, as before
            continue
        assert not street_matches(stored, street_spellings("2750 " + typed)), (stored, typed)


def test_a_long_typed_line_asks_the_database_for_a_bounded_list():
    letters = "abcdefghijklmnopqrstuvwxyz"
    for line in ("a " * 250, "racetrack " * 50, letters * 19, " ".join(f"invented{letter}road" for letter in letters),
                 " ".join(f"{one}{two}bcde" for one in "fghijklmn" for two in "opqrstuv")):
        assert len(street_pieces("2750 " + line[:495])) < 1_500
    assert len(street_pieces("2750 " + " ".join(letters[at:] + letters[:at - 2] for at in range(2, 22)))) < 2_500   # twenty words of 24 letters
    assert not street_matches("A " * 60 + "ZEBRA", ("A",))                                      # an odd record answers at once too


def test_an_address_search_lists_the_companies_of_every_suite_and_keeps_an_apartment_apart():
    # Rule S15 through address_search(): three suites of one building are one address, and an apartment there is not part of it.
    backend = FakeBackend([
        at("T00000000001", "INVENTED CO 1 LLC", "12 MADE UP RD STE 100"), at("T00000000002", "INVENTED CO 2 LLC", "12 Made Up Road, Suite 200"),
        at("T00000000003", "INVENTED CO 3 LLC", "12 MADE UP RD"), at("T00000000004", "INVENTED CO 4 LLC", "12 MADE UP RD APT 4"),
        at("T00000000005", "INVENTED CO 5 LLC", "12 SOUTH MADE UP RD BLDG B FL 2"),
    ])
    assert [c.document_number for c in address_search(backend, "12 made up rd").active] == ["T00000000001", "T00000000002", "T00000000003", "T00000000005"]
    assert [c.document_number for c in address_search(backend, "12 made up rd ste 100").active] == ["T00000000001", "T00000000002", "T00000000003", "T00000000005"]   # a typed suite is left out too
    assert [c.document_number for c in address_search(backend, "12 made up rd apt 4").active] == ["T00000000001", "T00000000002", "T00000000003", "T00000000004", "T00000000005"]
    assert backend.address_calls[0] == backend.address_calls[1] and not {"STE", "100"} & set(backend.address_calls[1][1])   # the suite never reaches the lookup
    assert search_kind("", "12 ste 100", False) == "ask" and address_search(backend, "12 suite 100").active == ()   # a house number and a suite alone name no street
    assert search_kind("", "12 south", False) == "ask" and search_kind("", "12 south st", False) == "ask"   # nor does a direction: SOUTH is one since rule S15


def test_a_typed_suite_is_left_out_even_when_the_record_writes_the_same_unit_after_a_hash_sign():
    # Rule S15 as written, on a shape round 1 of leg D4's review found. The typed side leaves "suite 200" out, and a record that writes
    # the same unit as "#200" keeps 200, because a number after a # sign is still compared. So that record is not matched, where it was
    # before leg D4. This pins what the code does, so that a change is a decision: whether the typed side should keep the unit's number
    # is question Q62. The page's sentence for "no match" says the left-out words are gone from both sides, which is true here.
    hashed = at("T00000000001", "INVENTED CO 1 LLC", "100 MADE UP RD #200")
    suite = at("T00000000002", "INVENTED CO 2 LLC", "100 MADE UP RD STE 300")
    backend = FakeBackend([hashed, suite])
    assert street_parts("100 made up rd suite 200") == ("100", ("MADE", "UP"))
    assert [c.document_number for c in address_search(backend, "100 made up rd suite 200").active] == ["T00000000002"]
    assert [c.document_number for c in address_search(backend, "100 made up rd #200").active] == ["T00000000001", "T00000000002"]   # typed after a # sign, 200 is compared, and it matches
    assert address_search(FakeBackend([hashed]), "100 made up rd suite 200").active == ()


def test_an_address_search_is_in_document_number_order_and_status_never_reorders_it():
    backend = FakeBackend([at(f"T0000000000{n}", f"INVENTED CO {n} LLC", "12 MADE UP RD", status="I" if n in (8, 2) else "A") for n in (5, 8, 3, 9, 2, 1)])
    assert [c.document_number for c, _ in backend.at_house_number("12", ("MADE", "UP"), 1000)][:3] == ["T00000000005", "T00000000008", "T00000000003"]   # the backend hands them over UNSORTED
    found = address_search(backend, "12 made up road")
    assert [c.document_number for c in found.active] == ["T00000000001", "T00000000003", "T00000000005", "T00000000009"]   # address_search puts them in order
    assert [c.document_number for c in found.inactive] == ["T00000000002", "T00000000008"]
    unknown = FakeBackend([at("T00000000001", "INVENTED CO LLC", "12 MADE UP RD", status=None), at("T00000000002", "OTHER CO LLC", "12 MADE UP RD", status="X")])
    found = address_search(unknown, "12 made up rd")
    assert (found.active, found.inactive) == ((), ()) and [c.document_number for c in found.no_status] == ["T00000000001", "T00000000002"]   # no status is not "inactive"


def test_an_address_with_more_companies_than_a_page_may_list_lists_none():
    crowded = FakeBackend([at(f"T{n:011d}", f"INVENTED CO {n} LLC", "7 MAIL DROP WAY STE 300") for n in range(MOST_AT_AN_ADDRESS + 1)])
    found = address_search(crowded, "7 mail drop way ste 300")
    assert found.too_many is True and (found.active, found.inactive, found.no_status) == ((), (), ())
    exactly = FakeBackend(crowded.companies[:MOST_AT_AN_ADDRESS])
    assert address_search(exactly, "7 mail drop way ste 300").too_many is False and len(address_search(exactly, "7 mail drop way ste 300").active) == MOST_AT_AN_ADDRESS
    # When the database hands over as many rows as it was asked for, there may be more that were never looked at. No count can be trusted then.
    full = FakeBackend([at(f"T{n:011d}", f"INVENTED CO {n} LLC", "7 OTHER ST" if n else "7 MAIL DROP WAY") for n in range(ADDRESS_FETCH)])
    assert address_search(full, "7 mail drop way").too_many is True       # one real match, and a full hand-over: the answer is still "too many"
    assert address_search(FakeBackend(full.companies[:ADDRESS_FETCH - 1]), "7 mail drop way").too_many is False


def test_a_street_with_no_house_number_or_no_name_looks_nothing_up():
    numbered = at("T00000000009", "INVENTED CO ON FOURTH LLC", "4TH ST SOUTH")   # an address with no house number, on a numbered street
    backend = FakeBackend(AT_ONE_ADDRESS + [numbered])
    for street in ("palm pkwy", "8586", "8586 pkwy n", "", "4th st south", "4TH ST SOUTH"):
        found = address_search(backend, street)
        assert (found.active, found.inactive, found.too_many) == ((), (), False), street
    assert backend.address_calls == []                                    # the database was not asked at all


def test_the_address_query_sends_what_was_typed_as_values_and_reads_every_company_from_company_search():
    sql = PostgresBackend.AT_HOUSE_NUMBER_SQL
    assert [sql.count(f"%({name})s") for name in ("house_number", "allowed", "pieces", "holding", "ignored", "limit")] == [1] * 6 and "{" not in sql
    subquery = sql[sql.index("(select"):sql.index(") as found")]
    assert subquery.startswith("(select document_number, street_words from company_search_addresses where house_number = %(house_number)s ")
    assert subquery.endswith("order by document_number limit %(limit)s")  # the list is cut BEFORE the join, so at most `limit` full rows are fetched
    assert ") as found join company_search as c using (document_number)" in sql
    # The street rule inside the query, word for word. No offline test can RUN it, so its text is pinned: stored words are contained in
    # (<@) the allowed words, or are made of pieces of them and hold one whole (decision d79), and are NOT all ignored words. Leg D1's report compares it with street_matches() on real rows.
    assert sql == (
        "select " + ", ".join("c." + column for column in COMPANY_COLUMNS) + ", found.street_words "
        "from (select document_number, street_words from company_search_addresses "
        "where house_number = %(house_number)s "
        "and (string_to_array(street_words, ' ') <@ %(allowed)s::text[] "
        "or string_to_array(street_words, ' ') <@ %(pieces)s::text[] and replace(street_words, ' ', '') like any(%(holding)s::text[])) "
        "and not (string_to_array(street_words, ' ') <@ %(ignored)s::text[]) "
        "order by document_number limit %(limit)s) as found "
        "join company_search as c using (document_number) "
        "order by c.document_number"
    )
    selected = sql[len("select "):sql.index(" from (")].split(", ")
    assert selected == ["c." + column for column in COMPANY_COLUMNS] + ["found.street_words"]   # every company field comes from company_search

    class AddressConnection(RecordingConnection):
        def fetchall(self):
            return [row + ("PALM PKWY",) for row in super().fetchall()]

    conn = AddressConnection()
    rows = PostgresBackend(conn).at_house_number("8586'; drop table company_search; --", ("PALM", "PWWY"), 1000)
    asked, params = conn.asked[-1]
    assert "drop table" not in asked and params["house_number"] == "8586'; drop table company_search; --" and params["limit"] == 1000
    assert params["ignored"] == sorted(IGNORED_STREET_WORDS) and params["allowed"] == ["PALM", "PWWY"] + sorted(IGNORED_STREET_WORDS)
    assert rows == [(company("T00000000001", "ACME ROOFING LLC"), "PALM PKWY")]   # the company, and its stored street for street_matches()


# --- Trade names (leg F2) ---------------------------------------------------------------------
# A trade name (the state calls it a fictitious name) is a name a business trades under that is
# not its registered name. Every company, trade name and registration number below is invented:
# the registration numbers start with X, and every real one starts with G.

TRADE_FETCHED = datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)
TRADE_SOURCE = "https://dos.fl.gov/sunbiz/search/"


def trade_name(owner, name, registration="X26000900001", status="active", expires=date(2031, 12, 31)):
    """An invented trade name of a company, as (company, TradeName): the pair the trade-name step hands back."""
    return owner, TradeName(
        document_number=owner.document_number, trade_name=name, registration_number=registration, status=status,
        filed_date=date(2026, 8, 31), expiration_date=expires, source_url=TRADE_SOURCE,
        fetched_at=TRADE_FETCHED, fetched_at_is_approximate=False,
    )


HEAD_OFFICE = company("T00000000001", "SUNNY SUBS, INC.", city="ATLANTA")
SUPPLY = company("T00000000002", "SUNNY SUBS SUPPLY, LLC", city="ATLANTA")
OPERATOR = company("T00000000003", "BLUE HERON FOODS INC", city="GAINESVILLE")   # runs a shop under the brand, and its own name does not hold the brand


def test_a_company_found_only_through_a_trade_name_joins_the_candidates_and_is_ranked_by_that_name():
    # The reason leg F2 exists (question Q66): the shop's company does not carry the brand in its registered name.
    # Before leg F2 the pool was the registered names alone, the operator was never in it, and this test fails on that.
    backend = FakeBackend([HEAD_OFFICE, SUPPLY], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")])
    pool = search_pool(backend, "Sunny Subs Bartram Park")
    assert [c.company.document_number for c in pool] == ["T00000000003", "T00000000001", "T00000000002"]
    first = pool[0]
    assert (first.trade_every_word, first.trade_similarity, first.every_word) == (True, 100, False)   # found by its trade name, not by its own name
    assert first.trade_name.registration_number == "X26000900001"
    assert pool[1].trade_name is None and not pool[1].every_word          # the head office's name lacks BARTRAM and PARK, and it has no such trade name


def test_a_trade_name_moves_a_company_up_the_list_and_never_changes_its_level():
    # Rule S4: a level says how much of the company's OWN record agrees with what was typed. A trade name is another record.
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")])
    found = search_pool(backend, "Sunny Subs Bartram Park")[0]
    without = replace(found, trade_name=None, trade_every_word=False, trade_similarity=0)   # the same company as if no trade name had been found
    for city_given in (False, True):
        assert match_level(found, city_given) == match_level(without, city_given) == "Possible"   # the registered name is only similar, whatever the trade name says
    in_its_city = search_pool(backend, "Sunny Subs Bartram Park", "Gainesville")[0]
    assert in_its_city.company is OPERATOR and match_level(in_its_city, True) == "Likely"   # the principal city agrees: one signal, as for any company
    assert match_level(replace(in_its_city, trade_name=None, trade_every_word=False, trade_similarity=0), True) == "Likely"


def test_the_reasons_gain_one_line_about_a_trade_name_with_its_registration_number_and_no_address():
    # Dec 18, 2026: the line gives the number and no longer prints the search page's address as text. A page gives that address
    # once, as a link (tests/test_web.py). It fails if the address comes back into the sentence.
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")])
    found = search_pool(backend, "Sunny Subs Bartram Park")[0]
    line = "registered with the state to trade under the name SUNNY SUBS BARTRAM PARK (fictitious name registration X26000900001)"
    assert "http" not in trade_name_evidence(found)
    not_found = f"not found by its registered name (similarity {found.similarity}/100)"
    assert trade_name_evidence(found) == line
    assert evidence(found, city_given=False, trade_name=True) == [not_found, line, "ACTIVE"]   # right after the line about the registered name
    without = replace(found, trade_name=None, trade_every_word=False, trade_similarity=0)
    assert trade_name_evidence(without) is None
    assert evidence(without, city_given=False, trade_name=True) == [not_found, "ACTIVE"]   # and one line fewer when there is none
    assert wording.EVIDENCE_TRADE_NAME.count("{") == 2                    # the name and the number, and nothing else is filled in


def test_the_trade_name_line_is_given_only_to_a_caller_that_asks_for_it():
    # The line is a statement of another record, with its own source and fetch time. Two callers join the reasons into
    # one sentence under the COMPANY's source: the line of a report that says how its company was identified, and the
    # terminal's question about a Possible match. They do not ask for it, so it is never stated under the wrong source.
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")])
    found = search_pool(backend, "Sunny Subs Bartram Park")[0]
    assert found.trade_name is not None
    for marked in (False, True):
        reasons = evidence(found, city_given=False, status_marked=marked)
        assert not [reason for reason in reasons if "trade under" in reason], reasons
    assert [reason for reason in evidence(found, city_given=False, trade_name=True) if "trade under" in reason]


def test_a_company_that_only_a_trade_name_brought_back_is_not_said_to_have_a_similar_name():
    # Every company the registered-name step brings back was found by its name, and "name is similar" says so. A
    # company that only the trade-name step brought back was not: here its registered name shares no word with
    # what was typed. The reason gives the measured number and does not call it similar.
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")])
    by_trade_name, by_its_own_name = search_pool(backend, "Sunny Subs Bartram Park")
    assert (by_trade_name.found_by_registered_name, by_its_own_name.found_by_registered_name) == (False, True)
    first = evidence(by_trade_name, city_given=False)[0]
    assert first == wording.EVIDENCE_NAME_NOT_FOUND.format(similarity=by_trade_name.similarity) and "name is similar" not in first
    assert evidence(by_its_own_name, city_given=False)[0] == f"name is similar ({by_its_own_name.similarity}/100)"   # found by its own name: said as before
    both_ways = search_pool(FakeBackend([HEAD_OFFICE], [trade_name(HEAD_OFFICE, "SUNNY SUBS CATERING")]), "Sunny Subs Catering")[0]
    assert both_ways.found_by_registered_name and evidence(both_ways, city_given=False)[0].startswith("name is similar")   # found both ways: its own name did pass the test
    exact = replace(by_trade_name, exact_name=True)
    assert evidence(exact, city_given=False)[0] == wording.EVIDENCE_EXACT_NAME   # a registered name that IS the typed name is said to match, however the company was found


def test_a_company_whose_registered_name_holds_every_typed_word_is_never_said_to_be_not_found():
    # The registered-name step stops at its limit and at a similarity cut-off, so it can leave out a company whose
    # registered name holds every typed word, and the trade-name step can bring that company back. "Not found by its
    # registered name" beside a name that holds every typed word would be true and misleading, so such a company counts as found
    # by its own name: the usual reason, the usual caution, and its own name's place in the order.
    left_out = company("T00000000009", "SUNNY SUBS OF OCALA LLC", city="OCALA")
    backend = FakeBackend([HEAD_OFFICE], [trade_name(left_out, "SUNNY SUBS")])   # the registered-name step returns the head office only
    assert left_out not in backend.nearest("SUNNY SUBS", 200)
    found = [c for c in search_pool(backend, "Sunny Subs") if c.company is left_out][0]
    assert found.every_word and found.found_by_registered_name and not through_a_trade_name_alone(found)
    assert evidence(found, city_given=False)[0] == f"name is similar ({found.similarity}/100)"
    assert wording.possible_caution(found.found_by_registered_name) == wording.POSSIBLE_CAUTION
    apart = company("T00000000011", "SUNNY DAY SUBS OF OCALA LLC", city="OCALA")   # the typed words stand apart, so neither "begins with" nor "contains the typed name" would pass it
    far = [c for c in search_pool(FakeBackend([HEAD_OFFICE], [trade_name(apart, "SUNNY SUBS")]), "Sunny Subs") if c.company is apart][0]
    assert far.every_word and far.found_by_registered_name and far.similarity <= 87   # no nearer than the company below, which is NOT found: the words decide, and not the number
    assert evidence(far, city_given=False)[0] == f"name is similar ({far.similarity}/100)"
    lacks_a_word = company("T00000000010", "SUNNY SUB SHOP OF OCALA LLC", city="OCALA")   # the same case with a registered name that lacks the typed word SUBS
    other = [c for c in search_pool(FakeBackend([HEAD_OFFICE], [trade_name(lacks_a_word, "SUNNY SUBS")]), "Sunny Subs") if c.company is lacks_a_word][0]
    assert not other.every_word and not other.found_by_registered_name and other.similarity >= far.similarity
    assert evidence(other, city_given=False)[0] == f"not found by its registered name (similarity {other.similarity}/100)"
    assert wording.possible_caution(other.found_by_registered_name) == wording.POSSIBLE_CAUTION_NOT_BY_NAME


def test_a_company_found_by_its_own_name_and_by_a_trade_name_is_on_the_list_once():
    backend = FakeBackend([HEAD_OFFICE, SUPPLY], [trade_name(HEAD_OFFICE, "SUNNY SUBS CATERING")])
    pool = search_pool(backend, "Sunny Subs")
    assert sorted(c.company.document_number for c in pool) == ["T00000000001", "T00000000002"]   # two companies, not three
    head_office = next(c for c in pool if c.company is HEAD_OFFICE)
    assert head_office.exact_name and head_office.trade_name.trade_name == "SUNNY SUBS CATERING"   # its own name still decides its level, and the trade name is beside it
    assert match_level(head_office, city_given=False) == "Strong"


def test_of_several_trade_names_a_candidate_carries_the_one_that_fits_the_typed_name_best():
    names = [
        trade_name(OPERATOR, "SUNNY SUBS OAKLEAF", registration="X26000900002"),
        trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK", registration="X26000900003"),   # holds every typed word
        trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK", registration="X26000900001"),   # the same name registered twice: the lower number wins
    ]
    kept, every_word, similarity = best_trade_names(name_key("Sunny Subs Bartram Park"), names)["T00000000003"]
    assert (kept.registration_number, every_word, similarity) == ("X26000900001", True, 100)
    kept, every_word, _ = best_trade_names(name_key("Sunny Subs Oakleaf"), names)["T00000000003"]
    assert (kept.registration_number, every_word) == ("X26000900002", True)
    kept, every_word, _ = best_trade_names(name_key("Sunny Subs Bartram Parkway"), [names[0], names[1]])["T00000000003"]
    assert (kept.registration_number, every_word) == ("X26000900003", False)   # neither name holds PARKWAY, so the closer of the two is kept
    two = [trade_name(OPERATOR, "SUNNY SUB", registration="X26000900004"),                              # nearer to what is typed (98), and it lacks the word SUBS
           trade_name(OPERATOR, "SUNNY SUBS OF NORTH CENTRAL FLORIDA", registration="X26000900005")]    # further (85), and it holds both typed words
    kept, every_word, similarity = best_trade_names(name_key("Sunny Subs"), two)["T00000000003"]
    assert (kept.registration_number, every_word, similarity) == ("X26000900005", True, 85)   # holding every typed word comes before the similarity


def test_a_trade_name_that_is_not_active_is_never_used_whatever_the_backend_hands_over():
    # The database's query already leaves these out. This is the second lock: a cancelled name is not a name the company trades under today.
    for status in ("cancelled", "expired"):
        backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK", status=status)])
        pool = search_pool(backend, "Sunny Subs Bartram Park")
        assert [c.company.document_number for c in pool] == ["T00000000001"]   # the operator does not join the candidates
    mixed = [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK", registration="X26000900001", status="cancelled"),
             trade_name(OPERATOR, "SUNNY SUBS OAKLEAF", registration="X26000900002")]
    kept = best_trade_names(name_key("Sunny Subs Bartram Park"), mixed)["T00000000003"][0]
    assert kept.registration_number == "X26000900002"                     # the active one is kept, though the cancelled one fits better


def test_the_city_still_comes_first_for_a_company_found_through_a_trade_name():
    # Rule S2's order: every word, then the city, and only then whose record the name is in. So with a city given, a
    # shop's operator in that city stands above a company elsewhere whose own name holds the typed words.
    elsewhere = company("T00000000004", "SUNNY SUBS OF JACKSONVILLE LLC", city="JACKSONVILLE")
    backend = FakeBackend([elsewhere], [trade_name(OPERATOR, "SUNNY SUBS")])   # the operator's trade name is exactly what is typed, and it is in GAINESVILLE
    assert [c.company.document_number for c in search_pool(backend, "Sunny Subs", "Gainesville")] == ["T00000000003", "T00000000004"]
    assert [c.company.document_number for c in search_pool(backend, "Sunny Subs", "Jacksonville")] == ["T00000000004", "T00000000003"]
    v1 = search_pool(backend, "Sunny Subs", order=by_similarity_then_city)
    assert [c.company.document_number for c in v1] == ["T00000000004", "T00000000003"]   # search version 1's order reads no trade name, as before


def test_a_company_found_by_its_own_name_stands_before_one_found_through_a_trade_name_alone():
    # The live search of Dec 4, 2026 listed four operators of a brand above the brand's own company, the only Strong
    # match on the page: a trade name has no legal ending, so it measured 100, and the company's own name measured less.
    # With no city to tell them apart, the company whose REGISTERED name is the typed name comes first. Since Dec 18, 2026
    # the company that trades under exactly the typed name comes right after it, above the longer registered name: until
    # then it stood under every company that is there by its own name (typed_trade_names_first).
    operator = company("T00000000000", "BLUE HERON FOODS INC", city="OCALA")     # the lowest number, so a tie on everything else would put it first
    backend = FakeBackend([HEAD_OFFICE, SUPPLY], [trade_name(operator, "SUNNY SUBS")])
    pool = search_pool(backend, "Sunny Subs")
    assert [c.company.entity_name for c in pool] == ["SUNNY SUBS, INC.", "BLUE HERON FOODS INC", "SUNNY SUBS SUPPLY, LLC"]
    head, found, supply = pool
    assert head.exact_name and head.similarity < 100 and found.trade_similarity == 100   # the measured numbers alone would put the operator first
    assert [through_a_trade_name_alone(c) for c in pool] == [False, True, False]
    assert (similarity_for_order(head), similarity_for_order(supply), similarity_for_order(found)) == (head.similarity, supply.similarity, 100)
    assert [match_level(c, False) for c in pool] == ["Strong", "Possible", "Possible"]   # the levels are what they were: only the order reads the trade name
    before_f2 = search_pool(FakeBackend([HEAD_OFFICE, SUPPLY]), "Sunny Subs")
    assert [c.company.document_number for c in (head, supply)] == [c.company.document_number for c in before_f2]   # the two found by their own names stand as they stood, one before the other


def test_a_trade_name_moves_a_company_its_own_name_already_found_only_when_it_is_the_typed_name():
    # A company whose registered name holds the typed words keeps the place that name gives it when its trade name is a
    # longer name. Until Dec 18, 2026 it kept that place whatever it traded under. Since then a company that trades
    # under the typed name itself goes to the top of its group (typed_trade_names_first), found by its own name or not.
    nearer = company("T00000000005", "SUNNY SUBS OCALA LLC", city="OCALA")
    further = company("T00000000006", "SUNNY SUBS OF NORTH CENTRAL FLORIDA LLC", city="OCALA")
    plain = search_pool(FakeBackend([nearer, further]), "Sunny Subs")
    assert [c.company.document_number for c in plain] == ["T00000000005", "T00000000006"]
    longer = search_pool(FakeBackend([nearer, further], [trade_name(further, "SUNNY SUBS BARTRAM PARK")]), "Sunny Subs")   # a trade name that holds the words and is not the typed name
    assert [c.company.document_number for c in longer] == ["T00000000005", "T00000000006"] and not longer[1].trades_under_typed_name
    assert longer[1].trade_every_word and not through_a_trade_name_alone(longer[1])   # the trade name is on its card, and it did not move the company up
    with_one = search_pool(FakeBackend([nearer, further], [trade_name(further, "SUNNY SUBS")]), "Sunny Subs")   # the further one trades under exactly the typed name
    assert [c.company.document_number for c in with_one] == ["T00000000006", "T00000000005"]
    assert with_one[0].trade_similarity == 100 and with_one[0].trades_under_typed_name and not through_a_trade_name_alone(with_one[0])
    the_other = search_pool(FakeBackend([nearer, further], [trade_name(nearer, "SUNNY SUBS")]), "Sunny Subs")   # now the NEARER one has the trade name
    assert [c.company.document_number for c in the_other] == ["T00000000005", "T00000000006"]   # it was first already, and it stays first
    assert the_other[0].trade_similarity == 100 and not through_a_trade_name_alone(the_other[0])


def test_companies_there_through_the_same_trade_name_are_ordered_by_their_own_names_before_their_numbers():
    # A brand's shops are often run by many companies, each registered to trade under exactly the brand's name. Each
    # one's trade name is then as near to the typed name as can be, so that similarity ties, and the tie goes to the
    # registered name: the company whose own name is nearer comes first. Without that step the lower document number
    # would win, which says nothing about either company.
    far = company("T00000000004", "BLUE HERON FOODS INC", city="OCALA")          # the lower number, and a name far from what was typed
    near = company("T00000000009", "SUNNY SUB SHOP INC", city="OCALA")           # the higher number, and a nearer name, which still lacks the typed word SUBS
    backend = FakeBackend([], [trade_name(far, "SUNNY SUBS", registration="X26000900004"), trade_name(near, "SUNNY SUBS", registration="X26000900009")])
    pool = search_pool(backend, "Sunny Subs")
    assert [through_a_trade_name_alone(c) for c in pool] == [True, True]         # neither registered name holds both typed words
    assert [(c.trade_every_word, c.trade_similarity) for c in pool] == [(True, 100), (True, 100)]   # both trade names are exactly the typed name
    assert pool[0].similarity > pool[1].similarity                               # the registered names are not equally near
    assert [c.company.document_number for c in pool] == ["T00000000009", "T00000000004"]


def test_two_companies_there_through_trade_names_alone_are_ordered_by_how_near_their_trade_names_are():
    # The fourth part of the order. One company trades under exactly the typed name, and its own name is far from it.
    # The other trades under a longer name, and its own name is much nearer. The trade names decide: 100 before 90.
    exact = company("T00000000004", "BLUE HERON FOODS INC", city="OCALA")        # own name 45 of 100
    longer = company("T00000000002", "SUNNY SUB SHOP INC", city="OCALA")         # own name 91 of 100, and it lacks the typed word SUBS
    backend = FakeBackend([], [trade_name(exact, "SUNNY SUBS", registration="X26000900004"), trade_name(longer, "SUNNY SUBS OF OCALA", registration="X26000900002")])
    pool = search_pool(backend, "Sunny Subs")
    assert [through_a_trade_name_alone(c) for c in pool] == [True, True]
    assert [(c.trade_similarity, c.similarity) for c in pool] == [(100, 45), (90, 91)]   # the own names alone would put them the other way round
    assert [c.company.document_number for c in pool] == ["T00000000004", "T00000000002"]


def test_a_trade_name_that_lacks_a_typed_word_brings_its_company_in_after_the_companies_found_by_their_own_names():
    # "Sunny Subs Bartram Parkway" is typed, and nobody's name or trade name holds PARKWAY. The head office and the
    # supply company were found by their own names (84 and 82 of 100). The two operators are there only because the
    # trade-name step found them, so they come after, and between themselves the nearer TRADE name goes first,
    # though the other operator's own name is the nearer of the two.
    second_operator = company("T00000000007", "RED CRANE FOODS INC", city="OCALA")                                          # own name 40 of 100
    backend = FakeBackend([HEAD_OFFICE, SUPPLY], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM"),                               # own name 48, trade name 93
                                                  trade_name(second_operator, "SUNNY SUBS BARTRAM PARK", registration="X26000900007")])   # trade name 97
    pool = search_pool(backend, "Sunny Subs Bartram Parkway")
    assert [c.company.document_number for c in pool] == ["T00000000001", "T00000000002", "T00000000007", "T00000000003"]
    assert [c.every_word or c.trade_every_word for c in pool] == [False] * 4     # nobody holds every typed word: all four are in the second group of step 1
    assert [through_a_trade_name_alone(c) for c in pool] == [False, False, True, True]
    assert [similarity_for_order(c) for c in pool] == [pool[0].similarity, pool[1].similarity, 97, 93]
    assert pool[2].similarity < pool[3].similarity                               # by their own names the two operators would stand the other way round
    assert trade_name_evidence(pool[2]) and trade_name_evidence(pool[3])         # each card still gets its line
    assert [match_level(c, False) for c in pool] == ["Possible"] * 4


def test_a_near_trade_name_does_not_move_a_company_that_its_own_name_found():
    # The supply company was found by its own name. A trade name of its own that is near the typed name, and lacks a
    # word of it, changes nothing about its place: the line goes on its card, and the order is its own name's.
    plain = search_pool(FakeBackend([HEAD_OFFICE, SUPPLY]), "Sunny Subs Bartram Parkway")
    with_one = search_pool(FakeBackend([HEAD_OFFICE, SUPPLY], [trade_name(SUPPLY, "SUNNY SUBS BARTRAM PARK")]), "Sunny Subs Bartram Parkway")
    assert [c.company.document_number for c in plain] == [c.company.document_number for c in with_one] == ["T00000000001", "T00000000002"]
    assert with_one[1].trade_similarity == 97 and with_one[1].found_by_registered_name and not through_a_trade_name_alone(with_one[1])
    assert similarity_for_order(with_one[1]) == with_one[1].similarity


def test_a_company_whose_own_name_lacks_a_typed_word_moves_up_when_its_trade_name_holds_them_all():
    # What leg F2 does change among the companies the search already found. Both were found by their own names, and
    # both lack the typed word SUBS. One of them is registered to trade under exactly the typed name, so it passes
    # step 1 of the order through that trade name, and it now stands above the other, whose own name is nearer.
    nearer = company("T00000000002", "SUNNY SUB SHOP INC", city="OCALA")         # 91 of 100
    trades_under_it = company("T00000000008", "SUNNY SIDE SUB CO", city="OCALA")
    plain = search_pool(FakeBackend([nearer, trades_under_it]), "Sunny Subs")
    assert [c.every_word for c in plain] == [False, False] and plain[0].similarity > plain[1].similarity
    assert [c.company.document_number for c in plain] == ["T00000000002", "T00000000008"]
    lifted = search_pool(FakeBackend([nearer, trades_under_it], [trade_name(trades_under_it, "SUNNY SUBS")]), "Sunny Subs")
    assert [c.company.document_number for c in lifted] == ["T00000000008", "T00000000002"]
    assert through_a_trade_name_alone(lifted[0]) and lifted[0].found_by_registered_name   # its own name did not hold the words, and its trade name does


def test_a_company_lifted_by_a_longer_trade_name_stands_after_one_whose_own_name_holds_every_typed_word():
    # Both companies were found by their own names. One holds every typed word in its registered name. The other lacks
    # a typed word, its registered name is NEARER, and it trades under a name that holds every typed word. The trade
    # name lifts it into the first group of step 1, and there it stands after the company whose own name holds the
    # words (step 3 of rule S2).
    holds_the_words = company("T00000000006", "SUNNY SUBS OF NORTH CENTRAL FLORIDA LLC", city="OCALA")
    lifted = company("T00000000002", "SUNNY SUB SHOP INC", city="OCALA")         # the lower number, so a tie on everything else would put it first
    pool = search_pool(FakeBackend([holds_the_words, lifted], [trade_name(lifted, "SUNNY SUBS BARTRAM PARK")]), "Sunny Subs")
    assert [c.company.document_number for c in pool] == ["T00000000006", "T00000000002"]
    first, second = pool
    assert first.every_word and not second.every_word and second.trade_every_word and not second.trades_under_typed_name
    assert second.similarity > first.similarity and second.found_by_registered_name   # nearer by its own name and found by it: only the trade_every_word case keeps it second
    assert through_a_trade_name_alone(second) and not through_a_trade_name_alone(first)
    # Since Dec 18, 2026 the same company goes first when the name it trades under is the typed name itself, and the brand's
    # own company, whose REGISTERED name is the typed name, still leads: the order of Dec 4, 2026, which put operators
    # above the brand's own company, has not come back.
    exact = search_pool(FakeBackend([holds_the_words, lifted, HEAD_OFFICE], [trade_name(lifted, "SUNNY SUBS")]), "Sunny Subs")
    assert [c.company.document_number for c in exact] == ["T00000000001", "T00000000002", "T00000000006"]
    assert exact[0].exact_name and exact[1].trades_under_typed_name and not exact[1].exact_name


def test_a_company_that_only_the_trade_step_returned_takes_the_place_its_own_name_gives_it():
    # One of the ways a company can stand lower than before leg F2. A company whose registered name holds every typed
    # word, and that the registered-name step did not return, joins through its trade name. It is there by its own
    # name, so it is ordered by that name's similarity and not by the trade name's 100, and it can stand above a
    # company that was found before.
    found_before = company("T00000000006", "SUNNY SUBS OF NORTH CENTRAL FLORIDA LLC", city="OCALA")   # 85 of 100
    joins = company("T00000000012", "SUNNY BEACH SUBS LLC", city="OCALA")        # 88 of 100, and the typed words stand apart in it
    assert [c.company.document_number for c in search_pool(FakeBackend([found_before]), "Sunny Subs")] == ["T00000000006"]
    pool = search_pool(FakeBackend([found_before], [trade_name(joins, "SUNNY SUBS")]), "Sunny Subs")
    assert [c.company.document_number for c in pool] == ["T00000000012", "T00000000006"]
    first, second = pool
    assert first.every_word and first.found_by_registered_name and not through_a_trade_name_alone(first)
    assert first.trade_similarity == 100 and similarity_for_order(first) == first.similarity == 88   # its own name's number, which is higher than the other's
    assert second.similarity == 85
    nearer = company("T00000000013", "SUNNY SUBS OCALA LLC", city="OCALA")       # 90 of 100: found before, and nearer than the company that joins
    kept = search_pool(FakeBackend([nearer], [trade_name(joins, "SUNNY SUBS BARTRAM PARK")]), "Sunny Subs")
    assert [c.company.document_number for c in kept] == ["T00000000013", "T00000000012"]   # a trade name that holds the words does not carry it past a nearer registered name
    passed = search_pool(FakeBackend([nearer], [trade_name(joins, "SUNNY SUBS")]), "Sunny Subs")
    assert [c.company.document_number for c in passed] == ["T00000000012", "T00000000013"]   # since Dec 18, 2026 the typed name itself, as a trade name, does (typed_trade_names_first)


def test_companies_lifted_by_their_trade_names_are_ordered_among_themselves_by_the_trade_name():
    # Another way a company can stand lower than before leg F2. Both companies were found by their own names, and both
    # lack the typed word SUBS. Each trades under a name that holds every typed word, so both pass step 1 through the
    # trade name, and step 4 orders them by the trade name's similarity: the one that stood first by its own name
    # now stands second. With the two trade names swapped it stands first again.
    shop = company("T00000000002", "SUNNY SUB SHOP INC", city="OCALA")           # 91 of 100
    cafe = company("T00000000014", "SUNNY SUBMARINE CAFE LLC", city="OCALA")     # 85 of 100
    plain = search_pool(FakeBackend([shop, cafe]), "Sunny Subs")
    assert [c.company.document_number for c in plain] == ["T00000000002", "T00000000014"]
    exact, longer = "SUNNY SUBS", "SUNNY SUBS OF OCALA"                           # 100 and 90 of 100
    lifted = search_pool(FakeBackend([shop, cafe], [trade_name(shop, longer), trade_name(cafe, exact, registration="X26000900002")]), "Sunny Subs")
    assert [c.company.document_number for c in lifted] == ["T00000000014", "T00000000002"]
    assert all(through_a_trade_name_alone(c) and c.found_by_registered_name for c in lifted)
    assert [similarity_for_order(c) for c in lifted] == [100, 90] and lifted[0].similarity < lifted[1].similarity
    swapped = search_pool(FakeBackend([shop, cafe], [trade_name(shop, exact), trade_name(cafe, longer, registration="X26000900002")]), "Sunny Subs")
    assert [c.company.document_number for c in swapped] == ["T00000000002", "T00000000014"]


def test_the_search_asks_for_trade_names_with_the_same_key_and_pool_and_works_without_them():
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")])
    search_pool(backend, "Sunny Subs, LLC", pool=37)
    assert backend.calls == backend.trade_name_calls == [("SUNNY SUBS LLC", 37), ("SUNNY SUB S LLC", 37)]   # the second is the same name with an 'S in it

    class OnlyRegisteredNames:                                            # the evaluation's two comparison backends look like this: no trade-name step
        def nearest(self, search_key, limit):
            return [HEAD_OFFICE]

    pool = search_pool(OnlyRegisteredNames(), "Sunny Subs")
    assert [c.company.document_number for c in pool] == ["T00000000001"] and pool[0].trade_name is None
    assert search_pool(FakeBackend([], [trade_name(OPERATOR, "SUNNY SUBS")]), "   ") == []   # nothing typed: nobody is asked, and no trade name is offered


class AnswersByKey:
    """Step 1 that answers some search keys and no others. FakeBackend hands back everything it holds whatever the key, so it cannot show a company that one spelling misses."""

    def __init__(self, names, trade_names=None):
        self.names, self.trade_names = names, trade_names or {}           # search key -> what the index finds under it

    def nearest(self, search_key, limit):
        return self.names.get(search_key, [])[:limit]

    def by_trade_name(self, search_key, limit):
        return self.trade_names.get(search_key, [])[:limit]


def test_an_and_finds_a_name_registered_with_an_ampersand_and_an_ampersand_finds_a_registered_and():
    # What the live app did on Dec 23, 2026, with invented companies. A chain's name typed with "and", and with an s it does not have,
    # found nobody, and typed with "&" it was found. Postgres measures the word similarity of IBIS AND REED to IBIS REED ROOFING LLC
    # as 0.714, under the cut-off of 0.75, and of IBIS REED to it as 1. The other way round it is the same: IBIS REED to IBIS AND REED
    # ROOFING LLC is 0.714. So each name below is found under its own spelling alone.
    # The limit is 1 here, and it is the limit of each question: all four are on the list only when no question takes another's room.
    with_ampersand = company("T00000000001", "IBIS & REED ROOFING, LLC")
    with_the_word = company("T00000000002", "IBIS AND REED ROOFING, LLC")
    brand_with_ampersand = trade_name(company("T00000000003", "SHOPKEEPER ONE LLC"), "IBIS & REED")
    brand_with_the_word = trade_name(company("T00000000004", "SHOPKEEPER TWO LLC"), "IBIS AND REED", registration="X26000900002")
    backend = AnswersByKey({"IBIS REED": [with_ampersand], "IBIS AND REED": [with_the_word]},
                           {"IBIS REED": [brand_with_ampersand], "IBIS AND REED": [brand_with_the_word]})
    for typed in ("Ibis and Reed", "Ibis & Reed", "IBIS&REED"):
        found = search_pool(backend, typed, pool=1)
        assert {c.company.document_number for c in found} == {"T00000000001", "T00000000002", "T00000000003", "T00000000004"}
    assert numbers(search_pool(AnswersByKey({"IBIS REEDS": [with_ampersand]}), "Ibis and Reeds")) == ["T00000000001"]    # the extra s: IBIS AND REEDS finds nobody
    assert numbers(search_pool(AnswersByKey({}, {"IBIS REEDS": [brand_with_ampersand]}), "Ibis and Reeds")) == ["T00000000003"]


@pytest.mark.parametrize("typed,asked", [
    ("Kestrel and Reed, LLC", ["KESTREL AND REED LLC", "KESTREL REED LLC"]),       # the typed spelling is asked for first
    ("KESTREL AND REED", ["KESTREL AND REED", "KESTREL REED"]),                    # however the word is typed
    ("Kestrel And Reed", ["KESTREL AND REED", "KESTREL REED"]),
    ("Kestrel & Reed, LLC", ["KESTREL REED LLC", "KESTREL AND REED LLC"]),
    ("Kestrel and Reed and Son", ["KESTREL AND REED AND SON", "KESTREL REED SON"]),        # every "and" of the name, not only the first
    ("Kestrel & Reed & Son", ["KESTREL REED SON", "KESTREL AND REED AND SON"]),
    ("Kestrel & Reed and Son", ["KESTREL REED AND SON", "KESTREL REED SON", "KESTREL AND REED AND SON"]),
    ("5 and 10 Store", ["5 AND 10 STORE", "5 10 STORE"]),
    ("S and S", ["S AND S", "S S"]),
    ("Marlow and Co", ["MARLOW AND CO", "MARLOW CO"]),                    # the lookup then drops the CO: see the test of what is kept
    ("Anderson Land", ["ANDERSON LAND"]),                                 # the letters inside a longer word are not the word
    ("And LLC", ["AND LLC"]),                                             # never LLC alone, which is in millions of names and takes the index seconds
    ("Kestrel Reed and", ["KESTREL REED AND"]),                                 # with no word after it, it stands for no "&"
    ("And", ["AND"]),
])
def test_step_1_is_asked_once_for_each_spelling_of_an_and(typed, asked):
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS")])
    search_pool(backend, typed, pool=37)
    assert backend.calls == backend.trade_name_calls == [(key, 37) for key in asked]


@pytest.mark.parametrize("typed,asked", [
    ("Zelmas Pizza", ["ZELMAS PIZZA", "ZELMA S PIZZA"]),                  # the register stores ZELMA'S PIZZA as ZELMA S PIZZA
    ("Zelma's Pizza", ["ZELMA S PIZZA", "ZELMAS PIZZA"]),                 # and a typed 'S looks for the name without it
    ("Zelma\u2019s Pizza", ["ZELMA S PIZZA", "ZELMAS PIZZA"]),            # the curly apostrophe of a phone
    ("ZQS Pizza", ["ZQS PIZZA", "ZQ S PIZZA"]),
    ("Zelmas and Finch", ["ZELMAS AND FINCH", "ZELMAS FINCH", "ZELMA S AND FINCH", "ZELMA S FINCH"]),   # in every spelling of the "and"
    ("Zelma's & Finch", ["ZELMA S FINCH", "ZELMA S AND FINCH", "ZELMAS FINCH", "ZELMAS AND FINCH"]),
    ("Zephyr Services", ["ZEPHYR SERVICES"]),                             # a plain plural costs no lookup, and it is the slowest one
    ("Zephyr Glass", ["ZEPHYR GLASS"]), ("S Zephyr", ["S ZEPHYR"]),       # GLAS'S is no name, and a lone S has nothing before it
    ("JS Zephyr", ["JS ZEPHYR"]), ("J's Zephyr", ["J S ZEPHYR"]),   # nothing extra for two letters, either way: initials are the slowest lookup
    ("O'Shea Pizza", ["O SHEA PIZZA"]),                                   # only an 'S at the end of a word: Andres was asked about JOE'S
])
def test_step_1_is_asked_for_a_name_with_and_without_its_apostrophe(typed, asked):
    backend = FakeBackend([HEAD_OFFICE], [trade_name(OPERATOR, "SUNNY SUBS")])
    search_pool(backend, typed, pool=37)
    assert backend.calls == backend.trade_name_calls == [(key, 37) for key in asked]


@pytest.mark.parametrize("typed,registered", [
    ("zelmas pizza", "ZELMA'S PIZZA, LLC"), ("Zelma's Pizza", "ZELMAS PIZZA INC"), ("Zelma\u2019s Pizza", "ZELMAS PIZZA"), ("zelmas pizza", "ZELMA\u2019S PIZZA"),
    ("zelma s pizza", "ZELMA'S PIZZA"),                                   # still the same name, as it was before
    ("zelmas and finch", "ZELMA'S & FINCH LLC"), ("zelma's & finch", "ZELMAS AND FINCH"),
    ("zelmas pizza", "ZELMA`S PIZZA"), ("zelmas pizza", "ZELMA\u2018S PIZZA"), ("zelmas pizza", "ZELMA\u00b4S PIZZA"), ("studio 5s", "STUDIO 5'S"), ("js pizza", "J'S PIZZA"),
])
def test_a_name_with_and_without_its_apostrophe_is_one_name(typed, registered):
    # Andres's answer of Dec 24, 2026: "joes" and "joe's" are the same word. Before it, JOE'S was the two words JOE S.
    [found] = rank([company("T00000000601", registered)], typed)
    assert found.exact_name and found.every_word and match_level(found, city_given=False) == "Strong"
    [traded] = rank([], typed, trade_names=[trade_name(company("T00000000602", "INVENTED HOLDINGS LLC"), registered)])
    assert traded.trade_every_word


def test_only_an_s_after_the_apostrophe_closes_up():
    assert not same_name("OSheas Pizza", "O'SHEA'S PIZZA") and not same_name("DAngelo Roofing", "D'ANGELO ROOFING")
    assert same_name("O'Sheas Pizza", "O'SHEA'S PIZZA")                   # the first apostrophe is read as it was
    assert not same_name("Zelma Pizza", "ZELMA'S PIZZA") and not same_name("Zelmaspa", "ZELMA'SPA")


def test_a_name_registered_with_its_apostrophe_is_found_and_takes_its_place_by_zip_code():
    registered, elsewhere = zipped("T00000000611", "ZELMA'S EAST INC.", "32259"), zipped("T00000000612", "ZELMAS PIZZA LLC", "33130")
    brand = placed(company("T00000000613", "INVENTED HOLDINGS LLC"), "ZELMA'S", "X26000900613", zip_code="32259")
    backend = AnswersByKey({"ZELMAS": [elsewhere], "ZELMA S": [registered]}, {"ZELMA S": [brand]})
    assert set(numbers(search_pool(backend, "zelmas"))) == {"T00000000611", "T00000000612", "T00000000613"}
    assert set(numbers(search_pool(backend, "zelmas", zip_code="32259"))[:2]) == {"T00000000611", "T00000000613"}   # ahead of the name typed letter for letter in another place


def test_a_name_with_an_apostrophe_that_only_its_trade_name_brought_in_counts_as_found_by_its_own_name():
    # A card says "The search did not find this company by its registered name" from this field, and that would be untrue here.
    [found] = rank([], "zelmas pizza", trade_names=[trade_name(company("T00000000641", "ZELMA'S PIZZA OF INVENTVILLE INC"), "ZELMA PIZZERIA")])
    assert found.found_by_registered_name


def test_the_zip_code_of_a_trade_name_with_an_apostrophe_counts():
    # The typed Q'S is the one word QS there, and Q and QS are too far apart to be a typing slip.
    owner = company("T00000000651", "INVENTED HOLDINGS LLC")
    names = [placed(owner, "Q'S ZEPHYR", "X26000900651", zip_code="33130"), placed(owner, "Q'S ZEPHYR", "X26000900652", zip_code="32259")]
    [found] = rank([], "qs zephyr", trade_names=names, zip_code="32259")
    assert found.trade_name.registration_number == "X26000900652" and found.trade_zip_agrees and found.zip_comes_first


def test_an_and_joins_the_word_with_its_apostrophe_closed_up():
    assert fits_but_for_the_and("Marlows and Finch", "MARLOW'S & FINCH LLC") and fits_but_for_the_and("Marlow's & Finch", "MARLOWS AND FINCH")
    assert fits_but_for_the_and("Marlow s and Finch", "MARLOW'S & FINCH LLC") and fits_but_for_the_and("Marlow's and Finch", "MARLOW S & FINCH")   # a lone S, typed or registered
    assert not fits_but_for_the_and("Marlows and Finch", "QUIMBY'S & FINCH MARLOWS")   # the "and" joins another word


def test_a_name_that_the_other_spelling_brings_in_has_to_fit_the_typed_one():
    backend = AnswersByKey({"ZELMA S PIZZA": [company("T00000000671", "ZELMA'S PIZZA LLC"), company("T00000000672", "ZELMA'S ROOFING LLC")]})
    assert numbers(search_pool(backend, "Zelmas Pizza")) == ["T00000000671"]


def test_the_zip_code_of_a_registered_name_with_an_apostrophe_counts():
    [found] = rank([replace(company("T00000000681", "Q'S ZEPHYR LLC"), principal_zip="32259")], "qs zephyr", zip_code="32259")
    assert found.zip_comes_first


def test_a_name_in_both_other_spellings_has_to_pass_both_tests():
    backend = AnswersByKey({"ZELMA S FINCH": [company("T00000000661", "ZELMA'S & FINCH LLC"), company("T00000000662", "ZELMA'S FINCH FARM LLC"), company("T00000000663", "ZELMA & FINCH LLC")]})
    assert numbers(search_pool(backend, "Zelmas and Finch")) == ["T00000000661"]


def test_a_number_beside_an_apostrophe_is_read_as_a_part_of_the_name():
    backend = AnswersByKey({"ZELMA S 33109": [company("T00000000621", "ZELMA'S 33109 LLC")]})
    assert name_or_zip_code(backend, "zelmas", "33109", "zelmas 33109") == ("zelmas 33109", "")


@pytest.mark.parametrize("typed,registered,joins", [
    ("zelmas pizza", "ZELMA'S PIZZA", True), ("zelmmas pizza", "ZELMA'S PIZZA", True),   # with a slip too
    ("zelma's pizza", "ZELMAS PIZZA OF INVENTVILLE", True),
    ("zelmas pizza", "ZELMA'S ROOFING", False),                           # a typed word is missing from it
    ("zelma pizza", "ZELMA'S PIZZA", False),                              # nothing typed ends in S, so no apostrophe was left out
    ("zelmas pizza", "ZELMAS PIZZA", False),                              # neither has one: the typed spelling finds it already
    ("zelmas pizza", "ZELMAS PIZZA AT QUIMBY'S", False),                  # its 'S belongs to another word
])
def test_which_names_join_from_the_lookup_with_the_apostrophe(typed, registered, joins):
    assert fits_but_for_the_apostrophe(typed, registered) is joins


def test_the_other_spelling_of_an_and_does_not_bring_in_names_with_an_apostrophe():
    # Found by comparing the saved notes on Dec 24, 2026: "Rupp and Company" is asked for as RUPP COMPANY too, and every kind of RUPP'S came with it.
    backend = AnswersByKey({"ZELMA COMPANY": [company("T00000000631", "ZELMA'S ROOFING INC")], "ZELMA S COMPANY": [company("T00000000632", "ZELMA'S PAINTING INC")]})
    assert search_pool(backend, "Zelma and Company") == [] and search_pool(backend, "Zelmas and Company") == []


def test_everything_that_the_typed_spelling_finds_is_kept_and_so_are_the_answers_of_every_other_spelling():
    no_and = company("T00000000001", "IBIS REED ROOFING LLC")             # neither has an "and" or a "&", and both are near the name as typed
    brand = trade_name(company("T00000000002", "SHOPKEEPER ONE LLC"), "IBIS REED ROOFING")
    assert set(numbers(search_pool(AnswersByKey({"IBIS AND REED ROOFING": [no_and]}, {"IBIS AND REED ROOFING": [brand]}), "Ibis and Reed Roofing"))) == {"T00000000001", "T00000000002"}
    registered = {"IBIS REED AND SONS": "IBIS & REED AND SONS INC", "IBIS REED SONS": "IBIS & REED & SONS INC", "IBIS AND REED AND SONS": "IBIS AND REED AND SONS INC"}
    names = {key: [company(f"T0000000010{n}", name)] for n, (key, name) in enumerate(registered.items())}
    brands = {key: [trade_name(company(f"T0000000020{n}", f"SHOPKEEPER {n} LLC"), name, registration=f"X2600090020{n}")] for n, (key, name) in enumerate(registered.items())}
    assert len(search_pool(AnswersByKey(names, brands), "Ibis & Reed and Sons")) == 6

    shop = company("T00000000003", "IBIS REED TILING LLC")                # one company found three ways: its card carries the trade name nearest the typed one, whichever spelling found that
    farther, nearer = trade_name(shop, "IBIS AND REED ROOFING RESTORATION"), trade_name(shop, "IBIS & REED", registration="X26000900002")
    (card,) = search_pool(AnswersByKey({"IBIS AND REED": [shop]}, {"IBIS AND REED": [farther], "IBIS REED": [nearer]}), "Ibis and Reed")
    assert card.trade_name == nearer[1]

    class OnlyRegisteredNames:                                            # a backend with no trade-name step is asked for both spellings too
        def nearest(self, search_key, limit):
            return names.get(search_key, [])

    assert len(search_pool(OnlyRegisteredNames(), "Ibis & Reed and Sons")) == 3


@pytest.mark.parametrize("somebody_found", [False, True])                 # by the typed spelling too, under the very name typed: the test of the others is the same
@pytest.mark.parametrize("typed,other_spelling,dropped,joins", [
    ("Marlow and Company", "MARLOW COMPANY",                              # the lookup leaves a legal ending out, so this question is MARLOW alone
     ["MARLOW LAND LLC", "MARLOW PAD LLC", "MARLOW TILE & STONE LLC", "MARLOW & SONS INC"], ["MARLOW & COMPANY LLC", "MARLOW & CO"]),
    ("J and J Topiary", "J J TOPIARY",                                    # one J is enough for the every-word test, so each of these holds every typed word
     ["D & J TOPIARY INC", "J & B TOPIARY INC", "L J & S TOPIARY INC", "J TOPIARY LLC", "J & JONES TOPIARY INC"], ["J & J TOPIARY INC"]),
    ("Ibis & Reed Roofing", "IBIS AND REED ROOFING", ["HERON AND REED ROOFING LLC"], ["IBIS AND REED ROOFING INC"]),   # and the other way round
    ("Ibis and Reeds", "IBIS REEDS", ["IBIS REEDSVILLE LLC", "IBIS REEDS LLC"], ["IBIS & REED ROOFING, LLC"]),         # a slip beside the "and" does not keep a company out
    ("Herron Plumbing and Air Conditioning", "HERRON PLUMBING AIR CONDITIONING",       # a slip in the word that tells the company apart, and trade words around the "and"
     ["MARLOW PLUMBING & AIR CONDITIONING INC", "J & B PLUMBING & AIR CONDITIONING INC"], ["HERON PLUMBING & AIR CONDITIONING INC"]),
])
def test_of_the_other_spellings_answers_only_the_ones_that_fit_the_typed_name_but_for_the_and_are_kept(typed, other_spelling, dropped, joins, somebody_found):
    # The other spelling can be a broad question. The reviews of this change found companies on the real register that only it brings back, that
    # have another name, and that took the page from the company meant. A trade name has to pass the same test, so every name is tried as both.
    others = [*dropped, *joins]
    companies = [company(f"T0000000010{n}", name) for n, name in enumerate(others)]
    brands = [trade_name(company(f"T0000000020{n}", f"SHOPKEEPER {n} LLC"), name, registration=f"X2600090010{n}") for n, name in enumerate(others)]
    meant = [company("T00000000001", f"{typed.upper()}, INC.")] if somebody_found else []
    pool = search_pool(AnswersByKey({name_key(typed): meant, other_spelling: companies}, {other_spelling: brands}), typed)
    assert set(numbers(pool)) == {c.document_number for c in meant} | {f"T00000000{kind}0{others.index(name)}" for name in joins for kind in (1, 2)}


@pytest.mark.parametrize("typed,registered,fits", [
    ("Heron and Ibis and Reed", "HERON IBIS & REED, INC.", True),         # any "and" of the typed name can be the one, here the second
    ("Ibis and Reed and Sons", "IBIS & REED SONS, INC.", True),           # and here the first
    ("Ibis and Reed", "HERON & IBIS & REED, INC.", True),                 # and any of the registered name
    ("Ibis and Reed", "IBIS & REED & SONS, INC.", True),
    ("Ibis & Reed", "IBIS AND REED & SONS, INC.", True),                  # a registered name can hold both
    ("Herons and Reed", "HERON & REED, LLC", True),                       # a slip on the left of it
    ("Ibis Company and Reed", "IBIS CO & REED, LLC", True),               # CO is 80 to COMPANY, the least that counts
    ("The Ibis and Reed, LLC", "IBIS & REED, INC.", True),                # THE and a legal ending do not count
    ("Heron and Ibis Reed", "HERON REED & IBIS, INC.", False),            # every word is there, and the "&" joins two others
    ("Ibis and Reed", "IBIS & HERON & REED, INC.", False),                # or each of them with a third
    ("Reed and Ibis", "IBIS & REED LLC", False),                          # or the same two the other way round
    ("Ibis and Reed", "IBIS REED &", False),                              # a "&" with nothing after it joins nothing
    ("Ibis Reed", "IBIS & REED LLC", False),                              # nothing typed to compare
])
def test_a_name_fits_when_it_has_every_typed_word_and_joins_the_same_two(typed, registered, fits):
    assert fits_but_for_the_and(typed, registered) is fits


def test_a_company_under_the_typed_name_keeps_its_place_on_the_page():
    # Rule S2 puts the typed city before the nearer name. The second review of this change found that five "&" companies in the typed city
    # could so take the page from the company elsewhere whose name was typed letter for letter, which was on it before.
    in_the_city = [company(f"T0000000010{n}", f"IBIS & REED {word} LLC", city="ORLANDO") for n, word in enumerate(["ROOFING", "TILING", "FARMS", "TOWING", "DAIRY"])]
    longer = company("T00000000002", "IBIS AND REED FLORISTS LLC", city="ORLANDO")
    same_longer_name = company("T00000000005", "IBIS AND REED FLORISTS LLC", city="NAPLES")
    exact = [company("T00000000001", "IBIS AND REED, INC.", city="TALLAHASSEE"), company("T00000000004", "IBIS AND REED LLC", city="NAPLES")]
    found = numbers(search_pool(AnswersByKey({"IBIS AND REED": [*exact, longer, same_longer_name], "IBIS REED": in_the_city}), "Ibis and Reed", "Orlando"))
    assert found[:3] == ["T00000000002", "T00000000001", "T00000000004"]  # the page starts as the typed spelling alone starts it
    assert set(found[3:]) == {c.document_number for c in [*in_the_city, same_longer_name]}     # and everyone else comes after, a second company of a name that kept its place too
    trades = trade_name(company("T00000000003", "SHOPKEEPER ONE LLC", city="TALLAHASSEE"), "IBIS AND REED")     # trading under the typed name counts as well
    assert numbers(search_pool(AnswersByKey({"IBIS REED": in_the_city}, {"IBIS AND REED": [trades]}), "Ibis and Reed", "Orlando"))[0] == "T00000000003"


@pytest.mark.parametrize("typed,key,other_spelling,sign,other_sign", [
    ("Ibis and Reed", "IBIS AND REED", "IBIS REED", "AND", "&"),
    ("Ibis & Reed", "IBIS REED", "IBIS AND REED", "&", "AND"),
])
def test_places_are_held_down_to_the_last_typed_name_of_the_page_and_no_further(typed, key, other_spelling, sign, other_sign):
    added = company("T00000000002", f"IBIS {other_sign} REED AIR", city="ORLANDO")       # a longer name, and the nearest in the typed city: it leads the list when no place is held

    def found(above, name=f"IBIS {sign} REED, INC.", city="TALLAHASSEE", status="A", ending=""):    # so many longer names of the typed city stand above the company meant
        meant = company("T00000000001", name, city=city, status=status)
        longer = [company(f"T0000000010{n}", f"IBIS {sign} REED {word} RESTORATION LLC", city="ORLANDO") for n, word in enumerate(["ROOFING", "TILING", "FARMS", "TOWING", "DAIRY"][:above])]
        return numbers(search_pool(AnswersByKey({key + ending: [meant, *longer], other_spelling + ending: [added]}), typed + ending, "Orlando"))

    assert found(above=4)[4] == "T00000000001"                            # the fifth place is on the page, so it is held
    assert found(above=4, status="I")[4] == "T00000000001"                # by an inactive company too
    assert found(above=4, name=f"IBIS {sign} REEDS, INC.", ending=" LLC")[4] == "T00000000001"      # and by a name within two points of the typed one, legal endings aside
    assert found(above=4, name=f"IBIS {sign} REEDER LLC")[0] == "T00000000002"           # REEDER is three points off, or four
    assert found(above=5)[0] == "T00000000002"                            # the sixth place is not on the page
    assert found(above=4, city="ORLANDO")[:2] == ["T00000000001", "T00000000002"]        # nothing below the typed name is held
    florists = trade_name(company("T00000000003", "SHOPKEEPER ONE LLC", city="TALLAHASSEE"), f"IBIS {sign} REED FLORISTS")     # nor is a place by a longer trade name
    assert numbers(search_pool(AnswersByKey({other_spelling: [added]}, {key: [florists]}), typed, "Orlando")) == ["T00000000002", "T00000000003"]
    no_city = AnswersByKey({key: [company("T00000000001", f"IBIS {sign} REED INCORPORATED")], other_spelling: [company("T00000000002", f"IBIS {other_sign} REED AIR")]})
    assert numbers(search_pool(no_city, typed)) == ["T00000000001", "T00000000002"]      # held with no city typed as well, although its legal ending costs it points


def test_what_the_other_spelling_adds_is_ranked_among_what_was_found_and_in_the_order_asked_for():
    longer = company("T00000000001", "IBIS AND REED ROOFING RESTORATION LLC", city="ORLANDO")
    added = company("T00000000002", "IBIS & REED, INC.", city="NEW YORK", status="I")    # the nearer name, and neither active nor in the typed city
    backend = AnswersByKey({"IBIS AND REED": [longer], "IBIS REED": [added]})
    assert numbers(search_pool(backend, "Ibis and Reed", "Orlando")) == ["T00000000001", "T00000000002"]
    assert numbers(search_pool(backend, "Ibis and Reed", "Orlando", order=by_similarity_then_city)) == ["T00000000002", "T00000000001"]


def test_a_company_that_keeps_its_place_is_not_said_to_be_missed_by_a_name_that_found_it():
    # The typed spelling finds the shop by its trade name alone. Its registered name lacks the typed word REED, so its card says that the search did
    # not find the company by that name. When the other spelling did, that sentence would be untrue. The card carries the trade name whose
    # registration is in the typed city, whichever spelling it has, because both are the name typed.
    shop = company("T00000000001", "IBIS & REEDS, INC.", city="TALLAHASSEE")
    brand, registered_here = trade_name(shop, "IBIS AND REED"), trade_name_in_place(shop, "IBIS & REED", "X26000900002", mailing_city="ORLANDO")
    for by_registered_name, found_so in (([shop], True), ([company("T00000000002", "IBIS & REED ROOFING, LLC")], False)):
        card = search_pool(AnswersByKey({"IBIS REED": by_registered_name}, {"IBIS AND REED": [brand], "IBIS REED": [registered_here]}), "Ibis and Reed", "Orlando")[0]
        assert (card.company, card.trade_name, card.found_by_registered_name) == (shop, registered_here[1], found_so)


@pytest.mark.parametrize("typed,name,similarity,same", [
    ("Ibis and Reed", "IBIS & REED", 100, True),                          # question Q152: one word, so the same name in both directions
    ("Ibis & Reed", "IBIS AND REED", 100, True),
    ("Ibis&Reed", "IBIS AND REED", 100, True),                            # with no space beside the sign as well
    ("Ibis and Reed", "IBIS & REED, LLC", 95, True),                      # the number counts a legal ending, as it always has. The exact-name test does not
    ("Ibis and Reed & Sons", "IBIS & REED AND SONS", 100, True),
    ("Ibis Reed", "IBIS & REED", 100, True),                              # "&" is still read as a space too, so leaving it out costs nothing, as before
    ("Ibis & Reed", "IBIS REED", 100, True),
    ("Ibis Reed", "IBIS AND REED", 91, False),                            # the word itself is not left out: this pair has no "&", and nothing changes for it
    ("Ibis and Reed", "IBIS REED", 91, False),
    ("Ibis and Reed", "IBIS OR REED", 90, False),
    ("Sandy Reed", "S & Y REED", 89, False),                              # the letters AND inside a word are not the word
])
def test_and_and_the_sign_are_one_word_when_two_names_are_compared(typed, name, similarity, same):
    assert (name_similarity(typed, name), same_name(typed, name)) == (similarity, same)


@pytest.mark.parametrize("typed,name", [("Ibis Reed Roofing", "IBIS AND REED ROOFING LLC"), ("Ibis and Reeds", "IBIS AND REED"), ("Marlow", "MARLOW LAND LLC")])
def test_a_pair_with_no_sign_is_compared_once_and_as_before(typed, name):
    assert readings(typed, name) == [(name_key(typed), name_key(name))]
    assert name_similarity(typed, name) == jaro_winkler_similarity(name_key(typed), name_key(name))


@pytest.mark.parametrize("typed", ["Ibis and Reed", "Ibis & Reed"])
@pytest.mark.parametrize("in_the_city,elsewhere", [("IBIS & REED INC", "IBIS AND REED INC"), ("IBIS AND REED INC", "IBIS & REED INC")])
def test_the_typed_city_decides_between_two_namesakes_whichever_way_each_is_written(typed, in_the_city, elsewhere):
    # Until question Q152 was answered, the one under the spelling typed kept its place before its namesake in the typed city.
    here, there = company("T00000000002", in_the_city, city="ORLANDO"), company("T00000000001", elsewhere, city="TAMPA")
    backend = AnswersByKey({"IBIS AND REED": [here if "AND" in in_the_city else there], "IBIS REED": [there if "AND" in in_the_city else here]})
    pool = search_pool(backend, typed, "Orlando")
    assert numbers(pool) == ["T00000000002", "T00000000001"]
    assert [match_level(c, city_given=True) for c in pool] == ["Strong", "Likely"]


def test_a_name_a_letter_away_does_not_stand_before_the_company_meant_in_the_typed_city():
    near, meant = company("T00000000001", "MARLOWE AND FINCH LLC", city="TAMPA"), company("T00000000002", "MARLOW & FINCH LLC", city="ORLANDO")
    assert numbers(search_pool(AnswersByKey({"MARLOW AND FINCH": [near], "MARLOW FINCH": [meant]}), "Marlow and Finch", "Orlando")) == ["T00000000002", "T00000000001"]


def test_a_namesake_in_the_typed_city_stands_with_the_ones_under_the_typed_name_and_before_the_longer_names():
    # A place is held here, for the typed name elsewhere. The namesakes the other spelling adds in the typed city, one registered and one
    # trading under the name there, come before the longer names of the same city.
    held = company("T00000000001", "IBIS AND REED, INC.", city="TAMPA")
    namesake = company("T00000000002", "IBIS & REED LLC", city="ORLANDO")
    trading = trade_name_in_place(company("T00000000003", "SHOPKEEPER ONE LLC", city="TAMPA"), "IBIS & REED", "X26000900003", mailing_city="ORLANDO")
    longer = [company(f"T0000000010{n}", f"IBIS & REED {word} LLC", city="ORLANDO") for n, word in enumerate(["ROOFING", "TILING", "FARMS", "TOWING", "DAIRY"])]
    pool = search_pool(AnswersByKey({"IBIS AND REED": [held], "IBIS REED": [*longer, namesake]}, {"IBIS REED": [trading]}), "Ibis and Reed", "Orlando")
    assert set(numbers(pool)[:3]) == {"T00000000001", "T00000000002", "T00000000003"} and numbers(pool)[2] == "T00000000001"
    assert set(numbers(pool)[3:]) == {c.document_number for c in longer}


def test_namesakes_elsewhere_do_not_push_the_company_of_the_typed_city_off_the_page():
    # Found by the first review on the real register, for "Smith and Sons" and a town: the namesakes the other spelling added, in other cities
    # and most of them inactive, took the places of the company with a longer name in that town.
    held = company("T00000000001", "IBIS AND REED, INC.", city="TAMPA")
    elsewhere = [company(f"T0000000020{n}", "IBIS & REED LLC", city="NAPLES", status="I") for n in range(5)]
    meant = company("T00000000002", "IBIS & REED FENCING LLC", city="ORLANDO")
    pool = search_pool(AnswersByKey({"IBIS AND REED": [held], "IBIS REED": [*elsewhere, meant]}), "Ibis and Reed", "Orlando")
    assert numbers(pool)[:2] == ["T00000000001", "T00000000002"]


def test_the_order_of_registered_names_reads_and_and_the_sign_as_one_word():
    farms, bay = company("T00000000001", "IBIS & REED FARMS LLC"), company("T00000000002", "IBIS AND REED OF TAMPA BAY LLC")
    ranked = rank([bay, farms], "Ibis and Reed")
    assert [(c.company.document_number, c.similarity) for c in ranked] == [("T00000000001", 91), ("T00000000002", 88)]   # letter by letter the first is 83, and second


@pytest.mark.parametrize("typed,registered", [("Ibis and Reed", "IBIS & REED 33109 LLC"), ("Ibis & Reed", "IBIS AND REED 33109 LLC")])
def test_a_number_is_a_part_of_a_name_registered_with_the_other_spelling_too(typed, registered):
    meant = company("T00000000001", registered)
    other = "IBIS REED 33109" if "and" in typed else "IBIS AND REED 33109"
    assert name_or_zip_code(AnswersByKey({other: [meant]}), typed, "33109", f"{typed} 33109") == (f"{typed} 33109", "")


def test_with_no_place_to_hold_the_order_is_the_ranks_alone():
    longer = company("T00000000001", "IBIS AND REED FLORISTS LLC", city="ORLANDO")
    namesake = company("T00000000002", "IBIS & REED LLC", city="TAMPA")
    backend = AnswersByKey({"IBIS AND REED": [longer], "IBIS REED": [namesake]})
    assert numbers(search_pool(backend, "Ibis and Reed", "Orlando")) == ["T00000000001", "T00000000002"]   # the typed city before the nearer name, as for two names with one spelling


def test_a_company_found_by_both_spellings_is_listed_once():
    found = [company("T00000000001", "IBIS & REED INC"), company("T00000000002", "IBIS AND REED INCORPORATED")]
    pool = search_pool(FakeBackend(found), "Ibis and Reed")
    assert pool == rank(found, "Ibis and Reed", limit=None)
    assert {c.company.document_number: match_level(c, city_given=False) for c in pool} == {"T00000000001": "Strong", "T00000000002": "Strong"}
    short = shortlist(pool, city_given=False)
    assert (short.top_level, short.tied_at_top) == ("Strong", 2)          # so the page says that two companies match equally well


@pytest.mark.parametrize("expires, fetched, on, shown", [
    (date(2026, 12, 31), datetime(2026, 12, 3, tzinfo=timezone.utc), date(2026, 12, 31), True),               # its last day
    (date(2026, 12, 31), datetime(2026, 12, 3, tzinfo=timezone.utc), date(2027, 1, 1), True),                 # it ran out after the state's list was read
    (date(2026, 12, 31), datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc), date(2027, 1, 1), True),
    (date(2026, 12, 31), datetime(2027, 1, 1, tzinfo=timezone.utc), date(2027, 1, 1), False),                 # the list was read later, and still gives the old date
    (date(2024, 12, 31), datetime(2026, 12, 3, tzinfo=timezone.utc), date(2026, 12, 25), False),              # it had run out long before
    (date(2031, 12, 31), datetime(2027, 1, 4, tzinfo=timezone.utc), date(2027, 1, 5), True),
])
def test_a_trade_name_leaves_once_a_list_read_after_its_last_day_still_gives_that_day(expires, fetched, on, shown):
    # Decision d51. STILL_LISTED is the same rule in the two queries.
    assert may_still_be_registered(expires, fetched, on) is shown


def test_of_two_registrations_of_one_name_the_one_that_runs_longest_is_carried():
    # A name registered again after its first registration ran out: the card shows the one in force, whatever their numbers.
    old, new = (trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK", number, expires=date(year, 12, 31)) for number, year in (("X21000900001", 2026), ("X26000900001", 2031)))
    for pair in ((old, new), (new, old)):
        [found] = rank([], "sunny subs bartram park", trade_names=list(pair))
        assert found.trade_name is new[1]


def test_the_trade_name_query_is_pinned_word_for_word():
    # Like rule S11's term, this rule lives in the query, and no offline test can RUN a query, so its text is pinned.
    # What it does is measured on the real data in the leg report.
    sql = PostgresBackend.TRADE_NAMES_SQL
    assert sql == (
        "select " + ", ".join("c." + column for column in COMPANY_COLUMNS) + ", " + ", ".join("t." + column for column in TRADE_NAME_COLUMNS) + " "
        "from (select document_number, registration_number from company_search_trade_names as narrow "
        f"where %(key)s <%% name_key and {STILL_LISTED} "
        "order by not (case when string_to_array(name_key, ' ') @> %(words)s::text[] "
        "then string_to_array(regexp_replace(name_key, %(suffixes)s, ''), ' ') @> %(words)s::text[] "
        "else false end), "
        "name_key <-> %(key)s, document_number, registration_number "
        "limit %(limit)s) as nearest "
        "join company_trade_names as t using (document_number, registration_number) "   # the trade name's own row, with its source and fetch time
        "join company_search as c using (document_number) "                # and the company's own row
        "where t.status = 'active'"                                        # asked again of the full table
    )
    assert [sql.count(f"%({name})s") for name in ("key", "suffixes", "words", "limit")] == [2, 1, 2, 1]
    assert sql.count("%(") == 6 and "{" not in sql                        # what was typed travels as values only, as in the name query
    assert "owner" not in sql                                             # no owner of a trade name is read: the tables hold none
    assert [column for column in TRADE_NAME_COLUMNS if column in ("source_url", "fetched_at", "fetched_at_is_approximate")] == ["source_url", "fetched_at", "fetched_at_is_approximate"]


class TradeNameConnection:
    """Stands in for a psycopg connection: it answers the trade-name query with one invented row of a company and its trade name."""

    def __init__(self, fetched_at=TRADE_FETCHED, name="SUNNY SUBS BARTRAM PARK"):
        self.asked, self.fetched_at, self.name = [], fetched_at, name

    def execute(self, sql, params=None):
        self.asked.append((sql, params))
        return self

    def fetchall(self):
        c = OPERATOR
        return [(c.document_number, c.entity_name, c.name_key, c.status_code, c.filing_type, c.file_date, c.principal_address_1,
                 c.principal_city, c.principal_state, c.principal_zip, c.published_on, c.source_url, c.fetched_at, c.fetched_at_is_approximate,
                 c.document_number, self.name, "X26000900001", "active", date(2026, 8, 31), date(2031, 12, 31),
                 TRADE_SOURCE, self.fetched_at, False)]


def test_the_postgres_backend_reads_a_trade_name_and_its_company_from_one_row():
    conn = TradeNameConnection()
    pairs = PostgresBackend(conn).by_trade_name("SUNNY SUBS BARTRAM PARK LLC", 200)
    sql, params = conn.asked[-1]
    assert sql == PostgresBackend.TRADE_NAMES_SQL
    assert params == {"key": "SUNNY SUBS BARTRAM PARK", "limit": 200, "words": ["SUNNY", "SUBS", "BARTRAM", "PARK"], "suffixes": SUFFIX_PATTERN.pattern}
    assert pairs == [trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")]     # the first 14 cells are the company, the other 9 the trade name


@pytest.mark.parametrize("stored, shown", [
    ("ZELMA\u00e2\u0080\u0099S PIZZA", "ZELMA\u2019S PIZZA"), ("ZELMA\u00c2\u00b4S PIZZA", "ZELMA\u00b4S PIZZA"),
    ("QUIMBY CAF\u00c3\u00a9", "QUIMBY CAF\u00e9"), ("QUIMBY A\u00c3\u00a7\u00c3\u00a3I", "QUIMBY A\u00e7\u00e3I"),       # two signs in a row
    ("ZELMA'\u0080\u0099S PIZZA", "ZELMA'S PIZZA"), ("ZELMA\u0092S PIZZA \u0096 QUIMBY", "ZELMA\u2019S PIZZA \u2013 QUIMBY"),
    ("QUIMBY CAF\u00e9", "QUIMBY CAF\u00e9"), ("ZELMA\u2019S PIZZA", "ZELMA\u2019S PIZZA"), ("SAL\u00c3O", "SAL\u00c3O"), ("A\u00c7\u00c3O", "A\u00c7\u00c3O"),   # right already
    ("ZELMA'S PIZZA", "ZELMA'S PIZZA"), ("", ""),
])
def test_a_name_that_was_stored_with_garbled_signs_is_read_with_its_real_ones(stored, shown):
    assert signs_restored(stored) == shown and signs_restored(shown) == shown


@pytest.mark.parametrize("stored, shown", [("ZELMA\u00e2\u0080\u0099S PIZZA", "ZELMA\u2019S PIZZA"), ("ZELMA\u00e2\u0080\u0098S PIZZA", "ZELMA\u2018S PIZZA")])
def test_the_search_shows_and_compares_a_trade_name_with_its_real_signs(stored, shown):
    conn = TradeNameConnection(name=stored)
    [found] = rank([], "zelmas pizza", trade_names=PostgresBackend(conn).by_trade_name("ZELMA S PIZZA", 200))
    assert found.trade_name.trade_name == shown and found.trade_similarity == 100   # JOES and JOE'S are one word (decision d41)
    assert shown in trade_name_evidence(found)


def test_a_trade_name_cannot_be_built_without_a_source_address_and_a_utc_fetch_time():
    # CLAUDE.md rule 3, for the new type: one test per way to break it.
    _, good = trade_name(OPERATOR, "SUNNY SUBS BARTRAM PARK")
    with pytest.raises(ValueError, match="full source address"):
        replace(good, source_url="")
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        replace(good, fetched_at=datetime(2026, 12, 3, 20, 41, 49))                        # no time zone
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        replace(good, fetched_at=datetime(2026, 12, 3, 15, 41, 49, tzinfo=timezone(timedelta(hours=-5))))   # a zone that is not UTC
    with pytest.raises(ValueError, match="time-zone-aware UTC"):
        replace(good, fetched_at=None)
    eastern = TRADE_FETCHED.astimezone(timezone(timedelta(hours=-5)))     # the same moment, as Postgres would hand it back on the Mac
    row = (good.document_number, good.trade_name, good.registration_number, good.status, good.filed_date, good.expiration_date,
           good.source_url, eastern, good.fetched_at_is_approximate)
    assert trade_name_from_row(row) == good and trade_name_from_row(row).fetched_at.utcoffset() == timedelta(0)


def test_a_search_for_sinsations_in_jacksonville_finds_emro_corporation_through_its_trade_name():
    # A real case Andres checked on Dec 17, 2026 (tests/fixtures/report_cases/): no word of the company's registered name is
    # typed, so only its trade name can find it. It fails if the trade-name step stops reaching the shortlist.
    emro = fx.load_companies(fx.CASES)[0]
    backend = FakeBackend(fx.load_companies() + [emro], [(emro, name) for name in fx.load_case_trade_names()])
    short = shortlist(search_pool(backend, "sinsations", "jacksonville"), city_given=True)
    found = [candidate for candidate in short.candidates if candidate.company.document_number == fx.EMRO]
    assert len(found) == 1 and found[0].trade_name.trade_name == "SINSATIONS" and found[0].trade_name.registration_number == "G19000058120"


# --- A trade name's place (leg F3) ------------------------------------------------------------
# Rules P5 to P8 and P10 of docs/prompts/trade_name_places.md. A brand's shops are run by many companies, each registered
# to trade under the brand's name, and a registration names a county and gives a mailing address. Every company, trade
# name and registration number below is invented. The places are invented too (INVENTIA, INVENTVILLE, OTHERLAND,
# ELSEWHERE), except where a test is about how a real county or city is spelled, and those are whole counties and cities.

def placed(owner, name, registration, county=None, city=None, zip_code=None):
    """An invented trade name whose registration names a county and gives a mailing city, as (company, TradeName)."""
    same_owner, registered = trade_name(owner, name, registration)
    return same_owner, replace(registered, registration_county=county, mailing_city=city, mailing_zip=zip_code)


def without_places(pairs):
    """The same trade names as they were before leg F3: no county, no city and no zip code on any of them."""
    return [(owner, replace(registered, registration_county=None, mailing_city=None, mailing_zip=None)) for owner, registered in pairs]


FIRST_SHOP = company("T00000000011", "ALDER LANE FOODS INC", city="ORLANDO")
SECOND_SHOP = company("T00000000012", "BIRCH ROW FOODS INC", city="ORLANDO")
THIRD_SHOP = company("T00000000013", "DRIFTWOOD KEY FOODS INC", city="ORLANDO")   # its registered name is the least like SUNNY SUBS of the three, and its number is the highest, so nothing but a place puts it first


@pytest.mark.parametrize("county,city,typed,by_county", [
    ("INVENTIA", "ELSEWHERE", "Inventia", True),            # the county agrees
    ("MULTIPLE", "INVENTVILLE", "Inventville", False),      # the county says MULTIPLE, and the mailing city agrees
    ("INVENTIA", "INVENTIA", "inventia", True),             # both agree: it counts once, and as the county
])
def test_a_registrations_county_or_mailing_city_puts_its_company_above_the_ones_that_agree_with_no_place(county, city, typed, by_county):
    # Rule P6. Three companies trade under exactly the typed name, and none has it in its registered name or is in the city
    # given. Before leg F3 nothing in the city step told them apart, and the company meant stood last: this test fails on that.
    names = [placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", "OTHERLAND", "ELSEWHERE"),
             placed(SECOND_SHOP, "SUNNY SUBS", "X26000900012", "MULTIPLE", "ELSEWHERE"),
             placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", county, city)]
    old_order = [c.company.document_number for c in search_pool(FakeBackend([], without_places(names)), "Sunny Subs", typed)]
    assert old_order == ["T00000000011", "T00000000012", "T00000000013"]   # with no place on the registrations, which is the search before leg F3: the company meant is last
    pool = search_pool(FakeBackend([HEAD_OFFICE], names), "Sunny Subs", typed)
    assert [c.company.document_number for c in pool][0] == "T00000000013"
    first = pool[0]
    assert (first.trade_place_agrees, first.trade_place_by_county) == (True, by_county)
    assert (first.city_match, first.city_in_name) == (False, False)       # rule P8: the two older tests of the city step are worked out as before
    assert [c.trade_place_agrees for c in pool[1:]] == [False, False, False]
    assert pool[1].company is HEAD_OFFICE                                 # then the company whose REGISTERED name is the typed name, in another city: the place comes before it, as a principal city does
    assert city_agrees_for_order(first) and not any(city_agrees_for_order(c) for c in pool[1:])


@pytest.mark.parametrize("typed", ["Saint Johns", "St Johns", "St. Johns", "St Johns County", "saint johns county", "ST.JOHNS"])
def test_every_spelling_of_saint_and_a_last_word_county_agree_with_the_county_as_the_state_writes_it(typed):
    # Rule P5. The state's file writes the county ST. JOHNS, with a full stop, and a contractor writes it any of these ways.
    _, registered = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county="ST. JOHNS", city="ELSEWHERE")
    assert trade_place_agreement(typed, registered) == "county"
    assert place_key(typed).removesuffix(" COUNTY") == place_key("ST. JOHNS") == "SAINT JOHNS"   # both sides go through the one function


@pytest.mark.parametrize("on_record", ["SAINT JOHNS", "ST JOHNS", "ST. JOHNS"])
def test_saint_johns_agrees_with_each_way_the_state_writes_the_city(on_record):
    _, registered = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county="MULTIPLE", city=on_record)
    assert trade_place_agreement("Saint Johns", registered) == "city"
    assert trade_place_agreement("Saint Johns County", registered) is None   # COUNTY is left off for the comparison with a county only


def test_a_place_agrees_as_a_whole_and_never_by_its_beginning():
    # Rule P5: whole equality, which claims less than the "begins with" test of a company's principal city.
    _, registered = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county="PALM BEACH", city="PONTE VEDRA BEACH")
    assert city_matches("Ponte Vedra", "PONTE VEDRA BEACH")              # the principal-city test would agree here
    for typed in ("Ponte Vedra", "Palm", "Beach", "Palm Beach Gardens", "Ponte Vedra Beach Florida"):
        assert trade_place_agreement(typed, registered) is None, typed
    assert trade_place_agreement("palm beach", registered) == "county"
    assert trade_place_agreement("Ponte Vedra Beach", registered) == "city"


def test_multiple_and_a_place_that_is_not_on_record_agree_with_nothing():
    # Rule P5. MULTIPLE is what the file writes for a registration that names no single county. It is not a place.
    _, multiple = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county="MULTIPLE", city=None)
    for typed in ("Multiple", "MULTIPLE", "multiple county", "", "   ", "County", "Inventia"):
        assert trade_place_agreement(typed, multiple) is None, typed
    _, city_says_multiple = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county=None, city="MULTIPLE")
    assert trade_place_agreement("Multiple", city_says_multiple) is None
    _, nothing = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county=None, city=None)
    _, blanks = placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", county="", city=" . ")
    for registered in (nothing, blanks, None):
        for typed in ("Inventia", "", "County"):
            assert trade_place_agreement(typed, registered) is None
    pool = search_pool(FakeBackend([], [(FIRST_SHOP, multiple)]), "Sunny Subs", "Multiple")
    assert not pool[0].trade_place_agrees and not city_agrees_for_order(pool[0])


def test_a_place_on_a_registration_whose_trade_name_lacks_a_typed_word_does_not_count():
    # Rule P6: the trade-name step also returns names that are only NEAR the typed name, and a place on a registration of
    # some other name says nothing about the name typed.
    names = [placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", "INVENTIA", "INVENTVILLE")]
    for typed_city in ("Inventia", "Inventville"):
        near = search_pool(FakeBackend([], names), "Sunny Subs Deli", typed_city)[0]
        assert near.trade_name is not None and not near.trade_every_word  # the name is carried, and it lacks DELI
        assert not near.trade_place_agrees and not city_agrees_for_order(near)
        assert trade_place_evidence(near) is None
        whole = search_pool(FakeBackend([], names), "Sunny Subs", typed_city)[0]
        assert whole.trade_place_agrees                                   # the same registration and place, with every typed word held


def test_among_names_that_lack_a_typed_word_the_place_does_not_choose_the_one_a_company_carries():
    # Rules P6 and P7, found by the first review round. A place counts only on a name that holds every typed word, so among
    # names that are merely NEAR the typed name it must not decide which one a company carries. When it did, the company
    # carried its less similar name, lost its place in the order to another company, and its card named the worse fit.
    names = [placed(FIRST_SHOP, "SUNNY SUB SHOP", "X26000900031", "OTHERLAND", "ELSEWHERE"),
             placed(FIRST_SHOP, "SUNNY SANDWICH BAR", "X26000900032", "MULTIPLE", "INVENTVILLE"),   # less like what was typed, and its mailing city is the city given
             placed(SECOND_SHOP, "SUNNY SUB SHOPS", "X26000900033", "OTHERLAND", "ELSEWHERE")]
    with_city = search_pool(FakeBackend([], names), "Sunny Subs Deli", "Inventville")
    stripped = search_pool(FakeBackend([], without_places(names)), "Sunny Subs Deli", "Inventville")   # the same search before leg F3
    no_city = search_pool(FakeBackend([], names), "Sunny Subs Deli")
    assert not any(c.trade_every_word or c.trade_place_agrees for c in with_city)   # no name holds DELI, so no place counts
    for pool in (with_city, stripped, no_city):
        assert [(c.company.document_number, c.trade_name.registration_number, c.trade_similarity) for c in pool] == [
            ("T00000000011", "X26000900031", 88), ("T00000000012", "X26000900033", 87)]   # the nearer name is carried, and its company stays first


def test_with_no_city_given_the_order_and_the_trade_name_each_company_carries_are_what_they_were():
    # Rules P6 and P7: with no city nothing agrees, so leg F3 changes nothing. The same pool is ranked with the places on the
    # registrations and with none, which is the search before leg F3, and the two must be the same list.
    names = [placed(FIRST_SHOP, "SUNNY SUBS", "X26000900011", "OTHERLAND", "ELSEWHERE"),
             placed(SECOND_SHOP, "SUNNY SUBS OAKLEAF", "X26000900012", "INVENTIA", "INVENTVILLE"),
             placed(SECOND_SHOP, "SUNNY SUBS", "X26000900014", "MULTIPLE", "ELSEWHERE"),
             placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", "INVENTIA", "INVENTVILLE"),
             placed(OPERATOR, "SUNNY SANDWICHES", "X26000900015", "INVENTIA", "INVENTVILLE")]
    for typed_city in ("", "   "):
        now = search_pool(FakeBackend([HEAD_OFFICE, SUPPLY], names), "Sunny Subs", typed_city)
        before = search_pool(FakeBackend([HEAD_OFFICE, SUPPLY], without_places(names)), "Sunny Subs", typed_city)
        assert [c.company.document_number for c in now] == [c.company.document_number for c in before]
        assert [c.trade_name and c.trade_name.registration_number for c in now] == [c.trade_name and c.trade_name.registration_number for c in before]
        assert not any(c.trade_place_agrees or c.trade_place_by_county for c in now)
        assert [by_words_then_city(c) for c in now] == [by_words_then_city(c) for c in before]
    carried = {c.company.document_number: c.trade_name.registration_number for c in now if c.trade_name}
    assert carried["T00000000012"] == "X26000900014"                      # the shorter of its two names, as before leg F3
    with_city = {c.company.document_number: c.trade_name.registration_number for c in search_pool(FakeBackend([HEAD_OFFICE, SUPPLY], names), "Sunny Subs", "Inventia") if c.trade_name}
    assert with_city["T00000000012"] == "X26000900012"                    # and with the city given, the one whose registration names it (rule P7)


def test_a_company_with_two_registrations_carries_the_one_whose_place_agrees_and_its_card_names_that_one():
    # Rule P7. A company can hold a registration for each shop. The one whose place moves the company must be the one the
    # candidate carries and the card shows. Before leg F3 the lower registration number was carried whatever the city.
    names = [placed(FIRST_SHOP, "SUNNY SUBS", "X26000900021", "OTHERLAND", "ELSEWHERE"),
             placed(FIRST_SHOP, "SUNNY SUBS", "X26000900022", "INVENTIA", "ELSEWHERE")]
    backend = FakeBackend([], names)
    assert search_pool(backend, "Sunny Subs")[0].trade_name.registration_number == "X26000900021"
    found = search_pool(backend, "Sunny Subs", "Inventia")[0]
    assert found.trade_name.registration_number == "X26000900022" and found.trade_place_agrees
    reasons = evidence(found, city_given=True, trade_name=True)
    at = reasons.index(trade_name_evidence(found))
    assert "fictitious name registration X26000900022" in reasons[at]
    assert reasons[at + 1] == "that registration names INVENTIA as its county, which is the same name as the place you gave"   # directly under the trade-name line, about the same registration
    # A name that holds every typed word still comes before a name whose place agrees and that lacks a word.
    other = [placed(SECOND_SHOP, "SUNNY SUBS", "X26000900023", "OTHERLAND", "ELSEWHERE"),
             placed(SECOND_SHOP, "SUNNY SANDWICHES", "X26000900024", "INVENTIA", "INVENTVILLE")]
    kept = search_pool(FakeBackend([], other), "Sunny Subs", "Inventia")[0]
    assert kept.trade_name.registration_number == "X26000900023" and not kept.trade_place_agrees
    # And among two names that both hold every typed word, the place comes before the higher similarity.
    longer = [placed(THIRD_SHOP, "SUNNY SUBS", "X26000900025", "OTHERLAND", "ELSEWHERE"),
              placed(THIRD_SHOP, "SUNNY SUBS OAKLEAF", "X26000900026", "MULTIPLE", "INVENTVILLE")]
    shop = search_pool(FakeBackend([], longer), "Sunny Subs", "Inventville")[0]
    assert shop.trade_name.registration_number == "X26000900026" and (shop.trade_place_agrees, shop.trade_place_by_county) == (True, False)
    assert best_trade_names(name_key("Sunny Subs"), longer)["T00000000013"][0].registration_number == "X26000900025"   # with no city, the nearer name


def test_a_place_on_a_trade_names_registration_never_raises_a_match_level():
    # Rules S4 and P8. A level is a claim about how much of the company's OWN record agrees with what was typed.
    names = [placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", "INVENTIA", "INVENTVILLE")]
    pool = search_pool(FakeBackend([HEAD_OFFICE], names), "Sunny Subs", "Inventia")
    moved, head_office = pool
    assert moved.company is THIRD_SHOP and moved.trade_place_agrees and not moved.city_match
    plain = replace(moved, trade_place_agrees=False, trade_place_by_county=False)
    assert match_level(moved, True) == match_level(plain, True) == "Possible"
    exact_elsewhere = replace(head_office, trade_name=moved.trade_name, trade_every_word=True, trade_place_agrees=True, trade_place_by_county=True)
    assert head_office.exact_name and not head_office.city_match
    assert match_level(exact_elsewhere, True) == match_level(head_office, True) == "Likely"   # the same name, and the PRINCIPAL city does not agree: never Strong on a registration's place
    shown = shortlist(pool, city_given=True)
    assert shown.levels == ("Possible", "Likely") and shown.top_level == "Likely" and shown.lower_level_above_higher   # the page then says once that the list is in search order (rule S12)


def test_the_line_about_a_registrations_place_is_given_only_when_the_rule_applied_and_only_with_the_trade_name_line():
    # Rule P10. The line is a statement of the registration's record, so it is given only to a caller that asks for the
    # trade-name line and shows it with that record's source. The report's line about how its company was identified and
    # the terminal's question leave both out (question Q84).
    by_county = search_pool(FakeBackend([], [placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", "ST. JOHNS", "ELSEWHERE")]), "Sunny Subs", "Saint Johns")[0]
    by_city = search_pool(FakeBackend([], [placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", "MULTIPLE", "ST AUGUSTINE")]), "Sunny Subs", "Saint Augustine")[0]
    neither = search_pool(FakeBackend([], [placed(THIRD_SHOP, "SUNNY SUBS", "X26000900013", "OTHERLAND", "ELSEWHERE")]), "Sunny Subs", "Saint Johns")[0]
    assert trade_place_evidence(by_county) == "that registration names ST. JOHNS as its county, which is the same name as the place you gave"   # the county as the record writes it, not as it was typed
    assert trade_place_evidence(by_city) == "that registration gives a mailing address in ST AUGUSTINE, which is the place you gave"
    assert trade_place_evidence(neither) is None and trade_place_evidence(replace(by_county, trade_name=None)) is None
    reasons = evidence(by_county, city_given=True, trade_name=True)
    assert reasons[1] == trade_name_evidence(by_county) and reasons[2] == trade_place_evidence(by_county)
    assert reasons[3] == wording.EVIDENCE_OTHER_CITY.format(city="ORLANDO")   # the line about the company's principal city is still given beside it, and is not reworded
    for found in (by_county, by_city):
        joined = " ".join(evidence(found, city_given=True))               # what the report's identification line and the terminal's question are built from
        assert "that registration" not in joined and "trade under" not in joined
    assert not [reason for reason in evidence(neither, city_given=True, trade_name=True) if "that registration" in reason]


def test_a_trade_name_row_carries_the_three_place_columns_and_no_other():
    # Rule P1, on the search's side: the query asks company_trade_names for twelve columns by name.
    assert TRADE_NAME_COLUMNS[-3:] == ("registration_county", "mailing_city", "mailing_zip") and len(TRADE_NAME_COLUMNS) == 12
    assert not [column for column in TRADE_NAME_COLUMNS if "address" in column or "owner" in column or "street" in column]
    row = ("T00000000013", "SUNNY SUBS", "X26000900013", "active", date(2026, 8, 31), date(2031, 12, 31), TRADE_SOURCE, TRADE_FETCHED, False, "INVENTIA", None, "99990")
    registered = trade_name_from_row(row)
    assert (registered.registration_county, registered.mailing_city, registered.mailing_zip) == ("INVENTIA", None, "99990")
    assert trade_place_agreement("99990", registered) is None             # a ZIP code in the city field is not a place's name. It has a field of its own (question Q105)


# --- An active company before an inactive one, among near-equal matches (question Q113, Dec 17, 2026) -----------------

def numbers(candidates):
    return [c.company.document_number for c in candidates]


def test_an_active_company_stands_before_an_inactive_one_that_matches_equally_or_nearly_equally():
    # Twins: the same name and city. Until Dec 17, 2026 the document number decided, and the inactive one stood first.
    twins = [company("T00000000001", "ZENTRIQ ROOFING LLC", status="I"), company("T00000000002", "ZENTRIQ ROOFING LLC", status="A"),
             company("T00000000003", "ZENTRIQ ROOFING LLC", status="I")]
    assert numbers(rank(twins, "Zentriq Roofing")) == ["T00000000002", "T00000000001", "T00000000003"]   # the two inactive ones keep their order
    # The same name with another legal ending. The similarity is 96 and 93, three points apart, and they still match equally: the
    # ending is all that differs, so every exact name of a group is one band.
    endings = [company("T00000000001", "ZENTRIQ ROOFING CO", status="I"), company("T00000000002", "ZENTRIQ ROOFING COMPANY", status="A")]
    ranked = rank(endings, "Zentriq Roofing")
    assert [c.similarity for c in ranked] == [93, 96] and all(c.exact_name for c in ranked)
    assert numbers(ranked) == ["T00000000002", "T00000000001"]
    # Two longer names, 90 and 88: two points apart is still near, and ACTIVE_FIRST_WITHIN is that width.
    near = [company("T00000000001", "ZENTRIQ ROOFING & REMODELING INC", status="I"), company("T00000000002", "ZENTRIQ ROOFING & INSULATING COMPANY", status="A")]
    ranked = rank(near, "Zentriq Roofing")
    assert [c.similarity for c in ranked] == [88, 90] and ACTIVE_FIRST_WITHIN == 2
    assert numbers(ranked) == ["T00000000002", "T00000000001"]
    assert numbers(rank(near, "Zentriq Roofing", order=by_similarity_then_city)) == ["T00000000001", "T00000000002"]   # search version 1's order is kept as it was measured
    twins = [company("T00000000001", "ZENTRIQ ROOFING LLC", status="I"), company("T00000000002", "ZENTRIQ ROOFING SUPPLY LLC", status="I"), company("T00000000003", "ZENTRIQ ROOFING SUPPLY LLC")]
    assert numbers(active_before_inactive(sorted(rank(twins, "Zentriq Roofing", limit=None), key=by_words_then_city), within=0))[1:] == ["T00000000003", "T00000000002"]   # at width 0 an equal score is still a tie
    # A band is measured with the similarity the order uses (similarity_for_order). For a company that is there through a trade
    # name alone, that is its trade name's: two such companies with the same trade name tie, however far apart their own names are.
    far, near_own = company("T00000000001", "INVENTED HOLDINGS LLC"), company("T00000000002", "ZENTRIQ ROOFERS UNITED INC", status="I")
    ranked = rank([], "Zentriq Roofing Supply", trade_names=[trade_name(far, "ZENTRIQ ROOFING SUPPLY"), trade_name(near_own, "ZENTRIQ ROOFING SUPPLY", registration="X26000900002")])
    assert [(c.company.document_number, c.similarity, similarity_for_order(c)) for c in ranked] == [("T00000000001", 56, 100), ("T00000000002", 86, 100)]   # 30 points apart by their own names, level by the trade name
    # (the list handed over here is in similarity order within one group, which is the order the function expects)
    assert numbers(active_before_inactive(rank(near, "Zentriq Roofing", order=by_similarity_then_city), within=0)) == ["T00000000001", "T00000000002"]   # at width 0 only an equal score is a tie


def test_status_never_outranks_a_clearly_stronger_match():
    # Each pair is an inactive company that matches better and an active one that matches worse. The inactive one stays first.
    def first(pool, typed="Zentriq Roofing", city="", trade_names=None):
        ranked = rank(pool, typed, city=city, trade_names=trade_names)
        assert ranked[0].company.status_code == "I" and ranked[1].company.status_code == "A"
        return ranked
    # 1. three points of similarity (91 and 88) is past the width
    ranked = first([company("T00000000001", "ZENTRIQ ROOFING SUPPLY LLC", status="I"), company("T00000000002", "ZENTRIQ ROOFING & INSULATING COMPANY")])
    assert [c.similarity for c in ranked] == [91, 88]
    # 2. a name that holds every typed word, above one that lacks a word and is nearly as similar (91 and 90)
    ranked = first([company("T00000000001", "ZENTRIQ ROOFING SUPPLY LLC", status="I"), company("T00000000002", "ZENTRIQ ROOFS LLC")])
    assert [c.every_word for c in ranked] == [True, False] and [c.similarity for c in ranked] == [91, 90]
    # 3. the place given, above the same name elsewhere
    first([company("T00000000001", "ZENTRIQ ROOFING SUPPLY LLC", city="OCALA", status="I"), company("T00000000002", "ZENTRIQ ROOFING SUPPLY INC", city="TAMPA")], city="Ocala")
    #    ... and the same with two exact names: the inactive one in the place given stays above the active one elsewhere
    first([company("T00000000001", "ZENTRIQ ROOFING LLC", city="OCALA", status="I"), company("T00000000002", "ZENTRIQ ROOFING LLC", city="TAMPA")], city="Ocala")
    # 4. the exact name, above a longer name one point under it (95 and 94)
    ranked = first([company("T00000000001", "ZENTRIQ ROOFING, INC.", status="I"), company("T00000000002", "ZENTRIQ ROOFING II CO")])
    assert [c.exact_name for c in ranked] == [True, False] and [c.similarity for c in ranked] == [95, 94]
    # 5. a company whose REGISTERED name is the typed name, above one that is there through a trade name alone, whose trade name is the typed name itself.
    #    Until Dec 18, 2026 this case held a LONGER inactive registered name (ZENTRIQ ROOFING SUPPLY LLC) above the active company that
    #    trades under the typed name. typed_trade_names_first() turns that order around on purpose, so the case now holds an exact name,
    #    the one kind of company the new rule keeps above. The turned-around order is asserted in the section of Dec 18, 2026 below.
    owner = company("T00000000002", "INVENTED HOLDINGS LLC")
    ranked = first([company("T00000000001", "ZENTRIQ ROOFING LLC", status="I")], trade_names=[trade_name(owner, "ZENTRIQ ROOFING")])
    assert [through_a_trade_name_alone(c) for c in ranked] == [False, True] and ranked[0].exact_name and ranked[1].trades_under_typed_name
    #    ... and a company there by a LONGER registered name, above one that is there through a trade name alone that is longer than the typed name too
    ranked = first([company("T00000000001", "ZENTRIQ ROOFING SUPPLY LLC", status="I")], trade_names=[trade_name(owner, "ZENTRIQ ROOFING AND GUTTERS")])
    assert [through_a_trade_name_alone(c) for c in ranked] == [False, True] and not ranked[1].trades_under_typed_name
    # And the exact-name line is not crossed the other way either: a longer inactive name (94) keeps its place above an active
    # exact name with a long ending (90), as the similarity put them.
    ranked = first([company("T00000000001", "ZENTRIQ ROOFING II CO", status="I"), company("T00000000002", "ZENTRIQ ROOFING INCORPORATED")])
    assert [c.exact_name for c in ranked] == [False, True] and [c.similarity for c in ranked] == [94, 90]
    # 6. an exact name that stands BETWEEN two longer names ends the band: the active longer name (92) is two points under the
    #    inactive longer name (94), and it still does not pass the inactive exact name (93) that stands between them.
    between = [company("T00000000001", "ZENTRIQ ROOFING II CO", status="I"), company("T00000000002", "ZENTRIQ ROOFING COMPANY", status="I"),
               company("T00000000003", "ZENTRIQ ROOFING GROUP INC")]
    ranked = rank(between, "Zentriq Roofing")
    assert [(c.company.document_number, c.similarity, c.exact_name) for c in ranked] == [
        ("T00000000001", 94, False), ("T00000000002", 93, True), ("T00000000003", 92, False)]


def test_a_band_is_measured_from_its_first_company_so_status_cannot_climb_from_band_to_band():
    # 90 inactive, 88 active, 86 active. The second is within two points of the first, and the third is within two of the second
    # and four under the first. The third must not pass the first: a band is measured from its leader, and 86 starts a new band.
    pool = [company("T00000000001", "ZENTRIQ ROOFING & REMODELING INC", status="I"), company("T00000000002", "ZENTRIQ ROOFING & INSULATING COMPANY"),
            company("T00000000003", "ZENTRIQ ROOFING & SHEET METAL COMPANY, INCORPORATED")]
    ranked = rank(pool, "Zentriq Roofing")
    assert [(c.company.document_number, c.similarity) for c in ranked] == [("T00000000002", 88), ("T00000000001", 90), ("T00000000003", 86)]


def test_a_company_with_no_status_on_record_is_not_moved_up_and_an_inactive_company_is_never_left_out():
    twins = [company("T00000000001", "ZENTRIQ ROOFING LLC", status=None), company("T00000000002", "ZENTRIQ ROOFING LLC", status="I"),
             company("T00000000003", "ZENTRIQ ROOFING LLC", status="A")]
    ranked = rank(twins, "Zentriq Roofing")
    assert numbers(ranked) == ["T00000000003", "T00000000001", "T00000000002"]     # the active one first; the other two as they stood
    assert numbers(active_before_inactive([])) == []



def test_status_never_puts_a_lower_match_level_above_a_higher_one():
    # Step 2 of rule S2 counts a city among the words of a NAME as the place given, and a match level reads the principal city
    # alone. So two companies can agree on steps 1 to 3 and still differ by a level. Status does not decide between those.
    def levels(ranked):
        return [match_level(c, True) for c in ranked]
    # The same exact name twice: the inactive one is IN the city given (Strong), the active one is elsewhere (Likely).
    exact = [company("T00000000001", "OCALA ROOFING LLC", city="OCALA", status="I"), company("T00000000002", "OCALA ROOFING LLC", city="TAMPA")]
    ranked = rank(exact, "Ocala Roofing", city="Ocala")
    assert numbers(ranked) == ["T00000000001", "T00000000002"] and levels(ranked) == ["Strong", "Likely"]
    assert by_words_then_city(ranked[0])[:3] == by_words_then_city(ranked[1])[:3]     # one group of steps 1 to 3, which alone would have let status decide
    crowd = exact + [company(f"T0000000001{n}", "OCALA ROOFING LLC", city="TAMPA") for n in range(5)]
    short = shortlist(rank(crowd, "Ocala Roofing", city="Ocala", limit=None), city_given=True)
    assert short.candidates[0].company.document_number == "T00000000001" and not short.lower_level_above_higher   # five active namesakes elsewhere do not push the one Strong match off the page
    # Two longer names one point apart: the inactive one is in the city given (Likely), the active one elsewhere (Possible).
    longer = [company("T00000000001", "Q PIZZA ORLANDO INC", city="ORLANDO", status="I"), company("T00000000002", "Q PIZZA OF ORLANDO INC", city="KISSIMMEE")]
    ranked = rank(longer, "Q Pizza", city="Orlando")
    assert numbers(ranked) == ["T00000000001", "T00000000002"] and levels(ranked) == ["Likely", "Possible"]
    assert similarity_for_order(ranked[0]) - similarity_for_order(ranked[1]) <= ACTIVE_FIRST_WITHIN   # near enough for a band, were they one group
    # An active exact name does not climb past a company of another group to reach an inactive exact name of its own. The
    # inactive T1 (elsewhere, Likely) stands above T2 (in the city, Strong) by similarity; the active T3 (elsewhere) stays last.
    mixed = [company("T00000000001", "OCALA ROOFING CO", city="TAMPA", status="I"), company("T00000000002", "OCALA ROOFING, INC.", city="OCALA", status="I"),
             company("T00000000003", "OCALA ROOFING COMPANY", city="TAMPA")]
    assert numbers(rank(mixed, "Ocala Roofing", city="Ocala")) == ["T00000000001", "T00000000002", "T00000000003"]
    # A property over many small pools: whenever the rule puts X above a Y that the sort had above X, X is active, Y's level
    # is not higher than X's, and the two agree on steps 1 to 3. Nobody is dropped or doubled.
    order = {"Possible": 0, "Likely": 1, "Strong": 2}
    endings = ["LLC", "CO", "COMPANY", "INCORPORATED", "II CO", "SUPPLY LLC", "& REMODELING INC", "& INSULATING COMPANY", "OF OCALA INC", "GROUP INC"]
    cities = ["OCALA", "TAMPA", None]
    for seed in range(200):
        pool = [company(f"T{seed:04d}{n:07d}", f"ZENTRIQ ROOFING {endings[(seed * 7 + n * 3) % 10]}", city=cities[(seed + n * 5) % 3],
                        status=("A", "I", None, "A", "I")[(seed * 3 + n) % 5]) for n in range(2 + seed % 9)]
        plain = sorted(rank(pool, "Zentriq Roofing", city="Ocala", limit=None), key=by_words_then_city)
        ruled = rank(pool, "Zentriq Roofing", city="Ocala", limit=None)
        assert sorted(numbers(ruled)) == sorted(numbers(plain)) == sorted(c.document_number for c in pool)
        was = {c.company.document_number: at for at, c in enumerate(plain)}
        for at, x in enumerate(ruled):
            for y in ruled[at + 1:]:
                if was[y.company.document_number] < was[x.company.document_number]:        # the rule moved x above y
                    assert x.company.status_code == "A"
                    assert order[match_level(y, True)] <= order[match_level(x, True)]
                    assert by_words_then_city(x)[:3] == by_words_then_city(y)[:3]
                    assert x.exact_name or (not y.exact_name and y.company.status_code != "A")   # a longer name passes only longer names that are not active


def test_an_active_exact_name_passes_longer_names_only_to_stand_before_an_inactive_exact_name():
    # Here the order of two companies depends on the status of a third (exact_names_active_first says why it was chosen).
    longer, long_ending = company("T00000000002", "ZENTRIQ ROOFING II CO"), company("T00000000003", "ZENTRIQ ROOFING INCORPORATED")   # 94, and an exact name at 90
    assert numbers(rank([longer, long_ending], "Zentriq Roofing")) == ["T00000000002", "T00000000003"]      # alone, as the similarity puts them
    top_active = company("T00000000001", "ZENTRIQ ROOFING CO")
    assert numbers(rank([top_active, longer, long_ending], "Zentriq Roofing")) == ["T00000000001", "T00000000002", "T00000000003"]   # an ACTIVE exact name on top changes nothing
    top_inactive = company("T00000000001", "ZENTRIQ ROOFING CO", status="I")
    assert numbers(rank([top_inactive, longer, long_ending], "Zentriq Roofing")) == ["T00000000003", "T00000000001", "T00000000002"]   # an INACTIVE one: the active exact name goes before it, past the longer name
    # The inactive exact name is never moved DOWN past the longer names, which was the other way to do it.
    ranked = rank([top_inactive, longer, long_ending], "Zentriq Roofing")
    assert numbers(ranked).index("T00000000001") < numbers(ranked).index("T00000000002")
    # And the rule is for the app's order alone: the two other orders give what a plain sort by their key gives.
    for other in (by_similarity_then_city, by_city_then_words):
        ranked = rank([top_inactive, longer, long_ending], "Zentriq Roofing", order=other)
        assert ranked == sorted(ranked, key=other)
        assert numbers(ranked) == ["T00000000001", "T00000000002", "T00000000003"]

ZENTRIQ_ROOFERS = [
    # The shape of the first lookup Andres named on Dec 17, 2026 (a trade's name and a county), with invented companies: five
    # inactive companies with the exact name, and active companies only under longer names. None is in the place given.
    company("T00000000001", "ZENTRIQ ROOFING CO", city="OCALA", status="I"),
    company("T00000000002", "ZENTRIQ ROOFING, INC.", city="NAPLES", status="I"),
    company("T00000000003", "ZENTRIQ ROOFING, INC.", city="SARASOTA", status="I"),
    company("T00000000004", "ZENTRIQ ROOFING COMPANY", city="PENSACOLA", status="I"),
    company("T00000000005", "ZENTRIQ ROOFING COMPANY", city="LAKELAND", status="I"),
    company("T00000000006", "ZENTRIQ ROOFING & REMODELING INC", city="", status="I"),
    company("T00000000007", "ZENTRIQ ROOFING TRANSPORT CORP.", city="GAINESVILLE", status="A"),
    company("T00000000008", "ZENTRIQ ROOFING & INSULATING COMPANY", city="", status="I"),
    company("T00000000009", "ZENTRIQ ROOFING & SHEET METAL COMPANY, INCORPORATED", city="VALDOSTA", status="A"),
    company("T00000000010", "ZENTRIQ ROOFING COMPANY OF THE NATURE COAST, INC.", city="KEY WEST", status="I"),
]


def test_five_inactive_companies_with_the_exact_name_stay_above_the_active_companies_with_longer_names():
    # What the rule does NOT do, pinned so that a change is a decision (question Q125). The register held no active company named
    # exactly as typed, so the first five are the five inactive companies of that name, each marked "Inactive with the state".
    short = shortlist(search_pool(FakeBackend(ZENTRIQ_ROOFERS), "Zentriq Roofing", "Duval County"), city_given=True)
    assert numbers(short.candidates) == ["T00000000001", "T00000000002", "T00000000003", "T00000000004", "T00000000005"]
    assert all(c.exact_name and c.company.status_code == "I" for c in short.candidates)
    # What it does do: among the longer names an active company comes first within its band, so the first active company is
    # sixth where it was seventh. The longer names score 90, 90, 88, 86 and 86: the first band is the first three, led by 90,
    # and the second active company leads the next band, where it already stood.
    pool = search_pool(FakeBackend(ZENTRIQ_ROOFERS), "Zentriq Roofing", "Duval County")
    assert [(c.company.document_number, c.similarity) for c in pool[5:]] == [
        ("T00000000007", 90), ("T00000000006", 90), ("T00000000008", 88), ("T00000000009", 86), ("T00000000010", 86)]
    # An active company of the exact name, when the register has one, is first whatever its legal ending.
    with_active = ZENTRIQ_ROOFERS + [company("T00000000011", "ZENTRIQ ROOFING INCORPORATED", city="MIAMI", status="A")]
    # Its similarity is 90, under the five inactive ones and level with two longer names, and it passes them all: the exact
    # names of a group match equally wherever they stand. Everyone it passed moves down one place, in the order they had.
    ranked = search_pool(FakeBackend(with_active), "Zentriq Roofing", "Duval County")
    assert ranked[0].company.document_number == "T00000000011" and ranked[0].similarity == 90
    assert numbers(ranked)[1:] == ["T00000000001", "T00000000002", "T00000000003", "T00000000004", "T00000000005",
                                   "T00000000007", "T00000000006", "T00000000008", "T00000000009", "T00000000010"]
    two_active = with_active + [company("T00000000012", "ZENTRIQ ROOFING LLC", city="TAMPA", status="A")]
    assert numbers(search_pool(FakeBackend(two_active), "Zentriq Roofing", "Duval County"))[:3] == ["T00000000012", "T00000000011", "T00000000001"]   # two active ones keep their own order, 95 before 90


VESKELS = [
    # The shape of the second lookup Andres named on Dec 17, 2026 (question Q114: one typed word that is one letter short of a
    # registered word, and a city), with invented companies: names that hold the typed word exactly, none of them in the city
    # given, and a family of companies in that city whose name is one letter longer, most of them inactive. The company meant
    # is THE VESKELL COMPANY, which has two inactive namesakes.
    company("T00000000001", "VESKEL SYSTEMS LLC", city="NAPLES"),
    company("T00000000002", "VESKEL WORLDWIDE, LLC", city="VALDOSTA"),
    company("T00000000003", "VESKEL PLANNING INC.", city="SARASOTA", status="I"),
    company("T00000000004", "VESKEL RENTAL GROUP INC.", city="PENSACOLA"),
    company("T00000000005", "VESKEL HEATING & COOLING, LLC", city="LAKELAND"),
    company("T00000000006", "VESKEL'S YARD CARE, INC.", city="OCALA", status="I"),
    company("T00000000011", "VESKELL/NORTH, INC.", status="I"),
    company("T00000000012", "VESKELL TIMBER, LLC"),
    company("T00000000013", "VESKELL BASEBALL, LTD.", status="I"),
    company("T00000000014", "VESKELL HOMECARE, INC.", status="I"),
    company("T00000000015", "VESKELL COSTA RICA, LLC"),
    company("T00000000021", "THE VESKELL COMPANY", status="I"),
    company("T00000000022", "THE VESKELL COMPANY"),
    company("T00000000023", "THE VESKELL COMPANY", status="I"),
]


def test_a_one_letter_miss_is_still_not_found_and_its_active_company_stands_before_its_inactive_namesakes():
    pool = search_pool(FakeBackend(VESKELS), "Veskel", "Jacksonville")
    short = shortlist(pool, city_given=True)
    # The first five are the names that hold the typed word, as before (step 1 of rule S2), and among them the active ones now
    # come first within two points: four active companies and then an inactive one, where the inactive T00000000003 was third.
    assert numbers(short.candidates) == ["T00000000001", "T00000000002", "T00000000004", "T00000000005", "T00000000003"]
    assert [c.company.status_code for c in short.candidates] == ["A", "A", "A", "A", "I"]
    assert [c.similarity for c in short.candidates] == [86, 86, 85, 84, 86]     # the inactive one is level with the leader and still last of its band
    # The company meant is NOT on the list, which the tie-break cannot change: no name of its family holds the typed word, and its
    # own name scores 66 (question Q114). This is pinned so that the fix for it is seen when it comes.
    meant = [c for c in pool if c.company.entity_name == "THE VESKELL COMPANY"]
    assert not any(c.every_word for c in meant) and {c.similarity for c in meant} == {66}
    assert all(c not in short.candidates for c in meant)
    # What did change for it: the active company of that name stands before its two inactive namesakes, which the document
    # number used to put first, and the active companies of the family stand first within their bands.
    assert numbers(meant) == ["T00000000022", "T00000000021", "T00000000023"]
    assert numbers(pool)[6:11] == ["T00000000012", "T00000000015", "T00000000011", "T00000000013", "T00000000014"]   # 86 and 85, both active, then 87, 86 and 86, all inactive: one band led by 87


# --- A company that trades under the typed name goes to the top of its group (Dec 18, 2026) ---
# Every name here is invented. The shape of the first test is the search that led to the rule: a company whose legal
# name is nothing like the name on the sign stood fourth, under three companies whose own names merely hold the words.

LANES_OWNER = company("T00000000040", "ALDER RIVER CORPORATION, INC.", city="INVENTVILLE")   # trades as ZEPHYR LANES


def lanes_in_the_city():
    return [company("T00000000041", "ZEPHYR LANES SUPPLY LLC", city="INVENTVILLE"), company("T00000000042", "ZEPHYR LANES HOLDINGS INC", city="INVENTVILLE"),
            company("T00000000043", "ZEPHYR LANES OF INVENTVILLE LLC", city="INVENTVILLE")]


def test_a_company_that_trades_under_the_typed_name_stands_above_longer_registered_names():
    names = [trade_name(LANES_OWNER, "ZEPHYR LANES")]
    for city in ("Inventville", ""):                                      # with the city typed and without it
        ranked = rank(lanes_in_the_city(), "Zephyr Lanes", city=city, trade_names=names)
        assert numbers(ranked) == ["T00000000040", "T00000000041", "T00000000042", "T00000000043"]
        owner = ranked[0]
        assert owner.trades_under_typed_name and owner.trade_similarity == 100 and not owner.every_word and through_a_trade_name_alone(owner)
        # What the sort key and the status rule alone give, which is the order until Dec 18, 2026: the owner last, under the
        # three longer names. This line fails if a later change makes the lift unnecessary, and the one above if it is removed.
        assert numbers(active_before_inactive(sorted(ranked, key=by_words_then_city))) == ["T00000000041", "T00000000042", "T00000000043", "T00000000040"]
        # Rule S4: the trade name raises no level. The owner's level is what its principal city alone earns.
        assert match_level(owner, bool(city)) == match_level(replace(owner, trades_under_typed_name=False), bool(city)) == ("Likely" if city else "Possible")


def test_the_city_typed_still_comes_before_a_trade_name_held_elsewhere():
    # The order Andres first asked for put the trade name before the city, and two checked cases then fell from first to
    # sixth: a brand's shops are each registered to trade under exactly the brand's name. Here five companies elsewhere
    # trade under the typed name and one company in the city typed has a longer registered name. It fails if the rule
    # is moved before the city step.
    in_the_city = company("T00000000050", "ZEPHYR LANES INVENTVILLE LLC", city="INVENTVILLE")
    names = [trade_name(company(f"T0000000005{n}", f"INVENTED OPERATOR {n} LLC", city="ELSEWHERE"), "ZEPHYR LANES", registration=f"X2600090005{n}") for n in range(1, 6)]
    ranked = rank([in_the_city], "Zephyr Lanes", city="Inventville", trade_names=names, limit=None)
    assert numbers(ranked) == ["T00000000050"] + [f"T0000000005{n}" for n in range(1, 6)]
    assert all(c.trades_under_typed_name for c in ranked[1:]) and not ranked[0].trades_under_typed_name
    no_city = rank([in_the_city], "Zephyr Lanes", trade_names=names, limit=None)
    assert numbers(no_city)[-1] == "T00000000050"                         # with no city typed nothing tells them apart, and the five that trade under the name lead


def test_every_exact_registered_name_of_the_group_stays_above_a_company_that_only_trades_under_the_name():
    # The Strong match of such a list keeps its place (Dec 4, 2026), active or not. It fails if the companies that trade
    # under the name go to the very top of the group, which is the alternative question Q139 leaves to Andres.
    for status in ("A", "I"):
        exact = company("T00000000060", "ZEPHYR LANES, INC.", city="INVENTVILLE", status=status)
        ranked = rank([exact] + lanes_in_the_city(), "Zephyr Lanes", city="Inventville", trade_names=[trade_name(LANES_OWNER, "ZEPHYR LANES")])
        assert numbers(ranked) == ["T00000000060", "T00000000040", "T00000000041", "T00000000042", "T00000000043"]
        assert ranked[0].exact_name and match_level(ranked[0], True) == "Strong"
    # A company whose registered name IS the typed name and that also trades under it is not moved: it is where its own name put it.
    both = rank([exact] + lanes_in_the_city(), "Zephyr Lanes", city="Inventville", trade_names=[trade_name(exact, "ZEPHYR LANES")])
    assert numbers(both) == numbers(rank([exact] + lanes_in_the_city(), "Zephyr Lanes", city="Inventville"))
    # Two exact names lead the group, an active one and an inactive one: both stay above. It fails if only the first is kept.
    two = rank([company("T00000000111", "ZEPHYR LANES, INC."), company("T00000000112", "ZEPHYR LANES LLC", status="I")], "Zephyr Lanes",
               trade_names=[trade_name(company("T00000000113", "INVENTED HOLDINGS LLC"), "ZEPHYR LANES")])
    assert numbers(two) == ["T00000000111", "T00000000112", "T00000000113"] and [c.exact_name for c in two] == [True, True, False]


def test_an_exact_registered_name_under_a_longer_name_is_not_pushed_down_by_the_companies_that_trade_under_the_name():
    # The first review round's case. An exact name with a long legal ending measures 88 and the sort puts a longer name
    # (94) above it. Five companies trade under the typed name. As first built, the five went above both and the exact
    # name fell from second place to seventh, off a shortlist of five. Now every exact name of the group leads it.
    longer, long_ending = company("T00000000090", "ZENTRIQ ROOFING II CO", status="I"), company("T00000000091", "ZENTRIQ ROOFING COMPANY INCORPORATED")
    plain = rank([longer, long_ending], "Zentriq Roofing")
    assert numbers(plain) == ["T00000000090", "T00000000091"] and [c.exact_name for c in plain] == [False, True] and [c.similarity for c in plain] == [94, 88]
    operators = [trade_name(company(f"T0000000010{n}", f"INVENTED OPERATOR {n} LLC"), "ZENTRIQ ROOFING", registration=f"X2600090010{n}") for n in range(1, 6)]
    ranked = rank([longer, long_ending], "Zentriq Roofing", trade_names=operators)   # the shortlist of five
    assert numbers(ranked) == ["T00000000091"] + [f"T0000000010{n}" for n in range(1, 5)]
    everyone = rank([longer, long_ending], "Zentriq Roofing", trade_names=operators, limit=None)
    assert numbers(everyone) == ["T00000000091"] + [f"T0000000010{n}" for n in range(1, 6)] + ["T00000000090"]
    # What question Q139 says of this: the exact name moves UP past the longer name here, which it does not do in a list
    # where nobody trades under the typed name. And an exact name that trades under the typed name itself moves nobody.
    own = rank([longer, long_ending], "Zentriq Roofing", trade_names=[trade_name(long_ending, "ZENTRIQ ROOFING")])
    assert numbers(own) == ["T00000000090", "T00000000091"] and own[1].trades_under_typed_name and own[1].exact_name


def test_two_points_under_the_typed_name_count_and_four_do_not():
    assert TRADE_NAME_FIRST_WITHIN == 2
    names = [trade_name(LANES_OWNER, "ZEPHYR LANES")]
    assert (jaro_winkler_similarity(name_key("Zephyr Lane"), "ZEPHYR LANES"), jaro_winkler_similarity(name_key("Zephyr Lanez"), "ZEPHYR LANES")) == (98, 96)

    def the_owner(typed, trade_names):
        return next(c for c in rank([], typed, trade_names=trade_names) if c.company.document_number == "T00000000040")

    assert the_owner("Zephyr Lanes", names).trades_under_typed_name and the_owner("Zephyr Lane", names).trades_under_typed_name
    assert not the_owner("Zephyr Lanez", names).trades_under_typed_name
    assert not the_owner("Zephyr Lanes", [trade_name(LANES_OWNER, "ZEPHYR LANES OF INVENTVILLE EAST")]).trades_under_typed_name   # a longer name holds the words and is not the typed name
    assert rank([], "Zephyr Lanes", trade_names=[trade_name(LANES_OWNER, "ZEPHYR LANES", status="expired")]) == []   # a name the company no longer trades under finds nobody
    # The trade name is measured the way every name is, punctuation and capitals aside (name_key).
    dotted = the_owner("Z.L. Lanes", [trade_name(LANES_OWNER, "z. l. lanes")])
    assert dotted.trades_under_typed_name and dotted.trade_similarity == 100
    # One letter short: the trade name does not hold the typed word, and the company still passes step 1 and goes first.
    holds = company("T00000000061", "ZEPHYR LANE SUPPLY LLC", city="INVENTVILLE")
    short = rank([holds], "Zephyr Lane", trade_names=names)
    assert numbers(short) == ["T00000000040", "T00000000061"] and not short[0].trade_every_word and short[0].trades_under_typed_name
    # Four points off: not the typed name. The company is where it was before the rule, under the name that holds the words.
    off = rank([company("T00000000062", "ZEPHYR LANEZ SUPPLY LLC", city="INVENTVILLE")], "Zephyr Lanez", trade_names=names)
    assert numbers(off) == ["T00000000062", "T00000000040"] and not off[1].trades_under_typed_name


def test_a_longer_trade_name_that_holds_every_typed_word_still_passes_step_1():
    # Leg F2's rule, which the tests of that leg stopped proving once the typed name itself, as a trade name, passes step 1
    # on its own. A company whose registered name lacks a typed word trades under a LONGER name that holds them all, more
    # than two points from the typed name. It stands above a nearer registered name that lacks the word too. It fails if
    # holds_every_word_for_order() stops reading trade_every_word.
    lacks_a_word = company("T00000000120", "ZEPHYR LANE LLC", city="INVENTVILLE")
    owner = company("T00000000121", "ALDER RIVER CORPORATION, INC.", city="INVENTVILLE")
    ranked = rank([lacks_a_word], "Zephyr Lanes", trade_names=[trade_name(owner, "ZEPHYR LANES OF INVENTVILLE EAST")])
    assert numbers(ranked) == ["T00000000121", "T00000000120"]
    first, second = ranked
    assert first.trade_every_word and not first.trades_under_typed_name and first.trade_similarity < 100 - TRADE_NAME_FIRST_WITHIN
    assert not second.every_word and second.similarity > first.trade_similarity   # the nearer name, and still second


def test_only_the_trade_name_on_the_card_can_put_a_company_first():
    # A company with two registrations: the typed name, and a longer name registered in the place typed. The candidate
    # carries the longer one, because its place is what puts the company in the city's group (rule P7), and its card shows
    # that one. So the company is not moved: a company never stands first for a registration its card does not show
    # (CLAUDE.md rule 3). It fails if any active registration of the company is read in place of the one carried.
    elsewhere = company("T00000000070", "ALDER RIVER CORPORATION, INC.", city="ELSEWHERE")
    plain = trade_name(elsewhere, "ZEPHYR LANES", registration="X26000900071")
    owner, longer = trade_name(elsewhere, "ZEPHYR LANES OF INVENTVILLE EAST", registration="X26000900072")
    in_the_place = (owner, replace(longer, mailing_city="INVENTVILLE"))
    ranked = rank(lanes_in_the_city(), "Zephyr Lanes", city="Inventville", trade_names=[plain, in_the_place])
    assert numbers(ranked) == ["T00000000041", "T00000000042", "T00000000043", "T00000000070"]
    last = ranked[-1]
    assert last.trade_name.registration_number == "X26000900072" and last.trade_place_agrees and not last.trades_under_typed_name
    # With the one registration, the typed name, the card shows it and the company goes first in its own group, which is
    # the group elsewhere: the city step still comes before the trade name.
    one = rank(lanes_in_the_city(), "Zephyr Lanes", city="Inventville", trade_names=[plain])
    assert numbers(one)[-1] == "T00000000070" and one[-1].trades_under_typed_name and one[-1].trade_name.registration_number == "X26000900071"
    assert numbers(rank(lanes_in_the_city(), "Zephyr Lanes", trade_names=[plain]))[0] == "T00000000070"


def test_the_rule_keeps_every_other_order_and_never_crosses_a_group():
    exact_far = company("T00000000080", "ZEPHYR LANES LLC", city="ELSEWHERE")
    far_owner = company("T00000000081", "INVENTED HOLDINGS LLC", city="ELSEWHERE")
    idle_owner = company("T00000000039", "INVENTED GROUP INC", city="INVENTVILLE", status="I")   # a lower number than LANES_OWNER, and not active
    names = [trade_name(LANES_OWNER, "ZEPHYR LANES"), trade_name(far_owner, "ZEPHYR LANES", registration="X26000900081"),
             trade_name(idle_owner, "ZEPHYR LANES", registration="X26000900039")]
    ranked = rank(lanes_in_the_city() + [exact_far], "Zephyr Lanes", city="Inventville", trade_names=names, limit=None)
    # The city's group first: the two companies that trade under the name at its top, the active one before the inactive one,
    # then the three longer names in their own order. Then the group elsewhere: its exact name, then the company that trades under the name.
    assert numbers(ranked) == ["T00000000040", "T00000000039", "T00000000041", "T00000000042", "T00000000043", "T00000000080", "T00000000081"]
    assert typed_trade_names_first(ranked) == ranked                      # a second pass finds nothing to move
    assert typed_trade_names_first([]) == []
    # No company trades under the typed name: nothing moves, not even an exact name that stands under a longer one.
    nobody = rank([company("T00000000090", "ZENTRIQ ROOFING II CO", status="I"), company("T00000000091", "ZENTRIQ ROOFING COMPANY INCORPORATED")], "Zentriq Roofing")
    assert [c.exact_name for c in nobody] == [False, True] and typed_trade_names_first(nobody) == nobody


def test_among_the_companies_that_trade_under_the_name_the_active_ones_come_first():
    # Andres's order among such companies: the city, then active above inactive. One of the two is there by its own
    # registered name and the other through its trade name alone, so active_before_inactive() never compares them (they
    # are in different tie groups), and the sort put the inactive one, the nearer name, first. It fails if the rule
    # keeps the order it was handed.
    idle_by_name = company("T00000000130", "ZEPHYR LANES SUPPLY LLC", status="I")   # holds the words in its own name, and trades under the typed name
    active_owner = company("T00000000131", "INVENTED HOLDINGS LLC")
    other = company("T00000000132", "ZEPHYR LANES HOLDINGS INC")
    names = [trade_name(idle_by_name, "ZEPHYR LANES", registration="X26000900130"), trade_name(active_owner, "ZEPHYR LANES", registration="X26000900131")]
    ranked = rank([idle_by_name, other], "Zephyr Lanes", trade_names=names)
    assert numbers(ranked) == ["T00000000131", "T00000000130", "T00000000132"]
    assert numbers(active_before_inactive(sorted(ranked, key=by_words_then_city)))[:2] != ["T00000000131", "T00000000130"]   # the two passes before the rule did not give this order


def test_the_rule_runs_after_the_status_rule_and_not_before_it():
    # An inactive company that trades under the typed name, and an active company with a registered name of the same
    # similarity. The trade name wins: the inactive one stands first. Were the status rule run AFTER this one, it would
    # see two names it cannot tell apart and put the active one back on top.
    idle = company("T00000000140", "ZEPHYR LANES SUPPLY LLC", status="I")
    active = company("T00000000141", "ZEPHYR LANES SUPPLY CO")
    ranked = rank([idle, active], "Zephyr Lanes", trade_names=[trade_name(idle, "ZEPHYR LANES")])
    assert numbers(ranked) == ["T00000000140", "T00000000141"] and ranked[0].trades_under_typed_name
    assert numbers(rank([idle, active], "Zephyr Lanes")) == ["T00000000141", "T00000000140"]   # with no trade name the status rule decides

# The second review round planted faults that every test above let through. Each test from here to the two that end this
# stretch fails on one of them: a company dropped from the list, a later group left unordered, a part re-sorted that must
# keep its order, a company that stood above an exact name, and the flag read from the wrong name or the wrong constant.
# The last two of the stretch pin what that round found in the rule itself: status passing a level, and the city step crossed.

def test_an_exact_name_that_also_trades_under_the_name_is_kept_and_leads_when_another_company_trades_under_it():
    exact = company("T00000000150", "ZEPHYR LANES LLC")
    owner = company("T00000000151", "INVENTED HOLDINGS LLC")
    names = [trade_name(exact, "ZEPHYR LANES", registration="X26000900150"), trade_name(owner, "ZEPHYR LANES", registration="X26000900151")]
    ranked = rank([exact], "Zephyr Lanes", trade_names=names)
    assert numbers(ranked) == ["T00000000150", "T00000000151"]
    assert ranked[0].exact_name and ranked[0].trades_under_typed_name


def test_the_exact_names_of_a_group_keep_the_order_they_had():
    # An inactive exact name in the city typed, a longer name that is in the city's group by the city in its name, and an
    # active exact name with a long ending. The status rule leaves the two exact names as they are (another tie group
    # stands between them). The trade-name rule must not reorder them by status either.
    idle_exact = company("T00000000160", "ZEPHYR LANES LLC", city="INVENTVILLE", status="I")
    between = company("T00000000161", "ZEPHYR LANES INVENTVILLE", city="ELSEWHERE")
    active_exact = company("T00000000162", "ZEPHYR LANES COMPANY INCORPORATED", city="INVENTVILLE")
    owner = company("T00000000163", "INVENTED HOLDINGS LLC", city="INVENTVILLE")
    plain = rank([idle_exact, between, active_exact], "Zephyr Lanes", city="Inventville")
    assert numbers(plain) == ["T00000000160", "T00000000161", "T00000000162"], [(c.company.document_number, c.similarity, c.exact_name) for c in plain]
    ranked = rank([idle_exact, between, active_exact], "Zephyr Lanes", city="Inventville", trade_names=[trade_name(owner, "ZEPHYR LANES")])
    assert numbers(ranked) == ["T00000000160", "T00000000162", "T00000000163", "T00000000161"]


def test_a_later_group_is_put_in_order_too():
    far_longer = company("T00000000170", "ZEPHYR LANES SUPPLY CO", city="ELSEWHERE")
    far_owner = company("T00000000171", "INVENTED HOLDINGS LLC", city="ELSEWHERE")
    names = [trade_name(LANES_OWNER, "ZEPHYR LANES"), trade_name(far_owner, "ZEPHYR LANES", registration="X26000900171")]
    ranked = rank(lanes_in_the_city() + [far_longer], "Zephyr Lanes", city="Inventville", trade_names=names, limit=None)
    assert numbers(ranked) == ["T00000000040", "T00000000041", "T00000000042", "T00000000043", "T00000000171", "T00000000170"]


def test_a_later_group_is_put_in_order_when_the_first_has_nobody_trading_under_the_name():
    far_longer = company("T00000000170", "ZEPHYR LANES SUPPLY CO", city="ELSEWHERE")
    far_owner = company("T00000000171", "INVENTED HOLDINGS LLC", city="ELSEWHERE")
    ranked = rank(lanes_in_the_city() + [far_longer], "Zephyr Lanes", city="Inventville", trade_names=[trade_name(far_owner, "ZEPHYR LANES", registration="X26000900171")], limit=None)
    assert numbers(ranked) == ["T00000000041", "T00000000042", "T00000000043", "T00000000171", "T00000000170"]


def test_everyone_else_in_the_group_keeps_the_order_they_had_whatever_their_status():
    idle_nearer = company("T00000000180", "ZENTRIQ ROOFING II CO", status="I")
    active_further = company("T00000000181", "ZENTRIQ ROOFING & REMODELING INC")
    owner = company("T00000000182", "INVENTED HOLDINGS LLC")
    plain = rank([idle_nearer, active_further], "Zentriq Roofing")
    assert numbers(plain) == ["T00000000180", "T00000000181"], [c.similarity for c in plain]
    ranked = rank([idle_nearer, active_further], "Zentriq Roofing", trade_names=[trade_name(owner, "ZENTRIQ ROOFING")])
    assert numbers(ranked) == ["T00000000182", "T00000000180", "T00000000181"], [c.similarity for c in ranked]


def test_the_companies_that_trade_under_the_name_keep_their_order_whether_at_98_or_at_100():
    by_name = company("T00000000190", "ZEPHYR LANE SUPPLY LLC")       # holds the typed words, trades under a name 98 from the typed one
    alone = company("T00000000191", "INVENTED HOLDINGS LLC")          # there through its trade name alone, which is the typed name (100)
    names = [trade_name(by_name, "ZEPHYR LANES", registration="X26000900190"), trade_name(alone, "ZEPHYR LANE", registration="X26000900191")]
    ranked = rank([by_name], "Zephyr Lane", trade_names=names)
    assert [c.trade_similarity for c in ranked] == [98, 100] and all(c.trades_under_typed_name for c in ranked)
    assert numbers(ranked) == ["T00000000190", "T00000000191"]


def test_a_near_registered_name_with_an_unrelated_trade_name_is_not_trading_under_the_typed_name():
    near = company("T00000000200", "ZENTRIQ ROOFINGS")               # one letter from the typed name, lacks the typed word
    holds = company("T00000000201", "ZENTRIQ ROOFING SUPPLY LLC")
    ranked = rank([near, holds], "Zentriq Roofing", trade_names=[trade_name(near, "ALDER RIVER CAFE")])
    by_number = {c.company.document_number: c for c in ranked}
    assert by_number["T00000000200"].similarity >= 98 and not by_number["T00000000200"].every_word and by_number["T00000000200"].trade_name is not None
    assert not by_number["T00000000200"].trades_under_typed_name
    assert numbers(ranked) == ["T00000000201", "T00000000200"]


def test_the_two_points_are_read_from_the_rules_own_constant(monkeypatch):
    import datum.search as search_module
    monkeypatch.setattr(search_module, "TRADE_NAME_FIRST_WITHIN", 4)
    ranked = rank([], "Zephyr Lanez", trade_names=[trade_name(LANES_OWNER, "ZEPHYR LANES")])
    assert ranked[0].trade_similarity == 96 and ranked[0].trades_under_typed_name


def test_a_company_that_trades_under_the_name_and_stood_above_an_exact_name_moves_under_it():
    longer_trading = company("T00000000210", "ZENTRIQ ROOFING II CO")                     # 94, and it trades under the typed name
    long_ending = company("T00000000211", "ZENTRIQ ROOFING COMPANY INCORPORATED")         # the exact name, 88
    plain = rank([longer_trading, long_ending], "Zentriq Roofing")
    assert numbers(plain) == ["T00000000210", "T00000000211"]
    ranked = rank([longer_trading, long_ending], "Zentriq Roofing", trade_names=[trade_name(longer_trading, "ZENTRIQ ROOFING")])
    assert numbers(ranked) == ["T00000000211", "T00000000210"] and ranked[1].trades_under_typed_name


def test_a_company_found_by_its_own_name_passes_step_1_by_a_trade_name_one_letter_off():
    found_by_name = company("T00000000220", "ZEPHYR LAN CORP")        # lacks the typed word LANE, and is in the pool by its own name
    holds = company("T00000000221", "ZEPHYR LANE SUPPLY LLC")
    ranked = rank([found_by_name, holds], "Zephyr Lane", trade_names=[trade_name(found_by_name, "ZEPHYR LANES")])
    assert numbers(ranked) == ["T00000000220", "T00000000221"]
    assert ranked[0].found_by_registered_name and not ranked[0].every_word and not ranked[0].trade_every_word and ranked[0].trades_under_typed_name


def test_a_company_with_a_longer_trade_name_is_not_dropped_when_another_company_trades_under_the_typed_name():
    # What this pins is that the third part of a group is kept: the pass once returned the first two parts alone. The order
    # of the two is the sort key's own, a trade name at 100 above a longer one, with or without the pass.
    longer_owner = company("T00000000230", "ALDER RIVER CORPORATION, INC.")
    owner = company("T00000000231", "INVENTED HOLDINGS LLC")
    names = [trade_name(longer_owner, "ZEPHYR LANES OF INVENTVILLE EAST", registration="X26000900230"), trade_name(owner, "ZEPHYR LANES", registration="X26000900231")]
    ranked = rank([], "Zephyr Lanes", trade_names=names)
    assert numbers(ranked) == ["T00000000231", "T00000000230"]
    assert [c.trades_under_typed_name for c in ranked] == [True, False]


def test_status_never_puts_a_lower_level_above_a_higher_one_among_the_companies_that_trade_under_the_name():
    # The second review round's case. Both companies trade under the typed name and both are in the city's group: the
    # inactive one because its PRINCIPAL city is the city typed (Likely), the active one because its registration's
    # mailing city is (which raises no level: Possible). Putting the active one first would put a Possible above a Likely
    # for status alone, which active_before_inactive() promises never to do, and this pass keeps the promise.
    in_the_city = company("T00000000150", "ALDER RIVER HOLDINGS LLC", city="INVENTVILLE", status="I")
    elsewhere = company("T00000000151", "INVENTED GROUP INC", city="ELSEWHERE")
    owner, registration = trade_name(elsewhere, "ZEPHYR LANES", registration="X26000900151")
    names = [trade_name(in_the_city, "ZEPHYR LANES", registration="X26000900150"), (owner, replace(registration, mailing_city="INVENTVILLE"))]
    ranked = rank([], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert numbers(ranked) == ["T00000000150", "T00000000151"] and all(c.trades_under_typed_name for c in ranked)
    assert [match_level(c, True) for c in ranked] == ["Likely", "Possible"]
    # With both principal cities in the city typed the two are of one level, and the active one leads.
    both_in = [trade_name(in_the_city, "ZEPHYR LANES", registration="X26000900150"), trade_name(replace(elsewhere, principal_city="INVENTVILLE"), "ZEPHYR LANES", registration="X26000900151")]
    assert numbers(rank([], "Zephyr Lanes", city="Inventville", trade_names=both_in)) == ["T00000000151", "T00000000150"]
    # Three of them: an active and an inactive company whose principal city is the city typed, and the active one elsewhere.
    # The two Likely ones stand active first, and the active Possible one stays under the inactive Likely one.
    third = company("T00000000152", "INVENTED OPERATOR 2 LLC", city="INVENTVILLE")
    three = rank([], "Zephyr Lanes", city="Inventville", trade_names=names + [trade_name(third, "ZEPHYR LANES", registration="X26000900152")])
    assert numbers(three) == ["T00000000152", "T00000000150", "T00000000151"] and [match_level(c, True) for c in three] == ["Likely", "Likely", "Possible"]


def test_a_trade_name_one_letter_off_takes_its_company_past_the_city_step_and_the_question_row_says_so():
    # What question Q139 discloses as the one place the change crosses the city: step 1 counts a trade name within two
    # points as the typed name. A company elsewhere trading as ZEPHYR LANES, for a typed ZEPHYR LANE, stands above a
    # company in the city typed whose own name lacks the typed word. Until Dec 18, 2026 the city decided between them.
    in_the_city = company("T00000000160", "ZEPHYR LANESIDE CAFE LLC", city="INVENTVILLE")
    owner = company("T00000000161", "INVENTED HOLDINGS LLC", city="ELSEWHERE")
    ranked = rank([in_the_city], "Zephyr Lane", city="Inventville", trade_names=[trade_name(owner, "ZEPHYR LANES")])
    assert numbers(ranked) == ["T00000000161", "T00000000160"]
    first, second = ranked
    assert first.trades_under_typed_name and first.trade_similarity == 98 and not first.trade_every_word and not second.every_word
    assert [match_level(c, True) for c in ranked] == ["Possible", "Likely"]   # the level is still what the principal city earns (rule S4)
    assert numbers(sorted(ranked, key=lambda c: by_words_then_city(replace(c, trades_under_typed_name=False)))) == ["T00000000160", "T00000000161"]   # the order before the rule


# The third review round found that the status step among the companies that trade under the typed name could still
# put a Possible above a Likely when the two levels alternate, and that no test above failed with the step switched off.
# The step now reads the part as stretches of neighbours of one level. Each test below states the order before the pass
# and after it. The ones whose order changes fail when the step does nothing; d, e, i and j, whose order must stay as it
# was, fail when the step does too much.

def before_the_trade_name_pass(ranked):
    return numbers(active_before_inactive(sorted(ranked, key=by_words_then_city)))


def trade_name_in_place(owner, name, registration, mailing_city="INVENTVILLE"):
    """A trade name whose registration's mailing city is the city typed (rule P6)."""
    held_by, row = trade_name(owner, name, registration=registration)
    return held_by, replace(row, mailing_city=mailing_city)


def levels_with_a_city(ranked):
    return [match_level(c, True) for c in ranked]


def test_status_step_a_the_active_one_leads_among_companies_whose_principal_city_agrees():
    # The status test above with a city typed: both companies are Likely, so it is the city_match-True set that is sorted.
    idle_by_name = company("T00000000300", "ZEPHYR LANES SUPPLY LLC", city="INVENTVILLE", status="I")
    active_owner = company("T00000000301", "INVENTED HOLDINGS LLC", city="INVENTVILLE")
    names = [trade_name(idle_by_name, "ZEPHYR LANES", registration="X26000900300"), trade_name(active_owner, "ZEPHYR LANES", registration="X26000900301")]
    ranked = rank([idle_by_name], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000300", "T00000000301"]
    assert numbers(ranked) == ["T00000000301", "T00000000300"] and levels_with_a_city(ranked) == ["Likely", "Likely"]


def test_status_step_b_the_active_likely_one_leads_the_likely_ones_when_a_possible_one_is_in_the_part_too():
    idle_by_name = company("T00000000310", "ZEPHYR LANES SUPPLY LLC", city="INVENTVILLE", status="I")
    active_owner = company("T00000000311", "INVENTED HOLDINGS LLC", city="INVENTVILLE")
    possible = company("T00000000312", "INVENTED GROUP INC", city="ELSEWHERE")
    names = [trade_name(idle_by_name, "ZEPHYR LANES", registration="X26000900310"), trade_name(active_owner, "ZEPHYR LANES", registration="X26000900311"),
             trade_name_in_place(possible, "ZEPHYR LANES", "X26000900312")]
    ranked = rank([idle_by_name], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000310", "T00000000311", "T00000000312"]
    assert numbers(ranked) == ["T00000000311", "T00000000310", "T00000000312"] and levels_with_a_city(ranked) == ["Likely", "Likely", "Possible"]


def test_status_step_c_the_active_possible_one_leads_the_possible_ones_when_a_likely_one_is_in_the_part_too():
    likely = company("T00000000320", "ZEPHYR LANES SUPPLY LLC", city="INVENTVILLE")
    idle_possible_by_name = company("T00000000321", "ZEPHYR LANES TRADING CO", city="ELSEWHERE", status="I")
    active_possible = company("T00000000322", "INVENTED GROUP INC", city="ELSEWHERE")
    names = [trade_name(likely, "ZEPHYR LANES", registration="X26000900320"), trade_name_in_place(idle_possible_by_name, "ZEPHYR LANES", "X26000900321"),
             trade_name_in_place(active_possible, "ZEPHYR LANES", "X26000900322")]
    ranked = rank([likely, idle_possible_by_name], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000320", "T00000000321", "T00000000322"]
    assert numbers(ranked) == ["T00000000320", "T00000000322", "T00000000321"] and levels_with_a_city(ranked) == ["Likely", "Possible", "Possible"]


def test_status_step_d_a_registration_in_the_place_typed_does_not_make_two_levels_one():
    # The second round's case, but the registration of the company IN the city names the city too, as such a company's
    # usually does. Both companies then have trade_place_agrees True, and only the principal city tells the levels apart.
    in_the_city = company("T00000000330", "ALDER RIVER HOLDINGS LLC", city="INVENTVILLE", status="I")
    elsewhere = company("T00000000331", "INVENTED GROUP INC", city="ELSEWHERE")
    names = [trade_name_in_place(in_the_city, "ZEPHYR LANES", "X26000900330"), trade_name_in_place(elsewhere, "ZEPHYR LANES", "X26000900331")]
    ranked = rank([], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert all(c.trade_place_agrees for c in ranked)
    assert numbers(ranked) == ["T00000000330", "T00000000331"] and levels_with_a_city(ranked) == ["Likely", "Possible"]


def test_status_step_e_a_possible_one_that_stood_above_a_likely_one_of_the_same_status_stays_there():
    possible = company("T00000000340", "INVENTED GROUP INC", city="ELSEWHERE")
    likely = company("T00000000341", "INVENTED GROUP INC", city="INVENTVILLE")
    names = [trade_name_in_place(possible, "ZEPHYR LANES", "X26000900340"), trade_name(likely, "ZEPHYR LANES", registration="X26000900341")]
    ranked = rank([], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000340", "T00000000341"]
    assert numbers(ranked) == ["T00000000340", "T00000000341"] and levels_with_a_city(ranked) == ["Possible", "Likely"]


def test_status_step_f_the_active_ones_come_first_when_the_group_holds_nobody_else():
    idle_by_name = company("T00000000350", "ZEPHYR LANES SUPPLY LLC", status="I")
    active_owner = company("T00000000351", "INVENTED HOLDINGS LLC")
    names = [trade_name(idle_by_name, "ZEPHYR LANES", registration="X26000900350"), trade_name(active_owner, "ZEPHYR LANES", registration="X26000900351")]
    ranked = rank([idle_by_name], "Zephyr Lanes", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000350", "T00000000351"]
    assert numbers(ranked) == ["T00000000351", "T00000000350"]


def test_status_step_g_the_active_ones_come_first_under_an_exact_name_of_the_group():
    exact = company("T00000000360", "ZEPHYR LANES LLC")
    idle_by_name = company("T00000000361", "ZEPHYR LANES SUPPLY LLC", status="I")
    active_owner = company("T00000000362", "INVENTED HOLDINGS LLC")
    names = [trade_name(idle_by_name, "ZEPHYR LANES", registration="X26000900361"), trade_name(active_owner, "ZEPHYR LANES", registration="X26000900362")]
    ranked = rank([exact, idle_by_name], "Zephyr Lanes", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000360", "T00000000361", "T00000000362"]
    assert numbers(ranked) == ["T00000000360", "T00000000362", "T00000000361"]


def test_status_step_h_three_of_one_level_the_two_active_ones_pass_the_inactive_one_and_keep_their_order():
    idle_by_name = company("T00000000370", "ZEPHYR LANES SUPPLY LLC", status="I")
    first_owner = company("T00000000371", "INVENTED HOLDINGS LLC")
    second_owner = company("T00000000372", "INVENTED HOLDINGS LLC")
    names = [trade_name(idle_by_name, "ZEPHYR LANES", registration="X26000900370"), trade_name(first_owner, "ZEPHYR LANES", registration="X26000900371"),
             trade_name(second_owner, "ZEPHYR LANES", registration="X26000900372")]
    ranked = rank([idle_by_name], "Zephyr Lanes", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000370", "T00000000371", "T00000000372"]
    assert numbers(ranked) == ["T00000000371", "T00000000372", "T00000000370"]


def test_status_step_i_status_never_puts_a_possible_one_above_a_likely_one_that_stood_above_it():
    # The promise of the test named test_status_never_puts_a_lower_level_above_a_higher_one..., with the levels interleaved:
    # an inactive Likely company, an active Possible one under it, and an active Likely one under both.
    idle_likely = company("T00000000380", "ZEPHYR LANES SUPPLY LLC", city="INVENTVILLE", status="I")
    active_possible = company("T00000000381", "INVENTED GROUP INC", city="ELSEWHERE")
    active_likely = company("T00000000382", "INVENTED GROUP INC", city="INVENTVILLE")
    names = [trade_name(idle_likely, "ZEPHYR LANES", registration="X26000900380"), trade_name_in_place(active_possible, "ZEPHYR LANES", "X26000900381"),
             trade_name(active_likely, "ZEPHYR LANES", registration="X26000900382")]
    ranked = rank([idle_likely], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000380", "T00000000381", "T00000000382"]
    # The Likely one still stands above the Possible one. The active Likely one does not pass the Possible one to get ahead of it:
    # a company moves only past neighbours of its own level, so the three keep the order they had.
    assert numbers(ranked) == ["T00000000380", "T00000000381", "T00000000382"] and levels_with_a_city(ranked) == ["Likely", "Possible", "Likely"]


def test_status_step_j_status_never_lifts_a_possible_one_above_a_likely_one():
    # The other way round: an inactive Possible company, an active Likely one under it, and an active Possible one under both.
    idle_possible = company("T00000000390", "ZEPHYR LANES TRADING CO", city="ELSEWHERE", status="I")
    active_likely = company("T00000000391", "INVENTED GROUP INC", city="INVENTVILLE")
    active_possible = company("T00000000392", "INVENTED GROUP INC", city="ELSEWHERE")
    names = [trade_name_in_place(idle_possible, "ZEPHYR LANES", "X26000900390"), trade_name(active_likely, "ZEPHYR LANES", registration="X26000900391"),
             trade_name_in_place(active_possible, "ZEPHYR LANES", "X26000900392")]
    ranked = rank([idle_possible], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000390", "T00000000391", "T00000000392"]
    assert numbers(ranked) == ["T00000000390", "T00000000391", "T00000000392"] and levels_with_a_city(ranked) == ["Possible", "Likely", "Possible"]


def test_status_step_k_the_likely_ones_are_put_active_first_when_a_possible_one_leads_the_part():
    possible_by_name = company("T00000000400", "ZEPHYR LANES SUPPLY LLC", city="ELSEWHERE")
    idle_likely_by_name = company("T00000000401", "ZEPHYR LANES TRADING AND SUPPLY LLC", city="INVENTVILLE", status="I")
    active_likely = company("T00000000402", "INVENTED GROUP INC", city="INVENTVILLE")
    names = [trade_name_in_place(possible_by_name, "ZEPHYR LANES", "X26000900400"), trade_name(idle_likely_by_name, "ZEPHYR LANES", registration="X26000900401"),
             trade_name(active_likely, "ZEPHYR LANES", registration="X26000900402")]
    ranked = rank([possible_by_name, idle_likely_by_name], "Zephyr Lanes", city="Inventville", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000400", "T00000000401", "T00000000402"]
    assert numbers(ranked) == ["T00000000400", "T00000000402", "T00000000401"] and levels_with_a_city(ranked) == ["Possible", "Likely", "Likely"]


def test_status_step_l_a_company_with_no_status_on_record_is_not_counted_as_active():
    blank_by_name = company("T00000000410", "ZEPHYR LANES SUPPLY LLC", status="")
    active_owner = company("T00000000411", "INVENTED HOLDINGS LLC")
    names = [trade_name(blank_by_name, "ZEPHYR LANES", registration="X26000900410"), trade_name(active_owner, "ZEPHYR LANES", registration="X26000900411")]
    ranked = rank([blank_by_name], "Zephyr Lanes", trade_names=names)
    assert before_the_trade_name_pass(ranked) == ["T00000000410", "T00000000411"]
    assert numbers(ranked) == ["T00000000411", "T00000000410"]


# --- A typed ZIP code (question Q105, Dec 24, 2026) ------------------------------------------------------------------
# Andres's choice: "an exact ZIP code ranks first". The three things it may not do are rise above a name that holds every
# typed word, change a match level, and count a ZIP code that is only near.

def zipped(document_number, entity_name, zip_code, city="JACKSONVILLE", status="A"):
    return replace(company(document_number, entity_name, city=city, status=status), principal_zip=zip_code)


def test_an_exact_zip_code_ranks_before_the_city_and_before_a_nearer_name():
    pool = [zipped("T00000000501", "ZEPHYR ROOFING LLC", "33130", city="MIAMI"), zipped("T00000000502", "ZEPHYR ROOFING OF INVENTVILLE LLC", "32003", city="INVENTVILLE"),
            zipped("T00000000503", "ZEPHYR ROOFING AND SIDING LLC", "32259", city="SAINT JOHNS"), zipped("T00000000504", "ZEPHYR SIDING LLC", "32259", city="INVENTVILLE")]
    assert numbers(rank(pool, "Zephyr Roofing", "Inventville", limit=None)) == ["T00000000502", "T00000000501", "T00000000503", "T00000000504"]
    ranked = rank(pool, "Zephyr Roofing", "Inventville", limit=None, zip_code="32259")
    assert numbers(ranked) == ["T00000000503", "T00000000502", "T00000000501", "T00000000504"]   # the last one has the ZIP code and the city, and lacks a typed word, so its ZIP code counts for nothing
    assert [place_for_order(c) for c in ranked] == [0, 1, 2, 1] and [c.zip_match for c in ranked] == [True, False, False, True]


@pytest.mark.parametrize("on_record, agrees", [
    ("32259", True), ("32259-1234", True), ("322591234", True),            # the state writes some with four more digits
    ("32258", False), ("32250", False), ("3225", False), ("", False), (None, False), ("132259", False),
])
def test_a_zip_code_agrees_when_its_five_digits_are_equal_and_never_when_it_is_near(on_record, agrees):
    found = rank([zipped("T00000000505", "ZEPHYR ROOFING LLC", on_record)], "Zephyr Roofing", zip_code="32259")[0]
    assert found.zip_match is agrees
    assert not rank([zipped("T00000000505", "ZEPHYR ROOFING LLC", on_record)], "Zephyr Roofing")[0].zip_match   # nothing typed agrees with nothing, a blank record included


def test_the_zip_code_of_a_trade_names_registration_counts_and_chooses_the_name_a_company_carries():
    owner, other = company("T00000000506", "INVENTED HOLDINGS LLC", city="ORLANDO"), company("T00000000507", "ALDER LANE FOODS INC", city="ORLANDO")
    names = [placed(owner, "SUNNY SUBS", "X26000900501", "INVENTIA", "INVENTVILLE", "33130"), placed(owner, "SUNNY SUBS OAKLEAF", "X26000900502", "OTHERLAND", "ELSEWHERE", "32259"),
             placed(other, "SUNNY SUBS", "X26000900503", "INVENTIA", "INVENTVILLE", "33131")]
    first, second = search_pool(FakeBackend([], names), "Sunny Subs", "Inventville", zip_code="32259")
    assert first.company is owner and first.trade_name.registration_number == "X26000900502"   # the registration that moved it is the one its card shows
    assert first.trade_zip_agrees and not first.zip_match and not first.trade_place_agrees and not second.trade_zip_agrees
    assert match_level(first, True) == match_level(second, True) == "Possible"                 # rule S4: no level changes
    line = "that registration gives a mailing address in ZIP code 32259, which is the one you gave"
    assert trade_zip_evidence(first) == line and trade_zip_evidence(second) is None
    reasons = evidence(first, city_given=True, trade_name=True)
    assert reasons[reasons.index(line) - 1] == trade_name_evidence(first) and line not in evidence(first, city_given=True)   # another record's statement: only a caller that cites it gets it
    # A registration whose trade name does not fit the typed one says nothing about it. SUBZ is 88 to SUBS, under TYPING_SLIP.
    near = search_pool(FakeBackend([], [placed(owner, "SUNNY SUBZ", "X26000900504", zip_code="32259")]), "Sunny Subs", zip_code="32259")[0]
    assert not near.trade_every_word and not near.trade_zip_agrees and trade_zip_evidence(near) is None


def test_a_companys_own_zip_code_is_said_as_its_own_records_statement_and_only_when_it_agrees():
    here = rank([zipped("T00000000508", "ZEPHYR ROOFING LLC", "32259")], "Zephyr Roofing", zip_code="32259")[0]
    there = rank([zipped("T00000000508", "ZEPHYR ROOFING LLC", "33130")], "Zephyr Roofing", zip_code="32259")[0]
    assert "principal ZIP code on record is the one you gave" in evidence(here, city_given=False)
    assert not [text for text in evidence(there, city_given=False) if "ZIP" in text]
    assert match_level(here, False) == match_level(there, False) == "Strong"


def test_an_exact_zip_code_also_comes_before_a_company_that_the_other_spelling_of_and_may_not_move():
    # typed_names_keep_their_places() holds a company under the typed spelling where it was. The ZIP code is the one thing that passes it.
    kept, longer = zipped("T00000000509", "IBIS AND REED, INC.", "33130"), zipped("T00000000510", "IBIS & REED ROOFING, LLC", "32259")

    class OneSpelling(FakeBackend):
        def nearest(self, search_key, limit):
            return [c for c in self.companies if ("AND" in c.name_key.split()) == ("AND" in search_key.split())]

    backend = OneSpelling([kept, longer])
    assert numbers(search_pool(backend, "Ibis and Reed")) == ["T00000000509", "T00000000510"]
    assert numbers(search_pool(backend, "Ibis and Reed", zip_code="32259")) == ["T00000000510", "T00000000509"]
    assert numbers(search_pool(backend, "Ibis and Reed", zip_code="33130")) == ["T00000000509", "T00000000510"]


def test_an_active_company_leads_an_inactive_one_in_the_same_zip_code_and_never_passes_it_from_outside():
    pool = [zipped("T00000000511", "ZEPHYR ROOFING LLC", "32259", status="I"), zipped("T00000000512", "ZEPHYR ROOFING INC", "32259"), zipped("T00000000513", "ZEPHYR ROOFING CORP", "33130")]
    assert numbers(rank(pool, "Zephyr Roofing", zip_code="32259")) == ["T00000000512", "T00000000511", "T00000000513"]


@pytest.mark.parametrize("typed,name,fits", [
    ("Zentriq Pools", "ZENTRIQ POOL'S COMPANY", True),                    # POOL S on record, and one letter more in what was typed
    ("Zephyr Poolz", "ZEPHYR POOLS SERVICE LLC", True), ("Zephyr Paintng", "ZEPHYR PAINTING INC", True),
    ("The Zephyr and Sons, LLC", "ZEPHYR SONS INC", True),                # THE, AND and a legal ending are not looked for
    ("Zephyr Heatng", "ZEPHYR HEALTH LLC", False), ("Ibis and Reed", "IBIS AND ROAD LLC", False), ("Zephyr Roofing", "ZEPHYR LLC", False),
])
def test_a_name_fits_the_typed_one_when_it_holds_every_typed_word_but_for_a_slip(typed, name, fits):
    assert fits_the_typed_name(name_key(typed), name_key(name)) is fits


def test_a_typed_zip_code_never_puts_a_name_that_does_not_fit_above_one_that_does():
    # Found by the first review: with a misspelled name no company holds every typed word, and the ZIP code then lifted a far name to the top.
    near, far = zipped("T00000000521", "ZEPHYR HEATING LLC", "33130"), zipped("T00000000522", "SENIOR HEALTH - ZEPHYR LLC", "32259")
    assert numbers(rank([far, near], "Zephyr Heatng", zip_code="32259")) == ["T00000000521", "T00000000522"]
    here = zipped("T00000000523", "ZEPHYR HEATING AND COOLING LLC", "32259")      # the same slip, and this name fits
    assert numbers(rank([far, near, here], "Zephyr Heatng", zip_code="32259")) == ["T00000000523", "T00000000521", "T00000000522"]
    word = zipped("T00000000526", "ZEPHYR HEATNG OF OCALA LLC", "33130")          # a name that holds the misspelled word itself still comes before them
    assert numbers(rank([near, here, word], "Zephyr Heatng", zip_code="32259")) == ["T00000000526", "T00000000523", "T00000000521"]


def test_a_companys_own_zip_code_counts_by_a_trade_name_that_fits():
    owner, exact = zipped("T00000000524", "INVENTED HOLDINGS LLC", "32259"), zipped("T00000000527", "SUNNY SUBS LLC", "33130")
    names = [placed(owner, "SUNNY SUBS OAKLEAF", "X26000900521", zip_code="33131")]
    assert numbers(rank([exact], "Sunny Subs", trade_names=names)) == ["T00000000527", "T00000000524"]
    found = rank([exact], "Sunny Subs", trade_names=names, zip_code="32259")
    assert numbers(found) == ["T00000000524", "T00000000527"] and found[0].zip_match and not found[0].trade_zip_agrees


def test_the_registration_with_the_zip_code_is_carried_only_when_its_name_fits():
    owner = company("T00000000525", "INVENTED HOLDINGS LLC")
    names = [placed(owner, "SUNNYSIDE CAFE", "X26000900525", zip_code="32259"), placed(owner, "SUNNY SUBZ", "X26000900526", zip_code="33130")]
    (found,) = rank([], "Sunny Subs", trade_names=names, zip_code="32259")
    assert found.trade_name.trade_name == "SUNNY SUBZ" and not found.trade_zip_agrees
    slip = [placed(owner, "SUNNY SUBS MARKETS", "X26000900527", zip_code="33130"), placed(owner, "SUNNY SUBS MARKET", "X26000900528", zip_code="32259")]
    (found,) = rank([], "Suny Subs Market", trade_names=slip, zip_code="32259")   # SUNY for SUNNY: no name holds every typed word, and the ZIP code still counts
    assert found.trade_name.registration_number == "X26000900528" and found.trade_zip_agrees and place_for_order(found) == 0


@pytest.mark.parametrize("registered,trade_name,status", [
    ("ZEPHYR 33109 LLC", None, "A"), ("ZEPHYR 33109 TRANSPORT LLC", None, "A"), ("33109 ZEPHYR INC", None, "A"),   # the number at the end of the name, in the middle and at the front
    ("ZEPHYR 33109 LLC", None, "I"),                                      # an inactive company is shown too
    ("INVENTED HOLDINGS LLC", "ZEPHYR 33109", "A"), ("INVENTED HOLDINGS LLC", "ZEPHYR #33109 OAKLEAF", "A"),   # a chain's store number
])
def test_a_number_that_a_name_holds_with_every_typed_word_is_a_part_of_the_name(registered, trade_name, status):
    # Both reviews found this on the real register: read as a ZIP code, the number left the name, and the company typed letter for letter left the page.
    meant, others = company("T00000000532", registered, city="MIAMI", status=status), [zipped("T00000000531", "ZEPHYR LLC", "33109"), zipped("T00000000533", "ZEPHYR SERVICES INC", "33109")]
    names = [placed(meant, trade_name, "X26000900532", zip_code="33130")] if trade_name else []
    backend = FakeBackend(others if trade_name else [*others, meant], names)
    assert name_or_zip_code(backend, "Zephyr", "33109", "Zephyr 33109") == ("Zephyr 33109", "")
    assert numbers(search_pool(backend, "Zephyr 33109"))[0] == "T00000000532"
    assert name_or_zip_code(backend, "Zephyr", "33131", "Zephyr 33131") == ("Zephyr", "33131")              # another number is no part of it
    assert name_or_zip_code(backend, "Zephyr Roofing", "33109", "Zephyr Roofing 33109") == ("Zephyr Roofing", "33109")   # a typed word is missing from it


def test_a_store_number_one_digit_away_is_not_the_typed_one_and_the_whole_pool_is_looked_at():
    near = [placed(company(f"T0000000054{n}", "INVENTED HOLDINGS LLC"), f"SUNNY SUBS SANDWICHES 3225{n}", f"X2600090054{n}") for n in range(5)]
    assert name_or_zip_code(FakeBackend([], near), "Sunny Subs Sandwiches", "32259", "Sunny Subs Sandwiches 32259") == ("Sunny Subs Sandwiches", "32259")
    far = company("T00000000549", "SUNNY SUBS SANDWICHES OF OAKLEAF 32259 LLC")
    many = [company(f"T0000000055{n}", f"SUNNY SUBS SANDWICHES 3225{n} LLC") for n in range(8)]
    assert name_or_zip_code(FakeBackend([*many, far], near), "Sunny Subs Sandwiches", "32259", "Sunny Subs Sandwiches 32259") == ("Sunny Subs Sandwiches 32259", "")


@pytest.mark.parametrize("registered,trade_name,typed", [
    ("33109 ZEPHYR INVESTMENTS LLC", None, "33109 Zephyr Investmnts"), ("ZEPHYR INVESTMENTS 33109 LLC", None, "Zephir Investments 33109"),
    ("ZEPHYR 33109 INVESTMENTS LLC", None, "Zephyr 33109 Investment"),
    ("INVENTED HOLDINGS LLC", "ZEPHYR INVESTMENTS 33109", "Zephyr Investmnts 33109"),
])
def test_a_typing_slip_in_another_word_does_not_make_a_number_of_the_name_a_zip_code(registered, trade_name, typed):
    # The fix-only check of Dec 24, 2026 found it: one letter off, and the company typed left the page.
    meant = company("T00000000536", registered, city="MIAMI")
    names = [placed(meant, trade_name, "X26000900536", zip_code="33130")] if trade_name else []
    backend = FakeBackend([zipped("T00000000537", "ZEPHYR INVESTMENTS OF MIAMI LLC", "33109"), *([] if trade_name else [meant])], names)
    without = " ".join(typed.replace("33109", " ").split())
    assert name_or_zip_code(backend, without, "33109", typed) == (typed, "")
    assert name_or_zip_code(backend, without, "33108", typed.replace("33109", "33108")) == (without, "33108")   # the number itself gets no slip
    assert name_or_zip_code(backend, f"{without} Roofing", "33109", f"{typed} Roofing") == (f"{without} Roofing", "33109")   # a word the name lacks is no slip


def test_a_number_is_a_zip_code_when_no_name_holds_it_and_the_register_is_asked_only_when_it_stood_in_the_name():
    backend = FakeBackend([zipped("T00000000531", "ZEPHYR LLC", "33109"), company("T00000000534", "33109 HOLDINGS LLC"), company("T00000000535", "ZEPHYR 33109 LLC")])
    assert name_or_zip_code(backend, "Zephyr", "33109", "") == ("Zephyr", "33109") and backend.calls == []   # it stood behind a city or a street
    assert name_or_zip_code(backend, "Zephyr", "", "") == ("Zephyr", "") and backend.calls == []
    assert name_or_zip_code(FakeBackend(backend.companies[:2]), "Zephyr", "33109", "Zephyr 33109") == ("Zephyr", "33109")


def test_only_a_company_whose_name_fits_passes_the_ones_under_the_typed_name_by_its_zip_code():
    class OneSpelling(FakeBackend):
        def nearest(self, search_key, limit):
            return [c for c in self.companies if ("AND" in c.name_key.split()) == ("AND" in search_key.split())]

    kept, road = zipped("T00000000541", "IBIS AND REED, INC.", "33130"), zipped("T00000000542", "IBIS AND ROAD LLC", "32259")
    added = zipped("T00000000543", "IBIS & REED ROOFING LLC", "33130")
    assert numbers(search_pool(OneSpelling([kept, road, added]), "Ibis and Reed", zip_code="32259")) == ["T00000000541", "T00000000543", "T00000000542"]


def test_every_reason_for_a_place_is_said_the_zip_code_beside_the_city_and_the_trade_name():
    owner = zipped("T00000000544", "INVENTED HOLDINGS LLC", "32259", city="ELSEWHERE")
    (found,) = rank([], "Sunny Subs", "Inventville", trade_names=[placed(owner, "SUNNY SUBS", "X26000900544", "OTHERLAND", "INVENTVILLE", "32259")], zip_code="32259")
    said = evidence(found, city_given=True, trade_name=True)
    assert trade_place_evidence(found) in said and trade_zip_evidence(found) in said and wording.EVIDENCE_ZIP_MATCHES in said


def test_a_card_has_the_zip_code_when_either_of_its_two_records_does_however_close_the_trade_name_is():
    owner = zipped("T00000000545", "INVENTED HOLDINGS LLC", "33130")
    (found,) = rank([], "Sunny Subs", trade_names=[placed(owner, "SUNNY SUBZ", "X26000900545", zip_code="32259")], zip_code="32259")
    assert not found.trade_zip_agrees and has_zip_code(found, "32259") and not has_zip_code(found, "33131")
    assert not has_zip_code(rank([zipped("T00000000546", "SUNNY SUBS LLC", "33130")], "Sunny Subs", zip_code="32259")[0], "32259")


@pytest.mark.parametrize("name, words", [
    ("A+ Roofing, L.L.C.", ["A+", "ROOFING"]), ("Joe\u2019s Plumbing", ["JOE'S", "PLUMBING"]), ("JOE & SON'S PLUMBING LLC", ["JOE", "SON'S", "PLUMBING"]),
    ("The Harbor and Sons Co., Inc.", ["HARBOR", "SONS"]), ("Harbor Dental P.A.", ["HARBOR", "DENTAL"]), ("Inc", ["INC"]), ("L & L Roofing", ["L", "L", "ROOFING"]),
])
def test_what_a_page_says_of_a_name_rests_on_its_words_as_written(name, words):
    # It fails if a sign is read away, as the matching does: A ROOFING is not "the name you typed" for A+ Roofing.
    assert words_as_written(name) == words


def test_one_letter_apart_takes_one_letter_and_no_more_and_leaves_short_names_alone():
    for first, second, expected in (("REALY GOOD BEER", "REALLY GOOD BEER", True), ("GOOD BEERS", "GOOD BEER", True), ("ZENTRIQ", "ZENTRIX", True), ("ZENTRIQ", "ZENTRIQ", True),
                                    ("ACE", "ACT", False), ("GOOD BEER", "GOOD BEER CO", False), ("ZENTRIQ", "ZANTRIX", False), ("GOODBEER", "GOOBDEER", False)):
        assert one_letter_apart(first, second) is expected and one_letter_apart(second, first) is expected, (first, second)


@pytest.mark.parametrize("typed, name, trade_name, status, expected", [
    ("really good beer", "REALLY GOOD BEER LLC", None, "A", True),
    ("realy good beer", "REALLY GOOD BEER LLC", None, "A", True),
    ("really good beer", "REALLY GOOD BEER LLC", None, "I", False),              # only active companies
    ("really good beer", "REALLY GOOD BEER STORES LLC", None, "A", False),       # a longer name is not that name
    ("the painter", "INVENTED HOLDINGS LLC", "PAINTER", "A", True),              # by its trade name
    ("the paint and body shop", "PAINT & BODY SHOP LLC", None, "A", True),       # a THE and an "&" together
    ("paint and body shop", "THE PAINT & BODY SHOP LLC", None, "A", True),
    ("joes good beer", "JOE'S GOOD BEER INC", None, "A", True),
    ("painter 1", "PAINTER 2 LLC", None, "A", False),                            # another number is another store
    ("painter 1", "PAINTER 1 LLC", None, "A", True),
    ("<UNKNOWN>", "UNKNOWN LLC", None, "A", False),                              # the model's way to say that it read no name
])
def test_who_goes_by_the_words_that_were_read_as_a_description(typed, name, trade_name, status, expected):
    # Decision d50. Each row is one thing that search.goes_by() may or may not leave out of a name.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    company = replace(base, entity_name=name, name_key=name_key(name), status_code=status)
    trades = [(company, TradeName(document_number=company.document_number, trade_name=trade_name, registration_number="X26000900001", status="active", filed_date=date(2020, 1, 1), expiration_date=date(2029, 12, 31),
                                  source_url="https://dos.fl.gov/sunbiz/search/", fetched_at=datetime(2026, 12, 3, tzinfo=timezone.utc), fetched_at_is_approximate=False))] if trade_name else []
    backend = FakeBackend([company], trade_names=trades)
    assert bool(companies_that_go_by(backend, typed, "", "")) is expected
    assert companies_that_go_by(backend, typed, "", "Race Track Rd") == []       # a street describes a place, so nobody is looked up
