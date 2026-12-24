"""tax_roll.py: download and check the business property tax roll (leg N1).

Every Florida county keeps a list of the businesses that own equipment at an address, one
account per business per site. It is the public record that puts a company's legal name next
to the street address of its store. Terms, limits, columns and counts: docs/access/tax-roll.md.

Two copies are used:
    state   the Florida Department of Revenue's files, one zip per county, all 67 counties
    duval   Jacksonville's own file, which gives the owner's full name and the store's name

What this module does, in order:
    1. duval: read the download page for the newest file's address (it changes every month),
       then fetch that one file, unless it is on disk.
    2. state: list the folder, then fetch each county's zip that is not on disk yet or that the
       state has replaced since, one every five minutes, so all 67 take six hours or more. When
       the server asks for a pause the run waits as long as it says, and twice as long after each
       further refusal. The sixth in a row ends the run, and so does a wait of over two hours.
       Starting it again carries on where it left off. A county whose file is in another shape is
       reported, and the others go on.
    3. validate: count the counties on disk, and refuse a file that is short or in another shape.

A newer file must not go unseen because its name is new. So a file the program does not know in
the state's folder stops the command. Jacksonville's page links to other kinds of files too, so
there only the links in DUVAL_LINK count. One of them without a date stops the command, unless it
is July's preliminary roll. A newer file under a wholly new kind of name goes unseen until the
newest known one is DUVAL_MAX_AGE old.

Privacy: both files hold columns Datum never keeps, among them tax values and exemption codes
that say "Blind" or "Widow". A zip is opened in memory and only the columns in KEEP (or, for
Jacksonville, the first three) are written to data/raw/tax_roll/, which git ignores. People own
equipment too: their names and mailing addresses do reach that folder, raw and staging, and go
no further (R4, R19). No message this program prints holds a value from a row.

Run from ~/datum with the project's virtual environment active:
    python src/datum/tax_roll.py duval       # a few seconds
    python src/datum/tax_roll.py state       # six hours or more the first time. Never two at once: together they would ask too often
    python src/datum/tax_roll.py validate    # check every file on disk (no network)

None asks a question. Each ends with 0 when its own work is done, and with 1 when it is not: a
county refused or not fetched, or, for validate, a file missing or in bad shape.

No secrets are needed: both sites are public and have no login.
"""

import csv
import io
import json
import re
import sys
import time
import zipfile
import zlib
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urljoin

try:                                        # imported as datum.tax_roll (pytest puts src/ on the import path)
    from datum.http_fetch import TooManyRequests, fetch
    from datum.manifest import MANIFEST_PATH, read_manifest, record_fetch, sha256_of
except ModuleNotFoundError:                 # run as a script: Python puts src/datum/ on the path
    from http_fetch import TooManyRequests, fetch
    from manifest import MANIFEST_PATH, read_manifest, record_fetch, sha256_of

SOURCE = "tax_roll"
DUVAL_SOURCE = "duval_tax_roll"
RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "tax_roll"

