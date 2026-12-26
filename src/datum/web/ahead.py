"""ahead.py: a search asks the database its slow questions side by side, and none of them twice (Dec 26, 2026).

One search asks the register about 35 questions, one after the other. Most of the time goes to a
few of them, and those few follow from the fields the model read: names near the typed one, trade
names near it, the names in the typed town. They do not wait for each other's answers, so they
don't have to wait for each other.

    the fields ──▶ questions_ahead() ──▶ helpers, each on its own connection ──┐
                                                                               ▼
    the search itself, unchanged ──── asks as it always did ────▶ Notebook: asked already? ──▶ the answer

The search's own steps know nothing of this. They ask a backend, and the backend is wrapped
(Shared): it looks in the search's notebook first. When a helper has the answer, it is there.
When a helper is still at it, the search waits for that helper, though not forever. When
nobody has asked, the search asks by itself. So a helper can't change an answer, and a question
that was guessed wrong costs the database some work and the search nothing.

A notebook lives as long as its search. When the search is over, a helper finishes the one
question it is at and asks no other, so what was typed leaves the app's memory with it.
"""

import logging
import threading
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass

from datum.last_step import LAST_STEP_SECONDS
from datum.name_ranking import READINGS_ASKED, PostgresNameLookup, county_or_town, find, read_fields, squeezed
from datum.places import PostgresPlaces, Sign, place_typed
from datum.report_builder import PostgresReportBackend
from datum.search import CANDIDATE_POOL, PostgresBackend, everyone_by_that_name, name_key, other_spellings
from datum.web import limits

log = logging.getLogger("datum.web")

HELPERS = 8                                 # questions that all searches together may have running ahead. Past that the rest wait, and a search asks what nobody has begun
PATIENCE = 5.0                              # seconds a search waits for a helper that is still asking. After one such wait in vain it waits for none, and asks by itself.
# A load that swaps a table waits for the searches that have read it, and Postgres makes everybody who comes later wait for the load. A helper
# that came later would then wait for the load, the load for the search, and the search for the helper. The search's own connection need not
# wait for a table it has read before.
KEPT_OPEN = HELPERS + 1                     # connections that stay open between searches: the search's own and its helpers'


class SearchIsOver(Exception):
    """Nobody waits for this answer any more."""


class Notebook:
    """The questions of one search and their answers. Whoever comes first with a question asks it, and the others wait for that answer."""

    def __init__(self):
        self.answers: dict[tuple, Future] = {}
        self.lock = threading.Lock()
        self.closed = False                 # the search is over
        self.patience = PATIENCE

    def answer(self, question: tuple, ask: Callable):
        if self.closed:
            raise SearchIsOver
        with self.lock:
            asked = self.answers.get(question)
            first = asked is None
            if first:
                asked = self.answers[question] = Future()
        if not first:
            try:
                return asked.result(self.patience)
            except Exception:               # whoever asked it failed, or is still at it. That may be that one's connection, so it is asked again here, and what goes wrong now is this one's own
                if not asked.done():
                    self.patience = 0
                return ask()
        try:
            found = ask()
        except BaseException as error:
            with self.lock:
                del self.answers[question]
            asked.set_exception(error)
            raise
        asked.set_result(found)
        return found


class Shared:
    """A backend whose questions go through the notebook. Everything else about it is its own."""

    def __init__(self, backend, notebook: Notebook):
        self._backend, self._notebook = backend, notebook

    def __getattr__(self, name: str):
        own = getattr(self._backend, name)
        if not callable(own):
            return own

        def ask(*values):
            return self._notebook.answer((type(self._backend).__name__, name, repr(values)), lambda: own(*values))
        return ask


@dataclass(frozen=True)
class Backends:
    """What a search asks, on one connection."""

    search: object
    report: object
    places: object


def backends_on(conn: limits.TimeLimited, notebook: Notebook) -> Backends:
    names = Shared(PostgresNameLookup(conn.stopping_after(LAST_STEP_SECONDS)), notebook)
    return Backends(Shared(PostgresBackend(conn, names), notebook), Shared(PostgresReportBackend(conn), notebook), Shared(PostgresPlaces(conn), notebook))


