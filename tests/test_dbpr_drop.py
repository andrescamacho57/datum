"""test_dbpr_drop.py: offline tests for src/datum/dbpr_drop.py, which takes in a downloaded DBPR file.

No network and no Snowflake: the snow program is a stand-in written into a temporary folder,
which keeps each "stage" as a folder of files. The DBPR files are cut from real ones
(tests/fixtures/dbpr/README.md).

Run from ~/datum:  pytest
"""

import fcntl
import os
import plistlib
import shutil
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from datum import dbpr_drop
from datum.dbpr import LICENSE_FILE, RAW_DIR
from datum.dbpr_drop import (
    LABEL, LICENSES_STAGE, MANIFEST_STAGE, NOTIFY, Places, Refused, downloaded_at, main, run, saved_from, spec_for, state_name, take_in, undated,
)
from datum.manifest import MANIFEST_PATH, read_manifest, record_fetch, sha256_of

FIXTURES = Path(__file__).parent / "fixtures" / "dbpr"
LICENSES = "CONSTRUCTIONLICENSE_1.csv"
DATED = "20270105_CONSTRUCTIONLICENSE_1.csv"
NEW_YEAR = "contractor_disc_lic_2627.csv"                          # a year DBPR has not published yet
NOVEMBER = datetime(2026, 11, 12, 15, 0, tzinfo=timezone.utc)
JANUARY = datetime(2027, 1, 6, 2, 30, tzinfo=timezone.utc)         # still Jan 5 in Florida

STAND_IN = r'''
import json, pathlib, re, shutil, sys, time
stages, statement = pathlib.Path(sys.argv[1]), sys.argv[-1]
assert sys.argv[2:-1] == ["sql", "-c", "datum", "--format", "json", "-q"], sys.argv
with (stages / "calls.txt").open("a") as calls:
    calls.write(statement + "\n")
trouble = (stages / "trouble.txt").read_text() if (stages / "trouble.txt").exists() else ""
path, stage, overwrite = re.fullmatch(r"PUT 'file://(.+)' @datum\.raw\.(\w+) AUTO_COMPRESS=TRUE OVERWRITE=(TRUE|FALSE)", statement).groups()
if trouble == "asleep":
    time.sleep(30)
if trouble in ("refused", stage):
    sys.exit("a long error that names an account")
if trouble == "not json":
    sys.exit(print("Welcome to Snowflake"))
staged = stages / stage / (pathlib.Path(path).name + ".gz")
staged.parent.mkdir(exist_ok=True)
skipped = overwrite == "FALSE" and staged.exists()
if trouble != "no word" and not skipped:
    shutil.copyfile(path, staged)
print(json.dumps([] if trouble == "no word" else [{"target": staged.name, "status": "SKIPPED" if skipped else "UPLOADED"}]))
sys.exit(trouble == "refused late")
'''


def modified_at(path):
    """Stands in for downloaded_at, because a test can set when a file was changed and not when it was created."""
    return datetime.fromtimestamp(int(path.stat().st_mtime), tz=timezone.utc)


def noted(path, spec):
    """Stands in for saved_from: a browser that got every file from DBPR, because only a Mac keeps such a note."""
    return spec_for(undated(path.name))[0].url


@pytest.fixture
def places(tmp_path, monkeypatch):
    """The folders in a temporary place whose name holds a space, as the real one does, with November's file on record."""
    monkeypatch.delenv(NOTIFY, raising=False)
    monkeypatch.setattr(dbpr_drop, "SETTLE_SECONDS", 0)
    monkeypatch.setattr(dbpr_drop, "downloaded_at", modified_at)
    monkeypatch.setattr(dbpr_drop, "saved_from", noted)
    monkeypatch.setattr(dbpr_drop, "LICENSE_FILE", replace(LICENSE_FILE, min_rows=15))   # the real file has over 200,000 rows
    (tmp_path / "stages").mkdir()
    (tmp_path / "stand_in.py").write_text(STAND_IN)
    snow = tmp_path / "snow"
    snow.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tmp_path}/stand_in.py" "{tmp_path}/stages" "$@"\n')
    snow.chmod(0o755)
    places = Places(home=tmp_path / "DBPR files", data=tmp_path / "Work Streams" / "raw", snow=str(snow))
    for folder in (places.drop, places.to_upload):
        folder.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "construction_license_20.csv", places.stored / LICENSES)
    record_fetch("dbpr", places.stored / LICENSES, LICENSE_FILE.url, fetched_at_utc=NOVEMBER, is_approximate=True, manifest_path=places.manifest)
    return places