# --- The state's copy -----------------------------------------------------------------
ROLL = "2026F"                              # the 2026 final rolls. Next year's roll changes this one line
PORTAL = "https://floridarevenue.com"
FOLDER = f"/property/dataportal/Documents/PTO Data Portal/Tax Roll Data Files/NAP/{ROLL}"
LISTING = f"{PORTAL}/property/dataportal/_api/web/GetFolderByServerRelativeUrl('{quote(FOLDER)}')/Files?$select=Name,TimeLastModified"   # the address the state's own page lists the folder with
ZIP_NAME = re.compile(r".+ (\d{2}) Final TPP \d{4}\.zip")           # "Saint Johns 65 Final TPP 2026.zip": 65 is the county's number
VERSION = re.compile(r"\d{8}T\d{6}Z")                               # 20260928T175042Z: when the state last changed a zip
ROLL_NAME = re.compile(rf"(NAP(\d{{2}}){ROLL[-1]}{ROLL[:-1]}\d\d[A-Z]*)\.csv")   # inside the zip: NAP26F202601.csv. A second roll is 02, and NAP12F202602VAB.csv follows a county's value adjustment board
FILE_NAME = re.compile(rf"NAP(\d{{2}}){ROLL[-1]}{ROLL[:-1]}\d\d[A-Z]*_{VERSION.pattern}\.csv")   # on disk: NAP26F202601_20260928T175042Z.csv
COUNTIES = 67
KEEP = ("CO_NO", "ACCT_ID", "ASMNT_YR", "NAICS_CD", "OWN_NAM", "OWN_ADDR", "OWN_CITY", "OWN_STATE", "OWN_ZIPCD", "PHY_ADDR", "PHY_CITY", "PHY_ZIPCD")
PAUSE_SECONDS = 300                         # between two files. The server publishes no limit (docs/access/tax-roll.md)
MAX_REFUSALS = 5                            # in a row for one file. The server asks for 2 minutes, so the waits are 2, 4, 8, 16 and 32, and the sixth refusal ends the run
LONGEST_WAIT = 7200                         # seconds. A server that asks for more is better asked again another day

# --- Jacksonville's copy --------------------------------------------------------------
DUVAL_PAGE = "https://www.jacksonville.gov/departments/property-appraiser/data-offerings"
DUVAL_SITE = "https://www.jacksonville.gov/"
DUVAL_LINK = re.compile(r'href="([^"]{0,300}DCPAO-TANGIBLE-PIPE-DELIMITED[^"]{0,300})"')
DUVAL_DATE = re.compile(r"AS-OF-(\d{2})-(\d{2})-(\d{4}|\d{2})\.zip")
DUVAL_PRELIMINARY = re.compile(r"-PRELIM-\d{4}\.zip")                # July's preliminary roll, which has no date
DUVAL_RECERTIFIED = re.compile(r"-(\d{4})-RECERTIFIED-")            # a year's roll, certified again: the page has the one of 2025, dated June 9, 2026
DUVAL_MAX_AGE = timedelta(days=75)          # of the newest file. The longest gap in 2026 is 70 days, from June 1 to August 10, because of July
DUVAL_ROW = re.compile(r"\d{10}\|")         # a row starts with an account number. Any other line goes on with the row above it
DUVAL_FIELDS = 21
DUVAL_MOST_ODD = 20                         # lines that go on with a row (2 on 2026-12-01) and rows left out (6, each with a separator too many)
DUVAL_KEEP = ("ACCT_ID", "OWN_NAM", "DBA_NAM")                       # DBA = "doing business as": the name on the store

MIN_ROWS = {SOURCE: 50, DUVAL_SOURCE: 25_000}                        # the smallest county's zip has 7 KB, which is over 100 accounts; Duval had 30,546
MAX_BYTES = 500_000_000                     # of one unzipped file. The largest has about 35 million

Ask = Callable[[str], bytes]                # how one address is fetched. A test passes its own, so no test needs a network


class TaxRollError(Exception):
    """A page or a file is not what we expect. Nothing may be loaded from it."""


def only_member(zip_bytes: bytes, address: str) -> tuple[str, str]:
    """The name and text of the one file inside a zip."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].file_size > MAX_BYTES or members[0].compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise TaxRollError(f"expected one file of up to {MAX_BYTES} bytes in the zip, packed the usual way, found {[(member.file_size, member.compress_type) for member in members]}: {address}")
            raw = archive.read(members[0])
    except (zipfile.BadZipFile, zlib.error, RuntimeError) as error:   # RuntimeError: the zip asks for a password
        raise TaxRollError(f"the zip cannot be read, {error}: {address}") from error
    try:
        return members[0].filename, raw.decode("utf-8-sig")
    except UnicodeDecodeError:                                 # an older encoding, in which every byte is a letter
        return members[0].filename, raw.decode("latin-1")


def recorded(source: str, manifest_path: Path) -> set[str]:
    """The files of a source that have their manifest row. One on disk that is not in here comes from a run that was stopped."""
    return {record.file_name for record in read_manifest(manifest_path) if record.source == source}


def save(path: Path, header: tuple[str, ...], rows: list) -> None:
    """Write a file, check it, and only then give it its name. A refused one leaves nothing behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")              # so that a run that is stopped here leaves no file that looks finished
    with partial.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    try:
        validate(partial)
        if path.exists() and sha256_of(path) != sha256_of(partial):   # the upload skips a name it has seen, so the new rows would never reach Snowflake
            raise TaxRollError(f"{path.name} has changed on the site and kept its name")
    except TaxRollError:
        partial.unlink()                                       # with its columns out of place it could hold a value Datum never keeps
        raise
    partial.replace(path)


