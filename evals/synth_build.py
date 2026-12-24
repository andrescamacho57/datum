"""evals/synth_build.py: the answer key of the synthetic evaluation, and the files its note writers read (leg G1).

A synthetic evaluation starts from the answer. Each case begins as a company drawn at random
from the state's register, so its document number IS the right answer and nobody has to check
it. A model then writes the note a contractor might type, and evals/synth_run.py scores it.

    python -m evals.synth_build draw        # read the raw files, draw the companies, write the key and one file per note writer
    python -m evals.synth_build assemble    # join the writers' notes to the key and write the two files of cases

What `draw` reads: the raw Sunbiz files under data/raw/sunbiz (the corporate snapshot
cordata.zip, the daily corporate files, and the fictitious-name snapshot and daily files),
and one list from Postgres, the companies that have a federal tax lien or a DBPR (Department
of Business and Professional Regulation) license flag. It uses no Snowflake and calls no model.
The repo has no Python parser for these files: staging cuts them in SQL. The field positions
below are copied from those staging models, and tests/test_synth_build.py reads the models'
text and fails when a position here differs from theirs.

The draw is 1,000 active companies filed before 2026, 200 for each of five styles of note,
and a second group of 100, the PANEL, that have a trade name, a house number with a street
word, and a Florida city, and get one note in each of the five styles. Every file this module writes holds real company names and addresses that nobody has
checked (rule S1's reason: the repo is public, and a principal address may be someone's
home). .gitignore covers the places it uses by default: the files evals/synth_*.csv, the
folder it writes the writers' files to, evals/synth_writers/, and the folder it reads their
notes from, evals/synth_notes/. A folder named with --batches or --notes
is the caller's to keep out of git.
"""

import argparse                             # reads the subcommand and its options from the command line
import csv                                  # reads and writes the key, the writers' files and the cases
import hashlib                              # SHA-256, which turns the seed and a document number into a repeatable draw
import heapq                                # a heap keeps the N smallest draw keys without holding 3.8 million companies
import os                                   # reads the optional DATUM_PG_DSN environment variable
import subprocess                           # runs the `unzip` program, which can read the state's Deflate64 zip
import sys                                  # the import path, and the exit code
import zipfile                              # reads the zip's table of contents
from collections import Counter             # counts how many active companies share a name
from collections.abc import Iterable, Iterator
from dataclasses import dataclass           # writes __init__ and friends for a class of plain fields
from datetime import date                   # a company's file date and a registration's expiration date
from pathlib import Path                    # file paths that work on any operating system

REPO_ROOT = Path(__file__).resolve().parents[1]            # this file is evals/synth_build.py → go up 1 folder to the repo root
sys.path.insert(0, str(REPO_ROOT / "src"))                 # so `import datum.search` works when this is run as python -m evals.synth_build

from datum.search import name_key, street_parts, without_suffixes  # noqa: E402  (the path line above has to come first)
from datum.sunbiz_cor import QUARTERLY_ZIP, SNAPSHOT_MEMBER, daily_files  # noqa: E402
from datum.sunbiz_fic import KINDS, local_files, quarterly_files, snapshot_date  # noqa: E402

RAW_DIR = REPO_ROOT / "data" / "raw" / "sunbiz"
COMPANIES = REPO_ROOT / "evals" / "synth_companies.csv"    # the answer key: one row per case, with the company's register fields. Git ignores it
CASES = REPO_ROOT / "evals" / "synth_cases.csv"            # the 1,000 cases with their notes. Git ignores it
PANEL_CASES = REPO_ROOT / "evals" / "synth_panel.csv"      # the panel's 500 cases with their notes. Git ignores it
WRITERS_DIR = REPO_ROOT / "evals" / "synth_writers"        # one file per note writer: register fields, so git ignores the folder
NOTES_DIR = REPO_ROOT / "evals" / "synth_notes"            # where the writers' notes are read from. Git ignores the folder
SEED = 42                                   # the fixed seed: the same raw files, the same list of flagged companies and the same seed always draw the same companies
PER_STYLE = 200                             # companies drawn for each style
FLAG_QUOTA = 20                             # of those, how many must have a flag, so that 5 styles give the 100 the leg asks for
PANEL = 100                                 # companies in the panel
FILED_BEFORE = date(2026, 1, 1)             # only a company filed before this day is drawn
ACTIVE_THROUGH = date(2027, 12, 31)
# A trade name is drawn only when its registration runs to this day or later. The search leaves out a registration on the day it
# expires, and most expire on a Dec 31, so a key built from names that expire this month would score lower in January for a
# reason that has nothing to do with the search.

