"""test_tax_roll.py: offline tests for src/datum/tax_roll.py (business property tax roll, leg N1).

The files come from tests/fixtures/tax_roll/, cut from the state's and Jacksonville's real files
(README.md there says how). No test touches the network: each download is handed a stand-in for
the request function, which zips a fixture in memory when it is asked for a zip.

Run from ~/datum:  pytest tests/test_tax_roll.py
"""

import csv
import io
import json
import re
import time
import zipfile
from datetime import date
from pathlib import Path

import pytest

from datum import tax_roll
from datum.http_fetch import TooManyRequests
from datum.manifest import read_manifest, record_fetch, sha256_of
from datum.tax_roll import (
    DUVAL_KEEP, DUVAL_PAGE, KEEP, LISTING, TaxRollError,
    check_disk, download_duval, download_state, duval_rows, keep_state_file, main, newest_duval_file, only_member, state_zips, validate,
)

FIXTURES = Path(__file__).parent / "fixtures" / "tax_roll"
STATE_FILE = (FIXTURES / "NAP26F202601.csv").read_bytes()      # Duval is county 26
DUVAL_FILE = (FIXTURES / "dcpao_tangible.txt").read_bytes()
PAGE = (FIXTURES / "data_offerings.html").read_text(encoding="utf-8")
FOLDER_ANSWER = (FIXTURES / "nap_folder.json").read_bytes()    # the state's folder: one zip for each of the 67 counties
DUVAL_NAME = "NAP26F202601_20260928T175042Z.csv"               # the state's name for the file, and when the folder says the zip last changed
NEVER_KEPT = "111111"                                          # what the fixtures hold in every money column
A_NAME = re.compile("POOL|PINCH|BARNES|BOOKSELLERS|RYMAX|PILATES|SAN JOSE|INVENTED|ADVISORS")   # one of the fixtures' owners, stores or streets. No message may hold one
TODAY = date(2026, 12, 24)


