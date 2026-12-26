"""test_extract_eval.py: offline tests for evals/extract_eval.py, which scores the extraction step with plain code (leg G2).

What is under test is the ACCOUNT of where each typed word went, and the counting built on it. Every note, name
and company here is invented. No model is called, no database is opened and nothing is billed.

Run from ~/datum:  pytest
"""

import csv                                  # writes the three small files read_readings() joins
import importlib                            # imports src/datum/extract.py by name, inside the one test that reads its prompt
import sys                                  # the table of imported modules

import pytest                               # the test runner; parametrize runs one test over many cases

from datum.search import search_kind
from evals.extract_eval import (
    NAME_MISSING, PATTERNS, STREET_IN_NAME, WORD_DROPPED, WORD_NOT_TYPED, Reading, documented_expansions, edit_distance, find_patterns, main,
    measures, pattern_lines, read_readings, report, respelled, shortened, table,
)

DOCUMENTED = {"GRP": ("GROUP",), "AC": ("AIR", "CONDITIONING"), "JAX": ("JACKSONVILLE",)}


def patterns(note, name="", city="", street="", specific=True, address_note=False, expected="INVENTED ROOFING LLC", trade_name="",
             principal_city="OCALA"):
    """The failure patterns of one invented extraction."""
    fields = {"business_name": name, "city": city, "street": street, "is_specific": specific}
    return find_patterns(note, fields, address_note, expected, trade_name, principal_city, DOCUMENTED)


def test_the_real_prompt_documents_exactly_the_expansions_it_lists(monkeypatch):
    # Fails when the prompt gains or loses an `abbreviation -> Expansion` pair without this table being looked at, and when
    # the pattern stops reading the prompt's own wording, which would make every expansion count as a word not typed.
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)   # importing the module must not read the local secrets file
    monkeypatch.delitem(sys.modules, "datum.extract", raising=False)           # so the import below really runs with the loader swapped
    prompt = importlib.import_module("datum.extract").SYSTEM_PROMPT
    sys.modules.pop("datum.extract", None)                                     # the next test that wants the module imports it afresh
    assert documented_expansions(prompt) == {
        "AC": ("AIR", "CONDITIONING"), "MGMT": ("MANAGEMENT",), "GRP": ("GROUP",), "BROS": ("BROTHERS",), "JAX": ("JACKSONVILLE",),
        # The towns of prompt v7. The pattern keeps the last word of a short form of two words (st pete -> St Petersburg).
        "BOCA": ("BOCA", "RATON"), "PETE": ("ST", "PETERSBURG"), "BCH": ("COCOA", "BEACH"), "PALM": ("WEST", "PALM", "BEACH"),
        "LAUDERDALE": ("FORT", "LAUDERDALE"), "CHARLOTTE": ("PORT", "CHARLOTTE")}


def test_a_towns_full_name_is_no_word_nobody_typed():
    # The typed word is still there in "boca" -> Boca Raton, and the company may be registered in another city.
    documented = {**DOCUMENTED, "BOCA": ("BOCA", "RATON")}
    fields = {"business_name": "Invented Roofing", "city": "Boca Raton", "street": "", "is_specific": True}
    assert find_patterns("invented roofing boca", fields, False, "INVENTED ROOFING LLC", "", "OCALA", documented) == ()
    assert find_patterns("invented roofing boca", fields, False, "INVENTED ROOFING LLC", "", "OCALA", DOCUMENTED) == ("city_not_typed",)


def test_an_example_in_quotes_is_not_read_as_an_expansion():
    assert documented_expansions('expand grp -> Group. Keep plain words ("best little bakery" -> Best Little Bakery), and "harbor 9" -> Harbor 9.') \
        == {"GRP": ("GROUP",)}


@pytest.mark.parametrize("left, right, slips", [("roofing", "roofing", 0), ("roofnig", "roofing", 1), ("plumbng", "plumbing", 1),
                                                ("tilse", "tiles", 1), ("zentriq", "centric", 2), ("pool", "roofing", 5)])
def test_the_edit_distance_counts_a_swap_of_two_neighbors_as_one_slip(left, right, slips):
    assert edit_distance(left, right) == slips
    assert edit_distance(right, left) == slips


