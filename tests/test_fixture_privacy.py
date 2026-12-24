"""test_fixture_privacy.py: no fixture row about a person may hold a value that leads back to that person.

The fixtures under tests/fixtures/ are cut from real public records, and the repository is public.
Replacing a person's name with REDACTED is not enough (decision by Andres, Nov 19, 2026): a real
instrument number, book and page, case number, parcel number, license number or complaint number
can be typed into the source's own search, which then shows the name. So a row about a person must
carry invented numbers, in ranges no real record uses. The ranges are written down in
tests/fixtures/duval/README.md and tests/fixtures/dbpr/README.md, and repeated below on purpose:
a test that read its ranges from the files it checks could only agree with them.

The check fails closed, which means that when it cannot tell, it treats the row as a person's:
- A name must be either the redaction itself or plainly a business: its last word is LLC, INC, BANK
  and so on, and it holds no joining word such as DBA or "KNOWN AS", which is how a record writes a
  person next to the company that person trades as. Any other name is reported, so a name that was
  never redacted, or was replaced with some other placeholder, cannot slip through as "not a person".
- A Duval document counts as a business's only when a parties file lists it and every one of its
  parties is plainly a business. A document with no party rows at all is treated as a person's.
- A file or a row in a shape this test does not know is reported, not skipped.

What this test does not look at: dates, recording times, amounts, cities and ZIP codes stay real on
a person's row. No single one of them finds a person, but a patient reader could combine them.
Whether they should be invented too is an open decision (see the fixture READMEs).

A problem is reported as a file, a line number and the rule that was broken. The value itself is
never printed, because this test's output lands in public CI (continuous integration) logs.

Run from the repo root:  pytest tests/test_fixture_privacy.py
"""

import csv                                  # reads DBPR's quoted, comma-separated rows
import json                                 # reads the food permit layer's answers
import re                                   # regular expressions: patterns for "looks like an invented number"
from pathlib import Path                    # file paths

import pytest                               # the test runner; parametrize runs one test body over several cases

FIXTURES = Path(__file__).parent / "fixtures"              # tests/fixtures/

MARK = "REDACTED"                                          # the word every redacted name or address contains
REDACTED_NAMES = {"REDACTED PERSON", "REDACTED, PERSON"}   # the two spellings the fixtures use for a person's name
# A name is "plainly a business" when its last word is one of these and it holds no alias word or phrase (below). Short endings that also end
# people's names (CO, PA) are left out on purpose: a wrong "business" is the costly mistake here.
BUSINESS_ENDINGS = {"LLC", "INC", "CORP", "CORPORATION", "COMPANY", "LP", "LLP", "LTD", "PLLC", "NA", "BANK", "ASSOCIATION"}
# Words that join a person's name to a business name: "<person> DBA <business> LLC" ends like a business and names a person.
ALIAS_WORDS = {"DBA", "D/B/A", "AKA", "A/K/A", "FKA", "F/K/A", "T/A"}
ALIAS_PHRASES = ("KNOWN AS", "TRADING AS", "DOING BUSINESS AS")    # the same joins, spelled out
HEADER_NAMES = {"Licensee Name", "Respondent Name"}        # column 3 of a DBPR header row
ADDRESS_COLUMNS = {"construction_license": (5, 6, 7), "contractor_disc": (3, 4, 5)}   # the three street-address cells, counted from 0
BANNED_TEXT = ("Case#", "PIN ")                            # how the Clerk writes a court case number and a parcel number

# The invented ranges. Each one starts above the largest real value in the files on disk (counted Nov 19, 2026).
INVENTED_INSTRUMENT = re.compile(r"\d{4}9\d{5}")           # Duval: the year, then a running number of 900000 or more
INVENTED_BOOKS = range(90001, 100000)                      # Duval: the largest real book on disk is 22125
INVENTED_LICENSE = re.compile(r"99\d{5}")                  # DBPR: 9900000 to 9999999
INVENTED_ALTERNATE = re.compile(r"[A-Z]+99\d{5}")          # DBPR: the occupation code, then an invented license number
INVENTED_COMPLAINT = re.compile(r"\d{4}9\d{5}")            # DBPR: the year, then a running number of 900000 or more
INVENTED_WORD = "INVENTED"                                 # every invented legal description contains this word

INVENTED_DOCUMENT = re.compile(r"T\d{11}")                 # report fixtures: no company in the state's file has a document number that starts with T
INVENTED_FILING = re.compile(r"\d{2}FLR99\d{5}")           # report fixtures: a federal lien filing with a running number of 9900000 or more
INVENTED_REGISTRATION = re.compile(r"X\d{11}")               # fictitious names: every real registration number starts with G
INVENTED_ZIP = "99999"                                     # fictitious names: the one ZIP code the invented fixture uses
A_NUMBER = re.compile(r"[A-Z0-9]*\d{5,}")                  # anything in a sentence that could be a filing, license or document number: it ends in 5 or more digits

LAYER_ANSWER = {"displayFieldName", "features", "fieldAliases", "fields", "geometryType", "spatialReference", "count", "error"}   # food permits: every part a saved answer has. Only features holds stores
PERMIT_FIELDS = {"OBJECTID", "FOOD_ENTITY_NUM", "FE_TYPE", "FOOD_ENTITY_NAME", "ADDRESS_LINE_1", "CITY", "ZIP", "COUNTY", "OWNERS_PK"}   # food permits: what docs/access/fdacs-food-permits.md allows, and so no contact
KNOWN_CHAINS = ("BARNES & NOBLE", "TRADER JOE'S")          # food permits: a small store can carry its owner's name, so a fixture holds chains only
NEVER_KEPT = "111111"                                      # tax roll: what stands in the money columns, which Datum never keeps, so a real value cannot slip in
# Tax roll: every store name and every piece of a street a fixture may hold, whole. A store can carry its owner's name, a small company's mail can go to its owner's home, and a name can follow "C/O".
CHECKED_ON_THE_ROLL = {
    "", "PINCH A PENNY", "BARNES & NOBLE SUPERSTORE #2683", "CLUB PILATES MANDARIN",
    "11112 SAN JOSE BLVD", "11112 SAN JOSE BLVD STE 1", "11112 SAN JOSE BLVD 8", "11112", "SAN JOSE", "STE 1", "8", "6",
    "C/O TAX ADVISORS GROUP", "PO BOX 671287", "1 INVENTED WAY", "99999", "INVENTED",
}
ROLL_VALUES = ("JV_F_F_E", "JV_LESE_IMP", "JV_TOTAL", "AV_TOTAL", "JV_POL_CONTRL", "AV_POL_CONTRL", "EXMPT_VAL", "TAX_VAL", "PEN_RATE")   # tax roll: tax values and the penalty

