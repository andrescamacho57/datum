"""A test that never ends must not run forever: pytest.ini gives every test a time limit."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_a_test_that_never_ends_is_stopped_and_shows_where_it_hangs(tmp_path):
    # The settings are the repo's own. Only the five minutes are cut to one second, so that this test is quick.
    stuck = tmp_path / "test_loop.py"
    stuck.write_text("def test_never_ends():\n    while True:\n        pass\n")
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c", str(ROOT / "pytest.ini"), "-o", "faulthandler_timeout=1", str(stuck)],
                         capture_output=True, text=True, timeout=60)
    assert run.returncode != 0
    assert "Timeout" in run.stderr and "test_never_ends" in run.stderr


def test_the_limit_is_set_and_no_longer_than_ten_minutes(pytestconfig):
    # GitHub's own limit for the whole run is ten minutes (.github/workflows/ci.yml).
    assert 0 < float(pytestconfig.getini("faulthandler_timeout")) <= 600
    assert pytestconfig.getini("faulthandler_exit_on_timeout") is True
