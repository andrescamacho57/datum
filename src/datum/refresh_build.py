"""refresh_build.py: build and test Datum's tables after the night's files are loaded (decision d39, step 5).

This is the fifth of the nightly refresh's six steps. datum.refresh does the four before it, and publishing to
the app comes next. It runs dbt, the program that builds the tables from our SQL and tests them, with one of the
two lists in pipeline/selectors.yml:

    nightly   everything but the four tables of the stores
    weekly    everything, on Saturday

When a test that reads the tables of the stores fails at night, the weekly build follows in the same night. Those
tables may then be older than what they were built from, such as a new list of food permits, and building them again
may be the cure. Any other failure waits for a person, because the weekly build costs four times as much.

After a merged change to the models of the stores, their macros or their seeds, a person runs the weekly list
that day, above all when the change hides a name. No test may notice that the store tables are older.

What makes a build good: dbt ends with 0, and it says so for at least one table. A failed test stops what reads
the tested table, so after a bad build some tables are new and some are old. Nothing may be published then.

dbt's own output goes to a file, because a database's error can quote a value, and a value can be a name. The
log of the host gets the names of our own tables and tests, and nothing else.

On Railway dbt uses the refresh's own login and builds the live tables, in the PROD_ schemas. On the Mac it
builds the development tables, as every other run of dbt there (refresh_login.py).

Run from ~/datum with the project's virtual environment active:
    PYTHONPATH=src python -m datum.refresh_build             # the list of the day
    PYTHONPATH=src python -m datum.refresh_build weekly      # or the one you name
It ends with 1 when the build is not good.
"""

import json
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

from datum.refresh_login import dbt_options

PIPELINE = Path(__file__).resolve().parents[2] / "pipeline"
SELECTORS = ("nightly", "weekly")
SATURDAY = 5                                # as date.weekday() counts, from Monday = 0
STORES = ("int_food_permit_links", "int_tax_account_links", "int_tax_account_shop_links", "company_places")
BAD = {"error", "fail", "skipped", "runtime error"}
LONGEST_BUILD = 45 * 60                     # seconds. The full build of Jan 1, 2027 took 22 minutes


def selector_of(day: date) -> str:
    return "weekly" if day.weekday() == SATURDAY else "nightly"


def build(selector: str, pipeline: Path = PIPELINE, run: Callable = subprocess.run, say: Callable[[str], None] = print) -> bool:
    """Run dbt and say what came of it. True when every table was built and every test passed."""
    results = pipeline / "target" / "run_results.json"
    results.unlink(missing_ok=True)         # or an early stop would be judged by the results of an earlier build
    results.parent.mkdir(exist_ok=True)
    with (pipeline / "target" / f"refresh_build_{selector}.log").open("w") as log, dbt_options() as options:
        try:
            code = run(["dbt", "build", "--selector", selector, *options], cwd=pipeline, stdout=log, stderr=subprocess.STDOUT, timeout=LONGEST_BUILD).returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            say(f"{selector} build: dbt did not finish ({type(error).__name__})")
            return False
    nodes = json.loads(results.read_text())["results"] if results.exists() else []
    statuses = Counter(node["status"] for node in nodes)
    bad = [node["unique_id"] for node in nodes if node["status"] in BAD]
    say(f"{selector} build: dbt ended with {code}. " + ", ".join(f"{count} {status}" for status, count in sorted(statuses.items())))
    for name in bad[:20]:
        say(f"  not good: {name}")
    return code == 0 and not bad and statuses["success"] > 0


def dbt_gets_in(pipeline: Path = PIPELINE, run: Callable = subprocess.run, say: Callable[[str], None] = print) -> bool:
    """Can dbt connect to Snowflake? It builds nothing. Its output names the account, so it goes to the file too."""
    (pipeline / "target").mkdir(exist_ok=True)
    with (pipeline / "target" / "refresh_debug.log").open("w") as log, dbt_options() as options:
        try:
            code = run(["dbt", "debug", *options], cwd=pipeline, stdout=log, stderr=subprocess.STDOUT, timeout=300).returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            say(f"dbt did not finish ({type(error).__name__})")
            return False
    say("dbt can connect." if code == 0 else f"dbt can't connect: it ended with {code}")
    return code == 0


def stores_failed(pipeline: Path = PIPELINE) -> bool:
    """Did a test of the last build fail, or stop with an error, that reads a table of the stores? dbt's manifest says what each test reads."""
    results, manifest = (pipeline / "target" / name for name in ("run_results.json", "manifest.json"))
    if not results.exists() or not manifest.exists():
        return False
    nodes, stores = json.loads(manifest.read_text())["nodes"], {f"model.datum.{table}" for table in STORES}
    failed = [node["unique_id"] for node in json.loads(results.read_text())["results"] if node["status"] in ("fail", "error")]
    return any(stores & set(nodes[name]["depends_on"]["nodes"]) for name in failed if name.startswith("test.") and name in nodes)


def build_tonight(selector: str, build: Callable[[str], bool] = build, stores_failed: Callable[[], bool] = stores_failed,
                  say: Callable[[str], None] = print) -> bool:
    if build(selector):
        return True
    if selector == "weekly" or not stores_failed():
        return False
    say("A test that reads the tables of the stores failed. Trying again with those tables.")
    return build("weekly")


def main(argv: list[str]) -> int:
    if len(argv) > 2 or argv[1:] and argv[1] not in SELECTORS:
        print("usage: python -m datum.refresh_build [nightly|weekly]")
        return 2
    return 0 if build_tonight(argv[1] if argv[1:] else selector_of(datetime.now(timezone.utc).date())) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
