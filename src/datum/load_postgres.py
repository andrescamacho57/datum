"""load_postgres.py: copy the exported marts into the Postgres database the web app reads (Phase C, leg C2).

Where this sits (decision d18: lookups read Postgres, builds run in Snowflake):

    Snowflake marts ── snowflake/23_export_marts.sql, 28_export_report_trade_names.sql, 29_export_licenses.sql and 31_export_places.sql ──▶ data/export/*.csv.gz ── this module ──▶ Postgres

(Until leg F3 the second script was 26_export_trade_names.sql, and until leg J1 it was
27_export_trade_name_places.sql. Their files have nine and twelve columns for company_trade_names,
and the header check below now expects thirteen, so they are refused.)

What it does, in order:
    1. inspect   read export_counts (how many rows Snowflake says it exported for each table)
                 and check line one of every file against the columns this module expects.
                 Nothing is loaded from a file whose header is wrong.
    2. load      create each table again under a temporary name (company_search_new ...) and
                 copy the files into it. The tables the app is reading are not touched.
    3. verify    count the rows of each new table. Every count must equal Snowflake's. One
                 mismatch stops the run here, before anything the app reads has changed.
    4. narrow    build company_search_names, the narrow search table, from the company rows
                 just loaded: the document number and the simplified name of every company and
                 nothing else, written in name order. Then check that it holds exactly the
                 companies company_search holds. One difference stops the run here.
    5. addresses build company_search_addresses, the narrow address table (Phase D, leg D1), from
                 the same company rows: the document number, the house number at the start of
                 the principal address, and the words of the street after it, with office units
                 such as STE 200 left out (leg D4, rule S15). Then check that
                 it holds exactly the document numbers company_search holds. One difference
                 stops the run here.
    6. trade names  build company_search_trade_names, the narrow table of trade names (leg F2),
                 from the rows of company_trade_names just loaded: the document number, the
                 registration number, the simplified trade name and the expiration date of
                 every ACTIVE registration that has an expiration date. Then check that it
                 holds exactly those registrations, and that every trade name belongs to a
                 company company_search holds. One difference stops the run here.
       licenses  check that every row of company_licenses (leg K1), and every row of
       and sites company_places that names a company (leg N2), belongs to a company
                 company_search holds. Both tables are loaded in step 2 like the others and have
                 no narrow table. One row without its company stops the run here.
       lookup    build company_name_places (every name of an active company beside the place it
                 stands in), company_name_words and company_zip_middles from the same new tables,
                 and check all three against the tables they are made from (name_lookup.py).
    7. index     build the indexes on the new tables, including the trigram indexes the search uses.
    8. swap      in ONE transaction: drop each old table and give the new one its name. A
                 transaction is all-or-nothing, so the app sees the old tables until the
                 moment it sees all the new ones. A load that fails halfway never leaves the
                 app reading half a table.

Why there is a narrow table (leg C2, the third approach to the search speed): the search's
first step has to open every row the trigram index points at, to check it. In company_search
a row is about 240 bytes, the table is 3 GB, and those rows are scattered through it. In the
narrow table a row is about 70 bytes and rows with names that start alike sit next to each
other, so the same check reads far fewer pages. The search then fetches the full row of the
200 companies it keeps from company_search, by document number.

Why there is an address table (leg D1): a contractor often knows a job by its address and
not by the client's legal name. The search by address looks a house number up in an index,
and then compares the street's words. Cutting 13 million addresses into a number and words
on every search would be far too slow, so the loader cuts them once.

Why there is a table of trade names (leg F2): a shop is often run by a company whose
registered name does not hold the name on the shop's sign. company_trade_names is the mart
of leg F1: the names a company is registered with the state to trade under, each on a
CONFIRMED link to that company, with no owner's name in it. The name search looks a typed
name up among the active ones, through the narrow table of step 6.

Why a trade name carries a place (leg F3): a brand's shops are run by many companies, each
registered to trade under the brand's name, and a search for the brand alone cannot tell them
apart. Since leg F3 company_trade_names also holds three values of each registration: the
county it names, and the city and the five-digit zip code of the mailing address it gave. No
street line and no owner's name is among them (rule P1 of docs/prompts/trade_name_places.md).

Why there is a second way to run (leg F3): steps 2 to 8 write a second copy of EVERY table
before the swap, which needs about as much free disk as the whole database takes. When only
the trade names have changed, `--only-trade-names` loads company_trade_names and its narrow
table (load_trade_names_only below), and then builds the lookup tables again, because the
trade names are in them. The other tables are not read from a file, written or dropped, and
the app goes on reading them throughout.

Hidden records never get here (working rule W9): the export keeps only rows whose is_shown
is true, and the two flag tables below also carry CHECK (is_shown), so Postgres itself
refuses a hidden row.

The local database needs no password, so nothing about the connection is a secret. The
default is the database datum_dev on this machine. To point at another database, set the
environment variable DATUM_PG_DSN (a DSN, "data source name", is the text that says which
database to connect to, for example "dbname=datum_dev").

Since leg K1 the export has a sixth table, company_licenses: the DBPR contractor licenses
that name a company and are current and active in DBPR's file (Snowflake script 29). A full
load reads it with the rest, and `--only-licenses` loads it alone (load_licenses_only below),
which is also how the table is made the first time.

Since leg N2 it has a seventh, company_places: the sites of businesses that the state's food
store permits and the counties' business property tax roll list (Snowflake script 31). A full
load reads it with the rest, and `--only-places` loads it alone, which is also how the table
is made the first time.

Run from ~/datum with the project's virtual environment active, after scripts 23, 28, 29 and 31 and their downloads:
    python src/datum/load_postgres.py                       # every table
    python src/datum/load_postgres.py --only-trade-names    # company_trade_names and its narrow table alone, after script 28
    python src/datum/load_postgres.py --only-licenses       # company_licenses alone, after script 29
    python src/datum/load_postgres.py --only-places         # company_places alone, after script 31
    python src/datum/load_postgres.py --only-name-lookup    # the lookup tables of name_lookup.py alone, from the tables the app reads now. It needs no file
A load of the trade names or the sites alone builds the lookup tables again at its end,
because their names are in them too.
"""

import argparse                             # reads --only-trade-names from the command line
import csv                                  # reads a CSV header line and the small counts file
import gzip                                 # the exported files are gzip-compressed
import os                                   # reads the optional DATUM_PG_DSN environment variable
import sys                                  # the exit code
import time                                 # times the index build
from dataclasses import dataclass           # writes __init__ and friends for a class of plain fields
from pathlib import Path                    # file paths that work on any operating system

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so `import datum.name_lookup` works when this file is run as a script

from datum import name_lookup               # noqa: E402  (the path line above has to come first)

