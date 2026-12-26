"""test_ahead.py: a search's slow questions, asked side by side by helpers (datum/web/ahead.py).

The helpers may only save time. So these tests ask two things of them: that the search finds its
slow questions answered, and that nothing they do, or fail to do, reaches the page.

Run from ~/datum:  pytest
"""

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from datum.last_step import LAST_STEP_SECONDS, last_step
from datum.models import read_extracted
from datum.places import with_sites
from datum.search import everyone_by_that_name, name_or_zip_code, search_pool
from datum.web import ahead, limits
from test_web import NOTE, always, client_for

WAIT = 5                                    # seconds, for a thread that should be there at once


class Rows:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return (False,)


class Connection:
    """Stands in for a Postgres connection with empty tables. It keeps the questions it was asked."""

    def __init__(self, fails=None):
        self.limits = []                    # every statement_timeout it was given
        self.asked, self.fails, self.dead, self.closed, self.rolled_back, self.tried = [], fails, False, False, 0, 0

    def execute(self, sql, values=None):
        if self.dead:
            self.tried += 1
            raise ConnectionError
        if sql == "select 1":               # whether it still answers
            return Rows()
        if "statement_timeout" in sql:
            self.limits.append(int(values[0]))
        if "set_config" not in sql:
            self.asked.append((sql, repr(values)))
            if self.fails:
                raise self.fails
        return Rows()

    @contextmanager
    def transaction(self):
        yield

    def rollback(self):
        if self.dead:
            raise ConnectionError
        self.rolled_back += 1

    def close(self):
        self.closed = True


def fields(**given):
    return read_extracted({"business_name": "", "city": "", "street": "", "is_specific": True, "zip_code": "", "name_with_zip": "", **given})


def the_search(on, read):
    """The steps of the page's search by name, in the page's order (web.app.search)."""
    name, zip_code = name_or_zip_code(on.search, read.business_name, read.zip_code, read.name_with_zip)
    pool = search_pool(on.search, name, read.city, zip_code=zip_code)
    with_sites(on.places, pool, name, read.city, zip_code, read.street, reorder=last_step(on.search, on.places, read, name, read.city, zip_code))
    everyone_by_that_name(on.search, name)


@pytest.mark.parametrize("read", [
    fields(business_name="Quill Fern Roofing", city="Jacksonville"),
    fields(business_name="Joe's Quill and Fern", zip_code="32259", name_with_zip="Joe's Quill and Fern 32259"),
    fields(business_name="Quill Fern Saint Johns", street="12 Invented Way", city="Ocala"),
    fields(business_name="Quill Fern Ocala"),
])
def test_the_search_finds_its_questions_answered(read):
    # Fails if a question is asked ahead in other words than the search asks it in: the helpers would then work for nothing, and the page would be as slow as before.
    notebook, helpers, main = ahead.Notebook(), Connection(), Connection()
    for question in ahead.questions_ahead(read):
        question(ahead.backends_on(limits.TimeLimited(helpers), notebook))
    the_search(ahead.backends_on(limits.TimeLimited(main), notebook), read)
    assert main.asked == []
    assert len(helpers.asked) - 1 <= len(set(helpers.asked)) > 8           # and nothing was asked twice, but for the middle of a town, which two backends ask for
    alone = Connection()
    the_search(ahead.backends_on(limits.TimeLimited(alone), ahead.Notebook()), read)
    assert set(alone.asked) <= set(helpers.asked)


def test_a_note_without_a_name_has_nothing_to_ask_ahead():
    assert ahead.questions_ahead(fields(street="12 Invented Way", city="Ocala")) == []


def test_the_search_waits_for_a_helper_that_is_still_asking():
    # Fails if the search asks a question a second time while a helper is at it.
    notebook, begun, may_end, asked = ahead.Notebook(), threading.Event(), threading.Event(), []

    def slow():
        asked.append("helper")
        begun.set()
        assert may_end.wait(WAIT)
        return ["a company"]
    with ThreadPoolExecutor(2) as threads:
        helper = threads.submit(notebook.answer, ("nearest", "QUILL"), slow)
        assert begun.wait(WAIT)
        search = threads.submit(notebook.answer, ("nearest", "QUILL"), lambda: asked.append("search"))
        may_end.set()
        assert helper.result(WAIT) == search.result(WAIT) == ["a company"]
    assert asked == ["helper"]


