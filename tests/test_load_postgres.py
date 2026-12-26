"""test_load_postgres.py: offline tests for src/datum/load_postgres.py, the loader that copies the export into Postgres.

No database is opened. The loader is handed a stand-in for the connection (FakeConnection
below) that writes down every statement it is given, in order, and counts the rows it is
sent. So the tests can prove the ORDER of the steps: every table is loaded and counted
before anything is swapped, and a wrong count stops the run before the swap.

What these tests cannot prove is that Postgres accepts the statements. That is proven by
the real load, whose counts are in the leg report (docs/legs/c2-postgres-search.md).

One statement IS run for real: the check that the narrow search table and company_search
hold the same companies. It is plain SQL that SQLite also understands, and SQLite is a small
database that ships inside Python and lives in memory, so the test needs no server.

Every file is made in pytest's temporary folder from invented rows. Run from ~/datum:  pytest
"""

import csv                                  # writes the small export files and reads back what the loader sent
import gzip                                 # the export is gzip-compressed
import io                                   # turns bytes into a text stream for the csv module
import re                                   # runs the zip code's pattern, taken out of the table's CHECK
import sqlite3                              # an in-memory database, to run the same-companies check for real

import pytest                               # the test runner; pytest.raises checks that an error IS raised

from datum.load_postgres import (
    ADDRESSES, ADDRESSES_CHECK_SQL, ADDRESSES_FILL_SQL, NAMES, NAMES_CHECK_SQL, NAMES_FILL_SQL, TABLES, TRADE_NAMES, TRADE_NAMES_CHECK_SQL,
    TRADE_NAMES_FILL_SQL, TRADE_NAMES_ONLY_CHECK_SQL, ExportError, check_header, create_statement, export_files, index_statements, load,
    load_trade_names_only, read_expected_counts, swap_statements,
    LICENSES_CHECK_SQL, LICENSES_ONLY_CHECK_SQL, load_licenses_only,
    PLACES_CHECK_SQL, PLACES_ONLY_CHECK_SQL, REPO_ROOT, load_places_only,
    LOOKUP_TABLES, NAME_PLACES, load_name_lookup_only,
)
from datum import name_lookup

BY_NAME = {table.name: table for table in TABLES}


def write_export(export_dir, table_name, rows, header=None, file_name=None):
    """Write one gzip CSV file for a table, with its header line, the way script 23 does."""
    table = BY_NAME.get(table_name)
    header = header or [name.upper() for name, _ in table.columns]        # Snowflake writes column names in capitals
    folder = export_dir / table_name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (file_name or f"{table_name}_0_0_0.csv.gz")
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:   # wt = write as text
        writer = csv.writer(handle, quoting=csv.QUOTE_NONNUMERIC)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def a_row(table_name, number):
    """One invented row with the right number of cells. The loader never looks inside a cell."""
    return [f"{table_name}-{number}"] + ["x"] * (len(BY_NAME[table_name].columns) - 1)


def write_counts(export_dir, counts):
    write_export(export_dir, "export_counts", list(counts.items()), header=["TABLE_NAME", "ROW_COUNT"], file_name="export_counts.csv.gz")


FULL_COUNTS = {"company_search": 3, "company_flags": 2, "company_possible_matches": 0, "source_coverage": 5, "company_trade_names": 4, "company_licenses": 2, "company_places": 6}


def a_full_export(export_dir, counts=None):
    """A small, consistent export: 3 companies, 2 flags, no possible matches (so no file), 5 sources, 4 trade names, 2 licenses, 6 sites."""
    write_export(export_dir, "company_search", [a_row("company_search", n) for n in range(3)])
    write_export(export_dir, "company_flags", [a_row("company_flags", n) for n in range(2)])
    write_export(export_dir, "source_coverage", [a_row("source_coverage", n) for n in range(5)])
    write_export(export_dir, "company_trade_names", [a_row("company_trade_names", n) for n in range(4)])
    write_export(export_dir, "company_licenses", [a_row("company_licenses", n) for n in range(2)])
    write_export(export_dir, "company_places", [a_row("company_places", n) for n in range(6)])
    write_counts(export_dir, counts or FULL_COUNTS)


class FakeConnection:
    """Stands in for a psycopg connection: it records every statement and counts the rows copied into each table."""

    def __init__(self, names_check=None, addresses_check=None, trade_names_check=None, licenses_check=0, places_check=0, lookup_check=(3, 3) * len(name_lookup.KINDS)):
        self.log = []                       # every statement, in the order it arrived, plus BEGIN and COMMIT markers
        self.rows = {}                      # table name → rows copied into it
        self.names_check = names_check      # what the same-companies check answers. None = the two tables agree
        self.addresses_check = addresses_check   # the same, for the narrow address table
        self.trade_names_check = trade_names_check   # the same, for the narrow table of trade names (five numbers)
        self.lookup_check = lookup_check    # the same for the lookup tables: the rows held and the rows expected, for each of name_lookup.KINDS
        self.places_check = places_check    # the same for the sites that name a company (leg N2)
        self.licenses_check = licenses_check    # how many loaded licenses have no company (leg K1). 0 = every license has one

    def execute(self, statement, params=None):
        self.log.append(" ".join(statement.split()))                      # one line per statement, extra spaces removed
        words = statement.split()
        if words[:2] == ["create", "table"]:
            self.rows[words[2]] = 0                                       # a new, empty table
        if statement == NAMES_FILL_SQL:
            self.rows["company_search_names_new"] = self.rows["company_search_new"]   # one narrow row per company loaded
        if statement == NAMES_CHECK_SQL:
            return FakeResult(self.names_check or (self.rows["company_search_names_new"], self.rows["company_search_new"], 0, 0))
        if statement == ADDRESSES_FILL_SQL:
            self.rows["company_search_addresses_new"] = self.rows["company_search_new"]   # one address row per company loaded
        if statement == ADDRESSES_CHECK_SQL:
            return FakeResult(self.addresses_check or (self.rows["company_search_addresses_new"], self.rows["company_search_new"], 0, 0))
        if statement == TRADE_NAMES_FILL_SQL:
            self.rows["company_search_trade_names_new"] = self.rows["company_trade_names_new"]   # in this stand-in every loaded trade name is active
        if statement in (TRADE_NAMES_CHECK_SQL, TRADE_NAMES_ONLY_CHECK_SQL):   # the full load's check, or the one a load of the trade names alone runs (leg F3)
            return FakeResult(self.trade_names_check or (self.rows["company_search_trade_names_new"], self.rows["company_trade_names_new"], 0, 0, 0))
        if statement in (LICENSES_CHECK_SQL, LICENSES_ONLY_CHECK_SQL):   # the full load's check, or the one a load of the licenses alone runs (leg K1)
            return FakeResult(self.licenses_check)
        if statement in (PLACES_CHECK_SQL, PLACES_ONLY_CHECK_SQL):
            return FakeResult(self.places_check)
        if statement in (name_lookup.lookup_check("_new", "_new"), name_lookup.lookup_check("_new", "")):   # built in a full load, or from the live tables
            return FakeResult(self.lookup_check)
        if statement.startswith("select count(*) from "):
            return FakeResult(self.rows[words[-1]])
        return FakeResult(None)

    def cursor(self):
        return FakeCursor(self)

    def transaction(self):
        return FakeTransaction(self)


class FakeResult:
    def __init__(self, value):
        self.value = value

    def fetchone(self):
        return self.value if isinstance(self.value, tuple) else (self.value,)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def copy(self, statement):
        self.conn.log.append(" ".join(statement.split()))
        return FakeCopy(self.conn, statement.split()[1])                  # word 2 of "copy <table> (...)" is the table


class FakeCopy:
    def __init__(self, conn, table):
        self.conn, self.table, self.data = conn, table, b""

    def __enter__(self):
        return self

    def write(self, block):
        self.data += block

    def __exit__(self, *exc):
        lines = list(csv.reader(io.StringIO(self.data.decode("utf-8"))))
        self.conn.rows[self.table] += len(lines) - 1                      # every line but the header is a row
        return False


class FakeTransaction:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        self.conn.log.append("BEGIN")

    def __exit__(self, exc_type, *rest):
        self.conn.log.append("COMMIT" if exc_type is None else "ROLLBACK")
        return False


def test_a_file_with_the_expected_header_is_accepted_whatever_its_case(tmp_path):
    path = write_export(tmp_path, "source_coverage", [a_row("source_coverage", 1)])
    check_header(path, BY_NAME["source_coverage"])                        # raises nothing


