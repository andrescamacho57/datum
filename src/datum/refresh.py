"""refresh.py: bring every new daily file of the state into Snowflake, without a person (decision d39, step 5).

The nightly refresh takes each source through six steps: look, fetch, land, load, build and publish. This
module does the first four for the state's three daily sources: new companies, federal tax liens and trade
names. Building the tables and publishing them to the app come next, and nothing here touches either.

What one source goes through:
    1. look    list its folders on the state's file server, and the files that Snowflake's stages already
               hold. A stage is a holding area for files. What is on the server and not on a stage is new.
    2. fetch   download the new files into a folder that is thrown away afterwards, and check every line's
               length. One bad file stops the whole source for this run, because a lien without its debtors
               would be worse than a lien that arrives a day later.
    3. land    put the files on their stages, and before them one row per file in the fetch manifest: the
               address it came from, the time in UTC, its size and its checksum (CLAUDE.md rule 3).
    4. load    COPY the stages into the raw tables, all tables of the source in one transaction. It is taken
               back when a file brings another number of rows than it has lines.

Why the stages decide what is new, and not the disk: the host starts every run with an empty disk. Listing a
stage needs no warehouse, so looking costs no credits.

Every step can be repeated. A run that stopped halfway is finished by the next one: a file that is on its
stage is not fetched again, and COPY loads each file once. One source that fails never stops the others.

Run from ~/datum with the project's virtual environment active:
    PYTHONPATH=src python -m datum.refresh look      # which files are new. Changes nothing
    PYTHONPATH=src python -m datum.refresh run       # all four steps
It ends with 1 when a source failed.

The connection comes from the "datum" entry of the Snowflake command-line program's own settings, which the
driver reads by itself, so no key passes through this code.
"""

import re
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import paramiko

from datum import sunbiz_cor, sunbiz_fic, sunbiz_flr
from datum.manifest import MANIFEST_PATH, record_fetch

MANIFEST_STAGE = "@datum.raw.fetch_manifest_stage"         # snowflake/18_fetch_manifest.sql
MANIFEST_TABLE = "datum.raw.fetch_manifest"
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
    )),
    Source(sunbiz_fic.SOURCE, sunbiz_fic.SNAPSHOT_DATE, tuple(
        Feed(kind.remote_dir, re.compile(rf"\d{{8}}{kind.suffix}\.txt"), kind.line_length, **raw(f"sunbiz_fic_{kind.name}"))
        for kind in sunbiz_fic.KINDS
    )),
)


class Warehouse:
    """The few things the refresh asks of Snowflake, over one connection of its own driver."""

    def __init__(self, connection):
        self.connection = connection

    def ask(self, statement: str) -> list[dict]:
        """Run one statement. Each row comes back as {column name in small letters: value}."""
        with self.connection.cursor() as cursor:
            cursor.execute(statement)
            columns = [column[0].lower() for column in cursor.description or ()]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def files_on(self, stage: str) -> set[str]:
        """The names on a stage as the state gave them. PUT packs a file and adds .gz."""
        return {row["name"].rsplit("/", 1)[-1].removesuffix(".gz") for row in self.ask(f"LIST {stage}")}

    def put(self, path: Path, stage: str) -> None:
        """Upload one file. SKIPPED means that an earlier run already did."""
        answer = [row["status"] for row in self.ask(f"PUT 'file://{path}' {stage} AUTO_COMPRESS=TRUE OVERWRITE=FALSE")]
        if answer not in (["UPLOADED"], ["SKIPPED"]):
            raise RefreshError(f"Snowflake did not take {path.name}")

    def copy(self, table: str, columns: str, stage: str) -> dict[str, int]:
        """Load what the table hasn't loaded yet. Returns the rows per file."""
        rows = self.ask(f"COPY INTO {table} FROM (SELECT {columns}, METADATA$FILENAME, CURRENT_TIMESTAMP() FROM {stage}) ON_ERROR = ABORT_STATEMENT")
        return {row["file"].rsplit("/", 1)[-1].removesuffix(".gz"): row["rows_loaded"] for row in rows if "file" in row}   # with nothing to load there is one row, with a status alone


def file_date(name: str) -> date | None:
    try:
        return datetime.strptime(name[:8], "%Y%m%d").date()
    except ValueError:                      # eight digits that are no day
        return None


