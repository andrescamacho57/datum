"""test_sunbiz_fic.py: offline tests for src/datum/sunbiz_fic.py, the fictitious-name downloader.

Every test reads the two small files under tests/fixtures/sunbiz_fic/, in which every name,
number and address is invented (the README there says how), or a damaged copy of one that
the test makes in pytest's temporary folder. No test opens a connection: the download tests
talk to a stand-in that serves the fixtures.

Run from ~/datum:  pytest
"""

import ast                                  # parses source code into its structure, without running it
import os                                   # sets a file's modification time
import re                                   # the pattern of a registration number
import shutil                               # copies fixture files into a temporary folder
import zipfile                              # builds the small stand-ins for the state's snapshot zips
from datetime import date, datetime, timezone   # calendar dates, timestamps and the UTC zone
from pathlib import Path                    # file paths
from types import SimpleNamespace           # a quick object with named fields, for the stand-in's folder listing

import pytest                               # the test runner; pytest.raises checks that an error IS raised

from datum import sunbiz_fic
from datum.manifest import read_manifest
from datum.sunbiz_fic import (
    KINDS, SNAPSHOT_BROKEN_SHARE, SNAPSHOT_DATE, FicDailyFile, FicInspectionError, download_missing,
    download_quarterly, inspect_all, inspect_file, local_files, quarterly_url, record_snapshot, unpack, zip_members,
)

FIXTURES = Path(__file__).parent / "fixtures" / "sunbiz_fic"   # tests/fixtures/sunbiz_fic/
FILINGS, EVENTS = KINDS                                        # the two kinds, in the module's own order
SNAPSHOT_MEMBER = {"ficdata.zip": ("FICFILE.TXT", "20261104f.txt"), "ficevt.zip": ("FICEVT.TXT", "20261104fe.txt")}   # zip → (member name, the fixture that plays its content)


def test_file_name_gives_kind_and_date():
    # The eight digits are the publish date. "f" is a file of registrations and "fe" a file of events.
    daily = FicDailyFile.from_name("20261104f.txt")
    assert (daily.kind.name, daily.kind.line_length, daily.file_date) == ("filings", 2098, date(2026, 11, 4))
    events = FicDailyFile.from_name("20261104fe.txt")
    assert (events.kind.name, events.kind.line_length) == ("events", 762)   # "fe" must not be read as "f" followed by something else


def test_source_url_points_at_the_exact_file():
    # CLAUDE.md rule 3: the URL names the specific file. The two kinds live in two folders.
    assert FicDailyFile.from_name("20261104f.txt").source_url == "sftp://sftp.floridados.gov/doc/fic/20261104f.txt"
    assert FicDailyFile.from_name("20261104fe.txt").source_url == "sftp://sftp.floridados.gov/doc/fic/Events/20261104fe.txt"
    assert quarterly_url(FILINGS) == "sftp://sftp.floridados.gov/doc/quarterly/fic/ficdata.zip"


def test_other_names_in_the_folders_are_ignored():
    # The folders also hold year sub-folders and the state's readme, and other sources use similar names.
    for name in ("2021", "Ficreadme.txt", "Prior to 2011", "20261104c.txt", "20261104flrf.txt", "20261304f.txt", "20261104f.txt.part"):
        assert FicDailyFile.from_name(name) is None, name                 # month 13 is not a date; .part is a download in progress


def test_no_text_in_the_module_points_at_the_site_whose_robots_file_disallows_agents():
    # dos.sunbiz.org is the state's fictitious-name search site, and its robots file disallows every agent.
    # The module may NAME the site in a docstring, to say that it never goes there. No other text in it may hold
    # the site's name, so an address written anywhere in the code fails here. The source is parsed, not run.
    source = (Path(sunbiz_fic.__file__)).read_text()
    tree = ast.parse(source)
    docstrings = {ast.get_docstring(node, clean=False) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef))}
    texts = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    assert any("dos.sunbiz.org" in text for text in docstrings if text)   # the warning is there, so the next line is not passing on an empty search
    assert [text for text in texts if "sunbiz.org" in text and text not in docstrings] == []
    assert sunbiz_fic.HOST == "sftp.floridados.gov"                       # the one host every address is built from: the state's bulk file server