def save(path, fixture="construction_license_20.csv", lines=None, at=JANUARY):
    """Write a DBPR file with a given time. Fewer lines make it another version of the file."""
    path.write_bytes(b"".join((FIXTURES / fixture).read_bytes().splitlines(keepends=True)[:lines]))
    os.utime(path, (at.timestamp(), at.timestamp()))
    return path


def drop(places, name=LICENSES, fixture="construction_license_20.csv", lines=None, at=JANUARY):
    """Save a file into the folder, as a browser would."""
    return save(places.drop / name, fixture, lines, at)


def stage(places, name=""):
    return Path(places.snow).parent / "stages" / name


def calls(places):
    return stage(places, "calls.txt").read_text().splitlines() if stage(places, "calls.txt").exists() else []


def trouble(places, kind):
    stage(places, "trouble.txt").write_text(kind)


def new_rows(places):
    return read_manifest(places.manifest)[1:]


def names(folder):
    return sorted(path.name for path in folder.iterdir() if path.is_file())


def assert_not_taken_in(places, name, reason):
    assert names(places.drop) == [] and names(places.not_taken_in) == [name]   # moved, never deleted
    assert reason.lower() in places.log.read_text().lower()
    assert calls(places) == [] and new_rows(places) == [] and names(places.to_upload) == []


# --- A file that is taken in --------------------------------------------------------------------------

def test_a_new_file_is_stored_uploaded_and_recorded_under_the_day_of_its_download(places):
    checksum = sha256_of(drop(places, lines=19))
    assert run(places) == 0
    assert names(places.stored) == [DATED, LICENSES]               # the Florida day, although it is Jan 6 in UTC
    assert names(places.drop) == names(places.to_upload) == []
    row, = new_rows(places)
    assert (row.source, row.file_name, row.source_url) == ("dbpr", DATED, LICENSE_FILE.url)
    assert (row.fetched_at_utc, row.is_approximate, row.sha256) == (JANUARY, True, checksum)
    assert calls(places) == [                                      # the manifest first, so the stage never holds a file with no row
        f"PUT 'file://{places.manifest}' {MANIFEST_STAGE} AUTO_COMPRESS=TRUE OVERWRITE=TRUE",
        f"PUT 'file://{places.to_upload / DATED}' {LICENSES_STAGE} AUTO_COMPRESS=TRUE OVERWRITE=FALSE",
    ]
    assert sha256_of(stage(places, "dbpr_licenses_stage") / f"{DATED}.gz") == sha256_of(places.stored / DATED) == checksum
    taken_in, uploaded = places.log.read_text().splitlines()
    assert taken_in.endswith(f"DBPR file taken in. {LICENSES}: it has 19 rows and is stored as {DATED}.")
    assert uploaded.endswith(f"DBPR file uploaded. {DATED}: it waits in Snowflake until it is loaded.")


def test_a_discipline_file_of_a_new_year_goes_to_its_own_stage(places):
    drop(places, NEW_YEAR, "contractor_disc_lic_19.csv")
    assert run(places) == 0
    row, = new_rows(places)
    assert row.file_name == f"20270105_{NEW_YEAR}" and row.source_url.endswith(f"/pro/cilb/reports/{NEW_YEAR}")
    assert names(stage(places, "dbpr_discipline_stage")) == [f"20270105_{NEW_YEAR}.gz"]


