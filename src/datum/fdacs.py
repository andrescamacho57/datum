"""fdacs.py: download and check the state's food store permits (leg N1).

FDACS = Florida Department of Agriculture and Consumer Services. It publishes every
permitted food store as a public map layer: the store's name, street address and map
position. Terms, counts and the fields Datum never asks for: docs/access/fdacs-food-permits.md.

Why Datum wants it: Sunbiz holds one principal address per company, which for a chain is
the head office. This is one of the two public records that hold the stores themselves.

What this module does, in order:
    1. download: ask the layer how many permits it holds, then for 2,000 at a time, two
       seconds apart, and write them to ONE csv file under data/raw/fdacs/ (gitignored).
       Every question for permits names the fields it wants, so the contact names, emails
       and phone numbers the layer also holds never leave the state's server. The file gets
       one fetch-manifest row (R23). With a file of the last seven days on disk it asks nothing.
    2. validate: refuse a file that is short, cut off or in another shape, before it is loaded.

The file is not a copy of one download, unlike the other sources: the layer answers in pages
of JSON, and this module writes their rows as they are, without changing a value.

Run from ~/datum with the project's virtual environment active:
    python src/datum/fdacs.py download     # about one minute, then validate
    python src/datum/fdacs.py validate     # check the newest file on disk (no network)

No secrets are needed: the layer is public and has no login.
"""

import csv
import json
import sys
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

try:                                        # imported as datum.fdacs (pytest puts src/ on the import path)
    from datum.http_fetch import fetch
    from datum.manifest import MANIFEST_PATH, read_manifest, record_fetch
except ModuleNotFoundError:                 # run as a script: Python puts src/datum/ on the path
    from http_fetch import fetch
    from manifest import MANIFEST_PATH, read_manifest, record_fetch

SOURCE = "fdacs"
RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "fdacs"
LAYER = "https://gis.fdacs.gov/mapping/rest/services/DFS/DFS_FOOD_SAFETY_FACILITIES_PUBLIC_VIEW/MapServer/0"   # "Food Entities - Retail"
FIELDS = ("FOOD_ENTITY_NUM", "FE_TYPE", "FOOD_ENTITY_NAME", "ADDRESS_LINE_1", "CITY", "ZIP", "COUNTY", "OWNERS_PK")   # and nothing else, ever: see the access note
HEADER = (*FIELDS, "LONGITUDE", "LATITUDE")
PAGE_ROWS = 2000                            # the most the layer returns for one question
PAUSE_SECONDS = 2
MOST_OFTEN = timedelta(days=7)              # the access note's limit: with a file younger than this on disk, nothing is asked
MIN_ROWS = 40_000                           # 45,006 on 2026-12-24; far fewer means a cut-off file


class FdacsError(Exception):
    """The layer refused, or a file is not the shape we expect. Nothing may be loaded."""


def answer_to(question: dict, part: str, ask: Callable[[str], bytes]):
    """One part of the layer's answer. The layer reports a refusal inside an HTTP 200, as an answer without that part."""
    try:
        answer = json.loads(ask(f"{LAYER}/query?{urlencode({**question, 'f': 'json'})}"))
    except ValueError as error:
        raise FdacsError(f"the layer answered with something that is not JSON to {question['where']}") from error
    if part not in answer:
        raise FdacsError(f"the layer refused: {answer.get('error')}")
    return answer[part]


def next_page(after_row: int) -> dict:
    """The question for the first 2,000 permits whose row number is above after_row.

    Paging by row number and not by "skip N rows" means a permit added in the middle of a
    download cannot push another one off a page.
    """
    return {
        "where": f"OBJECTID>{after_row}", "orderByFields": "OBJECTID", "resultRecordCount": PAGE_ROWS,
        "outFields": ",".join(("OBJECTID", *FIELDS)), "returnGeometry": "true", "outSR": 4326,   # 4326 = plain longitude and latitude
    }


