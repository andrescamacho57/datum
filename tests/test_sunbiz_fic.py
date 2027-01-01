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
import subprocess                           # runs git as a separate program, to list the repo's files
import zipfile                              # builds the small stand-ins for the state's snapshot zips
from datetime import date, datetime, timedelta, timezone   # calendar dates, timestamps, lengths of time and the UTC zone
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
NEXT_SNAPSHOT = date(2027, 1, 3)                               # an invented day for the snapshot after the first one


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


REGISTRATION_SHAPED = re.compile(r"G\d{10,11}")                        # a registration number: G and eleven digits, or ten on the 47 old ones. Nothing is asked of the text around it, so a number glued to other text in a fixed-width line is found too, also when the next field starts with a digit
KNOWN_REGISTRATIONS = {
    "G00000000000",                         # the example number in comments and docs: its running number is all zeros, which the state never issued
    "G01157900038",                         # in docs/access/sunbiz.md since the recon of Sep 15, 2026: owned by a company (owner block marked C, checked Dec 4, 2026)
    "G26000121587",                         # in the notes of checked case 14 in pipeline/seeds/test_set.csv since Dec 9, 2026: its one filled owner block is marked C, a company, in the state's quarterly file (counted Dec 9, 2026)
    "G19000058120",                         # SINSATIONS, in tests/fixtures/report_cases/ since Dec 17, 2026, the real case Andres named: its one owner block is a company, E.M.R.O. CORPORATION, INC., by its document number (stg_sunbiz__fic_owners, counted Dec 17, 2026)
}


def unknown_registration_numbers(text: str) -> set[str]:
    """Every registration-shaped number in the text that is not one of those listed above."""
    return set(REGISTRATION_SHAPED.findall(text)) - KNOWN_REGISTRATIONS


def repo_files(repo: Path) -> list[Path]:
    """Every file git tracks in the repo, and every new file it does not ignore. Ignored files (data/, the secrets files, local drafts) are left out."""
    listed = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                            cwd=repo, check=True, capture_output=True).stdout   # -z ends each name with a zero byte, so a name with a space stays whole
    return [repo / name for name in listed.decode().split("\0") if name]


def files_with_unknown_registration_numbers(paths: list[Path], root: Path) -> tuple[dict[str, int], int]:
    """Read each file as text. Returns {file: how many unknown numbers it holds} and how many files were read.

    Every file is read, a font or an icon too: the state's own events file holds lines with a
    zero byte, so a zero byte does not prove that a file holds no text.
    """
    found, files_read = {}, 0
    for path in paths:
        if not path.is_file():
            continue                        # deleted from disk and still listed, or a folder: nothing to read
        files_read += 1
        numbers = unknown_registration_numbers(path.read_bytes().decode("utf-8", errors="replace"))   # a byte that is not text becomes a marker character, and the digits around it stay
        if numbers:
            found[str(path.relative_to(root))] = len(numbers)             # how many, never which: this output lands in public logs
    return found, files_read


def test_no_file_of_the_repo_holds_a_real_shaped_registration_number():
    # A registration number leads to its owner on the state's search, and 4 owners in 10 are people. Round 1 of leg F1's
    # review found a real number, of a registration owned by one person, written as an "e.g." in four files. So no file
    # of the repo may hold a number of that shape, apart from the ones listed above with their reasons. The files are the
    # ones git lists, in every folder and of every kind: round 2 found that a list of folders left out the study guides
    # at the root, where an example is most likely to be written. data/ is not read: git ignores it, and it is where the
    # real files live.
    repo = Path(__file__).resolve().parents[1]
    paths = repo_files(repo)
    names = {str(path.relative_to(repo)) for path in paths}
    expected = {"README.md", "PROGRESS.md", "CLAUDE.md", "docs/access/sunbiz.md", "pipeline/dbt_project.yml",
                ".github/pull_request_template.md", "tests/test_sunbiz_fic.py", "snowflake/24_fictitious_names_raw.sql"}
    assert expected <= names, expected - names                            # the list reaches the root, the hidden folders and every code folder
    found, files_read = files_with_unknown_registration_numbers(paths, repo)
    assert files_read >= 200, files_read                                  # the repo holds about 280 files: a search that read few of them proves nothing
    assert found == {}, f"real-shaped registration numbers in: {found}"


