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
from datum.refresh_build import PIPELINE, STORES, build, build_tonight, main, selector_of, stores_failed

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


@pytest.mark.parametrize("first, good, stores, builds, ends_good", [
    ("nightly", {"nightly"}, False, ["nightly"], True),
    ("nightly", {"weekly"}, True, ["nightly", "weekly"], True),           # a new list of stores came on a Tuesday
    ("nightly", set(), True, ["nightly", "weekly"], False),
    ("nightly", {"weekly"}, False, ["nightly"], False),                   # another reason, so nothing more is spent
    ("weekly", set(), True, ["weekly"], False),
])
def test_only_a_failed_test_of_the_stores_is_followed_by_the_weekly_build(first, good, stores, builds, ends_good):
    ran = []
    assert build_tonight(first, lambda selector: ran.append(selector) or selector in good, lambda: stores, lambda line: None) is ends_good
    assert ran == builds


@pytest.mark.parametrize("nodes, answer", [
    *[([(f"test.datum.{table}", "fail")], True) for table in STORES],
    ([("test.datum.company_places", "error")], True),                     # a new column that the older table lacks
    ([("test.datum.company_places", "pass"), ("test.datum.liens", "fail")], False),
    ([("test.datum.company_places", "skipped"), ("model.datum.company_flags", "error")], False),
    ([("test.datum.company_places", "warn")], False),
    ([("test.datum.from_an_older_manifest", "fail")], False),
    (None, False),                                                        # dbt hung, so there are no results
])
def test_the_manifest_says_whether_a_failed_test_reads_the_stores(tmp_path, nodes, answer):
    (tmp_path / "target").mkdir()
    reads = {f"test.datum.{table}": ["model.datum.company_search", f"model.datum.{table}"] for table in STORES} | {"test.datum.liens": ["model.datum.company_flags"]}
    reads["model.datum.company_flags"] = ["model.datum.company_places"]   # a model is no test, whatever it reads
    (tmp_path / "target" / "manifest.json").write_text(json.dumps({"nodes": {name: {"depends_on": {"nodes": tables}} for name, tables in reads.items()}}))
    build("nightly", tmp_path, dbt(1, nodes), lambda line: None)
    assert stores_failed(tmp_path) is answer


def test_without_a_manifest_nothing_is_built_again(tmp_path):
    built(tmp_path, 1, [("test.datum.company_places", "fail")])
    assert not stores_failed(tmp_path)


def test_the_real_program_asks_the_manifest():
    assert build_tonight.__defaults__[:2] == (build, stores_failed)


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
    assert set(tables) == set(STORES)
    for table in tables:
        assert f"value: {table}, indirect_selection: empty}}" in nightly  # or dbt would leave out every test that reads the table too
        assert list(Path(PIPELINE, "models").rglob(f"{table}.sql")), f"no model is called {table}"


def test_the_look_asks_dbt_to_connect_and_keeps_its_answer_out_of_the_log(tmp_path):
    for code, good in ((0, True), (1, False)):
        said, run = [], dbt(code, None, output="account: someorg-someaccount")
        assert refresh_build.dbt_gets_in(tmp_path, run, said.append) is good
        assert run.command == ["dbt", "debug"] and len(said) == 1 and "someaccount" not in said[0]
    assert not refresh_build.dbt_gets_in(tmp_path, dbt(0, None, raises=FileNotFoundError("dbt")), said.append)