def test_a_file_with_a_missing_or_reordered_column_is_refused(tmp_path):
    columns = [name.upper() for name, _ in BY_NAME["company_flags"].columns]
    missing = write_export(tmp_path, "company_flags", [], header=columns[:-1], file_name="missing.csv.gz")
    swapped = write_export(tmp_path, "company_flags", [], header=[columns[1], columns[0]] + columns[2:], file_name="swapped.csv.gz")
    for path in (missing, swapped):
        with pytest.raises(ExportError, match="the header is"):
            check_header(path, BY_NAME["company_flags"])


def test_the_counts_file_must_be_there_once_and_cover_every_table(tmp_path):
    with pytest.raises(ExportError, match="exactly one export_counts file"):
        read_expected_counts(tmp_path)                                    # no download at all
    write_counts(tmp_path, {"company_search": 3})
    with pytest.raises(ExportError, match="no count for: company_flags, company_possible_matches, source_coverage, company_trade_names, company_licenses, company_places$"):
        read_expected_counts(tmp_path)
    # Since leg K1 a load of one table asks for that table's count alone: scripts 28 and 29 each write the file again,
    # with five rows and with six, so the file left by script 28 has no count for the licenses.
    assert read_expected_counts(tmp_path, ("company_search",)) == {"company_search": 3}
    with pytest.raises(ExportError, match="no count for: company_licenses$"):
        read_expected_counts(tmp_path, ("company_licenses",))
    write_export(tmp_path, "export_counts", [], header=["TABLE_NAME", "ROW_COUNT"], file_name="second.csv.gz")
    with pytest.raises(ExportError, match="found 2"):
        read_expected_counts(tmp_path)                                    # two exports mixed in one folder


def test_only_exported_files_are_picked_up_and_in_name_order(tmp_path):
    for name in ("company_flags_0_2_0.csv.gz", "company_flags_0_0_0.csv.gz", "notes.txt"):
        write_export(tmp_path, "company_flags", [], file_name=name)
    assert [p.name for p in export_files("company_flags", tmp_path)] == ["company_flags_0_0_0.csv.gz", "company_flags_0_2_0.csv.gz"]
    assert export_files("company_possible_matches", tmp_path) == []       # no folder: the table exported no rows


def test_every_table_is_loaded_and_counted_before_anything_is_swapped(tmp_path):
    a_full_export(tmp_path)
    conn = FakeConnection()
    result = load(conn, tmp_path)
    assert result["loaded"] == FULL_COUNTS
    begin, commit = conn.log.index("BEGIN"), conn.log.index("COMMIT")
    before, inside, after = conn.log[:begin], conn.log[begin + 1:commit], conn.log[commit + 1:]
    assert after == []                                                    # the swap is the last thing that happens
    for table in TABLES:                                                  # before the transaction: only the temporary tables are touched
        assert f"select count(*) from {table.name}_new" in before
        assert all(statement in inside for statement in swap_statements(table))
    assert not [s for s in before if " rename " in s or s.startswith("drop table if exists") and not s.endswith("_new")]
    assert [s for s in inside if s.startswith("create index")] == []      # the slow index build is finished before the swap starts
    assert any(s.startswith("create index company_search_new_name_key_trgm") for s in before)


def test_a_wrong_count_stops_the_run_before_the_swap(tmp_path):
    a_full_export(tmp_path, counts=FULL_COUNTS | {"company_flags": 9})   # | on two dicts gives a copy with the right-hand values written over
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_flags: loaded 2, Snowflake exported 9"):
        load(conn, tmp_path)
    assert "BEGIN" not in conn.log                                        # no transaction was opened
    assert not [s for s in conn.log if " rename " in s]                   # and no table was given a live name
    assert conn.log[-len(TABLES):] == [f"drop table if exists {table.name}_new" for table in TABLES]   # the half-loaded copies are removed


def test_rows_exported_with_no_file_on_disk_stop_the_run_before_anything_is_created(tmp_path):
    a_full_export(tmp_path, counts=FULL_COUNTS | {"company_possible_matches": 7})
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_possible_matches: Snowflake exported 7 rows and no file is on disk"):
        load(conn, tmp_path)
    assert conn.log == []                                                 # the files were inspected before the database was touched


def test_a_bad_header_stops_the_run_before_anything_is_created(tmp_path):
    a_full_export(tmp_path)
    write_export(tmp_path, "company_flags", [], header=["DOCUMENT_NUMBER"], file_name="company_flags_0_1_0.csv.gz")
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_flags_0_1_0.csv.gz: the header is"):
        load(conn, tmp_path)
    assert conn.log == []


def test_postgres_itself_refuses_a_hidden_flag_or_possible_match():
    # Working rule W9: hidden records never leave Snowflake. The export filters them out, and these two tables check again.
    for name in ("company_flags", "company_possible_matches"):
        assert f"constraint {name}_new_check check (is_shown)" in create_statement(BY_NAME[name])
    assert "check (" not in create_statement(BY_NAME["source_coverage"])  # a source row is not a record: its FALSE rows are the "not checked" list
    assert "constraint company_search_new_pkey primary key (document_number)" in create_statement(BY_NAME["company_search"])


def test_every_fact_column_is_required():
    # CLAUDE.md rule 3: a table that could hold a fact with no source address or no fetch time is a bug in the table.
    for table in TABLES:
        definitions = dict(table.columns)
        assert definitions["source_url"] == "text not null"
        assert definitions["fetched_at"] == "timestamptz not null"
        assert definitions["fetched_at_is_approximate"] == "boolean not null"


def test_the_narrow_table_is_built_from_the_loaded_companies_checked_and_swapped_with_the_rest(tmp_path):
    a_full_export(tmp_path)
    conn = FakeConnection()
    result = load(conn, tmp_path)
    assert result["names"] == {"rows": 3, "company_rows": 3, "only_in_names": 0, "only_in_companies": 0}
    begin, commit = conn.log.index("BEGIN"), conn.log.index("COMMIT")
    before, inside = conn.log[:begin], conn.log[begin + 1:commit]
    fill, check = before.index(NAMES_FILL_SQL), before.index(NAMES_CHECK_SQL)
    assert before.index("select count(*) from company_search_new") < fill < check   # filled after the companies are loaded and counted, then checked
    assert check < before.index(index_statements(NAMES)[0])               # the slow index is only built on a table that passed the check
    assert all(statement in inside for statement in swap_statements(NAMES))   # and it goes live in the same transaction as the four tables
    assert "from company_search_new " in NAMES_FILL_SQL                    # it is filled from the copy being loaded, never from the live table


def test_the_lookup_tables_are_built_from_the_rows_just_loaded_and_swapped_with_the_rest(tmp_path):
    a_full_export(tmp_path)
    conn = FakeConnection()
    assert load(conn, tmp_path)["lookup"] == {kind: (3, 3) for kind in name_lookup.KINDS}
    begin = conn.log.index("BEGIN")
    fill, check = conn.log.index(name_lookup.name_places_fill("_new", "_new")), conn.log.index(name_lookup.lookup_check("_new", "_new"))
    assert fill < conn.log.index(name_lookup.name_words_fill("_new")) < check < conn.log.index(index_statements(NAME_PLACES)[0]) < begin   # the words are counted in the table just filled, and only a checked table gets its indexes
    assert conn.log.index("create extension if not exists btree_gin") < next(at for at, s in enumerate(conn.log) if s.startswith("create table"))   # a database that refuses it is known before anything is copied
    assert all(statement in conn.log[begin:] for table in LOOKUP_TABLES for statement in swap_statements(table))
    read = re.findall(r"(?:from|join) (company_(?!name_|zip_)\w+)", name_lookup.name_places_fill("_new", "_new") + name_lookup.zip_middles_fill("_new", "_new"))
    assert set(read) == {"company_search_new", "company_trade_names_new", "company_places_new"}   # never a live table


@pytest.mark.parametrize("answer", [(3, 3) * at + (held, 3) + (3, 3) * (len(name_lookup.KINDS) - 1 - at) for at in range(len(name_lookup.KINDS)) for held in (2, 4)])     # of each kind, one is missing or one is there twice
def test_a_lookup_table_that_lacks_a_row_of_any_kind_is_never_swapped_in(tmp_path, answer):
    a_full_export(tmp_path)
    for run in (lambda conn: load(conn, tmp_path), load_name_lookup_only):
        conn = FakeConnection(lookup_check=answer)
        with pytest.raises(ExportError, match="the lookup tables are not right, nothing was swapped in"):
            run(conn)
        assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s or s.startswith("create index")]
        assert conn.log[-len(LOOKUP_TABLES):] == [f"drop table if exists {table.name}_new" for table in LOOKUP_TABLES]


