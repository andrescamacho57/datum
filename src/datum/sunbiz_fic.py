"""sunbiz_fic.py: download and inspect the state's FICTITIOUS NAME files (leg F1).

A fictitious name is a name a business trades under that is not its registered name,
which most people call a trade name or a DBA ("doing business as"). The Florida Division
of Corporations publishes its fictitious-name register as fixed-width files: the
registrations themselves, and the events filed against them (renewals, cancellations,
changes of owner). A full snapshot of each comes out every quarter as a zip, and a daily
file of each carries what was filed since. Layouts: docs/access/sunbiz.md.

Why Datum wants them: a shop is often run by a company whose registered name does not
hold the shop's brand, and this register is the public record that ties the name on the
sign to the company behind it (question Q66 in docs/open_questions.md).

Privacy: an owner of a fictitious name can be a person. This module moves files and
counts lines. It never prints a name, and nothing it writes leaves data/, which git
ignores. Which owners are companies is decided later, in dbt staging.

What this module does, in order:
    1. download: ONE connection to the state's public file server. The two quarterly zips
       are fetched and unpacked into data/raw/sunbiz/fic/quarterly/. A file of a later
       snapshot gets the snapshot's date in front of its name (20270103_FICFILE.TXT), and
       the first snapshot keeps the state's own names (stored_name). Then the two daily
       folders are listed once each, and every daily file dated on or after the first
       snapshot is fetched, one after another with a short pause, into data/raw/sunbiz/fic/.
       A file already on disk at the same size is skipped. Every file that will be
       loaded gets a fetch-manifest row (ruling R23).
    2. inspect: every line of a fixed-width file must be exactly the documented length.
       A file with any other line fails loudly, and a daily file that fails is moved to
       data/raw/sunbiz/fic/rejected/, out of reach of the upload.

Run from ~/datum with the project's virtual environment active:
    python src/datum/sunbiz_fic.py probe      # connect, list the folders, print counts only
    python src/datum/sunbiz_fic.py download   # fetch what's missing, then inspect everything
    python src/datum/sunbiz_fic.py inspect    # inspect the files on disk and print the summary (no network)

The login is NOT a secret: the state publishes one shared public account on its data
download pages (docs/access/sunbiz.md), for exactly this use. This module reuses the
connection of sunbiz_flr.py, so the login and the pinned server key live in one place.

Never point anything here at dos.sunbiz.org, the state's fictitious-name search site:
its robots file disallows every automated client (docs/access/sunbiz.md).

Needs paramiko 3.x, the same pin as duval.py (requirements.txt).
"""

import hashlib                              # SHA-256 checksums
import re                                   # regular expressions, to take a file name apart
import subprocess                           # runs the `unzip` program and reads what it writes
import sys                                  # command-line arguments and the exit code
import time                                 # the short pause between downloads
import zipfile                              # reads a zip's table of contents: member names and sizes
from dataclasses import dataclass           # writes __init__ and friends for a class of plain fields
from datetime import date, datetime, timedelta, timezone   # calendar dates, timestamps, lengths of time and the UTC time zone
from pathlib import Path                    # file paths that work on any operating system

try:                                        # imported as datum.sunbiz_fic (pytest puts src/ on the import path)
    from datum.manifest import MANIFEST_PATH, FetchRecord, append_record, read_manifest, record_fetch
    from datum.sunbiz_flr import HOST, connect
except ModuleNotFoundError:                 # run as a script: Python puts src/datum/ on the path, so the sibling modules are plain names
    from manifest import MANIFEST_PATH, FetchRecord, append_record, read_manifest, record_fetch
    from sunbiz_flr import HOST, connect