def test_of_two_versions_from_one_day_the_newer_is_taken_in(places):
    drop(places, lines=18, at=JANUARY.replace(hour=1))
    newer = sha256_of(drop(places, "CONSTRUCTIONLICENSE_1 (1).csv", lines=19))
    assert run(places) == 0
    assert [row.sha256 for row in new_rows(places)] == [newer]
    assert names(places.not_taken_in) == [LICENSES] and "already holds a newer one" in places.log.read_text()


def test_a_file_that_is_still_growing_is_read_once_it_is_whole(places, monkeypatch):
    path = drop(places, lines=16)
    rest = (FIXTURES / "construction_license_20.csv").read_bytes().splitlines(keepends=True)[16:19]

    def write_one_more_line(_):
        if rest:
            with path.open("ab") as handle:
                handle.write(rest.pop(0))
            os.utime(path, (JANUARY.timestamp(), JANUARY.timestamp()))

    monkeypatch.setattr(dbpr_drop.time, "sleep", write_one_more_line)
    assert run(places) == 0
    assert "it has 19 rows" in places.log.read_text()


def test_a_file_that_arrives_during_an_upload_is_taken_in_by_the_same_run(places, monkeypatch):
    drop(places, lines=19)
    upload = dbpr_drop.put

    def put(*args, **kwargs):
        if not calls(places):
            drop(places, NEW_YEAR, "contractor_disc_lic_19.csv")
        upload(*args, **kwargs)

    monkeypatch.setattr(dbpr_drop, "put", put)
    assert run(places) == 0
    assert names(places.drop) == [] and [row.file_name for row in new_rows(places)] == [DATED, f"20270105_{NEW_YEAR}"]


# --- A file that is not taken in ----------------------------------------------------------------------

@pytest.mark.parametrize("at", [JANUARY, NOVEMBER])                # downloaded again, or the very file we hold, whose copy keeps its date
def test_a_repeated_file_is_kept_and_not_taken_in(places, at):
    drop(places, at=at)
    (places.stored / LICENSES).unlink()                            # so the dropped file is the only copy there is
    assert run(places) == 0
    assert_not_taken_in(places, LICENSES, "already holds this exact file, downloaded on Nov 12, 2026")


@pytest.mark.parametrize("fixture, lines, reason", [
    ("construction_license_bad_columns.csv", None, "row 5 has 19 columns, expected 22"),
    ("construction_license_truncated.csv", None, "looks cut off"),
    ("construction_license_with_header.csv", None, "looks like a header row"),
    ("construction_license_20.csv", 14, "14 data rows, expected at least 15"),
    ("construction_license_20.csv", 0, "file is empty"),
])
def test_a_broken_file_is_not_taken_in(places, fixture, lines, reason):
    drop(places, fixture=fixture, lines=lines)
    assert run(places) == 0
    assert_not_taken_in(places, LICENSES, reason)


def test_the_log_never_repeats_what_is_in_a_file(places):
    drop(places, NEW_YEAR, "contractor_disc_lic_bad_header.csv")
    run(places)
    line, = places.log.read_text().splitlines()                    # the full error also lists the columns it found
    assert line.endswith(f"DBPR file not taken in. {NEW_YEAR}: header changed.")


def test_a_file_of_an_unknown_kind_is_kept_and_not_uploaded(places):
    drop(places, "hrfood1.csv")
    run(places)
    assert_not_taken_in(places, "hrfood1.csv", "does not know this file's layout yet")


def test_an_older_file_than_the_one_we_hold_is_not_taken_in(places):
    drop(places, lines=19, at=datetime(2026, 11, 1, tzinfo=timezone.utc))
    run(places)
    assert_not_taken_in(places, LICENSES, "already holds a newer one, downloaded on Nov 12, 2026")


