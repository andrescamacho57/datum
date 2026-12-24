"""test_fdacs.py: offline tests for src/datum/fdacs.py (food store permits, leg N1).

The answers come from tests/fixtures/fdacs/, saved from the state's layer on 2026-12-24
(README.md there). No test touches the network: the download is handed a stand-in for the
request function that returns those answers in order.

Run from ~/datum:  pytest tests/test_fdacs.py
"""

import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from datum import fdacs
from datum.fdacs import HEADER, LAYER, FdacsError, download, main, read_all_pages, validate
from datum.manifest import read_manifest, sha256_of

FIXTURES = Path(__file__).parent / "fixtures" / "fdacs"
TWO_PERMITS = ("count.json", "page_1.json", "page_2.json", "page_empty.json")   # a whole download: the layer's count, its pages, and an empty page as the end
TODAY = date(2026, 12, 24)


class SavedAnswers:
    """Gives the named fixtures one after another, and remembers what was asked and how long the pauses were."""

    def __init__(self, *names: str):
        self.left, self.asked, self.pauses = list(names), [], []

    def ask(self, url: str) -> bytes:
        self.asked.append(url)
        return (FIXTURES / self.left.pop(0)).read_bytes()

    def pause(self, seconds: float) -> None:
        self.pauses.append(seconds)

    def questions(self) -> list[dict]:
        return [{name: value for name, (value,) in parse_qs(urlsplit(url).query).items()} for url in self.asked]


@pytest.fixture
def two_permits_are_enough(monkeypatch):
    monkeypatch.setattr(fdacs, "MIN_ROWS", 2)


def test_every_page_is_read_until_an_empty_one():
    saved = SavedAnswers(*TWO_PERMITS)
    rows = read_all_pages(saved.ask, saved.pause)
    assert [row[:8] for row in rows] == [
        ["75022", "153", "BARNES & NOBLE BOOKSELLERS # 2683", "11112 SAN JOSE BLVD", "JACKSONVILLE", "32223", "Duval", 86764],
        ["380129", "112", "TRADER JOE'S #769", "11112 San Jose Blvd Ste 14", "Jacksonville", "32223", "Duval", 299994],
    ]
    assert [(round(row[8], 3), round(row[9], 3)) for row in rows] == [(-81.63, 30.174), (-81.63, 30.174)]   # longitude, then latitude


def test_the_questions_in_full():
    # The order is what makes paging safe, outSR is what makes a position a longitude and a latitude,
    # and outFields is what keeps the contacts and the risk word on the state's server
    # (docs/access/fdacs-food-permits.md).
    saved = SavedAnswers(*TWO_PERMITS)
    read_all_pages(saved.ask, saved.pause)
    page = {
        "orderByFields": "OBJECTID", "resultRecordCount": "2000", "returnGeometry": "true", "outSR": "4326", "f": "json",
        "outFields": "OBJECTID,FOOD_ENTITY_NUM,FE_TYPE,FOOD_ENTITY_NAME,ADDRESS_LINE_1,CITY,ZIP,COUNTY,OWNERS_PK",
    }
    assert saved.questions() == [
        {"where": "1=1", "returnCountOnly": "true", "f": "json"},
        {"where": "OBJECTID>0", **page}, {"where": "OBJECTID>1932", **page}, {"where": "OBJECTID>50566", **page},
    ]
    assert all(url.startswith(f"{LAYER}/query?") for url in saved.asked)
    assert saved.pauses == [2, 2, 2]                           # seconds, one pause between any two questions


@pytest.mark.parametrize("counted, pages, problem", [
    (2, ("page_1.json", "page_empty.json"), "said it holds 2 permits and gave 1"),   # an empty page also comes back while the state rebuilds the layer
    (1, ("page_1.json", "page_2.json", "page_empty.json"), "said it holds 1 permits and gave 2"),
])
def test_a_layer_that_gives_another_number_of_permits_than_it_counts_is_refused(tmp_path, counted, pages, problem):
    saved = SavedAnswers(*pages)

    def ask(url: str) -> bytes:
        return json.dumps({"count": counted}).encode() if "returnCountOnly" in url else saved.ask(url)

    with pytest.raises(FdacsError, match=problem):
        download(tmp_path / "raw", tmp_path / "manifest.csv", ask, saved.pause, TODAY)
    assert list(tmp_path.iterdir()) == []


