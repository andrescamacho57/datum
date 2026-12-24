"""dbpr_drop.py: take in a DBPR file that a person downloaded (decision d39, step 2).

DBPR (the Florida Department of Business and Professional Regulation) turns programs away
from its download server, and Datum never works around that (question Q138). So a person
downloads the file in a browser and saves it into one folder on the Mac. This program does
the rest, and it never contacts DBPR.

The folder, in the home folder of the person who runs it:
    DBPR files/Drop here/            save the downloaded files here
    DBPR files/Not taken in/         a file that was not taken in is moved here, never deleted
    DBPR files/What happened.txt     what happened to each file, newest last

What happens to a file in "Drop here":
    1. Its name has to be one that DBPR uses. A browser's own ending, such as " (1)", is ignored.
    2. It has to be new: not a file Datum holds, not older than the newest one it holds, and not
       a second version from the same day.
    3. The Mac has to know the day of its download, and a browser's note must not name another site.
       dbpr.py checks its shape: the header, the columns of every row, enough rows, a whole last line.
    4. It moves to data/raw/dbpr/to_upload/ under a name that starts with the day of the download,
       such as 20270105_CONSTRUCTIONLICENSE_1.csv, because DBPR never changes its names, and it gets
       its row in the fetch manifest.
    5. The manifest and the file are uploaded to their Snowflake stages, which are holding areas for
       files, and the file moves on to data/raw/dbpr/. Loading it is the work of scripts 14 and 18 in
       snowflake/, which this program does not run.

A file that fails step 1, 2 or 3 moves to "Not taken in". Every run starts with what still waits in
to_upload/, so a run may stop at any point and Snowflake may be out of reach for days.

Run from ~/datum with the project's virtual environment active:
    python src/datum/dbpr_drop.py run          # take in what is in the folder now
    python src/datum/dbpr_drop.py install      # have the Mac run it whenever the folder changes
    python src/datum/dbpr_drop.py uninstall    # stop that. The folder and its files stay

After a change of this file, dbpr.py or manifest.py, run install again: the Mac runs a copy.
"""

import fcntl                                # a lock on a file, so two runs never work on the folder at once
import json                                 # reads what the snow program prints
import os                                   # the number of the logged-in user, and the job's own settings
import plistlib                             # writes the settings file that macOS reads
import re                                   # takes a file name apart
import shutil                               # copies a file, and finds the snow program
import subprocess                           # runs snow, launchctl and osascript
import sys                                  # command-line arguments, the exit code and this Python's own path
import time                                 # a short wait while a file is still being written
import traceback                            # prints an error with the place it came from
from collections.abc import Callable        # the type of a function that is handed over
from dataclasses import dataclass, replace  # a class of plain fields, and a copy of one with a field changed
from datetime import datetime, timezone     # timestamps and the UTC time zone
from pathlib import Path                    # file paths
from urllib.parse import quote, urlsplit    # take an address apart and escape odd letters in it. They open none
from zoneinfo import ZoneInfo               # Eastern time, for the day in a file's name

try:                                        # imported as datum.dbpr_drop (pytest puts src/ on the import path)
    from datum.dbpr import LICENSE_FILE, RAW_DIR, SOURCE, DbprFile, DbprValidationError, discipline_file
    from datum.manifest import MANIFEST_PATH, read_manifest, record_fetch, sha256_of
except ModuleNotFoundError:                 # run as a script: Python puts the script's own folder on the path
    from dbpr import LICENSE_FILE, RAW_DIR, SOURCE, DbprFile, DbprValidationError, discipline_file
    from manifest import MANIFEST_PATH, read_manifest, record_fetch, sha256_of