@pytest.mark.parametrize("still_away", [True, False])              # whether Snowflake is out of reach for the second run too
def test_a_second_version_from_the_same_day_never_replaces_the_first(places, still_away):
    first = sha256_of(drop(places, lines=18, at=JANUARY.replace(hour=1)))
    trouble(places, "refused")
    assert run(places) == 1
    drop(places, lines=19)
    trouble(places, "refused" if still_away else "")
    assert run(places) == (1 if still_away else 0)
    assert [row.sha256 for row in new_rows(places)] == [first]
    assert sha256_of((places.to_upload if still_away else places.stored) / DATED) == first
    assert names(places.not_taken_in) == [LICENSES] and "another version from the same day was taken in before it" in places.log.read_text()


@pytest.mark.parametrize("folder", ["stored", "to_upload"])
def test_a_file_on_disk_that_has_no_row_is_never_overwritten(places, folder):
    there = save(getattr(places, folder) / DATED, lines=17)
    checksum = sha256_of(there)
    with pytest.raises(Refused, match="another version from the same day"):
        take_in(places, drop(places, lines=19))
    assert sha256_of(there) == checksum and names(places.drop) == [LICENSES]


def test_a_second_version_is_refused_when_the_first_is_only_on_record(places):
    drop(places, lines=18, at=JANUARY.replace(hour=1))
    run(places)
    (places.stored / DATED).unlink()                               # the stage still has the first version under this name and would skip the second
    drop(places, lines=19)
    run(places)
    assert len(new_rows(places)) == 1 and names(places.not_taken_in) == [LICENSES]


def browsers_note(monkeypatch, *addresses, download=f"0083;{int(JANUARY.timestamp()):x};Safari;11111111-2222"):
    """Have the Mac's xattr program answer as it does for a file with these addresses and this download record. No address means no note."""
    asked = []
    note = addresses[0] if addresses and not isinstance(addresses[0], str) else list(addresses)
    answers = {"-px": plistlib.dumps(note, fmt=plistlib.FMT_BINARY).hex(" ").upper() + "\n" if addresses else "", "-p": download + "\n"}
    monkeypatch.setattr(dbpr_drop, "saved_from", saved_from)
    monkeypatch.setattr(dbpr_drop.subprocess, "run", lambda words, **_: asked.append(words) or SimpleNamespace(stdout=answers[words[1]]))
    return asked


@pytest.mark.parametrize("addresses", [
    ["https://example.org/CONSTRUCTIONLICENSE_1.csv", LICENSE_FILE.url],   # only the page that linked to it was DBPR's
    ["https://www2.myfloridalicense.com.example.org/CONSTRUCTIONLICENSE_1.csv"],
    ["https://www2.myfloridalicense.com@example.org/CONSTRUCTIONLICENSE_1.csv"],
    ["https://[www2.myfloridalicense.com/CONSTRUCTIONLICENSE_1.csv"],
    [LICENSE_FILE.url.replace("https", "http")],                   # anyone on the way could have changed it
    [{"address": LICENSE_FILE.url}], [[7]], [[]], [""],            # a note of another shape
])
def test_a_file_whose_note_names_another_site_is_not_taken_in(places, monkeypatch, addresses):
    drop(places, lines=19)
    browsers_note(monkeypatch, *addresses)
    assert run(places) == 0
    assert_not_taken_in(places, LICENSES, "the browser's note does not say that it came from www2.myfloridalicense.com")


def test_a_file_without_a_note_is_taken_in_under_the_address_dbpr_publishes(places, monkeypatch):
    """Chrome left no note on the first real files, on Dec 24, 2026. Their download record looked like this one."""
    licenses = drop(places, "CONSTRUCTIONLICENSE_1 (1).csv", lines=19)
    discipline = drop(places, NEW_YEAR, "contractor_disc_lic_19.csv")
    browsers_note(monkeypatch, download=f"0283;{int(JANUARY.timestamp()):x};Chrome;11111111-2222")
    take_in(places, licenses)
    take_in(places, discipline)
    first, second = new_rows(places)
    assert (first.file_name, first.source_url, first.fetched_at_utc) == (DATED, LICENSE_FILE.url, JANUARY)
    assert second.source_url == dbpr_drop.spec_for(NEW_YEAR)[0].url != LICENSE_FILE.url