# --- Settings -------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]            # this file is src/datum/load_postgres.py → go up 2 folders to the repo root
EXPORT_DIR = REPO_ROOT / "data" / "export"                 # where `snow stage copy` put the files; data/ is gitignored
DEFAULT_DSN = "dbname=datum_dev"                           # the local database: no host, no user, no password
COUNTS_TABLE = "export_counts"                             # the small file of row counts that travels with the export
NEW = "_new"                                               # the temporary ending a table carries until the swap
BLOCK_BYTES = 1024 * 1024                                  # send 1 MB of a file to Postgres at a time
INDEX_MEMORY = "1GB"                                       # memory Postgres may use while building an index, for this session only
SORT_MEMORY = "256MB"                                      # memory this session may use to sort the names and to compare the two tables


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class Table:
    """One exported table: its columns, in file order, and what Postgres should enforce on it."""

    name: str                               # the table's name, the same in Snowflake's mart and in Postgres
    columns: tuple[tuple[str, str], ...]    # (column name, Postgres type and constraint), in the order the export writes them
    primary_key: str | None = None          # the column that is unique per row, when there is one
    indexes: tuple[tuple[str, str], ...] = ()   # (index name ending, what comes after ON <table>) for each extra index
    check: str | None = None                # a condition every row must meet, enforced by Postgres


FLAG_COLUMNS = (                            # the columns company_flags and company_possible_matches share
    ("document_number", "text not null"),
    ("flag_type", "text not null"),
    ("fact_date", "date"),
    ("status", "text not null"),
    ("status_note", "text"),
    ("source", "text not null"),
    ("source_record_id", "text not null"),
    ("source_url", "text not null"),        # CLAUDE.md rule 3: no fact without a source address ...
    ("citation", "text not null"),
    ("source_file", "text"),
    ("fetched_at", "timestamptz not null"),   # ... and none without a fetch time. timestamptz = a moment in time, stored in UTC
    ("caveat", "text not null"),
    ("is_shown", "boolean not null"),
    ("fetched_at_is_approximate", "boolean not null"),
)

TABLES = (
    Table(
        name="company_search",
        columns=(
            ("document_number", "text not null"),
            ("entity_name", "text not null"),
            ("name_key", "text not null"),
            ("status_code", "text"),
            ("filing_type", "text"),
            ("file_date", "date"),
            ("principal_address_1", "text"),
            ("principal_address_2", "text"),   # the report alone reads it (report_builder.py)
            ("principal_city", "text"),
            ("principal_state", "text"),
            ("principal_zip", "text"),
            ("published_on", "date not null"),
            ("source_url", "text not null"),
            ("fetched_at", "timestamptz not null"),
            ("fetched_at_is_approximate", "boolean not null"),
        ),
        primary_key="document_number",
        indexes=(("name_key_trgm", "using gin (name_key gin_trgm_ops)"),),
        # A GIN trigram index: for every three-letter piece of every name, the list of rows that
        # contain it. The search asks "which names share many pieces with this one?" and Postgres
        # answers from the index, not by reading 13 million names.
    ),
    Table(
        name="company_flags",
        columns=FLAG_COLUMNS,
        indexes=(("document_number", "(document_number)"),),   # a report asks for one company's flags
        check="is_shown",                   # rule W9: Postgres refuses a hidden flag, whatever the export sends
    ),
    Table(
        name="company_possible_matches",
        columns=FLAG_COLUMNS + (("link_reason", "text not null"),),
        indexes=(("document_number", "(document_number)"),),
        check="is_shown",                   # rule W9 again: every possible match is hidden today, so this table is empty
    ),
    Table(
        name="source_coverage",
        columns=(
            ("source", "text not null"),
            ("label", "text not null"),
            ("is_shown", "boolean not null"),   # TRUE = "checked" on a report. A source row is not a record, so FALSE rows belong here
            ("data_through", "date not null"),
            ("data_through_note", "text not null"),
            ("source_url", "text not null"),
            ("fetched_at", "timestamptz not null"),
            ("fetched_at_is_approximate", "boolean not null"),
            ("list_order", "integer not null"),
        ),
        primary_key="source",
    ),
    Table(
        name="company_trade_names",
        columns=(
            ("document_number", "text not null"),       # the company that is registered to trade under the name
            ("trade_name", "text not null"),            # the fictitious name, as registered. A business name: no owner's name is in this table
            ("registration_number", "text not null"),   # the registration's own number, which a reader types into the state's search
            ("status", "text not null"),                # active, cancelled or expired
            ("filed_date", "date"),
            ("expiration_date", "date"),
            ("source_url", "text not null"),            # CLAUDE.md rule 3 again: the state's search page ...
            ("fetched_at", "timestamptz not null"),     # ... and when the registration's file was fetched
            ("fetched_at_is_approximate", "boolean not null"),
            ("registration_county", "text"),            # leg F3: the county the registration names, as the state's file writes it. MULTIPLE is one of its values
            ("mailing_city", "text"),                   # leg F3: the city of the mailing address the registration gave. Empty (NULL) when that address is not in Florida
            ("mailing_zip", "text"),                    # leg F3: the first five digits of that address's zip code, or NULL. Compared with a typed ZIP code (question Q105)
            ("linked_by_document_number", "boolean not null"),   # leg J1: the registration names the company by its document number. A report shows only these
            # These three may be NULL, and a NULL is how a missing value arrives: the export writes it as nothing at all, and
            # COPY reads an unquoted empty field as NULL. No street line and no owner's name is among them (rule P1).
        ),
        primary_key="document_number, registration_number",   # one row per company per registration, the mart's grain
        check="status in ('active', 'cancelled', 'expired') and (mailing_zip is null or mailing_zip ~ '^[0-9]{5}$')",
        # Two conditions in the one CHECK a table has here. A status nobody defined is refused, whatever the export sends.
        # And a zip code is five digits or it is NULL (leg F3, rule P2): ~ is Postgres's "matches this pattern", ^ and $ are
        # the start and the end of the value, and [0-9]{5} is exactly five digits. An empty text is not NULL, so it is refused too.
    ),
    Table(
        name="company_licenses",                        # leg K1: the DBPR contractor licenses that name a company and are current and active in DBPR's file
        columns=(
            ("document_number", "text not null"),       # the company the license names
            ("license_number", "text not null"),        # the number as printed on the license, which a reader types into DBPR's search
            ("occupation_code", "text not null"),       # DBPR's code for the kind of license
            ("license_type", "text"),                   # the kind in DBPR's words. NULL for a code the repo has no words of DBPR's for
            ("license_status", "text not null"),        # 'current, active', the one status the mart holds
            ("expiration_date", "date"),
            ("source", "text not null"),
            ("source_url", "text not null"),            # CLAUDE.md rule 3: DBPR's own search page ...
            ("citation", "text not null"),
            ("source_file", "text"),
            ("fetched_at", "timestamptz not null"),     # ... and when the license file was fetched
            ("fetched_at_is_approximate", "boolean not null"),
            # No name is among them: a license is held by a person, and neither that person's name nor the business name
            # on the license leaves Snowflake (rulings R4 and R11). The mart's own test fixes this list of twelve.
        ),
        primary_key="document_number, license_number",  # one row per company per license, the mart's grain. Its index also serves "the licenses of this company"
        check="license_status = 'current, active' and source = 'dbpr'",
        # A license on probation or suspended must never reach a page (ruling R12), and the mart's WHERE leaves those out.
        # This is the second lock on that door. The mart writes the status words only for a record that is current and
        # active in DBPR's file, so a record that got past its WHERE arrives here with an empty status, and NOT NULL
        # refuses it. The CHECK refuses any other words, which only a file made by hand could hold.
    ),
    Table(
        name="company_places",                          # leg N2: the sites of businesses that the food store permits and the business property tax roll list
        columns=(
            ("place_id", "text not null"),
            ("source", "text not null"),
            ("source_record_id", "text not null"),
            ("place_name", "text not null"),            # the name of a business. Ruling R33 keeps every other name out of the mart
            ("name_key", "text not null"),              # the words of that name a typed name is compared with
            ("street", "text not null"),                # without its unit
            ("unit", "text"),
            ("house_number", "text"),
            ("city", "text"),
            ("zip5", "text"),
            ("zip_from", "text"),                       # 'record', or which other official record gave the ZIP code (ruling R35)
            ("near_zip5", "text"),                      # without a ZIP code: that of the nearest house number on the street. It measures a distance and is never shown (ruling R36)
            ("county", "text"),
            ("latitude", "double precision"),
            ("longitude", "double precision"),
            ("position_from", "text"),                  # 'record' or 'same_address': whose position this is (ruling R35)
            ("document_number", "text"),                # the company, on a CONFIRMED link only. NULL when the record's company is not settled
            ("link_status", "text not null"),
            ("source_url", "text not null"),            # CLAUDE.md rule 3: the page of the record, or of the roll (ruling R34) ...
            ("citation", "text not null"),
            ("source_file", "text not null"),
            ("fetched_at", "timestamptz not null"),     # ... and when the file was fetched
            ("fetched_at_is_approximate", "boolean not null"),
            ("industry_code", "text"),                  # the county's code for the kind of business, which descriptions.py puts into words. NULL for a permit
            ("matched_on", "text"),                     # which rule tied the record to its company, such as 'brand_tax_office' (ruling R41). NULL without a company. No page reads it yet
        ),
        primary_key="place_id",
        indexes=(
            ("document_number", "(document_number)"),   # the sites of one company
            ("house_number", "(house_number)"),         # the businesses at a typed address
            ("zip5", "(zip5)"),                         # the middle of a ZIP code and of a city, worked out from the positions of their permits
            ("city", "(city)"),
            ("name_words", "using gin (string_to_array(name_key, ' '))"),   # the sites whose name holds every typed word. The search asks with this same expression
        ),
        check="(link_status = 'CONFIRMED') = (document_number is not null) and source in ('fdacs', 'tax_roll') and (zip5 is null or zip5 ~ '^[0-9]{5}$') and (zip5 is null) = (zip_from is null) and (near_zip5 is null or zip5 is null and near_zip5 ~ '^[0-9]{5}$')",
        # The first condition is rule 3 once more: a company stands here exactly when the link is CONFIRMED, so an AMBIGUOUS
        # record can never carry one of its candidates onto a page.
    ),
)