DUVAL_KIND = re.compile(r"([dpl])\d{10}id\.16")            # d = documents, p = parties, l = links
DUVAL_LOOKUP = re.compile(r"m\d{10}d\.16")                 # the document-type lookup file, which has no rows about anyone
BYTE_ORDER_MARK = "\xef\xbb\xbf"                           # three bytes some of the Clerk's files start with, as latin-1 reads them
BOOK_AND_PAGE = re.compile(r"(\d+)/\d+")                   # a links row can end "-OR <book>/<page>"


def rows_of(path: Path) -> list[tuple[int, str]]:
    """Every line of a fixture with its line number. latin-1 maps each byte to one character, so no file can fail to decode."""
    text = path.read_bytes().decode("latin-1").removeprefix(BYTE_ORDER_MARK)
    return [(number, line.rstrip("\r")) for number, line in enumerate(text.split("\n"), start=1)]


def is_plainly_a_business(name: str) -> bool:
    words = [word.upper() for word in name.replace(".", " ").replace(",", " ").split()]
    if ALIAS_WORDS.intersection(words) or any(phrase in " ".join(words) for phrase in ALIAS_PHRASES):
        return False
    return bool(words) and words[-1] in BUSINESS_ENDINGS


def is_data_line(line: str) -> bool:
    return bool(line) and not line.startswith("EOF|")       # not a blank line and not the trailer


def is_invented_book(value: str) -> bool:
    return value.isdigit() and int(value) in INVENTED_BOOKS


def business_only_instruments(duval_dir: Path) -> set[str]:
    """Instrument numbers whose every party, in a parties file, is plainly a business. Only these may keep real values."""
    parties: dict[str, list[str]] = {}
    for path in sorted(duval_dir.rglob("p*.16")):
        for _, line in rows_of(path):
            fields = line.split("|")
            if fields[0] == "DPA" and len(fields) >= 7:
                parties.setdefault(fields[2], []).append("|".join(fields[5:-1]))    # one real name holds a pipe
    return {instrument for instrument, names in parties.items() if all(is_plainly_a_business(name) for name in names)}


def duval_problems(duval_dir: Path) -> list[str]:
    problems = []
    business_only = business_only_instruments(duval_dir)
    for path in sorted(duval_dir.rglob("*.16")):
        where = path.relative_to(duval_dir.parent)
        kind = DUVAL_KIND.fullmatch(path.name)
        if kind is None:
            if not DUVAL_LOOKUP.fullmatch(path.name):
                problems.append(f"{where}: a file name this test does not know, so it cannot check the rows. Teach it the layout")
            continue
        if kind.group(1) == "p":
            for number, line in rows_of(path):
                if not is_data_line(line):
                    continue
                fields = line.split("|")
                if fields[0] != "DPA" or len(fields) < 7:
                    problems.append(f"{where} line {number}: a party row in a shape this test does not know")
                    continue
                name = "|".join(fields[5:-1])
                if name not in REDACTED_NAMES and not is_plainly_a_business(name):
                    problems.append(f"{where} line {number}: a party name that is neither the redaction nor plainly a business")
                if fields[2] not in business_only and not INVENTED_INSTRUMENT.fullmatch(fields[2]):
                    problems.append(f"{where} line {number}: a party row of a person's document has an instrument number outside the invented range")
        elif kind.group(1) == "d":
            # A legal description can hold a line break, so one record can sit on two or three lines. Glue them back together first.
            records: list[tuple[int, str]] = []
            for number, line in rows_of(path):
                if line.startswith("DDA|"):
                    records.append((number, line))
                elif is_data_line(line) and records:
                    records[-1] = (records[-1][0], records[-1][1] + line)
                elif is_data_line(line):
                    problems.append(f"{where} line {number}: a line before the first document row, in a shape this test does not know")
            for number, record in records:
                fields = record.split("|")
                if len(fields) != 15:
                    problems.append(f"{where} line {number}: a document row in a shape this test does not know")
                    continue
                if fields[2] in business_only:
                    continue
                if not INVENTED_INSTRUMENT.fullmatch(fields[2]):
                    problems.append(f"{where} line {number}: a person's document has an instrument number outside the invented range")
                for banned in BANNED_TEXT:
                    if banned in record:
                        problems.append(f"{where} line {number}: a person's document holds '{banned.strip()}'")
                legal = fields[5].strip(" \x00")
                if legal and INVENTED_WORD not in legal:
                    problems.append(f"{where} line {number}: a person's document has a legal description without the word {INVENTED_WORD}")
                if not is_invented_book(fields[7]):
                    problems.append(f"{where} line {number}: a person's document has a book outside the invented range")
        else:
            for number, line in rows_of(path):
                if not is_data_line(line):
                    continue
                fields = line.split("|")
                if len(fields) != 10:
                    problems.append(f"{where} line {number}: a link row in a shape this test does not know")
                    continue
                if fields[0] in business_only:
                    continue
                if not INVENTED_INSTRUMENT.fullmatch(fields[0]):
                    problems.append(f"{where} line {number}: a link row of a person's document has an instrument number outside the invented range")
                if not is_invented_book(fields[1]):
                    problems.append(f"{where} line {number}: a link row of a person's document has a book outside the invented range")
                old_shape = fields[6] + fields[7]           # the Clerk's older instrument numbers are the book digits followed by the page digits
                if fields[5] and not INVENTED_INSTRUMENT.fullmatch(fields[5]) and fields[5] != old_shape:
                    problems.append(f"{where} line {number}: a link row of a person's document points at an instrument number outside the invented range")
                if fields[6] and not is_invented_book(fields[6]):
                    problems.append(f"{where} line {number}: a link row of a person's document points at a book outside the invented range")
                if any(not is_invented_book(book) for book in BOOK_AND_PAGE.findall(fields[9])):
                    problems.append(f"{where} line {number}: a link row of a person's document names a book and page outside the invented range")
    return problems