def fetch_patiently(address: str, ask: Ask, pause: Callable[[float], None]) -> bytes:
    """One answer. When the server asks for a pause, wait as long as it says, twice as long each further time, and ask again."""
    for refusals in range(MAX_REFUSALS + 1):
        try:
            return ask(address)
        except TooManyRequests as busy:
            wait = (busy.retry_after_seconds or PAUSE_SECONDS) * 2 ** refusals
            if refusals == MAX_REFUSALS or wait > LONGEST_WAIT:
                raise
            print(f"      the server asked for a pause: waiting {wait} seconds", flush=True)
            pause(wait)
    raise AssertionError("unreachable: the loop returns or raises")


def state_zips(ask: Ask) -> dict[str, tuple[str, str]]:
    """{county number: (zip name, version)} for all 67 counties, as the state's folder lists them."""
    try:
        folder = [(entry["Name"], re.sub("[-:]", "", entry["TimeLastModified"])) for entry in json.loads(ask(LISTING))["value"]]
    except (ValueError, KeyError, TypeError) as error:         # a page that says "back soon", for one
        raise TaxRollError(f"the answer is not a list of files: {LISTING}") from error
    listed, unknown = [], []
    for name, version in folder:
        match = ZIP_NAME.fullmatch(name)
        if match and VERSION.fullmatch(version):               # the version becomes part of a file name, so nothing else may stand in it
            listed.append((match.group(1), (name, version)))
        else:
            unknown.append(name)
    zips = dict(sorted(listed))
    if unknown or not len(zips) == len(listed) == COUNTIES:    # a county is missing, or a second file could be its newer roll and nothing says which one counts
        raise TaxRollError(f"the folder lists {len(listed)} files for {len(zips)} counties, expected one for each of {COUNTIES}, and files with a name it does not know: {unknown}: {LISTING}")
    return zips


def keep_state_file(zip_bytes: bytes, address: str, county: str, version: str, raw_dir: Path) -> Path:
    """Write the KEEP columns of one county's file. Its name is the state's own name for it and the zip's version, so a replaced zip never takes an old name."""
    name, text = only_member(zip_bytes, address)
    match = ROLL_NAME.fullmatch(name)
    if not match or match.group(2) != county:
        raise TaxRollError(f"the zip of county {county} holds {name!r}: {address}")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)   # strict: a stray quote mark raises, where it would swallow the next rows
    try:
        header, *rows = [row for row in reader if row] or [[]]
    except csv.Error as error:
        raise TaxRollError(f"{name}: line {reader.line_num} cannot be read: {error}") from error
    missing = [column for column in KEEP if column not in header]
    if missing:                                                # the state renamed or dropped a column
        raise TaxRollError(f"{name} has no column {', '.join(missing)}")
    for number, row in enumerate(rows, start=2):
        if len(row) != len(header):                            # its fields stand under the wrong names, so an exemption could be kept as an address
            raise TaxRollError(f"{name}: row {number} has {len(row)} fields, expected {len(header)}")
    places = [header.index(column) for column in KEEP]
    target = raw_dir / f"{match.group(1)}_{version}.csv"
    save(target, KEEP, [[row[place] for place in places] for row in rows])
    return target


