"""name_lookup.py: the table that lists every name of an active company beside the place it stands in, and the way names and towns are written in it.

    company_search ─────┐
    company_trade_names ┼──▶ company_name_places ──▶ the search looks in the typed ZIP code or town first
    company_places ─────┘

The older narrow tables answer "which names in the whole state look like this one?". A
misspelled name has thousands of answers to that, and the right one can be missed. This table
answers "which names IN THIS PLACE look like this one?", and there a much looser comparison is
enough, because a town holds few names that are close to each other.

One company has one row for each name and place on record (`source`):
    r   its registered name, at its principal address
    t   a trade name, at the company's principal address
    m   the same trade name, at the mailing address of its registration
    c   the same trade name, in the county its registration names
    p   the name of a store or another location, where that location is
The m and c rows matter for a shop run by a company in another town. Its registration can be
the one record that holds the shop's ZIP code.

Two small tables go with it. company_name_words counts how many registered names hold a word,
because a rare word says more about a company than SERVICES does, and it lists the towns.
company_zip_middles holds the middle of each ZIP code, to tell a near one from a far one.

Like the other narrow tables these are lookup aids. They state no fact to anybody, so they
carry no source address. The search learns from them WHICH companies to fetch, and every
company, trade name and location it shows is read from its own table, with its source.

The keys are written twice, in Python for what was typed and in SQL for what is on record.
Both are built from the patterns below, so that they can't drift apart.
"""

import re

# --- How a name and a town are written -----------------------------------------------------------

APOSTROPHES = "['’‘`´]"                                    # closed up, so that JOE'S is JOES
NOT_LETTERS = "[^A-Z0-9]+"
SMALL_WORDS = " (THE|AND)(?= )"                            # left out wherever they stand
LEGAL_ENDINGS = ("( (L L C|LLC|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LP|LLP|LLLP|PA|P A|PLLC|P L L C|LIMITED|L C|LC|PL|P L))+ *$")
# Python and Postgres both read these four, so they hold nothing that only one of them knows.


def core_key(name: str) -> str:
    """A name without its legal ending, THE and AND: THE JOE'S & SON ROOFING, LLC is JOES SON ROOFING. A name that is nothing else stays whole."""
    plain = re.sub(NOT_LETTERS, " ", re.sub(APOSTROPHES, "", name.upper())).strip()
    return re.sub(LEGAL_ENDINGS, "", re.sub(SMALL_WORDS, "", f" {plain} ")).strip() or plain


def town_key(town: str) -> str:
    """A town with FORT and ST written one way: Ft. Myers is FORT MYERS, and Saint Johns is ST JOHNS."""
    plain = " " + re.sub(NOT_LETTERS, " ", town.upper()).strip()
    return plain.replace(" FT ", " FORT ").replace(" SAINT ", " ST ").strip()


def quoted(pattern: str) -> str:
    """A pattern as a piece of SQL text. Only this module's own constants go through it, never anything typed."""
    return "'" + pattern.replace("'", "''") + "'"


def core_key_sql(name: str) -> str:
    """core_key() as SQL, for a column."""
    plain = f"trim(regexp_replace(regexp_replace(upper({name}), {quoted(APOSTROPHES)}, '', 'g'), {quoted(NOT_LETTERS)}, ' ', 'g'))"
    without = f"trim(regexp_replace(regexp_replace(' ' || {plain} || ' ', {quoted(SMALL_WORDS)}, '', 'g'), {quoted(LEGAL_ENDINGS)}, ''))"
    return f"coalesce(nullif({without}, ''), {plain})"


def town_key_sql(town: str) -> str:
    """town_key() as SQL, for a column."""
    return f"trim(replace(replace(' ' || trim(regexp_replace(upper(coalesce({town}, '')), {quoted(NOT_LETTERS)}, ' ', 'g')), ' FT ', ' FORT '), ' SAINT ', ' ST '))"


# --- The three tables ----------------------------------------------------------------------------

NAME_PLACES = "company_name_places"
NAME_WORDS = "company_name_words"
ZIP_MIDDLES = "company_zip_middles"

