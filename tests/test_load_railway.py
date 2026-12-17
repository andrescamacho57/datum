"""test_load_railway.py: offline tests for scripts/load_railway.sh, which loads the exported marts into Railway's Postgres.

No database and no network: psql and the loader's Python are stand-ins written into a temporary
folder, which record what they were handed. The address used is made up and holds a made-up password.

Run from ~/datum:  pytest
"""

import subprocess                           # runs the script the way a terminal does
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "load_railway.sh"
TARGET = "postgresql://postgres:not-a-real-password@example.invalid:5432/railway"   # made up: nothing answers at .invalid


@pytest.fixture
def stand_ins(tmp_path):
    """A psql and a python that record their arguments and DATUM_PG_DSN, and a folder of exported files."""
    record = tmp_path / "record.txt"
    for name in ("psql", "python"):
        stub = tmp_path / name
        stub.write_text(f'#!/usr/bin/env bash\necho "{name} $* DSN=${{DATUM_PG_DSN:-}}" >> "{record}"\nexit "${{FAIL_{name.upper()}:-0}}"\n')
        stub.chmod(0o755)
    export = tmp_path / "export" / "company_search"
    export.mkdir(parents=True)
    (export / "part_0.csv.gz").write_bytes(b"")
    env = {"PATH": "/usr/bin:/bin", "DATUM_LOAD_PSQL": str(tmp_path / "psql"), "DATUM_LOAD_PYTHON": str(tmp_path / "python"),
           "DATUM_LOAD_EXPORT_DIR": str(tmp_path / "export")}
    return env, record


def run(env, *args):
    return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=30)


def test_it_turns_on_pg_trgm_then_runs_the_loader_against_the_address_given_and_never_prints_it(stand_ins):
    env, record = stand_ins
    done = run(env, TARGET)
    assert done.returncode == 0, done.stderr
    calls = record.read_text().splitlines()
    assert calls[0] == f"psql {TARGET} -v ON_ERROR_STOP=1 -q -c CREATE EXTENSION IF NOT EXISTS pg_trgm; DSN="   # the extension first
    assert calls[1].startswith("python ") and calls[1].endswith("src/datum/load_postgres.py DSN=" + TARGET)   # the loader, pointed at the target
    assert len(calls) == 2
    assert "not-a-real-password" not in done.stdout + done.stderr         # the address is never printed


@pytest.mark.parametrize("args", [(), (TARGET, "extra"), ("dbname=datum_dev",), ("https://example.invalid",), ("",)])
def test_anything_but_one_postgres_address_loads_nothing(stand_ins, args):
    env, record = stand_ins
    done = run(env, *args)
    assert done.returncode == 2 and not record.exists()
    for arg in args:
        assert not arg or arg not in done.stderr                          # a wrong value is not repeated either


def test_a_failed_extension_stops_before_the_loader_and_a_failed_load_says_so(stand_ins):
    env, record = stand_ins
    done = run({**env, "FAIL_PSQL": "1"}, TARGET)
    assert done.returncode == 1 and "pg_trgm could not be turned on" in done.stderr
    assert [line.split()[0] for line in record.read_text().splitlines()] == ["psql"]   # the loader never ran
    record.unlink()
    done = run({**env, "FAIL_PYTHON": "1"}, TARGET)
    assert done.returncode == 1 and "The loader stopped." in done.stderr


def test_no_exported_files_loads_nothing(stand_ins, tmp_path):
    env, record = stand_ins
    done = run({**env, "DATUM_LOAD_EXPORT_DIR": str(tmp_path / "nowhere")}, TARGET)
    assert done.returncode == 1 and "No exported files" in done.stderr and not record.exists()
