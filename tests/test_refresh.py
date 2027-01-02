"""test_refresh.py: offline tests for src/datum/refresh.py (the nightly refresh, decision d39).

The files are the fixtures of the three sources. The file server and Snowflake are stand-ins: the
first hands out files from a table of folders, and the second keeps stages and tables in memory and
knows the statements that the refresh sends. A statement it doesn't know fails the test.

Run from ~/datum:  pytest tests/test_refresh.py
"""

import contextlib
import copy
import gzip
import hashlib
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from datum.manifest import COLUMNS
from datum.refresh import MANIFEST_TABLE, SOURCES, refresh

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


LIEN_FOLDERS = ("doc/flr/filings", "doc/flr/debtors", "doc/flr/events", "doc/flr/secured")


def a_lien_day(day):
    """The four files of Nov 4 under another day's names: folder → (name, content)."""
    return {folder: (name.replace("20261104", day), content) for folder in LIEN_FOLDERS for name, content in EVERYTHING[folder].items()}


class FileServer:
    """The connection and its SFTP session. hang_ups is how many connections are refused first."""

    def __init__(self, folders=EVERYTHING, hang_ups=0):
        self.folders = {folder: dict(files) for folder, files in folders.items()}
        self.hang_ups, self.connections, self.closed, self.fetched = hang_ups, 0, 0, []

    def add_lien_day(self, day):
        for folder, (name, content) in a_lien_day(day).items():
            self.folders[folder][name] = content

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
        return [SimpleNamespace(filename=name, st_size=len(content)) for name, content in self.folders[folder].items()]

    def get(self, address, path):
        folder, name = address.rsplit("/", 1)
        self.fetched.append(name)
        Path(path).write_bytes(self.folders[folder][name])

    def close(self):
        self.closed += 1


class FakeSnowflake:
    """Snowflake, as far as the refresh uses it. open() gives a connection, and closing that takes back an open transaction.

    Like the real one, COPY remembers a version of a file that it loaded and passes over it, and BEGIN is ignored while
    a transaction is open. Whether that memory survives a ROLLBACK is not documented, so the tests can choose.
    """

    def __init__(self, memory_survives_rollback=False):
        self.stages, self.tables, self.remembered, self.statements = {}, {}, set(), []
        self.memory_survives_rollback = memory_survives_rollback
        self.uploads = 0
        self.loses_a_row_of = self.passes_over = None
        self.fails_at = ()
        self.before = None                                    # the tables and the memory as they were at BEGIN

    def open(self):
        return self

    def cursor(self):
        return contextlib.nullcontext(self)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.take_back()                                      # the connection closes

    def take_back(self):
        if self.before is not None:
            self.tables, remembered = self.before
            self.remembered = self.remembered if self.memory_survives_rollback else remembered
            self.before = None

    def execute(self, statement, values=None):
        self.statements.append(statement)
        if any(part in statement for part in self.fails_at):
            raise ValueError("error near: ACME ROOFING LLC")
        self.rows = []
        if statement == "BEGIN":
            self.before = self.before or (copy.deepcopy(self.tables), set(self.remembered))
        elif statement == "ROLLBACK":
            self.take_back()
        elif statement == "COMMIT":
            self.before = None
        elif match := re.fullmatch(r"PUT 'file://(\S+)' (@\S+) AUTO_COMPRESS=TRUE OVERWRITE=TRUE", statement):
            self.uploads += 1                                 # a new version, also of a name that is there
            self.stages.setdefault(match[2], {})[f"{Path(match[1]).name}.gz"] = (self.uploads, gzip.compress(Path(match[1]).read_bytes()))
        elif match := re.fullmatch(r"COPY INTO (\S+) FROM \(SELECT \$1, METADATA\$FILENAME, CURRENT_TIMESTAMP\(\) FROM (@\S+)\) FILES = \((.+)\) ON_ERROR = ABORT_STATEMENT", statement):
            assert self.before is not None, "COPY outside a transaction"
            for name in match[3].replace("'", "").split(", "):
                version, content = self.stages[match[2]][name]
                if (match[1], name, version) not in self.remembered and name != self.passes_over:
                    self.remembered.add((match[1], name, version))
                    lines = [(line, name) for line in gzip.decompress(content).decode("latin-1").splitlines()]
                    self.tables.setdefault(match[1], []).extend(lines[1:] if name == self.loses_a_row_of else lines)
        elif match := re.fullmatch(r"SELECT source_file, COUNT\(\*\) FROM (\S+?)( WHERE source_file IN \((.+)\))? GROUP BY source_file", statement):
            wanted = match[3] and match[3].replace("'", "").split(", ")
            self.rows = list(Counter(name for _, name in self.tables.get(match[1], []) if not wanted or name in wanted).items())
        elif statement == f"SELECT file_name, size_bytes FROM {MANIFEST_TABLE} WHERE source = %s":
            self.rows = [(row[1], row[4]) for row in self.tables.get(MANIFEST_TABLE, []) if row[0] == values[0]]
        elif statement.startswith(f"INSERT INTO {MANIFEST_TABLE} VALUES (%s, "):
            assert statement.count("%s") == len(values)
            self.tables.setdefault(MANIFEST_TABLE, []).extend(zip(*[iter(values)] * len(COLUMNS)))
        else:
            raise AssertionError(f"the stand-in doesn't know: {statement}")

    def fetchall(self):
        return self.rows

    def loaded(self):
        """Rows per file in each raw table, from committed transactions alone."""
        assert self.before is None, "a transaction is still open"
        return {table: dict(Counter(name for _, name in rows)) for table, rows in self.tables.items() if table != MANIFEST_TABLE and rows}

    def manifest(self):
        return [dict(zip(COLUMNS, row)) for row in self.tables.get(MANIFEST_TABLE, [])]