def dbpr_problems(dbpr_dir: Path) -> list[str]:
    problems = []
    for path in sorted(dbpr_dir.rglob("*.csv")):
        where = path.relative_to(dbpr_dir.parent)
        with path.open(newline="", encoding="latin-1") as handle:
            for number, row in enumerate(csv.reader(handle), start=1):
                name = row[2] if len(row) > 2 else ""
                if name in HEADER_NAMES or (name not in REDACTED_NAMES and is_plainly_a_business(name) and not any(MARK in cell for cell in row)):
                    continue                                # the header, or a row about a business
                if name not in REDACTED_NAMES and not is_plainly_a_business(name):
                    problems.append(f"{where} line {number}: a name that is neither the redaction nor plainly a business")
                # The READMEs promise that a person's street address is REDACTED. Hold them to it.
                for prefix, columns in ADDRESS_COLUMNS.items():
                    if path.name.startswith(prefix) and any(len(row) > c and row[c] not in ("", MARK) for c in columns):
                        problems.append(f"{where} line {number}: a person's row has a street address that is not {MARK}")
                if path.name.startswith("construction_license"):
                    if len(row) > 12 and row[12] and not INVENTED_LICENSE.fullmatch(row[12]):
                        problems.append(f"{where} line {number}: a person's row has a license number outside the invented range")
                    if len(row) > 20 and row[20] and not INVENTED_ALTERNATE.fullmatch(row[20]):
                        problems.append(f"{where} line {number}: a person's row has an alternate license number outside the invented range")
                    # Column 4 is the business the person does business as. DBPR's search finds the person by that name too.
                    if len(row) > 3 and row[3] and INVENTED_WORD not in row[3]:
                        problems.append(f"{where} line {number}: a person's row has a business name without the word {INVENTED_WORD}")
                elif path.name.startswith("contractor_disc"):
                    if not INVENTED_LICENSE.fullmatch(row[1]):
                        problems.append(f"{where} line {number}: a person's row has a license number outside the invented range")
                    if not INVENTED_COMPLAINT.fullmatch(row[10]):
                        problems.append(f"{where} line {number}: a person's row has a complaint number outside the invented range")
                else:
                    # A layout this test has never seen: it cannot know which columns identify a person, so it refuses to guess.
                    problems.append(f"{where} line {number}: a row about a person in a file layout this test does not know. Teach it the layout")
                    break
    return problems


def report_problems(report_dir: Path) -> list[str]:
    """The fixtures of the report builder (tests/fixtures/report/): invented companies, and flag rows whose every number is invented."""
    problems = []
    if not report_dir.is_dir():
        return problems
    known = {"company_search.csv", "company_flags.csv", "source_coverage.csv", "README.md"}
    for path in sorted(p for p in report_dir.rglob("*") if p.is_file()):
        where = path.relative_to(report_dir.parent)
        if path.name not in known:
            problems.append(f"{where}: a report fixture this test does not know, so it cannot check the rows. Teach it the layout")
            continue
        if path.name in ("README.md", "source_coverage.csv"):            # a source row is about a source, and about nobody
            continue
        with path.open(newline="", encoding="latin-1") as handle:
            for number, row in enumerate(csv.DictReader(handle), start=2):   # line 1 is the header
                if not INVENTED_DOCUMENT.fullmatch(row.get("document_number") or ""):
                    problems.append(f"{where} line {number}: a document number outside the invented range")
                if path.name == "company_search.csv":
                    if INVENTED_WORD not in (row.get("entity_name") or ""):
                        problems.append(f"{where} line {number}: a company name without the word {INVENTED_WORD}")
                    if INVENTED_WORD not in (row.get("name_key") or ""):     # the simplified name is a second copy of the name
                        problems.append(f"{where} line {number}: a company's name key without the word {INVENTED_WORD}")
                    if A_NUMBER.search(row.get("source_url") or ""):         # an address that points at one record would carry its number
                        problems.append(f"{where} line {number}: a company's source address holds a number")
                    if row.get("principal_address_1") and INVENTED_WORD not in row["principal_address_1"]:
                        problems.append(f"{where} line {number}: a company's street address without the word {INVENTED_WORD}")
                    continue
                record = row.get("source_record_id") or ""
                invented = {"sunbiz_flr": INVENTED_FILING, "dbpr": INVENTED_ALTERNATE}.get(row.get("source"))
                if invented is None:
                    problems.append(f"{where} line {number}: a flag row from a source this test does not know, so it cannot check its numbers")
                elif not invented.fullmatch(record):
                    problems.append(f"{where} line {number}: a flag row has a record number outside the invented range")
                # The same number is written into the sentences the mart builds. No other number may be in them,
                # nor in the source address, which is a search page today and could one day point at a single record.
                for column in ("citation", "status_note", "caveat", "source_url"):
                    if any(found != record for found in A_NUMBER.findall(row.get(column) or "")):
                        problems.append(f"{where} line {number}: a flag row's {column} holds a number that is not its invented record number")
    return problems


