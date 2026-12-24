"""test_source_visit.py: offline tests for src/datum/source_visit.py (the test visit, decision d39).

The state's folder of tax rolls, Jacksonville's page and the food layer's count are the real
answers under tests/fixtures/. The file server is a stand-in whose listing is written below, with
the state's own file names: what a listing holds is a name, a size and a time.

Run from ~/datum:  pytest tests/test_source_visit.py
"""

import runpy
import signal
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import paramiko
import pytest

from datum import fdacs, tax_roll
from datum.http_fetch import TooManyRequests
from datum.source_visit import LONGEST_VISIT, folders, visit

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=timezone.utc)
SIX_AM = int(datetime(2026, 12, 23, 11, 0, tzinfo=timezone.utc).timestamp())   # 6 AM Eastern in winter


def listing() -> dict[str, list[str]]:
    """Every folder with two daily files, the older one last, beside things that are no daily file."""
    others = ["2025", "Readme.txt", "20261399c.zip"]
    return {
        "doc/cor": ["20261223c.txt", "20261222c.txt", *others],
        "doc/cor/events": ["20261223ce.txt", "20261222ce.txt", *others],
        "doc/flr/filings": ["20261223flrf.txt", "20261222flrf.txt", *others],
        "doc/flr/debtors": ["20261223flrd.txt", "20261222flrd.txt", *others],
        "doc/flr/events": ["20261223flre.txt", "20261222flre.txt", *others],
        "doc/flr/secured": ["20261223flrs.txt", "20261222flrs.txt", *others],
        "doc/fic": ["20261223f.txt", "20261222f.txt", *others],
        "doc/fic/Events": ["20261223fe.txt", "20261222fe.txt", *others],
        "doc/quarterly/cor": ["cordata.zip", "corevent.zip"],
        "doc/quarterly/flr": ["flrf.zip", "flrd.zip", "flre.zip", "flrs.zip"],
        "doc/quarterly/fic": ["ficdata.zip", "ficevt.zip"],
    }