def test_the_registration_number_search_finds_a_planted_number(tmp_path):
    # The search must be able to fail. Each number is put together here from pieces, so that this file does not hold one.
    # Both end in a running number of zeros, as the example number G00000000000 does, and neither is in any of the
    # state's files this project holds (counted on Dec 4, 2026: 0).
    eleven = "G" + "26" + "000" + "000000"                                # G and eleven digits: the shape of today's numbers
    ten = "G" + "97" + "000" + "00000"                                    # G and ten digits: the shape of the 47 old ones
    (tmp_path / "PROGRESS.md").write_text(f"For example, registration {eleven}.\n")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "line.txt").write_text(f"SOME NAME{ten}  REST OF A FIXED-WIDTH LINE\n")   # glued to the text before it
    (tmp_path / "notes" / "filing.txt").write_text(f"{eleven}1ST INVENTED SHOP".ljust(204) + "\n")   # a registration line: the name follows the number with no gap, and this name starts with a digit
    (tmp_path / "notes" / "event.txt").write_bytes(b"X99999900001" + eleven.encode() + b"INVENTED\0NAME\n")   # an event line with a zero byte in it, as two lines of the state's snapshot have
    (tmp_path / "clean.md").write_text("The example number G00000000000, and a short run of digits G123456789.\n")   # the invented number, and nine digits, which is no number
    paths = sorted(path for path in tmp_path.rglob("*"))
    found, files_read = files_with_unknown_registration_numbers(paths, tmp_path)
    assert found == {"PROGRESS.md": 1, "notes/line.txt": 1, "notes/filing.txt": 1, "notes/event.txt": 1}
    assert files_read == 5                                                # the folder is not counted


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


def make_zip(path: Path, members: dict[str, bytes], written: date = SNAPSHOT_DATE) -> Path:
    """Write a zip holding the given {member name: bytes}, each written at midnight of the given day, as the state's own are."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as bundle:
        for name, content in members.items():
            info = zipfile.ZipInfo(name, date_time=(written.year, written.month, written.day, 0, 0, 0))
            bundle.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
    return path


def test_unpack_writes_each_member_beside_the_zip_with_its_size_and_checksum(tmp_path):
    content = (FIXTURES / "20261104f.txt").read_bytes()
    archive = make_zip(tmp_path / "quarterly" / "ficdata.zip", {"FICFILE.TXT": content})
    [(path, size, checksum)] = unpack(archive, SNAPSHOT_DATE, recorded={})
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
        unpack(archive, SNAPSHOT_DATE, recorded={})                       # and so nothing is unpacked, not even the good member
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
    assert record_snapshot(FILINGS, archive, SNAPSHOT_DATE, None, manifest) == 1
    [record] = read_manifest(manifest)
    assert (record.file_name, record.fetched_at_utc, record.is_approximate) == ("FICFILE.TXT", downloaded, True)
    assert record_snapshot(FILINGS, archive, SNAPSHOT_DATE, None, manifest) == 0   # a file that has a row gets no second one


def replace_zip(server: StandInServer, archive: str, written: date) -> None:
    """The state replaces one of its two zips with the next snapshot's. It holds one record more, so its size differs."""
    member, fixture = SNAPSHOT_MEMBER[archive]
    content = (FIXTURES / fixture).read_bytes()
    make_zip(server.zips / archive, {member: content + content.splitlines(keepends=True)[0]}, written)


def test_the_next_snapshot_is_stored_beside_the_first_under_names_that_start_with_its_date(tmp_path, server, capsys):
    # The state calls every snapshot FICFILE.TXT and FICEVT.TXT. Under those names the next one would overwrite
    # the first on disk, find its name in the manifest already, and be skipped by the upload to Snowflake.
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"
    download_quarterly(server, raw_dir, manifest)                         # the first snapshot, under the state's bare names
    replace_zip(server, "ficdata.zip", NEXT_SNAPSHOT + timedelta(days=1))
    replace_zip(server, "ficevt.zip", NEXT_SNAPSHOT)
    assert download_quarterly(server, raw_dir, manifest) == (2, 0)
    records = read_manifest(manifest)
    assert [r.file_name for r in records] == ["FICFILE.TXT", "FICEVT.TXT", "20270103_FICFILE.TXT", "20270103_FICEVT.TXT"]   # one date for both: the earlier day
    assert not any(r.is_approximate for r in records)
    first, following = (raw_dir / "quarterly" / name for name in ("FICFILE.TXT", "20270103_FICFILE.TXT"))
    assert first.read_bytes() == (FIXTURES / "20261104f.txt").read_bytes()   # the first snapshot is still there, untouched
    assert following.stat().st_size == first.stat().st_size + 2099        # and the next one holds its one record more: 2,098 characters and a line break
    assert download_quarterly(server, raw_dir, manifest) == (0, 2) and len(read_manifest(manifest)) == 4   # a second run asks for nothing and adds nothing
    assert inspect_all(raw_dir) == 0
    assert "snapshot filings: 20270103_FICFILE.TXT has 7 lines" in capsys.readouterr().out   # the inspection reads the snapshot the zips hold