def sunbiz_fic_problems(fic_dir: Path) -> list[str]:
    """The fictitious-name fixtures (tests/fixtures/sunbiz_fic/): an owner can be a person, so every value in them must be invented.

    A registrations file holds lines of 2,098 characters and an events file lines of 762, cut by
    position as the state's readme gives them (docs/access/sunbiz.md). A line of any other length
    is reported, because its fields cannot be found, and so is a file under any other name.
    """
    problems = []
    if not fic_dir.is_dir():
        return problems
    for path in sorted(p for p in fic_dir.rglob("*") if p.is_file() and p.suffix != ".md"):
        where = path.relative_to(fic_dir.parent)
        kind = re.fullmatch(r"\d{8}(fe|f)\.txt", path.name)
        if kind is None:
            problems.append(f"{where}: a file name this test does not know, so it cannot check the rows. Teach it the layout")
            continue
        for number, line in rows_of(path):
            if not line:                                                  # the empty piece after the last line break
                continue
            if len(line) != (762 if kind.group(1) == "fe" else 2098):
                problems.append(f"{where} line {number}: a line that is not the documented length, so its fields cannot be checked")
                continue
            if kind.group(1) == "fe":                                     # an event: its own number, the registration it acts on, the fictitious name
                if not INVENTED_REGISTRATION.fullmatch(line[0:12].strip()) or not INVENTED_REGISTRATION.fullmatch(line[12:24].strip()):
                    problems.append(f"{where} line {number}: an event with a number outside the invented range")
                if INVENTED_WORD not in line[24:216]:
                    problems.append(f"{where} line {number}: an event's fictitious name without the word {INVENTED_WORD}")
                if line[317:].strip():                                    # the old and new addresses and the owner's name, address and numbers
                    problems.append(f"{where} line {number}: an event that fills in an address or an owner")
                continue
            if not INVENTED_REGISTRATION.fullmatch(line[0:12].strip()):
                problems.append(f"{where} line {number}: a registration number outside the invented range")
            if INVENTED_WORD not in line[12:204]:
                problems.append(f"{where} line {number}: a fictitious name without the word {INVENTED_WORD}")
            if any(text.strip() and INVENTED_WORD not in text for text in (line[216:256], line[256:296])) or line[326:336].strip() != INVENTED_ZIP:
                problems.append(f"{where} line {number}: a registration's street address or ZIP code that is not the invented one")
            if line[373:387].strip():                                     # the registration's federal employer number
                problems.append(f"{where} line {number}: a registration that fills in a federal employer number")
            for slot in range(10):                                        # ten owner blocks of 171 characters, from position 389
                owner = line[388 + slot * 171: 388 + (slot + 1) * 171]
                if not owner.strip():                                     # an unused block
                    continue
                name, name_format, street = owner[12:67].strip(), owner[67:68], owner[68:108].strip()
                if name_format == "C":                                    # a company: an invented name, and no number or an invented one
                    if INVENTED_WORD not in name or not is_plainly_a_business(name):
                        problems.append(f"{where} line {number}: a company owner whose name is not plainly an invented business")
                elif name not in REDACTED_NAMES:                          # a person, or a block in a shape this test does not know: fail closed
                    problems.append(f"{where} line {number}: a person owner whose name is not the redaction")
                if not INVENTED_REGISTRATION.fullmatch(owner[0:12].strip()):
                    problems.append(f"{where} line {number}: an owner block that repeats a registration number outside the invented range")
                if INVENTED_WORD not in street and MARK not in street:
                    problems.append(f"{where} line {number}: an owner's street address that is neither invented nor redacted")
                if owner[138:148].strip() != INVENTED_ZIP:
                    problems.append(f"{where} line {number}: an owner's ZIP code that is not the invented one")
                if owner[150:159].strip():                                # the owner's federal employer number
                    problems.append(f"{where} line {number}: an owner that fills in a federal employer number")
                if owner[159:171].strip() and not INVENTED_DOCUMENT.fullmatch(owner[159:171].strip()):
                    problems.append(f"{where} line {number}: an owner's document number outside the invented range")
                if name_format != "C" and owner[159:171].strip():         # only a company has a document number
                    problems.append(f"{where} line {number}: a person owner with a document number")
    return problems


def sunbiz_cor_problems(cor_dir: Path) -> list[str]:
    """The corporate fixtures (tests/fixtures/sunbiz_cor/): a real line names a registered agent and officers, who are people, so every value in them must be invented.

    A line is 1,440 characters, cut by position as pipeline/models/staging/stg_sunbiz__cor.sql cuts it. Everything after the
    principal address must be blank, apart from the file date: a mailing address, the agent and the officers are written there.
    """
    problems = []
    if not cor_dir.is_dir():
        return problems
    for path in sorted(p for p in cor_dir.rglob("*") if p.is_file() and p.suffix != ".md"):
        where = path.relative_to(cor_dir.parent)
        if not re.fullmatch(r"cordata\d\.txt|\d{8}c\.txt", path.name):
            problems.append(f"{where}: a file name this test does not know, so it cannot check the rows. Teach it the layout")
            continue
        for number, line in rows_of(path):
            if not line:                                                  # the empty piece after the last line break
                continue
            if len(line) != 1440:
                problems.append(f"{where} line {number}: a line that is not the documented length, so its fields cannot be checked")
                continue
            name = line[12:204].strip()
            if not INVENTED_DOCUMENT.fullmatch(line[0:12].strip()):
                problems.append(f"{where} line {number}: a company's document number outside the invented range")
            if INVENTED_WORD not in name or not is_plainly_a_business(name):
                problems.append(f"{where} line {number}: a company whose name is not plainly an invented business")
            if INVENTED_WORD not in line[220:262] or line[262:304].strip() or line[334:344].strip() != INVENTED_ZIP:
                problems.append(f"{where} line {number}: a principal address or ZIP code that is not the invented one")
            if line[344:472].strip() or line[480:].strip(" \x00"):        # the mailing address, then, after the file date, the employer number, the agent and the officers
                problems.append(f"{where} line {number}: a company that fills in a field after the principal address")
    return problems


def fdacs_problems(fdacs_dir: Path) -> list[str]:
    """The food permit answers (tests/fixtures/fdacs/): real permits of known chains, and none of the contact fields the layer also holds."""
    problems = []
    for path in sorted(p for p in fdacs_dir.rglob("*") if p.is_file() and p.suffix != ".md"):
        where = path.relative_to(fdacs_dir.parent)
        if path.suffix != ".json":
            problems.append(f"{where}: a food permit fixture this test does not know, so it cannot check the rows. Teach it the layout")
            continue
        answer = json.loads(path.read_text(encoding="utf-8"))
        if set(answer) - LAYER_ANSWER:
            problems.append(f"{where}: an answer in a shape this test does not know, so it cannot check the rows. Teach it the layout")
        for number, permit in enumerate(answer.get("features", []), start=1):
            if set(permit["attributes"]) - PERMIT_FIELDS:
                problems.append(f"{where} permit {number}: a field the access note does not allow")
            if not str(permit["attributes"].get("FOOD_ENTITY_NAME")).upper().startswith(KNOWN_CHAINS):
                problems.append(f"{where} permit {number}: a store that is not one of the known chains")
    return problems


