"""nightly.py: one night of the refresh, as the one command that Railway starts (decision d39).

    PYTHONPATH=src python -m datum.nightly look     # can it get in, and which files are new? Changes nothing
    PYTHONPATH=src python -m datum.nightly run      # load the new files, then build and test the tables
    PYTHONPATH=src python -m datum.nightly run weekly      # the same with the full list, such as on the first run

It starts datum.refresh and then does what datum.refresh_build does. The build runs also when a source failed,
because the other sources may have brought something. Nothing here publishes to the app.

Both halves have a limit, because Railway skips a night while the run before it is still going. The loading is a
program of its own for that reason: a server that goes silent can hold it where no alarm inside it is heard, and
ending a program always works. Snowflake takes back what it had not committed.

The last line of the log says "Night done" or "NIGHT FAILED". The exit code is 0 both times: Railway tells GitHub
about a run that ends with another code as if a release of the web app had failed, and that sets off the live
check's alarm (issue 166). So a person, or the alarm of a later step, has to read the log and not the code.
"""

import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timezone

from datum import refresh_build
from datum.refresh_login import LoginError

LONGEST_LOAD = 45 * 60                      # seconds 🟡 an estimate: a night brings one or two small files for each source
USAGE = "usage: python -m datum.nightly look | run [nightly|weekly]"


def load(word: str, program: tuple[str, ...] = (sys.executable, "-m", "datum.refresh"), say: Callable[[str], None] = print) -> bool:
    """Start datum.refresh with look or run. It writes into the same log, and names each source that failed."""
    try:
        return subprocess.run([*program, word], timeout=LONGEST_LOAD).returncode == 0
    except subprocess.TimeoutExpired:       # subprocess.run has ended the program by now
        say(f"The loading had no end after {LONGEST_LOAD} seconds and was stopped.")
        return False


def main(argv: list[str], load: Callable[[str], bool] = load, check_dbt: Callable[[], bool] = refresh_build.dbt_gets_in,
         build: Callable[[str], bool] = refresh_build.build_tonight, say: Callable[[str], None] = print) -> int:
    if argv[1:] != ["look"] and not (argv[1:2] == ["run"] and len(argv) <= 3 and set(argv[2:]) <= set(refresh_build.SELECTORS)):
        say(USAGE)
        return 2
    selector = argv[2] if argv[2:] else refresh_build.selector_of(datetime.now(timezone.utc).date())
    second = ("dbt", check_dbt) if argv[1] == "look" else ("the build", lambda: build(selector))
    failed = []
    for name, step in (("the loading", lambda: load(argv[1])), second):
        try:
            good = step()
        except LoginError as error:         # our own sentence, which holds no value
            good = say(str(error))
        except Exception as error:          # its text could hold a line of a file, and a line can name a person
            good = say(f"{name}: {type(error).__name__}")
        if not good:
            failed.append(name)
    say(f"NIGHT FAILED: {' and '.join(failed)}" if failed else "Night done: everything is in order.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