def zipped(files: dict[str, bytes], packing: int = zipfile.ZIP_STORED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", packing) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def two_accounts_are_enough(monkeypatch):
    monkeypatch.setitem(tax_roll.MIN_ROWS, "tax_roll", 2)
    monkeypatch.setitem(tax_roll.MIN_ROWS, "duval_tax_roll", 2)


@pytest.fixture
def all_but(tmp_path):
    """Makes a raw folder and a manifest that hold every county except the ones named."""
    def make(*missing: str) -> tuple[Path, Path]:
        raw, manifest = tmp_path / "raw", tmp_path / "manifest.csv"
        raw.mkdir()
        for county, (_, version) in state_zips(lambda url: FOLDER_ANSWER).items():
            if county not in missing:
                path = raw / f"NAP{county}F202601_{version}.csv"
                path.touch()
                record_fetch("tax_roll", path, "https://example.org/x.zip", manifest_path=manifest)
        return raw, manifest
    return make


class StateServer:
    """Answers the folder, then a zip for any county. It refuses as often as told before it hands one over."""

    def __init__(self, refusals: int = 0, retry_after: int = 120, names: dict[str, str] | None = None, folder: bytes = FOLDER_ANSWER):
        self.refusals, self.retry_after, self.names, self.folder, self.asked, self.pauses = refusals, retry_after, names or {}, folder, [], []
        self.damaged = ""                                      # a county whose zip arrives with a broken inside
        self.folder_refusals = 0                               # how often it refuses the list of the files

    def ask(self, url: str) -> bytes:
        self.asked.append(url)
        if url == LISTING and self.folder_refusals:
            self.folder_refusals -= 1
            raise TooManyRequests(url, retry_after_seconds=self.retry_after)
        if url == LISTING:
            return self.folder
        if self.refusals:
            self.refusals -= 1
            raise TooManyRequests(url, retry_after_seconds=self.retry_after)
        county = next(county for county, (name, _) in state_zips(lambda _: FOLDER_ANSWER).items() if url.endswith(name.replace(" ", "%20")))
        content = STATE_FILE.replace(b'\n26,', f'\n{county},'.encode())
        answer = zipped({self.names.get(county, f"NAP{county}F202601.csv"): content})
        return answer.replace(b"SAN JOSE", b"SAN\x00JOSE") if county == self.damaged else answer

    def pause(self, seconds: float) -> None:
        self.pauses.append(seconds)


# --- the state's copy ---------------------------------------------------------------------

def test_the_folder_gives_one_zip_and_its_version_for_each_of_the_67_counties():
    zips = state_zips(lambda url: FOLDER_ANSWER)
    assert len(zips) == 67
    assert zips["26"] == ("Duval 26 Final TPP 2026.zip", "20260928T175042Z")
    assert zips["12"] == ("Baker 12 Final TPP 2026.zip", "20261102T143558Z")


@pytest.mark.parametrize("change", [
    lambda listed: listed[1:],                                                       # a missing county would read as "no stores there"
    lambda listed: [*listed, listed[0] | {"Name": listed[0]["Name"].replace("2026", "2025")}],   # nothing says which of two zips counts
    lambda listed: [listed[0] | {"TimeLastModified": "../../20260928T175042Z"}, *listed[1:]],    # it would become part of a path
    lambda listed: [*listed, listed[0] | {"Name": "Baker 12 Final TPP 2026 VAB.zip"}],           # it can be a county's newer roll, so passing it over would keep the old one in use
])
def test_a_folder_without_exactly_one_zip_per_county_is_refused(change):
    listed = json.loads(FOLDER_ANSWER)["value"]
    with pytest.raises(TaxRollError, match="expected one for each of 67"):
        state_zips(lambda url: json.dumps({"value": change(listed)}).encode())


@pytest.mark.parametrize("answer", [b"<html>back soon</html>", b'{"error": "back soon"}', b'{"value": null}'])
def test_an_answer_that_is_no_list_of_files_is_reported(answer):
    with pytest.raises(TaxRollError, match="is not a list of files"):
        state_zips(lambda url: answer)


def test_only_the_missing_county_is_fetched(all_but, two_accounts_are_enough):
    raw, manifest = all_but("26")
    server = StateServer()
    assert download_state(raw, manifest, server.ask, server.pause) == []
    assert server.asked[1:] == ["https://floridarevenue.com/property/dataportal/Documents/PTO%20Data%20Portal/Tax%20Roll%20Data%20Files/NAP/2026F/Duval%2026%20Final%20TPP%202026.zip"]
    assert server.pauses == [300]                              # five minutes, also before the first file
    record = read_manifest(manifest)[-1]
    assert (record.source, record.file_name, record.source_url, record.sha256) == ("tax_roll", DUVAL_NAME, server.asked[1], sha256_of(raw / DUVAL_NAME))
    again = StateServer()
    assert download_state(raw, manifest, again.ask, again.pause) == [] and again.asked == [LISTING]   # a second run finds all 67


def test_a_county_whose_zip_the_state_replaced_is_fetched_again_under_a_new_name(all_but, two_accounts_are_enough):
    # The new zip may hold a second roll, or a corrected first one with the same name inside. Either way
    # the old file stays, and Snowflake sees a name it has not loaded.
    raw, manifest = all_but()
    listed = json.loads(FOLDER_ANSWER)["value"]
    for entry in listed:
        if entry["Name"].startswith(("Baker 12 ", "Duval 26 ")):
            entry["TimeLastModified"] = "2027-01-05T09:00:00Z"
    server = StateServer(names={"12": "NAP12F202602VAB.csv"}, folder=json.dumps({"value": listed}).encode())
    assert download_state(raw, manifest, server.ask, server.pause) == []
    assert len(server.asked) == 3 and server.pauses == [300, 300]
    assert (raw / "NAP12F202602VAB_20270105T090000Z.csv").exists()
    assert (raw / "NAP26F202601_20270105T090000Z.csv").exists() and (raw / DUVAL_NAME).exists()


def test_a_file_without_its_manifest_row_is_fetched_again(all_but, two_accounts_are_enough):
    # A run that is stopped between the file and its row leaves this behind.
    raw, manifest = all_but("26")
    keep_state_file(zipped({"NAP26F202601.csv": STATE_FILE}), "https://example.org/x.zip", "26", "20260928T175042Z", raw)
    server = StateServer()
    download_state(raw, manifest, server.ask, server.pause)
    assert read_manifest(manifest)[-1].file_name == DUVAL_NAME


def test_a_county_whose_file_is_refused_does_not_stop_the_others(all_but, two_accounts_are_enough, capsys):
    raw, manifest = all_but("12", "13", "14")
    server = StateServer(names={"12": "NAP12F202501.csv"})     # last year's roll in this year's zip
    server.damaged = "13"
    assert download_state(raw, manifest, server.ask, server.pause) == ["12", "13"]
    assert [path.name[:5] for path in sorted(raw.iterdir())][:3] == ["NAP11", "NAP14", "NAP15"]   # and nothing half-written of 12 or 13
    out = capsys.readouterr().out
    assert "FAIL  county 12: the zip of county 12 holds 'NAP12F202501.csv'" in out and "FAIL  county 13: the zip cannot be read" in out


def test_exactly_the_agreed_columns_reach_the_disk(tmp_path, two_accounts_are_enough):
    path = keep_state_file(zipped({"NAP26F202601.csv": STATE_FILE}), "https://example.org/x.zip", "26", "20260928T175042Z", tmp_path)
    assert path.name == DUVAL_NAME
    header, _, bookstore = csv.reader(path.read_text(encoding="utf-8").splitlines())
    assert tuple(header) == KEEP
    assert bookstore == ["26", "8929260000", "2026", "459210", "BARNES & NOBLE BOOKSELLERS INC", "C/O TAX ADVISORS GROUP", "DALLAS", "TX", "32223", "11112 SAN JOSE BLVD 8", "JACKSONVILLE", "32223"]
    assert NEVER_KEPT in STATE_FILE.decode("utf-8") and NEVER_KEPT not in path.read_text(encoding="utf-8")   # no tax value and no exemption


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "latin-1"])
def test_a_letter_outside_ascii_survives(tmp_path, two_accounts_are_enough, encoding):
    text = STATE_FILE.decode("utf-8").replace("POOL & PATIO", "PEÑA & PATIO")
    path = keep_state_file(zipped({"NAP26F202601.csv": text.encode(encoding)}), "https://example.org/x.zip", "26", "20260928T175042Z", tmp_path)
    assert "PEÑA & PATIO SOURCE INC" in path.read_text(encoding="utf-8")