NAME_PLACES_COLUMNS = (
    ("document_number", "text not null"),
    ("source", "text not null"),                           # one of the five letters above
    ("record_id", "text"),                                 # the registration number of a trade name, or the place_id of a location. NULL for a registered name
    ("name", "text not null"),                             # as it is on record
    ("name_key", "text not null"),                         # core_key() of it
    ("squeezed", "text generated always as (replace(name_key, ' ', '')) stored"),   # without its spaces, so that CHICKFILA finds CHICK FIL A
    ("town", "text not null"),                             # town_key() of the city, or of the county in a c row. Empty when there is none on record
    ("zip5", "text"),
    ("street", "text"),
    ("house_number", "text"),
)
NAME_PLACES_INDEXES = (
    ("document_number", "(document_number)"),
    ("zip_name", "using gin (zip5, name_key gin_trgm_ops)"),        # "names like this one in this ZIP code", answered from the index. A place beside trigrams needs the extension btree_gin
    ("town_name", "using gin (town, name_key gin_trgm_ops)"),
    ("name", "using gin (name_key gin_trgm_ops)"),                  # the whole state, asked with a strict limit and only when the place gave nothing close
    ("zip_squeezed", "using gin (zip5, squeezed gin_trgm_ops)"),
    ("town_squeezed", "using gin (town, squeezed gin_trgm_ops)"),
    ("squeezed", "(squeezed)"),
    ("house", "(house_number, zip5)"),
    ("short_in_zip", "(zip5) where length(squeezed) <= 8"),         # a name of a few letters has too few trigrams to compare
    ("short_in_town", "(town, left(squeezed, 1)) where length(squeezed) <= 8"),
)
NAME_WORDS_COLUMNS = (
    ("kind", "text not null"),                             # 'word' or 'town'
    ("key", "text not null"),
    ("names", "integer not null"),                         # how many registered names hold the word, or stand in the town
)
ZIP_MIDDLES_COLUMNS = (
    ("zip5", "text not null"),
    ("latitude", "double precision not null"),
    ("longitude", "double precision not null"),
)

RAREST_COUNTED = 5                                         # a word in fewer names is not listed: the search then takes it for a rare one
SMALLEST_TOWN = 20                                         # a town in fewer names may be a slip in the register

HOUSE_NUMBER = "'^ *([0-9][0-9A-Z-]*)'"


def name_places_fill(new: str, old: str) -> str:
    """The INSERT that builds company_name_places. `new` is the ending of the table's own name, and `old` that of the three tables it reads."""
    key, trade_key = core_key_sql("c.entity_name"), core_key_sql("t.trade_name")
    principal = f"{town_key_sql('c.principal_city')}, left(c.principal_zip, 5), c.principal_address_1, substring(upper(c.principal_address_1) from {HOUSE_NUMBER})"
    trading = (f"from company_trade_names{old} t join company_search{old} c using (document_number) "
               # A registration that had already run out when the state's list was read is not a name the company trades under (decision d51).
               "where c.status_code = 'A' and t.status = 'active' and t.expiration_date >= (t.fetched_at at time zone 'UTC')::date ")
    return (
        f"insert into {NAME_PLACES}{new} (document_number, source, record_id, name, name_key, town, zip5, street, house_number) "
        "select * from ("
        f"select c.document_number, 'r' as source, null as record_id, c.entity_name as name, {key} as name_key, {principal} "
        f"from company_search{old} c where c.status_code = 'A' "
        f"union all select c.document_number, 't', t.registration_number, t.trade_name, {trade_key}, {principal} {trading}"
        f"union all select c.document_number, 'm', t.registration_number, t.trade_name, {trade_key}, {town_key_sql('t.mailing_city')}, t.mailing_zip, null, null {trading}"
        # Only where the mailing address says something the principal address doesn't.
        f"and (t.mailing_zip is distinct from left(c.principal_zip, 5) or {town_key_sql('t.mailing_city')} <> {town_key_sql('c.principal_city')}) and coalesce(t.mailing_zip, t.mailing_city) is not null "
        f"union all select c.document_number, 'c', t.registration_number, t.trade_name, {trade_key}, {town_key_sql('t.registration_county')}, null, null, null {trading}"
        f"and t.registration_county <> 'MULTIPLE' "
        f"union all select c.document_number, 'p', p.place_id, p.place_name, {core_key_sql('p.place_name')}, {town_key_sql('p.city')}, coalesce(p.zip5, p.near_zip5), p.street, p.house_number "
        f"from company_places{old} p join company_search{old} c using (document_number) where c.status_code = 'A'"
        ") as names (document_number, source, record_id, name, name_key, town, zip5, street, house_number) "
        "where name_key <> '' "
        'order by zip5 collate "C", name_key collate "C", document_number'   # the names of one place share pages on disk
    )