@pytest.mark.parametrize("download", [
    "",                                                            # no record at all
    f"0281;{int(JANUARY.timestamp()):x};;11111111-2222",           # a copy that lost the app, as one did on the Mac on Dec 24, 2026
    f"0083;{int(JANUARY.timestamp()) - 86_401:x};Safari;11111111-2222",   # copied on a later day, so the file looks newer than it is
    f"0083;{int(JANUARY.timestamp()) + 86_401:x};Safari;11111111-2222",   # unpacked from a zip, which brings its own older time
])
@pytest.mark.parametrize("addresses", [[LICENSE_FILE.url], []])    # with a note of the address, and without one
def test_a_copy_or_an_unpacked_file_is_not_taken_in(places, monkeypatch, download, addresses):
    drop(places, lines=19)
    browsers_note(monkeypatch, *addresses, download=download)
    assert run(places) == 0
    assert_not_taken_in(places, LICENSES, "it looks like a copy or like a file from a zip")


def test_a_file_waits_when_its_note_cannot_be_looked_up(places, monkeypatch):
    def no_program(*_, **__):
        raise OSError("no more programs can start")

    drop(places, lines=19)
    monkeypatch.setattr(dbpr_drop, "saved_from", saved_from)
    monkeypatch.setattr(dbpr_drop.subprocess, "run", no_program)
    assert run(places) == 1
    assert names(places.drop) == [LICENSES] and "DBPR file is waiting" in places.log.read_text()


def test_the_address_on_record_is_the_one_the_browser_noted(places, monkeypatch):
    moved = "https://www2.myfloridalicense.com/a-new%5Cfolder/CONSTRUCTIONLICENSE_1.csv"   # Snowflake reads a bare backslash as an escape
    path = drop(places, lines=19)
    asked = browsers_note(monkeypatch, moved.replace("%5C", "\\") + "?token=1#top", "https://www2.myfloridalicense.com/")   # a passing token stays out of the list
    take_in(places, path)
    row, = new_rows(places)
    assert row.source_url == moved
    assert asked[:2] == [["/usr/bin/xattr", "-px", "com.apple.metadata:kMDItemWhereFroms", str(path)], ["/usr/bin/xattr", "-p", "com.apple.quarantine", str(path)]]


def test_two_refused_files_with_one_name_are_both_kept(places):
    for _ in range(2):
        drop(places)
        run(places)
    assert names(places.not_taken_in) == ["CONSTRUCTIONLICENSE_1 2.csv", LICENSES]


@pytest.mark.parametrize("name", [LICENSES, "CONSTRUCTIONLICENSE_1 (1).csv", "CONSTRUCTIONLICENSE_1(2).csv", "CONSTRUCTIONLICENSE_1-1.csv", "CONSTRUCTIONLICENSE_1 2.csv", "CONSTRUCTIONLICENSE_1 (1) 2.csv"])
def test_what_a_browser_adds_to_a_name_is_ignored(name):
    assert state_name(name) == LICENSES


@pytest.mark.parametrize("name", ["contractor_disc_lic_2628.csv", "contractor_disc_lic_26.csv", "contractor_disc_lic_２５２６.csv", "CONSTRUCTIONLICENSE_2.csv",
                                  "CONSTRUCTIONLICENSE_1.csv.txt", "CONSTRUCTIONLICENSE_1.csv\n", "x'; DROP TABLE t; --.csv"])
def test_a_name_that_dbpr_does_not_use_is_refused(name):
    with pytest.raises(Refused):
        spec_for(name)