def questions_ahead(read) -> list[Callable[[Backends], object]]:
    """The slow questions that the search by name will ask for these fields, the slowest first. `read` holds what the model returned (models.Extracted).

    Each one calls the search's own functions, so that it asks in the very words in which the
    search will. One that the search words differently is a wasted question and no wrong answer.
    """
    asked: list[Callable[[Backends], object]] = []
    names = [name for name in dict.fromkeys((read.business_name, read.name_with_zip)) if name_key(name)]     # whether a number belongs to the name is settled later (search.name_or_zip_code)
    for name in names:
        for key in (name_key(name), *(key for key, _ in other_spellings(name))):
            asked.append(lambda on, key=key: on.search.nearest(key, CANDIDATE_POOL))
            asked.append(lambda on, key=key: on.search.by_trade_name(key, CANDIDATE_POOL))
    if not names:
        return []

    def typed(on: Backends):
        return read_fields(on.search.name_lookup, read.business_name, read.city, read.zip_code, read.street, read.name_with_zip)

    def one_reading(on: Backends, at: int) -> None:
        fields, lookup = typed(on), on.search.name_lookup
        for reading in fields.readings[at:at + 1]:
            for column, place in (("town", county_or_town(reading.town)), ("zip5", fields.zip5)):
                if place:
                    lookup.in_place(column, place, reading.name)
            lookup.exactly(squeezed(reading.name), fields.zip5)

    def stores(on: Backends) -> None:
        for name in names:
            if words := list(Sign.read(name).words):
                on.places.named(words, read.city, read.zip_code)
        place_typed(on.places, [], read.city, read.zip_code, read.street)

    asked.insert(1, lambda on: find(on.search.name_lookup, typed(on)))
    asked += [lambda on, at=at: one_reading(on, at) for at in reversed(range(1, READINGS_ASKED))]    # from the last one, while find() goes on from the first
    return [*asked[:3], stores, lambda on: everyone_by_that_name(on.search, read.business_name), *asked[3:]]


class Connections:
    """Connections to Postgres that stay open between searches. Opening one takes longer than most questions, and a new one is slow at first.

    There is never one more than there are requests and helpers at work, so nothing here has
    to wait its turn. psycopg_pool was tried first: when Postgres has restarted it throws the
    dead connections out one by one, a second or more apart, and two searches in a row said
    "unavailable" with the database long back.
    """

    def __init__(self, connect: Callable):
        self.connect, self.idle = connect, deque()              # a deque takes and gives from several threads at once

    @contextmanager
    def connection(self) -> Iterator:
        conn = self.one_that_answers()
        try:
            yield conn
        finally:
            self.give_back(conn)

    def one_that_answers(self):
        while True:
            try:
                conn = self.idle.pop()                          # the one used last, which is the one most likely to be alive
            except IndexError:
                return self.connect()
            try:
                conn.execute("select 1")
                return conn
            except Exception:                                   # Postgres has closed it since, in a restart for example, and the others with it
                conn.close()
                self.close_idle()

    def close_idle(self) -> None:
        """Trying them one by one could take 5 seconds each, when the database's machine is gone without a word."""
        while self.idle:
            try:
                self.idle.pop().close()
            except IndexError:                                  # another request took the last one
                return

    def give_back(self, conn) -> None:
        """Every question is a read, so all there is to take back is the search's settings, its time limit among them."""
        try:
            conn.rollback()
        except Exception:
            conn.close()
            return
        if len(self.idle) < KEPT_OPEN:
            self.idle.append(conn)
        else:
            conn.close()


class Helpers:
    """The threads and connections that all searches share."""

    def __init__(self, connections: Connections, threads: ThreadPoolExecutor | None = None):
        self.connections, self.threads = connections, threads or ThreadPoolExecutor(HELPERS, thread_name_prefix="ahead")

    @contextmanager
    def open_backends(self) -> Iterator[tuple]:
        """The three backends of one request. The search one has ask_ahead(), which sends the helpers off."""
        notebook = Notebook()
        with self.connections.connection() as conn:
            limited = limits.TimeLimited(conn)
            on = backends_on(limited, notebook)
            on.search.ask_ahead = lambda read: self.ask(read, limited, notebook)
            try:
                yield on.search, on.report, on.places
            finally:
                notebook.closed = True

    def ask(self, read, limited: limits.TimeLimited, notebook: Notebook) -> None:
        for question in questions_ahead(read):
            self.threads.submit(self.help, question, limited, notebook)

    def help(self, question: Callable[[Backends], object], limited: limits.TimeLimited, notebook: Notebook) -> None:
        if notebook.closed:
            return
        try:
            with self.connections.connection() as conn:
                question(backends_on(limited.on(conn), notebook))
        except SearchIsOver:
            return
        except Exception as error:          # the search asks by itself, and what goes wrong there is its own to say. Only the kind of error is logged, because its message can quote what was typed
            log.warning("a question asked ahead failed: %s", type(error).__name__)
