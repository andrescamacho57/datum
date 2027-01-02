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
FEEDS = [feed for source in SOURCES for feed in source.feeds]


LIVE = [f"datum.prod_{name}" for name in ("staging", "intermediate", "marts", "reference", "evals")]


def expected_grants():
    """Every right that Andres approved on Jan 1, 2027, as (the role that gives it, the statement)."""
    login = "TO ROLE datum_refresh"
    return (
        [("useradmin", "GRANT ROLE datum_refresh TO USER datum_refresh_svc"), ("useradmin", "GRANT ROLE datum_refresh TO ROLE accountadmin")]
        + [("sysadmin", f"GRANT USAGE ON {place} {login}") for place in ("WAREHOUSE datum_wh", "DATABASE datum", "SCHEMA datum.raw", "FILE FORMAT datum.raw.fixed_width")]
        + [("sysadmin", f"GRANT SELECT ON ALL TABLES IN SCHEMA datum.raw {login}")]
        + [("sysadmin", f"GRANT INSERT ON TABLE {table} {login}") for table in [feed.table for feed in FEEDS] + [MANIFEST_TABLE]]
        + [("sysadmin", f"GRANT READ, WRITE ON STAGE {feed.stage.removeprefix('@')} {login}") for feed in FEEDS]
        + [("sysadmin", f"GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA {schema} {login}") for schema in LIVE]
        + [("securityadmin", f"GRANT SELECT ON FUTURE TABLES IN SCHEMA {schema} TO ROLE sysadmin") for schema in LIVE]
        + [("securityadmin", "GRANT SELECT ON FUTURE VIEWS IN SCHEMA datum.prod_staging TO ROLE sysadmin")]
    )


def grants_of(statements):
    """Every statement that holds the word GRANT, in any case and at any place, with the role it runs as."""
    role, found = None, []
    for statement in statements:
        if change := re.fullmatch(r"use role (\w+)", statement, re.IGNORECASE):
            role = change[1].lower()
        elif re.search(r"\bgrant\b", statement, re.IGNORECASE):
            found.append((role, statement.lower()))
    return sorted(found)


def test_the_script_gives_exactly_the_rights_that_andres_approved():
    assert grants_of(STATEMENTS) == sorted((role, grant.lower()) for role, grant in expected_grants())


def test_nothing_else_in_the_script_gives_a_right():
    kinds = {statement.upper().split()[0] for statement in STATEMENTS if statement}
    assert kinds == {"USE", "CREATE", "GRANT", "SHOW"}
    assert {statement.upper().split()[1] for statement in STATEMENTS if statement.upper().startswith("USE")} == {"ROLE"}


def test_the_script_makes_one_role_one_login_without_a_password_and_the_live_schemas():
    made = [statement for statement in STATEMENTS if statement.upper().startswith("CREATE")]
    role, user, *schemas = made
    assert role.startswith("CREATE ROLE IF NOT EXISTS datum_refresh COMMENT = ")
    assert re.fullmatch(
        r"CREATE USER IF NOT EXISTS datum_refresh_svc TYPE = SERVICE DEFAULT_ROLE = datum_refresh DEFAULT_SECONDARY_ROLES = \(\) "
        r"DEFAULT_WAREHOUSE = datum_wh STATEMENT_TIMEOUT_IN_SECONDS = 1800 COMMENT = '[^']*'", user)
    assert schemas == [f"CREATE SCHEMA IF NOT EXISTS {schema}" for schema in LIVE]


def test_every_schema_that_dbt_builds_into_has_a_live_one():
    folders = set(re.findall(r"^\s*\+schema: (\w+)", (ROOT / "pipeline" / "dbt_project.yml").read_text(), re.MULTILINE))
    assert {statement.split("datum.prod_")[1] for statement in STATEMENTS if statement.startswith("CREATE SCHEMA")} == folders


def make_key(tmp_path, snow="exit 0", script=ROOT / "scripts" / "make_refresh_key.sh", options=()):
    """Run the script with stand-ins that write down what they were given."""
    programs = {"snow": f'printf "%s\\n" "$@" > "{tmp_path}/snow.txt"\n{snow}', "pbcopy": f'cat > "{tmp_path}/clip.$(ls "{tmp_path}" | grep -c clip)"'}
    (tmp_path / "bin").mkdir()
    for name, body in programs.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    path = f"{tmp_path / 'bin'}:{os.environ['PATH']}"
    return subprocess.run(["bash", *options, str(script)], env={**os.environ, "PATH": path}, input="\n", capture_output=True, text=True, timeout=60)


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


def test_the_clipboard_is_emptied_when_somebody_stops_the_script(tmp_path):
    script = (ROOT / "scripts" / "make_refresh_key.sh").read_text()
    stopped = tmp_path / "stopped.sh"
    stopped.write_text(script.replace("read -r _ || true", "kill -TERM $$"))
    assert make_key(tmp_path, script=stopped).returncode != 0
    clips = sorted(tmp_path.glob("clip.*"))
    assert len(clips) == 2 and clips[0].read_text() and clips[1].read_text() == ""


def test_a_run_that_prints_its_commands_does_not_print_the_secret(tmp_path):
    result = make_key(tmp_path, options=["-x"])
    assert (tmp_path / "clip.0").read_text()[:60] not in result.stdout + result.stderr