def test_the_lookup_tables_alone_are_built_from_the_live_tables_with_no_file():
    conn = FakeConnection()
    load_name_lookup_only(conn)                                           # it is handed no folder, so it can't read one
    begin = conn.log.index("BEGIN")
    assert name_lookup.name_places_fill("_new", "") in conn.log[:begin] and not [s for s in conn.log if s.startswith("copy ")]
    dropped = {s.split()[-1] for s in conn.log[begin:] if s.startswith("drop table")}
    assert dropped == {table.name for table in LOOKUP_TABLES}             # the tables it read stay


def test_a_narrow_table_that_differs_from_company_search_stops_the_run_before_the_swap(tmp_path):
    # Each answer is (narrow rows, company rows, only in the narrow table, only in company_search).
    for answer, message in (
        ((2, 3, 0, 1), "0 are only in company_search_names and 1 are only in company_search"),   # a company the search could never find
        ((3, 3, 1, 1), "1 are only in company_search_names and 1 are only in company_search"),   # a number the app could not show
        ((4, 3, 0, 0), "company_search_names has 4 rows and company_search has 3"),              # the same numbers, one of them twice
        ((3, 3, 0, 1), "0 are only in company_search_names and 1 are only in company_search"),   # equal counts: a number twice hides a missing company
    ):
        a_full_export(tmp_path)
        conn = FakeConnection(names_check=answer)
        with pytest.raises(ExportError, match=message):
            load(conn, tmp_path)
        assert "BEGIN" not in conn.log                                    # no transaction was opened
        assert not [s for s in conn.log if " rename " in s]               # and no table was given a live name
        assert conn.log[-len(TABLES) - 1:] == [f"drop table if exists {table.name}_new" for table in TABLES + (NAMES,)]
        assert not [s for s in conn.log if s.startswith("create index")]  # no index was built on tables that are about to be dropped
        assert ADDRESSES_FILL_SQL not in conn.log                         # and the address table was not even started


def run_names_check(names, companies):
    """Run NAMES_CHECK_SQL, the loader's own text, in SQLite against two small invented tables of (document number, name)."""
    db = sqlite3.connect(":memory:")                                      # a database that exists only while this function runs
    db.execute("create table company_search_names_new (document_number text, name_key text)")
    db.execute("create table company_search_new (document_number text primary key, name_key text)")
    db.executemany("insert into company_search_names_new values (?, ?)", names)
    db.executemany("insert into company_search_new values (?, ?)", companies)
    return db.execute(NAMES_CHECK_SQL).fetchone()


def test_the_check_sees_every_way_the_narrow_table_can_differ_from_company_search():
    companies = [("T1", "ACME ROOFING"), ("T2", "BEST POOLS"), ("T3", "CORAL ELECTRIC")]
    assert run_names_check(companies, companies) == (3, 3, 0, 0)          # the same companies: equal counts and nothing unmatched
    assert run_names_check(companies[:2], companies) == (2, 3, 0, 1)      # T3 is missing from the narrow table
    assert run_names_check(companies + [("T9", "DUNE GLASS")], companies) == (4, 3, 1, 0)   # T9 is in the narrow table only
    assert run_names_check(companies[:2] + [("T9", "CORAL ELECTRIC")], companies) == (3, 3, 1, 1)   # equal counts, different numbers
    assert run_names_check(companies + [companies[0]], companies) == (4, 3, 0, 0)   # T1 twice and nothing missing: only the row counts show it
    assert run_names_check(companies[:2] + [companies[0]], companies) == (3, 3, 0, 1)   # T1 twice in place of T3: the counts are equal, and only the last number shows it
    assert run_names_check(companies[:2] + [("T3", "CORAL ELECTRICAL")], companies) == (3, 3, 1, 1)   # the right number under another name


def test_the_narrow_table_is_never_read_from_a_file_and_holds_only_a_number_and_a_name():
    assert NAMES not in TABLES                                            # so no export file and no exported count is expected for it
    assert [name for name, _ in NAMES.columns] == ["document_number", "name_key"]   # nothing a report states is in it
    assert index_statements(NAMES) == ["create index company_search_names_new_name_key_trgm on company_search_names_new using gin (name_key gin_trgm_ops)"]


def test_the_address_table_is_built_from_the_loaded_companies_checked_and_swapped_with_the_rest(tmp_path):
    # Phase D, leg D1: the search by address reads a narrow table of house numbers and street words.
    a_full_export(tmp_path)
    conn = FakeConnection()
    result = load(conn, tmp_path)
    assert result["addresses"] == {"rows": 3, "company_rows": 3, "only_in_addresses": 0, "only_in_companies": 0}
    begin, commit = conn.log.index("BEGIN"), conn.log.index("COMMIT")
    before, inside = conn.log[:begin], conn.log[begin + 1:commit]
    fill, check = before.index(ADDRESSES_FILL_SQL), before.index(ADDRESSES_CHECK_SQL)
    assert before.index(NAMES_CHECK_SQL) < fill < check                   # built after the name table passed its check, and then checked itself
    assert check < before.index(index_statements(ADDRESSES)[0])           # its index is only built on a table that passed the check
    assert all(statement in inside for statement in swap_statements(ADDRESSES))   # and it goes live in the same transaction as every other table
    assert "from company_search_new) as simplified" in ADDRESSES_FILL_SQL       # it is cut from the copy being loaded, never from the live table
    assert "principal_address_1" in ADDRESSES_FILL_SQL and "mail" not in ADDRESSES_FILL_SQL.lower()   # only the principal address is searched (working rule S5)


def test_the_statement_that_cuts_an_address_is_pinned_word_for_word():
    # No offline test can RUN this statement, because it uses functions only Postgres has. So its text is pinned here, and a change
    # to the cut has to change this test too. The cut must stay the one search.street_parts makes: the simplified address, the
    # first word as the house number when it begins with a digit and is not a numbered street (4TH), the words after it as the street.
    assert ADDRESSES_FILL_SQL == (
        "insert into company_search_addresses_new (document_number, house_number, street_words) "
        "select document_number, house_number, street_words from ("
        "select document_number, "
        "case when words[1] ~ '^[0-9]' and words[1] !~ '^[0-9]+(ST|ND|RD|TH)$' then words[1] end as house_number, "
        "case when words[1] ~ '^[0-9]' and words[1] !~ '^[0-9]+(ST|ND|RD|TH)$' "
        "then ltrim(regexp_replace(' ' || array_to_string(words[2:], ' '), "
        "' (?:STE|SUITE|BLDG|FL|FLOOR|RM|ROOM)(?: (?!(?:STE|SUITE|BLDG|FL|FLOOR|RM|ROOM|APT|UNIT|LOT)(?: |$))[A-Z0-9]+)?(?= |$)', '', 'g')) "
        "else '' end as street_words "
        "from (select document_number, "
        "string_to_array(trim(regexp_replace(upper(coalesce(principal_address_1, '')), '[^A-Z0-9]+', ' ', 'g')), ' ') as words "
        "from company_search_new) as simplified) as cut "
        'order by house_number collate "C" nulls last, street_words collate "C", document_number'
    )
    from datum.search import OFFICE_UNIT_PATTERN, ORDINAL                 # the Python side of the same two rules
    assert ORDINAL.pattern == "[0-9]+(ST|ND|RD|TH)" and "'^" + ORDINAL.pattern + "$'" in ADDRESSES_FILL_SQL
    # Phase D rule S15 (leg D4): the loader leaves office units out of the stored street, with the very pattern the search module
    # holds. Before leg D4 the statement kept every word after the house number, and this test fails on that text.
    assert f"ltrim(regexp_replace(' ' || array_to_string(words[2:], ' '), '{OFFICE_UNIT_PATTERN}', '', 'g'))" in ADDRESSES_FILL_SQL
    assert ADDRESSES_FILL_SQL.count("regexp_replace(") == 2 and "%" not in ADDRESSES_FILL_SQL   # the simplifying step and this one. The statement takes no values, so a % would be read as text