def tax_roll_problems(roll_dir: Path) -> list[str]:
    """The tax roll fixtures (tests/fixtures/tax_roll/): owners who are plainly businesses, store names and streets that were checked, and an invented value in every money column."""
    problems = []
    for path in sorted(p for p in roll_dir.rglob("*") if p.is_file() and p.suffix != ".md"):
        where = path.relative_to(roll_dir.parent)
        if path.name in ("nap_folder.json", "data_offerings.html"):          # lists of files, which name nobody
            continue
        text = path.read_bytes().decode("latin-1")
        if re.fullmatch(r"NAP\d{2}F\d{6}\.csv", path.name):
            for number, row in enumerate(csv.DictReader(text.splitlines()), start=2):   # line 1 is the header
                if not is_plainly_a_business(row.get("OWN_NAM") or ""):
                    problems.append(f"{where} line {number}: an owner who is not plainly a business")
                if not CHECKED_ON_THE_ROLL.issuperset((row.get("OWN_ADDR"), row.get("PHY_ADDR"))):
                    problems.append(f"{where} line {number}: a street nobody checked, which could be somebody's home")
                if any(row.get(column) != NEVER_KEPT for column in ROLL_VALUES) or row.get("EXMPT") != f"I;{NEVER_KEPT}":
                    problems.append(f"{where} line {number}: a tax value or an exemption that is not the invented one")
                if any(value for column, value in row.items() if column is None or column.startswith("FIDU_")):
                    problems.append(f"{where} line {number}: a trustee, or more fields than the header names")
        elif path.name == "dcpao_tangible.txt":
            # A row can be broken over several lines, so a new one starts where an account number does.
            for number, record in enumerate(re.split(r"^(?=\d{10}\|)", text, flags=re.MULTILINE)[1:], start=1):
                fields = [field.strip() for field in record.split("|")]
                if not is_plainly_a_business(fields[1]):
                    problems.append(f"{where} account {number}: an owner who is not plainly a business")
                # The store's name and the three mailing lines (four in a row with a separator too many), then the site's street in four pieces.
                if not CHECKED_ON_THE_ROLL.issuperset(fields[2:-15] + fields[-10:-6]):
                    problems.append(f"{where} account {number}: a store name or a street nobody checked, which could be a person's")
                if fields[-6:] != [NEVER_KEPT] * 6:
                    problems.append(f"{where} account {number}: a tax value or a parcel number that is not the invented one")
        else:
            problems.append(f"{where}: a tax roll fixture this test does not know, so it cannot check the rows. Teach it the layout")
    return problems


def find_problems(root: Path) -> list[str]:
    """Every rule broken under root, which is laid out like tests/fixtures/. An empty list means the fixtures are clean."""
    problems = []
    # The plain rule, for every source: a line that holds a redaction may not also hold a case number or a parcel number.
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix != ".md"):
        for number, line in rows_of(path):
            for banned in BANNED_TEXT:
                if MARK in line and banned in line:
                    problems.append(f"{path.relative_to(root)} line {number}: a redacted row holds '{banned.strip()}'")
    problems += duval_problems(root / "duval")
    problems += dbpr_problems(root / "dbpr")
    problems += report_problems(root / "report")
    problems += sunbiz_fic_problems(root / "sunbiz_fic")
    problems += sunbiz_cor_problems(root / "sunbiz_cor")
    problems += fdacs_problems(root / "fdacs")
    problems += tax_roll_problems(root / "tax_roll")
    return problems


def test_no_fixture_row_about_a_person_leads_back_to_that_person():
    problems = find_problems(FIXTURES)
    assert problems == [], "\n".join(problems)


# --- Proof that the check can fail --------------------------------------------------------
# Each case writes one or two tiny files that break exactly one rule, the way a fixture cut from a
# real file with only the name replaced would. The out-of-range numbers are made up too: their
# running number is 000000, which no source issues.

PERSON = "DPA|16|2024900001|1|TO|REDACTED PERSON|\r\n"                       # makes 2024900001 a person's document
LICENSE_ROW = '"06","CBC","REDACTED, PERSON","INVENTED BUILDERS INC","","REDACTED","","","TAMPA","FL","33675","39","{}","C","A","","","","","","{}",""\r\n'
DISCIPLINE_ROW = '"Certified Building Contractor","{}","REDACTED, PERSON","REDACTED","","","TAMPA","FL","33675","DADE","{}","Licensed Activity","","","","",""\r\n'

COMPANY_HEADER = "document_number,entity_name,name_key,status_code,filing_type,file_date,principal_address_1,principal_city,principal_state,principal_zip\r\n"
FLAG_HEADER = "document_number,flag_type,fact_date,status,status_note,source,source_record_id,source_url,citation,fetched_at,caveat\r\n"
FLAG_ROW = "T26000000001,some_flag,2020-01-15,open,status note.,{source},{number},https://example.org/search,Some filing {number},2026-11-18T07:10:57+00:00,A caveat.\r\n"

FIC_FIXTURE = (FIXTURES / "sunbiz_fic" / "20261104f.txt").read_bytes().decode("latin-1")    # six invented registrations
FIC_PERSON_LINE = FIC_FIXTURE.split("\n")[1] + "\n"                                          # the registration whose one owner is a person
FIC_COMPANY_LINE = FIC_FIXTURE.split("\n")[0] + "\n"                                         # the registration whose one owner is a company
FIC_EVENT_LINE = (FIXTURES / "sunbiz_fic" / "20261104fe.txt").read_bytes().decode("latin-1").split("\n")[0] + "\n"
COR_LINE = (FIXTURES / "sunbiz_cor" / "cordata0.txt").read_bytes().decode("latin-1").split("\n")[0] + "\n"      # one invented company


PERMIT = json.loads((FIXTURES / "fdacs" / "page_1.json").read_text(encoding="utf-8"))["features"][0]["attributes"]
STATE_ROLL = (FIXTURES / "tax_roll" / "NAP26F202601.csv").read_bytes().decode("latin-1")
DUVAL_ROLL = (FIXTURES / "tax_roll" / "dcpao_tangible.txt").read_bytes().decode("latin-1")


def fic_line(line: str, start: int, text: str) -> str:
    """The line with text written over it from position start (counted from 1, as the state's layout counts)."""
    return line[:start - 1] + text + line[start - 1 + len(text):]