def test_a_short_word_is_never_a_respelling_and_a_short_form_keeps_its_first_letter_and_its_order():
    assert respelled("roofnig", "roofing") and not respelled("ar", "air") and not respelled("pool", "roofing")
    assert not respelled("fxi", "fix") and respelled("tlie", "tile")          # three letters are too few to call a respelling, and four are enough
    assert shortened("svcs", "services") and shortened("pete", "petersburg") and shortened("ar", "air")
    assert not shortened("svcs", "devices") and not shortened("vs", "services") and not shortened("services", "services") and not shortened("scvs", "services")


def test_a_clean_extraction_shows_no_pattern():
    assert patterns("invented roofing ocala", name="Invented Roofing", city="Ocala") == ()
    assert patterns("12 quartz pkwy", street="12 quartz pkwy", specific=False, address_note=True) == ()
    assert patterns("the invented and roofing", name="Invented Roofing") == ()          # THE and AND may be left out: the search does not test them


def test_a_documented_expansion_is_no_failure_and_an_undocumented_one_is():
    assert patterns("invented roofing grp", name="Invented Roofing Group") == ()
    assert patterns("invented ac jax", name="Invented Air Conditioning", city="Jacksonville", principal_city="JACKSONVILLE") == ()
    assert patterns("invented roofing svcs", name="Invented Roofing Services") == ("expanded_to_other",)
    assert patterns("invented roofing svcs", name="Invented Roofing Services", expected="INVENTED ROOFING SERVICES LLC") == ("expanded_to_registered",)
    assert patterns("invented roofing jax", name="Invented Roofing", city="Jacksonville") == ()       # documented, also when it is not the company's city
    assert patterns("invented ac", name="Invented Air") == ("invented_word", "word_dropped")             # half an expansion is not the documented one


def test_a_respelling_is_told_by_whether_the_company_holds_the_new_word():
    assert patterns("invented roofng", name="Invented Roofing") == ("respelled_to_registered",)
    assert patterns("zentriq roofing", name="Centric Roofing", expected="ZENTRIQ ROOFING LLC") == ("respelled_to_other",)
    assert patterns("quartz tile", name="Quartz Tile Works", expected="QUARTZ TILE LLC", trade_name="QUARTZ TILE WORKS") == ("invented_word",)


def test_a_split_and_a_join_are_found_also_with_a_slip_inside():
    assert patterns("quartzline homes", name="Quartz Line Homes", expected="QUARTZLINE HOMES LLC") == ("split_or_joined",)
    assert patterns("quartzlnie homes", name="Quartz Line Homes", expected="QUARTZLINE HOMES LLC") == ("split_or_joined",)
    assert patterns("quartz line homes", name="Quartzline Homes", expected="QUARTZ LINE HOMES LLC") == ("split_or_joined",)


def test_a_name_that_is_missing_is_told_apart_from_one_marked_not_specific():
    assert patterns("invented roofing", name="", specific=False) == ("no_name", "word_dropped")
    assert patterns("invented roofing", name="<UNKNOWN>", specific=False) == ("no_name", "word_dropped")
    assert patterns("invented roofing", name="Invented Roofing", specific=False) == ("not_specific",)
    assert patterns("invented roofing", name="Invented", street="roofing") == ("street_for_a_name",)
    assert patterns("invented roofing", name="<UNKNOWN>", specific=True) == ("no_name", "word_dropped")   # a placeholder is no name, whatever the step says of the note
    assert search_kind("<UNKNOWN>", "", True) == "name"          # the app itself would search it, so here the eval differs from the app on purpose


def test_an_address_note_with_a_name_or_without_a_usable_street():
    assert patterns("12 quartz pkwy", name="Quartz", street="12 quartz pkwy", address_note=True) == ("street_in_name",)
    assert patterns("12 quartz pkwy", street="quartz pkwy", specific=False, address_note=True) == ("address_not_usable", "number_or_letter_dropped")
    assert patterns("12 qaurtz pkwy", street="12 quartz pkwy", specific=False, address_note=True) == ("street_respelled",)
    assert patterns("12 quartz pkwy", name="<UNKNOWN>", street="12 quartz pkwy", specific=False, address_note=True) == ()   # a placeholder is no name
    # The two patterns about a city in the wrong field are for notes that name a business. An address note shows neither.
    assert patterns("12 quartz pkwy ocala", name="Ocala", street="12 quartz pkwy", specific=False, address_note=True) == ("street_in_name",)
    assert patterns("12 roofing pkwy", city="Roofing", street="12 roofing pkwy", specific=False, address_note=True) == ()