REAL_SHAPED_REGISTRATION = re.compile(r"\bG\d{11}\b")                    # a fictitious-name registration number: G and eleven digits
KNOWN_REGISTRATIONS = {
    "G00000000000",                         # the example number in comments and docs: its running number is all zeros, which the state never issued
    "G01157900038",                         # in docs/access/sunbiz.md since the recon of Sep 15, 2026: owned by a company (owner block marked C, checked Dec 4, 2026)
    "G97265000094",                         # in docs/access/sunbiz.md since the same recon, as a paging cursor. Not in the files we hold, so its owner is not known (leg F1's report says so)
}


def test_no_tracked_file_holds_a_real_shaped_registration_number():
    # A registration number leads to its owner on the state's search, and 4 owners in 10 are people. Round 1 of leg F1's
    # review found a real number, of a registration owned by one person, written as an "e.g." in four files. So no file
    # in the repo may hold a number of that shape, apart from the three listed above with their reasons. data/ is not read:
    # git ignores it, and it is where the real files live.
    repo = Path(__file__).resolve().parents[1]
    found = {}
    for folder in ("src", "tests", "pipeline/models", "pipeline/tests", "pipeline/macros", "pipeline/seeds", "snowflake", "docs", "evals", "scripts"):
        for path in sorted((repo / folder).rglob("*")):
            if path.is_file() and path.suffix in (".py", ".sql", ".yml", ".md", ".csv", ".txt", ".html", ".json") and "__pycache__" not in path.parts:
                if path.name in ("draft_cases.csv", "draft_extracted.csv", "draft_test_cases_40.csv", "link_sample_20.csv"):
                    continue                # the four local files git ignores: not part of the repo
                numbers = set(REAL_SHAPED_REGISTRATION.findall(path.read_text(encoding="utf-8", errors="replace"))) - KNOWN_REGISTRATIONS
                if numbers:
                    found[str(path.relative_to(repo))] = len(numbers)     # how many, never which: this output lands in public logs
    assert found == {}, f"real-shaped registration numbers in: {found}"


@pytest.mark.parametrize("name, kind, expected_rows", [("20261104f.txt", FILINGS, 6), ("20261104fe.txt", EVENTS, 4)])
def test_fixture_files_have_every_line_the_documented_length(name, kind, expected_rows):
    report = inspect_file(FIXTURES / name, kind.line_length)
    assert (report.rows, report.broken_lines) == (expected_rows, 0)


def test_short_line_is_rejected_and_names_the_line(tmp_path):
    # Line 3 loses its last 5 characters, so every field after the cut would be read from the wrong place.
    lines = (FIXTURES / "20261104f.txt").read_bytes().split(b"\n")
    lines[2] = lines[2][:-5]
    damaged = tmp_path / "20261104f.txt"
    damaged.write_bytes(b"\n".join(lines))
    with pytest.raises(FicInspectionError, match="line 3 is 2093 characters, expected 2098"):
        inspect_file(damaged, 2098)


def test_file_cut_off_mid_line_is_rejected(tmp_path):
    damaged = tmp_path / "20261104f.txt"
    damaged.write_bytes((FIXTURES / "20261104f.txt").read_bytes()[:-300])   # the last line has no line break any more
    with pytest.raises(FicInspectionError, match="cut off"):
        inspect_file(damaged, 2098)


def test_quarterly_line_endings_do_not_count_toward_the_length(tmp_path):
    # The quarterly files end lines with CRLF; the carriage return is not part of the 2,098 characters.
    crlf = tmp_path / "FICFILE.TXT"
    crlf.write_bytes((FIXTURES / "20261104f.txt").read_bytes().replace(b"\n", b"\r\n"))
    assert inspect_file(crlf, 2098).rows == 6


