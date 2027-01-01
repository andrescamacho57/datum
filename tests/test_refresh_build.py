"""test_refresh_build.py: offline tests for src/datum/refresh_build.py and the two lists in pipeline/selectors.yml.

dbt is a stand-in that writes the results file as the real one does. Run from ~/datum:  pytest tests/test_refresh_build.py
"""

import json
import re
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from datum import refresh_build
from datum.refresh_build import PIPELINE, build, build_tonight, main, selector_of

GOOD = [("model.datum.entity_lookup", "success"), ("test.datum.unique_entity_lookup", "pass"), ("test.datum.few_names", "warn")]


def dbt(code, nodes, output="", raises=None):
    """A stand-in for subprocess.run that keeps the command it got."""
    def run(command, cwd, stdout, stderr, timeout):
        run.command, run.stderr, run.timeout = command, stderr, timeout
        stdout.write(output)
        if raises:
            raise raises
        if nodes is not None:
            (cwd / "target" / "run_results.json").write_text(json.dumps({"results": [{"unique_id": name, "status": status} for name, status in nodes]}))
        return SimpleNamespace(returncode=code)
    return run


def built(tmp_path, *args, **settings):
    said = []
    run = dbt(*args, **settings)
    return build("nightly", tmp_path, run, said.append), said, run


def test_a_good_build_is_good_and_a_warning_does_not_change_that(tmp_path):
    good, said, run = built(tmp_path, 0, GOOD)
    assert good and said == ["nightly build: dbt ended with 0. 1 pass, 1 success, 1 warn"]
    assert run.command == ["dbt", "build", "--selector", "nightly"]
    assert run.timeout == 45 * 60


@pytest.mark.parametrize("code, nodes", [
    (1, GOOD),                                                            # dbt says no, whatever the file holds
    (0, [*GOOD, ("test.datum.liens_add_up", "fail")]),
    (0, [*GOOD, ("model.datum.company_flags", "error")]),
    (0, [*GOOD, ("model.datum.company_flags", "skipped")]),
    (0, []),                                                              # a list that selects nothing
    (0, [("test.datum.unique_entity_lookup", "pass")]),                   # tests alone build nothing
    (1, None),                                                            # it stopped before it wrote the file
])
def test_every_other_build_is_not_good(tmp_path, code, nodes):
    assert not built(tmp_path, code, nodes)[0]


def test_the_results_of_an_earlier_build_are_never_taken_for_this_one(tmp_path):
    assert built(tmp_path, 0, GOOD)[0]
    assert not built(tmp_path, 0, None)[0]


@pytest.mark.parametrize("error", [subprocess.TimeoutExpired("dbt", 1), FileNotFoundError("dbt")])
def test_a_dbt_that_hangs_or_is_missing_is_a_failure_and_no_crash(tmp_path, error):
    good, said, _ = built(tmp_path, 0, None, raises=error)
    assert not good and said == [f"nightly build: dbt did not finish ({type(error).__name__})"]


def test_what_dbt_prints_goes_to_a_file_and_only_our_own_names_to_the_log(tmp_path):
    _, said, run = built(tmp_path, 1, [("test.datum.liens_add_up", "fail")], output="Numeric value 'ACME ROOFING LLC' is not recognized")
    assert "  not good: test.datum.liens_add_up" in said and not any("ACME" in line for line in said)
    assert run.stderr == subprocess.STDOUT                                # the errors go to the same file
    assert "ACME" in (tmp_path / "target" / "refresh_build_nightly.log").read_text()


def test_saturday_builds_everything():
    assert [selector_of(date(2027, 1, day)) for day in range(5, 10)] == ["nightly"] * 4 + ["weekly"]      # Tuesday to Saturday


@pytest.mark.parametrize("first, good, builds, ends_good", [
    ("nightly", {"nightly"}, ["nightly"], True),
    ("nightly", {"weekly"}, ["nightly", "weekly"], True),                 # a new list of stores came on a Tuesday
    ("nightly", set(), ["nightly", "weekly"], False),
    ("weekly", set(), ["weekly"], False),
])
def test_a_nightly_build_that_fails_is_followed_by_the_weekly_one(first, good, builds, ends_good):
    ran = []
    assert build_tonight(first, lambda selector: ran.append(selector) or selector in good, lambda line: None) is ends_good
    assert ran == builds


@pytest.mark.parametrize("good, code", [(True, 0), (False, 1)])
def test_the_exit_code_says_whether_the_build_is_good(monkeypatch, good, code):
    monkeypatch.setattr(refresh_build, "build_tonight", lambda selector: good)
    assert main(["refresh_build"]) == main(["refresh_build", "weekly"]) == code


def test_a_wrong_word_runs_nothing():
    assert main(["refresh_build", "everything"]) == 2


def test_the_nightly_list_leaves_out_the_four_tables_of_the_stores_and_none_of_their_tests():
    """Read as text, because the project has no YAML reader. `dbt ls --selector nightly` shows the list itself, offline."""
    text = "\n".join(line.split("#")[0] for line in (PIPELINE / "selectors.yml").read_text().splitlines())
    weekly, nightly = text.split("- name: weekly")[1].split("- name: nightly")
    assert re.findall(r"value: ([^\s,}]+)", weekly) == ['"*"', "unit_test"]
    everything, unit_tests, *tables = re.findall(r"value: ([^\s,}]+)", nightly)
    assert (everything, unit_tests) == ('"*"', "unit_test")
    assert set(tables) == {"int_food_permit_links", "int_tax_account_links", "int_tax_account_shop_links", "company_places"}
    for table in tables:
        assert f"value: {table}, indirect_selection: empty}}" in nightly  # or dbt would leave out every test that reads the table too
        assert list(Path(PIPELINE, "models").rglob(f"{table}.sql")), f"no model is called {table}"