def test_a_dropped_word_is_a_city_a_number_or_another_word():
    assert patterns("invented roofing ocala", name="Invented Roofing") == ("city_dropped",)
    assert patterns("invented roofing palm bay", name="Invented Roofing", city="Bay", principal_city="PALM BAY") == ("city_dropped",)   # one word of two is enough
    assert patterns("invented roofing 9", name="Invented Roofing") == ("number_or_letter_dropped",)
    assert patterns("j invented roofing", name="Invented Roofing") == ("number_or_letter_dropped",)
    assert patterns("invented roofing quartz plaza", name="Invented Roofing") == ("word_dropped",)
    assert patterns("invented roofing st pete", name="Invented Roofing", city="St. Petersburg", principal_city="ST PETERSBURG") == ()   # PETE reached the city


def test_a_city_in_the_wrong_field():
    assert patterns("invented roofing ocala", name="Invented Roofing Ocala") == ("city_left_in_name",)
    assert patterns("ocala roofing", name="Ocala Roofing", expected="OCALA ROOFING LLC") == ()               # the city is part of the company's name
    assert patterns("ocala roofing", name="Roofing", city="Ocala", expected="OCALA ROOFING LLC") == ()      # returned as the city, and it IS the principal city
    assert patterns("quartz harbor 1", name="", city="Quartz Harbor", specific=False, expected="QUARTZ HARBOR 1 LLC") \
        == ("no_name", "name_word_as_city", "number_or_letter_dropped")
    assert patterns("invented roofing bev", name="Invented Roofing", city="Beverly Hills") == ("city_not_typed",)
    assert patterns("invented roofing boca", name="Invented Roofing", city="Boca Raton", principal_city="BOCA RATON") == ()   # completed to the company's own city


def test_every_pattern_has_a_meaning_and_belongs_to_the_measure_that_counts_it():
    assert set(NAME_MISSING + WORD_NOT_TYPED + WORD_DROPPED + STREET_IN_NAME) <= set(PATTERNS)
    assert not set(NAME_MISSING) & set(WORD_NOT_TYPED) and not set(WORD_NOT_TYPED) & set(WORD_DROPPED)


def reading(case_id, style, found, note="invented roofing"):
    return Reading(case_id, style, note, "Invented Roofing", "", "", True, "INVENTED ROOFING LLC", found)


READINGS = [reading("1", "a", ()), reading("2", "a", ("no_name", "word_dropped")), reading("3", "a", ("not_specific",)),
            reading("4", "e", ("respelled_to_registered", "city_dropped")), reading("5", "e", ("invented_word",)),
            reading("6", "c", ("street_in_name",), note="12 quartz pkwy"), reading("7", "c", ("address_not_usable",), note="14 quartz pkwy")]


def test_the_measures_use_the_notes_that_can_show_each_failure_as_their_total():
    assert measures(READINGS) == {"notes": 7, "named": 5, "addresses": 2, "name_missing": 2, "name_empty": 1, "word_not_typed": 2,
                                  "word_dropped": 2, "city_dropped": 1, "street_in_name": 1}
    assert measures([reading("8", "c", ("invented_word",), note="16 quartz pkwy")])["word_not_typed"] == 1     # an address note counts toward this measure too
    assert measures([]) == {"notes": 0, "named": 0, "addresses": 0, "name_missing": 0, "name_empty": 0, "word_not_typed": 0,
                            "word_dropped": 0, "city_dropped": 0, "street_in_name": 0}


def test_the_table_has_a_line_per_style_and_one_for_all_with_shares_of_the_right_total():
    lines = table(READINGS, "Seven invented notes")
    assert lines[3] == "| a sloppy legal name | 3 | 2 (66.7%) | 1 | 0 (0.0%) | 1 (33.3%) | 0 | n/a |"
    assert lines[4] == "| c address only | 2 | n/a | 0 | 0 (0.0%) | 0 (0.0%) | 0 | 1 (50.0%) |"
    assert lines[-1] == "| ALL | 7 | 2 (40.0%) | 1 | 2 (28.6%) | 2 (28.6%) | 1 | 1 (50.0%) |"