def run(server, warehouse, **settings):
    said, waits = [], []
    failed = refresh(warehouse.open, connect=server.connect, say=said.append, pause=waits.append, **settings)
    return failed, said, waits


ALL_LOADED = {
    "datum.raw.sunbiz_cor_daily": {"20261009c.txt.gz": 2},
    "datum.raw.sunbiz_flr_filings": {"20261104flrf.txt.gz": 42},
    "datum.raw.sunbiz_flr_debtors": {"20261104flrd.txt.gz": 10},
    "datum.raw.sunbiz_flr_events": {"20261104flre.txt.gz": 29},
    "datum.raw.sunbiz_fic_filings": {"20261104f.txt.gz": 6},
    "datum.raw.sunbiz_fic_events": {"20261104fe.txt.gz": 4},
}


def test_every_new_file_is_loaded_with_its_address_time_and_checksum():
    server, warehouse = FileServer(), FakeSnowflake()
    failed, _, _ = run(server, warehouse)
    assert failed == []
    assert warehouse.loaded() == ALL_LOADED
    assert server.closed == server.connections == 3                       # one connection per source, always closed

    rows = warehouse.manifest()                                           # also of the empty file, or it would be fetched every night
    by_name = {row["file_name"]: row for row in rows}
    assert len(rows) == len(by_name) == 7
    lien = by_name["20261104flrf.txt"]
    assert lien["source"] == "sunbiz_flr"
    assert lien["source_url"] == "sftp://sftp.floridados.gov/doc/flr/filings/20261104flrf.txt"
    assert lien["sha256"] == hashlib.sha256(EVERYTHING["doc/flr/filings"]["20261104flrf.txt"]).hexdigest()
    assert re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ", lien["fetched_at_utc"]) and lien["is_approximate"] == "false"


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
    server.add_lien_day(broken[:8])
    server.folders["doc/flr/filings"][broken] = (FLR / broken).read_bytes()
    failed, said, _ = run(server, warehouse)
    assert failed == ["sunbiz_flr"]
    assert warehouse.loaded() == {table: files for table, files in ALL_LOADED.items() if "flr" not in table}
    assert not any("flr" in stage for stage in warehouse.stages)
    assert any(broken in line for line in said) and said[-1] == "FAILED: sunbiz_flr"

    server.add_lien_day(broken[:8])                                       # the state repairs it, and the next night catches up
    assert run(server, warehouse)[0] == []
    assert warehouse.loaded()["datum.raw.sunbiz_flr_filings"] == {"20261104flrf.txt.gz": 42, f"{broken}.gz": 42}