NAMES = Table(
    name="company_search_names",
    columns=(
        ("document_number", "text not null"),
        ("name_key", "text not null"),
    ),
    indexes=(("name_key_trgm", "using gin (name_key gin_trgm_ops)"),),   # the trigram index the search's first step reads
)
# The narrow search table. It is NOT in TABLES, because no file is exported for it: step 4
# builds it inside Postgres from the company rows just loaded, so it cannot hold a company the
# export did not send.
# It has no source_url and no fetched_at, and that is on purpose. CLAUDE.md rule 3 is about
# facts, and this table states no fact to anybody. It is a lookup aid, like an index: the
# search reads it only to learn WHICH document numbers to fetch, and every company it then
# shows is read from company_search, with its source address and fetch time.
# It has no primary key either. Nothing looks a row up here by document number, and a second
# 600 MB index would only make the database bigger. NAMES_CHECK_SQL does the job a key would do.

NAMES_FILL_SQL = (
    f"insert into {NAMES.name}{NEW} (document_number, name_key) "
    f"select document_number, name_key from company_search{NEW} "
    'order by name_key collate "C", document_number'
)
# order by: the rows are WRITTEN in name order, so companies whose names start alike share a
# page on disk. Postgres keeps rows in the order they arrive and never reorders them later.
# collate "C" sorts by plain byte value, which is faster than language rules and gives the
# same order on every machine.

NAMES_CHECK_SQL = (
    "select"
    f" (select count(*) from {NAMES.name}{NEW}),"
    f" (select count(*) from company_search{NEW}),"
    f" (select count(*) from {NAMES.name}{NEW} n where not exists"
    f" (select 1 from company_search{NEW} c where c.document_number = n.document_number and c.name_key = n.name_key)),"
    f" (select count(*) from company_search{NEW} c where not exists"
    f" (select 1 from {NAMES.name}{NEW} n where n.document_number = c.document_number and n.name_key = c.name_key))"
)
# Four numbers: the rows in the narrow table, the rows in company_search, the narrow rows with
# no company of that document number and name, and the companies with no narrow row. The two
# tables hold the same document numbers exactly when the first two are equal and the last two
# are 0. The row counts matter because company_search has one row per document number (its
# primary key), so equal counts with nothing unmatched means the narrow table has no number
# twice. tests/test_load_postgres.py runs this very text against small tables that differ in
# each of those ways.


ADDRESSES = Table(
    name="company_search_addresses",
    columns=(
        ("document_number", "text not null"),
        ("house_number", "text"),               # empty (NULL) when the principal address does not begin with a number, or when there is none
        ("street_words", "text not null"),      # the words after the house number, office units left out (rule S15), in capitals, one space between them. Empty when there are none
    ),
    indexes=(("house_number", "(house_number)"),),   # the search by address starts from the house number, which must match exactly
)
# The narrow address table. Like NAMES it is NOT in TABLES, because no file is exported for
# it: step 5 builds it inside Postgres from the company rows just loaded. It has one row per
# company, also for a company whose address has no house number, so that the same-companies
# check below can be exact.
# It has no source_url and no fetched_at, for the same reason NAMES has none: it states no
# fact to anybody. The search reads it only to learn WHICH document numbers to fetch, and
# every company it then shows or counts is read from company_search, with its source address
# and fetch time. Only the principal address is cut. It is the only address company_search holds.