# --- Settings -------------------------------------------------------------------------
SOURCE = "sunbiz_fic"                                      # this source's name in the fetch manifest
REPO_ROOT = Path(__file__).resolve().parents[2]            # this file is src/datum/sunbiz_fic.py → go up 2 folders to the repo root
RAW_DIR = REPO_ROOT / "data" / "raw" / "sunbiz" / "fic"    # where the daily files land; data/ is gitignored
QUARTERLY = "quarterly"                                    # sub-folder of RAW_DIR for the two zips and what they unpack to
REJECTED = "rejected"                                      # sub-folder of RAW_DIR for daily files that failed inspection
QUARTERLY_DIR = "doc/quarterly/fic"                        # where the snapshot zips live on the server
SNAPSHOT_DATE = date(2026, 10, 3)                          # the day the state wrote the first snapshot we loaded; dailies dated on or after it are in scope
SNAPSHOT_SPREAD = timedelta(days=7)                        # the most time between the files of ONE snapshot. October's two both say Oct 3; a quarter apart means only one of the two zips is new
PAUSE_SECONDS = 0.5                                        # wait between files: sequential and unhurried
BLOCK_BYTES = 1024 * 1024                                  # read 1 MB at a time: an unpacked snapshot is too big to hold in memory
# The most lines of a SNAPSHOT file that may be the wrong length before the file fails: 1 in 1,000.
# A few records in every snapshot are cut in pieces by a line break typed inside a field (54 of
# 789,954 lines on 2026-10-03, which is 1 in 14,600). Staging leaves those pieces out and the leg
# report counts them. A changed layout or a cut-off download breaks far more than 1 line in 1,000.
SNAPSHOT_BROKEN_SHARE = 0.001


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class FicKind:
    """One of the two file kinds: where its files live and how long each line must be."""

    name: str                               # filings (the registrations) or events
    suffix: str                             # what follows the date in a daily file's name: f or fe
    remote_dir: str                         # the folder of daily files on the state's server
    line_length: int                        # characters per line, counted on the real files (docs/access/sunbiz.md)
    quarterly_zip: str                      # the snapshot zip in QUARTERLY_DIR, e.g. ficdata.zip


KINDS = (                                   # order: filings first, because an event points at a filing
    FicKind("filings", "f", "doc/fic", 2098, "ficdata.zip"),
    FicKind("events", "fe", "doc/fic/Events", 762, "ficevt.zip"),
)
KIND_BY_SUFFIX = {kind.suffix: kind for kind in KINDS}     # "f" → the filings kind, "fe" → the events kind

# Daily file names look like 20261104f.txt and 20261104fe.txt: the date as YYYYMMDD, a suffix, ".txt".
FILE_NAME = re.compile(r"^(\d{8})(fe|f)\.txt$")            # group 1 = the date digits, group 2 = the suffix
# A zip member we are willing to unpack: a plain file name with no folder in it, so that a
# member can never be written outside the folder it is unpacked into.
SAFE_MEMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class FicInspectionError(Exception):
    """Raised when a line of a file is not the documented length, or a zip is not what we expect. The file must not be loaded."""


@dataclass(frozen=True)
class FicDailyFile:
    """One daily file, described by its name alone."""

    name: str                               # e.g. 20261104f.txt
    kind: FicKind                           # filings or events
    file_date: date                         # the date in the name: the day the state published the file

    @classmethod                            # a method called on the class itself: FicDailyFile.from_name("...")
    def from_name(cls, name: str) -> "FicDailyFile | None":
        """Build a FicDailyFile from a file name, or return None when the name isn't a daily fictitious-name file."""
        match = FILE_NAME.match(name)                              # try the pattern on the whole name
        if match is None:                                          # a year folder, a readme, a corporate daily ...
            return None
        try:
            file_date = datetime.strptime(match.group(1), "%Y%m%d").date()   # "20261104" → date(2026, 11, 4)
        except ValueError:                                         # eight digits that aren't a real date
            return None
        return cls(name=name, kind=KIND_BY_SUFFIX[match.group(2)], file_date=file_date)

    @property                               # read like a field: daily_file.source_url
    def source_url(self) -> str:
        """The exact address of this file on the state's server, for the fetch manifest."""
        return f"sftp://{HOST}/{self.kind.remote_dir}/{self.name}"


def quarterly_url(kind: FicKind) -> str:
    """The exact address of a kind's snapshot zip. Every file unpacked from it is cited to this address."""
    return f"sftp://{HOST}/{QUARTERLY_DIR}/{kind.quarterly_zip}"


