"""Script 30 loads the columns the store downloaders and the fetch manifest write (leg N1). Offline: it reads the script as text.

Snowflake would not notice a difference. A COPY that selects its columns by position ignores how many
fields a file holds, so a column added on one side only would move every later value into the wrong one.
"""

import re
from pathlib import Path

import pytest

from datum import fdacs, manifest, tax_roll


def code_of(script: str) -> str:
    """The script without its comments, which hold commas and parentheses too."""
    path = Path(__file__).resolve().parents[1] / "snowflake" / script
    return re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("table, written, created_in", [
    ("fdacs_food_permits", fdacs.HEADER, "30_store_records_raw.sql"),
    ("tax_roll_state", tax_roll.KEEP, "30_store_records_raw.sql"),
    ("tax_roll_duval", tax_roll.DUVAL_KEEP, "30_store_records_raw.sql"),
    ("fetch_manifest", manifest.COLUMNS, "18_fetch_manifest.sql"),
])
def test_the_table_and_its_copy_hold_the_columns_the_program_writes(table, written, created_in):
    created = re.search(rf"CREATE TABLE IF NOT EXISTS datum\.raw\.{table} \((.*?)\n\);", code_of(created_in), re.DOTALL).group(1)
    assert [line.split()[0] for line in created.splitlines() if line.strip()] == [*(column.lower() for column in written), "source_file", "loaded_at"]
    copied = re.search(rf"COPY INTO datum\.raw\.{table}\s+FROM \(\s+SELECT (.*?)\s+FROM @datum\.raw\.{table}_stage", code_of("30_store_records_raw.sql"), re.DOTALL).group(1)
    assert copied.split(", ") == [*(f"${place}" for place in range(1, len(written) + 1)), "METADATA$FILENAME", "CURRENT_TIMESTAMP()"]
