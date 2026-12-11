"""test_synth_run.py: offline tests for evals/synth_run.py, which scores the search on the synthetic cases (leg G1).

What is under test is the COUNTING: how the results of the cases become the table, the causes of a miss and the
panel's figures. The search itself runs against FakeBackend with invented companies, so no database is opened,
no model is called and nothing is billed.

Run from ~/datum:  pytest
"""

import csv                                  # writes the three small files read_synth() joins
from dataclasses import replace             # a copy of a frozen dataclass with one field changed
from datetime import date, datetime, timezone   # an invented company's dates and its UTC fetch time

import pytest                               # the test runner; pytest.raises checks that an error IS raised

from datum.search import Company, FakeBackend, name_key
from evals.run import Case, run_cases
from evals.synth_run import ADDRESS_STYLES, CAUSES, OWN_STYLE, RESULT_COLUMNS, Synth, measures, panel_summary, read_synth, report, result_rows, score


def company(document_number, entity_name, address):
    """An invented company. The document numbers use a prefix (T) the state does not."""
    return Company(
        document_number=document_number, entity_name=entity_name, name_key=name_key(entity_name), status_code="A", filing_type="FLAL",
        file_date=date(2020, 1, 15), principal_address_1=address, principal_city="JACKSONVILLE", principal_state="FL", principal_zip="99999",
        published_on=date(2026, 10, 7), source_url="https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber",
        fetched_at=datetime(2026, 10, 22, 19, 31, 31, tzinfo=timezone.utc), fetched_at_is_approximate=True,
    )


BACKEND = FakeBackend([company("T1", "ACME ROOFING LLC", "12 INVENTED WAY"), company("T2", "BEST POOLS INC", "40 INVENTED RD"),
                       company("T3", "ACME ROOFING OF TAMPA LLC", "7 INVENTED CT"), company("T4", "ZED PLUMBING LLC", "40 INVENTED RD")])
SIX = FakeBackend([company(f"S{n}", f"ACME ROOFING {n} LLC", "1 INVENTED WAY") for n in range(1, 6)] + [company("S6", "ACME ROOF REPAIR INC", "1 INVENTED WAY")])
NAMES = {"T1": "ACME ROOFING LLC", "T2": "BEST POOLS INC", "T4": "ZED PLUMBING LLC", "T9": "GONE AWAY LLC", "S6": "ACME ROOF REPAIR INC"}


def synth(case_id, style, note, expected, name="", street="", city="", same_name_count=0):
    """A case as read_synth() gives it. A note with no extracted name is one the extraction step called not specific."""
    case = Case(case_id=case_id, case_group=style, expected_document_number=expected, business_name=name, city=city, street=street, is_specific=bool(name))
    return Synth(case=case, note=note, expected_name=NAMES[expected], same_name_count=same_name_count, principal_city="JACKSONVILLE")


CASES = [
    synth(1, "a", "acme roofing", "T1", name="Acme Roofing"),                     # first on the page
    synth(2, "b", "best pools jacksonville", "T2", name="Best Pools"),            # first, and the city that was typed did not come back
    synth(3, "e", "acme rofing", "T1"),                                           # the extraction step named no business: asked for more
    synth(4, "c", "40 invented rd", "T2", street="40 invented rd"),               # found by its address
    synth(5, "d", "zed shop", "T2", name="Zed Shop", same_name_count=1),          # another company is first: a wrong match
    synth(6, "c", "99 nowhere st", "T1", street="99 nowhere st"),                 # no company at that address
    synth(7, "a", "acme roofing", "T9", name="Acme Roofing"),                     # the expected company is not among the candidates
]


def scored():
    return score(CASES, BACKEND, clock=iter(range(100)).__next__)                  # a clock that ticks once a call, so every case takes one second


def test_the_measures_count_what_their_names_say():
    assert measures(scored()) == {"cases": 7, "top1": 3, "recall5": 4, "wrong_match": 2, "asked": 1, "city_typed": 1, "city_dropped": 1,
                                  "name_dropped": 1, "p95_ms": 1000}
    assert measures([row for row in scored() if row.case.case_id == 3])["p95_ms"] is None   # a case that was asked about ran no search to time