@dataclass(frozen=True)
class InspectReport:
    """What inspect_file() found in a file that passed."""

    name: str                               # which file was checked
    rows: int                               # lines in the file that are the documented length
    broken_lines: int = 0                   # lines of any other length: pieces of records cut by a line break inside a field


def inspect_file(path: Path, line_length: int, max_broken_share: float = 0.0) -> InspectReport:
    """Count the lines of a fixed-width file that are exactly line_length characters, and the lines that are not.

    Raises when the last line has no line break (the download was cut off), or when more than
    max_broken_share of the lines are the wrong length. The default of 0.0 allows none, and the
    error then names the first wrong line. The file is read line by line, so a snapshot of more
    than a gigabyte never sits in memory. A line is what ends with LF. The quarterly files end
    lines with CRLF, and no CR at the end of a line is counted.
    """
    rows = broken = 0                                              # lines of the documented length, and lines of any other length
    first_broken = ""                                              # what the first wrong line looked like, for the error message
    with path.open("rb") as handle:                                # rb = read bytes: a length in bytes, whatever the characters are
        for line_number, line in enumerate(handle, start=1):       # one line at a time, each still ending with its line break
            if not line.endswith(b"\n"):                           # only the last line can lack one, and then the download was cut off
                raise FicInspectionError(f"{path.name}: last line has no line break, the download looks cut off")
            length = len(line.rstrip(b"\r\n"))                     # the line without its LF or CRLF
            if length == line_length:
                rows += 1
                continue
            broken += 1                                            # a shifted or cut line would put every field in the wrong place
            first_broken = first_broken or f"line {line_number} is {length} characters, expected {line_length}"
    if broken > max_broken_share * (rows + broken):                # more wrong lines than the caller allows
        if max_broken_share == 0.0:                                # no wrong line is allowed: say which one it was
            raise FicInspectionError(f"{path.name}: {first_broken}")
        raise FicInspectionError(
            f"{path.name}: {broken} of {rows + broken} lines are not {line_length} characters, "
            f"more than the {max_broken_share:.1%} a snapshot may have ({first_broken})"
        )
    return InspectReport(path.name, rows, broken)


def local_files(raw_dir: Path = RAW_DIR) -> list[tuple[Path, FicDailyFile]]:
    """Every daily fictitious-name file on disk that is in scope, oldest first."""
    found = []                                                     # (path, description) pairs
    for path in raw_dir.glob("*.txt"):                             # only the top folder: the snapshot sits in quarterly/
        daily_file = FicDailyFile.from_name(path.name)             # None for names that don't fit
        if daily_file is not None and daily_file.file_date >= SNAPSHOT_DATE:
            found.append((path, daily_file))
    return sorted(found, key=lambda pair: (pair[1].file_date, pair[1].name))   # by date, then name


def snapshot_date(raw_dir: Path = RAW_DIR) -> date | None:
    """The date of the snapshot on disk: the earliest day the state wrote a file inside its two zips. None when no zip is there.

    The state gives every snapshot the same two names, so its date is read from the zips
    themselves, which record when each file inside them was written. Both files get the one
    date, because together they are one snapshot, and it is the earliest one, because a
    later day would claim filings the snapshot may not hold (pipeline/macros/state_files.sql).
    Raises when the two zips are not of one snapshot, or are older than the first one loaded.
    """
    written = []                                                   # one day per file inside the zips
    for kind in KINDS:
        archive = raw_dir / QUARTERLY / kind.quarterly_zip
        if archive.exists():
            with zipfile.ZipFile(archive) as bundle:
                moments = [info.date_time for info in bundle.infolist() if not info.is_dir()]   # each is (year, month, day, hour, minute, second)
                written += [date(year, month or 1, day or 1) for year, month, day, *_ in moments]   # a zip can hold month 0 and day 0, which no calendar has: they become 1980-01-01, refused below
    if not written:                                                # nothing fetched yet
        return None
    first, last = min(written), max(written)
    if last - first > SNAPSHOT_SPREAD:                             # this quarter's file beside the last quarter's
        raise FicInspectionError(f"the snapshot zips hold files written on {first} and {last}, too far apart to be one snapshot. "
                                 "The state may have replaced only one of them so far: run the download again in a day")
    if first < SNAPSHOT_DATE:                                      # a zip with no dates in it says 1980
        raise FicInspectionError(f"the snapshot zips hold a file written on {first}, before the first snapshot we loaded ({SNAPSHOT_DATE})")
    return first