def download_state(raw_dir: Path = RAW_DIR, manifest_path: Path = MANIFEST_PATH, ask: Ask = fetch, pause: Callable[[float], None] = time.sleep) -> list[str]:
    """Fetch every county whose newest file is not here yet. Each file gets its own fetch-manifest row (R23). Returns the counties whose file was refused."""
    refused = []
    for county, (zip_name, version) in state_zips(lambda address: fetch_patiently(address, ask, pause)).items():
        if any(path.name in recorded(SOURCE, manifest_path) for path in raw_dir.glob(f"NAP{county}*_{version}.csv")):
            continue
        pause(PAUSE_SECONDS)                                   # also before the first one: the listing was a request too
        address = PORTAL + quote(f"{FOLDER}/{zip_name}")
        zip_bytes = fetch_patiently(address, ask, pause)
        try:
            path = keep_state_file(zip_bytes, address, county, version, raw_dir)
        except TaxRollError as error:
            print(f"FAIL  county {county}: {error}", flush=True)
            refused.append(county)
            continue
        record_fetch(SOURCE, path, address, manifest_path=manifest_path)
        print(f"OK    {path.name}: {validate(path)} accounts ({zip_name})", flush=True)
    return refused


def newest_duval_file(page: str, today: date) -> tuple[date, str]:
    """The date and address of the newest file the download page links to."""
    files = {}
    for link in DUVAL_LINK.findall(page):
        if DUVAL_PRELIMINARY.search(link):
            continue
        try:
            month, day, year = DUVAL_DATE.search(link).groups()
            dated = date(int(year) if len(year) == 4 else 2000 + int(year), int(month), int(day))
        except (AttributeError, ValueError) as error:          # no date in the name, or month 13. It can be the newest file, and passing it over would keep an old one in use
            raise TaxRollError(f"no date can be read in the name of a file on {DUVAL_PAGE}: {link}") from error
        recertified = DUVAL_RECERTIFIED.search(link)
        if recertified and int(recertified[1]) < dated.year:   # an earlier year's roll holds older accounts, however new its date is
            continue
        files[dated] = urljoin(DUVAL_PAGE, link)
    if not files:
        raise TaxRollError(f"no link to a dated tangible property file on {DUVAL_PAGE}")
    as_of, address = max(files.items())
    if not address.startswith(DUVAL_SITE) or as_of > today:    # whatever the page links to would be kept as the city's own list, and a date ahead would win for good
        raise TaxRollError(f"the newest file, dated {as_of}, is on another site or dated ahead: {address}")
    if today - as_of > DUVAL_MAX_AGE:                          # the newer ones can have another kind of name, which DUVAL_LINK does not find
        raise TaxRollError(f"the newest file on {DUVAL_PAGE} is of {as_of}, more than {DUVAL_MAX_AGE.days} days ago")
    return as_of, address


def duval_rows(text: str) -> tuple[list[list[str]], int]:
    """Every row of Jacksonville's file, and how many were left out because they hold another number of fields.

    A field can hold a line break, so a row can go on in the lines after it. A row with a
    separator too many has it inside one of its fields, and nothing in the row says which one,
    so its names are not trusted.
    """
    lines: list[str] = []
    joined = 0
    for line in text.splitlines():
        if DUVAL_ROW.match(line):
            lines.append(line)
        elif lines:
            joined += 1
            if joined > DUVAL_MOST_ODD:                        # with another kind of account number, whole rows would be joined to the one above them
                raise TaxRollError(f"more than {DUVAL_MOST_ODD} lines do not start with an account number")
            lines[-1] += f" {line}"
        else:                                                  # no more than that: the line itself would name an owner
            raise TaxRollError("the first line does not start with an account number")
    rows = [fields for line in lines if len(fields := line.split("|")) == DUVAL_FIELDS]
    left_out = len(lines) - len(rows)
    if left_out > DUVAL_MOST_ODD:
        raise TaxRollError(f"{left_out} of {len(lines)} rows do not hold {DUVAL_FIELDS} fields")
    return rows, left_out