BROKEN = [
    ("a fictitious-name owner who is a person and whose name was left in",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_PERSON_LINE, 401, "DOE, JANE Q    ")}, "person owner whose name is not the redaction"),
    ("a fictitious-name registration under a real-shaped registration number",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_PERSON_LINE, 1, "G00000000000")}, "registration number outside the invented range"),
    ("a fictitious name that was not invented",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_PERSON_LINE, 13, "DOE LAWN CARE     ")}, "fictitious name without the word"),
    ("a fictitious-name owner whose street address was left in",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_PERSON_LINE, 457, "1 SOME ST")}, "street address that is neither invented nor redacted"),
    ("a fictitious-name company owner under a real-shaped document number",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_COMPANY_LINE, 548, "L26000000001")}, "owner's document number outside the invented range"),
    ("a fictitious-name owner marked as a company whose name does not end like a business",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_COMPANY_LINE, 401, "INVENTED, JANE Q     ")}, "not plainly an invented business"),   # the word INVENTED is still there, so only the business-ending half of the check can catch it
    ("a fictitious-name owner marked as a company whose name ends like a business and was never invented",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_COMPANY_LINE, 401, "DOE ROOFING LLC      ")}, "not plainly an invented business"),   # and here only the INVENTED half can
    ("a fictitious-name owner with a federal employer number",
     {"sunbiz_fic/20261104f.txt": fic_line(FIC_COMPANY_LINE, 539, "000000000")}, "owner that fills in a federal employer number"),
    ("a fictitious-name line of the wrong length, whose fields cannot be found",
     {"sunbiz_fic/20261104f.txt": FIC_PERSON_LINE[:900] + "\n"}, "not the documented length"),
    ("a fictitious-name event that carries an owner's name",
     {"sunbiz_fic/20261104fe.txt": fic_line(FIC_EVENT_LINE, 592, "DOE, JANE Q")}, "event that fills in an address or an owner"),
    ("a fictitious-name file under a name the test has no layout for",
     {"sunbiz_fic/FICFILE.TXT": FIC_PERSON_LINE}, "file name this test does not know"),
    ("a corporate line that still names an officer",
     {"sunbiz_cor/cordata0.txt": fic_line(COR_LINE, 700, "DOE, JANE Q")}, "fills in a field after the principal address"),
    ("a corporate line under a real-shaped document number",
     {"sunbiz_cor/cordata0.txt": fic_line(COR_LINE, 1, "L26000000001")}, "document number outside the invented range"),
    ("a corporate line whose principal address was left in",
     {"sunbiz_cor/cordata0.txt": fic_line(COR_LINE, 221, "1 SOME ST      ")}, "principal address or ZIP code"),
    ("a corporate line whose company name was never invented",
     {"sunbiz_cor/cordata0.txt": fic_line(COR_LINE, 13, "DOE ROOFING LLC       ")}, "company whose name is not plainly an invented business"),
    ("a corporate line that still holds a mailing address",
     {"sunbiz_cor/cordata0.txt": fic_line(COR_LINE, 345, "1 SOME ST")}, "fills in a field after the principal address"),
    ("a corporate file under a name the test has no layout for",
     {"sunbiz_cor/cordata.txt": COR_LINE}, "file name this test does not know"),
    ("a redacted party next to an out-of-range instrument number",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|REDACTED PERSON|\r\n"}, "instrument number"),
    ("a case number on a person's document",
     {"duval/p2025010301id.16": PERSON, "duval/d2025010301id.16": "DDA|16|2024900001|SAT|SATISFACTION|Case# 16- L1 INVENTED ACRES|OR|90001|101||1|12/30/2024|1|0.00|\r\n"}, "'Case#'"),
    ("a parcel number on a person's document",
     {"duval/p2025010301id.16": PERSON, "duval/d2025010301id.16": "DDA|16|2024900001|N/C|NOTICE|PIN 000000-0000 L1 INVENTED ACRES|OR|90001|101||1|12/30/2024|1|0.00|\r\n"}, "'PIN'"),
    ("a redaction and a case number on the same line, in a source this test has no layout for",
     {"other_source/rows.txt": "REDACTED PERSON  Case# 16-0000-XX-000000\r\n"}, "'Case#'"),
    ("a document with no party rows and a legal description that was not invented",
     {"duval/rejected/d2026011501id.16": "DDA|16|2004900001|MTG|MORTGAGE|L1 B1 SOME REAL PLACE|OR|90010|101||6|11/03/2004|1|0.00|\r\n"}, "legal description"),
    ("a document with no party rows, split over two lines, with an out-of-range book on the second line",
     {"duval/rejected/d2026011501id.16": "DDA|16|2004900001|MTG|MORTGAGE|L1 INVENTED ACRES\r\n|OR|0|101||6|11/03/2004|1|0.00|\r\n"}, "book"),
    ("a document with no party rows and an out-of-range instrument number",
     {"duval/rejected/d2026011501id.16": "DDA|16|2004000000|MTG|MORTGAGE|L1 INVENTED ACRES|OR|90010|101||6|11/03/2004|1|0.00|\r\n"}, "document has an instrument number"),
    ("a party whose name was replaced with some other placeholder, next to real-shaped numbers",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|NAME REMOVED|\r\n", "duval/d2025010301id.16": "DDA|16|2024000000|N/C|NOTICE|PIN 000000-0000 L1 SOME PLACE|OR|1|1||1|12/30/2024|1|0.00|\r\n"}, "neither the redaction nor plainly a business"),
    ("the same placeholder case, which must also stop the document from counting as a business's",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|NAME REMOVED|\r\n", "duval/d2025010301id.16": "DDA|16|2024000000|N/C|NOTICE|PIN 000000-0000 L1 SOME PLACE|OR|1|1||1|12/30/2024|1|0.00|\r\n"}, "'PIN'"),
    ("a party written as a person doing business as a company, which ends like a business and is not one",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|DOE JANE DBA DOE ROOFING LLC|\r\nDPA|16|2024000000|1|FRM|BOLT BANK NA|\r\n"}, "neither the redaction nor plainly a business"),
    ("a party written as a person trading as a company",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|DOE JANE T/A DOE ROOFING LLC|\r\n"}, "neither the redaction nor plainly a business"),
    ("a party written as a person also known as a company, spelled out",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|DOE JANE ALSO KNOWN AS DOE ROOFING LLC|\r\n"}, "neither the redaction nor plainly a business"),
    ("the same doing-business-as case, which must also stop the document from counting as a business's",
     {"duval/p2025010301id.16": "DPA|16|2024000000|1|TO|DOE JANE DBA DOE ROOFING LLC|\r\nDPA|16|2024000000|1|FRM|BOLT BANK NA|\r\n",
      "duval/d2025010301id.16": "DDA|16|2024000000|SAT|SATISFACTION|Case# 16-|OR|1|1||1|12/30/2024|1|0.00|\r\n"}, "'Case#'"),
    ("a link row of a person's document with an out-of-range book of its own",
     {"duval/l2025010301id.16": "2024900001|1|101|OR|SAT|||||NONE\r\n"}, "link row of a person's document has a book"),
    ("a link from a person's document to an out-of-range earlier book",
     {"duval/l2025010301id.16": "2024900001|90001|101|OR|SAT|2018900001|1|101|OR|MTG\r\n"}, "points at a book"),
    ("a link from a person's document that names an out-of-range book and page as text",
     {"duval/l2025010301id.16": "2024900001|90001|101|OR|ASSIGN|||||-OR 1/101\r\n"}, "names a book and page"),
    ("a link row with one field too many, which the test must not skip",
     {"duval/l2025010301id.16": "2024000000|1|101|OR|SAT|||||NONE|\r\n"}, "link row in a shape this test does not know"),
    ("a Duval file under a name the test has no layout for",
     {"duval/x2025010301id.16": "2024000000|1|101\r\n"}, "file name this test does not know"),
    ("a link from a person's document to an out-of-range earlier instrument",
     {"duval/l2025010301id.16": "2024900001|90001|101|OR|SAT|2018000000|90003|101|OR|MTG\r\n"}, "points at an instrument number"),
    ("a person's license row with an out-of-range license number",
     {"dbpr/construction_license_20.csv": LICENSE_ROW.format("0000000", "CBC9900001")}, "license number"),
    ("a person's license row with an out-of-range alternate license number",
     {"dbpr/construction_license_20.csv": LICENSE_ROW.format("9900001", "CBC000000")}, "alternate license number"),
    ("a person's license row that still names the business the person trades as",
     {"dbpr/construction_license_20.csv": LICENSE_ROW.format("9900001", "CBC9900001").replace("INVENTED BUILDERS INC", "ACME BUILDERS INC")}, "business name"),
    ("a person's license row whose street address was left in",
     {"dbpr/construction_license_20.csv": LICENSE_ROW.format("9900001", "CBC9900001").replace('"","REDACTED","",""', '"","1 SOME STREET","",""')}, "street address"),
    ("a person's discipline row whose street address was left in",
     {"dbpr/contractor_disc_lic_19.csv": DISCIPLINE_ROW.format("9900011", "2025900001").replace('"REDACTED","",""', '"1 SOME STREET","",""')}, "street address"),
    ("a person's discipline row with an out-of-range complaint number",
     {"dbpr/contractor_disc_lic_19.csv": DISCIPLINE_ROW.format("9900011", "2025000000")}, "complaint number"),
    ("a person's discipline row with an out-of-range license number",
     {"dbpr/contractor_disc_lic_19.csv": DISCIPLINE_ROW.format("0000000", "2025900001")}, "license number"),
    ("a discipline row whose respondent was replaced with some other placeholder",
     {"dbpr/contractor_disc_lic_19.csv": DISCIPLINE_ROW.format("0000000", "2025000000").replace("REDACTED, PERSON", "NAME REMOVED")}, "neither the redaction nor plainly a business"),
    ("a report fixture company with a document number of a real shape",
     {"report/company_search.csv": COMPANY_HEADER + "L26000000001,INVENTED POOLS INC,INVENTED POOLS INC,A,FLAL,2020-01-15,1 INVENTED WAY,TAMPA,FL,33602\r\n"}, "document number outside the invented range"),
    ("a report fixture company cut from a real row, name and address left in",
     {"report/company_search.csv": COMPANY_HEADER + "T26000000001,ACME POOLS INC,ACME POOLS INC,A,FLAL,2020-01-15,1 SOME STREET,TAMPA,FL,33602\r\n"}, "company name without the word"),
    ("a report fixture company whose street address was left in",
     {"report/company_search.csv": COMPANY_HEADER + "T26000000001,INVENTED POOLS INC,INVENTED POOLS INC,A,FLAL,2020-01-15,1 SOME STREET,TAMPA,FL,33602\r\n"}, "street address without the word"),
    ("a report fixture lien row whose filing number was left real",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="21FLR0000000", source="sunbiz_flr")}, "record number outside the invented range"),
    ("a report fixture license row whose license number was left real",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="CGC0000000", source="dbpr")}, "record number outside the invented range"),
    ("a report fixture flag row whose number was replaced in one column and left real in the sentence next to it",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="26FLR9900001", source="sunbiz_flr").replace("filing 26FLR9900001", "filing 21FLR0000000")}, "citation holds a number"),
    ("a report fixture flag row with a second, real-shaped number in its status note",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="CGC9900004", source="dbpr").replace("status note.", "License CGC0000000: inactive.")}, "status_note holds a number"),
    ("a report fixture flag row with a real-shaped number in its caveat",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="26FLR9900001", source="sunbiz_flr").replace("A caveat.", "See filing 21FLR0000000.")}, "caveat holds a number"),
    ("a report fixture flag row whose source address points at one real-shaped record",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="CGC9900004", source="dbpr").replace("https://example.org/search", "https://example.org/license/CGC0000000")}, "source_url holds a number"),
    ("a report fixture flag row attached to a document number of a real shape",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="26FLR9900001", source="sunbiz_flr").replace("T26000000001", "L26000000001")}, "company_flags.csv line 2: a document number outside the invented range"),
    ("a report fixture company whose simplified name was left real",
     {"report/company_search.csv": COMPANY_HEADER + "T26000000001,INVENTED POOLS INC,ACME POOLS INC,A,FLAL,2020-01-15,1 INVENTED WAY,TAMPA,FL,33602\r\n"}, "name key without the word"),
    ("a report fixture company whose source address points at one real-shaped record",
     {"report/company_search.csv": COMPANY_HEADER.replace("principal_zip", "principal_zip,source_url") + "T26000000001,INVENTED POOLS INC,INVENTED POOLS INC,A,FLAL,2020-01-15,1 INVENTED WAY,TAMPA,FL,33602,https://example.org/company/L26000000001\r\n"}, "source address holds a number"),
    ("a report fixture flag row from a source the test has no rule for",
     {"report/company_flags.csv": FLAG_HEADER + FLAG_ROW.format(number="2024900001", source="duval")}, "source this test does not know"),
    ("a report fixture file the test has no layout for",
     {"report/company_possible_matches.csv": "document_number\r\nT26000000001\r\n"}, "report fixture this test does not know"),
    ("a redacted row in a DBPR file whose layout the test does not know",
     {"dbpr/some_new_extract.csv": '"REDACTED, PERSON","0000000"\r\n'}, "does not know"),
    ("a food permit saved with a contact field",
     {"fdacs/page_1.json": json.dumps({"features": [{"attributes": PERMIT | {"CONTACT_NAME": "DOE, JANE Q"}}]})}, "a field the access note does not allow"),
    ("a food permit of a store that could carry its owner's name",
     {"fdacs/page_1.json": json.dumps({"features": [{"attributes": PERMIT | {"FOOD_ENTITY_NAME": "JANE DOE'S CORNER STORE"}}]})}, "not one of the known chains"),
    ("a food permit file in a form the test has no layout for",
     {"fdacs/permits.csv": "75022,JANE DOE'S CORNER STORE\n"}, "food permit fixture this test does not know"),
    ("a food permit answer that holds its stores under another name",
     {"fdacs/page_1.json": json.dumps({"results": [{"attributes": PERMIT | {"CONTACT_NAME": "DOE, JANE Q"}}]})}, "an answer in a shape this test does not know"),
    ("a tax account of the state's roll whose owner is a person",
     {"tax_roll/NAP26F202601.csv": STATE_ROLL.replace("POOL & PATIO SOURCE INC", "DOE JANE Q")}, "an owner who is not plainly a business"),
    ("a tax account whose exemption code was left in",
     {"tax_roll/NAP26F202601.csv": STATE_ROLL.replace(f"I;{NEVER_KEPT}", "W;5000")}, "an exemption that is not the invented one"),
    ("a tax account whose tax value was left in",
     {"tax_roll/NAP26F202601.csv": STATE_ROLL.replace(f"{NEVER_KEPT},", "0,", 1)}, "a tax value or an exemption"),
    ("a tax account that names a trustee",
     {"tax_roll/NAP26F202601.csv": STATE_ROLL.replace('"FL",,', '"FL","DOE JANE Q",', 1)}, "a trustee"),
    ("a tax account of Jacksonville's roll whose owner is a person",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace("POOL & PATIO SOURCE INC", "DOE JANE Q", 1)}, "account 1: an owner who is not plainly a business"),
    ("a tax account of Jacksonville's roll whose store carries a name nobody checked",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace("PINCH A PENNY", "JANE DOE'S POOLS", 1)}, "account 1: a store name or a street nobody checked"),
    ("a tax account of Jacksonville's roll that is mailed to a person",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace("C/O TAX ADVISORS GROUP", "C/O DOE JANE Q")}, "account 3: a store name or a street nobody checked"),
    ("the same, on the second mailing line",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace("PO BOX 671287", "105 QUIET CT")}, "account 3: a store name or a street nobody checked"),
    ("the same, on the third mailing line",
     {"tax_roll/dcpao_tangible.txt": re.sub(r"\| +\|DALLAS", "|105 QUIET CT|DALLAS", DUVAL_ROLL)}, "account 3: a store name or a street nobody checked"),
    ("the same, on the line a separator too many adds",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace("INVENTED||JACKSONVILLE", "INVENTED|105 QUIET CT|JACKSONVILLE")}, "account 4: a store name or a street nobody checked"),
    ("a tax account of Jacksonville's roll whose site is a street nobody checked",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace("99999||INVENTED", "105||QUIET")}, "account 2: a store name or a street nobody checked"),
    ("a tax account of the state's roll that is mailed to a person",
     {"tax_roll/NAP26F202601.csv": STATE_ROLL.replace("C/O TAX ADVISORS GROUP", "C/O DOE JANE Q")}, "line 3: a street nobody checked"),
    ("a tax account of the state's roll whose site is a street nobody checked",
     {"tax_roll/NAP26F202601.csv": STATE_ROLL.replace("11112 SAN JOSE BLVD STE 1", "105 QUIET CT")}, "line 2: a street nobody checked"),
    ("a broken row of Jacksonville's roll whose tax value was left in",
     {"tax_roll/dcpao_tangible.txt": DUVAL_ROLL.replace(f"\r\n|{NEVER_KEPT}|", "\r\n|0.00|")}, "account 3: a tax value or a parcel number"),
    ("a tax roll file in a form the test has no layout for",
     {"tax_roll/clay.csv": "DOE JANE Q\n"}, "tax roll fixture this test does not know"),
]