def test_a_helper_that_fails_leaves_the_question_to_the_search():
    # Fails if a helper's trouble, such as a lost connection, becomes the search's trouble: one that is waiting for it, or one that comes later.
    notebook, begun, may_end = ahead.Notebook(), threading.Event(), threading.Event()

    def broken():
        begun.set()
        assert may_end.wait(WAIT)
        raise ConnectionError("lost")
    with ThreadPoolExecutor(2) as threads:
        helper = threads.submit(notebook.answer, ("q",), broken)
        assert begun.wait(WAIT)
        waiting = threads.submit(notebook.answer, ("q",), lambda: "asked by the search")
        may_end.set()
        assert waiting.result(WAIT) == "asked by the search"
        assert isinstance(helper.exception(WAIT), ConnectionError)
    assert notebook.answer(("q",), lambda: "asked later") in ("asked later", "asked by the search")


def test_two_backends_and_two_sets_of_values_are_different_questions():
    notebook = ahead.Notebook()
    one, other = (ahead.Shared(kind(), notebook) for kind in (type("One", (), {"middles": lambda self, *values: ("one", values)}), type("Other", (), {"middles": lambda self, *values: ("other", values)})))
    assert one.middles([], "OCALA") == ("one", ([], "OCALA")) and other.middles([], "OCALA") == ("other", ([], "OCALA"))
    assert one.middles(["32259"], "OCALA") == ("one", (["32259"], "OCALA"))


def test_the_search_does_not_wait_forever_for_a_helper(monkeypatch):
    # Fails if a load that swaps a table can hold a search until its time is up: the helper waits for the load, the load for the search, and the search for the helper.
    assert ahead.PATIENCE < LAST_STEP_SECONDS / 2                          # a wait in vain leaves the last step its time
    monkeypatch.setattr(ahead, "PATIENCE", .2)
    notebook = ahead.Notebook()
    for name in range(20):
        notebook.answers[("nearest", name)] = Future()                     # somebody asked, and no answer comes
    began = time.monotonic()
    assert [notebook.answer(("nearest", name), lambda: ["a company"]) for name in range(20)] == [["a company"]] * 20
    assert .2 <= time.monotonic() - began < 2                              # one wait, not one for each question


class AtOnce:
    """Stands in for the helpers' threads: a question is asked where it is handed over."""

    def submit(self, work, *values):
        work(*values)


def test_a_helper_asks_on_its_own_connection_and_the_search_finds_the_answer(monkeypatch):
    # Fails if the helpers share the search's connection, where only one question fits at a time, or if they write in a notebook that the search doesn't read.
    made = []
    helpers = ahead.Helpers(ahead.Connections(lambda: made.append(Connection()) or made[-1]), AtOnce())
    monkeypatch.setattr(ahead, "questions_ahead", lambda read: [lambda on: on.search.nearest("QUILL", 200)])
    with helpers.open_backends() as (search, _, _):
        search.ask_ahead(None)
        main, helper = made
        assert (len(main.asked), len(helper.asked)) == (0, 1)
        assert search.nearest("QUILL", 200) == [] and main.asked == []
    with helpers.open_backends() as (search, _, _):                        # the next search has its own notebook: nothing that was typed before is in it
        search.nearest("QUILL", 200)
    assert sum(len(conn.asked) for conn in made) == 2


def test_a_helper_has_no_more_time_than_the_search_has_left(monkeypatch):
    # Fails if a helper's question can go on in the database after the search it was asked for has been stopped.
    clock, made = [100.0], []
    limited = limits.TimeLimited
    monkeypatch.setattr(limits, "TimeLimited", lambda conn: limited(conn, seconds=20, clock=lambda: clock[0]))
    helpers = ahead.Helpers(ahead.Connections(lambda: made.append(Connection()) or made[-1]), AtOnce())
    monkeypatch.setattr(ahead, "questions_ahead", lambda read: [lambda on: on.search.nearest("QUILL", 200), lambda on: on.search.name_lookup.exactly("QUILL", "")])
    with helpers.open_backends() as (search, _, _):
        clock[0] = 107.0
        search.ask_ahead(None)
    assert made[1].limits[-2:] == [13_000, 5_000]                          # of the search's 20 seconds, and of the last step's 12