def test_each_miss_gets_the_cause_of_the_step_where_it_went_wrong():
    causes = {row.case.case_id: row.cause for row in scored()}
    assert causes == {1: "", 2: "", 3: "name_dropped", 4: "", 5: "not_first", 6: "address_none", 7: "not_a_candidate"}
    assert set(causes.values()) - {""} <= set(CAUSES)
    by_id = {row.case.case_id: row for row in scored()}
    assert by_id[5].typed_word_missing and not by_id[1].typed_word_missing        # ZED and SHOP are not words of BEST POOLS INC


def test_every_cause_has_a_case_that_reaches_it():
    def cause(backend, *arguments, **fields):
        return score([synth(*arguments, **fields)], backend)[0].cause
    assert cause(BACKEND, 8, "c", "12 invented way", "T9", name="Invented Way") == "address_as_name"          # an address note read as a business name
    assert cause(BACKEND, 9, "c", "invented way", "T1") == "address_not_usable"                               # no house number came back, so no search ran
    assert cause(BACKEND, 10, "c", "40 invented rd", "T1", street="40 invented rd") == "address_others"       # T2 and T4 are at that address, and T1 is not
    assert cause(BACKEND, 11, "c", "40 invented rd", "T4", street="40 invented rd") == "address_not_first"    # the list is in document-number order: T2, then T4
    assert cause(FakeBackend([]), 12, "a", "acme roofing", "T1", name="Acme Roofing") == "no_candidates"
    assert cause(SIX, 13, "a", "acme roofing", "S6", name="Acme Roofing") == "below_fifth"                    # five names hold both typed words, and S6 holds one
    assert score([synth(13, "a", "acme roofing", "S6", name="Acme Roofing")], SIX)[0].result.place == 6


def test_the_p95_is_the_time_that_95_of_every_100_searches_take_at_most():
    rows = [replace(scored()[0], seconds=float(second)) for second in range(1, 21)]   # twenty searches that took 1 to 20 seconds
    assert measures(rows)["p95_ms"] == 19000                       # 19 of the 20 took 19 seconds or less. Not the slowest (20000), not the middle one (10000)


def test_one_line_per_case_holds_what_the_search_was_given_and_what_it_answered():
    row = result_rows([scored()[4]], "main", {"T4": "ZED PLUMBING LLC"})[0]                    # case 5: `zed shop`, written from a trade name of T2
    assert tuple(row) == RESULT_COLUMNS                            # main() writes the line with these columns, and a key that is not one of them stops the run
    assert row == {"file": "main", "case_id": 5, "style": "d", "same_name_count": 1, "input_text": "zed shop", "business_name": "Zed Shop", "city": "",
                   "street": "", "is_specific": True, "searched": "name", "top1": False, "in_top5": True, "wrong_match": True, "place": 3, "candidates": 4,
                   "typed_word_missing": True, "cause": "not_first", "first_document_number": "T4", "first_entity_name": "ZED PLUMBING LLC",
                   "expected_document_number": "T2", "expected_entity_name": "BEST POOLS INC", "milliseconds": 1000}


def test_a_second_writers_styles_are_scored_and_its_address_style_is_known_by_its_name():
    notes = score([synth(31, "owner asks", "acme roofing", "T1", name="Acme Roofing"), synth(32, "address", "12 invented way", "T1", street="12 invented way"),
                   synth(33, "owner asks", "best pools", "T2"), synth(34, "address", "somewhere", "T2")], BACKEND)
    assert "address" in ADDRESS_STYLES and [row.cause for row in notes] == ["", "", "name_dropped", "address_not_usable"]
    assert measures(notes)["name_dropped"] == 1                    # the address notes are not counted as names that were dropped
    lines = panel_summary(notes)
    assert "1 of 2 companies were found by at least one of their 2 notes and 1 by none" in lines[0]
    assert f"most often was address ({OWN_STYLE}, 1 companies)" in lines[0] and lines[1] == "Companies found by each style: address 1, owner asks 1."


