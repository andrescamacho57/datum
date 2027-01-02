"""refresh.py: bring every new daily file of the state into Snowflake, without a person (decision d39, step 5).

The nightly refresh takes each source through six steps: look, fetch, land, load, build and publish. This
module does the first four for the state's three daily sources: new companies, federal tax liens and trade
names. Building the tables and publishing them to the app come next, and nothing here touches either.

What one source goes through:
    1. look    list its folders on the state's file server, and count the rows of every file in the raw
               tables. A file that is on the server and has no row is new. A loaded file whose size no longer
               fits its rows, or is not the one of the day we fetched it, was changed by the state, and a
               person has to look at it. A day of liens with one of its four files missing waits, and so do
               the days after it.
    2. fetch   download the new files into a folder that is thrown away afterwards, and check every line's
               length. One bad file stops the whole source for this run, because a lien without its debtors
               would be worse than a lien that arrives a day later.
    3. land    put the files on their stages. A stage is a holding area for files in Snowflake.
    4. load    in ONE transaction: COPY exactly these files into the raw tables, count their rows there, and
               write one manifest row per file with the address it came from, the time in UTC, its size and
               its checksum (CLAUDE.md rule 3). Everything is taken back when a file has another number of
               rows in its table than it has lines.

The tables themselves say what is done. The disk can't, because the host starts every run with an empty one. A
stage can hold a file whose load was taken back, and the manifest can name a file that was only downloaded,
because the older programs write its row at the download. Only for an empty file, which has no row to
count, does the manifest say that it was loaded. A run that stopped anywhere is repeated by the next one, which
fetches the files again. One source that fails never stops the others.

What it does not see: a file that the state changes without changing its size. What it reports although nothing is
wrong: a file with both kinds of line ends, LF and CRLF. None has come yet, and allowing for it would hide a file
that grew by one line. Never start it twice at once.

Run from ~/datum with the project's virtual environment active:
    PYTHONPATH=src python -m datum.refresh look      # which files are new. Changes nothing, and wakes the warehouse for a few small questions
    PYTHONPATH=src python -m datum.refresh run       # all four steps
It ends with 1 when a source failed.

On Railway it connects with the refresh's own login, and on the Mac with the "datum" connection (refresh_login.py).
"""

import re
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import paramiko

from datum import sunbiz_cor, sunbiz_fic, sunbiz_flr
from datum.manifest import FetchRecord, record_fetch
from datum.refresh_login import connection_settings

MANIFEST_TABLE = "datum.raw.fetch_manifest"                # snowflake/18_fetch_manifest.sql
TRIES = 3                                                  # for a server that does not answer, or hangs up
WAIT_SECONDS = 60                                          # between two tries
PAUSE_SECONDS = 0.5                                        # between two files: one after another, and unhurried
NO_ANSWER = (OSError, EOFError, paramiko.SSHException)     # what paramiko raises when the server is the trouble

Say = Callable[[str], None]


class RefreshError(Exception):
    """A source can't go on in this run. The message holds no line of a file, because a line can name a person."""


@dataclass(frozen=True)
class Feed:
    """One folder of daily files, and where they go."""

    folder: str                             # on the state's file server
    file_name: re.Pattern                   # a daily file's whole name, which starts with its date
    line_length: int                        # characters in every line
    stage: str
    table: str                              # raw: line, source_file, loaded_at


@dataclass(frozen=True)
class Source:
    """Feeds that only make sense together, such as the liens and their debtors."""

    name: str                               # as in the fetch manifest
    since: date                             # the first daily file that can hold something the first full list doesn't
    feeds: tuple[Feed, ...]
    whole_days: bool = False                # the state sends a file to every feed on the same days, an empty one when it has nothing


def raw(name: str) -> dict[str, str]:
    return {"stage": f"@datum.raw.{name}_stage", "table": f"datum.raw.{name}"}


SOURCES = (
    Source(sunbiz_cor.SOURCE, sunbiz_cor.SNAPSHOT_DATE, (
        Feed(sunbiz_cor.DAILY_DIR, sunbiz_cor.DAILY_NAME, sunbiz_cor.LINE_LENGTH,
             stage="@datum.raw.sunbiz_stage", table="datum.raw.sunbiz_cor_daily"),   # snowflake/02_raw_layer.sql
    )),
    Source(sunbiz_flr.SOURCE, sunbiz_flr.SNAPSHOT_DATE, tuple(
        Feed(kind.remote_dir, re.compile(rf"\d{{8}}flr{kind.letter}\.txt"), kind.line_length, **raw(f"sunbiz_flr_{kind.name}"))
        for kind in sunbiz_flr.KINDS
    ), whole_days=True),                    # a lien without its debtor is on no company, and the events file sets the day a report calls covered
    Source(sunbiz_fic.SOURCE, sunbiz_fic.SNAPSHOT_DATE, tuple(
        Feed(kind.remote_dir, re.compile(rf"\d{{8}}{kind.suffix}\.txt"), kind.line_length, **raw(f"sunbiz_fic_{kind.name}"))
        for kind in sunbiz_fic.KINDS
    )),
)