ADDRESSES_FILL_SQL = (
    f"insert into {ADDRESSES.name}{NEW} (document_number, house_number, street_words) "
    "select document_number, house_number, street_words from ("
    "select document_number, "
    "case when words[1] ~ '^[0-9]' and words[1] !~ '^[0-9]+(ST|ND|RD|TH)$' then words[1] end as house_number, "
    "case when words[1] ~ '^[0-9]' and words[1] !~ '^[0-9]+(ST|ND|RD|TH)$' "
    "then ltrim(regexp_replace(' ' || array_to_string(words[2:], ' '), "
    "' (?:STE|SUITE|BLDG|FL|FLOOR|RM|ROOM)(?: (?!(?:STE|SUITE|BLDG|FL|FLOOR|RM|ROOM|APT|UNIT|LOT)(?: |$))[A-Z0-9]+)?(?= |$)', '', 'g')) "
    "else '' end as street_words "
    "from (select document_number, "
    "string_to_array(trim(regexp_replace(upper(coalesce(principal_address_1, '')), '[^A-Z0-9]+', ' ', 'g')), ' ') as words "
    f"from company_search{NEW}) as simplified) as cut "
    'order by house_number collate "C" nulls last, street_words collate "C", document_number'
)
# The innermost select simplifies an address the way search.name_key simplifies a name: capitals,
# and every run of characters that are not A to Z or 0 to 9 becomes one space. So
# "8586 Palm Pkwy., Ste. 2" becomes the words 8586, PALM, PKWY, STE and 2. The select around it
# keeps the first word as the house number when it begins with a digit ("8586", and also
# "123A"), and the words after it as the street. A first word that is a numbered street, such
# as 4TH in "4TH ST SOUTH", is not a house number: that is the second test, and it is the
# pattern search.ORDINAL. An address that begins with a letter, such
# as "PO BOX 12" or "ONE MAIN ST", has no house number here and cannot be found by address.
# OFFICE UNITS ARE LEFT OUT HERE (Phase D rule S15, leg D4). regexp_replace removes, from the
# street's words, every office unit word (STE, SUITE, BLDG, FL, FLOOR, RM, ROOM) together with
# the one word after it, which is its number or letter. So "PALM PKWY STE 200" is stored as
# PALM PKWY, and one typed address finds the companies of the building's suites. A unit whose number
# is written with a hyphen keeps the second part ("STE 400-B" leaves B), and a unit word glued to its
# number ("STE200") is not a unit word, so those suites are still compared (question Q61). APT,
# UNIT and LOT are NOT removed, and a unit word is never taken as another unit word's number:
# "OCEAN DR BLDG 2 APT 305" is stored as OCEAN DR APT 305. The pattern is
# search.OFFICE_UNIT_PATTERN, typed out here because this module does not import the search,
# and a test fails when the two texts differ. A space is put in front of the street first,
# because the pattern looks for a space before each unit word, and ltrim takes away the space
# that is left at the front. 'g' means every match, not only the first.
# Why here and not in the search: the unit has to go together with the word AFTER it, and the
# search's query can only ask whether a word is in a list, not which word stood next to which.
# No other word is removed: the search itself decides which words to ignore (street types and
# directions), so that list lives in one place, search.py.
# order by: the rows are WRITTEN in house-number order, then street, so the companies at one
# address share a page on disk, as the names do in the narrow name table.

ADDRESSES_CHECK_SQL = (
    "select"
    f" (select count(*) from {ADDRESSES.name}{NEW}),"
    f" (select count(*) from company_search{NEW}),"
    f" (select count(*) from {ADDRESSES.name}{NEW} a where not exists"
    f" (select 1 from company_search{NEW} c where c.document_number = a.document_number)),"
    f" (select count(*) from company_search{NEW} c where not exists"
    f" (select 1 from {ADDRESSES.name}{NEW} a where a.document_number = c.document_number))"
)
# The same four numbers as NAMES_CHECK_SQL, for the address table: its rows, the rows of
# company_search, the address rows with no company of that document number, and the companies
# with no address row. The two tables hold the same document numbers exactly when the first
# two are equal and the last two are 0.


TRADE_NAMES = Table(
    name="company_search_trade_names",
    columns=(
        ("document_number", "text not null"),
        ("registration_number", "text not null"),
        ("name_key", "text not null"),          # the trade name simplified the way search.name_key simplifies a name
        ("expiration_date", "date not null"),   # after this day the search looks up when the row was fetched, and keeps or leaves the name by that (decision d51)
    ),
    indexes=(("name_key_trgm", "using gin (name_key gin_trgm_ops)"),),   # the trigram index the search's trade-name step reads
)
# The narrow table of trade names (leg F2). Like NAMES and ADDRESSES it is NOT in TABLES,
# because no file is exported for it: step 6 builds it inside Postgres from the rows of
# company_trade_names just loaded, so it cannot hold a trade name the export did not send.
# It has no source_url and no fetched_at, for the same reason the other two have none: it
# states no fact to anybody. The search reads it only to learn WHICH registrations to fetch,
# and every trade name it then shows is read from company_trade_names, with its source
# address and fetch time.
# ONLY ACTIVE registrations are in it, and only those with an expiration date. A cancelled
# trade name is not a name the company trades under today, and a registration with no
# readable expiration date cannot be shown to be in force. Both stay in company_trade_names,
# where nothing searches them.

TRADE_NAMES_FILL_SQL = (
    f"insert into {TRADE_NAMES.name}{NEW} (document_number, registration_number, name_key, expiration_date) "
    "select document_number, registration_number, name_key, expiration_date from ("
    "select document_number, registration_number, "
    "trim(regexp_replace(upper(trade_name), '[^A-Z0-9]+', ' ', 'g')) as name_key, expiration_date "
    f"from company_trade_names{NEW} "
    "where status = 'active' and expiration_date is not null) as simplified "
    'order by name_key collate "C", document_number, registration_number'
)
# The inner select simplifies a trade name the way search.name_key simplifies a name: capitals,
# and every run of characters that are not A to Z or 0 to 9 becomes one space. 'g' means every
# run, not only the first. So "Acme's Pizza & Subs" is stored as ACME S PIZZA SUBS, the same
# text the search makes of a typed name.
# order by: the rows are WRITTEN in the order of that simplified name, so trade names that
# start alike share a page on disk, as the names do in the narrow name table. The name is
# worked out in an inner select so that the sort can name it: Postgres does not sort by a
# column's position when a collation is asked for (the first real run of this statement,
# written "order by 3 collate", stopped on exactly that, before anything was swapped in).

def trade_names_check_sql(companies: str) -> str:
    """The five-number check of the narrow table of trade names, with `companies` as the table of companies it reads.

    `companies` is always one of this module's own two texts, never a caller's: the copy of
    company_search being loaded, for a full load, or the live table, for a load of the trade
    names alone.
    """
    return (
        "select"
        f" (select count(*) from {TRADE_NAMES.name}{NEW}),"
        f" (select count(*) from company_trade_names{NEW} where status = 'active' and expiration_date is not null),"
        f" (select count(*) from {TRADE_NAMES.name}{NEW} n where not exists"
        f" (select 1 from company_trade_names{NEW} t where t.document_number = n.document_number"
        " and t.registration_number = n.registration_number and t.status = 'active' and t.expiration_date = n.expiration_date)),"
        f" (select count(*) from company_trade_names{NEW} t where t.status = 'active' and t.expiration_date is not null and not exists"
        f" (select 1 from {TRADE_NAMES.name}{NEW} n where n.document_number = t.document_number"
        " and n.registration_number = t.registration_number)),"
        f" (select count(*) from company_trade_names{NEW} t where not exists"
        f" (select 1 from {companies} c where c.document_number = t.document_number))"
    )


TRADE_NAMES_CHECK_SQL = trade_names_check_sql(f"company_search{NEW}")
# Five numbers: the rows in the narrow table, the active registrations with an expiration date
# in company_trade_names, the narrow rows that are not one of those (a cancelled name, or a
# changed expiration date), the active registrations with no narrow row, and the trade names
# of ANY status whose company company_search does not hold. The narrow table is right exactly
# when the first two are equal and the next two are 0. The last must be 0 too: a trade name
# that belongs to a company the app cannot show would lead a search to nothing.
# company_trade_names has one row per company per registration (its primary key), so equal
# counts with nothing unmatched means the narrow table has no registration twice.

