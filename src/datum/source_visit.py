"""source_visit.py: ask each publisher for the names of its newest files, and download none of them.

The nightly refresh (decision d39) will run on Railway, the company that hosts the app. This
program answers three questions before that is built: does every publisher answer a program
that runs there, which file is the newest, and when was it posted? The posting times say at
what hour the refresh should run.

What it asks, once per run:
    1. sftp.floridados.gov: one connection, and the names in eleven folders: company filings
       and company events, federal liens and trade names, daily and quarterly. No program loads
       the company events yet (step 8 of the refresh plan).
    2. floridarevenue.com: the names in the state's folder of tax rolls.
    3. www.jacksonville.gov: the page that links to the county's own tax roll.
    4. gis.fdacs.gov: how many food permits there are. The layer gives no date.

It never asks DBPR, whose site turns programs away (question Q138), or the Duval Clerk, whose
terms are an open question (Q4). It writes nothing to disk and needs no secret.

Run from ~/datum with the project's virtual environment active:
    PYTHONPATH=src python -m datum.source_visit
A publisher that does not answer is a result of the visit and not a fault of the program, so the exit
code is 0 all the same, and the log names the publisher. Any other code means that the program itself
broke. Railway tells GitHub about a run that ends with another code as if a release had failed, and
that sets off the live check's alarm about the web app (issue 166, Dec 24, 2026).
"""

import re
import signal
from collections.abc import Callable
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from datum import fdacs, sunbiz_cor, sunbiz_fic, sunbiz_flr, tax_roll
from datum.http_fetch import fetch

EASTERN = ZoneInfo("America/New_York")
COMPANY_EVENTS = "doc/cor/events"           # closings and other changes to existing companies (docs/access/sunbiz.md)
COMPANY_EVENTS_NAME = re.compile(r"\d{8}ce\.txt")
LONGEST_VISIT = 300                         # seconds for one publisher. paramiko can wait for an hour or for ever when a server takes the login and then says nothing
LAST_FILES = 5                              # of a daily folder: enough to see whether the state posts at a steady hour

Ask = Callable[[str], bytes]
Say = Callable[[str], None]


class TooLong(BaseException):
    """A publisher has used up its time. Not an Exception, so that attempt() on one folder cannot take it for that folder's failure and go on."""


def folders() -> list[tuple[str, str, Callable[[str], object]]]:
    """(what it holds, folder, which names count) for each folder of the state's file server."""
    def only(name: str) -> Callable[[str], bool]:
        return lambda listed: listed == name

    daily = [("company filings", sunbiz_cor.DAILY_DIR, sunbiz_cor.DAILY_NAME.fullmatch),
             ("company events", COMPANY_EVENTS, COMPANY_EVENTS_NAME.fullmatch)]
    daily += [(f"lien {kind.name}", kind.remote_dir, sunbiz_flr.FlrDailyFile.from_name) for kind in sunbiz_flr.KINDS]
    daily += [(f"trade name {kind.name}", kind.remote_dir, sunbiz_fic.FicDailyFile.from_name) for kind in sunbiz_fic.KINDS]
    quarterly = [("company list", sunbiz_cor.QUARTERLY_DIR, only(sunbiz_cor.QUARTERLY_ZIP.name))]
    quarterly += [(f"list of lien {kind.name}", sunbiz_flr.QUARTERLY_DIR, only(kind.quarterly_zip)) for kind in sunbiz_flr.KINDS]
    quarterly += [(f"list of trade name {kind.name}", sunbiz_fic.QUARTERLY_DIR, only(kind.quarterly_zip)) for kind in sunbiz_fic.KINDS]
    return daily + quarterly


def eastern(moment: datetime) -> str:
    return moment.astimezone(EASTERN).strftime("%a %b %d %Y, %I:%M %p Eastern")


def attempt(what: str, visit: Callable[[], None], say: Say) -> bool:
    """Run one part of the visit. Any failure is said and the next part still runs, because the visit is there to find failures."""
    try:
        visit()
    except Exception as error:              # every kind: paramiko's own errors, for one, are not OSErrors
        say(f"FAILED {what}: {type(error).__name__}: {error}")
        return False
    return True