EASTERN = ZoneInfo("America/New_York")
LICENSES_STAGE = "@datum.raw.dbpr_licenses_stage"          # both stages: snowflake/14_dbpr_raw.sql
DISCIPLINE_STAGE = "@datum.raw.dbpr_discipline_stage"
MANIFEST_STAGE = "@datum.raw.fetch_manifest_stage"         # snowflake/18_fetch_manifest.sql
STILL_ARRIVING = (".crdownload", ".download", ".part", ".tmp")   # how Chrome, Safari and Firefox name a download that is not finished
SETTLE_SECONDS = 2                                         # a file whose size holds still this long is complete
UPLOAD_TIMEOUT_SECONDS = 600
ONE_DAY_SECONDS = 86_400
LABEL = "com.datum.dbpr-drop"                              # the job's name in macOS
CHECK_EVERY_SECONDS = 3600
PROGRAM_FILES = ("dbpr_drop.py", "dbpr.py", "manifest.py")
NOTIFY = "DBPR_DROP_NOTIFIES"                              # set for the job alone: in a terminal the lines are printed


class Refused(Exception):
    """The file is broken, unknown or not needed. The message says why, for the person who dropped it."""


class UploadFailed(Exception):
    """Snowflake did not take the file. The next run tries again."""


@dataclass(frozen=True)
class Places:
    """Every path the program touches, so a test can point all of them at a temporary folder."""

    home: Path                              # the folder "DBPR files"
    data: Path = RAW_DIR.parent             # the repo's data/raw/, which git ignores
    snow: str = "snow"                      # the Snowflake command-line program

    @property
    def drop(self) -> Path:
        return self.home / "Drop here"

    @property
    def not_taken_in(self) -> Path:
        return self.home / "Not taken in"

    @property
    def log(self) -> Path:
        return self.home / "What happened.txt"

    @property
    def program(self) -> Path:              # hidden: the copy that the Mac runs, its lock and its errors
        return self.home / ".program"

    @property
    def stored(self) -> Path:
        return self.data / RAW_DIR.name

    @property
    def to_upload(self) -> Path:
        return self.stored / "to_upload"

    @property
    def manifest(self) -> Path:
        return self.data / MANIFEST_PATH.name


# --- One file -------------------------------------------------------------------------

def state_name(file_name: str) -> str:
    """DBPR's own name of a file, without what a browser adds to a second download: "X (1).csv", "X(1).csv", "X-1.csv", "X 2.csv". A file put back from "Not taken in" can have two such endings."""
    return re.sub(r"(?: ?\([0-9]+\)|[- ][0-9]+)+(?=\.csv\Z)", "", file_name)


def undated(file_name: str) -> str:
    """The name without the day in front of it: 20270105_CONSTRUCTIONLICENSE_1.csv is CONSTRUCTIONLICENSE_1.csv."""
    return re.sub(r"\A[0-9]{8}_", "", file_name)


def spec_for(file_name: str) -> tuple[DbprFile, str]:
    """What a healthy copy of this file looks like, and the stage it belongs on."""
    name = state_name(file_name)
    if name == LICENSE_FILE.file_name:
        return LICENSE_FILE, LICENSES_STAGE
    years = re.fullmatch(r"contractor_disc_lic_([0-9]{2})([0-9]{2})\.csv", name)
    if years and int(years[2]) == (int(years[1]) + 1) % 100:       # two years in a row, such as 2627
        return discipline_file(years[1] + years[2]), DISCIPLINE_STAGE
    raise Refused("Datum does not know this file's layout yet, so nothing was uploaded. The file is kept")


def downloaded_at(path: Path) -> datetime:
    """When the file was created on this computer, in UTC and whole seconds.

    That is the start of the download, and moving the file keeps it. A copy can get a new
    time, and saved_from() compares it with the time of the download. Linux does not say when a file was created, so
    there the time of its last change has to do.
    """
    facts = path.stat()
    return datetime.fromtimestamp(int(getattr(facts, "st_birthtime", facts.st_mtime)), tz=timezone.utc)


def kept_beside(path: Path, name: str, form: str) -> str:
    """One of the notes that macOS keeps beside a file, or nothing when it is not there."""
    return subprocess.run(["/usr/bin/xattr", form, name, str(path)], capture_output=True, text=True).stdout