TRADE_NAMES_ONLY_CHECK_SQL = trade_names_check_sql("company_search")
# The same five numbers for a load of the trade names alone (leg F3). No copy of company_search
# is being loaded then, so the last number is counted against the LIVE table: the companies the
# app can show today. It is the one place where that load reads a table it does not replace.


def licenses_check_sql(companies: str) -> str:
    """The statement that counts the loaded licenses whose company is not in `companies`. One number, which must be 0.

    A license of a company the app does not hold could never be shown, and it would mean the
    licenses and the companies come from two different builds of the marts. `companies` is
    the temporary company_search of a full load, or the live one when the licenses are
    loaded alone.
    """
    return (f"select count(*) from company_licenses{NEW} l where not exists "
            f"(select 1 from {companies} c where c.document_number = l.document_number)")


LICENSES_CHECK_SQL = licenses_check_sql(f"company_search{NEW}")    # a full load: against the companies just loaded
LICENSES_ONLY_CHECK_SQL = licenses_check_sql("company_search")     # the licenses alone: against the companies the app reads now


def places_check_sql(companies: str) -> str:
    """The same for the sites (leg N2): how many name a company that is not in `companies`. A site without a company is fine."""
    return (f"select count(*) from company_places{NEW} p where p.document_number is not null and not exists "
            f"(select 1 from {companies} c where c.document_number = p.document_number)")


PLACES_CHECK_SQL = places_check_sql(f"company_search{NEW}")
PLACES_ONLY_CHECK_SQL = places_check_sql("company_search")


NAME_PLACES = Table(name=name_lookup.NAME_PLACES, columns=name_lookup.NAME_PLACES_COLUMNS, indexes=name_lookup.NAME_PLACES_INDEXES, check="source in ('r', 't', 'm', 'c', 'p')")
NAME_WORDS = Table(name=name_lookup.NAME_WORDS, columns=name_lookup.NAME_WORDS_COLUMNS, primary_key="kind, key")
ZIP_MIDDLES = Table(name=name_lookup.ZIP_MIDDLES, columns=name_lookup.ZIP_MIDDLES_COLUMNS, primary_key="zip5")
LOOKUP_TABLES = (NAME_PLACES, NAME_WORDS, ZIP_MIDDLES)
# The tables of the search's last step (name_ranking.py). name_lookup.py says what they hold and why.


class ExportError(ValueError):
    """The export on disk is not what this module expects. Nothing has been swapped in when it is raised."""


def export_files(table: str, export_dir: Path = EXPORT_DIR) -> list[Path]:
    """The exported files of one table, in name order. A table that exported no rows has no files."""
    folder = export_dir / table
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.name.endswith(".csv.gz"))


def read_expected_counts(export_dir: Path = EXPORT_DIR, needed: tuple[str, ...] | None = None) -> dict[str, int]:
    """How many rows Snowflake exported for each table, from the export_counts file.

    `needed` is the tables whose count must be there: every exported table for a full load
    (the default), and the one table of a load that reads one. Until leg K1 a load of the
    trade names alone also asked for every table's count. Scripts 28 and 29 each write the
    counts file again, with five rows and with six, so after script 28 alone the file has no
    count for company_licenses, and a load that reads only the trade names has no use for one.
    """
    files = export_files(COUNTS_TABLE, export_dir)
    if len(files) != 1:                                            # none = the download is missing; two = two exports mixed together
        raise ExportError(f"expected exactly one {COUNTS_TABLE} file under {export_dir}, found {len(files)}")
    with gzip.open(files[0], "rt", encoding="utf-8", newline="") as handle:   # rt = read as text
        counts = {row["TABLE_NAME"]: int(row["ROW_COUNT"]) for row in csv.DictReader(handle)}
    missing = [name for name in (needed or tuple(table.name for table in TABLES)) if name not in counts]
    if missing:                                                    # a table with no count can't be verified, so it can't be loaded
        raise ExportError(f"{files[0].name} has no count for: {', '.join(missing)}")
    return counts


def check_header(path: Path, table: Table) -> None:
    """Refuse a file whose first line is not exactly this table's columns, in order."""
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle), [])                      # the first line, split into its cells
    expected = [name for name, _ in table.columns]
    if [cell.lower() for cell in header] != expected:              # Snowflake writes column names in capitals
        raise ExportError(f"{path.name}: the header is {header}, expected {expected}")


def create_statement(table: Table) -> str:
    """CREATE TABLE for the temporary copy of a table, with its primary key and its CHECK."""
    lines = [f"{name} {definition}" for name, definition in table.columns]
    if table.primary_key:
        lines.append(f"constraint {table.name}{NEW}_pkey primary key ({table.primary_key})")
    if table.check:
        lines.append(f"constraint {table.name}{NEW}_check check ({table.check})")
    return f"create table {table.name}{NEW} (\n    " + ",\n    ".join(lines) + "\n)"


def index_statements(table: Table) -> list[str]:
    """CREATE INDEX for each extra index of a table, on its temporary copy."""
    return [f"create index {table.name}{NEW}_{ending} on {table.name}{NEW} {definition}" for ending, definition in table.indexes]


def swap_statements(table: Table) -> list[str]:
    """The statements that put a loaded copy in place of the live table. They run inside one transaction."""
    statements = [
        f"drop table if exists {table.name}",                      # the old table goes, and its indexes and constraints with it
        f"alter table {table.name}{NEW} rename to {table.name}",   # the new one takes its name
    ]
    if table.primary_key:
        statements.append(f"alter table {table.name} rename constraint {table.name}{NEW}_pkey to {table.name}_pkey")
    if table.check:
        statements.append(f"alter table {table.name} rename constraint {table.name}{NEW}_check to {table.name}_check")
    for ending, _ in table.indexes:
        statements.append(f"alter index {table.name}{NEW}_{ending} rename to {table.name}_{ending}")
    return statements


def copy_file(conn, path: Path, table: Table) -> None:
    """Send one exported file into the temporary copy of its table."""
    columns = ", ".join(name for name, _ in table.columns)
    statement = f"copy {table.name}{NEW} ({columns}) from stdin with (format csv, header true)"
    # format csv: quoted fields, a quote inside a field written twice, an empty unquoted field = NULL.
    # That is exactly how script 23 writes the files. header true: skip line one.
    with gzip.open(path, "rb") as handle, conn.cursor() as cursor, cursor.copy(statement) as copy:
        for block in iter(lambda: handle.read(BLOCK_BYTES), b""):  # until read() returns nothing
            copy.write(block)


LOOKUP_EXTENSION_SQL = "create extension if not exists btree_gin"