def stored_name(member: str, snapshot: date) -> str:
    """The name a snapshot file gets on disk, and so in raw: the snapshot's date in front of the state's own name.

    PUT, the upload to Snowflake, skips a name that is already on the stage, and this module
    writes one manifest row per name. Under the state's own name, the next snapshot would be
    passed over by both.
    """
    if snapshot == SNAPSHOT_DATE:                                  # the first snapshot was loaded under the state's bare names, and raw still holds it so
        return member
    return f"{snapshot:%Y%m%d}_{member}"                           # e.g. 20270103_FICFILE.TXT


def quarterly_files(kind: FicKind, raw_dir: Path = RAW_DIR) -> list[Path]:
    """The files on disk that were unpacked from a kind's snapshot zip, in name order. Empty when the zip is absent."""
    archive = raw_dir / QUARTERLY / kind.quarterly_zip
    if not archive.exists():                                       # nothing fetched yet
        return []
    snapshot = snapshot_date(raw_dir)
    return [raw_dir / QUARTERLY / stored_name(member, snapshot) for member in sorted(zip_members(archive))]


def zip_members(archive: Path) -> dict[str, int]:
    """The members of a snapshot zip and their unpacked sizes. Raises when a member's name is not a plain file name.

    A zip can name a member "../../somewhere/else". Unpacking that would write outside the
    folder we chose, so any name that is more than letters, digits, dots, dashes and
    underscores is refused, and the whole zip with it.
    """
    with zipfile.ZipFile(archive) as bundle:                       # zipfile reads the table of contents: names and unpacked sizes
        members = {info.filename: info.file_size for info in bundle.infolist() if not info.is_dir()}
    for member in members:
        if not SAFE_MEMBER.fullmatch(member):                      # a folder separator, a leading dot or anything else unexpected
            raise FicInspectionError(f"{archive.name}: refusing the member {member!r}, which is not a plain file name")
    if not members:                                                # an empty zip would load nothing and say nothing
        raise FicInspectionError(f"{archive.name}: the zip holds no file")
    return members