def saved_from(path: Path, spec: DbprFile) -> str:
    """The address the browser got the file from, or DBPR's published one when the browser left no note of it.

    A browser on a Mac can note the address beside the file. The note is a list, with the file's own
    address first and the page that linked to it second. A note that names another site stops the file.
    What follows a "?" is left out, because a site can put a passing token there.

    No note is normal: Chrome left none on any file it saved on the Mac in December 2026, and the
    first real files were refused for it. Such a file rests on the word of the person who saved it here,
    and on its name and shape, and the address on record is the one DBPR publishes such a file under.

    The second note is always needed. It says what app downloaded the file and when, and that has to be
    within a day of the file's creation, or the day of the download is not known. A copy made in the
    Finder keeps both times and passes. Some other copies, and most files from a zip, do not.
    """
    note = kept_beside(path, "com.apple.metadata:kMDItemWhereFroms", "-px")
    try:
        address = urlsplit(plistlib.loads(bytes.fromhex(note))[0] if note.strip() else spec.url)
        from_dbpr = address[:2] == urlsplit(spec.url)[:2]          # https and the host
    except Exception:                       # the note cannot be read: it can hold anything
        from_dbpr = False
    if not from_dbpr:
        raise Refused(f"the browser's note does not say that it came from {urlsplit(spec.url).netloc}. Download it there")
    download = re.match(r"[0-9a-f]+;([0-9a-f]+);[^;]+;", kept_beside(path, "com.apple.quarantine", "-p"))   # flags, seconds since 1970, app, id. A copy can lose the app
    if not download or abs(int(download[1], 16) - downloaded_at(path).timestamp()) > ONE_DAY_SECONDS:
        raise Refused("it looks like a copy or like a file from a zip, so the day of its download is not known. Download it again, straight into this folder")
    return address._replace(path=quote(address.path, safe="/%"), query="", fragment="").geturl()


def day_text(moment: datetime) -> str:
    return f"{moment.astimezone(EASTERN):%b %-d, %Y}"


def wait_until_whole(path: Path) -> None:
    """Return once the file's size holds still, so nothing is writing to it any more, and the browser has had time for its note."""
    size = -1
    while size != (size := path.stat().st_size):
        time.sleep(SETTLE_SECONDS)


def take_in(places: Places, path: Path) -> str:
    """Check one file and move it to to_upload/. Returns the sentence that says so."""
    spec, _ = spec_for(path.name)
    fetched_at, checksum = downloaded_at(path), sha256_of(path)
    target = places.to_upload / f"{fetched_at.astimezone(EASTERN):%Y%m%d}_{spec.file_name}"
    held = [row for row in read_manifest(places.manifest) if row.source == SOURCE and undated(row.file_name) == spec.file_name]
    same = next((row for row in held if row.sha256 == checksum), None)
    if same:
        raise Refused(f"Datum already holds this exact file, downloaded on {day_text(same.fetched_at_utc)}")
    newest = max((row.fetched_at_utc for row in held), default=None)
    if newest and fetched_at <= newest:
        raise Refused(f"Datum already holds a newer one, downloaded on {day_text(newest)}")
    if any(row.file_name == target.name for row in held) or target.exists() or (places.stored / target.name).exists():
        raise Refused("another version from the same day was taken in before it, and Datum keeps one a day. Download it again tomorrow")
    saved_from(path, spec)
    try:
        rows = replace(spec, file_name=path.name).validate(path.parent).data_rows
    except DbprValidationError as error:
        raise Refused(str(error).splitlines()[0].removeprefix(f"{path.name}: ").rstrip(".")) from error   # the lines after the first can repeat a row of the file
    path.rename(target)                     # one step that happens or does not, so there is never half a file
    record_row(places, target)
    return f"it has {rows:,} rows and is stored as {target.name}"


def bring_in(places: Places, path: Path) -> None:
    """Take in one file from the folder, or move it aside and say why."""
    wait_until_whole(path)
    try:
        sentence = take_in(places, path)
    except Refused as reason:
        set_aside(places, path)
        tell(places, "DBPR file not taken in", path.name, str(reason))
    else:
        tell(places, "DBPR file taken in", path.name, sentence)


def set_aside(places: Places, path: Path) -> None:
    """Move a refused file out of the folder, and never over an earlier one of the same name."""
    places.not_taken_in.mkdir(exist_ok=True)
    target, number = places.not_taken_in / path.name, 2
    while target.exists():
        target, number = places.not_taken_in / f"{path.stem} {number}{path.suffix}", number + 1
    path.rename(target)


