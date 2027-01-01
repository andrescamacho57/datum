"""test_refresh_login.py: offline tests for the login of the nightly refresh: snowflake/34_refresh_login.sql and scripts/make_refresh_key.sh.

The SQL is read as text. The script runs with stand-ins for `snow` and `pbcopy`, and with the real openssl.
Run from ~/datum:  pytest tests/test_refresh_login.py
"""

import base64
import os
import re
import subprocess
from pathlib import Path

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_der_private_key

from datum.refresh import MANIFEST_TABLE, SOURCES

ROOT = Path(__file__).resolve().parents[1]
STATEMENTS = [" ".join(statement.split()) for statement in re.sub(r"--.*", "", (ROOT / "snowflake" / "34_refresh_login.sql").read_text()).split(";")]
GRANTS = [statement for statement in STATEMENTS if statement.startswith("GRANT ")]
TO_THE_LOGIN = [grant for grant in GRANTS if grant.endswith("TO ROLE datum_refresh")]
FEEDS = [feed for source in SOURCES for feed in source.feeds]


def test_it_may_add_rows_to_the_tables_that_the_refresh_loads_and_to_no_other():
    insert = {grant.split(" ON TABLE ")[1].split()[0] for grant in TO_THE_LOGIN if "INSERT" in grant}
    assert insert == {feed.table for feed in FEEDS} | {MANIFEST_TABLE}


def test_it_may_use_the_stages_of_the_refresh_and_no_other():
    stages = {grant.split(" ON STAGE ")[1].split()[0] for grant in TO_THE_LOGIN if " ON STAGE " in grant}
    assert {f"@{stage}" for stage in stages} == {feed.stage for feed in FEEDS}


def test_it_gets_no_right_beyond_the_ones_that_andres_approved():
    rights = {right.strip() for grant in TO_THE_LOGIN for right in grant.removeprefix("GRANT ").split(" ON ")[0].split(",")}
    assert rights == {"USAGE", "SELECT", "INSERT", "READ", "WRITE", "CREATE TABLE", "CREATE VIEW"}
    places = {grant.split(" ON ")[1] for grant in TO_THE_LOGIN if "CREATE" in grant.split(" ON ")[0]}
    assert places == {f"SCHEMA datum.prod_{name} TO ROLE datum_refresh" for name in ("staging", "intermediate", "marts", "reference", "evals")}
    assert not any("dev_" in grant.lower() for grant in GRANTS)


def test_the_login_has_one_role_and_everyday_work_does_not_get_it():
    assert [grant for grant in GRANTS if grant.startswith("GRANT ROLE")] == ["GRANT ROLE datum_refresh TO USER datum_refresh_svc", "GRANT ROLE datum_refresh TO ROLE accountadmin"]
    user = next(statement for statement in STATEMENTS if statement.startswith("CREATE USER"))
    assert "TYPE = SERVICE" in user and "DEFAULT_SECONDARY_ROLES = ()" in user and "PASSWORD" not in user


def test_every_schema_that_dbt_builds_into_has_a_live_one():
    folders = set(re.findall(r"^\s*\+schema: (\w+)", (ROOT / "pipeline" / "dbt_project.yml").read_text(), re.MULTILINE))
    assert {statement.split("datum.prod_")[1] for statement in STATEMENTS if statement.startswith("CREATE SCHEMA")} == folders


def make_key(tmp_path, snow="exit 0"):
    """Run the script with stand-ins that write down what they were given."""
    programs = {"snow": f'printf "%s\\n" "$@" > "{tmp_path}/snow.txt"\n{snow}', "pbcopy": f'cat > "{tmp_path}/clip.$(ls "{tmp_path}" | grep -c clip)"'}
    (tmp_path / "bin").mkdir()
    for name, body in programs.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    path = f"{tmp_path / 'bin'}:{os.environ['PATH']}"
    return subprocess.run(["bash", str(ROOT / "scripts" / "make_refresh_key.sh")], env={**os.environ, "PATH": path}, input="\n", capture_output=True, text=True, timeout=60)


def test_snowflake_gets_the_public_half_and_the_clipboard_the_private_one(tmp_path):
    result = make_key(tmp_path)
    assert result.returncode == 0, result.stderr
    secret, asked = (tmp_path / "clip.0").read_text(), (tmp_path / "snow.txt").read_text()
    public = load_der_private_key(base64.b64decode(secret, validate=True), None).public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    assert f"ALTER USER datum_refresh_svc SET RSA_PUBLIC_KEY = '{base64.b64encode(public).decode()}'" in asked
    assert "\n" not in secret                                             # one line, so a paste can't lose a part of it
    assert secret[:60] not in asked + result.stdout + result.stderr and secret[-60:] not in asked + result.stdout + result.stderr
    assert (tmp_path / "clip.1").read_text() == ""                        # emptied at the end


def test_when_snowflake_refuses_the_private_half_goes_nowhere(tmp_path):
    result = make_key(tmp_path, snow="exit 1")
    assert result.returncode != 0 and not (tmp_path / "clip.0").exists()