def quoted(names: list[str]) -> str:
    """The names as they are on a stage, for a statement. They fit a strict pattern, so none can hold a quote."""
    return ", ".join(f"'{name}.gz'" for name in names)


class Warehouse:
    """The few things the refresh asks of Snowflake, over one connection of its own driver."""

    def __init__(self, connection):
        self.connection = connection

    def ask(self, statement: str, values: tuple = ()) -> list[tuple]:
        """Run one statement and return its rows. values fill its %s places."""
        with self.connection.cursor() as cursor:
            cursor.execute(statement, values or None)
            return cursor.fetchall()

    def rows_in(self, table: str, names: list[str] | None = None) -> dict[str, int]:
        """The rows of each file in a raw table: of all files, or of these. PUT added .gz to most names."""
        only = f" WHERE source_file IN ({quoted(names)})" if names else ""
        rows: Counter[str] = Counter()
        for name, count in self.ask(f"SELECT source_file, COUNT(*) FROM {table}{only} GROUP BY source_file"):
            rows[name.removesuffix(".gz")] += count        # a file loaded under both names counts twice, and so it shows
        return rows

    def in_manifest(self, source: str) -> dict[str, set[int]]:
        """Each file the manifest names, with its size in bytes at every download of it."""
        sizes: dict[str, set[int]] = {}
        for name, size in self.ask(f"SELECT file_name, size_bytes FROM {MANIFEST_TABLE} WHERE source = %s", (source,)):
            sizes.setdefault(name, set()).add(int(size))
        return sizes

    def put(self, path: Path, stage: str) -> None:
        """Upload one file, packed as .gz. It replaces a file that a run left there without loading it."""
        self.ask(f"PUT 'file://{path}' {stage} AUTO_COMPRESS=TRUE OVERWRITE=TRUE")

    def copy(self, feed: Feed, names: list[str]) -> dict[str, int]:
        """Load exactly these files, and return how many rows of each the table then holds."""
        self.ask(f"COPY INTO {feed.table} FROM (SELECT $1, METADATA$FILENAME, CURRENT_TIMESTAMP() FROM {feed.stage}) "
                 f"FILES = ({quoted(names)}) ON_ERROR = ABORT_STATEMENT")
        return self.rows_in(feed.table, names)

    def write_manifest(self, records: list[FetchRecord]) -> None:
        """One row per file. source_file says who wrote the row, where script 18 has the name of the file it read."""
        row = "(%s, %s, %s, %s, %s, %s, %s, 'datum.refresh', CURRENT_TIMESTAMP())"
        self.ask(f"INSERT INTO {MANIFEST_TABLE} VALUES {', '.join([row] * len(records))}", tuple(cell for record in records for cell in record.as_row()))


def file_date(name: str) -> date | None:
    try:
        return datetime.strptime(name[:8], "%Y%m%d").date()
    except ValueError:                      # eight digits that are no day
        return None


def compare(sftp, source: Source, warehouse: Warehouse) -> tuple[list[tuple[Feed, str]], list[str]]:
    """The files that the state has and we haven't loaded, oldest first, and what is wrong with the loaded ones."""
    in_manifest = warehouse.in_manifest(source.name)
    new, wrong = [], []
    feeds_of: dict[date, set[str]] = {}     # the folders that hold a file of each day, on the server or loaded
    for feed in source.feeds:
        listed = {entry.filename: entry.st_size for entry in sftp.listdir_attr(feed.folder)}
        daily = {name: file_date(name) for name in listed if feed.file_name.fullmatch(name)}
        if not any(daily.values()):         # a folder that moved looks like a quiet night otherwise
            raise RefreshError(f"no daily file among the {len(listed)} names in {feed.folder}")
        rows = warehouse.rows_in(feed.table)
        empty = [name for name, sizes in in_manifest.items() if 0 in sizes]       # loaded, and without a row to show for it
        for name in [*daily, *rows, *empty]:
            if feed.file_name.fullmatch(name) and (day := file_date(name)) and day >= source.since:
                feeds_of.setdefault(day, set()).add(feed.folder)
        for name in (name for name, day in daily.items() if day and day >= source.since):
            size, lines = listed[name], rows.get(name, 0)
            if lines == 0 and (size > 0 or name not in in_manifest):
                new.append((feed, name))
            elif size not in (lines * (feed.line_length + 1), lines * (feed.line_length + 2)):      # all lines end with LF, or all with CRLF
                wrong.append(f"{name} has {size} bytes on the server now, which are not the {lines} lines we loaded")
            elif name not in in_manifest:
                wrong.append(f"{name} is loaded and has no manifest row")
            elif (in_manifest[name] - {0} or {0}) != {size}:        # one more line can add as much as a second byte of line end for every line
                wrong.append(f"{name} has {size} bytes on the server now, and had {' or '.join(map(str, sorted(in_manifest[name])))} when we fetched it")
    wrong.sort()
    gaps = [day for day, folders in sorted(feeds_of.items()) if source.whole_days and len(folders) < len(source.feeds)]
    if gaps:                                # a later day would move the day a report calls covered past the gap
        new = [(feed, name) for feed, name in new if file_date(name) < gaps[0]]
        missing = ", ".join(feed.folder for feed in source.feeds if feed.folder not in feeds_of[gaps[0]])
        wrong.insert(0, f"no file of {gaps[0]} in {missing}, so no new file from that day on is loaded")
    return sorted(new, key=lambda pair: pair[1]), wrong


