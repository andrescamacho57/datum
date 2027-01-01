"""test_refresh.py: offline tests for src/datum/refresh.py (the nightly refresh, decision d39).

The files are the fixtures of the three sources. The file server and Snowflake are stand-ins: the
first hands out files from a table of folders, and the second keeps stages and tables in memory and
knows the statements that the refresh sends. A statement it doesn't know fails the test.

Run from ~/datum:  pytest tests/test_refresh.py
"""

import csv
import gzip
import hashlib
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from datum.refresh import MANIFEST_TABLE, SOURCES, Warehouse, refresh

FIXTURES = Path(__file__).parent / "fixtures"
FLR, FIC, COR = FIXTURES / "sunbiz_flr", FIXTURES / "sunbiz_fic", FIXTURES / "sunbiz_cor"
EVERYTHING = {
    "doc/cor": {"20261009c.txt": (COR / "20261009c.txt").read_bytes()},
    "doc/flr/filings": {"20261104flrf.txt": (FLR / "20261104flrf.txt").read_bytes()},
    "doc/flr/debtors": {"20261104flrd.txt": (FLR / "20261104flrd.txt").read_bytes()},
    "doc/flr/events": {"20261104flre.txt": (FLR / "20261104flre.txt").read_bytes()},
    "doc/flr/secured": {"20261104flrs.txt": b""},                                         # the state sends an empty file on some days
    "doc/fic": {"20261104f.txt": (FIC / "20261104f.txt").read_bytes()},
    "doc/fic/Events": {"20261104fe.txt": (FIC / "20261104fe.txt").read_bytes()},
}


class FileServer:
    """The connection and its SFTP session. hang_ups is how many connections are refused first."""

    def __init__(self, folders=EVERYTHING, hang_ups=0):
        self.folders = {folder: dict(files) for folder, files in folders.items()}
        self.hang_ups, self.connections, self.closed, self.fetched = hang_ups, 0, 0, []

    def connect(self):
        self.connections += 1
        if self.connections <= self.hang_ups:
            raise EOFError("EOF during negotiation")
        return self

    def open_sftp(self):
        return self

    def get_channel(self):
        return SimpleNamespace(settimeout=lambda seconds: None)

    def listdir_attr(self, folder):
        return [SimpleNamespace(filename=name) for name in self.folders[folder]]

    def get(self, address, path):
        folder, name = address.rsplit("/", 1)
        self.fetched.append(name)
        Path(path).write_bytes(self.folders[folder][name])

    def close(self):
        self.closed += 1


class FakeSnowflake:
    """Snowflake's connection, as far as the refresh uses it: PUT, LIST, COPY and a transaction."""

    def __init__(self):
        self.stages, self.tables, self.statements = {}, {}, []
        self.loses_a_row_of = self.fails_at = None
        self.before = None                                    # the tables as they were at BEGIN

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def execute(self, statement):
        self.statements.append(statement)
        if self.fails_at and self.fails_at in statement:
            raise ValueError("error near: ACME ROOFING LLC")
        self.description, self.rows = [("status",)], []
        if statement == "BEGIN":
            self.before = {table: dict(files) for table, files in self.tables.items()}
        elif statement == "ROLLBACK":
            self.tables = self.before
        elif statement == "COMMIT":
            self.before = None
        elif match := re.fullmatch(r"LIST (@\S+)", statement):
            stage = match[1]
            self.description = [("name",), ("size",)]
            self.rows = [(f"{stage.rsplit('.', 1)[-1]}/{name}", 1) for name in self.stages.get(stage, {})]
        elif match := re.fullmatch(r"PUT 'file://(\S+)' (@\S+) AUTO_COMPRESS=TRUE OVERWRITE=FALSE", statement):
            path, stage = Path(match[1]), self.stages.setdefault(match[2], {})
            self.rows = [("SKIPPED" if f"{path.name}.gz" in stage else "UPLOADED",)]
            stage.setdefault(f"{path.name}.gz", gzip.compress(path.read_bytes()))
        elif match := re.fullmatch(r"COPY INTO (\S+) FROM \(SELECT .+ FROM (@\S+)\) ON_ERROR = ABORT_STATEMENT", statement):
            assert self.before is not None, "COPY outside a transaction"
            table = self.tables.setdefault(match[1], {})
            new = {name: content for name, content in self.stages.get(match[2], {}).items() if name not in table}
            self.description = [("file",), ("status",), ("rows_loaded",)]
            for name, content in new.items():
                table[name] = gzip.decompress(content).decode("latin-1").splitlines()
                if name == self.loses_a_row_of:
                    table[name].pop()
                self.rows.append((f"{match[2].rsplit('.', 1)[-1]}/{name}", "LOADED", len(table[name])))
            if not new:
                self.description, self.rows = [("status",)], [("Copy executed with 0 files processed.",)]
        else:
            raise AssertionError(f"the stand-in doesn't know: {statement}")

    def fetchall(self):
        return self.rows

    def loaded(self):
        return {table: {name: len(rows) for name, rows in files.items()} for table, files in self.tables.items() if table != MANIFEST_TABLE and files}