@pytest.mark.parametrize("memory_survives_rollback", [False, True])
def test_a_file_that_loads_with_a_row_missing_takes_its_source_back_every_night_until_it_is_right(memory_survives_rollback):
    server, warehouse = FileServer(), FakeSnowflake(memory_survives_rollback)
    warehouse.loses_a_row_of = "20261104flre.txt.gz"
    for _ in range(2):
        failed, said, _ = run(server, warehouse)
        assert failed == ["sunbiz_flr"]
        assert not any("flr" in table for table in warehouse.loaded())
        assert not any(row["source"] == "sunbiz_flr" for row in warehouse.manifest())
        assert "sunbiz_flr: 20261104flre.txt has 29 lines and 28 rows in its table" in said
        assert warehouse.statements.count("ROLLBACK") == warehouse.statements.count("BEGIN") - warehouse.statements.count("COMMIT") > 0   # at once, and not only when the connection closes

    warehouse.loses_a_row_of = None
    assert run(server, warehouse)[0] == []
    assert warehouse.loaded() == ALL_LOADED


@pytest.mark.parametrize("stops_at", ["PUT", "COPY INTO datum.raw.sunbiz_flr_debtors", "INSERT INTO datum.raw.fetch_manifest", "COMMIT"])
def test_a_run_that_stopped_anywhere_is_repeated_by_the_next_one(stops_at):
    server, warehouse = FileServer(), FakeSnowflake()
    warehouse.fails_at = (stops_at,)
    assert "sunbiz_flr" in run(server, warehouse)[0]
    assert not any("flr" in table for table in warehouse.loaded())        # also not the filings, which had been copied

    warehouse.fails_at = ()
    assert run(server, warehouse)[0] == []
    assert warehouse.loaded() == ALL_LOADED


def test_a_file_that_copy_passes_over_without_a_word_is_a_failure():
    warehouse = FakeSnowflake()
    warehouse.passes_over = "20261104fe.txt.gz"                            # as it does when it can't tell whether an old file was loaded
    failed, said, _ = run(FileServer(), warehouse)
    assert failed == ["sunbiz_fic"] and "sunbiz_fic: 20261104fe.txt has 4 lines and 0 rows in its table" in said


def test_a_rollback_that_fails_leaves_nothing_for_the_next_source_to_commit():
    warehouse = FakeSnowflake()
    warehouse.fails_at = ("COPY INTO datum.raw.sunbiz_flr_debtors", "ROLLBACK")
    assert run(FileServer(), warehouse)[0] == ["sunbiz_flr"]
    assert warehouse.loaded() == {table: files for table, files in ALL_LOADED.items() if "flr" not in table}


def test_a_file_that_was_only_downloaded_is_new_although_the_manifest_names_it():
    """The older programs write the manifest row at the download, and it reaches Snowflake with the next file of any source."""
    warehouse = FakeSnowflake()
    warehouse.tables[MANIFEST_TABLE] = [("sunbiz_flr", "20261104flrf.txt", "sftp://x/y", "2026-12-31T00:00:00Z", "3486", "0" * 64, "false")]
    assert run(FileServer(), warehouse)[0] == []
    assert warehouse.loaded() == ALL_LOADED


def test_a_file_that_was_loaded_by_hand_is_not_loaded_again_and_its_missing_manifest_row_is_reported():
    warehouse = FakeSnowflake()
    warehouse.tables["datum.raw.sunbiz_cor_daily"] = [("a line", "20261009c.txt")] * 2      # the first one was loaded without .gz
    failed, said, _ = run(FileServer(), warehouse)
    assert failed == ["sunbiz_cor"] and "sunbiz_cor: 20261009c.txt is loaded and has no manifest row" in said
    assert warehouse.loaded() == ALL_LOADED | {"datum.raw.sunbiz_cor_daily": {"20261009c.txt": 2}}
    assert "@datum.raw.sunbiz_stage" not in warehouse.stages              # a new version on the stage would be loaded by script 03 again