def test_what_is_not_a_finished_file_is_left_alone(places):
    for name in (".DS_Store", "CONSTRUCTIONLICENSE_1.csv.crdownload", "x7Qk.csv.part"):
        (places.drop / name).write_text("x")
    (places.drop / LICENSES).touch()                               # Firefox holds the name with an empty file until the .part file is whole
    (places.drop / "CONSTRUCTIONLICENSE_1.csv.download").mkdir()    # Safari downloads into a folder
    (places.drop / NEW_YEAR).symlink_to(FIXTURES / "contractor_disc_lic_19.csv")   # a shortcut to a file elsewhere
    assert run(places) == 0
    assert len(list(places.drop.iterdir())) == 6 and not places.log.exists()


def test_an_unfinished_download_holds_up_no_other_file(places):
    (places.drop / "x7Qk.csv.part").write_text("x")
    drop(places, lines=19)
    run(places)
    assert names(places.stored) == [DATED, LICENSES]


# --- When something goes wrong ------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["refused", "refused late", "no word", "not json", "asleep", "fetch_manifest_stage", "dbpr_licenses_stage"])
def test_a_file_waits_until_snowflake_has_it_and_its_row(places, monkeypatch, kind):
    monkeypatch.setattr(dbpr_drop, "UPLOAD_TIMEOUT_SECONDS", 1 if kind == "asleep" else 60)
    drop(places, lines=19)
    trouble(places, kind)
    assert run(places) == 1
    assert names(places.drop) == [] and names(places.to_upload) == [DATED] and len(new_rows(places)) == 1
    log = places.log.read_text()
    assert "DBPR file is waiting" in log and "DBPR file uploaded" not in log and "account" not in log
    if kind == "fetch_manifest_stage":
        assert not stage(places, "dbpr_licenses_stage").exists()    # a file never goes up before its row

    trouble(places, "")
    assert run(places) == 0
    assert names(places.stored) == [DATED, LICENSES] and len(new_rows(places)) == 1
    assert (stage(places, "fetch_manifest_stage") / "fetch_manifest.csv.gz").read_bytes() == places.manifest.read_bytes()


def test_a_missing_snow_program_leaves_the_file_waiting(places):
    drop(places, lines=19)
    assert run(replace(places, snow="/no/such/snow")) == 1
    assert names(places.to_upload) == [DATED] and "FileNotFoundError" in places.log.read_text()


def test_a_path_with_a_quote_mark_never_reaches_snowflake(places):
    drop(places, lines=19)
    assert run(replace(places, data=places.home.parent / "x'; DROP TABLE t; --")) == 1
    assert calls(places) == []


@pytest.mark.parametrize("steps_done", [0, 1, 2])                  # it stopped before the row was written, before the upload, or before the last move
def test_a_run_that_stopped_halfway_is_finished_by_the_next(places, steps_done):
    path = save(places.to_upload / DATED, lines=19)
    if steps_done > 0:
        record_fetch("dbpr", path, LICENSE_FILE.url, fetched_at_utc=JANUARY, is_approximate=True, manifest_path=places.manifest)
    if steps_done > 1:
        stage(places, "dbpr_licenses_stage").mkdir()
        shutil.copyfile(path, stage(places, "dbpr_licenses_stage") / f"{DATED}.gz")   # Snowflake now answers SKIPPED
    drop(places, lines=19)                                         # and the same file is saved once more: it is on record by the time it is read
    assert run(places) == 0
    row, = new_rows(places)
    assert (row.file_name, row.fetched_at_utc, row.source_url, row.sha256) == (DATED, JANUARY, LICENSE_FILE.url, sha256_of(places.stored / DATED))
    assert names(places.to_upload) == [] and names(stage(places, "dbpr_licenses_stage")) == [f"{DATED}.gz"]
    assert names(places.not_taken_in) == [LICENSES] and "already holds this exact file" in places.log.read_text()