def test_a_helper_stops_asking_when_the_search_is_over():
    # Fails if what was typed stays in memory, and the database at work, for a page that has long been sent.
    made = []
    helpers = ahead.Helpers(ahead.Connections(lambda: made.append(Connection()) or made[-1]), AtOnce())
    with helpers.open_backends() as (search, _, _):
        pass
    notebook = search._notebook
    assert notebook.closed
    helpers.help(lambda on: on.search.nearest("QUILL", 200), limits.TimeLimited(made[0]), notebook)      # one that had not begun
    assert not any(conn.asked for conn in made)

    notebook, conn = ahead.Notebook(), Connection()

    def two_questions(on):
        on.search.nearest("QUILL", 200)
        notebook.closed = True
        on.search.nearest("FERN", 200)
    ahead.Helpers(ahead.Connections(lambda: conn), AtOnce()).help(two_questions, limits.TimeLimited(conn), notebook)
    assert len(conn.asked) == 1


def test_a_connection_is_used_again_without_the_settings_of_the_search_before():
    # Fails if every search opens a new connection, or if one inherits what is left of the time limit of the search before it. A rollback takes every setting back.
    made = []
    connections = ahead.Connections(lambda: made.append(Connection()) or made[-1])
    for _ in range(3):
        with connections.connection() as conn:
            pass
    assert made == [conn] and conn.rolled_back == 3
    with pytest.raises(ValueError), connections.connection():
        raise ValueError("a search that failed gives its connection back too")
    assert conn.rolled_back == 4 and list(connections.idle) == [conn]


def test_after_a_restart_of_postgres_the_first_search_gets_a_connection_that_works():
    # Fails if a search is handed a connection that Postgres has closed. psycopg_pool said "unavailable" twice here, with the database back.
    made = []
    connections = ahead.Connections(lambda: made.append(Connection()) or made[-1])
    with connections.connection(), connections.connection(), connections.connection():
        pass
    before = list(made)
    for conn in before:
        conn.dead = True
    with connections.connection() as conn:
        assert conn not in before
    assert all(conn.closed for conn in before) and list(connections.idle) == [conn]
    assert sum(conn.tried for conn in before) == 1                         # one that is dead speaks for all of them: each could take 5 seconds to say so


def test_no_more_connections_stay_open_than_one_search_uses():
    made = []
    connections = ahead.Connections(lambda: made.append(Connection()) or made[-1])
    busy = [connections.connection() for _ in range(ahead.KEPT_OPEN + 3)]
    for one in busy:
        one.__enter__()
    for one in busy:
        one.__exit__(None, None, None)
    assert len(connections.idle) == ahead.KEPT_OPEN == sum(not conn.closed for conn in made)


def test_what_a_helper_logs_does_not_repeat_what_was_typed(caplog):
    conn = Connection(fails=ValueError("QUILL FERN is not a value"))
    ahead.Helpers(ahead.Connections(lambda: conn)).help(lambda on: on.search.nearest("QUILL FERN", 200), limits.TimeLimited(conn), ahead.Notebook())
    assert "ValueError" in caplog.text and "QUILL" not in caplog.text


def test_the_real_app_sends_the_helpers_off_and_shows_a_page(monkeypatch):
    # Fails if the page stops telling the helpers what was read, or if a search with helpers doesn't end in a page.
    import sys

    import anthropic
    import psycopg

    import datum.web.app as web

    monkeypatch.setitem(sys.modules, "datum.extract", SimpleNamespace(extract_fields=lambda client, note, may_ask_again: {"business_name": "Quill Fern", "city": "Ocala", "street": "", "is_specific": True}))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: object())
    monkeypatch.setattr(psycopg, "connect", always(Connection()))
    monkeypatch.setenv("APP_ACCESS_CODE", "")
    monkeypatch.setenv("APP_PUBLIC", "yes")
    sent, real = [], ahead.questions_ahead
    monkeypatch.setattr(ahead, "questions_ahead", lambda read: sent.append((read.business_name, read.city)) or real(read))
    answer = client_for(web.create_app_from_environment()).post("/search", data={"note": NOTE})
    assert answer.status_code == 200 and "Quill Fern" in answer.text
    assert sent == [("Quill Fern", "Ocala")]