# (first character counted from 1, length), as substr(line, first, length) has them in pipeline/models/staging/.
COR = {"document_number": (1, 12), "entity_name": (13, 192), "status_code": (205, 1), "principal_address_1": (221, 42),
       "principal_city": (305, 28), "principal_state": (333, 2), "principal_zip": (335, 10), "file_date": (473, 8)}   # stg_sunbiz__cor.sql
FIC = {"registration_number": (1, 12), "fictitious_name": (13, 192), "status_code": (352, 1), "cancellation_date": (353, 8),
       "expiration_date": (361, 8), "owner_count": (369, 5), "more_than_ten_owners": (388, 1)}                        # stg_sunbiz__fic_filings.sql
OWNER = {"owner_name": (13, 55), "owner_name_format": (68, 1), "owner_charter_number": (160, 12)}                     # stg_sunbiz__fic_owners.sql, inside one owner block
OWNER_BLOCKS = (389, 171, 10)               # the first block's first character, a block's length, and how many blocks a line holds
EVENT = {"registration_number": (13, 12), "action_code": (245, 3)}                                                    # stg_sunbiz__fic_events.sql
COR_LENGTH = 1436                           # a complete corporate line is at least this long (the staging model's is_well_formed)
DROPPING_EVENTS = frozenset({"CAN", "ADD", "DEL", "CHO", "AME"})
# A registration with one of these events in a daily file is left out: it was cancelled, or its owners changed after the row we
# hold. int_fictitious_name_status.sql compares dates before it drops one. This drops on any such event, which only draws fewer.

STYLES = {"a": "sloppy legal name", "b": "brand plus city", "c": "address only", "d": "trade name", "e": "typos"}
GROUPS = (*STYLES, "panel")                 # every group that is drawn. Each gets its own slice of a company's draw key
DRAW_ORDER = "dcbae"                        # the style with the fewest companies to choose from picks first
KEY_COLUMNS = ("case_id", "group", "style", "writer", "document_number", "entity_name", "principal_address_1", "principal_city",
               "principal_state", "principal_zip", "trade_name", "registration_number", "same_name_count", "has_flag")
WRITER_COLUMNS = ("case_id", "style", "entity_name", "principal_address_1", "principal_city", "principal_state", "trade_name")
CASE_COLUMNS = ("case_id", "style", "input_text", "expected_document_number", "expected_entity_name", "same_name_count")
FLAGGED_SQL = "select distinct document_number from company_flags where flag_type = 'federal_tax_lien' or flag_type like 'dbpr_license%'"


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class Company:
    """A company as the corporate file has it: the fields a note writer may see, and the document number that is the answer."""

    document_number: str
    entity_name: str
    address: str                            # the first line of the principal address
    city: str
    state: str
    zip: str


def cut(line: str, layout: dict, field: str) -> str:
    """One field of a fixed-width line, without its padding."""
    first, length = layout[field]
    return line[first - 1:first - 1 + length].strip()


def as_date(text: str) -> date | None:
    """A date the state wrote as MMDDYYYY, or None when the eight characters are not a real date (blank, zeros)."""
    try:
        return date(int(text[4:8]), int(text[0:2]), int(text[2:4]))
    except ValueError:
        return None


def normalized(name: str) -> str:
    """The name two companies share when a note cannot tell them apart: simplified, with trailing legal suffixes removed (the search's own exact-name comparison)."""
    key = name_key(name)
    return without_suffixes(key) or key