def snapshot_with_cut_records(path: Path, good_lines: int, cut_records: int) -> None:
    """Write a stand-in snapshot: good_lines whole records, then cut_records records each cut in two by a line break inside a field."""
    line = (FIXTURES / "20261104f.txt").read_bytes().split(b"\n")[0]      # one whole 2,098-character record
    pieces = line[:420] + b"\r\r\n" + line[422:] + b"\r\n"                # the way the real snapshot cuts one: the break takes the place of two characters
    path.write_bytes((line + b"\r\n") * good_lines + pieces * cut_records)


def test_a_snapshot_may_hold_a_few_cut_records_and_they_are_counted(tmp_path):
    # 1 record in 2,001 is cut in two: 2 wrong lines of 2,002, which is under the 1 in 1,000 a snapshot may have.
    snapshot = tmp_path / "FICFILE.TXT"
    snapshot_with_cut_records(snapshot, good_lines=2000, cut_records=1)
    report = inspect_file(snapshot, 2098, SNAPSHOT_BROKEN_SHARE)
    assert (report.rows, report.broken_lines) == (2000, 2)                # counted, so the leg report can say how many were left out


def test_a_snapshot_with_many_wrong_lines_fails(tmp_path):
    # 3 cut records make 6 wrong lines of 2,006, which is over 1 in 1,000: more likely a changed layout than a typed line break.
    snapshot = tmp_path / "FICFILE.TXT"
    snapshot_with_cut_records(snapshot, good_lines=2000, cut_records=3)
    with pytest.raises(FicInspectionError, match="6 of 2006 lines are not 2098 characters"):
        inspect_file(snapshot, 2098, SNAPSHOT_BROKEN_SHARE)


def test_a_daily_file_may_hold_no_cut_record_at_all(tmp_path):
    # The same damage in a daily file fails it: a daily is small enough to look at, and its events can cancel a name.
    daily = tmp_path / "20261104f.txt"
    snapshot_with_cut_records(daily, good_lines=2000, cut_records=1)
    with pytest.raises(FicInspectionError, match="line 2001 is 420 characters, expected 2098"):
        inspect_file(daily, 2098)


def test_local_files_keeps_only_dailies_on_or_after_the_snapshot(tmp_path):
    for name in ("20261002f.txt", "20261003f.txt", "20261104fe.txt", "Ficreadme.txt", "notes.txt"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "quarterly").mkdir()
    (tmp_path / "quarterly" / "20261105f.txt").write_bytes(b"")           # a daily-shaped name in the snapshot folder is not a daily file
    assert [path.name for path, _ in local_files(tmp_path)] == ["20261003f.txt", "20261104fe.txt"]
    assert SNAPSHOT_DATE == date(2026, 10, 3)