def test_a_layer_that_always_has_one_more_permit_is_not_asked_forever():
    page, asked = json.loads((FIXTURES / "page_1.json").read_bytes()), []

    def ask(url: str) -> bytes:
        asked.append(url)
        assert len(asked) < 10, "it goes on asking"
        page["features"][0]["attributes"]["OBJECTID"] += 1
        return b'{"count": 2}' if "returnCountOnly" in url else json.dumps(page).encode()

    with pytest.raises(FdacsError, match="said it holds 2 permits and gave 3"):
        read_all_pages(ask, lambda seconds: None)
    assert len(asked) == 4                                     # the count, and three pages of one permit


@pytest.mark.parametrize("answers", [("refused.json",), ("count.json", "refused.json"), ("count.json", "page_1.json", "refused.json")])
def test_a_refusal_stops_the_download_and_leaves_no_file(tmp_path, answers):
    # The layer refuses with HTTP 200 and an "error" inside, so only reading the answer shows it.
    saved = SavedAnswers(*answers)
    with pytest.raises(FdacsError, match="refused"):
        download(tmp_path / "raw", tmp_path / "manifest.csv", saved.ask, saved.pause, TODAY)
    assert list(tmp_path.iterdir()) == []


def test_a_short_list_never_gets_the_real_name(tmp_path):
    saved = SavedAnswers(*TWO_PERMITS)
    with pytest.raises(FdacsError, match="2 permits, expected at least 40000"):
        download(tmp_path / "raw", tmp_path / "manifest.csv", saved.ask, saved.pause, TODAY)
    assert not list((tmp_path / "raw").glob("*.csv")) and not (tmp_path / "manifest.csv").exists()


def test_an_answer_that_is_not_json_is_reported():
    with pytest.raises(FdacsError, match="not JSON"):
        read_all_pages(lambda url: b"<html>Service unavailable</html>", lambda seconds: None)


def test_a_repeated_page_stops_the_download_instead_of_asking_forever():
    saved = SavedAnswers("count.json", "page_2.json", "page_1.json")   # row 1932 after row 50566
    with pytest.raises(FdacsError, match="repeated a page"):
        read_all_pages(saved.ask, saved.pause)


def test_a_value_with_a_line_break_and_a_permit_without_a_position_are_kept_as_they_are(tmp_path, two_permits_are_enough):
    # 148 of the real permits hold a line break, most of them at the end of the street.
    def ask(url: str) -> bytes:
        saved.asked.append(url)
        answer = json.loads((FIXTURES / TWO_PERMITS[len(saved.asked) - 1]).read_bytes())
        for permit in answer.get("features", []):
            permit["attributes"]["ADDRESS_LINE_1"] += "\r\n"
            del permit["geometry"]
        return json.dumps(answer).encode()

    saved = SavedAnswers()
    path = download(tmp_path / "raw", tmp_path / "manifest.csv", ask, saved.pause, TODAY)
    assert validate(path) == 2
    assert path.read_bytes().split(b"\n", 1)[1].startswith(b'75022,153,BARNES & NOBLE BOOKSELLERS # 2683,"11112 SAN JOSE BLVD\r\n",JACKSONVILLE,32223,Duval,86764,,\n')


def test_the_download_writes_one_file_and_one_manifest_row(tmp_path, two_permits_are_enough):
    saved = SavedAnswers(*TWO_PERMITS)
    path = download(tmp_path / "raw", tmp_path / "manifest.csv", saved.ask, saved.pause, TODAY)
    assert path.name == "fdacs_food_permits_2026-12-24.csv"
    assert path.read_text(encoding="utf-8").splitlines()[0] == ",".join(HEADER)
    assert validate(path) == 2
    assert [p.name for p in (tmp_path / "raw").iterdir()] == [path.name]   # no .part file left behind
    (record,) = read_manifest(tmp_path / "manifest.csv")
    assert (record.source, record.file_name, record.source_url, record.sha256) == ("fdacs", path.name, LAYER, sha256_of(path))
    assert record.is_approximate is False


@pytest.mark.parametrize("days_later, asks", [(0, False), (6, False), (7, True)])
def test_with_a_file_of_the_last_seven_days_nothing_is_asked(tmp_path, two_permits_are_enough, days_later, asks):
    raw, manifest = tmp_path / "raw", tmp_path / "manifest.csv"
    first, again = SavedAnswers(*TWO_PERMITS), SavedAnswers(*TWO_PERMITS)
    path = download(raw, manifest, first.ask, first.pause, TODAY)
    later = download(raw, manifest, again.ask, again.pause, date(2026, 12, 24 + days_later))
    assert bool(again.asked) is asks and (later != path) is asks
    assert len(read_manifest(manifest)) == (2 if asks else 1)