def test_an_address_table_that_differs_from_company_search_stops_the_run_before_the_swap(tmp_path):
    # Each answer is (address rows, company rows, only in the address table, only in company_search).
    for answer, message in (
        ((2, 3, 0, 1), "0 are only in company_search_addresses and 1 are only in company_search"),   # a company the search by address could never find
        ((3, 3, 1, 1), "1 are only in company_search_addresses and 1 are only in company_search"),   # a number the app could not show
        ((4, 3, 0, 0), "company_search_addresses has 4 rows and company_search has 3"),              # the same numbers, one of them twice
        ((3, 3, 0, 1), "0 are only in company_search_addresses and 1 are only in company_search"),   # equal counts: a number twice hides a missing company
    ):
        a_full_export(tmp_path)
        conn = FakeConnection(addresses_check=answer)
        with pytest.raises(ExportError, match=message):
            load(conn, tmp_path)
        assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]   # no transaction was opened, and no table was given a live name
        assert conn.log[-len(TABLES) - 2:] == [f"drop table if exists {table.name}_new" for table in TABLES + (NAMES, ADDRESSES)]   # the name table goes too
        assert not [s for s in conn.log if s.startswith("create index")]


def run_addresses_check(addresses, companies):
    """Run ADDRESSES_CHECK_SQL, the loader's own text, in SQLite against two small invented tables."""
    db = sqlite3.connect(":memory:")
    db.execute("create table company_search_addresses_new (document_number text, house_number text, street_words text)")
    db.execute("create table company_search_new (document_number text primary key)")
    db.executemany("insert into company_search_addresses_new values (?, ?, ?)", addresses)
    db.executemany("insert into company_search_new values (?)", [(number,) for number in companies])
    return db.execute(ADDRESSES_CHECK_SQL).fetchone()


def test_the_check_sees_every_way_the_address_table_can_differ_from_company_search():
    rows = [("T1", "12", "INVENTED WAY"), ("T2", "34", "MADE UP RD"), ("T3", None, "")]   # T3 has no house number, and still has its row
    companies = ["T1", "T2", "T3"]
    assert run_addresses_check(rows, companies) == (3, 3, 0, 0)           # the same companies
    assert run_addresses_check(rows[:2], companies) == (2, 3, 0, 1)       # T3 is missing: a company with no house number must keep its row
    assert run_addresses_check(rows + [("T9", "56", "NOWHERE LN")], companies) == (4, 3, 1, 0)   # T9 is in the address table only
    assert run_addresses_check(rows + [rows[0]], companies) == (4, 3, 0, 0)   # T1 twice and nothing missing: only the row counts show it
    assert run_addresses_check(rows[:2] + [rows[0]], companies) == (3, 3, 0, 1)   # T1 twice in place of T3: only the last number shows it


def test_the_address_table_is_never_read_from_a_file_and_holds_only_a_number_a_house_number_and_street_words():
    assert ADDRESSES not in TABLES                                        # so no export file and no exported count is expected for it
    assert [name for name, _ in ADDRESSES.columns] == ["document_number", "house_number", "street_words"]   # no name, no status, nothing a page states
    assert index_statements(ADDRESSES) == ["create index company_search_addresses_new_house_number on company_search_addresses_new (house_number)"]
    assert "house_number text," in create_statement(ADDRESSES)            # the house number may be empty: an address such as PO BOX 12 has none


# --- The trade names (leg F2) ---------------------------------------------------------------

def test_the_trade_names_table_keeps_the_marts_grain_and_refuses_a_status_nobody_defined():
    statement = create_statement(BY_NAME["company_trade_names"])
    assert "constraint company_trade_names_new_pkey primary key (document_number, registration_number)" in statement   # one row per company per registration
    assert "constraint company_trade_names_new_check check (status in ('active', 'cancelled', 'expired') and " in statement
    assert [name for name, _ in BY_NAME["company_trade_names"].columns] == [    # the mart's thirteen columns, in the order script 28 writes them (leg F3, rule P1, and leg J1)
        "document_number", "trade_name", "registration_number", "status", "filed_date", "expiration_date",
        "source_url", "fetched_at", "fetched_at_is_approximate",
        "registration_county", "mailing_city", "mailing_zip", "linked_by_document_number",
    ]
    assert dict(BY_NAME["company_trade_names"].columns)["linked_by_document_number"] == "boolean not null"   # a report must know which kind of link it reads
    assert not [name for name, _ in BY_NAME["company_trade_names"].columns if "owner" in name or "address" in name or "street" in name]   # no owner of a trade name is in the table, and no street line


def test_the_narrow_trade_names_table_is_built_from_the_loaded_trade_names_checked_and_swapped_with_the_rest(tmp_path):
    a_full_export(tmp_path)
    conn = FakeConnection()
    result = load(conn, tmp_path)
    assert result["trade_names"] == {"rows": 4, "active_rows": 4, "only_in_narrow": 0, "only_in_trade_names": 0, "without_a_company": 0}
    begin, commit = conn.log.index("BEGIN"), conn.log.index("COMMIT")
    before, inside = conn.log[:begin], conn.log[begin + 1:commit]
    fill, check = before.index(TRADE_NAMES_FILL_SQL), before.index(TRADE_NAMES_CHECK_SQL)
    assert before.index("select count(*) from company_trade_names_new") < fill < check   # filled after the trade names are loaded and counted, then checked
    assert check < before.index(index_statements(TRADE_NAMES)[0])         # the index is only built on a table that passed the check
    assert all(statement in inside for statement in swap_statements(TRADE_NAMES))   # and it goes live in the same transaction as everything else
    assert all(statement in inside for statement in swap_statements(BY_NAME["company_trade_names"]))


def test_the_statement_that_fills_the_narrow_trade_names_table_is_pinned_word_for_word():
    # The statement decides WHICH trade names the search can find, so a change to it is a change to the search.
    assert TRADE_NAMES_FILL_SQL == (
        "insert into company_search_trade_names_new (document_number, registration_number, name_key, expiration_date) "
        "select document_number, registration_number, name_key, expiration_date from ("
        "select document_number, registration_number, "
        "trim(regexp_replace(upper(trade_name), '[^A-Z0-9]+', ' ', 'g')) as name_key, expiration_date "
        "from company_trade_names_new "                                   # from the copy being loaded, never from the live table
        "where status = 'active' and expiration_date is not null) as simplified "   # a cancelled or expired name is never searched
        'order by name_key collate "C", document_number, registration_number'
    )


def test_the_loader_simplifies_a_trade_name_with_the_very_pattern_the_search_uses():
    # The narrow table is filled in SQL and ranked in Python. If the two simplified a name differently, a trade name
    # could be stored under one text and looked for under another, and no test would notice, because none runs SQL.
    from datum.search import NAME_KEY_PATTERN, name_key                   # the Python side of the same rule
    assert f"trim(regexp_replace(upper(trade_name), '{NAME_KEY_PATTERN}', ' ', 'g')) as name_key" in TRADE_NAMES_FILL_SQL
    assert name_key("Sunny's Subs & Salads, #2") == "SUNNY S SUBS SALADS 2"   # and what that pattern does in Python: capitals, and one space for each run of anything else


def test_a_narrow_trade_names_table_that_is_wrong_stops_the_run_before_the_swap(tmp_path):
    # Each answer is (narrow rows, active trade names, only in the narrow table, only in company_trade_names, trade names with no company).
    for answer, message in (
        ((3, 4, 0, 1, 0), "0 are only in company_search_trade_names and 1 are only in company_trade_names"),   # an active trade name the search could never find
        ((4, 4, 1, 1, 0), "1 are only in company_search_trade_names and 1 are only in company_trade_names"),   # a cancelled name the search would find
        ((4, 4, 1, 0, 0), "1 are only in company_search_trade_names and 0 are only in company_trade_names"),   # the counts agree, and one narrow row is not an active trade name:
                                                                                                               # only the third number can stop this run
        ((4, 4, 0, 1, 0), "0 are only in company_search_trade_names and 1 are only in company_trade_names"),   # the counts agree, and one active trade name has no narrow row:
                                                                                                               # only the fourth number can stop this one
        ((5, 4, 0, 0, 0), "company_search_trade_names has 5 rows and company_trade_names has 4 active ones"),  # a registration twice
        ((4, 4, 0, 0, 2), "2 trade names belong to a company that company_search does not hold"),              # a search result that leads to no company
    ):
        a_full_export(tmp_path)
        conn = FakeConnection(trade_names_check=answer)
        with pytest.raises(ExportError, match=message):
            load(conn, tmp_path)
        assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]   # no transaction was opened, and no table was given a live name
        assert conn.log[-len(TABLES) - 3:] == [f"drop table if exists {table.name}_new" for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES)]
        assert not [s for s in conn.log if s.startswith("create index")]  # no index was built on tables that are about to be dropped