class FileServer:
    """Stands in for the connection and for its SFTP session. It has no way to fetch a file, so an attempt would fail the test."""

    def __init__(self, names: dict[str, list[str]]):
        self.names, self.asked, self.closed, self.timeout = names, [], False, None

    def open_sftp(self):
        return self

    def get_channel(self):
        return SimpleNamespace(settimeout=lambda seconds: setattr(self, "timeout", seconds))

    def listdir_attr(self, folder: str) -> list:
        self.asked.append(folder)
        if folder not in self.names:
            raise FileNotFoundError(folder)
        return [SimpleNamespace(filename=name, st_size=1234567, st_mtime=SIX_AM) for name in self.names[folder]]

    def close(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def two_permits_are_enough(monkeypatch):
    monkeypatch.setattr(fdacs, "MIN_ROWS", 2)                             # what the fixture's count says


def web(url: str) -> bytes:
    if url == tax_roll.LISTING:
        return (FIXTURES / "tax_roll" / "nap_folder.json").read_bytes()
    if url == tax_roll.DUVAL_PAGE:
        return (FIXTURES / "tax_roll" / "data_offerings.html").read_bytes()
    assert url.startswith(fdacs.LAYER) and "returnCountOnly=true" in url and "outFields" not in url   # a number, and never a permit
    return (FIXTURES / "fdacs" / "count.json").read_bytes()


def run(server=None, ask=web, connect=None) -> tuple[bool, list[str]]:
    said = []
    answered = visit(connect or (lambda: server), ask, said.append, NOW)
    return answered, said


def test_a_visit_names_the_newest_file_of_every_source_and_when_it_was_posted():
    server = FileServer(listing())
    answered, said = run(server)
    assert answered and said[-1] == "Every publisher answered."
    assert said[0] == "Visit of Thu Dec 24 2026, 01:00 PM Eastern"
    assert said[1] == "ok company filings: 20261223c.txt, 1,234,567 bytes, posted Wed Dec 23 2026, 06:00 AM Eastern"
    assert said[2].startswith("ok company filings: 20261222c.txt")        # the newest first, then the ones before it
    text = "\n".join(said)
    for name in ("20261223flrf.txt", "20261223flrd.txt", "20261223flre.txt", "20261223flrs.txt", "20261223f.txt", "20261223fe.txt", "20261223ce.txt",
                 "cordata.zip", "flrf.zip", "flrd.zip", "flre.zip", "flrs.zip", "ficdata.zip", "ficevt.zip"):
        assert f": {name}, " in text, name
    assert "2025" not in text and "Readme" not in text and "20261399" not in text and "corevent" not in text
    assert "ok food permits: 2 permits, the layer gives no date" in said
    assert "FAILED" not in text


def test_the_two_tax_rolls_are_named_with_the_newest_date_in_the_real_answers():
    text = "\n".join(run(FileServer(listing()))[1])
    zips = tax_roll.state_zips(web)
    name, version = max(zips.values(), key=lambda zipped: zipped[1])
    assert f"ok state tax roll: 67 counties, newest {name}, posted " in text
    assert datetime.strptime(version[:8], "%Y%m%d").strftime("%b %d %Y") in text
    assert "dated 2026-12-01" in text


def test_each_folder_is_listed_once_over_one_connection_that_is_closed():
    server = FileServer(listing())
    run(server)
    assert sorted(server.asked) == sorted(listing()) and server.closed and server.timeout == 60


def test_only_the_last_five_files_of_a_folder_are_said():
    names = listing() | {"doc/cor": [f"202612{day:02}c.txt" for day in range(1, 24)]}
    said = [line for line in run(FileServer(names))[1] if "company filings" in line]
    assert [line.split(": ")[1][:8] for line in said] == ["20261223", "20261222", "20261221", "20261220", "20261219"]


def test_a_folder_that_fails_is_named_and_the_rest_is_still_asked():
    names = listing()
    del names["doc/cor"]                                                  # the state renamed a folder
    names["doc/fic"] = ["Readme.txt"]                                     # and emptied another
    server = FileServer(names)
    answered, said = run(server)
    assert not answered and said[-1] == "At least one publisher did not answer."
    assert "FAILED company filings: FileNotFoundError: doc/cor" in said
    assert "FAILED trade name filings: LookupError: no such file among the 1 names in doc/fic" in said
    assert "FAILED the state's file server: LookupError: 2 of 15 kinds of file were not found" in said
    assert any(line.startswith("ok list of trade name events: ficevt.zip") for line in said) and server.closed


def test_a_quarterly_folder_that_refuses_is_asked_once():
    names = listing()
    del names["doc/quarterly/flr"]
    server = FileServer(names)
    answered, said = run(server)
    assert not answered and server.asked.count("doc/quarterly/flr") == 1
    failed = [line for line in said if line.startswith("FAILED list of lien")]
    assert len(failed) == 4 and all(line.endswith(": FileNotFoundError: doc/quarterly/flr") for line in failed)   # each with the true reason


def test_a_server_that_never_answers_is_given_up_and_the_other_three_are_asked(monkeypatch):
    # paramiko's open_sftp() waits on an event with no limit, as this stand-in does.
    monkeypatch.setattr("datum.source_visit.LONGEST_VISIT", 1)
    server = FileServer(listing())
    server.open_sftp = lambda: threading.Event().wait(20)
    answered, said = run(server)
    assert not answered and "FAILED the state's file server: no end after 1 seconds" in said
    assert sum(line.startswith("ok ") for line in said) == 3 and server.closed
    assert signal.alarm(0) == 0                                           # no alarm is left that could end the next publisher's turn


def test_the_time_limit_covers_all_folders_together(monkeypatch):
    monkeypatch.setattr("datum.source_visit.LONGEST_VISIT", 1)
    server = FileServer(listing())
    quick = server.listdir_attr
    server.listdir_attr = lambda folder: (time.sleep(0.4), quick(folder))[1]   # each folder is in time, and the eleven are not
    answered, said = run(server)
    assert not answered and "FAILED the state's file server: no end after 1 seconds" in said
    assert len(server.asked) == 2 and server.closed                       # the third was cut off, and no other was asked
    assert sum(line.startswith(("ok state", "ok Jack", "ok food")) for line in said) == 3


def test_a_food_layer_with_too_few_permits_is_a_failure(monkeypatch):
    monkeypatch.setattr(fdacs, "MIN_ROWS", 3)
    answered, said = run(FileServer(listing()))
    assert not answered and "FAILED the food permits: LookupError: 2 permits, expected at least 3" in said


def test_a_server_that_closes_the_line_does_not_stop_the_other_three():
    # What the state's server did on Dec 24, 2026: it took the login and closed the channel. paramiko's error is not an OSError.
    server = FileServer(listing())
    def refuse():
        raise paramiko.SSHException("EOF during negotiation")
    server.open_sftp = refuse
    answered, said = run(server)
    assert not answered and "FAILED the state's file server: SSHException: EOF during negotiation" in said
    assert sum(line.startswith("ok ") for line in said) == 3 and server.closed


@pytest.mark.parametrize("address, name", [
    (tax_roll.LISTING, "the state tax roll"), (tax_roll.DUVAL_PAGE, "Jacksonville's tax roll"), (fdacs.LAYER, "the food permits"),
])
def test_each_web_publisher_that_refuses_is_named_and_asked_once(address, name):
    asked = []
    def ask(url):
        asked.append(url)
        if url.startswith(address):
            raise TooManyRequests(url, 120)
        return web(url)
    answered, said = run(FileServer(listing()), ask)
    assert not answered and [line for line in said if line.startswith("FAILED")][0].startswith(f"FAILED {name}: TooManyRequests")
    assert len([line for line in said if line.startswith("FAILED")]) == 1
    assert len(asked) == 3                                                # no second try: the state's server asks for patience


def test_the_visit_leaves_out_the_publishers_no_program_may_ask():
    asked = []
    run(FileServer(listing()), lambda url: (asked.append(url), web(url))[1])
    assert {url.split("/")[2] for url in asked} == {"floridarevenue.com", "www.jacksonville.gov", "gis.fdacs.gov"}
    assert all(folder.startswith("doc/") for _, folder, _ in folders())


def refuse() -> None:
    raise OSError("refused")


@pytest.mark.parametrize("connect, code", [(lambda: FileServer(listing()), 0), (refuse, 1)])
def test_the_command_prints_the_visit_and_its_exit_code_says_whether_all_answered(monkeypatch, capsys, connect, code):
    monkeypatch.setattr("datum.sunbiz_flr.connect", connect)
    monkeypatch.setattr("datum.http_fetch.fetch", web)
    monkeypatch.setattr(tax_roll, "DUVAL_MAX_AGE", timedelta.max)         # the command goes by today's date, and the page is of December 2026
    monkeypatch.delitem(sys.modules, "datum.source_visit")                # or Python warns that the module is loaded already
    with pytest.raises(SystemExit) as ended:
        runpy.run_module("datum.source_visit", run_name="__main__")
    said = capsys.readouterr().out.splitlines()
    assert ended.value.code == code and said[0].startswith("Visit of ")
    assert said[-1] == ("Every publisher answered." if code == 0 else "At least one publisher did not answer.")


def test_four_publishers_take_twenty_minutes_at_most():
    assert LONGEST_VISIT * 4 == 20 * 60                                   # what docs/refresh_railway.md says
