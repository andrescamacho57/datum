"""test_refresh_login_choice.py: offline tests for src/datum/refresh_login.py, which picks the Snowflake login of the refresh.

The key is made here and opens nothing. Run from ~/datum:  pytest tests/test_refresh_login_choice.py
"""

import base64
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, load_der_private_key

from datum import refresh_build
from datum.refresh_login import ACCOUNT, DBT_SETTINGS, KEY, ROLE, USER, WAREHOUSE, LoginError, connection_settings, dbt_options

ROOT = Path(__file__).resolve().parents[1]
ONE_LINE = base64.b64encode(generate_private_key(65537, 2048).private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())).decode()
RAILWAY = {KEY: ONE_LINE + "\n", ACCOUNT: " someorg-someaccount "}        # a paste can bring a space or a line end


def test_without_the_variables_everything_is_as_on_the_mac():
    assert connection_settings({}) == {"connection_name": "datum", "role": "SYSADMIN", "warehouse": "DATUM_WH"}
    with dbt_options({}) as options:
        assert options == []


def test_with_them_the_refresh_uses_its_own_login():
    settings = connection_settings(RAILWAY)
    load_der_private_key(settings.pop("private_key"), None)               # the form in which the driver takes a key
    assert settings == {"account": "someorg-someaccount", "user": "datum_refresh_svc", "role": "DATUM_REFRESH", "warehouse": "DATUM_WH"}


@pytest.mark.parametrize("variables", [{KEY: ONE_LINE}, {ACCOUNT: "someorg-someaccount"}, {KEY: ONE_LINE, ACCOUNT: " "}])
def test_one_variable_alone_stops_the_run_and_never_falls_back_to_another_login(variables):
    with pytest.raises(LoginError) as error:
        connection_settings(variables)
    assert ONE_LINE[:40] not in str(error.value)
    with pytest.raises(LoginError), dbt_options(variables):
        pass


def test_a_damaged_key_is_an_error_that_does_not_show_it():
    with pytest.raises(LoginError) as error:
        connection_settings({**RAILWAY, KEY: "-----BEGIN " + ONE_LINE})
    assert ONE_LINE[:40] not in str(error.value) and error.value.__suppress_context__


def test_the_settings_for_dbt_name_the_key_and_do_not_hold_it():
    with dbt_options(RAILWAY) as options:
        flag, folder, *target = options
        written = (Path(folder) / "profiles.yml").read_text()
        assert flag == "--profiles-dir" and target == ["--target", "prod"]
    assert written == DBT_SETTINGS and ONE_LINE[:40] not in written and "someaccount" not in written
    assert f"""private_key: "{{{{ env_var('{KEY}') }}}}\"""" in written and "schema: PROD\n" in written
    assert f"env_var('{ACCOUNT}') | trim" in written                      # dbt refuses a name with a space or a line end, and the driver doesn't
    assert not Path(folder).exists()


def test_the_names_are_those_of_the_script_that_makes_the_login():
    script = (ROOT / "snowflake" / "34_refresh_login.sql").read_text()
    assert f"CREATE USER IF NOT EXISTS {USER}" in script and f"CREATE ROLE IF NOT EXISTS {ROLE.lower()} " in script
    assert f"GRANT USAGE ON WAREHOUSE {WAREHOUSE.lower()} " in script
    assert KEY in (ROOT / "scripts" / "make_refresh_key.sh").read_text()
    assert set(re.findall(r"`(DATUM_SNOWFLAKE_ACCOUNT|DBT_ENV_SECRET_SNOWFLAKE_KEY)`", (ROOT / "docs" / "refresh_railway.md").read_text())) == {KEY, ACCOUNT}


def test_the_build_gives_dbt_the_own_login(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setenv(KEY, ONE_LINE)
    monkeypatch.setenv(ACCOUNT, "someorg-someaccount")
    refresh_build.build("nightly", tmp_path, lambda command, **_: commands.append(command) or SimpleNamespace(returncode=1), lambda line: None)
    assert commands[0][:4] == ["dbt", "build", "--selector", "nightly"] and commands[0][4] == "--profiles-dir" and commands[0][6:] == ["--target", "prod"]
    assert ONE_LINE[:40] not in " ".join(commands[0])                     # a command line shows in the list of running programs
