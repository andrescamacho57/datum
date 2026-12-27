"""test_load_railway.py: offline tests for scripts/load_railway.sh, which loads the exported marts into Railway's Postgres.

No database and no network: the loader's Python is a stand-in written into a temporary folder,
which records what it was handed. The addresses used are made up and hold made-up passwords.

Run from ~/datum:  pytest
"""

import subprocess                           # runs the script the way a terminal does
import sys                                  # the Python running the tests, which has psycopg
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "load_railway.sh"
TARGET = "postgresql://postgres:not-a-real-password@example.invalid:5432/railway"   # made up: nothing answers at .invalid


@pytest.fixture
def stand_ins(tmp_path):
    """A python that records its arguments and DATUM_PG_DSN, and a folder of exported files."""
    record = tmp_path / "record.txt"
    stub = tmp_path / "python"
    stub.write_text(f'#!/usr/bin/env bash\necho "python $(printf \'%s \' "$@" | tr \'\\n\' \' \') DSN=${{DATUM_PG_DSN:-}} SSL=${{PGSSLMODE:-}} CB=${{PGCHANNELBINDING:-}}" >> "{record}"\n'
                    'case "$1" in -c) exit "${FAIL_EXTENSION:-0}" ;; *) exit "${FAIL_LOADER:-0}" ;; esac\n')
    stub.chmod(0o755)
    export = tmp_path / "export" / "company_search"
    export.mkdir(parents=True)
    (export / "part_0.csv.gz").write_bytes(b"")
    env = {"PATH": "/usr/bin:/bin", "DATUM_LOAD_PYTHON": str(stub), "DATUM_LOAD_EXPORT_DIR": str(tmp_path / "export")}
    return env, record


def run(env, *args, typed=None):
    return subprocess.run(["bash", str(SCRIPT), *args], env=env, input=typed, capture_output=True, text=True, timeout=30)


def calls_of(record):
    return record.read_text().splitlines()


@pytest.mark.parametrize("args, typed", [(("-",), TARGET + "\n"), ((TARGET,), None)])
def test_it_turns_on_pg_trgm_then_runs_the_loader_with_the_address_only_in_the_environment(stand_ins, args, typed):
    env, record = stand_ins
    done = run(env, *args, typed=typed)
    assert done.returncode == 0, done.stderr
    calls = calls_of(record)
    assert len(calls) == 2
    assert calls[0].startswith("python -c ")                              # the extension first, through psycopg
    assert calls[1].startswith("python ") and " " + str(SCRIPT.parent.parent / "src/datum/load_postgres.py") + " " in calls[1]
    for call in calls:                                                    # never an argument: only the environment holds it
        arguments, rest = call.split(" DSN=")
        assert "not-a-real-password" not in arguments
        assert rest == TARGET + " SSL=require CB=require"                 # encrypted, and the login bound to that connection
    assert "not-a-real-password" not in done.stdout + done.stderr         # the address is never printed


def test_an_address_that_allows_no_encryption_loads_nothing_and_a_strong_one_is_kept(stand_ins):
    env, record = stand_ins
    for weak in ("sslmode=disable", "sslmode=allow", "sslmode=prefer", "SSLMODE=disable", "channel_binding=disable",
                 "channel_binding=prefer", "sslmode=%64isable", "%73slmode=disable", "connect_timeout=5&sslmode=disable"):
        done = run(env, "-", typed=f"{TARGET}?{weak}\n")                 # each could allow an unencrypted or relayed connection
        assert done.returncode == 2 and "could allow an unencrypted or relayed connection" in done.stderr and not record.exists()
    assert run(env, "-", typed=TARGET + "?sslmode=verify-full\n").returncode == 0
    assert calls_of(record)[0].endswith("DSN=" + TARGET + "?sslmode=verify-full SSL=require CB=require")


@pytest.mark.parametrize("args, typed", [((), None), ((TARGET, "extra"), None), (("dbname=datum_dev",), None),
                                         ((TARGET, "--only-licenses"), None), (("--only-name-lookup",), None), (("https://example.invalid",), None), (("",), None), (("-",), "dbname=datum_dev\n"), (("-",), "")])
def test_anything_but_one_postgres_address_loads_nothing(stand_ins, args, typed):
    env, record = stand_ins
    done = run(env, *args, typed=typed)
    assert done.returncode == 2 and not record.exists()
    for value in (*args, (typed or "").strip()):
        assert value in ("", "-") or value not in done.stderr             # a wrong value is not repeated either


@pytest.mark.parametrize("malformed", ["postgresql://u:secretpw1@[::1/db", "postgresql://u:secret%ZZpw2@localhost/db"])
def test_a_malformed_address_is_never_repeated_by_the_real_driver(stand_ins, malformed):
    # The real psycopg parses the address and fails before any connection; its own message would repeat the password.
    env, _ = stand_ins
    done = run({**env, "DATUM_LOAD_PYTHON": sys.executable}, "-", typed=malformed + "\n")
    assert done.returncode == 1 and "pg_trgm could not be turned on" in done.stderr
    assert "secret" not in done.stdout + done.stderr


def test_a_failed_extension_stops_before_the_loader_and_a_failed_load_says_so(stand_ins):
    env, record = stand_ins
    done = run({**env, "FAIL_EXTENSION": "1"}, "-", typed=TARGET)
    assert done.returncode == 1 and "The name search cannot work without pg_trgm" in done.stderr
    assert len(calls_of(record)) == 1                                     # the loader never ran
    record.unlink()
    done = run({**env, "FAIL_LOADER": "1"}, "-", typed=TARGET)
    assert done.returncode == 1 and "The loader stopped." in done.stderr


def test_no_exported_files_loads_nothing(stand_ins, tmp_path):
    env, record = stand_ins
    done = run({**env, "DATUM_LOAD_EXPORT_DIR": str(tmp_path / "nowhere")}, "-", typed=TARGET)
    assert done.returncode == 1 and "No exported files" in done.stderr and not record.exists()


def test_the_lookup_tables_alone_need_no_exported_files(stand_ins, tmp_path):
    env, record = stand_ins
    done = run({**env, "DATUM_LOAD_EXPORT_DIR": str(tmp_path / "nowhere")}, "-", "--only-name-lookup", typed=TARGET + "\n")
    assert done.returncode == 0 and "should be the same" in done.stdout
    assert " --only-name-lookup  DSN=" in calls_of(record)[1] and "--only-name-lookup" not in calls_of(record)[0]


def test_the_stores_alone_need_their_exported_files_and_a_failure_does_not_promise_that_nothing_changed(stand_ins, tmp_path):
    env, record = stand_ins
    missing = run({**env, "DATUM_LOAD_EXPORT_DIR": str(tmp_path / "nowhere")}, "-", "--only-places", typed=TARGET + "\n")
    assert missing.returncode == 1 and "31_export_places.sql" in missing.stderr and not record.exists()
    done = run(env, "-", "--only-places", typed=TARGET + "\n")
    assert done.returncode == 0 and "'Snowflake exported' count" in done.stdout and "lookup tables" in done.stdout
    assert " --only-places  DSN=" in calls_of(record)[1] and "--only-places" not in calls_of(record)[0]
    # The loader swaps the stores in before it builds the lookup tables, so a stop can leave them live.
    stopped = run({**env, "FAIL_LOADER": "1"}, "-", "--only-places", typed=TARGET + "\n")
    assert stopped.returncode == 1 and "Unless it says that company_places is loaded and live" in stopped.stderr