def run(server, warehouse, **settings):
    said, waits = [], []
    failed = refresh(Warehouse(warehouse), connect=server.connect, say=said.append, pause=waits.append, **settings)
    return failed, said, waits


ALL_LOADED = {
    "datum.raw.sunbiz_cor_daily": {"20261009c.txt.gz": 2},
    "datum.raw.sunbiz_flr_filings": {"20261104flrf.txt.gz": 42},
    "datum.raw.sunbiz_flr_debtors": {"20261104flrd.txt.gz": 10},
    "datum.raw.sunbiz_flr_events": {"20261104flre.txt.gz": 29},
    "datum.raw.sunbiz_flr_secured": {"20261104flrs.txt.gz": 0},
    "datum.raw.sunbiz_fic_filings": {"20261104f.txt.gz": 6},
    "datum.raw.sunbiz_fic_events": {"20261104fe.txt.gz": 4},
}


def test_every_new_file_is_loaded_with_its_address_time_and_checksum():
    server, warehouse = FileServer(), FakeSnowflake()
    failed, _, _ = run(server, warehouse)
    assert failed == []
    assert warehouse.loaded() == ALL_LOADED
    assert server.closed == server.connections == 3                       # one connection per source, always closed

    rows = [row for lines in warehouse.tables[MANIFEST_TABLE].values() for row in csv.DictReader(lines)]
    by_name = {row["file_name"]: row for row in rows}
    assert len(rows) == len(by_name) == 7
    lien = by_name["20261104flrf.txt"]
    assert lien["source"] == "sunbiz_flr"
    assert lien["source_url"] == "sftp://sftp.floridados.gov/doc/flr/filings/20261104flrf.txt"
    assert lien["sha256"] == hashlib.sha256(EVERYTHING["doc/flr/filings"]["20261104flrf.txt"]).hexdigest()
    assert re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ", lien["fetched_at_utc"]) and lien["is_approximate"] == "false"


def test_a_manifest_row_is_on_its_stage_before_the_file_it_describes():
    warehouse = FakeSnowflake()
    run(FileServer(), warehouse)
    puts = [statement.split("' @datum.raw.")[1].split("_stage")[0] for statement in warehouse.statements if statement.startswith("PUT")]
    assert puts == ["fetch_manifest", "sunbiz",
                    "fetch_manifest", "sunbiz_flr_debtors", "sunbiz_flr_events", "sunbiz_flr_filings", "sunbiz_flr_secured",
                    "fetch_manifest", "sunbiz_fic_filings", "sunbiz_fic_events"]


def test_a_second_run_fetches_and_loads_nothing():
    server, warehouse = FileServer(), FakeSnowflake()
    run(server, warehouse)
    server.fetched.clear()
    failed, _, _ = run(server, warehouse)
    assert failed == [] and server.fetched == []
    assert warehouse.loaded() == ALL_LOADED


def test_only_daily_files_since_the_first_full_list_are_fetched():
    server = FileServer()
    server.folders["doc/flr/filings"] |= {"20261002flrf.txt": b"old", "20261399flrf.txt": b"no such day", "2025": b"", "Readme.txt": b"", "20261104flrf.txt.bak": b""}
    run(server, FakeSnowflake())
    assert sorted(server.fetched) == sorted(name for files in EVERYTHING.values() for name in files)