@pytest.mark.parametrize("files, expected", [case[1:] for case in BROKEN], ids=[case[0] for case in BROKEN])
def test_the_check_fails_on_a_row_that_still_leads_to_a_person(tmp_path, files, expected):
    # tmp_path is an empty temporary folder pytest creates for this one test.
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(content.encode("latin-1"))
    problems = find_problems(tmp_path)
    assert any(expected in problem for problem in problems), problems


def test_a_document_between_businesses_may_keep_its_real_values(tmp_path):
    # The check must not push anyone to invent values for business records, which are what Datum is about.
    (tmp_path / "duval").mkdir()
    (tmp_path / "duval" / "p2025010301id.16").write_bytes(b"DPA|16|2024000000|1|TO|ACME LLC|\r\nDPA|16|2024000000|1|FRM|BOLT BANK NA|\r\n")
    (tmp_path / "duval" / "d2025010301id.16").write_bytes(b"DDA|16|2024000000|RELEASE|RELEASE|Case# 16-|OR|1|1||1|12/31/2024|1|0.00|\r\n")
    (tmp_path / "duval" / "l2025010301id.16").write_bytes(b"2024000000|1|1|OR|RELEASE|2014000000|1|1|OR|MTG\r\n")
    assert find_problems(tmp_path) == []


def test_a_report_fixture_with_invented_companies_and_invented_numbers_passes(tmp_path):
    (tmp_path / "report").mkdir()
    (tmp_path / "report" / "company_search.csv").write_text(COMPANY_HEADER + "T26000000001,INVENTED POOLS INC,INVENTED POOLS INC,A,FLAL,2020-01-15,1 INVENTED WAY,TAMPA,FL,33602\r\n")
    (tmp_path / "report" / "company_flags.csv").write_text(
        FLAG_HEADER + FLAG_ROW.format(number="26FLR9900001", source="sunbiz_flr") + FLAG_ROW.format(number="CGC9900004", source="dbpr"))
    assert find_problems(tmp_path) == []                                  # dates such as 2026-11-18 are not mistaken for record numbers