@pytest.mark.parametrize("missing", LIEN_FOLDERS)
def test_a_day_of_liens_with_a_file_missing_waits_and_so_does_every_later_day(missing):
    """ChatGPT's finding I05 of Jan 2, 2027. Each of the four files was left out in turn, and the night ended without a word."""
    server, warehouse = FileServer(), FakeSnowflake()
    server.add_lien_day("20261109")                                       # the server's list is in no order
    server.add_lien_day("20261105")
    late, content = a_lien_day("20261105")[missing]
    del server.folders[missing][late]
    del server.folders["doc/flr/filings"]["20261109flrf.txt"]             # a second gap changes nothing: the first one decides
    for _ in range(2):                                                    # every night, until the file is there
        failed, said, _ = run(server, warehouse)
        assert failed == ["sunbiz_flr"]
        assert f"sunbiz_flr: no file of 2026-11-05 in {missing}, so no new file from that day on is loaded" in said
        assert warehouse.loaded() == ALL_LOADED                           # the whole day before the gap, and the other sources

    server.folders[missing][late] = content
    server.add_lien_day("20261109")
    assert run(server, warehouse)[0] == []
    liens = {name[:8] for table, files in warehouse.loaded().items() if "flr" in table for name in files}
    assert liens == {"20261104", "20261105", "20261109"} and len(warehouse.manifest()) == 15


@pytest.mark.parametrize("sizes", [("2070",), ("0", "2070")])
def test_a_missing_lien_file_that_was_only_downloaded_is_a_gap(sizes):
    """The older programs write the manifest row at the download. The state can take a bad file back after that, to repair it."""
    server, warehouse = FileServer(), FakeSnowflake()
    server.add_lien_day("20261105")
    del server.folders["doc/flr/debtors"]["20261105flrd.txt"]
    warehouse.tables[MANIFEST_TABLE] = [("sunbiz_flr", "20261105flrd.txt", "sftp://x/y", "2026-12-31T00:00:00Z", size, "0" * 64, "false") for size in sizes]
    assert run(server, warehouse)[0] == ["sunbiz_flr"] and warehouse.loaded() == ALL_LOADED


def test_the_log_names_the_missing_lien_file_before_any_changed_one():
    server, warehouse = FileServer(), FakeSnowflake()
    days = [f"202611{day:02}" for day in range(5, 11)]
    for day in days:
        server.add_lien_day(day)
    run(server, warehouse)
    for day in days:
        server.folders["doc/flr/filings"][f"{day}flrf.txt"] *= 2
    server.add_lien_day("20261112")
    del server.folders["doc/flr/events"]["20261112flre.txt"]
    _, said, _ = run(server, warehouse)
    assert any(line.startswith("sunbiz_flr: no file of 2026-11-12 in doc/flr/events") and line.endswith("and 2 more") for line in said)


def test_days_without_any_lien_file_and_a_trade_name_day_without_events_are_no_gap():
    server = FileServer()
    server.folders["doc/fic"]["20261105f.txt"] = EVERYTHING["doc/fic"]["20261104f.txt"]      # the state does this for weeks (docs/refresh_railway.md)
    server.add_lien_day("20261230")
    assert run(server, FakeSnowflake())[0] == []


def test_a_loaded_lien_file_that_the_state_takes_off_its_server_is_no_gap():
    server, warehouse = FileServer(), FakeSnowflake()
    run(server, warehouse)
    server.add_lien_day("20261105")
    warehouse.tables[MANIFEST_TABLE] = [row for row in warehouse.tables[MANIFEST_TABLE] if row[1] != "20261104flrd.txt"]       # loaded by hand: only its rows tell
    del server.folders["doc/flr/debtors"]["20261104flrd.txt"], server.folders["doc/flr/secured"]["20261104flrs.txt"]      # the second is empty: only the manifest knows it
    assert run(server, warehouse)[0] == []


def test_a_loaded_file_that_the_state_changes_is_named_and_the_new_files_still_come_in():
    server, warehouse = FileServer(), FakeSnowflake()
    run(server, warehouse)
    liens = server.folders["doc/flr/filings"]
    liens["20261104flrf.txt"] *= 2
    server.add_lien_day("20261105")
    for _ in range(2):                                                    # every night, until a person has settled it
        failed, said, _ = run(server, warehouse)
        assert failed == ["sunbiz_flr"]
        assert "sunbiz_flr: 20261104flrf.txt has 6972 bytes on the server now, which are not the 42 lines we loaded" in said
    assert warehouse.loaded()["datum.raw.sunbiz_flr_filings"] == {"20261104flrf.txt.gz": 42, "20261105flrf.txt.gz": 42}


