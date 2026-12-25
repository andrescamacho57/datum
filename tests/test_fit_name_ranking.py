"""test_fit_name_ranking.py: the parts of evals/fit_name_ranking.py that decide which notes are scored and how.

The fit needs numpy and scipy, which the project does not install, so its test is skipped without them. The test notes are never committed.

Run from ~/datum:  pytest
"""

from types import SimpleNamespace

import pytest

from datum import name_ranking as ranking
from evals.fit_name_ranking import NAMES, PARTS, Choice, file_and_count, fit, parts_of, place_of
from test_name_ranking import FakeNameLookup, row


def test_notes_that_share_a_company_or_a_chain_are_in_one_part_and_every_part_is_used():
    chain = [{"document_number": "L1 L2", "chain": "QUILL"}, {"document_number": "L3", "chain": "QUILL"}, {"document_number": "L2"}, {"document_number": "L3 L4", "chain": "FERN"}, {"document_number": "L4"}]
    alone = [{"document_number": f"L2000000{at:04}"} for at in range(100)]
    parts = parts_of(chain + alone)
    assert len(set(parts[:len(chain)])) == 1                               # L3 is in both chains, so no note of either may stand apart
    assert set(parts[len(chain):]) == set(range(PARTS)) and parts == parts_of(chain + alone)


def test_a_note_with_several_right_companies_and_no_chain_is_refused():
    with pytest.raises(ValueError, match="needs its chain"):
        parts_of([{"document_number": "L1 L2", "chain2": "QUILL"}])


def test_a_number_behind_a_file_is_how_much_its_notes_count():
    assert file_and_count("near.csv:0.5") == ("near.csv", .5)
    assert file_and_count("near.csv") == ("near.csv", 1.0)


def test_a_note_is_scored_with_the_weights_it_is_given_and_a_company_that_was_not_found_has_no_place():
    lookup = FakeNameLookup([row("T1", "QUILL & FERN LLC"), row("T2", "QUILL FARM LLC")])
    found = ranking.weigh(lookup, ranking.read_fields(lookup, "Quil Fern", "", "32259"))
    assert place_of(Choice(frozenset({"T1"}), found), ranking.weights()) == 1
    assert place_of(Choice(frozenset({"T1"}), found), [-weight for weight in ranking.weights()]) == 2      # turned around, the wrong one leads
    assert place_of(Choice(frozenset({"T9"}), found), ranking.weights()) == 0
    assert place_of(Choice(frozenset({"T9", "T2"}), found), ranking.weights()) == 2          # a chain has more than one right company
    assert len(NAMES) == len(found[0].values)


def two_notes():
    """One name in two places, and a note for each."""
    companies = [row("T1", "QUILL & FERN LLC"), row("T2", "QUILL FERN LLC", "33101", "MIAMI"), row("T3", "BROOK SERVICES LLC")]
    lookup, before = FakeNameLookup(companies), ["T3", "T2", "T1"]
    return [Choice(frozenset({right}), ranking.weigh(lookup, ranking.read_fields(lookup, "Quill Fern", "", zip_code), companies, before)) for right, zip_code in (("T1", "32259"), ("T2", "33101"))]


def test_a_fit_that_did_not_finish_is_an_error(monkeypatch):
    optimize = pytest.importorskip("scipy.optimize")
    monkeypatch.setattr(optimize, "minimize", lambda *_, **__: SimpleNamespace(success=False, message="too many steps"))
    with pytest.raises(RuntimeError, match="did not finish: too many steps"):
        fit(two_notes())


def test_the_fit_finds_weights_that_put_the_right_company_first():
    for needed in ("numpy", "scipy"):
        pytest.importorskip(needed)
    choices = two_notes()
    assert all(len(one.found) == 3 for one in choices)                     # with one name found there is nothing to choose, and the fit would not start
    weights = fit(choices)
    assert [place_of(one, weights) for one in choices] == [1, 1] and weights[NAMES.index("todayrr")] >= 0