def download_duval(raw_dir: Path = RAW_DIR, manifest_path: Path = MANIFEST_PATH, ask: Ask = fetch, today: date | None = None) -> Path:
    """Write account number, owner and store name of Jacksonville's newest file to dcpao_tangible_<date>.csv."""
    as_of, address = newest_duval_file(ask(DUVAL_PAGE).decode("utf-8"), today or date.today())
    target = raw_dir / f"dcpao_tangible_{as_of:%Y-%m-%d}.csv"
    if target.exists() and target.name in recorded(DUVAL_SOURCE, manifest_path):
        print(f"OK    {target.name} is on disk, and the page links to no later date")
        return target
    rows, left_out = duval_rows(only_member(ask(address), address)[1])
    kept = dict.fromkeys(tuple(field.strip() for field in fields[:len(DUVAL_KEEP)]) for fields in rows)   # an account with several sites repeats, and it is one account
    save(target, DUVAL_KEEP, list(kept))
    record_fetch(DUVAL_SOURCE, target, address, manifest_path=manifest_path)
    print(f"OK    {target.name}: {validate(target)} accounts, {left_out} rows left out")
    return target


def validate(path: Path) -> int:
    """The number of accounts in a healthy file. Raises TaxRollError otherwise."""
    is_state = path.name.startswith("NAP")
    header = KEEP if is_state else DUVAL_KEEP
    min_rows = MIN_ROWS[SOURCE if is_state else DUVAL_SOURCE]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    if not rows or tuple(rows[0]) != header:
        raise TaxRollError(f"{path.name}: the header is not the one the load expects")
    account = header.index("ACCT_ID")
    seen = set()
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(header):
            raise TaxRollError(f"{path.name}: line {number} has {len(row)} fields, expected {len(header)}")
        if not row[account] or (is_state and row[0] != path.name[3:5]):
            raise TaxRollError(f"{path.name}: line {number} has no account number, or another county's number")
        if is_state and row[account] in seen:
            raise TaxRollError(f"{path.name}: line {number} repeats an account number")
        seen.add(row[account])
    if len(seen) < min_rows:
        raise TaxRollError(f"{path.name}: {len(seen)} accounts, expected at least {min_rows}")
    if not is_state:                                           # Jacksonville's file has no header, so only its values can show that its columns moved and that a tax value stands under a name
        stores = [row for row in rows[1:] if row[2]]           # two of three accounts name no store
        for column, named in ((1, rows[1:]), (2, stores)):
            if sum(any(map(str.isalpha, row[column])) for row in named) < 0.9 * len(named):
                raise TaxRollError(f"{path.name}: too few values of {header[column]} hold a letter, so the columns may have moved")
    return len(seen)


def check_disk(raw_dir: Path = RAW_DIR) -> bool:
    """Check every file on disk. True when all are healthy, all 67 counties of this roll are here, and so is a file of Jacksonville's."""
    healthy = set()
    paths = sorted(raw_dir.glob("*.csv"))
    for path in paths:
        try:
            print(f"OK    {path.name}: {validate(path)} accounts")
            healthy.add(path.name)
        except TaxRollError as error:
            print(f"FAIL  {error}")
    counties = {match.group(1) for name in healthy if (match := FILE_NAME.fullmatch(name))}
    duval = sum(name.startswith("dcpao_tangible_") for name in healthy)
    print(f"{len(counties)} of {COUNTIES} counties of the {ROLL} roll and {duval} of Jacksonville's own files are here and healthy")
    return len(healthy) == len(paths) and len(counties) == COUNTIES and duval > 0


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) == 2 else ""
    if command not in ("duval", "state", "validate"):
        print("usage: python src/datum/tax_roll.py duval|state|validate")
        return 2
    try:
        if command == "duval":
            download_duval()                                   # raises when the file is refused
            done = True
        elif command == "state":
            done = not download_state()                        # an empty list: no county was refused
        else:
            done = check_disk()
    except (TaxRollError, OSError) as error:                   # OSError covers network and disk failures, TooManyRequests among them
        print(f"FAIL  {error}")
        done = False
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