def test_the_report_scores_the_unambiguous_cases_apart_and_keeps_the_checked_cases_on_their_own_line():
    checked = run_cases([Case(case_id=1, case_group="g", expected_document_number="T1", business_name="Acme Roofing", city="", street="", is_specific=True)], BACKEND)
    lines = report(scored(), None, checked)
    assert "| ALL | 7 | 3 (42.9%) | 4 (57.1%) | 2 (28.6%) | 1 (14.3%) | 1 | 1 | 1 | 1000 |" in lines
    assert "| ALL | 6 | 3 (50.0%) | 3 (50.0%) | 1 (16.7%) | 1 (16.7%) | 1 | 1 | 1 | 1000 |" in lines   # without case 5, whose company shares its name
    assert "| checked cases (pipeline/seeds/test_set.csv, 1) | 1 | 1 (100.0%) | 1 (100.0%) | 0 (0.0%) | 0 (0.0%) | - | - | - | - |" in lines
    assert [line for line in lines if line.startswith("- ")] == [f"- 1: {CAUSES[cause]}" for cause in ("name_dropped", "not_first", "address_none", "not_a_candidate")]
    assert not any("Panel" in line for line in lines)              # no panel files, no panel figures


def test_the_panel_counts_companies_and_not_notes():
    notes = [synth(11, "a", "acme roofing", "T1", name="Acme Roofing"), synth(12, "b", "acme jacksonville", "T1", name="Acme Roofing"),
             synth(13, "c", "99 nowhere st", "T1", street="99 nowhere st"), synth(14, "d", "acme shop", "T1"), synth(15, "e", "acme rofing", "T1"),
             *(synth(20 + at, style, f"pools note {style}", "T2") for at, style in enumerate("abcde"))]   # five notes that name no business: T2 is never found
    lines = panel_summary(score(notes, BACKEND))
    assert lines[0].startswith("\nPanel, by top-1: 1 of 2 companies were found by at least one of their 5 notes and 1 by none. "
                               "A company was found by 1.00 of its 5 styles on average. The style that worked most often was a (sloppy legal name, 1 companies)")
    assert "worked least often was e (typos, 0 companies)" in lines[0] and lines[1] == "Companies found by each style: a 1, b 1, c 0, d 0, e 0."
    assert lines[2].startswith('- no style found T2 BEST POOLS INC: a "pools note a"; b "pools note b"')
    assert report(scored(), score(notes, BACKEND), [])[-6].startswith("\nPanel, by top-1")


def test_a_case_is_joined_to_its_extraction_and_to_the_key_by_its_id(tmp_path):
    def write(name, rows):
        with (tmp_path / name).open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return tmp_path / name
    case = {"case_id": "8", "style": "b", "input_text": "best pools jax", "expected_document_number": "T2", "expected_entity_name": "BEST POOLS INC", "same_name_count": "2"}
    cases = write("cases.csv", [case, {**case, "case_id": "9"}])
    key = write("key.csv", [{"case_id": "8", "principal_city": "JACKSONVILLE"}, {"case_id": "9", "principal_city": "TAMPA"}])
    fields = {"case_id": "8", "business_name": "Best Pools", "city": "Jacksonville", "street": "", "is_specific": "True"}
    read = read_synth(cases, write("extracted.csv", [fields, {**fields, "case_id": "9", "is_specific": "False"}]), key)
    assert [(row.case.case_id, row.case.case_group, row.case.is_specific, row.principal_city, row.same_name_count) for row in read] == [
        (8, "b", True, "JACKSONVILLE", 2), (9, "b", False, "TAMPA", 2)]
    with pytest.raises(KeyError):                                  # a case with no extraction is an error, never a case quietly left out
        read_synth(cases, write("extracted.csv", [fields]), key)