def test_a_refused_file_is_asked_for_again_after_longer_and_longer_waits(all_but, two_accounts_are_enough):
    server = StateServer(refusals=3)
    assert download_state(*all_but("26"), server.ask, server.pause) == []
    assert server.pauses == [300, 120, 240, 480]


def test_a_refused_list_of_the_files_is_asked_for_again_too(all_but, two_accounts_are_enough):
    server = StateServer()
    server.folder_refusals = 1
    assert download_state(*all_but("26"), server.ask, server.pause) == []
    assert server.pauses == [120, 300]


@pytest.mark.parametrize("retry_after, waits", [(7200, [7200]), (7201, []), (10**8, [])])
def test_a_server_that_asks_for_more_than_two_hours_ends_the_run(all_but, retry_after, waits):
    server = StateServer(refusals=99, retry_after=retry_after)
    with pytest.raises(TooManyRequests):
        download_state(*all_but("26"), server.ask, server.pause)
    assert server.pauses == [300, *waits]


@pytest.mark.parametrize("retry_after, waits", [(1000, [1000, 2000]), (0, [300, 600])], ids=["a longer one than ours", "none named"])
def test_the_server_says_how_long_to_wait(all_but, two_accounts_are_enough, retry_after, waits):
    server = StateServer(refusals=2, retry_after=retry_after)
    download_state(*all_but("26"), server.ask, server.pause)
    assert server.pauses == [300, *waits]


