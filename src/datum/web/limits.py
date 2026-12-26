"""limits.py: the two spending caps of the public beta (Dec 17, 2026), and the time one search may hold the database (Dec 24, 2026).

Once the app is open to anyone, every search costs a call to Claude, or two, the extraction step, and
nobody is watching the bill in real time. Two caps keep a mistake or a script from running it up:

    APP_SEARCHES_PER_VISITOR    searches one network address may run in one window. Default 20
    APP_SEARCH_WINDOW_MINUTES   the length of that window, in minutes. Default 10
    APP_MODEL_CALLS_PER_DAY     calls to the extraction step the whole app may make in one UTC day. Default 2,000
    APP_CLIENT_IP_HEADER        optional. The request header in which the host's proxy puts the visitor's
                                address, X-Real-IP on Railway. Unset, the address the request came from is used

Both caps live in memory. A restart starts both counts again from zero, and two copies of the app
would each count on their own. That is acceptable for one copy of the app on one host, so the
app runs as one copy. The daily cap therefore bounds a day's calls between restarts, not across them.

A setting that is not a whole number above zero stops the start, like a missing access code: a
typing mistake must not turn a cap off (rule W8, fail closed).

The third limit is SEARCH_SECONDS, and it has no setting. It guards the database and not the bill:
a 500-character note of single letters kept a copy of the register busy for 35 to 42 seconds.
"""

import ipaddress                            # a header's value is believed only when it is a network address
import math                                 # rounds a wait up to a whole minute
import threading                            # a lock, because requests are answered on several threads
import time                                 # the clock the window is measured on
from collections import OrderedDict, deque  # the addresses seen, oldest first, and each one's search times
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime

DEFAULT_SEARCHES_PER_VISITOR = 20
DEFAULT_SEARCH_WINDOW_MINUTES = 10
DEFAULT_MODEL_CALLS_PER_DAY = 2000
SEARCH_SECONDS = 20
# Measured on Dec 24, 2026. The slowest real name found in the live app, two initials and SERVICES, took 11.4 seconds
# there, of which the model call is about one, and it found the right companies. Ten seconds could refuse such a name.
QUERY_CANCELED = "57014"                    # what Postgres calls a question it stopped (PostgreSQL documentation, appendix A, class 57)
MOST_VISITORS_HELD = 10_000                 # past this many addresses in one window, the oldest is forgotten, so memory stays bounded


@dataclass(frozen=True)
class Settings:
    searches_per_visitor: int = DEFAULT_SEARCHES_PER_VISITOR
    search_window_minutes: int = DEFAULT_SEARCH_WINDOW_MINUTES
    model_calls_per_day: int = DEFAULT_MODEL_CALLS_PER_DAY
    client_ip_header: str = ""              # empty: the address the request came from


def whole_number(environ: Mapping[str, str], name: str, default: int) -> int:
    """The setting as a whole number above zero, or the default when it is unset. Raises RuntimeError for anything else."""
    text = environ.get(name, "").strip()
    if not text:
        return default
    if not (text.isascii() and text.isdigit()) or int(text) < 1:
        raise RuntimeError(f"{name} is not a whole number above zero, so the app will not start.")   # the value is not repeated
    return int(text)


def settings_from_environment(environ: Mapping[str, str]) -> Settings:
    return Settings(
        searches_per_visitor=whole_number(environ, "APP_SEARCHES_PER_VISITOR", DEFAULT_SEARCHES_PER_VISITOR),
        search_window_minutes=whole_number(environ, "APP_SEARCH_WINDOW_MINUTES", DEFAULT_SEARCH_WINDOW_MINUTES),
        model_calls_per_day=whole_number(environ, "APP_MODEL_CALLS_PER_DAY", DEFAULT_MODEL_CALLS_PER_DAY),
        client_ip_header=environ.get("APP_CLIENT_IP_HEADER", "").strip(),
    )


class SearchesPerVisitor:
    """At most `limit` searches from one address in any `seconds` long stretch: a sliding window, not a clock-aligned one.

    It keeps, for each address, the times of its searches inside the window, and nothing else.
    An address with no search in the window is dropped on the next call, so no address is held
    in memory for longer than one window after its last search while the app is in use.
    """

    def __init__(self, limit: int, seconds: float, clock: Callable[[], float] = time.monotonic, most: int = MOST_VISITORS_HELD):
        self.limit, self.seconds, self.clock, self.most = limit, seconds, clock, most
        self.times: OrderedDict[str, deque[float]] = OrderedDict()
        self.lock = threading.Lock()

    def allow(self, visitor: str) -> bool:
        """Count one search for this address and return True, or return False and count nothing when it is over the limit."""
        with self.lock:
            now = self.clock()
            while self.times:               # the addresses are in the order of their last search, so the stale ones are at the front
                oldest, kept = next(iter(self.times.items()))
                if now - kept[-1] < self.seconds:
                    break
                del self.times[oldest]      # every search of this address has left the window
            kept = self.times.setdefault(visitor, deque())
            while kept and now - kept[0] >= self.seconds:
                kept.popleft()
            if len(kept) >= self.limit:
                return False
            kept.append(now)
            self.times.move_to_end(visitor)
            while len(self.times) > self.most:
                self.times.popitem(last=False)
            return True

    def minutes_to_wait(self, visitor: str) -> int:
        """In how many minutes, rounded up, this address may search again: when the oldest search it still has in the window leaves it."""
        with self.lock:
            kept = self.times.get(visitor)
            return max(1, math.ceil((kept[0] + self.seconds - self.clock()) / 60)) if kept else 1


