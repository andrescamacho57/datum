"""test_nightly.py: offline tests for src/datum/nightly.py, the one command of the nightly refresh.

The steps are stand-ins here; each has tests of its own. Run from ~/datum:  pytest tests/test_nightly.py
"""

import sys
import time

import pytest

from datum import nightly
from datum.nightly import USAGE, main
from datum.refresh_login import LoginError

ACME = "Numeric value 'ACME ROOFING LLC' is not recognized"
DONE = "Night done: everything is in order."


def night(*words, loaded=True, built=True, raises=None):
    """Run the command with stand-ins. Returns the exit code, the steps in order, and what was said."""
    steps, said = [], []

    def step(name, good):
        steps.append(name)
        if raises:
            raise raises
        return good

    code = main(["nightly", *words], lambda word: step(f"refresh {word}", loaded), lambda: step("dbt debug", built),
                lambda selector: step(f"build {selector}", built), said.append)
    return code, steps, said


def test_looking_loads_and_builds_nothing():
    assert night("look") == (0, ["refresh look", "dbt debug"], [DONE])


def test_a_run_loads_first_and_builds_then():
    assert night("run", "weekly") == (0, ["refresh run", "build weekly"], [DONE])
    assert night("run")[1][1] in ("build nightly", "build weekly")        # the list of the day


def test_a_source_that_failed_does_not_stop_the_build_and_the_last_line_says_so():
    assert night("run", "nightly", loaded=False) == (0, ["refresh run", "build nightly"], ["NIGHT FAILED: the loading"])
    assert night("run", "nightly", loaded=False, built=False)[2] == ["NIGHT FAILED: the loading and the build"]
    assert night("look", built=False)[2] == ["NIGHT FAILED: dbt"]


@pytest.mark.parametrize("error, lines", [(ValueError(ACME), ["the loading: ValueError", "the build: ValueError"]), (LoginError("one is missing"), ["one is missing"] * 2)])
def test_a_crash_ends_with_0_and_never_prints_a_value(error, lines):
    """Another code would set off the alarm of the web app (issue 166)."""
    assert night("run", "nightly", raises=error) == (0, ["refresh run", "build nightly"], [*lines, "NIGHT FAILED: the loading and the build"])


@pytest.mark.parametrize("words", [(), ("look", "weekly"), ("run", "monthly"), ("run", "nightly", "weekly"), ("publish",)])
def test_a_wrong_word_does_nothing(words):
    assert night(*words) == (2, [], [USAGE])


def test_the_loading_gets_the_word_and_its_exit_code_counts():
    for code in (0, 1):
        assert nightly.load("look", (sys.executable, "-c", f"import sys; sys.exit({code} if sys.argv[1] == 'look' else 9)")) is (code == 0)


def test_a_loading_that_hears_no_alarm_is_ended(monkeypatch):
    """Snowflake's driver swallowed an alarm inside the program, so this one ignores every signal that it can."""
    monkeypatch.setattr(nightly, "LONGEST_LOAD", 1)
    deaf = "import signal, time; [signal.signal(s, signal.SIG_IGN) for s in (signal.SIGALRM, signal.SIGTERM, signal.SIGINT)]; time.sleep(30)"
    began, said = time.monotonic(), []
    assert not nightly.load("run", (sys.executable, "-c", deaf), said.append)
    assert said == ["The loading had no end after 1 seconds and was stopped."] and time.monotonic() - began < 10