def run_trade_names_check(narrow, trade_names, companies):
    """Run TRADE_NAMES_CHECK_SQL, the loader's own text, in SQLite against three small invented tables."""
    db = sqlite3.connect(":memory:")
    db.execute("create table company_search_trade_names_new (document_number text, registration_number text, name_key text, expiration_date text)")
    db.execute("create table company_trade_names_new (document_number text, registration_number text, status text, expiration_date text)")
    db.execute("create table company_search_new (document_number text primary key)")
    db.executemany("insert into company_search_trade_names_new values (?, ?, ?, ?)", narrow)
    db.executemany("insert into company_trade_names_new values (?, ?, ?, ?)", trade_names)
    db.executemany("insert into company_search_new values (?)", [(number,) for number in companies])
    return db.execute(TRADE_NAMES_CHECK_SQL).fetchone()


def test_the_check_sees_every_way_the_narrow_trade_names_table_can_be_wrong():
    trade_names = [
        ("T1", "X1", "active", "2031-12-31"), ("T1", "X2", "active", "2030-12-31"),   # one company, two active trade names
        ("T2", "X3", "cancelled", "2031-12-31"),                                      # cancelled: never in the narrow table
        ("T2", "X4", "active", None),                                                 # active with no expiration date: never in the narrow table
    ]
    narrow = [("T1", "X1", "INVENTED COFFEE", "2031-12-31"), ("T1", "X2", "INVENTED BAKERY", "2030-12-31")]
    companies = ["T1", "T2"]
    assert run_trade_names_check(narrow, trade_names, companies) == (2, 2, 0, 0, 0)   # exactly the active ones with a date, and every company is held
    assert run_trade_names_check(narrow[:1], trade_names, companies) == (1, 2, 0, 1, 0)   # X2 is missing from the narrow table
    assert run_trade_names_check(narrow + [("T2", "X3", "INVENTED TIRES", "2031-12-31")], trade_names, companies) == (3, 2, 1, 0, 0)   # the cancelled name got in
    assert run_trade_names_check(narrow + [("T2", "X4", "INVENTED BOOKS", "2031-12-31")], trade_names, companies) == (3, 2, 1, 0, 0)   # the name with no date got in
    assert run_trade_names_check(narrow + [narrow[0]], trade_names, companies) == (3, 2, 0, 0, 0)   # X1 twice and nothing missing: only the row counts show it
    assert run_trade_names_check([narrow[0], ("T1", "X2", "INVENTED BAKERY", "2029-12-31")], trade_names, companies) == (2, 2, 1, 0, 0)   # the right registration with another expiration date
    assert run_trade_names_check(narrow, trade_names, ["T1"]) == (2, 2, 0, 0, 2)      # T2 is not a company the app holds: both its trade names are counted, whatever their status


def test_the_narrow_trade_names_table_is_never_read_from_a_file_and_states_nothing():
    assert TRADE_NAMES not in TABLES                                      # so no export file and no exported count is expected for it
    assert [name for name, _ in TRADE_NAMES.columns] == ["document_number", "registration_number", "name_key", "expiration_date"]   # no status, no source: nothing a page states
    assert index_statements(TRADE_NAMES) == ["create index company_search_trade_names_new_name_key_trgm on company_search_trade_names_new using gin (name_key gin_trgm_ops)"]


# --- A trade name's place, and the load of the trade names alone (leg F3) --------------------

def test_the_three_place_columns_may_be_empty_and_an_empty_field_arrives_as_null(tmp_path):
    definitions = dict(BY_NAME["company_trade_names"].columns)
    for column in ("registration_county", "mailing_city", "mailing_zip"):
        assert definitions[column] == "text"                               # no "not null": a registration with no county, or a mailing address outside Florida, has none
    path = write_export(tmp_path, "company_trade_names", [a_row("company_trade_names", 1)])
    conn = FakeConnection()
    conn.execute(create_statement(BY_NAME["company_trade_names"]))
    from datum.load_postgres import copy_file
    copy_file(conn, path, BY_NAME["company_trade_names"])
    # The whole statement is pinned. In Postgres's csv format an unquoted empty field is read as NULL and a quoted one ("")
    # as an empty text. The export writes a NULL as nothing at all (script 23's file format, NULL_IF = ()), so a missing county,
    # city or zip code arrives as NULL. A "null '...'" or "force_not_null" option here would change that, and this line would fail.
    assert conn.log[-1] == ("copy company_trade_names_new (document_number, trade_name, registration_number, status, filed_date, expiration_date, "
                            "source_url, fetched_at, fetched_at_is_approximate, registration_county, mailing_city, mailing_zip, linked_by_document_number) "
                            "from stdin with (format csv, header true)")


def test_postgres_itself_refuses_a_zip_code_that_is_not_five_digits():
    statement = create_statement(BY_NAME["company_trade_names"])
    assert ("constraint company_trade_names_new_check check (status in ('active', 'cancelled', 'expired') "
            "and (mailing_zip is null or mailing_zip ~ '^[0-9]{5}$'))") in statement
    # No test here opens Postgres, so the pattern is taken out of the CHECK and run in Python. It uses only what both read
    # the same way: ^, $, a class of digits and a count.
    pattern = re.search(r"mailing_zip ~ '([^']+)'", statement).group(1)
    assert re.search(pattern, "99990")
    for refused in ("9999", "999901", "99990-1234", "AB999", "9999O", " 99990", ""):   # four digits, six, nine with a hyphen, letters, a letter O, a space in front, an empty text
        assert not re.search(pattern, refused), refused


def a_trade_names_export(export_dir, counts=None):
    """An export that holds the trade names and the counts file and no other table's files, as script 27 downloads it."""
    write_export(export_dir, "company_trade_names", [a_row("company_trade_names", n) for n in range(4)])
    write_counts(export_dir, counts or FULL_COUNTS)


OTHER_TABLES = ("company_search_names", "company_search_addresses", "company_flags", "company_possible_matches", "source_coverage")


def test_a_load_of_the_trade_names_alone_replaces_two_tables_in_one_transaction_and_touches_no_other(tmp_path):
    a_trade_names_export(tmp_path)                                         # the other four tables have no file on disk, and none is needed
    conn = FakeConnection()
    result = load_trade_names_only(conn, tmp_path)
    assert result["loaded"] == {"company_trade_names": 4} and result["expected"] == {"company_trade_names": 4}
    assert result["trade_names"] == {"rows": 4, "active_rows": 4, "only_in_narrow": 0, "only_in_trade_names": 0, "without_a_company": 0}
    begin, commit = conn.log.index("BEGIN"), conn.log.index("COMMIT")
    before, inside, after = conn.log[:begin], conn.log[begin + 1:commit], conn.log[commit + 1:]
    assert after == []                                                     # the swap is the last thing that happens
    assert inside == swap_statements(BY_NAME["company_trade_names"]) + swap_statements(TRADE_NAMES)   # both tables, and nothing else, inside the one transaction
    assert not [s for s in before if " rename " in s or s.startswith("drop table if exists") and not s.endswith("_new")]   # before it, only temporary tables are touched
    fill, check = before.index(TRADE_NAMES_FILL_SQL), before.index(TRADE_NAMES_ONLY_CHECK_SQL)
    assert before.index("select count(*) from company_trade_names_new") < fill < check < before.index(index_statements(TRADE_NAMES)[0])
    for statement in conn.log:                                             # no statement names a table this load does not replace ...
        assert not [name for name in OTHER_TABLES if name in statement], statement
        mentions_companies = re.search(r"company_search(?!_trade_names)", statement)   # company_search itself, and not the narrow table whose name begins with it
        assert not mentions_companies or statement == TRADE_NAMES_ONLY_CHECK_SQL, statement   # ... except the check, which only READS the live company_search
    assert "company_search_new" not in TRADE_NAMES_ONLY_CHECK_SQL          # no copy of the companies is being loaded, so the check must not look for one
    assert " from company_search c where" in TRADE_NAMES_ONLY_CHECK_SQL and TRADE_NAMES_ONLY_CHECK_SQL.lstrip().startswith("select")