def read_all_pages(ask: Callable[[str], bytes] = fetch, pause: Callable[[float], None] = time.sleep) -> list[list]:
    """Every permit, as rows in HEADER order. ask and pause are parameters so that a test can run this without a network."""
    promised = answer_to({"where": "1=1", "returnCountOnly": "true"}, "count", ask)
    rows, last_row = [], 0
    while len(rows) <= promised:                               # a layer that has one more permit on every page would keep it asking
        pause(PAUSE_SECONDS)
        permits = answer_to(next_page(last_row), "features", ask)
        if not permits:
            break
        for permit in permits:
            position = permit.get("geometry") or {}
            rows.append([permit["attributes"][field] for field in FIELDS] + [position.get("x"), position.get("y")])
        newest = max(permit["attributes"]["OBJECTID"] for permit in permits)
        if newest <= last_row:                                 # would ask the same question forever
            raise FdacsError(f"the layer repeated a page after row {last_row}")
        last_row = newest
    if len(rows) != promised:                                  # an empty page can also mean that the layer is being rebuilt
        raise FdacsError(f"the layer said it holds {promised} permits and gave {len(rows)}")
    return rows


def recent_file(raw_dir: Path, manifest_path: Path, today: date) -> Path | None:
    """The newest file on disk, when the layer was read too lately to be asked again."""
    fetched = {record.file_name for record in read_manifest(manifest_path)}   # a file without its row comes from a run that was stopped
    newest = max((path for path in raw_dir.glob("fdacs_food_permits_*.csv") if path.name in fetched), default=None)
    if newest is None:
        return None
    age = today - date.fromisoformat(newest.stem[-10:])
    if age < timedelta(0):                                     # it would count as recent for as long as it is ahead, and staging would take it for the newest
        raise FdacsError(f"{newest.name} is dated ahead of today, {today}")
    return newest if age < MOST_OFTEN else None


def download(
    raw_dir: Path = RAW_DIR, manifest_path: Path = MANIFEST_PATH,
    ask: Callable[[str], bytes] = fetch, pause: Callable[[float], None] = time.sleep, today: date | None = None,
) -> Path:
    """Write all permits to data/raw/fdacs/fdacs_food_permits_<today>.csv and add its fetch-manifest row."""
    today = today or datetime.now(timezone.utc).date()
    if recent := recent_file(raw_dir, manifest_path, today):
        print(f"      {recent.name} is less than {MOST_OFTEN.days} days old, so nothing was asked")
        return recent
    rows = read_all_pages(ask, pause)
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / f"fdacs_food_permits_{today}.csv"       # the date in the name is how staging finds the newest file
    partial = target.with_name(target.name + ".part")          # a half-written or unhealthy file never gets the real name
    with partial.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(rows)
    validate(partial)
    partial.replace(target)
    record_fetch(SOURCE, target, LAYER, manifest_path=manifest_path)
    return target


def validate(path: Path) -> int:
    """The number of permits in a healthy file. Raises FdacsError otherwise."""
    raw = path.read_bytes()
    if not raw.endswith(b"\n"):
        raise FdacsError(f"{path.name}: the last line has no line break, the file looks cut off")
    rows = list(csv.reader(raw.decode("utf-8").splitlines(keepends=True)))
    if not rows or tuple(rows[0]) != HEADER:
        raise FdacsError(f"{path.name}: the header is not the one the load expects")
    seen = set()
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(HEADER):
            raise FdacsError(f"{path.name}: line {number} has {len(row)} fields, expected {len(HEADER)}")
        if not row[0].isdigit() or row[0] in seen:
            raise FdacsError(f"{path.name}: line {number} has a permit number that is missing, not a number, or repeated")
        seen.add(row[0])
    if len(seen) < MIN_ROWS:
        raise FdacsError(f"{path.name}: {len(seen)} permits, expected at least {MIN_ROWS}")
    return len(seen)


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) == 2 else ""
    if command not in ("download", "validate"):
        print("usage: python src/datum/fdacs.py download|validate")
        return 2
    try:
        path = download() if command == "download" else max(RAW_DIR.glob("fdacs_food_permits_*.csv"), default=None)
        if path is None:
            raise FdacsError(f"no file in {RAW_DIR}")
        print(f"OK    {path.name}: {validate(path)} permits")
    except (FdacsError, OSError) as error:                     # OSError covers network and disk failures
        print(f"FAIL  {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