# --- The upload -----------------------------------------------------------------------

def record_row(places: Places, path: Path) -> None:
    """Give a file in to_upload/ its row in the fetch manifest, unless it has one."""
    if any(row.source == SOURCE and row.file_name == path.name for row in read_manifest(places.manifest)):
        return
    spec, _ = spec_for(undated(path.name))
    record_fetch(SOURCE, path, saved_from(path, spec), fetched_at_utc=downloaded_at(path), is_approximate=True, manifest_path=places.manifest)


def put(places: Places, path: Path, stage: str, overwrite: bool = False) -> None:
    """Upload one file to a stage. PUT uses no warehouse, so this costs no credits.

    SKIPPED means that the stage has the name already: an earlier run uploaded the file and
    stopped before it could move it. A file under a dated name never changes, so that is fine.
    """
    if "'" in str(path):                    # the address stands between single quotes in the statement
        raise UploadFailed("the path of the file holds a quote mark")
    statement = f"PUT 'file://{path}' {stage} AUTO_COMPRESS=TRUE OVERWRITE={str(overwrite).upper()}"
    done = subprocess.run([places.snow, "sql", "-c", "datum", "--format", "json", "-q", statement],
                          capture_output=True, text=True, timeout=UPLOAD_TIMEOUT_SECONDS)
    answer = [row["status"] for row in json.loads(done.stdout)] if done.returncode == 0 else []
    if answer not in (["UPLOADED"], ["SKIPPED"]):
        print(done.stderr, file=sys.stderr)                        # for the job's hidden error file only, because it can name the account
        raise UploadFailed("Snowflake did not take the file")


def upload(places: Places, path: Path) -> None:
    """Put the manifest and one file on their stages, then move the file to the ones that are done."""
    record_row(places, path)                # it has one, unless a run stopped right before writing it
    put(places, places.manifest, MANIFEST_STAGE, overwrite=True)   # first, so the stage never holds a file whose row it lacks
    put(places, path, spec_for(undated(path.name))[1])
    path.rename(places.stored / path.name)
    tell(places, "DBPR file uploaded", path.name, "it waits in Snowflake until it is loaded")


# --- A run ----------------------------------------------------------------------------