def make_zip(path: Path, members: dict[str, bytes]) -> Path:
    """Write a zip holding the given {member name: bytes}."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, content in members.items():
            bundle.writestr(name, content)
    return path


def test_unpack_writes_each_member_beside_the_zip_with_its_size_and_checksum(tmp_path):
    content = (FIXTURES / "20261104f.txt").read_bytes()
    archive = make_zip(tmp_path / "quarterly" / "ficdata.zip", {"FICFILE.TXT": content})
    [(path, size, checksum)] = unpack(archive)
    assert path == tmp_path / "quarterly" / "FICFILE.TXT" and path.read_bytes() == content
    assert size == len(content) and len(checksum) == 64                   # a SHA-256 checksum is 64 hexadecimal characters
    assert not list(tmp_path.rglob("*.part"))                             # nothing half-written is left behind


@pytest.mark.parametrize("member", ["../outside.txt", "folder/FICFILE.TXT", "/tmp/FICFILE.TXT", ".hidden"])
def test_a_zip_member_that_is_not_a_plain_file_name_is_refused(tmp_path, member):
    # A zip can name a member with a path in it, and unpacking that would write outside the folder we chose.
    archive = make_zip(tmp_path / "quarterly" / "ficdata.zip", {member: b"x", "FICFILE.TXT": b"y"})
    with pytest.raises(FicInspectionError, match="not a plain file name"):
        zip_members(archive)
    with pytest.raises(FicInspectionError):
        unpack(archive)                                                   # and so nothing is unpacked, not even the good member
    assert not (tmp_path / "quarterly" / "FICFILE.TXT").exists() and not (tmp_path / "outside.txt").exists()


def test_an_empty_zip_is_refused(tmp_path):
    with pytest.raises(FicInspectionError, match="holds no file"):
        zip_members(make_zip(tmp_path / "ficdata.zip", {}))


class StandInServer:
    """Plays the state's SFTP server: lists the snapshot folder and the two daily folders, and serves the fixtures."""

    def __init__(self, zips: Path) -> None:
        self.zips = zips                                                  # a folder holding the two stand-in snapshot zips
        self.fetched: list[str] = []                                      # every path the code asked for, in order

    def listdir_attr(self, remote_dir: str) -> list[SimpleNamespace]:
        if remote_dir == "doc/quarterly/fic":                             # the snapshot folder: the two zips
            return [SimpleNamespace(filename=path.name, st_size=path.stat().st_size) for path in sorted(self.zips.glob("*.zip"))]
        suffix = next(kind.suffix for kind in KINDS if kind.remote_dir == remote_dir)   # which kind this folder holds
        entries = [SimpleNamespace(filename="2021", st_size=0), SimpleNamespace(filename="Ficreadme.txt", st_size=9484)]   # must be ignored
        fixture = FIXTURES / f"20261104{suffix}.txt"
        entries.append(SimpleNamespace(filename=fixture.name, st_size=fixture.stat().st_size))
        entries.append(SimpleNamespace(filename=f"20261002{suffix}.txt", st_size=1))   # the day before the snapshot: out of scope
        return entries

    def get(self, remote_path: str, local_path: str) -> None:
        self.fetched.append(remote_path)
        name = Path(remote_path).name
        shutil.copy((self.zips if name.endswith(".zip") else FIXTURES) / name, local_path)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr("datum.sunbiz_fic.PAUSE_SECONDS", 0)              # no need to wait between files in a test
    for archive, (member, fixture) in SNAPSHOT_MEMBER.items():
        make_zip(tmp_path / "server" / archive, {member: (FIXTURES / fixture).read_bytes()})
    return StandInServer(tmp_path / "server")


def test_download_fetches_each_daily_file_once_and_writes_a_manifest_row(tmp_path, server):
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"
    assert download_missing(server, raw_dir, manifest) == (2, 0)          # one file of each kind; the Oct 2 files are before the snapshot
    assert server.fetched == ["doc/fic/20261104f.txt", "doc/fic/Events/20261104fe.txt"]
    records = read_manifest(manifest)
    assert [(r.source, r.file_name, r.is_approximate) for r in records] == [
        ("sunbiz_fic", "20261104f.txt", False), ("sunbiz_fic", "20261104fe.txt", False),
    ]
    assert records[1].source_url == "sftp://sftp.floridados.gov/doc/fic/Events/20261104fe.txt"
    assert download_missing(server, raw_dir, manifest) == (0, 2)          # a second run asks for nothing
    assert len(read_manifest(manifest)) == 2                              # and adds no rows