def test_a_load_of_the_trade_names_alone_stops_before_the_swap_when_anything_is_wrong(tmp_path):
    a_trade_names_export(tmp_path, counts=FULL_COUNTS | {"company_trade_names": 9})
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_trade_names: loaded 4, Snowflake exported 9"):
        load_trade_names_only(conn, tmp_path)                              # the row count is not Snowflake's
    assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]
    assert conn.log[-1] == "drop table if exists company_trade_names_new"  # the half-loaded copy is removed

    for answer, message in (                                               # (narrow rows, active trade names, only in the narrow table, only in company_trade_names, with no company)
        ((3, 4, 0, 1, 0), "0 are only in company_search_trade_names and 1 are only in company_trade_names"),
        ((4, 4, 1, 0, 0), "1 are only in company_search_trade_names and 0 are only in company_trade_names"),   # the counts agree: only the third number can stop this run
        ((4, 4, 0, 1, 0), "0 are only in company_search_trade_names and 1 are only in company_trade_names"),   # the counts agree: only the fourth number can stop this one
        ((5, 4, 0, 0, 0), "company_search_trade_names has 5 rows and company_trade_names has 4 active ones"),
        ((4, 4, 0, 0, 2), "2 trade names belong to a company that company_search does not hold"),   # read from the LIVE company_search
    ):
        a_trade_names_export(tmp_path)
        conn = FakeConnection(trade_names_check=answer)
        with pytest.raises(ExportError, match=message):
            load_trade_names_only(conn, tmp_path)
        assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]
        assert conn.log[-2:] == ["drop table if exists company_trade_names_new", "drop table if exists company_search_trade_names_new"]
        assert not [s for s in conn.log if s.startswith("create index")]


def test_a_load_of_the_trade_names_alone_refuses_a_nine_column_file_of_script_26_before_the_database_is_touched(tmp_path):
    nine = [name.upper() for name, _ in BY_NAME["company_trade_names"].columns][:9]
    a_full_export(tmp_path)                                               # every table's files, so that the full load gets as far as this table's header
    write_export(tmp_path, "company_trade_names", [], header=nine)        # what script 26 wrote before leg F3, in place of the twelve-column file
    for run in (load_trade_names_only, load):
        conn = FakeConnection()
        with pytest.raises(ExportError, match="the header is"):
            run(conn, tmp_path)
        assert conn.log == []
    write_export(tmp_path, "company_trade_names", [], header=nine + ["REGISTRATION_COUNTY", "MAILING_CITY", "MAILING_ZIP", "ADDRESS_1"])   # a wrong thirteenth column
    conn = FakeConnection()
    with pytest.raises(ExportError, match="the header is"):
        load_trade_names_only(conn, tmp_path)
    assert conn.log == []
    write_export(tmp_path, "company_trade_names", [], header=nine + ["REGISTRATION_COUNTY", "MAILING_CITY", "MAILING_ZIP"])   # leg J1: what script 27 writes
    for run in (load_trade_names_only, load):
        conn = FakeConnection()
        with pytest.raises(ExportError, match="the header is"):
            run(conn, tmp_path)                                           # a file without linked_by_document_number could not tell a report which names to show
        assert conn.log == []


def test_the_check_of_a_load_of_the_trade_names_alone_counts_against_the_live_companies():
    db = sqlite3.connect(":memory:")                                      # the loader's own text, run in SQLite against small invented tables
    db.execute("create table company_search_trade_names_new (document_number text, registration_number text, name_key text, expiration_date text)")
    db.execute("create table company_trade_names_new (document_number text, registration_number text, status text, expiration_date text)")
    db.execute("create table company_search (document_number text primary key)")   # the LIVE table: there is no company_search_new here at all
    db.executemany("insert into company_trade_names_new values (?, ?, ?, ?)", [("T1", "X1", "active", "2031-12-31"), ("T9", "X2", "active", "2031-12-31")])
    db.executemany("insert into company_search_trade_names_new values (?, ?, ?, ?)", [("T1", "X1", "INVENTED COFFEE", "2031-12-31"), ("T9", "X2", "INVENTED TIRES", "2031-12-31")])
    db.execute("insert into company_search values ('T1')")
    assert db.execute(TRADE_NAMES_ONLY_CHECK_SQL).fetchone() == (2, 2, 0, 0, 1)   # T9 is not a company the app holds today
    db.execute("insert into company_search values ('T9')")
    assert db.execute(TRADE_NAMES_ONLY_CHECK_SQL).fetchone() == (2, 2, 0, 0, 0)


def test_the_flag_runs_the_load_of_the_trade_names_alone_and_no_flag_runs_the_full_load(monkeypatch):
    # The flag exists so that a full load, which writes a second copy of every table, does NOT run. If the one line that
    # chooses between the two were turned around, every other test here would still pass, so this one pins it.
    import sys
    import types

    from datum import load_postgres

    class Connection:                                                     # what psycopg.connect() hands back: something a `with` can open and close
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setitem(sys.modules, "psycopg", types.SimpleNamespace(connect=lambda dsn, autocommit: Connection()))   # no driver is loaded and no database is opened
    ran = []

    def stand_in(name):
        def run(conn, *rest):
            ran.append(name)
            raise ExportError("stopped by the test")                      # so main() goes no further than the choice
        return run

    monkeypatch.setattr(load_postgres, "load", stand_in("every table"))
    monkeypatch.setattr(load_postgres, "load_trade_names_only", stand_in("the trade names alone"))
    monkeypatch.setattr(load_postgres, "load_licenses_only", stand_in("the licenses alone"))
    assert load_postgres.main(["--only-trade-names"]) == 1 and ran == ["the trade names alone"]
    assert load_postgres.main([]) == 1 and ran == ["the trade names alone", "every table"]
    assert load_postgres.main(["--only-licenses"]) == 1 and ran[2:] == ["the licenses alone"]   # leg K1: the third way to run
    monkeypatch.setattr(load_postgres, "load_places_only", stand_in("the sites alone"))
    assert load_postgres.main(["--only-places"]) == 1 and ran[3:] == ["the sites alone"]       # leg N2: the fourth
    for two in (["--only-trade-names", "--only-places"], ["--only-licenses", "--only-places"]):
        with pytest.raises(SystemExit):
            load_postgres.main(two)
    with pytest.raises(SystemExit):                                       # both flags: argparse stops the run with its usage text, and nothing is loaded
        load_postgres.main(["--only-trade-names", "--only-licenses"])
    assert len(ran) == 4


# --- Leg K1: the sixth table, company_licenses --------------------------------------------------

LICENSE_COLUMNS = ["document_number", "license_number", "occupation_code", "license_type", "license_status", "expiration_date",
                   "source", "source_url", "citation", "source_file", "fetched_at", "fetched_at_is_approximate"]


def test_the_licenses_table_holds_twelve_columns_no_name_and_one_status():
    table = BY_NAME["company_licenses"]
    assert [name for name, _ in table.columns] == LICENSE_COLUMNS         # the list script 29 writes, in its order. No holder's name, no business name, no address
    assert not [name for name in LICENSE_COLUMNS if "name" in name or "address" in name or "city" in name or "zip" in name]
    created = create_statement(table)
    assert "constraint company_licenses_new_pkey primary key (document_number, license_number)" in created   # the mart's grain
    # Ruling R12: a license on probation or suspended never reaches a page. The mart leaves those out, and writes no status for a
    # record that is not current and active, so NOT NULL (below) refuses a row that got past it. The CHECK refuses other words.
    assert "constraint company_licenses_new_check check (license_status = 'current, active' and source = 'dbpr')" in created
    definitions = dict(table.columns)
    assert definitions["license_type"] == "text" and definitions["expiration_date"] == "date"   # the two a record may lack: a code with no words, and a license with no date
    for required in ("document_number", "license_number", "occupation_code", "license_status", "source", "citation"):
        assert definitions[required] == "text not null", required


def test_a_full_load_checks_that_every_license_has_a_company_before_anything_is_swapped(tmp_path):
    a_full_export(tmp_path)
    conn = FakeConnection()
    result = load(conn, tmp_path)
    assert result["loaded"]["company_licenses"] == 2 and result["expected"]["company_licenses"] == 2
    begin = conn.log.index("BEGIN")
    assert conn.log.index("select count(*) from company_licenses_new") < conn.log.index(LICENSES_CHECK_SQL) < begin
    assert not [s for s in conn.log[:conn.log.index(LICENSES_CHECK_SQL)] if s.startswith("create index")]   # the check comes before any index is built
    assert set(swap_statements(BY_NAME["company_licenses"])) <= set(conn.log[begin:])   # and the table is swapped in with the rest, inside the one transaction
    assert "company_search_new" in LICENSES_CHECK_SQL                     # a full load compares with the companies it has just loaded

    a_full_export(tmp_path)
    conn = FakeConnection(licenses_check=3)
    with pytest.raises(ExportError, match="3 rows of company_licenses belong to a company that company_search does not hold, nothing was swapped in"):
        load(conn, tmp_path)
    assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]
    assert "drop table if exists company_licenses_new" in conn.log[conn.log.index(LICENSES_CHECK_SQL):]   # the half-loaded copies are removed
    assert not [s for s in conn.log if s.startswith("create index")]