def build_name_lookup(conn, read_from: str) -> dict:
    """Fill the temporary copies of the three lookup tables and check them. `read_from` is the ending of the tables they are built from: NEW in a full load, "" for the live ones.

    btree_gin is an extension that comes with Postgres. It lets one index hold a ZIP code
    beside the trigrams of a name, so that "names like this one in this ZIP code" is one lookup.
    """
    conn.execute(LOOKUP_EXTENSION_SQL)
    for table in LOOKUP_TABLES:
        conn.execute(f"drop table if exists {table.name}{NEW}")
        conn.execute(create_statement(table))
    conn.execute(name_lookup.name_places_fill(NEW, read_from))
    conn.execute(name_lookup.name_words_fill(NEW))
    conn.execute(name_lookup.zip_middles_fill(NEW, read_from))
    counts = conn.execute(name_lookup.lookup_check(NEW, read_from)).fetchone()
    return dict(zip(name_lookup.KINDS, zip(counts[::2], counts[1::2])))


def lookup_error(lookup: dict) -> str:
    """What is wrong with the lookup tables just built, or "" when they hold as much of every kind as their sources say."""
    wrong = [f"{held:,} {name_lookup.KINDS[kind]} where the source has {expected:,}" for kind, (held, expected) in lookup.items() if held != expected]
    return f"the lookup tables are not right, nothing was swapped in: {'; '.join(wrong)}" if wrong else ""


def load(conn, export_dir: Path = EXPORT_DIR) -> dict:
    """Load every table from the export and swap them in. Returns the counts and timings.

    conn is an open psycopg connection in autocommit mode. Autocommit means each statement
    is saved as soon as it finishes, which is right for steps 2 to 6: they only touch the
    temporary tables. Step 7 opens an explicit transaction for the swap.
    """
    expected = read_expected_counts(export_dir)                    # step 1: inspect before loading
    files = {table.name: export_files(table.name, export_dir) for table in TABLES}
    for table in TABLES:
        if expected[table.name] > 0 and not files[table.name]:     # Snowflake exported rows and no file arrived
            raise ExportError(f"{table.name}: Snowflake exported {expected[table.name]} rows and no file is on disk")
        for path in files[table.name]:
            check_header(path, table)

    loaded = {}
    conn.execute("set time zone 'UTC'")                            # times are shown in UTC for this session; the files already say Z
    conn.execute(f"set maintenance_work_mem = '{INDEX_MEMORY}'")   # this session only: a faster index build
    conn.execute(f"set work_mem = '{SORT_MEMORY}'")                # this session only: room to sort 13 million rows in steps 4 and 5
    conn.execute(LOOKUP_EXTENSION_SQL)                             # first, so that a database that refuses it is known before anything is copied
    for table in TABLES:                                           # step 2: load into temporary tables
        conn.execute(f"drop table if exists {table.name}{NEW}")    # left over from a run that stopped early
        conn.execute(create_statement(table))
        for path in files[table.name]:
            copy_file(conn, path, table)
        loaded[table.name] = conn.execute(f"select count(*) from {table.name}{NEW}").fetchone()[0]

    wrong = {name: (loaded[name], expected[name]) for name in loaded if loaded[name] != expected[name]}
    if wrong:                                                      # step 3: verify, and stop before the swap
        for table in TABLES:
            conn.execute(f"drop table if exists {table.name}{NEW}")    # leave nothing half-loaded behind
        details = "; ".join(f"{name}: loaded {got}, Snowflake exported {want}" for name, (got, want) in wrong.items())
        raise ExportError(f"row counts differ, nothing was swapped in. {details}")

    conn.execute(f"drop table if exists {NAMES.name}{NEW}")        # step 4: the narrow search table, built from the rows just loaded
    conn.execute(create_statement(NAMES))
    conn.execute(NAMES_FILL_SQL)
    names_rows, company_rows, only_in_names, only_in_companies = conn.execute(NAMES_CHECK_SQL).fetchone()
    if names_rows != company_rows or only_in_names or only_in_companies:   # the search would miss a company, or find one the app cannot show
        for table in TABLES + (NAMES,):
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(
            f"{NAMES.name} and company_search do not hold the same companies, nothing was swapped in. "
            f"{NAMES.name} has {names_rows} rows and company_search has {company_rows}; "
            f"{only_in_names} are only in {NAMES.name} and {only_in_companies} are only in company_search"
        )

    conn.execute(f"drop table if exists {ADDRESSES.name}{NEW}")    # step 5: the narrow address table, built from the same rows
    conn.execute(create_statement(ADDRESSES))
    conn.execute(ADDRESSES_FILL_SQL)
    address_rows, company_rows_again, only_in_addresses, without_an_address_row = conn.execute(ADDRESSES_CHECK_SQL).fetchone()
    if address_rows != company_rows_again or only_in_addresses or without_an_address_row:   # the search by address would miss a company, or find one the app cannot show
        for table in TABLES + (NAMES, ADDRESSES):
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(
            f"{ADDRESSES.name} and company_search do not hold the same companies, nothing was swapped in. "
            f"{ADDRESSES.name} has {address_rows} rows and company_search has {company_rows_again}; "
            f"{only_in_addresses} are only in {ADDRESSES.name} and {without_an_address_row} are only in company_search"
        )

    conn.execute(f"drop table if exists {TRADE_NAMES.name}{NEW}")  # step 6: the narrow table of trade names, built from the trade names just loaded
    conn.execute(create_statement(TRADE_NAMES))
    conn.execute(TRADE_NAMES_FILL_SQL)
    trade_rows, active_rows, not_active, without_a_narrow_row, without_a_company = conn.execute(TRADE_NAMES_CHECK_SQL).fetchone()
    if trade_rows != active_rows or not_active or without_a_narrow_row or without_a_company:   # the search would find a name it may not show, miss one, or lead to no company
        for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES):
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(
            f"{TRADE_NAMES.name} does not hold exactly the active trade names of company_trade_names, "
            "or a trade name belongs to no company, nothing was swapped in. "
            f"{TRADE_NAMES.name} has {trade_rows} rows and company_trade_names has {active_rows} active ones with an expiration date; "
            f"{not_active} are only in {TRADE_NAMES.name} and {without_a_narrow_row} are only in company_trade_names; "
            f"{without_a_company} trade names belong to a company that company_search does not hold"
        )

    licenses_without_a_company = conn.execute(LICENSES_CHECK_SQL).fetchone()[0]   # leg K1: every license hangs on a company just loaded
    if licenses_without_a_company:
        for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES):
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(
            f"{licenses_without_a_company} rows of company_licenses belong to a company that company_search does not hold, "
            "nothing was swapped in"
        )

    places_without_a_company = conn.execute(PLACES_CHECK_SQL).fetchone()[0]   # leg N2: the same for every site that names a company
    if places_without_a_company:
        for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES):
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(
            f"{places_without_a_company} rows of company_places belong to a company that company_search does not hold, "
            "nothing was swapped in"
        )

    lookup = build_name_lookup(conn, NEW)                          # the lookup tables of the search's last step, built from the rows just loaded
    if problem := lookup_error(lookup):
        for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES) + LOOKUP_TABLES:
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(problem)

    index_seconds = {}
    for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES) + LOOKUP_TABLES:   # step 7: indexes, on the temporary tables
        for statement in index_statements(table):
            started = time.perf_counter()                          # a clock for measuring durations
            conn.execute(statement)
            index_seconds[statement.split()[2].replace(NEW, "")] = time.perf_counter() - started   # word 3 of the statement is the index name
        conn.execute(f"analyze {table.name}{NEW}")                 # refresh the statistics the query planner uses

    with conn.transaction():                                       # step 8: the swap, all or nothing, the narrow tables included
        for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES) + LOOKUP_TABLES:
            for statement in swap_statements(table):
                conn.execute(statement)
    names = {"rows": names_rows, "company_rows": company_rows, "only_in_names": only_in_names, "only_in_companies": only_in_companies}
    addresses = {"rows": address_rows, "company_rows": company_rows_again, "only_in_addresses": only_in_addresses, "only_in_companies": without_an_address_row}
    trade_names = {"rows": trade_rows, "active_rows": active_rows, "only_in_narrow": not_active,
                   "only_in_trade_names": without_a_narrow_row, "without_a_company": without_a_company}
    return {"expected": expected, "loaded": loaded, "index_seconds": index_seconds, "names": names, "addresses": addresses, "trade_names": trade_names, "lookup": lookup}


