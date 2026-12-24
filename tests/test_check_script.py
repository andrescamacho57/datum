"""scripts/check.sh runs every check that GitHub runs, and it fails when one of them fails."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "check.sh").read_text()
CHECKS = re.findall(r'^  "(.+)"$', SCRIPT, re.MULTILINE)


def test_it_runs_every_check_github_runs():
    steps = (ROOT / ".github" / "workflows" / "ci.yml").read_text().split("\n# Syntax:")[0]
    commands = [line.split("   #")[0].strip() for line in re.findall(r"^        run: (.+)$", steps, re.MULTILINE)]
    assert CHECKS == [command for command in commands if not command.startswith(("pip install", "curl"))]


@pytest.mark.parametrize("broken", [None, "ruff", "pytest", "bash"])
def test_it_fails_when_any_check_fails(tmp_path, broken):
    # The script runs in an empty folder, with stand-ins for the programs it calls, so the real suite does not start again.
    (tmp_path / "scripts").mkdir()
    (tmp_path / "bin").mkdir()
    shutil.copy(ROOT / "scripts" / "check.sh", tmp_path / "scripts")
    for name in ("ruff", "pytest", "bash", "dbt"):
        program = tmp_path / "bin" / name
        program.write_text(f"#!/bin/sh\necho said-by-{name}\nexit {1 if name == broken else 0}\n")
        program.chmod(0o755)
    done = subprocess.run([shutil.which("bash"), str(tmp_path / "scripts" / "check.sh")], capture_output=True, text=True,
                          env={"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp_path)})
    assert done.returncode == (0 if broken is None else 1)
    assert ("FAIL" in done.stdout) == (broken is not None)
    assert done.stdout.count("said-by-") == 4