def test_the_license_check_counts_the_licenses_whose_company_the_app_does_not_hold():
    db = sqlite3.connect(":memory:")                                      # the loader's own text, run in SQLite against small invented tables
    db.execute("create table company_licenses_new (document_number text, license_number text)")
    db.execute("create table company_search (document_number text primary key)")       # the LIVE table, which a load of the licenses alone reads
    db.execute("create table company_search_new (document_number text primary key)")   # the copy a full load has just loaded
    db.executemany("insert into company_licenses_new values (?, ?)", [("T1", "CCC0000001"), ("T1", "CGC0000002"), ("T9", "CAC0000003")])
    db.execute("insert into company_search values ('T1')")
    db.executemany("insert into company_search_new values (?)", [("T1",), ("T9",)])
    assert db.execute(LICENSES_ONLY_CHECK_SQL).fetchone() == (1,)         # T9 is not a company the app holds today
    assert db.execute(LICENSES_CHECK_SQL).fetchone() == (0,)              # and it is one of the companies being loaded
    db.execute("insert into company_search values ('T9')")
    assert db.execute(LICENSES_ONLY_CHECK_SQL).fetchone() == (0,)
    assert "company_search_new" not in LICENSES_ONLY_CHECK_SQL            # no copy of the companies is being loaded, so the check must not look for one


def a_licenses_export(export_dir, counts=None):
    """An export that holds the licenses and the counts file and no other table's files, as script 29 downloads it."""
    write_export(export_dir, "company_licenses", [a_row("company_licenses", n) for n in range(2)])
    write_counts(export_dir, counts or FULL_COUNTS)


def test_a_load_of_the_licenses_alone_replaces_one_table_in_one_transaction_and_touches_no_other(tmp_path):
    a_licenses_export(tmp_path)                                           # the other five tables have no file on disk, and none is needed
    conn = FakeConnection()
    result = load_licenses_only(conn, tmp_path)
    assert result == {"expected": {"company_licenses": 2}, "loaded": {"company_licenses": 2}, "index_seconds": {}}
    begin, commit = conn.log.index("BEGIN"), conn.log.index("COMMIT")
    before, inside, after = conn.log[:begin], conn.log[begin + 1:commit], conn.log[commit + 1:]
    assert after == [] and inside == swap_statements(BY_NAME["company_licenses"])   # the swap is the last thing, and it is this one table's
    assert not [s for s in before if " rename " in s or s.startswith("drop table if exists") and not s.endswith("_new")]   # before it, only the temporary table is touched
    assert before.index("select count(*) from company_licenses_new") < before.index(LICENSES_ONLY_CHECK_SQL)
    for statement in conn.log:                                            # no statement names another table, except the check, which only READS the live company_search
        assert not [name for name in OTHER_TABLES + ("company_trade_names", "company_search_trade_names") if name in statement], statement
        assert "company_search" not in statement or statement == LICENSES_ONLY_CHECK_SQL, statement
    # The counts file of this load needs the licenses' count and no other table's.
    write_counts(tmp_path, {"company_licenses": 2})
    assert load_licenses_only(FakeConnection(), tmp_path)["loaded"] == {"company_licenses": 2}


def test_a_load_of_the_licenses_alone_stops_before_the_swap_when_anything_is_wrong(tmp_path):
    a_licenses_export(tmp_path, counts=FULL_COUNTS | {"company_licenses": 9})
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_licenses: loaded 2, Snowflake exported 9"):
        load_licenses_only(conn, tmp_path)                                # the row count is not Snowflake's
    assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]
    assert conn.log[-1] == "drop table if exists company_licenses_new"    # the half-loaded copy is removed

    a_licenses_export(tmp_path)
    conn = FakeConnection(licenses_check=1)
    with pytest.raises(ExportError, match="1 rows of company_licenses belong to a company that company_search does not hold, nothing was swapped in"):
        load_licenses_only(conn, tmp_path)                                # a license of a company the app does not hold
    assert "BEGIN" not in conn.log and not [s for s in conn.log if " rename " in s]
    assert conn.log[-1] == "drop table if exists company_licenses_new"

    write_export(tmp_path, "company_licenses", [], header=[name.upper() for name in LICENSE_COLUMNS] + ["LICENSEE_NAME"])   # a file that carries a name
    for run in (load_licenses_only, load):
        if run is load:
            a_full_export(tmp_path)                                       # every table's files, so that the full load gets as far as this table's header
            write_export(tmp_path, "company_licenses", [], header=[name.upper() for name in LICENSE_COLUMNS] + ["LICENSEE_NAME"])
        conn = FakeConnection()
        with pytest.raises(ExportError, match="the header is"):
            run(conn, tmp_path)
        assert conn.log == []                                             # refused before the database is touched

    for path in (tmp_path / "company_licenses").iterdir():                # the counts say two rows and no file arrived
        path.unlink()
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_licenses: Snowflake exported 2 rows and no file is on disk"):
        load_licenses_only(conn, tmp_path)
    assert conn.log == []

    write_counts(tmp_path, {name: count for name, count in FULL_COUNTS.items() if name != "company_licenses"})   # the five-row file script 28 writes
    with pytest.raises(ExportError, match="no count for: company_licenses"):
        load_licenses_only(FakeConnection(), tmp_path)


def test_a_load_of_the_trade_names_alone_needs_no_count_for_the_licenses(tmp_path):
    # Script 28 writes the counts file with five rows. After leg K1 the loader knows six tables, and a load of the trade
    # names alone must still run from that file. The full load must not: it would swap in a table nobody counted.
    five = {name: count for name, count in FULL_COUNTS.items() if name != "company_licenses"}
    a_trade_names_export(tmp_path, counts=five)
    assert load_trade_names_only(FakeConnection(), tmp_path)["loaded"] == {"company_trade_names": 4}
    a_full_export(tmp_path, counts=five)
    conn = FakeConnection()
    with pytest.raises(ExportError, match="no count for: company_licenses"):
        load(conn, tmp_path)
    assert conn.log == []



def test_a_failed_license_check_in_a_full_load_removes_every_temporary_copy(tmp_path):
    a_full_export(tmp_path)
    conn = FakeConnection(licenses_check=3)
    with pytest.raises(ExportError):
        load(conn, tmp_path)
    after = conn.log[conn.log.index(LICENSES_CHECK_SQL) + 1:]             # everything the loader did after the check failed
    assert after == [f"drop table if exists {table.name}_new" for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES)]   # the three narrow copies too, and no swap


def test_a_load_of_the_licenses_alone_drops_a_left_over_copy_before_it_creates_the_table(tmp_path):
    # A COPY that Postgres refused leaves company_licenses_new behind. Without this first drop, every later run would stop on "already exists".
    a_licenses_export(tmp_path)
    conn = FakeConnection()
    load_licenses_only(conn, tmp_path)
    created = " ".join(create_statement(BY_NAME["company_licenses"]).split())
    assert conn.log.index("drop table if exists company_licenses_new") < conn.log.index(created)


def test_more_rows_than_snowflake_counted_also_stop_a_load_of_the_licenses_alone(tmp_path):
    a_licenses_export(tmp_path, counts=FULL_COUNTS | {"company_licenses": 1})   # two rows on disk, one counted: a file loaded twice looks like this
    conn = FakeConnection()
    with pytest.raises(ExportError, match="company_licenses: loaded 2, Snowflake exported 1"):
        load_licenses_only(conn, tmp_path)
    assert "BEGIN" not in conn.log