def load_trade_names_only(conn, export_dir: Path = EXPORT_DIR) -> dict:
    """Load company_trade_names and its narrow table from the export and swap those two in. No other table is touched (leg F3).

    It is load() cut down to one exported table, with the same order and the same refusals:
    inspect the files, load under a temporary name, compare the row count with Snowflake's,
    build the narrow table, check it, build its index, and swap both tables in ONE
    transaction. The check's fifth number reads the live company_search, because no copy of
    it is being loaded (TRADE_NAMES_ONLY_CHECK_SQL). The app is never without the two tables:
    it reads the old pair until the transaction ends and the new pair after it.

    conn is an open psycopg connection in autocommit mode, as for load().
    """
    table = next(table for table in TABLES if table.name == "company_trade_names")   # the one exported table this load reads
    expected = read_expected_counts(export_dir, (table.name,))[table.name]   # this table's count, and no other table's (since leg K1)
    files = export_files(table.name, export_dir)
    if expected > 0 and not files:                                 # Snowflake exported rows and no file arrived
        raise ExportError(f"{table.name}: Snowflake exported {expected} rows and no file is on disk")
    for path in files:
        check_header(path, table)                                  # a file of script 26, with nine columns, stops here, before the database is touched

    conn.execute("set time zone 'UTC'")                            # the same three session settings as load()
    conn.execute(f"set maintenance_work_mem = '{INDEX_MEMORY}'")
    conn.execute(f"set work_mem = '{SORT_MEMORY}'")
    both = (table, TRADE_NAMES)                                    # the two tables this load replaces
    for one in both:
        conn.execute(f"drop table if exists {one.name}{NEW}")      # left over from a run that stopped early
    conn.execute(create_statement(table))
    for path in files:
        copy_file(conn, path, table)
    loaded = conn.execute(f"select count(*) from {table.name}{NEW}").fetchone()[0]
    if loaded != expected:                                         # verify, and stop before the swap
        conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(f"row counts differ, nothing was swapped in. {table.name}: loaded {loaded}, Snowflake exported {expected}")

    conn.execute(create_statement(TRADE_NAMES))                    # the narrow table, built from the trade names just loaded
    conn.execute(TRADE_NAMES_FILL_SQL)
    trade_rows, active_rows, not_active, without_a_narrow_row, without_a_company = conn.execute(TRADE_NAMES_ONLY_CHECK_SQL).fetchone()
    if trade_rows != active_rows or not_active or without_a_narrow_row or without_a_company:   # the same four ways to be wrong as in load()
        for one in both:
            conn.execute(f"drop table if exists {one.name}{NEW}")
        raise ExportError(
            f"{TRADE_NAMES.name} does not hold exactly the active trade names of company_trade_names, "
            "or a trade name belongs to no company, nothing was swapped in. "
            f"{TRADE_NAMES.name} has {trade_rows} rows and company_trade_names has {active_rows} active ones with an expiration date; "
            f"{not_active} are only in {TRADE_NAMES.name} and {without_a_narrow_row} are only in company_trade_names; "
            f"{without_a_company} trade names belong to a company that company_search does not hold"
        )

    index_seconds = {}
    for one in both:                                               # the index and the statistics, on the temporary tables
        for statement in index_statements(one):
            started = time.perf_counter()
            conn.execute(statement)
            index_seconds[statement.split()[2].replace(NEW, "")] = time.perf_counter() - started
        conn.execute(f"analyze {one.name}{NEW}")

    with conn.transaction():                                       # the swap of the two tables, all or nothing
        for one in both:
            for statement in swap_statements(one):
                conn.execute(statement)
    trade_names = {"rows": trade_rows, "active_rows": active_rows, "only_in_narrow": not_active,
                   "only_in_trade_names": without_a_narrow_row, "without_a_company": without_a_company}
    return {"expected": {table.name: expected}, "loaded": {table.name: loaded}, "index_seconds": index_seconds, "trade_names": trade_names}


def load_one_table(conn, name: str, check_sql: str, export_dir: Path = EXPORT_DIR) -> dict:
    """Load one table of the export and swap that one table in. No other table is touched.

    It is load() cut down to one table, with the same order and the same refusals: inspect
    the files, load under a temporary name, compare the row count with Snowflake's, check
    that every row's company is one the app holds, and swap inside a transaction. `check_sql`
    counts the rows without their company. It reads the live company_search, because no copy
    of it is being loaded. The first run creates the table: dropping a table that is not
    there yet is not an error.

    conn is an open psycopg connection in autocommit mode, as for load().
    """
    table = next(table for table in TABLES if table.name == name)
    expected = read_expected_counts(export_dir, (table.name,))[table.name]
    files = export_files(table.name, export_dir)
    if expected > 0 and not files:                                 # Snowflake exported rows and no file arrived
        raise ExportError(f"{table.name}: Snowflake exported {expected} rows and no file is on disk")
    for path in files:
        check_header(path, table)                                  # a file with another list of columns stops here, before the database is touched

    conn.execute("set time zone 'UTC'")                            # the file's times already say Z
    conn.execute(f"drop table if exists {table.name}{NEW}")        # left over from a run that stopped early
    conn.execute(create_statement(table))
    for path in files:
        copy_file(conn, path, table)
    loaded = conn.execute(f"select count(*) from {table.name}{NEW}").fetchone()[0]
    if loaded != expected:                                         # verify, and stop before the swap
        conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(f"row counts differ, nothing was swapped in. {table.name}: loaded {loaded}, Snowflake exported {expected}")
    without_a_company = conn.execute(check_sql).fetchone()[0]
    if without_a_company:                                          # the rows and the companies are of two different builds
        conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(
            f"{without_a_company} rows of {table.name} belong to a company that company_search does not hold, nothing was swapped in"
        )
    index_seconds = {}
    for statement in index_statements(table):
        started = time.perf_counter()
        conn.execute(statement)
        index_seconds[statement.split()[2].replace(NEW, "")] = time.perf_counter() - started
    conn.execute(f"analyze {table.name}{NEW}")                     # refresh the statistics the query planner uses
    with conn.transaction():                                       # the swap, all or nothing
        for statement in swap_statements(table):
            conn.execute(statement)
    return {"expected": {table.name: expected}, "loaded": {table.name: loaded}, "index_seconds": index_seconds}