class ModelCallsPerDay:
    """At most `limit` calls to the extraction step in one UTC day, for the whole app."""

    def __init__(self, limit: int, today: Callable[[], date] = lambda: datetime.now(UTC).date()):
        self.limit, self.today = limit, today
        self.day: date | None = None
        self.used = 0
        self.lock = threading.Lock()

    def take(self) -> bool:
        """Take one call from today's allowance and return True, or return False when none is left."""
        with self.lock:
            day = self.today()
            if day != self.day:             # a new UTC day: the count starts again
                self.day, self.used = day, 0
            if self.used >= self.limit:
                return False
            self.used += 1
            return True


class SearchTookTooLong(Exception):
    """The database had no answer for one search within SEARCH_SECONDS."""


class TimeLimited:
    """A database connection whose questions share one allowance of time.

    One search asks the database many questions. Postgres can stop a single question after a
    set time (statement_timeout), and it knows nothing of the search they belong to. So before
    each question this tells Postgres how much of the search's time is left. A question that
    outlasts it is stopped by Postgres itself, which frees the database at once. An app that
    only stopped waiting would leave the question running there.

    The time runs from the moment the connection is handed over.
    """

    def __init__(self, conn, seconds: float = SEARCH_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.conn, self.clock, self.began, self.ends = conn, clock, (now := clock()), now + seconds

    def execute(self, sql, values=None):
        milliseconds = int((self.ends - self.clock()) * 1000)
        if milliseconds < 1:                # Postgres reads 0 as "no limit", so 0 must never be sent
            raise SearchTookTooLong
        self.conn.execute("select set_config('statement_timeout', %s, false)", (str(milliseconds),))
        try:
            return self.conn.execute(sql, values)
        except Exception as error:
            if getattr(error, "sqlstate", None) == QUERY_CANCELED:
                raise SearchTookTooLong from None
            raise

    def stopping_after(self, seconds: float) -> "TimeLimited":
        """The same connection for a step the search can do without: it has to end `seconds` after the search began, so that the steps behind it keep the rest of the time."""
        part = type(self)(self.conn, 0, self.clock)
        part.ends = min(self.ends, self.began + seconds)
        return part

    def on(self, conn) -> "TimeLimited":
        """Another connection with the same allowance: both have to end when the search does (web/ahead.py)."""
        other = type(self)(conn, 0, self.clock)
        other.began, other.ends = self.began, self.ends
        return other

    def __getattr__(self, name: str):
        """Python calls this for whatever this class lacks: the connection's own answers."""
        return getattr(self.conn, name)


def visitor_address(client_host: str, headers: Mapping[str, str], header_name: str) -> str:
    """The address a visitor is counted under: the named header's address when the setting names one and it holds a valid
    network address, otherwise the address the request came from. Behind a host's proxy every request comes from the proxy,
    so without the header every visitor would share one count."""
    if header_name:
        # The last entry is the one the proxy wrote; the ones before it are whatever the visitor sent. A proxy may add its own
        # header line instead of joining the visitor's, so every line is read, not only the first.
        lines = headers.getlist(header_name) if hasattr(headers, "getlist") else [headers.get(header_name, "")]
        given = ",".join(lines).split(",")[-1].strip()
        try:
            address = ipaddress.ip_address(given)
        except ValueError:                  # not an address: a made-up value must not give a script a fresh count each time
            address = None
        # An IPv6 scope id ("fe80::1%" and any text after it) is never a visitor's public address, and its text could be any length.
        if address is not None and not getattr(address, "scope_id", None):
            if address.version == 6 and address.ipv4_mapped:   # ::ffff:203.0.113.7 is 203.0.113.7
                return str(address.ipv4_mapped)
            if address.version == 6:        # one home or phone holds a whole /64 block, so it counts as one visitor
                return str(ipaddress.ip_network(f"{address}/64", strict=False))
            return str(address)
    return client_host


@dataclass(frozen=True)
class Caps:
    """The two caps one app holds, and the header its visitors are told apart by."""
    searches: SearchesPerVisitor
    model_calls: ModelCallsPerDay
    client_ip_header: str = ""


def caps_from(settings: Settings, clock: Callable[[], float] = time.monotonic,
              today: Callable[[], date] = lambda: datetime.now(UTC).date()) -> Caps:
    return Caps(SearchesPerVisitor(settings.searches_per_visitor, settings.search_window_minutes * 60, clock),
                ModelCallsPerDay(settings.model_calls_per_day, today), settings.client_ip_header)
