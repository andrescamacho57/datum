"""test_fit_name_ranking.py: the parts of evals/fit_name_ranking.py that decide which notes are scored and how.

The fit itself needs numpy and scipy, which the project doesn't install, and a database of test notes, which is never committed.

Run from ~/datum:  pytest
"""

from datum import name_ranking as ranking
from evals.fit_name_ranking import NAMES, PARTS, Choice, file_and_count, part_of, place_of
from test_name_ranking import FakeNameLookup, row


def test_all_notes_of_a_company_are_in_one_part_and_every_part_is_used():
    assert part_of("L20000000001") == part_of("L20000000001")
    assert {part_of(f"L2000000{at:04}") for at in range(100)} == set(range(PARTS))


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