def test_a_corrected_list_does_not_replace_the_file_that_was_loaded(tmp_path, server):
    # Two days after its snapshot the state sends the registrations again, with one record more. The events keep their
    # day, and it is the date of both, so the corrected file would take the name of the first one.
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"
    for archive in SNAPSHOT_MEMBER:
        replace_zip(server, archive, NEXT_SNAPSHOT)
    download_quarterly(server, raw_dir, manifest)
    loaded = raw_dir / "quarterly" / "20270103_FICFILE.TXT"
    content, rows = loaded.read_bytes(), read_manifest(manifest)
    make_zip(server.zips / "ficdata.zip", {"FICFILE.TXT": content + content}, NEXT_SNAPSHOT + timedelta(days=2))
    for _ in range(2):                                                    # the second run downloads nothing, and it must stop all the same
        with pytest.raises(FicInspectionError, match="its FICFILE.TXT is dated 2027-01-03, as 20270103_FICFILE.TXT is, and holds something else"):
            download_quarterly(server, raw_dir, manifest)
    assert loaded.read_bytes() == content and read_manifest(manifest) == rows
    assert not list(raw_dir.rglob("*.part"))
    # What the message says to do: with its row out of the manifest, the next run takes the corrected file and records it.
    manifest.write_text("".join(line for line in manifest.read_text().splitlines(keepends=True) if loaded.name not in line))
    assert download_quarterly(server, raw_dir, manifest) == (0, 2)          # both zips are on disk already
    assert loaded.read_bytes() == content + content
    assert sorted(r.file_name for r in read_manifest(manifest)) == ["20270103_FICEVT.TXT", "20270103_FICFILE.TXT"]


def test_a_run_that_stopped_before_the_manifest_row_is_finished_by_the_next_one(tmp_path, server, monkeypatch):
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"

    def stop(*_):
        raise KeyboardInterrupt                                           # Ctrl+C after the first file was unpacked

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr("datum.sunbiz_fic.append_record", stop)
        download_quarterly(server, raw_dir, manifest)
    assert (raw_dir / "quarterly" / "FICFILE.TXT").exists() and read_manifest(manifest) == []
    assert download_quarterly(server, raw_dir, manifest) == (0, 2)
    assert [(r.file_name, r.is_approximate) for r in read_manifest(manifest)] == [("FICFILE.TXT", True), ("FICEVT.TXT", True)]   # the measured times died with the first run


def test_a_half_replaced_snapshot_waits_for_its_other_half(tmp_path, server):
    raw_dir, manifest = tmp_path / "fic", tmp_path / "fetch_manifest.csv"
    download_quarterly(server, raw_dir, manifest)
    replace_zip(server, "ficdata.zip", NEXT_SNAPSHOT)                     # new registrations beside the old events
    for attempt in (lambda: download_quarterly(server, raw_dir, manifest), lambda: inspect_all(raw_dir)):
        with pytest.raises(FicInspectionError, match="written on 2026-10-03 and 2027-01-03, too far apart to be one snapshot"):
            attempt()
    assert len(read_manifest(manifest)) == 2 and not list(raw_dir.rglob("20270103_*"))   # nothing new is unpacked or recorded
    replace_zip(server, "ficevt.zip", NEXT_SNAPSHOT)                      # a day later the state replaces the other one
    assert download_quarterly(server, raw_dir, manifest) == (1, 1)
    assert [r.file_name for r in read_manifest(manifest)][2:] == ["20270103_FICFILE.TXT", "20270103_FICEVT.TXT"]


@pytest.mark.parametrize("month, day", [(1, 1), (0, 0)])                  # the two ways a zip says that nobody told it a date
def test_a_snapshot_with_no_date_inside_is_refused(tmp_path, server, month, day):
    for archive in SNAPSHOT_MEMBER:
        replace_zip(server, archive, SimpleNamespace(year=1980, month=month, day=day))   # date() refuses month 0
    with pytest.raises(FicInspectionError, match="written on 1980-01-01, before the first snapshot we loaded"):
        download_quarterly(server, tmp_path / "fic", tmp_path / "fetch_manifest.csv")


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
    assert inspect_all(tmp_path, quarantine=True) == 1                    # the next run has not forgotten it
    assert "FAIL  20261105f.txt: rejected by an earlier run and still missing" in capsys.readouterr().out
    shutil.copy(FIXTURES / "20261104f.txt", tmp_path / "20261105f.txt")   # a good copy settles it
    assert inspect_all(tmp_path, quarantine=True) == 0


def test_a_failing_snapshot_is_reported_and_left_where_it_is(tmp_path, capsys):
    make_zip(tmp_path / "quarterly" / "ficdata.zip", {"FICFILE.TXT": b""})
    snapshot_with_cut_records(tmp_path / "quarterly" / "FICFILE.TXT", good_lines=100, cut_records=5)
    assert inspect_all(tmp_path, quarantine=True) == 1
    assert "FAIL  FICFILE.TXT: 10 of 110 lines are not 2098 characters" in capsys.readouterr().out
    assert (tmp_path / "quarterly" / "FICFILE.TXT").exists() and not (tmp_path / "rejected").exists()