def unpack(archive: Path, snapshot: date, recorded: dict[str, str]) -> list[tuple[Path, int, str]]:
    """Unpack every member of a snapshot zip next to it, under its stored_name(). Returns (path, size, checksum) per member, in name order.

    recorded holds the checksum of every file that has a manifest row, by name. Raises when
    a member would take the name of a recorded file and holds something else: the state sent
    a list again, corrected, with the date it had. The file on disk is what raw was loaded
    from, and overwriting it would leave a manifest row and raw lines that no file explains.

    The unpacking is done by the `unzip` program, not by Python's zipfile module. The state
    packs its snapshot zips with a method called Deflate64, which zipfile can list and cannot
    unpack (the same finding as sunbiz_cor.py). `unzip -p` writes one member's unpacked bytes
    to its output, and this function copies that stream to disk block by block, working out
    the size and the checksum on the way.
    """
    unpacked = []
    for member, expected_size in sorted(zip_members(archive).items()):
        target = archive.with_name(stored_name(member, snapshot))  # the same folder as the zip
        partial = target.with_name(target.name + ".part")          # write under a temporary name
        digest = hashlib.sha256()                                  # an empty running checksum
        size = 0                                                   # bytes written so far
        # The command is a list, so no shell reads it, and the member name has already matched SAFE_MEMBER.
        with subprocess.Popen(["unzip", "-p", str(archive), member], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as unpacking, \
                partial.open("wb") as handle:
            for block in iter(lambda: unpacking.stdout.read(BLOCK_BYTES), b""):   # until read() returns nothing
                handle.write(block)
                digest.update(block)
                size += len(block)
        if unpacking.returncode != 0 or size != expected_size:     # unzip failed, or stopped short of the size the zip promises
            partial.unlink(missing_ok=True)                        # leave no half file behind
            raise FicInspectionError(
                f"{archive.name}: could not unpack {member} whole "
                f"(unzip exit code {unpacking.returncode}, {size} of {expected_size} bytes)"
            )
        if recorded.get(target.name, digest.hexdigest()) != digest.hexdigest():   # get() falls back to the same checksum when the name has no row
            partial.unlink()                                       # the zip still holds it, so nothing is lost
            raise FicInspectionError(
                f"{archive.name}: its {member} is dated {snapshot}, as {target.name} is, and holds something else. "
                "The state may have corrected its list, and nothing was replaced. To take the corrected one: delete the lines loaded under that name "
                "(raw adds .gz to it), take its row out of the fetch manifest, run this again, upload the file with OVERWRITE = TRUE, "
                "and run snowflake/24 and then snowflake/25, which loads the manifest again"
            )
        partial.replace(target)                                    # rename only when the whole member arrived
        unpacked.append((target, size, digest.hexdigest()))
    return unpacked


def record_snapshot(kind: FicKind, archive: Path, snapshot: date, fetched_at_utc: datetime | None, manifest_path: Path = MANIFEST_PATH) -> int:
    """Unpack a snapshot zip and write one manifest row per unpacked file. Returns how many rows were added.

    The raw table names the UNPACKED file in its source_file column, so the row describes
    that file: its size and checksum, with the zip's address and the zip's fetch time.
    fetched_at_utc is the measured moment the zip finished downloading. When it is None the
    zip was already on disk, and its modification time stands in, marked approximate, as
    ruling R23 does for every file fetched without a measured time. A file that already has
    a row gets no second one.
    """
    recorded = {r.file_name: r.sha256 for r in read_manifest(manifest_path) if r.source == SOURCE}   # name → checksum
    approximate = fetched_at_utc is None                           # no measured time was handed in
    if approximate:
        fetched_at_utc = datetime.fromtimestamp(archive.stat().st_mtime, tz=timezone.utc).replace(microsecond=0)   # seconds since 1970 are already UTC
    added = 0
    for path, size, checksum in unpack(archive, snapshot, recorded):
        if path.name in recorded:                                  # unpacked again, already recorded
            continue
        append_record(FetchRecord(
            source=SOURCE, file_name=path.name, source_url=quarterly_url(kind),
            fetched_at_utc=fetched_at_utc, size_bytes=size, sha256=checksum, is_approximate=approximate,
        ), manifest_path)
        added += 1
    return added


def download_quarterly(sftp, raw_dir: Path = RAW_DIR, manifest_path: Path = MANIFEST_PATH) -> tuple[int, int]:
    """Fetch the two snapshot zips that are not already on disk at the same size, and unpack them. Returns (downloaded, skipped).

    Both zips are unpacked on every run, about 2.6 GB of text. That finishes a
    run that stopped before its files had a manifest row, and it stops again, every time, on
    a corrected list that unpack() refused.
    """
    folder = raw_dir / QUARTERLY
    folder.mkdir(parents=True, exist_ok=True)                      # create data/raw/sunbiz/fic/quarterly/ if needed
    sizes = {entry.filename: entry.st_size or 0 for entry in sftp.listdir_attr(QUARTERLY_DIR)}   # one request: every name and size in the folder
    fetched: dict[FicKind, datetime | None] = {}                   # kind → when its zip finished downloading, None when it was on disk already
    for kind in KINDS:
        if kind.quarterly_zip not in sizes:                        # the state renamed or removed the zip: say so, don't guess
            raise FicInspectionError(f"{kind.quarterly_zip} is not in {QUARTERLY_DIR} on the server")
        archive = folder / kind.quarterly_zip
        if archive.exists() and archive.stat().st_size == sizes[kind.quarterly_zip]:   # already have it, same size: don't ask again
            fetched[kind] = None
            continue
        partial = archive.with_name(archive.name + ".part")        # download under a temporary name
        sftp.get(f"{QUARTERLY_DIR}/{kind.quarterly_zip}", str(partial))   # one file, over the one open connection
        fetched[kind] = datetime.now(timezone.utc)                 # the measured fetch time of everything inside the zip
        partial.replace(archive)                                   # rename only when the whole zip arrived
        time.sleep(PAUSE_SECONDS)                                  # a short pause before the next file
    snapshot = snapshot_date(raw_dir)                              # only now: the date needs both zips
    for kind, fetched_at_utc in fetched.items():
        record_snapshot(kind, folder / kind.quarterly_zip, snapshot, fetched_at_utc, manifest_path)
    downloaded = sum(moment is not None for moment in fetched.values())
    return downloaded, len(fetched) - downloaded


def list_all(sftp) -> list[tuple[FicDailyFile, int]]:
    """List each of the two daily folders once: every daily fictitious-name file of any date, with its size in bytes."""
    found = []                                                     # (description, size) pairs
    for kind in KINDS:                                             # two folders, two listing requests
        for entry in sftp.listdir_attr(kind.remote_dir):           # one request returns every name and size in the folder
            daily_file = FicDailyFile.from_name(entry.filename)    # None for year folders, the readme and anything else
            if daily_file is not None and daily_file.kind is kind: # a daily file of this folder's own kind
                found.append((daily_file, entry.st_size or 0))
    return sorted(found, key=lambda pair: (pair[0].file_date, pair[0].name))   # oldest first


def list_remote(sftp) -> list[tuple[FicDailyFile, int]]:
    """The files from list_all() that are in scope: dated on or after the first snapshot."""
    return [(daily_file, size) for daily_file, size in list_all(sftp) if daily_file.file_date >= SNAPSHOT_DATE]


def download_missing(sftp, raw_dir: Path = RAW_DIR, manifest_path: Path = MANIFEST_PATH) -> tuple[int, int]:
    """Fetch every in-scope daily file not already on disk at the same size. Returns (downloaded, skipped)."""
    raw_dir.mkdir(parents=True, exist_ok=True)                     # create data/raw/sunbiz/fic/ if needed
    downloaded = skipped = 0                                       # two counters
    for daily_file, size in list_remote(sftp):                     # oldest first
        target = raw_dir / daily_file.name                         # where the file goes
        rejected = raw_dir / REJECTED / daily_file.name            # where the file sits if it failed inspection before
        if any(copy.exists() and copy.stat().st_size == size for copy in (target, rejected)):   # already have it, same size: don't ask again
            skipped += 1
            continue
        partial = target.with_name(target.name + ".part")          # download under a temporary name
        sftp.get(f"{daily_file.kind.remote_dir}/{daily_file.name}", str(partial))   # one file, over the one open connection
        partial.replace(target)                                    # rename only when the whole file arrived
        record_fetch(SOURCE, target, daily_file.source_url, manifest_path=manifest_path)   # one manifest row: address, UTC time now, size, checksum
        downloaded += 1
        time.sleep(PAUSE_SECONDS)                                  # a short pause before the next file
    return downloaded, skipped


def inspect_all(raw_dir: Path = RAW_DIR, quarantine: bool = False) -> int:
    """Inspect the snapshot files and every in-scope daily file on disk, and print the summary. Returns the failure count.

    Prints: each failure, one line per snapshot file with its line counts, a table of file
    date by rows for the two kinds, and the totals. With quarantine=True a failing DAILY file
    is moved to raw_dir/rejected/, and counts on every later run until an accepted copy is
    on disk. A failing snapshot file is never moved: there is one of
    each kind, and without it nothing should be loaded at all.
    """
    failures = 0
    for kind in KINDS:                                             # the snapshot first: one unpacked file per kind
        for path in quarterly_files(kind, raw_dir):                # raises when the two zips are not of one snapshot, and then nothing should be loaded
            if not path.exists():                                  # the zip is here and its content is not: download unpacks it
                failures += 1
                print(f"FAIL  {path.name}: not unpacked, run the download again")
                continue
            try:
                report = inspect_file(path, kind.line_length, SNAPSHOT_BROKEN_SHARE)   # a few cut records are counted; many fail the file
            except FicInspectionError as error:
                failures += 1
                print(f"FAIL  {error}")                            # loud: one line per bad file
                continue
            print(f"snapshot {kind.name}: {report.name} has {report.rows + report.broken_lines} lines, "
                  f"{report.rows} of them {kind.line_length} characters and {report.broken_lines} of another length")

    rows_by_date: dict[date, dict[str, int]] = {}                  # file date → {kind name: rows}
    on_disk = local_files(raw_dir)                                 # listed before anything is moved
    for path, daily_file in on_disk:
        try:
            report = inspect_file(path, daily_file.kind.line_length)   # raises when any line is the wrong length
        except FicInspectionError as error:
            failures += 1
            print(f"FAIL  {error}")
            if quarantine:                                         # keep it away from the files that will be loaded
                (raw_dir / REJECTED).mkdir(exist_ok=True)          # create rejected/ on first use
                path.replace(raw_dir / REJECTED / path.name)       # move, don't delete: the evidence stays on disk
            continue
        rows_by_date.setdefault(daily_file.file_date, {})[daily_file.kind.name] = report.rows   # remember rows for the table
    checked = {path.name for path, _ in on_disk}
    for path, _ in local_files(raw_dir / REJECTED):                # rejected by an earlier run. The download skips it, so without this line the next run would say that all is well
        if path.name not in checked:                               # a copy beside it in raw_dir was inspected above, and that one counts
            failures += 1
            print(f"FAIL  {path.name}: rejected by an earlier run and still missing. Move it out of {raw_dir.name}/ altogether to fetch it again")

    print("file date    " + "".join(f"{kind.name:>9}" for kind in KINDS))   # table header: one column per kind
    totals = {kind.name: 0 for kind in KINDS}                      # running total per kind
    for file_date in sorted(rows_by_date):
        cells = []
        for kind in KINDS:
            rows = rows_by_date[file_date].get(kind.name)          # None when that kind has no file for the day
            cells.append(f"{'-' if rows is None else rows:>9}")    # a dash shows "no file", which differs from "0 rows"
            totals[kind.name] += rows or 0
        print(f"{file_date.isoformat()}   " + "".join(cells))
    print("total        " + "".join(f"{totals[kind.name]:>9}" for kind in KINDS))
    files = sum(len(kinds) for kinds in rows_by_date.values())
    print(f"OK    {files} daily files on {len(rows_by_date)} days, every line the documented length "
          + ", ".join(f"{kind.name} {kind.line_length}" for kind in KINDS))
    print(f"{failures} file(s) failed inspection")
    return failures


def main(argv: list[str]) -> int:
    """Command line: probe | download | inspect."""
    command = argv[1] if len(argv) > 1 else ""                     # the word after the script name
    if command not in ("probe", "download", "inspect"):
        print("usage: python src/datum/sunbiz_fic.py probe|download|inspect")
        return 2                                                   # 2 = "you called me wrong", by Unix convention
    if command in ("probe", "download"):                           # these two need the network
        client = connect()                                         # the ONE connection, with the state's published public login
        try:
            sftp = client.open_sftp()                              # start the file-transfer channel on it
            if command == "probe":                                 # look, don't fetch
                listing = list_remote(sftp)                        # two listing requests, nothing downloaded
                print(f"connected over SFTP; {len(listing)} in-scope daily files, {sum(size for _, size in listing)} bytes")
                if listing:
                    print(f"first {listing[0][0].name}, last {listing[-1][0].name}")
                for entry in sftp.listdir_attr(QUARTERLY_DIR):     # the snapshot zips, with the day the state wrote each
                    written = datetime.fromtimestamp(entry.st_mtime or 0, tz=timezone.utc).date()
                    print(f"snapshot {entry.filename}: {entry.st_size} bytes, written {written}")
                return 0
            downloaded, skipped = download_quarterly(sftp)         # the two zips first
            print(f"snapshot zips: downloaded {downloaded}, skipped {skipped} already on disk")
            downloaded, skipped = download_missing(sftp)           # then the dailies
            print(f"daily files: downloaded {downloaded}, skipped {skipped} already on disk")
        finally:
            client.close()                                         # always hang up, even after an error
    return 1 if inspect_all(quarantine=True) else 0                # non-zero exit code when any file failed


if __name__ == "__main__":                  # true only when this file is run directly
    sys.exit(main(sys.argv))                # run main and pass its result to the shell