def test_the_command_runs_a_load_of_the_licenses_alone_to_its_end_and_prints_that_table_only(tmp_path, monkeypatch, capsys):
    # The other test of the flag stops the run early. This one lets main() finish, with a stand-in for the database, so the
    # lines that print the result are run: a load of the licenses alone has no narrow table to print.
    import sys
    import types

    from datum import load_postgres

    a_licenses_export(tmp_path)
    result = load_licenses_only(FakeConnection(), tmp_path)               # the real shape of what the one-table load returns

    class Answer:
        def fetchall(self):
            return []

        def fetchone(self):
            return ("1 MB",)

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, statement, params=None):
            return Answer()

    monkeypatch.setitem(sys.modules, "psycopg", types.SimpleNamespace(connect=lambda dsn, autocommit: Connection()))
    monkeypatch.setattr(load_postgres, "load_licenses_only", lambda conn: result)
    assert load_postgres.main(["--only-licenses"]) == 0
    out = capsys.readouterr().out
    assert "company_licenses" in out and "company_search_trade_names" not in out and "company_search_names" not in out


@pytest.mark.parametrize("answer, status", [((3, 3) * len(name_lookup.KINDS), 0), ((3, 3) + (2, 3) + (3, 3) * (len(name_lookup.KINDS) - 2), 1)])
@pytest.mark.parametrize("flag, table", [("--only-trade-names", "company_trade_names"), ("--only-places", "company_places")])
def test_a_load_of_one_table_builds_the_lookup_tables_again_and_says_which_are_live_when_that_fails(monkeypatch, capsys, flag, table, answer, status):
    # Fails if the lookup tables keep the old names without a word, or if a run that swapped a table in says that nothing was.
    import sys
    import types

    from datum import load_postgres

    class Connection(FakeConnection):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    conn = Connection(lookup_check=answer)
    monkeypatch.setitem(sys.modules, "psycopg", types.SimpleNamespace(connect=lambda dsn, autocommit: conn))
    monkeypatch.setattr(load_postgres, "sizes", lambda conn: [])
    loaded = {"expected": {table: 4}, "loaded": {table: 4}, "index_seconds": {}}
    monkeypatch.setattr(load_postgres, "load_trade_names_only", lambda conn: loaded)
    monkeypatch.setattr(load_postgres, "load_places_only", lambda conn: loaded)
    assert load_postgres.main([flag]) == status
    out, swapped = capsys.readouterr().out, "alter table company_name_places_new rename to company_name_places" in conn.log
    assert swapped == (status == 0) == ("3 of 3 trade names" in out)
    assert (f"{table} IS LOADED AND LIVE. The lookup tables are NOT" in out) == (status == 1) == ("2 trade names where the source has 3" in out)
    if status == 0:                                                       # somebody who stops the build by hand has to read it too
        monkeypatch.setattr(load_postgres, "load_name_lookup_only", lambda conn: (_ for _ in ()).throw(KeyboardInterrupt))
        with pytest.raises(KeyboardInterrupt):
            load_postgres.main([flag])
        assert f"{table} IS LOADED AND LIVE. The lookup tables are NOT" in capsys.readouterr().out


def test_script_23_writes_exactly_the_columns_of_the_companies_table_in_its_order():
    script = (REPO_ROOT / "snowflake" / "23_export_marts.sql").read_text(encoding="utf-8")
    unload = script[script.index("COPY INTO @datum.dev_marts.export_stage/company_search/"):]
    unload = re.sub("--.*", "", unload[:unload.index("FROM datum.dev_marts.company_search")])   # the comments hold commas
    unload = re.sub(r"TO_CHAR\(.*?\) AS", "", unload)
    written = [column.split()[-1] for column in unload[unload.index("SELECT") + len("SELECT"):].split(",")]
    assert written == [name for name, _ in BY_NAME["company_search"].columns]


# --- Leg N2: the seventh table, company_places ---------------------------------------------------

def test_script_31_writes_exactly_the_columns_of_the_sites_table_in_its_order():
    script = (REPO_ROOT / "snowflake" / "31_export_places.sql").read_text(encoding="utf-8")
    unload = script[script.index("COPY INTO @datum.dev_marts.export_stage/company_places/"):]
    unload = re.sub("--.*", "", unload[:unload.index("FROM datum.dev_marts.company_places")])   # the comments hold commas
    unload = re.sub(r"TO_CHAR\(.*?\) AS", "", unload)
    written = [column.split()[-1] for column in unload[unload.index("SELECT") + len("SELECT"):].split(",")]
    assert written == [name for name, _ in BY_NAME["company_places"].columns]
    counts = script[script.index("export_stage/export_counts/export_counts"):]
    assert re.findall(r"SELECT '(\w+)'", counts) == [table.name for table in TABLES]


def test_postgres_refuses_a_site_whose_company_is_not_confirmed_or_whose_zip_code_has_no_origin():
    check = BY_NAME["company_places"].check
    db = sqlite3.connect(":memory:")                                      # ~ is Postgres's own, so the pattern of the zip code is tried below and not here
    db.execute("create table p (link_status text, document_number text, source text, zip5 text, zip_from text, near_zip5 text, check (" + re.sub(r"(\w+) ~ '\^\[0-9\]\{5\}\$'", r"length(\1) = 5", check) + "))")
    insert = "insert into p (link_status, document_number, source, zip5, zip_from) values (?, ?, ?, ?, ?)"
    for row in (("CONFIRMED", "T1", "fdacs", "32259", "record"), ("AMBIGUOUS", None, "tax_roll", None, None), ("NO_MATCH", None, "fdacs", "32259", "same_address")):
        db.execute(insert, row)
    for row in (("AMBIGUOUS", "T1", "fdacs", None, None), ("CONFIRMED", None, "fdacs", None, None), ("CONFIRMED", "T1", "overture", None, None),
                ("NO_MATCH", None, "fdacs", "32259", None), ("NO_MATCH", None, "fdacs", None, "record")):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(insert, row)
    near = "insert into p (link_status, source, zip5, zip_from, near_zip5) values ('NO_MATCH', 'fdacs', ?, ?, ?)"
    db.execute(near, (None, None, "32259"))                               # a neighbor's ZIP code stands only where the site has none (ruling R36)
    for row in (("32259", "record", "32092"), (None, None, "3225")):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(near, row)
    pattern = re.search(r"zip5 ~ '(.*?)'\)", check).group(1)
    assert re.search(pattern, "32259") and not re.search(pattern, "3225") and not re.search(pattern, "322599") and "zip5 is null or" in check


def test_the_sites_check_counts_the_sites_whose_company_the_app_does_not_hold():
    db = sqlite3.connect(":memory:")
    db.execute("create table company_places_new (place_id text, document_number text)")
    db.execute("create table company_search (document_number text primary key)")
    db.execute("insert into company_search values ('T1')")
    db.executemany("insert into company_places_new values (?, ?)", [("a", "T1"), ("b", None), ("c", "T9")])   # a site without a company is fine
    assert db.execute(PLACES_ONLY_CHECK_SQL).fetchone() == (1,)
    assert "company_search_new" in PLACES_CHECK_SQL and "company_search_new" not in PLACES_ONLY_CHECK_SQL


def test_a_load_of_the_sites_alone_touches_no_other_table_and_builds_its_indexes_before_the_swap(tmp_path):
    write_export(tmp_path, "company_places", [a_row("company_places", n) for n in range(6)])
    write_counts(tmp_path, {"company_places": 6})
    conn = FakeConnection()
    result = load_places_only(conn, tmp_path)
    assert result["expected"] == result["loaded"] == {"company_places": 6} and len(result["index_seconds"]) == 5
    begin = conn.log.index("BEGIN")
    assert conn.log[begin + 1:-1] == swap_statements(BY_NAME["company_places"])
    built = [number for number, statement in enumerate(conn.log) if statement.startswith("create index")]
    assert len(built) == 5 and conn.log.index(PLACES_ONLY_CHECK_SQL) < built[0] and built[-1] < begin
    assert not [s for s in conn.log if "company_search" in s and s != PLACES_ONLY_CHECK_SQL]


@pytest.mark.parametrize("run", [load, load_places_only])
def test_a_site_of_an_unknown_company_stops_either_load_before_the_swap(tmp_path, run):
    a_full_export(tmp_path)
    conn = FakeConnection(places_check=1)
    with pytest.raises(ExportError, match="1 rows of company_places belong to a company that company_search does not hold, nothing was swapped in"):
        run(conn, tmp_path)
    assert "BEGIN" not in conn.log and conn.log[-1].startswith("drop table if exists")
    assert "drop table if exists company_places_new" in conn.log[max(conn.log.index(c) for c in (PLACES_CHECK_SQL, PLACES_ONLY_CHECK_SQL) if c in conn.log):]