@pytest.mark.parametrize("fault", ["the file is moved away", "it cannot be set aside", "an error nobody foresaw"])
def test_an_error_with_one_file_is_told_and_does_not_stop_the_others(places, monkeypatch, fault):
    bad = drop(places, NEW_YEAR, "contractor_disc_lic_bad_header.csv")
    drop(places, lines=19, at=JANUARY.replace(hour=1))             # older, so it is read after the bad one

    def fail(places, path, *_):
        raise RuntimeError("a disk error") if fault == "an error nobody foresaw" else PermissionError("no access")

    if fault == "the file is moved away":
        monkeypatch.setattr(dbpr_drop.time, "sleep", lambda _: bad.unlink(missing_ok=True))
    else:
        monkeypatch.setattr(dbpr_drop, "set_aside", fail)
    assert run(places) == 1
    assert [row.file_name for row in new_rows(places)] == [DATED] and names(places.stored) == [DATED, LICENSES]
    told, = [line for line in places.log.read_text().splitlines() if NEW_YEAR in line]
    assert "DBPR file is waiting" in told and "The next try is within the hour" in told and "a disk error" not in told


def test_a_second_run_at_the_same_time_does_nothing(places):
    drop(places, lines=19)
    places.program.mkdir()
    with (places.program / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)                           # shared, so only a run that wants the folder for itself is stopped
        assert run(places) == 0
    assert calls(places) == [] and names(places.drop) == [LICENSES]


# --- The Mac ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("facts, expected", [
    (SimpleNamespace(st_birthtime=JANUARY.timestamp() + 0.7, st_mtime=NOVEMBER.timestamp()), JANUARY),   # a Mac: when the file was created, and not when it was changed
    (SimpleNamespace(st_mtime=NOVEMBER.timestamp()), NOVEMBER),    # Linux does not know when a file was created
])
def test_the_download_time_is_when_the_file_was_created(facts, expected):
    assert downloaded_at(SimpleNamespace(stat=lambda: facts)) == expected


def test_nothing_in_a_file_name_is_read_as_a_command_or_as_a_line_of_the_log(places, monkeypatch):
    shown = []
    monkeypatch.setattr(dbpr_drop.subprocess, "run", lambda words, **_: shown.append(words))
    name = "-e do shell script.csv\nJan 5, 2027 9:30 PM  DBPR file taken in"
    drop(places, name)
    assert run(places) == 0 and shown == []                        # run by hand it prints its lines, and shows no notification
    monkeypatch.setenv(NOTIFY, "1")
    drop(places, name)
    assert run(places) == 0
    words, = shown
    options = [word for flag, word in zip(words[1::2], words[2::2]) if flag == "-e"]
    title, text = words[1 + 2 * len(options):]
    assert options == ["on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run"]
    assert title == "DBPR file not taken in" and text.startswith("-e do shell script.csv?Jan 5")
    assert len(places.log.read_text().splitlines()) == 2           # one line for each run


def test_the_program_works_in_the_repos_own_data_folder():
    places = Places(home=Path("anywhere"))
    assert (places.stored, places.manifest) == (RAW_DIR, MANIFEST_PATH)


@pytest.fixture
def mac(places, monkeypatch):
    """A made-up home folder, and a launchctl that only writes down what it was asked."""
    asked, real, refused = [], subprocess.run, []

    def fake(words, **kwargs):
        if words[0] != "/bin/launchctl":
            return real(words, **kwargs)
        asked.append(list(words[1:]))
        return subprocess.CompletedProcess(words, 5 if words[1] in refused else 0, "", "an input or output error")

    monkeypatch.setattr(dbpr_drop.subprocess, "run", fake)
    monkeypatch.setenv("HOME", str(places.home.parent))
    monkeypatch.setenv("PATH", f"{places.home.parent}{os.pathsep}{os.environ['PATH']}")   # where the stand-in for snow is
    return SimpleNamespace(asked=asked, refused=refused, settings=places.home.parent / "Library" / "LaunchAgents" / f"{LABEL}.plist", session=f"gui/{os.getuid()}", run=real)