def load_licenses_only(conn, export_dir: Path = EXPORT_DIR) -> dict:
    """Load company_licenses alone (leg K1)."""
    return load_one_table(conn, "company_licenses", LICENSES_ONLY_CHECK_SQL, export_dir)


def load_places_only(conn, export_dir: Path = EXPORT_DIR) -> dict:
    """Load company_places alone (leg N2)."""
    return load_one_table(conn, "company_places", PLACES_ONLY_CHECK_SQL, export_dir)


def load_name_lookup_only(conn) -> dict:
    """Build the lookup tables from the tables the app reads now, and swap those three in. It reads no file and touches no other table."""
    conn.execute("set time zone 'UTC'")                            # the same three session settings as load()
    conn.execute(f"set maintenance_work_mem = '{INDEX_MEMORY}'")
    conn.execute(f"set work_mem = '{SORT_MEMORY}'")
    lookup = build_name_lookup(conn, "")
    if problem := lookup_error(lookup):
        for table in LOOKUP_TABLES:
            conn.execute(f"drop table if exists {table.name}{NEW}")
        raise ExportError(problem)
    index_seconds = {}
    for table in LOOKUP_TABLES:
        for statement in index_statements(table):
            started = time.perf_counter()
            conn.execute(statement)
            index_seconds[statement.split()[2].replace(NEW, "")] = time.perf_counter() - started
        conn.execute(f"analyze {table.name}{NEW}")
    with conn.transaction():
        for table in LOOKUP_TABLES:
            for statement in swap_statements(table):
                conn.execute(statement)
    return {"expected": {}, "loaded": {}, "index_seconds": index_seconds, "lookup": lookup}


def sizes(conn) -> list[tuple[str, str, str]]:
    """(relation, kind, size) for every table and index this module made, biggest first."""
    names = [table.name for table in TABLES + (NAMES, ADDRESSES, TRADE_NAMES) + LOOKUP_TABLES]
    rows = conn.execute(
        """
        select c.relname,
               case c.relkind when 'r' then 'table' else 'index' end,
               pg_size_pretty(pg_relation_size(c.oid)),
               pg_relation_size(c.oid)
        from pg_class c
        left join pg_index i on i.indexrelid = c.oid
        left join pg_class t on t.oid = i.indrelid
        where c.relkind in ('r', 'i')
          and coalesce(t.relname, c.relname) = any(%s)
        order by 4 desc
        """,
        (names,),
    ).fetchall()
    # pg_class is Postgres's own catalogue of tables and indexes. pg_relation_size is the bytes
    # one of them takes on disk, and pg_size_pretty writes that number as "1234 MB".
    return [(name, kind, pretty) for name, kind, pretty, _ in rows]


def main(argv: list[str] | None = None) -> int:
    """Command line: load the export and print the counts, the index build times and the sizes."""
    parser = argparse.ArgumentParser(description="Copy the exported marts into the Postgres database the web app reads.")
    parser.add_argument("--only-trade-names", action="store_true",
                        help="load company_trade_names and its narrow table alone, then build the lookup tables again. Every other table stays as it is")
    parser.add_argument("--only-licenses", action="store_true",
                        help="load company_licenses alone, and leave every other table as it is")
    parser.add_argument("--only-places", action="store_true",
                        help="load company_places alone, then build the lookup tables again. Every other table stays as it is")
    parser.add_argument("--only-name-lookup", action="store_true",
                        help="build the lookup tables of the search's last step from the tables already in the database. It reads no file")
    args = parser.parse_args(argv)
    if args.only_trade_names + args.only_licenses + args.only_places + args.only_name_lookup > 1:   # each loads one thing alone: two together are two runs, or a full load's job
        parser.error("give one of --only-trade-names, --only-licenses, --only-places and --only-name-lookup, not two")
    import psycopg                                                 # imported here so the tests, which never open a database, don't need the driver loaded
    with psycopg.connect(os.environ.get("DATUM_PG_DSN", DEFAULT_DSN), autocommit=True) as conn:
        try:
            if args.only_name_lookup:
                result = load_name_lookup_only(conn)
            elif args.only_licenses:
                result = load_licenses_only(conn)
            elif args.only_places or args.only_trade_names:
                result = load_places_only(conn) if args.only_places else load_trade_names_only(conn)
                try:
                    again = load_name_lookup_only(conn)            # the names of the sites and the trade names are in the lookup tables too
                except BaseException:                              # Ctrl-C too: the build takes minutes
                    print(f"{', '.join(result['loaded'])} IS LOADED AND LIVE. The lookup tables are NOT: they still hold the names from before. Run --only-name-lookup.")
                    raise
                result |= {"lookup": again["lookup"], "index_seconds": result["index_seconds"] | again["index_seconds"]}
            else:
                result = load(conn)
        except ExportError as error:
            print(f"NOT LOADED: {error}")                          # said of the tables the message names
            return 1
        if result["loaded"]:                                       # empty when only the lookup tables were built
            print(f"{'table':<26}{'Snowflake exported':>20}{'Postgres loaded':>18}")
        for name in result["loaded"]:                              # every exported table of a full load, or the one table of a load of one alone
            print(f"{name:<26}{result['expected'][name]:>20,}{result['loaded'][name]:>18,}")
        if "names" in result:                                      # the two narrow tables only a full load builds
            narrow = result["names"]
            print(f"{NAMES.name}: {narrow['rows']:,} rows built from company_search's {narrow['company_rows']:,}; "
                  f"{narrow['only_in_names']} only in {NAMES.name}, {narrow['only_in_companies']} only in company_search")
            cut = result["addresses"]
            print(f"{ADDRESSES.name}: {cut['rows']:,} rows built from company_search's {cut['company_rows']:,}; "
                  f"{cut['only_in_addresses']} only in {ADDRESSES.name}, {cut['only_in_companies']} only in company_search")
        if "trade_names" in result:                                # a load of the licenses or the sites alone builds no narrow table of trade names
            trade = result["trade_names"]
            print(f"{TRADE_NAMES.name}: {trade['rows']:,} rows built from company_trade_names' {trade['active_rows']:,} active registrations with an expiration date; "
                  f"{trade['only_in_narrow']} only in {TRADE_NAMES.name}, {trade['only_in_trade_names']} only in company_trade_names, "
                  f"{trade['without_a_company']} with no company in company_search")
        if "lookup" in result:
            print("lookup tables: " + ", ".join(f"{held:,} of {expected:,} {name_lookup.KINDS[kind]}" for kind, (held, expected) in result["lookup"].items()))
        for index, seconds in result["index_seconds"].items():
            print(f"index {index}: built in {seconds:.1f} seconds")
        for name, kind, pretty in sizes(conn):
            print(f"{kind:<6}{name:<44}{pretty:>10}")
        total = conn.execute("select pg_size_pretty(pg_database_size(current_database()))").fetchone()[0]
        print(f"database total: {total}")
    return 0


if __name__ == "__main__":                  # true only when this file is run directly
    sys.exit(main())                        # run main and pass its result to the shell