def test_the_patterns_are_listed_most_common_first_with_at_most_the_examples_asked_for():
    many = READINGS + [reading("8", "a", ("no_name",), note="quartz tile"), reading("9", "a", ("no_name",), note="harbor nine")]
    lines = pattern_lines(many, most=2, examples=2)
    assert lines[0] == "\nThe 2 most common failure patterns among 9 notes (8 notes show at least one):"
    assert lines[1] == f"- 3: {PATTERNS['no_name']} (`no_name`)"
    assert [line.split("`")[1] for line in lines[2:4]] == ["invented roofing", "quartz tile"]              # in case order, and only two of the three
    assert lines[4].startswith("- 1: ") and len(lines) == 6


def test_no_note_is_printed_when_no_example_is_asked_for():
    lines = report(READINGS, "Seven invented notes", examples=0)
    assert not any("quartz" in line or "invented roofing" in line for line in lines)


def write(path, columns, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def files(tmp_path):
    """Three invented notes as the three files hold them: the cases, the saved extraction and the answer key."""
    cases, extracted, companies = tmp_path / "cases.csv", tmp_path / "extracted.csv", tmp_path / "companies.csv"
    write(cases, ("case_id", "style", "input_text", "expected_document_number", "expected_entity_name", "same_name_count"), [
        {"case_id": "1", "style": "a", "input_text": "invented roofing grp", "expected_document_number": "T1", "expected_entity_name": "INVENTED ROOFING GROUP LLC", "same_name_count": 0},
        {"case_id": "2", "style": "d", "input_text": "quartz tile svcs", "expected_document_number": "T2", "expected_entity_name": "ZED HOLDINGS LLC", "same_name_count": 0},
        {"case_id": "3", "style": "c", "input_text": "12 quartz pkwy", "expected_document_number": "T3", "expected_entity_name": "HARBOR NINE LLC", "same_name_count": 0}])
    write(extracted, ("case_id", "input_text", "business_name", "city", "street", "is_specific", "model"), [
        {"case_id": "1", "input_text": "invented roofing grp", "business_name": "Invented Roofing Group", "city": "", "street": "", "is_specific": "True", "model": "m"},
        {"case_id": "2", "input_text": "quartz tile svcs", "business_name": "Quartz Tile Services", "city": "", "street": "", "is_specific": "False", "model": "m"},
        {"case_id": "3", "input_text": "12 quartz pkwy", "business_name": "", "city": "", "street": "12 quartz pkwy", "is_specific": "False", "model": "m"}])
    write(companies, ("case_id", "trade_name", "principal_city"), [
        {"case_id": "1", "trade_name": "", "principal_city": "OCALA"}, {"case_id": "2", "trade_name": "QUARTZ TILE SERVICES", "principal_city": "OCALA"},
        {"case_id": "3", "trade_name": "", "principal_city": "OCALA"}])
    return cases, extracted, companies


def test_the_files_are_joined_by_case_id_and_the_trade_name_comes_from_the_key(files):
    cases, extracted, companies = files
    readings = read_readings(cases, extracted, companies, DOCUMENTED)
    assert [(r.case_id, r.style, r.is_specific, r.patterns) for r in readings] == [
        ("1", "a", True, ()), ("2", "d", False, ("not_specific", "expanded_to_registered")), ("3", "c", False, ())]


def test_a_case_with_no_saved_extraction_is_an_error_and_not_a_skip(files):
    cases, extracted, companies = files
    write(extracted, ("case_id", "input_text", "business_name", "city", "street", "is_specific", "model"), [])
    with pytest.raises(KeyError):
        read_readings(cases, extracted, companies, DOCUMENTED)


def test_the_command_scores_one_file_with_the_expansions_of_the_prompt_it_is_given(files, tmp_path, capsys):
    cases, extracted, companies = files
    prompt, saved = tmp_path / "prompt.txt", tmp_path / "saved.md"
    prompt.write_text("Expand svcs -> Services and nothing else.")
    assert main(["--cases", str(cases), "--extracted", str(extracted), "--companies", str(companies), "--prompt-file", str(prompt),
                 "--examples", "1", "--save", str(saved)]) == 0
    printed = capsys.readouterr().out
    assert "The prompt documents these expansions: SVCS -> SERVICES." in printed
    assert "| ALL | 3 | 1 (50.0%) | 0 | 1 (33.3%) | 0 (0.0%) | 0 | 0 (0.0%) |" in printed    # GRP is not documented by this prompt, and SVCS is
    assert "`invented roofing grp` came back as name \"Invented Roofing Group\"" in printed
    assert saved.read_text() in printed


def test_the_command_refuses_a_file_of_notes_without_its_extraction(files):
    with pytest.raises(SystemExit):
        main(["--cases", str(files[0])])