def fetch(sftp, source: Source, files: list[tuple[Feed, str]], folder: Path, pause: Callable[[float], None]) -> tuple[list[FetchRecord], dict[str, int]]:
    """Download the files and check them. Returns their manifest records, and the number of lines of each."""
    records, lines = [], {}
    for feed, name in files:
        path = folder / name
        sftp.get(f"{feed.folder}/{name}", str(path))       # paramiko compares the size with the server's
        records.append(record_fetch(source.name, path, f"sftp://{sunbiz_flr.HOST}/{feed.folder}/{name}", manifest_path=folder / "manifest.csv"))
        try:
            lines[name] = sunbiz_fic.inspect_file(path, feed.line_length).rows
        except sunbiz_fic.FicInspectionError as error:     # it names the file, the line's number and its length
            raise RefreshError(str(error)) from None
        pause(PAUSE_SECONDS)
    return records, lines


def load(source: Source, files: list[tuple[Feed, str]], records: list[FetchRecord], lines: dict[str, int], warehouse: Warehouse) -> None:
    """Load the files and write their manifest rows, all or nothing."""
    warehouse.ask("BEGIN")
    try:
        for feed in source.feeds:
            names = [name for its_feed, name in files if its_feed == feed]
            rows = warehouse.copy(feed, names) if names else {}
            for name in names:
                if rows.get(name, 0) != lines[name]:       # a file with no lines has no row to count
                    raise RefreshError(f"{name} has {lines[name]} lines and {rows.get(name, 0)} rows in its table")
        warehouse.write_manifest(records)
    except BaseException:                   # also when the time is up, which is no Exception
        warehouse.ask("ROLLBACK")
        raise
    warehouse.ask("COMMIT")


def bring_in(source: Source, connect: Callable, warehouse: Warehouse, only_look: bool, say: Say, pause: Callable[[float], None]) -> None:
    """Take one source through the four steps."""
    client = connect()
    try:
        sftp = client.open_sftp()
        sftp.get_channel().settimeout(sunbiz_flr.TIMEOUT_SECONDS)
        files, wrong = compare(sftp, source, warehouse)
        say(f"{source.name}: {len(files)} new file(s)" + (f", {files[0][1]} to {files[-1][1]}" if files else ""))
        if files and not only_look:
            with tempfile.TemporaryDirectory() as folder:
                records, lines = fetch(sftp, source, files, Path(folder), pause)
                for feed, name in files:
                    warehouse.put(Path(folder) / name, feed.stage)
            load(source, files, records, lines, warehouse)
            say(f"{source.name}: {sum(lines.values())} rows loaded")
    finally:
        client.close()
    if wrong:                               # last, because the new files are good. Loading a changed one again would double its rows
        raise RefreshError("; ".join(wrong[:5]) + (f"; and {len(wrong) - 5} more" if len(wrong) > 5 else ""))


def described(error: Exception) -> str:
    """An error for the log. Only our own messages are known to hold no line of a file."""
    return str(error) if isinstance(error, RefreshError) else type(error).__name__


def refresh(open_warehouse: Callable, connect: Callable = sunbiz_flr.connect, only_look: bool = False, sources: tuple[Source, ...] = SOURCES,
            say: Say = print, pause: Callable[[float], None] = time.sleep) -> list[str]:
    """Bring in every source, one after another. Returns the names of those that failed.

    Every try has a Snowflake connection of its own. Closing it takes back a transaction that is still open, so a
    ROLLBACK that fails can't leave half a source behind for the next one to commit.
    """
    failed = []
    for source in sources:
        for turn in range(1, TRIES + 1):
            try:
                with open_warehouse() as connection:
                    bring_in(source, connect, Warehouse(connection), only_look, say, pause)
                break
            except NO_ANSWER as error:
                say(f"{source.name}: no answer, try {turn} of {TRIES} ({described(error)})")
                if turn < TRIES:
                    pause(WAIT_SECONDS)
            except Exception as error:      # a second try would meet the same thing
                say(f"{source.name}: {described(error)}")
                failed.append(source.name)
                break
        else:                               # every try ended without an answer
            failed.append(source.name)
    say(f"FAILED: {', '.join(failed)}" if failed else "Looked, and changed nothing." if only_look else "Every source is up to date.")
    return failed


def main(argv: list[str]) -> int:
    if argv[1:] not in (["look"], ["run"]):
        print("usage: python -m datum.refresh look|run")
        return 2
    import snowflake.connector              # here, so that the tests don't need the driver

    settings = connection_settings()        # before the first source, so that a wrong key is one plain error

    def open_warehouse():
        return snowflake.connector.connect(**settings, autocommit=True)   # BEGIN opens the one transaction

    return 1 if refresh(open_warehouse, only_look=argv[1] == "look") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