def test_download_quarterly_unpacks_each_zip_and_records_the_unpacked_file(tmp_path, server):
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"
    before = datetime.now(timezone.utc).replace(microsecond=0)            # the manifest keeps whole seconds
    assert download_quarterly(server, raw_dir, manifest) == (2, 0)
    assert server.fetched == ["doc/quarterly/fic/ficdata.zip", "doc/quarterly/fic/ficevt.zip"]
    assert (raw_dir / "quarterly" / "FICFILE.TXT").read_bytes() == (FIXTURES / "20261104f.txt").read_bytes()
    by_name = {r.file_name: r for r in read_manifest(manifest)}
    assert sorted(by_name) == ["FICEVT.TXT", "FICFILE.TXT"]               # the rows name the UNPACKED files, which is what the raw table names
    record = by_name["FICFILE.TXT"]
    assert record.source_url == "sftp://sftp.floridados.gov/doc/quarterly/fic/ficdata.zip"   # cited to the zip it arrived in
    assert record.size_bytes == (FIXTURES / "20261104f.txt").stat().st_size   # the size of the unpacked file, not of the zip
    assert not record.is_approximate and record.fetched_at_utc >= before  # a measured fetch time: the moment the zip finished downloading
    assert download_quarterly(server, raw_dir, manifest) == (0, 2)        # a second run asks for nothing
    assert len(read_manifest(manifest)) == 2                              # and adds no rows


def test_a_zip_already_on_disk_is_unpacked_with_an_approximate_time(tmp_path, server):
    # The zip was fetched earlier and its content was never unpacked: no measured time exists, so the
    # zip's modification time stands in and the row says so (ruling R23).
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"
    archive = raw_dir / "quarterly" / "ficdata.zip"
    archive.parent.mkdir(parents=True)
    shutil.copy(tmp_path / "server" / "ficdata.zip", archive)
    downloaded = datetime(2026, 12, 1, 15, 0, 0, tzinfo=timezone.utc)
    os.utime(archive, (downloaded.timestamp(), downloaded.timestamp()))
    assert record_snapshot(FILINGS, archive, None, manifest) == 1
    [record] = read_manifest(manifest)
    assert (record.file_name, record.fetched_at_utc, record.is_approximate) == ("FICFILE.TXT", downloaded, True)
    assert record_snapshot(FILINGS, archive, None, manifest) == 0         # a file that has a row gets no second one


def test_inspect_all_prints_counts_and_quarantines_a_bad_daily_file(tmp_path, capsys):
    for fixture in FIXTURES.glob("*.txt"):                                # copy, because quarantine MOVES files
        shutil.copy(fixture, tmp_path / fixture.name)
    (tmp_path / "20261105f.txt").write_bytes((FIXTURES / "20261104f.txt").read_bytes()[:-300])   # a daily file cut off mid-line
    make_zip(tmp_path / "quarterly" / "ficdata.zip", {"FICFILE.TXT": b""})
    snapshot_with_cut_records(tmp_path / "quarterly" / "FICFILE.TXT", good_lines=2000, cut_records=1)
    assert inspect_all(tmp_path, quarantine=True) == 1                    # the cut-off daily file, and nothing else
    printed = capsys.readouterr().out
    assert "snapshot filings: FICFILE.TXT has 2002 lines, 2000 of them 2098 characters and 2 of another length" in printed
    assert "FAIL  20261105f.txt: last line has no line break" in printed
    assert "2026-11-04           6        4" in printed                   # rows per kind for the day
    assert "OK    2 daily files on 1 days" in printed
    assert [p.name for p in (tmp_path / "rejected").iterdir()] == ["20261105f.txt"]
    assert "INVENTED" not in printed and "REDACTED" not in printed        # the module counts lines and never prints what a line holds


def test_a_failing_snapshot_is_reported_and_left_where_it_is(tmp_path, capsys):
    make_zip(tmp_path / "quarterly" / "ficdata.zip", {"FICFILE.TXT": b""})
    snapshot_with_cut_records(tmp_path / "quarterly" / "FICFILE.TXT", good_lines=100, cut_records=5)
    assert inspect_all(tmp_path, quarantine=True) == 1
    assert "FAIL  FICFILE.TXT: 10 of 110 lines are not 2098 characters" in capsys.readouterr().out
    assert (tmp_path / "quarterly" / "FICFILE.TXT").exists() and not (tmp_path / "rejected").exists()