def new_files(sftp, source: Source, snowflake: Warehouse) -> list[tuple[Feed, str]]:
    """What the state's server has and the stages don't, oldest first."""
    found = []
    for feed in source.feeds:
        listed = [entry.filename for entry in sftp.listdir_attr(feed.folder)]
        daily = {name: file_date(name) for name in listed if feed.file_name.fullmatch(name)}
        if not any(daily.values()):         # a folder that moved looks like a quiet night otherwise
            raise RefreshError(f"no daily file among the {len(listed)} names in {feed.folder}")
        held = snowflake.files_on(feed.stage)
        found += [(feed, name) for name, day in daily.items() if day and day >= source.since and name not in held]
    return sorted(found, key=lambda pair: pair[1])


def fetch(sftp, source: Source, files: list[tuple[Feed, str]], folder: Path, pause: Callable[[float], None]) -> dict[str, int]:
    """Download the files, check them, and write their manifest rows to a file beside them. Returns the lines per file."""
    lines = {}
    for feed, name in files:
        path = folder / name
        sftp.get(f"{feed.folder}/{name}", str(path))       # paramiko compares the size with the server's
        address = f"sftp://{sunbiz_flr.HOST}/{feed.folder}/{name}"
        record_fetch(source.name, path, address, manifest_path=folder / MANIFEST_PATH.name)
        try:
            lines[name] = sunbiz_fic.inspect_file(path, feed.line_length).rows
        except sunbiz_fic.FicInspectionError as error:     # it names the file, the line's number and its length
            raise RefreshError(str(error)) from None
        pause(PAUSE_SECONDS)
    return lines


def land(source: Source, files: list[tuple[Feed, str]], folder: Path, snowflake: Warehouse, now: datetime) -> None:
    """Put the manifest rows on their stage first, so that no stage ever holds a file whose row is missing."""
    rows = folder / f"{source.name}_{now:%Y%m%dT%H%M%SZ}.csv"     # a name of its own per run, because PUT passes over a name it knows
    (folder / MANIFEST_PATH.name).rename(rows)
    snowflake.put(rows, MANIFEST_STAGE)
    for feed, name in files:
        snowflake.put(folder / name, feed.stage)


def load(source: Source, lines: dict[str, int], snowflake: Warehouse) -> int:
    """COPY the manifest and every table of the source, all or nothing. Returns the rows loaded."""
    snowflake.ask("BEGIN")
    try:
        snowflake.copy(MANIFEST_TABLE, "$1, $2, $3, $4, $5, $6, $7", MANIFEST_STAGE)
        loaded: dict[str, int] = {}
        for feed in source.feeds:
            loaded |= snowflake.copy(feed.table, "$1", feed.stage)
        for name, count in lines.items():
            if loaded.get(name, 0) != count:               # a file with no lines may be left out of the answer
                raise RefreshError(f"{name} has {count} lines and {loaded.get(name, 0)} rows were loaded")
    except BaseException:                   # also when the time is up, which is no Exception
        snowflake.ask("ROLLBACK")
        raise
    snowflake.ask("COMMIT")
    return sum(loaded.values())


def bring_in(source: Source, connect: Callable, snowflake: Warehouse, only_look: bool, say: Say, pause: Callable[[float], None]) -> None:
    """Take one source through the four steps."""
    client = connect()
    try:
        sftp = client.open_sftp()
        sftp.get_channel().settimeout(sunbiz_flr.TIMEOUT_SECONDS)
        files = new_files(sftp, source, snowflake)
        say(f"{source.name}: {len(files)} new file(s)" + (f", {files[0][1]} to {files[-1][1]}" if files else ""))
        if only_look:
            return
        with tempfile.TemporaryDirectory() as folder:
            lines = fetch(sftp, source, files, Path(folder), pause)
            if files:
                land(source, files, Path(folder), snowflake, datetime.now(timezone.utc))
    finally:
        client.close()
    say(f"{source.name}: {load(source, lines, snowflake)} rows loaded")      # also with no new file: an earlier run may have stopped before this step


def described(error: Exception) -> str:
    """An error for the log. Only our own messages are known to hold no line of a file."""
    return str(error) if isinstance(error, RefreshError) else type(error).__name__


def refresh(snowflake: Warehouse, connect: Callable = sunbiz_flr.connect, only_look: bool = False, sources: tuple[Source, ...] = SOURCES,
            say: Say = print, pause: Callable[[float], None] = time.sleep) -> list[str]:
    """Bring in every source, one after another. Returns the names of those that failed."""
    failed = []
    for source in sources:
        for turn in range(1, TRIES + 1):
            try:
                bring_in(source, connect, snowflake, only_look, say, pause)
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
    with snowflake.connector.connect(connection_name="datum", role="SYSADMIN", warehouse="DATUM_WH", autocommit=True) as connection:
        return 1 if refresh(Warehouse(connection), only_look=argv[1] == "look") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