def corporate_lines(raw_dir: Path = RAW_DIR) -> Iterator[bytes]:
    """Every complete line of the corporate register: the snapshot, then the daily files.

    A company that a daily file holds is taken from the newest daily file that holds it and
    skipped in the snapshot, because the daily file is the later record. The snapshot is read
    through `unzip -p`, as datum.sunbiz_cor does: 18.7 GB never sits on disk or in memory.
    """
    daily: dict[bytes, bytes] = {}
    for path in daily_files(raw_dir):                              # oldest first, so a newer file's line replaces an older one's
        for line in path.read_bytes().split(b"\n"):
            if len(line) >= COR_LENGTH:
                daily[line[:12]] = line
    archive = raw_dir / QUARTERLY_ZIP
    with zipfile.ZipFile(archive) as bundle:                       # zipfile can list the members, and cannot unpack Deflate64
        members = sorted(name for name in bundle.namelist() if SNAPSHOT_MEMBER.fullmatch(name))
    for member in members:
        # The command is a list, so no shell reads it, and the member name has already matched SNAPSHOT_MEMBER.
        with subprocess.Popen(["unzip", "-p", str(archive), member], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as unpacking:
            for line in unpacking.stdout:
                if len(line) >= COR_LENGTH and line[:12] not in daily:
                    yield line
        if unpacking.returncode != 0:                              # a member cut short would quietly draw from part of the register
            raise RuntimeError(f"{archive.name}: unzip could not read {member} whole (exit code {unpacking.returncode})")
    yield from daily.values()


def registration(line: str, active_through: date = ACTIVE_THROUGH) -> tuple[str, list[tuple[str, str]]] | None:
    """(the trade name, [(an owner's document number, that owner's name)]) for a registration that may be drawn, else None.

    It may be drawn when the state marks it active with no cancellation date, it runs to
    `active_through` or later, and EVERY owner on it is a company. One owner that is a person,
    or one the line has no room for, leaves the whole registration out, as the mart
    company_trade_names does. Only an owner written with a document number is returned.
    """
    expires = as_date(cut(line, FIC, "expiration_date"))
    if cut(line, FIC, "status_code") != "A" or as_date(cut(line, FIC, "cancellation_date")) or not expires or expires < active_through:
        return None
    first, length, slots = OWNER_BLOCKS
    blocks = [line[first - 1 + length * slot:first - 1 + length * (slot + 1)] for slot in range(slots)]
    filled = [block for block in blocks if block[OWNER["owner_name"][0] - 1:].strip()]   # a block with nothing from the name on is empty
    count = cut(line, FIC, "owner_count")
    if (not filled or any(cut(block, OWNER, "owner_name_format") != "C" for block in filled) or not count.isdigit()
            or int(count) > len(filled) or cut(line, FIC, "more_than_ten_owners") == "Y"):
        return None
    owners = [(cut(block, OWNER, "owner_charter_number").upper(), cut(block, OWNER, "owner_name")) for block in filled]
    owners = [(number, name) for number, name in owners if number]
    return (cut(line, FIC, "fictitious_name"), owners) if owners else None


def trade_names(raw_dir: Path = RAW_DIR, active_through: date = ACTIVE_THROUGH) -> dict[str, list[tuple[str, str, str]]]:
    """For each company's document number, the registrations it owns that may be drawn: (registration number, trade name, the owner's name as registered).

    The snapshot is read first and then, in date order, each daily file since, so the last row
    seen for a registration is the one that counts, as in staging. A line of the wrong
    length is a piece of a record cut by a line break, and it is skipped, as in staging.
    """
    filings, events = KINDS
    fic_dir = raw_dir / "fic"
    snapshot = snapshot_date(fic_dir)                              # None when no snapshot is on disk: then every daily file counts
    dailies = [(path, daily) for path, daily in local_files(fic_dir) if snapshot is None or daily.file_date >= snapshot]   # both kinds, oldest first. An older one is in the snapshot already. The dbt model starts on the day after the snapshot's newest registration, which can be earlier, and a change of those days is missed here
    kept: dict[str, tuple[str, list[tuple[str, str]]]] = {}
    for path in quarterly_files(filings, fic_dir) + [path for path, daily in dailies if daily.kind is filings]:
        with path.open(encoding="latin-1", newline="\n") as handle:   # latin-1 gives one character per byte, so the positions hold
            for raw in handle:
                line = raw.rstrip("\r\n")
                if len(line) != filings.line_length:
                    continue
                found = registration(line, active_through)
                if found:
                    kept[cut(line, FIC, "registration_number")] = found
                else:
                    kept.pop(cut(line, FIC, "registration_number"), None)   # a later row that is no longer drawable removes the earlier one
    for path in [path for path, daily in dailies if daily.kind is events]:
        with path.open(encoding="latin-1", newline="\n") as handle:
            for raw in handle:
                if cut(raw, EVENT, "action_code").upper() in DROPPING_EVENTS:
                    kept.pop(cut(raw, EVENT, "registration_number"), None)
    by_company: dict[str, list[tuple[str, str, str]]] = {}
    for number, (trade_name, owners) in kept.items():
        for document_number, owner_name in owners:
            by_company.setdefault(document_number, []).append((number, trade_name, owner_name))
    return by_company


def own_trade_name(company: Company, registrations: Iterable[tuple[str, str, str]], seed: int = SEED) -> tuple[str, str] | None:
    """(registration number, trade name) of ONE registration that is the company's own and differs from its legal name, else None.

    A registration names its owner by document number and by name. It is the company's own
    only when that name agrees with the company's legal name, so that a mistyped document
    number cannot make a wrong answer key. The owner's name field holds 55 characters, so for
    a name that fills it the beginning must agree. When several fit, the seed picks one.
    """
    legal = normalized(company.entity_name)
    fitting = []
    for number, trade_name, owner_name in registrations:
        agrees = normalized(owner_name) == legal or (len(owner_name) >= 54 and name_key(company.entity_name).startswith(name_key(owner_name)))
        if agrees and normalized(trade_name) != legal and name_key(trade_name):
            fitting.append((hashlib.sha256(f"{seed}:{number}".encode()).hexdigest(), number, trade_name))
    return min(fitting)[1:] if fitting else None


def groups_of(company: Company, trade_name: tuple[str, str] | None) -> set[str]:
    """The groups a company may be drawn for.

    Any company can get a sloppy note. A typo needs a name of five letters or more. Brand plus
    city needs a principal city in Florida. Address only also needs a house number and a street
    word to compare, by the search's own street_parts(). The panel needs what styles b, c and d
    need, which is how the leg defines it: a Florida city, a house number with a street word
    after it, and a trade name.
    """
    in_florida = company.state == "FL" and bool(company.city)
    house_number, street_words = street_parts(company.address)
    found = {"a"}
    if len(normalized(company.entity_name).replace(" ", "")) >= 5:
        found.add("e")
    if in_florida:
        found.add("b")
    if in_florida and house_number and street_words:
        found.add("c")
    if trade_name:
        found.add("d")
    if {"b", "c", "d"} <= found:                                   # the leg's three conditions, as styles b, c and d test them. Name length is not one: a short name gets a typo note too
        found.add("panel")
    return found


class Pool:
    """The `size` companies with the smallest draw keys offered so far: a uniform random sample of everything offered."""

    def __init__(self, size: int):
        self.size, self.heap = size, []

    def offer(self, key: int, item: tuple) -> None:
        entry = (-key, item[0].document_number, item)              # heapq keeps the SMALLEST entry on top, so the key is negated: the top is the largest key held
        if len(self.heap) < self.size:
            heapq.heappush(self.heap, entry)
        elif entry > self.heap[0]:
            heapq.heapreplace(self.heap, entry)

    def ranked(self) -> list[tuple]:
        return [item for _, _, item in sorted(self.heap, reverse=True)]   # the smallest draw key first


def draw(lines: Iterable[bytes], trade: dict[str, list[tuple[str, str, str]]], flagged: set[str], seed: int = SEED,
         per_style: int = PER_STYLE, flag_quota: int = FLAG_QUOTA, panel: int = PANEL) -> list[dict]:
    """The rows of the answer key: per_style companies for each style, then five rows for each of `panel` companies.

    HOW A COMPANY IS DRAWN. SHA-256 turns the seed and the document number into a long
    number, and each group reads its own ten digits of it as the company's draw key. A group
    takes the companies with the smallest keys among those that qualify for it. The key depends
    on the seed and the document number alone, so the draw does not depend on the files' order.
    THE FLAGGED ONES. In each style the first flag_quota places go to companies with a flag,
    and a style that cannot fill them passes what is missing on to the next style.
    same_name_count is counted over EVERY active company, drawable or not.
    """
    names: Counter[str] = Counter()
    pools = {group: (Pool(6 * per_style + panel), Pool(6 * per_style + panel)) for group in GROUPS}   # (any company, the flagged ones). Far more than a group takes
    for line in lines:
        if line[204:205] != b"A":                                  # the status code, read before anything is decoded: 9 million lines stop here
            continue
        text = line[:COR_LENGTH].decode("latin-1")                 # one character per byte, so the positions hold
        company = Company(*(cut(text, COR, field) for field in ("document_number", "entity_name", "principal_address_1",
                                                                "principal_city", "principal_state", "principal_zip")))
        names[normalized(company.entity_name)] += 1
        filed = as_date(cut(text, COR, "file_date"))
        if not filed or filed >= FILED_BEFORE or not name_key(company.entity_name):
            continue
        trade_name = own_trade_name(company, trade.get(company.document_number, ()), seed)
        digest = hashlib.sha256(f"{seed}:{company.document_number}".encode()).hexdigest()
        item = (company, trade_name, company.document_number in flagged)
        qualifies = groups_of(company, trade_name)
        for at, group in enumerate(GROUPS):
            if group in qualifies:
                key = int(digest[10 * at:10 * at + 10], 16)
                pools[group][0].offer(key, item)
                if item[2]:
                    pools[group][1].offer(key, item)

    used: set[str] = set()

    def take(pool: Pool, count: int) -> list[tuple]:
        """The first `count` companies of a pool that no group has taken yet."""
        taken = [item for item in pool.ranked() if item[0].document_number not in used][:max(count, 0)]
        used.update(item[0].document_number for item in taken)
        return taken

    chosen, owed = {}, 0
    for style in DRAW_ORDER:
        with_flag = take(pools[style][1], flag_quota + owed)
        owed += flag_quota - len(with_flag)
        chosen[style] = with_flag + take(pools[style][0], per_style - len(with_flag))
        if len(chosen[style]) < per_style:
            raise ValueError(f"only {len(chosen[style])} companies qualify for style {style} ({STYLES[style]}), and {per_style} are needed")
    if owed:
        raise ValueError(f"{owed} places kept for companies with a flag could not be filled")
    panel_companies = take(pools["panel"][0], panel)
    if len(panel_companies) < panel:
        raise ValueError(f"only {len(panel_companies)} companies qualify for the panel, and {panel} are needed")

    def row(case_id: int, group: str, style: str, writer: int, item: tuple) -> dict:
        company, trade_name, has_flag = item
        number, name = trade_name if trade_name and style == "d" else ("", "")   # a writer sees the trade name only when the note is to be written from it
        return {"case_id": case_id, "group": group, "style": style, "writer": writer, "document_number": company.document_number,
                "entity_name": company.entity_name, "principal_address_1": company.address, "principal_city": company.city,
                "principal_state": company.state, "principal_zip": company.zip, "trade_name": name, "registration_number": number,
                "same_name_count": names[normalized(company.entity_name)] - 1, "has_flag": has_flag}

    rows, writers = [], max(per_style // 20, 1)                    # 10 writers of 100 notes each for the full draw, 20 notes of every style
    for style in STYLES:
        for item in chosen[style]:
            rows.append(row(len(rows) + 1, "main", style, len(rows) % writers + 1, item))
    for at, item in enumerate(panel_companies):
        for turn, style in enumerate(STYLES):                      # writer (at + turn) % 5: five different writers for one company, so none writes two notes for it
            rows.append(row(len(rows) + 1, "panel", style, writers + (at + turn) % len(STYLES) + 1, item))
    return rows


def write_csv(path: Path, columns: tuple[str, ...], rows: Iterable[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")   # a row may hold more than this file shows
        writer.writeheader()
        writer.writerows(rows)


def write_batches(rows: list[dict], folder: Path) -> int:
    """One file per note writer, holding only what a writer may see: the style and the company's register fields. Returns how many files."""
    folder.mkdir(parents=True, exist_ok=True)
    writers = sorted({row["writer"] for row in rows})
    for writer in writers:
        mine = [{**row, "style": STYLES[row["style"]]} for row in rows if row["writer"] == writer]
        write_csv(folder / f"writer_{int(writer):02d}.csv", WRITER_COLUMNS, mine)
    return len(writers)


def read_notes(folder: Path) -> dict[str, str]:
    """Every note in a folder of the writers' files (columns case_id and note), by case id. A case with two notes is an error."""
    notes: dict[str, str] = {}
    for path in sorted(folder.glob("*.csv")):
        with path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                if row["case_id"] in notes:
                    raise ValueError(f"case {row['case_id']} has a second note in {path.name}")
                notes[row["case_id"]] = row["note"]
    return notes


def assemble(rows: list[dict], notes: dict[str, str]) -> tuple[list[dict], list[str]]:
    """(the cases, the ids of the cases whose note breaks a rule). A note is 2 to 7 words and is never the legal name copied exactly."""
    cases, refused = [], []
    for row in rows:
        note = " ".join(notes.get(str(row["case_id"]), "").split())
        if not 2 <= len(note.split()) <= 7 or name_key(note) == name_key(row["entity_name"]):
            refused.append(str(row["case_id"]))                    # the id only: an error message never holds a note (working rule W6)
        cases.append({"case_id": row["case_id"], "group": row["group"], "style": row["style"], "input_text": note,
                      "expected_document_number": row["document_number"], "expected_entity_name": row["entity_name"],
                      "same_name_count": row["same_name_count"]})
    return cases, refused


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the answer key of the synthetic evaluation, and join the writers' notes to it.")
    commands = parser.add_subparsers(dest="command", required=True)
    drawing = commands.add_parser("draw", help="read the raw Sunbiz files, draw the companies, and write the key and the writers' files")
    drawing.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="the folder of raw Sunbiz files")
    drawing.add_argument("--batches", type=Path, default=WRITERS_DIR, metavar="DIR", help="the folder to write one file per note writer into. The default is ignored by git")
    joining = commands.add_parser("assemble", help="join the writers' notes to the key and write the cases")
    joining.add_argument("--notes", type=Path, default=NOTES_DIR, metavar="DIR", help="the folder of notes files, each with the columns case_id and note. The default is ignored by git")
    joining.add_argument("--cases", type=Path, default=CASES, help="where to write the 1,000 cases")
    joining.add_argument("--panel", type=Path, default=PANEL_CASES, help="where to write the panel's 500 cases")
    for command in (drawing, joining):
        command.add_argument("--companies", type=Path, default=COMPANIES, help="the answer key")
    args = parser.parse_args(argv)

    if args.command == "draw":
        import psycopg                      # the Postgres driver, imported only when it is used
        with psycopg.connect(os.environ.get("DATUM_PG_DSN", "dbname=datum_dev")) as conn:
            flagged = {row[0] for row in conn.execute(FLAGGED_SQL)}
        trade = trade_names(args.raw_dir)
        rows = draw(corporate_lines(args.raw_dir), trade, flagged)
        write_csv(args.companies, KEY_COLUMNS, rows)
        files = write_batches(rows, args.batches)
        main_rows = [row for row in rows if row["group"] == "main"]
        print(f"{len(flagged)} companies have a flag in Postgres, and {len(trade)} own a registration that may be drawn")
        print(f"drew {len(main_rows)} cases and {len(rows) - len(main_rows)} panel cases: {sum(row['has_flag'] for row in main_rows)} of the "
              f"{len(main_rows)} have a flag, and {sum(row['same_name_count'] > 0 for row in main_rows)} share their name with another active company")
        print(f"wrote {args.companies} and {files} writers' files in {args.batches}")
        return 0

    with args.companies.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    cases, refused = assemble(rows, read_notes(args.notes))
    if refused:                             # nothing is written: a case with no usable note would be scored as a miss of the search
        print(f"NOT ASSEMBLED: {len(refused)} cases have no note, or one that is not 2 to 7 words, or the legal name copied: {', '.join(refused)}")
        return 1
    write_csv(args.cases, CASE_COLUMNS, [case for case in cases if case["group"] == "main"])
    write_csv(args.panel, CASE_COLUMNS, [case for case in cases if case["group"] == "panel"])
    print(f"wrote {sum(case['group'] == 'main' for case in cases)} cases to {args.cases} and {sum(case['group'] == 'panel' for case in cases)} to {args.panel}")
    return 0


if __name__ == "__main__":                  # true only when this file is run directly
    sys.exit(main())                        # run main and pass its result to the shell