def test_the_run_stops_when_the_server_keeps_refusing(all_but):
    raw, manifest = all_but("26")
    server = StateServer(refusals=99)
    with pytest.raises(TooManyRequests):
        download_state(raw, manifest, server.ask, server.pause)
    assert server.pauses == [300, 120, 240, 480, 960, 1920]
    assert not (raw / DUVAL_NAME).exists()


A_ROW = b'"POOL & PATIO SOURCE INC"'


@pytest.mark.parametrize("files, problem", [
    ({"NAP26F202601.csv": STATE_FILE, "readme.txt": b""}, "expected one file of up to 500000000 bytes in the zip"),
    ({"NAP27F202601.csv": STATE_FILE}, "the zip of county 26 holds 'NAP27F202601.csv'"),
    ({"NAP26P202601.csv": STATE_FILE}, "the zip of county 26 holds 'NAP26P202601.csv'"),              # a preliminary roll
    ({"../NAP26F202601.csv": STATE_FILE}, "the zip of county 26 holds"),
    ({"NAP26F202601.csv": b""}, "has no column CO_NO"),
    ({"NAP26F202601.csv": STATE_FILE.replace(b"PHY_ADDR", b"SITE_ADDR")}, "has no column PHY_ADDR"),
    ({"NAP26F202601.csv": STATE_FILE.replace(A_ROW, A_ROW + b',"ONE FIELD MORE"')}, "row 2 has 37 fields, expected 36"),
    ({"NAP26F202601.csv": STATE_FILE.replace(A_ROW + b",", b"")}, "row 2 has 35 fields, expected 36"),
    ({"NAP26F202601.csv": STATE_FILE.replace(A_ROW, b'"POOL "THE BEST", PATIO"')}, "cannot be read"),
    ({"NAP26F202601.csv": STATE_FILE}, "2 accounts, expected at least 50"),
])
def test_a_county_file_in_another_shape_leaves_nothing_behind(tmp_path, files, problem):
    with pytest.raises(TaxRollError, match=problem) as refusal:
        keep_state_file(zipped(files), "https://example.org/x.zip", "26", "20260928T175042Z", tmp_path)
    assert list(tmp_path.iterdir()) == [] and not A_NAME.search(str(refusal.value))   # the message goes to a log, and an owner can be a person


def test_a_zip_that_is_too_large_or_packed_in_another_way_is_refused_unread(monkeypatch):
    def read(*_):
        raise AssertionError("it was unpacked")

    monkeypatch.setattr(zipfile.ZipFile, "read", read)
    monkeypatch.setattr(tax_roll, "MAX_BYTES", 1000)
    for content, packing in ((b"0" * 1001, zipfile.ZIP_DEFLATED), (b"0", zipfile.ZIP_BZIP2), (b"0", zipfile.ZIP_LZMA)):
        with pytest.raises(TaxRollError, match="expected one file of up to 1000 bytes in the zip, packed the usual way"):
            only_member(zipped({"NAP26F202601.csv": content}, packing), "https://example.org/x.zip")


def flipped(zip_bytes: bytes, place: int, bit: int) -> bytes:
    changed = bytearray(zip_bytes)
    changed[place] ^= bit
    return bytes(changed)


PACKED = zipped({"NAP26F202601.csv": STATE_FILE}, zipfile.ZIP_DEFLATED)


@pytest.mark.parametrize("damaged", [
    PACKED[:-30],                                              # cut off, so the list of its files is gone
    flipped(PACKED, 200, 0xFF),                                # one byte of the packed rows
    flipped(flipped(PACKED, 6, 1), PACKED.index(b"PK\x01\x02") + 8, 1),   # says that it needs a password
], ids=["cut off", "a wrong byte", "a password"])
def test_a_zip_that_cannot_be_unpacked_is_reported(damaged):
    assert only_member(PACKED, "x")[1] == STATE_FILE.decode("utf-8")
    with pytest.raises(TaxRollError, match="the zip cannot be read"):
        only_member(damaged, "https://example.org/x.zip")