def test_install_gives_the_mac_a_copy_that_works_without_the_repo(places, mac):
    assert main(["dbpr_drop.py", "install", str(places.data)]) == 0
    assert mac.asked == [["bootout", f"{mac.session}/{LABEL}"], ["bootstrap", mac.session, str(mac.settings)]]   # an earlier job goes first
    job = plistlib.loads(mac.settings.read_bytes())
    assert job["Label"] == LABEL and job["StartInterval"] == 3600
    assert job["WatchPaths"] == [str(places.drop)]                 # that folder alone: the log and the lock change on every run
    assert job["EnvironmentVariables"].pop(NOTIFY)                 # not in this test, which may run on a Mac that a person is using
    assert not any(str(Path(dbpr_drop.__file__).parent) in word for word in job["ProgramArguments"])   # no file of the branch that is checked out

    waiting = save(places.to_upload / DATED, lines=19)             # already taken in, because Linux has no note to check
    record_fetch("dbpr", waiting, LICENSE_FILE.url, manifest_path=places.manifest)
    done = mac.run(job["ProgramArguments"], env={"HOME": str(places.home.parent), **job["EnvironmentVariables"]}, cwd="/", capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert names(places.stored) == [DATED, LICENSES] and names(stage(places, "dbpr_licenses_stage")) == [f"{DATED}.gz"]


def test_install_changes_nothing_when_snow_is_not_there(places, mac, monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")
    assert main(["dbpr_drop.py", "install", str(places.data)]) == 1
    assert mac.asked == [] and not mac.settings.exists()


def test_install_says_so_when_macos_refuses_the_job(places, mac, capsys):
    mac.refused.append("bootstrap")
    assert main(["dbpr_drop.py", "install", str(places.data)]) == 5
    assert "macOS did not start the job: an input or output error" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["install", "run"])
def test_a_data_folder_without_the_list_of_files_is_refused(places, mac, command):
    other = places.home.parent / "another checkout"                # git makes a new worktree without a data folder
    drop(places, lines=19)
    assert main(["dbpr_drop.py", command, str(other)]) == 1
    assert mac.asked == [] and calls(places) == [] and not other.exists() and names(places.drop) == [LICENSES]
    assert "DBPR folder cannot work" in places.log.read_text()


def test_the_job_never_moves_to_another_data_folder_by_itself(places, mac, capsys):
    main(["dbpr_drop.py", "install", str(places.data)])
    before, other = mac.settings.read_bytes(), places.home.parent / "another checkout"
    shutil.copytree(places.data, other)
    mac.asked.clear()
    drop(places, lines=19)
    for command in ("install", "run"):
        assert main(["dbpr_drop.py", command, str(other)]) == 1
        assert "run uninstall first" in capsys.readouterr().out
    assert mac.asked == [] and calls(places) == [] and mac.settings.read_bytes() == before
    assert main(["dbpr_drop.py", "install", str(places.data)]) == 0   # the same folder is fine, so a changed program can be installed


def test_uninstall_stops_the_job_and_keeps_the_files(places, mac):
    main(["dbpr_drop.py", "install", str(places.data)])
    drop(places)
    mac.asked.clear()
    assert main(["dbpr_drop.py", "uninstall"]) == 0
    assert mac.asked == [["bootout", f"{mac.session}/{LABEL}"]] and not mac.settings.exists()
    assert names(places.drop) == [LICENSES]


@pytest.mark.parametrize("words", [[], ["download"], ["run", "a", "b"]])
def test_any_other_command_only_says_how_to_use_it(words, capsys):
    assert main(["dbpr_drop.py", *words]) == 2
    assert "run|install|uninstall" in capsys.readouterr().out
