"""test_dbt_columns.py: the privacy test of the dbt build, asked of the columns the .yml files describe, without Snowflake.

A column that no .yml file describes is seen only by the build.

pipeline/tests/assert_no_name_columns_past_staging.sql fails the build when a column past staging looks like it holds a
name. It reads Snowflake's catalogue, so it can only run after a build. On Dec 24, 2026 a column of file names called
names_source_file reached main that way, and 21 minutes of building ended in a failure that nothing offline had seen.
"""

import re
from pathlib import Path

PIPELINE = Path(__file__).parents[1] / "pipeline"
SQL = re.sub(r"--.*", "", (PIPELINE / "tests" / "assert_no_name_columns_past_staging.sql").read_text())   # the query without its comments
WORDS = re.findall(r"column_name ilike '%(\w+)%'", SQL)
WHOLE_TABLES = set(re.findall(r"table_name <> '(\w+)'", SQL))
ALLOWED_ANYWHERE = re.search(r"'%PARTY%' and column_name <> '(\w+)'", SQL).group(1)
ALLOWED = {(table, column) for table, columns in re.findall(r"not \(table_name = '(\w+)' and column_name (?:in|=) \(?([^)]*)\)", SQL) for column in re.findall(r"'(\w+)'", columns)}


def described_columns(folder: str) -> list[tuple[str, str]]:
    """(MODEL, COLUMN) for every column the .yml files of this folder describe. A model stands two spaces in, and its columns six."""
    found, model = [], ""
    for path in sorted((PIPELINE / "models" / folder).glob("*.yml")):
        for spaces, name in re.findall(r"""^( {2}| {6})- name: ["']?(\w+)["']?\s*(?:#.*)?$""", path.read_text(), flags=re.MULTILINE):
            if len(spaces) == 2:
                model = name.upper()
            else:
                found.append((model, name.upper()))
    return found


def looks_like_a_name(table: str, column: str) -> bool:
    return any(word in column for word in WORDS) and column != ALLOWED_ANYWHERE and table not in WHOLE_TABLES and (table, column) not in ALLOWED


def test_no_described_column_past_staging_looks_like_a_name():
    columns = described_columns("intermediate") + described_columns("marts")
    assert ("COMPANY_PLACES", "PLACE_NAME") in columns and ("COMPANY_PLACES", "SECOND_SOURCE_FILE") in columns   # the lists were read
    assert [pair for pair in columns if looks_like_a_name(*pair)] == []


def test_the_words_and_the_exceptions_are_the_builds_own():
    assert {"NAME", "OWNER", "PARTY"} <= set(WORDS) and WHOLE_TABLES == {"INT_COMPANY_MATCH_KEYS", "ENTITY_LOOKUP"}
    assert ALLOWED_ANYWHERE == "PARTY_SEQ" and SQL.count("PARTY_SEQ") == 1 and "not in" not in SQL
    assert ALLOWED == {("COMPANY_SEARCH", "ENTITY_NAME"), ("COMPANY_SEARCH", "NAME_KEY"), ("COMPANY_PLACES", "PLACE_NAME"), ("COMPANY_PLACES", "NAME_KEY"), ("COMPANY_TRADE_NAMES", "TRADE_NAME")}
    assert looks_like_a_name("COMPANY_PLACES", "NAMES_SOURCE_FILE") and looks_like_a_name("COMPANY_FLAGS", "OWNER_NAME") and not looks_like_a_name("COMPANY_PLACES", "PLACE_NAME")