def name_words_fill(new: str) -> str:
    return (
        f"insert into {NAME_WORDS}{new} (kind, key, names) "
        # DUVAL DUVAL ROOFING is one name that holds DUVAL, so each name gives a word once.
        f"select 'word', word, count(*) from {NAME_PLACES}{new} cross join lateral (select distinct unnest(string_to_array(name_key, ' ')) as word) as its where source = 'r' "
        f"group by word having count(*) >= {RAREST_COUNTED} "
        f"union all select 'town', town, count(*) from {NAME_PLACES}{new} where source = 'r' and zip5 ~ '^3[234]' group by town having count(*) >= {SMALLEST_TOWN}"   # Florida's ZIP codes begin with 32, 33 or 34
    )


def zip_middles_fill(new: str, old: str) -> str:
    # The median, so that one record with a wrong position does not move a middle (places.PostgresPlaces asks the same way).
    return (
        f"insert into {ZIP_MIDDLES}{new} (zip5, latitude, longitude) "
        "select zip5, percentile_cont(0.5) within group (order by latitude), percentile_cont(0.5) within group (order by longitude) "
        f"from company_places{old} where position_from = 'record' and zip5 is not null and latitude is not null and longitude is not null group by zip5"
    )


KINDS = {"r": "registered names", "t": "trade names", "m": "mailing addresses of trade names", "c": "counties of trade names", "p": "locations",
         "words": "names counted for the words", "towns": "names counted for the towns", "middles": "ZIP codes with a middle"}


def lookup_check(new: str, old: str) -> str:
    """Two numbers for each of KINDS, in that order: what the three tables hold, and what their sources say they should hold. The first five are the kinds of rows in company_name_places.

    The second number is counted from the source tables without the fill's own joins, so that a
    join or a condition that loses rows there shows here. A name with no letter or digit in it
    (two companies had one on Dec 25, 2026) can't be typed, and has no row.
    """
    active = f"document_number in (select document_number from company_search{old} where status_code = 'A')"
    readable = "~* '[A-Z0-9]'"
    trading = f"from company_trade_names{old} where status = 'active' and expiration_date >= (fetched_at at time zone 'UTC')::date and trade_name {readable} and {active}"
    expected = {
        "r": f"select count(*) from company_search{old} where status_code = 'A' and entity_name {readable}",
        "t": f"select count(*) {trading}",
        # An address that is the company's own is left out, so these are the others.
        "m": f"select count(*) {trading} and coalesce(mailing_zip, mailing_city) is not null and not exists (select 1 from company_search{old} c "
             f"where c.document_number = company_trade_names{old}.document_number and left(c.principal_zip, 5) is not distinct from mailing_zip and {town_key_sql('c.principal_city')} = {town_key_sql('mailing_city')})",
        "c": f"select count(*) {trading} and registration_county <> 'MULTIPLE'",
        "p": f"select count(*) from company_places{old} where place_name {readable} and {active}",
    }
    held = {kind: f"select count(*) from {NAME_PLACES}{new} where source = '{kind}'" for kind in expected}
    # For the counts of words and towns the sum of all of them is compared, so a missing word shows and so does one that was counted twice in a name.
    held |= {"words": f"select coalesce(sum(names), 0) from {NAME_WORDS}{new} where kind = 'word'", "towns": f"select coalesce(sum(names), 0) from {NAME_WORDS}{new} where kind = 'town'",
             "middles": f"select count(*) from {ZIP_MIDDLES}{new}"}
    expected |= {
        "words": f"select coalesce(sum(names), 0) from (select count(distinct document_number) as names from {NAME_PLACES}{new}, unnest(string_to_array(name_key, ' ')) as word "
                 f"where source = 'r' group by word having count(distinct document_number) >= {RAREST_COUNTED}) as counted",
        "towns": f"select coalesce(sum(names), 0) from (select count(distinct document_number) as names from {NAME_PLACES}{new} "
                 f"where source = 'r' and zip5 ~ '^3[234]' group by town having count(distinct document_number) >= {SMALLEST_TOWN}) as counted",
        "middles": f"select count(distinct zip5) from company_places{old} where position_from = 'record' and latitude is not null and longitude is not null",
    }
    return "select " + ", ".join(f"({held[kind]}), ({expected[kind]})" for kind in KINDS)