@pytest.mark.parametrize("broken", ["20261105flrf.txt", "20261106flrf.txt"])      # a line too short, and a file cut off
def test_a_broken_file_stops_its_source_before_anything_of_it_is_landed_and_no_other_source(broken):
    server, warehouse = FileServer(), FakeSnowflake()
    server.folders["doc/flr/filings"][broken] = (FLR / broken).read_bytes()
    failed, said, _ = run(server, warehouse)
    assert failed == ["sunbiz_flr"]
    assert warehouse.loaded() == {table: files for table, files in ALL_LOADED.items() if "flr" not in table}
    assert not any("flr" in stage for stage in warehouse.stages)
    assert any(broken in line for line in said) and said[-1] == "FAILED: sunbiz_flr"

    del server.folders["doc/flr/filings"][broken]                         # the state repairs it, and the next night catches up
    assert run(server, warehouse)[0] == []
    assert warehouse.loaded() == ALL_LOADED


def test_a_file_that_loads_with_a_row_missing_takes_the_whole_source_back():
    warehouse = FakeSnowflake()
    warehouse.loses_a_row_of = "20261104flre.txt.gz"
    failed, said, _ = run(FileServer(), warehouse)
    assert failed == ["sunbiz_flr"]
    assert not any("flr" in table for table in warehouse.loaded())
    assert "sunbiz_flr: 20261104flre.txt has 29 lines and 28 rows were loaded" in said


def test_a_run_that_stopped_after_landing_is_finished_by_the_next_one():
    server, warehouse = FileServer(), FakeSnowflake()
    warehouse.fails_at = "COPY INTO datum.raw.sunbiz_flr_debtors"
    assert run(server, warehouse)[0] == ["sunbiz_flr"]
    assert not any("flr" in table for table in warehouse.loaded())        # also not the filings, which had been copied

    warehouse.fails_at = None
    server.fetched.clear()
    assert run(server, warehouse)[0] == []
    assert server.fetched == [] and warehouse.loaded() == ALL_LOADED


def test_an_error_of_someone_else_is_logged_by_its_kind_alone():
    warehouse = FakeSnowflake()
    warehouse.fails_at = "COPY INTO datum.raw.sunbiz_flr_debtors"         # its message holds a debtor's name
    _, said, _ = run(FileServer(), warehouse)
    assert "sunbiz_flr: ValueError" in said and not any("ACME" in line for line in said)


def test_a_server_that_hangs_up_is_asked_again_and_then_left_alone():
    server, warehouse = FileServer(hang_ups=1), FakeSnowflake()
    failed, _, waits = run(server, warehouse)
    assert failed == [] and waits.count(60) == 1 and warehouse.loaded() == ALL_LOADED

    server, warehouse = FileServer(hang_ups=99), FakeSnowflake()
    failed, _, waits = run(server, warehouse)
    assert failed == ["sunbiz_cor", "sunbiz_flr", "sunbiz_fic"]
    assert server.connections == 9 and waits == [60] * 6 and warehouse.statements == []


def test_a_folder_without_any_daily_file_is_a_failure_and_not_a_quiet_night():
    server = FileServer()
    server.folders["doc/fic/Events"] = {"2026": b"", "Readme.txt": b""}
    failed, said, _ = run(server, FakeSnowflake())
    assert failed == ["sunbiz_fic"] and "sunbiz_fic: no daily file among the 2 names in doc/fic/Events" in said


def test_looking_changes_nothing_and_wakes_no_warehouse():
    server, warehouse = FileServer(), FakeSnowflake()
    failed, said, _ = run(server, warehouse, only_look=True)
    assert failed == [] and server.fetched == []
    assert all(statement.startswith("LIST") for statement in warehouse.statements)
    assert "sunbiz_flr: 4 new file(s), 20261104flrd.txt to 20261104flrs.txt" in said
    assert said[-1] == "Looked, and changed nothing."                     # files are waiting, so nothing is "up to date"


def test_every_stage_and_table_is_one_that_the_snowflake_scripts_create():
    scripts = "\n".join(path.read_text() for path in (Path(__file__).parents[1] / "snowflake").glob("*.sql"))
    for feed in (feed for source in SOURCES for feed in source.feeds):
        assert f"CREATE STAGE IF NOT EXISTS {feed.stage[1:]} " in scripts
        assert f"CREATE TABLE IF NOT EXISTS {feed.table} (" in scripts
