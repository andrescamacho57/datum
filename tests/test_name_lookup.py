"""test_name_lookup.py: offline tests for src/datum/name_lookup.py. The names are invented.

The keys are written in Python and in SQL. SQLite runs the SQL here, with Python's own
regular expressions behind regexp_replace, so what is tested is that the two are put
together the same way. That Postgres reads the four patterns as Python does was checked on
every name of the register when the table was first built (see the pull request).
"""

import re
import sqlite3

import pytest

from datum.name_lookup import KINDS, NAME_PLACES_COLUMNS, core_key, core_key_sql, lookup_check, name_places_fill, name_words_fill, town_key, town_key_sql, zip_middles_fill

NAMES = [
    ("THE ZENTRIQ'S & SON ROOFING, LLC", "ZENTRIQS SON ROOFING"), ("Zentriq and Quill L.L.C.", "ZENTRIQ QUILL"), ("ZENTRIQ CO., INC.", "ZENTRIQ"), ("ANDERSON THEATER INC", "ANDERSON THEATER"),
    ("Q-ZENTRIQ #12", "Q ZENTRIQ 12"), ("THE COMPANY, LLC", "THE COMPANY LLC"), ("ZENTRIQ OF THE KEYS", "ZENTRIQ OF KEYS"), ("AND THE AND", "AND THE AND"), ("  ", ""), ("\u00c9\u00c9", ""),
]
TOWNS = [("Ft. Myers", "FORT MYERS"), ("SAINT JOHNS", "ST JOHNS"), ("Port St. Lucie", "PORT ST LUCIE"), ("FTMYERS", "FTMYERS"), ("Miami-Dade", "MIAMI DADE"), ("", "")]


def in_sql(expression, value):
    conn = sqlite3.connect(":memory:")
    conn.create_function("regexp_replace", 4, lambda text, pattern, new, _: re.sub(pattern, new, text))
    conn.create_function("regexp_replace", 3, lambda text, pattern, new: re.sub(pattern, new, text, count=1))
    return conn.execute(f"select {expression} from (select ? as value)", (value,)).fetchone()[0]


@pytest.mark.parametrize("name, key", NAMES)
def test_a_name_has_one_key_in_python_and_in_sql(name, key):
    assert core_key(name) == key == in_sql(core_key_sql("value"), name)


@pytest.mark.parametrize("town, key", TOWNS)
def test_a_town_has_one_key_in_python_and_in_sql(town, key):
    assert town_key(town) == key == in_sql(town_key_sql("value"), town)


def test_a_town_that_is_not_on_record_is_an_empty_key():
    assert in_sql(town_key_sql("value"), None) == ""


def test_the_table_is_filled_with_the_places_of_active_companies_and_the_trade_names_that_had_not_run_out():
    sql = name_places_fill("_new", "_old")
    parts = sql.split("union all")
    assert [re.search("'([rtmcp])'", part).group(1) for part in parts] == ["r", "t", "m", "c", "p"]
    assert all("c.status_code = 'A'" in part for part in parts)
    assert all("t.status = 'active' and t.expiration_date >= (t.fetched_at at time zone 'UTC')::date" in part for part in parts[1:4])
    assert "t.registration_county <> 'MULTIPLE'" in parts[3]              # a word for many counties names no place
    assert "owner" not in sql                                             # nothing about a person is read
    given = [name for name, kind in NAME_PLACES_COLUMNS if "generated" not in kind]
    assert f"insert into company_name_places_new ({', '.join(given)}) " in sql


def test_the_small_tables_are_filled_from_the_new_copy_and_the_records_own_positions():
    assert name_words_fill("_new").count("from company_name_places_new") == 2
    assert "(select distinct unnest(string_to_array(name_key, ' ')) as word)" in name_words_fill("_new")   # a name that says PLOP PLOP holds PLOP once
    assert "position_from = 'record'" in zip_middles_fill("_new", "") and "from company_places where" in zip_middles_fill("_new", "")


def test_every_kind_of_row_is_counted_and_what_is_expected_comes_from_the_source_tables():
    sql = lookup_check("_new", "_old")
    held, expected = re.findall(r"from company_name_places_new where source = '(.)'\)", sql), [table for table in re.findall(r"\(select count\(\*\) from (\w+)", sql) if table.endswith("_old")]
    assert held == list(KINDS)[:5] == ["r", "t", "m", "c", "p"]
    assert expected == ["company_search_old", "company_trade_names_old", "company_trade_names_old", "company_trade_names_old", "company_places_old"]
    assert sql.count("count(distinct document_number)") == 4 and "sum(names)" in sql and "from company_zip_middles_new" in sql   # the two small tables are compared too, and a word counted twice in one name shows
    assert " join " not in sql                                            # a join that lost rows in the fill would lose them here too