def test_an_empty_file_that_the_state_fills_later_is_loaded():
    server, warehouse = FileServer(), FakeSnowflake()
    run(server, warehouse)
    server.folders["doc/flr/secured"]["20261104flrs.txt"] = EVERYTHING["doc/flr/debtors"]["20261104flrd.txt"]
    assert run(server, warehouse)[0] == run(server, warehouse)[0] == []   # it has two sizes in the manifest now, and the empty one is no change
    assert warehouse.loaded()["datum.raw.sunbiz_flr_secured"] == {"20261104flrs.txt.gz": 10}


def test_lines_that_end_with_crlf_are_loaded_once():
    server, warehouse = FileServer(), FakeSnowflake()
    server.folders["doc/cor"]["20261009c.txt"] = EVERYTHING["doc/cor"]["20261009c.txt"].replace(b"\n", b"\r\n")
    assert run(server, warehouse)[0] == run(server, warehouse)[0] == []
    assert warehouse.loaded() == ALL_LOADED


@pytest.mark.parametrize("lines, later", [(82, 83), (83, 84), (84, 85), (84, 83), (83, 82)])
def test_one_line_more_or_less_is_noticed_also_where_the_size_fits_another_line_end(lines, later):
    """A line has 82 letters. 84 lines that end with LF are as many bytes as 83 lines that end with CRLF, so only the size of the day it was fetched tells."""
    server, warehouse = FileServer(), FakeSnowflake()
    line = EVERYTHING["doc/flr/filings"]["20261104flrf.txt"][:83]
    server.folders["doc/flr/filings"]["20261104flrf.txt"] = line * lines
    assert run(server, warehouse)[0] == run(server, warehouse)[0] == []
    server.folders["doc/flr/filings"]["20261104flrf.txt"] = line * later
    failed, said, _ = run(server, warehouse)
    assert failed == ["sunbiz_flr"]
    if (lines, later) == (83, 84):                                        # where the number of lines says nothing
        assert f"sunbiz_flr: 20261104flrf.txt has {83 * later} bytes on the server now, and had {83 * lines} when we fetched it" in said
    warehouse.tables[MANIFEST_TABLE].append(("sunbiz_flr", "20261104flrf.txt", "sftp://x/y", "2026-12-31T00:00:00Z", str(83 * later), "0" * 64, "false"))
    assert run(server, warehouse)[0] == ["sunbiz_flr"]                    # downloading it once more does not change what we loaded

    for table in (MANIFEST_TABLE, "datum.raw.sunbiz_flr_filings"):        # how a person settles it (docs/refresh_railway.md)
        name = "20261104flrf.txt" + ("" if table == MANIFEST_TABLE else ".gz")
        warehouse.tables[table] = [row for row in warehouse.tables[table] if row[1] != name]
    assert run(server, warehouse)[0] == [] and warehouse.loaded()["datum.raw.sunbiz_flr_filings"] == {"20261104flrf.txt.gz": later}


def test_a_file_that_was_loaded_under_both_its_names_is_reported():
    server, warehouse = FileServer(), FakeSnowflake()
    run(server, warehouse)
    warehouse.tables["datum.raw.sunbiz_cor_daily"] += [("a line", "20261009c.txt")] * 2
    failed, said, _ = run(server, warehouse)
    assert failed == ["sunbiz_cor"] and any("are not the 4 lines we loaded" in line for line in said)


def test_an_error_of_someone_else_is_logged_by_its_kind_alone():
    warehouse = FakeSnowflake()
    warehouse.fails_at = ("COPY INTO datum.raw.sunbiz_flr_debtors",)         # its message holds a debtor's name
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


def test_looking_changes_nothing():
    server, warehouse = FileServer(), FakeSnowflake()
    failed, said, _ = run(server, warehouse, only_look=True)
    assert failed == [] and server.fetched == []
    assert all(statement.startswith("SELECT") for statement in warehouse.statements)
    assert "sunbiz_flr: 4 new file(s), 20261104flrd.txt to 20261104flrs.txt" in said
    assert said[-1] == "Looked, and changed nothing."                     # files are waiting, so nothing is "up to date"


def test_every_stage_and_table_is_one_that_the_snowflake_scripts_create():
    scripts = "\n".join(path.read_text() for path in (Path(__file__).parents[1] / "snowflake").glob("*.sql"))
    for feed in (feed for source in SOURCES for feed in source.feeds):
        assert f"CREATE STAGE IF NOT EXISTS {feed.stage[1:]} " in scripts
        assert f"CREATE TABLE IF NOT EXISTS {feed.table} (" in scripts