def test_the_newest_of_two_files_decides_whether_the_layer_is_asked(tmp_path, two_permits_are_enough):
    raw, manifest = tmp_path / "raw", tmp_path / "manifest.csv"
    for day in (date(2026, 12, 16), date(2026, 12, 23)):       # eight days old and one day old
        saved = SavedAnswers(*TWO_PERMITS)
        download(raw, manifest, saved.ask, saved.pause, day)
    again = SavedAnswers(*TWO_PERMITS)
    assert download(raw, manifest, again.ask, again.pause, TODAY).name == "fdacs_food_permits_2026-12-23.csv" and again.asked == []


def test_a_file_dated_ahead_is_reported(tmp_path, two_permits_are_enough):
    # The clock was wrong when it was written. Without this check the layer would not be asked again before that day has come.
    raw, manifest = tmp_path / "raw", tmp_path / "manifest.csv"
    first, again = SavedAnswers(*TWO_PERMITS), SavedAnswers(*TWO_PERMITS)
    download(raw, manifest, first.ask, first.pause, date(2027, 12, 24))
    with pytest.raises(FdacsError, match="is dated ahead of today, 2026-12-24"):
        download(raw, manifest, again.ask, again.pause, TODAY)
    assert again.asked == []


def test_a_file_without_its_manifest_row_is_fetched_again(tmp_path, two_permits_are_enough):
    # A run that is stopped between the file and its row leaves this behind.
    (tmp_path / "fdacs_food_permits_2026-12-24.csv").touch()
    saved = SavedAnswers(*TWO_PERMITS)
    path = download(tmp_path, tmp_path / "manifest.csv", saved.ask, saved.pause, TODAY)
    assert validate(path) == 2 and len(read_manifest(tmp_path / "manifest.csv")) == 1


# --- the check before a load, and the command line ----------------------------------------

ROW = "75022,153,BARNES & NOBLE BOOKSELLERS # 2683,11112 SAN JOSE BLVD,JACKSONVILLE,32223,Duval,86764,-81.63,30.17\n"


@pytest.mark.parametrize("content, problem", [
    (",".join(HEADER) + "\n" + ROW.rstrip("\n"), "cut off"),
    ("PERMIT," + ",".join(HEADER[1:]) + "\n" + ROW, "header"),
    (",".join(HEADER) + "\n" + ROW.replace("75022,", ""), "line 2 has 9 fields"),
    (",".join(HEADER) + "\n" + ROW + ROW, "line 3 has a permit number that is missing, not a number, or repeated"),
    (",".join(HEADER) + "\n" + ROW.replace("75022", "", 1), "line 2 has a permit number that is missing"),
    (",".join(HEADER) + "\n" + ROW.replace("75022", "75O22", 1), "line 2 has a permit number that is missing, not a number"),
    (",".join(HEADER) + "\n" + ROW, "1 permits, expected at least 40000"),
    ("", "cut off"),
])
def test_a_file_in_another_shape_is_refused(tmp_path, content, problem):
    path = tmp_path / "fdacs_food_permits_2026-12-24.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(FdacsError, match=problem):
        validate(path)


def test_validate_reads_the_newest_file_and_a_problem_ends_with_1(tmp_path, monkeypatch, capsys, two_permits_are_enough):
    monkeypatch.setattr(fdacs, "RAW_DIR", tmp_path)
    assert main(["fdacs.py", "validate"]) == 1                 # nothing on disk
    (tmp_path / "fdacs_food_permits_2026-11-24.csv").write_text("not a list of permits\n", encoding="utf-8")
    assert main(["fdacs.py", "validate"]) == 1
    (tmp_path / "fdacs_food_permits_2026-12-24.csv").write_text(",".join(HEADER) + "\n" + ROW + ROW.replace("75022", "75023"), encoding="utf-8")
    assert main(["fdacs.py", "validate"]) == 0
    assert "OK    fdacs_food_permits_2026-12-24.csv: 2 permits" in capsys.readouterr().out
    assert main(["fdacs.py"]) == 2                             # no command, so nothing ran