def attempt_in_time(what: str, visit: Callable[[], None], say: Say) -> bool:
    """attempt(), ended after LONGEST_VISIT, so that a publisher that never answers cannot keep the next one waiting."""
    def too_long(signal_number, frame):
        raise TooLong

    signal.signal(signal.SIGALRM, too_long)     # the operating system's alarm clock. It interrupts paramiko's waits, some of which have no limit of their own
    signal.alarm(LONGEST_VISIT)
    try:
        return attempt(what, visit, say)
    except TooLong:
        say(f"FAILED {what}: no end after {LONGEST_VISIT} seconds")
        return False
    finally:
        signal.alarm(0)


def visit_file_server(connect: Callable, say: Say) -> None:
    """List each folder once, over one connection, and say when its newest files were posted."""
    client = connect()
    try:
        sftp = client.open_sftp()
        sftp.get_channel().settimeout(sunbiz_flr.TIMEOUT_SECONDS)
        listings = {}                       # the quarterly folders hold several files each, and are asked for once

        def look(what: str, folder: str, counts: Callable[[str], object]) -> None:
            if folder not in listings:
                try:
                    listings[folder] = sftp.listdir_attr(folder)
                except Exception as error:  # kept, so that a folder that refuses is not asked again for its other files
                    listings[folder] = error
            if isinstance(listings[folder], Exception):
                raise listings[folder]
            files = sorted((entry for entry in listings[folder] if counts(entry.filename)), key=lambda entry: entry.filename)
            if not files:
                raise LookupError(f"no such file among the {len(listings[folder])} names in {folder}")
            for entry in reversed(files[-LAST_FILES:]):
                say(f"ok {what}: {entry.filename}, {entry.st_size:,} bytes, posted {eastern(datetime.fromtimestamp(entry.st_mtime, timezone.utc))}")

        answered = [attempt(what, lambda: look(what, folder, counts), say) for what, folder, counts in folders()]
        if not all(answered):
            raise LookupError(f"{answered.count(False)} of {len(answered)} kinds of file were not found")
    finally:
        client.close()


def visit_state_roll(ask: Ask, say: Say) -> None:
    zips = tax_roll.state_zips(ask)
    name, version = max(zips.values(), key=lambda zipped: zipped[1])
    posted = datetime.strptime(version, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    say(f"ok state tax roll: {len(zips)} counties, newest {name}, posted {eastern(posted)}")


def visit_duval_roll(ask: Ask, say: Say, today: date) -> None:
    as_of, address = tax_roll.newest_duval_file(ask(tax_roll.DUVAL_PAGE).decode("utf-8", errors="replace"), today)
    say(f"ok Jacksonville's tax roll: {address.rsplit('/', 1)[-1]}, dated {as_of}")


def visit_food_permits(ask: Ask, say: Say) -> None:
    count = fdacs.answer_to({"where": "1=1", "returnCountOnly": "true"}, "count", ask)
    if count < fdacs.MIN_ROWS:
        raise LookupError(f"{count:,} permits, expected at least {fdacs.MIN_ROWS:,}")
    say(f"ok food permits: {count:,} permits, the layer gives no date")


def visit(connect: Callable = sunbiz_flr.connect, ask: Ask = fetch, say: Say = print, now: datetime | None = None) -> bool:
    """Ask every publisher once. True when all of them answered."""
    now = now or datetime.now(timezone.utc)
    say(f"Visit of {eastern(now)}")
    answers = [
        attempt_in_time("the state's file server", lambda: visit_file_server(connect, say), say),
        attempt_in_time("the state tax roll", lambda: visit_state_roll(ask, say), say),
        attempt_in_time("Jacksonville's tax roll", lambda: visit_duval_roll(ask, say, now.astimezone(EASTERN).date()), say),
        attempt_in_time("the food permits", lambda: visit_food_permits(ask, say), say),
    ]
    say("Every publisher answered." if all(answers) else "At least one publisher did not answer.")
    return all(answers)


if __name__ == "__main__":
    visit()