def tell(places: Places, title: str, file_name: str, sentence: str) -> None:
    """Write one line to the log, and show it as a notification when the Mac runs the program."""
    name = "".join(letter if letter.isprintable() else "?" for letter in file_name)   # a line break in a name would forge a line
    text = f"{name}: {sentence}."
    line = f"{datetime.now(EASTERN):%b %-d, %Y %-I:%M %p}  {title}. {text}"
    with places.log.open("a", encoding="utf-8") as log:
        log.write(line + "\n")
    print(line)
    if os.environ.get(NOTIFY):              # the title goes first, because osascript would read a name that starts with a dash as an option
        subprocess.run(["/usr/bin/osascript", "-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                        "-e", "end run", title, text], capture_output=True)


def attempt(places: Places, path: Path, step: Callable[[Places, Path], None]) -> bool:
    """Do one step with one file. When it fails, say so and go on, so one file never stops the others in silence."""
    try:
        step(places, path)
    except Exception as error:              # any error at all, because nobody watches this program run
        traceback.print_exc()               # for the job's hidden error file. The log gets no more than the kind of error, because its text can hold anything
        reason = str(error) if isinstance(error, (Refused, UploadFailed)) else f"the program met an error it does not know ({type(error).__name__})"
        tell(places, "DBPR file is waiting", path.name, f"{reason}. The next try is within the hour")
        return False
    return True


def arrived(places: Places) -> list[Path]:
    """The files in the folder that can be read now, newest first, so of two versions from one day the newer is taken in.

    A hidden file, a folder, a shortcut and an unfinished download are passed over.
    """
    there = [path for path in places.drop.iterdir() if path.is_file() and not path.is_symlink()]
    unfinished = any(path.suffix in STILL_ARRIVING for path in there)
    files = [path for path in there
             if not path.name.startswith(".") and path.suffix not in STILL_ARRIVING
             and not (unfinished and path.stat().st_size == 0)]    # Firefox holds the final name with an empty file until the download ends
    return sorted(files, key=downloaded_at, reverse=True)


def run(places: Places) -> int:
    """Upload what still waits, then take in every file in the folder. Returns 1 when something has to be tried again."""
    for folder in (places.drop, places.program, places.to_upload):
        folder.mkdir(parents=True, exist_ok=True)
    with (places.program / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0                        # another run is at work, and it looks at the folder again before it ends
        left: list[Path] = []               # files that stay in the folder for the next run
        while True:
            waiting = [path for path in sorted(places.to_upload.glob("*.csv")) if not attempt(places, path, upload)]
            todo = [path for path in arrived(places) if path not in left]
            if not todo:
                return 1 if waiting or left else 0
            left += [path for path in todo if not attempt(places, path, bring_in)]


# --- The job on the Mac ---------------------------------------------------------------

def settings_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def job_settings(places: Places, python: str, snow: str) -> dict:
    """The job as macOS reads it. The hourly check is there because macOS says that a change of a folder can be missed."""
    return {
        "Label": LABEL,
        "ProgramArguments": [python, str(places.program / PROGRAM_FILES[0]), "run", str(places.data)],
        "WatchPaths": [str(places.drop)],
        "StartInterval": CHECK_EVERY_SECONDS,
        "EnvironmentVariables": {"PATH": f"{Path(snow).parent}:/usr/bin:/bin", NOTIFY: "1"},   # a job starts with a bare PATH, and snow is not on it
        "StandardErrorPath": str(places.program / "errors.txt"),
    }


def launchctl(*words: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/launchctl", *words], capture_output=True, text=True)


def install(places: Places) -> int:
    """Copy the program out of the repo, write the job's settings and start it. Running it again replaces all of it.

    The Mac runs a copy because the repo's own files change, or are not there, with the branch that is checked out.
    """
    snow = shutil.which("snow")
    if snow is None:
        print("The snow program was not found, so nothing was installed.")
        return 1
    for folder in (places.drop, places.program, settings_file().parent):
        folder.mkdir(parents=True, exist_ok=True)
    for name in PROGRAM_FILES:
        shutil.copyfile(Path(__file__).with_name(name), places.program / name)
    settings_file().write_bytes(plistlib.dumps(job_settings(places, sys.executable, snow)))
    session = f"gui/{os.getuid()}"          # the logged-in user's own session, so no administrator rights are needed
    launchctl("bootout", f"{session}/{LABEL}")                     # fails when no job is there yet, which is fine
    done = launchctl("bootstrap", session, str(settings_file()))
    print(f"The Mac now watches {places.drop} and keeps the files in {places.stored}" if done.returncode == 0 else f"macOS did not start the job: {done.stderr.strip()}")
    return done.returncode


def uninstall(places: Places) -> int:
    """Stop the job and remove its settings file."""
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    settings_file().unlink(missing_ok=True)
    print(f"The Mac no longer watches {places.drop}. The files are still there.")
    return 0


def main(argv: list[str]) -> int:
    commands = {"run": run, "install": install, "uninstall": uninstall}
    if len(argv) not in (2, 3) or argv[1] not in commands:
        print("usage: python src/datum/dbpr_drop.py run|install|uninstall")
        return 2
    data = Path(argv[2]) if len(argv) == 3 else RAW_DIR.parent     # the copy that the Mac runs is told where the repo's data is
    places = Places(home=Path.home() / "DBPR files", data=data)
    if argv[1] != "uninstall" and settings_file().exists():
        used = plistlib.loads(settings_file().read_bytes())["ProgramArguments"][-1]
        if used != str(places.data):        # two lists of files would overwrite each other in Snowflake
            print(f"The Mac already keeps DBPR's files in {used}, so nothing was done. To change that, run uninstall first.")
            return 1
    if argv[1] != "uninstall" and not places.manifest.is_file():   # another checkout has a data folder of its own. An empty one would make every file look new
        places.home.mkdir(exist_ok=True)
        tell(places, "DBPR folder cannot work", places.manifest.name, f"it is not in {places.data}, where Datum keeps its list of files")
        return 1
    return commands[argv[1]](places)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