def test_a_file_that_changed_and_kept_its_name_is_reported(tmp_path, two_accounts_are_enough):
    # The upload to Snowflake skips a name it has seen, so the change would never arrive there.
    keep_state_file(zipped({"NAP26F202601.csv": STATE_FILE}), "https://example.org/x.zip", "26", "20260928T175042Z", tmp_path)
    changed = STATE_FILE.replace(b"POOL & PATIO", b"BATH & PATIO")
    with pytest.raises(TaxRollError, match="has changed on the site and kept its name"):
        keep_state_file(zipped({"NAP26F202601.csv": changed}), "https://example.org/x.zip", "26", "20260928T175042Z", tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == [DUVAL_NAME]
    assert "POOL & PATIO" in (tmp_path / DUVAL_NAME).read_text(encoding="utf-8")


# --- Jacksonville's copy ------------------------------------------------------------------

def test_the_newest_dated_file_on_the_page_is_chosen():
    # The page also links the certified roll of October, last month's file and an undated preliminary one.
    as_of, address = newest_duval_file(PAGE, TODAY)
    assert as_of == date(2026, 12, 1)
    assert address.startswith("https://www.jacksonville.gov/getContentAsset/") and "UNCERTIFIED-AS-OF-12-01-2026.zip" in address


def a_link(host: str, day: str) -> str:
    return f'<a href="{host}/DCPAO-TANGIBLE-PIPE-DELIMITED-TEXT-FILE-UNCERTIFIED-AS-OF-{day}.zip">roll</a>'


def test_the_order_of_the_links_and_a_year_of_two_digits_do_not_matter():
    newest, older = a_link("", "10-13-26"), a_link("", "09-01-2026")
    for page in (newest + older, older + newest):
        assert newest_duval_file(page, TODAY)[0] == date(2026, 10, 13)


def test_an_earlier_years_roll_that_was_certified_again_is_not_the_newest():
    # The real page has one: the roll of 2025, dated June 9, 2026.
    page = PAGE + '<a href="/DCPAO-TANGIBLE-PIPE-DELIMITED-TEXT-2025-RECERTIFIED-AS-OF-12-09-2026.zip?language=en">TXT</a>'
    assert newest_duval_file(page, TODAY)[0] == date(2026, 12, 1)


def test_this_years_roll_that_was_certified_again_is_not_passed_over():
    page = PAGE + '<a href="/DCPAO-TANGIBLE-PIPE-DELIMITED-TEXT-2026-RECERTIFIED-AS-OF-12-09-2026.zip?language=en">TXT</a>'
    as_of, address = newest_duval_file(page, TODAY)
    assert as_of == date(2026, 12, 9) and "2026-RECERTIFIED" in address


@pytest.mark.parametrize("name", [
    "UNCERTIFIED-AS-OF-1-4-2027", "UNCERTIFIED-AS-OF-01-04-20271", "UNCERTIFIED-AS-OF-13-01-2026", "JANUARY-2027",   # the second is a slip the page has today, in the name of another kind of file
])
def test_a_file_whose_date_cannot_be_read_is_not_passed_over(name):
    # It can be the newest one. Passed over, last month's file would stay in use and the command would end with 0.
    with pytest.raises(TaxRollError, match=f"no date can be read in the name of a file on .*{name}"):
        newest_duval_file(f'{PAGE}<a href="/DCPAO-TANGIBLE-PIPE-DELIMITED-TEXT-FILE-{name}.zip?language=en">TXT</a>', TODAY)


def test_a_page_with_nothing_new_for_75_days_is_refused():
    # The newer files can have a name that no longer says "DCPAO-TANGIBLE-PIPE-DELIMITED".
    assert newest_duval_file(PAGE, date(2027, 2, 14))[0] == date(2026, 12, 1)
    with pytest.raises(TaxRollError, match="is of 2026-12-01, more than 75 days ago"):
        newest_duval_file(PAGE, date(2027, 2, 15))


@pytest.mark.parametrize("page, problem", [
    ("<a href='/tangible.zip'>The roll has moved</a>", "no link to a dated tangible property file"),
    (a_link("https://example.org", "12-01-2026"), "is on another site or dated ahead"),
    (a_link("//example.org", "12-01-2026"), "is on another site or dated ahead"),
    (a_link("http://www.jacksonville.gov", "12-01-2026"), "is on another site or dated ahead"),
    (a_link("", "12-01-2062"), "is on another site or dated ahead"),   # it would stay the newest file for good
])
def test_a_page_without_a_file_of_the_city_is_refused(page, problem):
    with pytest.raises(TaxRollError, match=problem):
        newest_duval_file(page, TODAY)


def test_a_page_that_never_closes_a_link_does_not_hang_the_program():
    started = time.monotonic()
    with pytest.raises(TaxRollError, match="no link"):
        newest_duval_file('href="' + "DCPAO-TANGIBLE-PIPE-DELIMITED-AS-OF-12-01-2026.zip" * 500, TODAY)
    assert time.monotonic() - started < 2


class CityServer:
    def __init__(self):
        self.asked = []

    def ask(self, url: str) -> bytes:
        self.asked.append(url)
        return PAGE.encode() if url == DUVAL_PAGE else zipped({"roll.txt": DUVAL_FILE})


def test_duval_keeps_the_account_the_owner_and_the_store_name(tmp_path, two_accounts_are_enough):
    path = download_duval(tmp_path / "raw", tmp_path / "manifest.csv", CityServer().ask, TODAY)
    assert path.name == "dcpao_tangible_2026-12-01.csv"
    assert path.read_text(encoding="utf-8").splitlines() == [
        ",".join(DUVAL_KEEP),
        "8059920000,POOL & PATIO SOURCE INC,PINCH A PENNY",                       # two sites in the file, one account here
        "8929260000,BARNES & NOBLE BOOKSELLERS INC,BARNES & NOBLE SUPERSTORE #2683",
    ]
    (record,) = read_manifest(tmp_path / "manifest.csv")
    assert (record.source, record.file_name) == ("duval_tax_roll", path.name) and "12-01-2026.zip" in record.source_url


@pytest.mark.parametrize("lost, fetches", [(None, False), ("raw/dcpao_tangible_2026-12-01.csv", True), ("manifest.csv", True)])
def test_duval_is_fetched_once_and_again_only_when_the_file_or_its_row_is_gone(tmp_path, two_accounts_are_enough, lost, fetches):
    raw, manifest = tmp_path / "raw", tmp_path / "manifest.csv"
    download_duval(raw, manifest, CityServer().ask, TODAY)
    if lost:
        (tmp_path / lost).unlink()
    server = CityServer()
    path = download_duval(raw, manifest, server.ask, TODAY)
    assert server.asked[0] == DUVAL_PAGE and (len(server.asked) == 2) is fetches   # the page is read every time, to see whether there is a newer file
    assert path.exists() and read_manifest(manifest)[-1].file_name == path.name


def test_a_row_broken_over_lines_is_joined_and_a_row_with_an_extra_separator_is_left_out():
    rows, left_out = duval_rows(DUVAL_FILE.decode("utf-8"))
    assert [row[0] for row in rows] == ["8059920000", "8059920000", "8929260000"]   # the third one is broken over three lines
    assert left_out == 1                                       # which field holds the extra separator cannot be told, so its names are not trusted
    assert {len(row) for row in rows} == {21}


def test_a_short_row_does_not_take_the_next_one_with_it():
    first, *others = DUVAL_FILE.decode("utf-8").splitlines(keepends=True)
    rows, left_out = duval_rows(first.replace("|STE 1|", "|", 1) + "".join(others))
    assert [row[0] for row in rows] == ["8059920000", "8929260000"] and left_out == 2


def test_a_line_break_in_the_last_field_stays_with_its_own_row():
    first, *others = DUVAL_FILE.decode("utf-8").splitlines(keepends=True)
    rows, _ = duval_rows(first.rstrip("\r\n") + "\r\n2\r\n" + "".join(others))
    assert [row[0] for row in rows] == ["8059920000", "8059920000", "8929260000"] and rows[0][-1] == "111111 2"


@pytest.mark.parametrize("text, problem", [
    ("805992-0000|INVENTED OWNER INC|SIGN\n", "^the first line does not start with an account number$"),   # and no word of the line, which names an owner
    (("8059920000" + "|" * 21 + "\n") * 21, "21 of 21 rows do not hold 21 fields"),
    (DUVAL_FILE.decode("utf-8") + "805992000|A SHORTER NUMBER\n" * 19, "more than 20 lines do not start with an account number"),   # they would vanish into the row above. Two more are in the fixture
])
def test_another_row_layout_is_refused(text, problem):
    with pytest.raises(TaxRollError, match=problem) as refusal:
        duval_rows(text)
    assert not A_NAME.search(str(refusal.value))


def test_as_many_odd_lines_as_allowed_are_no_reason_to_refuse():
    rows, left_out = duval_rows(DUVAL_FILE.decode("utf-8") + "805992000|A SHORTER NUMBER\n" * 18)
    assert len(rows) == 3 and left_out == 1


# --- the check before a load --------------------------------------------------------------

HEADER_LINE = ",".join(KEEP) + "\n"
ROW = "26,8929260000,2026,459210,BARNES & NOBLE BOOKSELLERS INC,C/O TAX ADVISORS GROUP,DALLAS,TX,32223,11112 SAN JOSE BLVD 8,JACKSONVILLE,32223\n"


@pytest.mark.parametrize("content, problem", [
    ("", "header"),
    (HEADER_LINE.replace("OWN_NAM", "OWNER") + ROW, "header"),
    (HEADER_LINE + ROW.replace("26,", "", 1), "line 2 has 11 fields, expected 12"),
    (HEADER_LINE + ROW.replace("26,", "27,", 1), "another county's number"),
    (HEADER_LINE + ROW.replace("8929260000", ""), "no account number"),
    (HEADER_LINE + ROW + ROW, "line 3 repeats an account number"),
    (HEADER_LINE + ROW, "1 accounts, expected at least 50"),
])
def test_a_file_that_is_not_healthy_is_refused(tmp_path, content, problem):
    (tmp_path / "NAP26F202601.csv").write_text(content, encoding="utf-8")
    with pytest.raises(TaxRollError, match=problem):
        validate(tmp_path / "NAP26F202601.csv")


def test_jacksonvilles_file_has_checks_of_its_own(tmp_path, monkeypatch):
    path = tmp_path / "dcpao_tangible_2026-12-01.csv"
    path.write_text(",".join(DUVAL_KEEP) + "\n" + "8059920000,A,B\n", encoding="utf-8")
    with pytest.raises(TaxRollError, match="1 accounts, expected at least 25000"):
        validate(path)
    monkeypatch.setitem(tax_roll.MIN_ROWS, "duval_tax_roll", 1)
    assert validate(path) == 1
    path.write_text(",".join(DUVAL_KEEP) + "\n" + "8059920000,A,\n", encoding="utf-8")
    assert validate(path) == 1                                 # most accounts name no store


@pytest.mark.parametrize("row, column", [("8059920000,10500,A", "OWN_NAM"), ("8059920000,,A", "OWN_NAM"), ("8059920000,A,9450", "DBA_NAM")])
def test_a_tax_value_under_the_name_of_an_owner_or_a_store_is_refused(tmp_path, two_accounts_are_enough, row, column):
    # Jacksonville's file has no header, so nothing else shows that its columns moved.
    path = tmp_path / "dcpao_tangible_2026-12-01.csv"
    path.write_text(",".join(DUVAL_KEEP) + "\n" + "8059920001,B,C\n" + row + "\n", encoding="utf-8")
    with pytest.raises(TaxRollError, match=f"too few values of {column} hold a letter, so the columns may have moved"):
        validate(path)


# --- the command line, as a scheduler sees it ---------------------------------------------

@pytest.fixture
def a_full_disk(tmp_path, monkeypatch):
    """A healthy file of every county and of Jacksonville."""
    monkeypatch.setitem(tax_roll.MIN_ROWS, "tax_roll", 1)
    monkeypatch.setitem(tax_roll.MIN_ROWS, "duval_tax_roll", 1)
    for county, (_, version) in state_zips(lambda url: FOLDER_ANSWER).items():
        (tmp_path / f"NAP{county}F202601_{version}.csv").write_text(HEADER_LINE + ROW.replace("26,", f"{county},", 1), encoding="utf-8")
    (tmp_path / "dcpao_tangible_2026-12-01.csv").write_text(",".join(DUVAL_KEEP) + "\n" + "8059920000,A,B\n", encoding="utf-8")
    return tmp_path


def test_a_full_and_healthy_disk_passes(a_full_disk, capsys):
    assert check_disk(a_full_disk)
    assert "67 of 67 counties of the 2026F roll and 1 of Jacksonville's own files are here and healthy" in capsys.readouterr().out


@pytest.mark.parametrize("name, change, counts", [
    (DUVAL_NAME, lambda path: path.unlink(), "66 of 67 counties of the 2026F roll and 1 "),
    (DUVAL_NAME, lambda path: path.rename(path.with_name("NAP26F202501_20250928T175042Z.csv")), "66 of 67 counties"),   # last year's roll does not count
    (DUVAL_NAME, lambda path: path.write_text("not a roll\n", encoding="utf-8"), "66 of 67 counties"),
    ("dcpao_tangible_2026-12-01.csv", lambda path: path.unlink(), "67 of 67 counties of the 2026F roll and 0 of"),
])
def test_one_missing_or_broken_file_fails_the_check_and_hides_no_other(a_full_disk, capsys, name, change, counts):
    change(a_full_disk / name)
    assert not check_disk(a_full_disk)
    out = capsys.readouterr().out
    assert counts in out and "OK    NAP77F202601" in out


def test_a_broken_older_file_fails_the_check_although_every_county_is_here(a_full_disk):
    (a_full_disk / "NAP26F202601_20260901T000000Z.csv").write_text("not a roll\n", encoding="utf-8")   # it would be uploaded with the others
    assert not check_disk(a_full_disk)


@pytest.mark.parametrize("command, function, answer, code", [
    ("duval", "download_duval", Path("x.csv"), 0),
    ("state", "download_state", [], 0),
    ("state", "download_state", ["12"], 1),                    # one county was refused
    ("validate", "check_disk", True, 0),
    ("validate", "check_disk", False, 1),
])
def test_each_command_runs_its_function_and_ends_with_its_answer(monkeypatch, command, function, answer, code):
    ran = []
    for name in ("download_duval", "download_state", "check_disk"):
        monkeypatch.setattr(tax_roll, name, lambda name=name: ran.append(name) or answer)
    assert main(["tax_roll.py", command]) == code
    assert ran == [function]


@pytest.mark.parametrize("problem", [TaxRollError("another shape"), TooManyRequests("https://example.org", 120)])
def test_a_problem_ends_with_1_and_a_wrong_call_with_2(monkeypatch, capsys, problem):
    def fail():
        raise problem

    monkeypatch.setattr(tax_roll, "download_state", fail)
    assert main(["tax_roll.py", "state"]) == 1 and "FAIL" in capsys.readouterr().out
    assert main(["tax_roll.py"]) == main(["tax_roll.py", "everything"]) == 2


def test_an_unknown_encoding_never_stops_a_file():
    assert only_member(zipped({"a.csv": b"\xff\xfe\xd1"}), "x")[1] == "ÿþÑ"
