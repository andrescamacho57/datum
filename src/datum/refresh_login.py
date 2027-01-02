"""refresh_login.py: which Snowflake login the nightly refresh uses (decisions d39 and d77).

On Railway it is the refresh's own login, datum_refresh_svc, which snowflake/34_refresh_login.sql makes. Two
variables of the service hold what it needs:
    DBT_ENV_SECRET_SNOWFLAKE_KEY    the private half of its key, on one line. dbt hides a variable with this
                                    beginning in everything it prints
    DATUM_SNOWFLAKE_ACCOUNT         the account's name

On the Mac neither is set. Then datum.refresh uses the "datum" connection of the Snowflake command-line program,
and dbt its own settings with the development tables, as before.

The own login builds the live tables, in the schemas that start with PROD_. The key is never printed and never
written to a file: dbt's settings, which go into a folder that is thrown away, only name the variable.
"""

import base64
import binascii
import os
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

KEY, ACCOUNT = "DBT_ENV_SECRET_SNOWFLAKE_KEY", "DATUM_SNOWFLAKE_ACCOUNT"
USER, ROLE, WAREHOUSE = "datum_refresh_svc", "DATUM_REFRESH", "DATUM_WH"     # snowflake/34_refresh_login.sql

DBT_SETTINGS = f"""\
datum:
  target: prod
  outputs:
    prod:
      type: snowflake
      account: "{{{{ env_var('{ACCOUNT}') | trim }}}}"
      user: {USER}
      private_key: "{{{{ env_var('{KEY}') }}}}"
      role: {ROLE}
      warehouse: {WAREHOUSE}
      database: DATUM
      schema: PROD
      threads: 4
"""


class LoginError(Exception):
    """The two variables don't fit together. The message never holds a value."""


def has_own_login(variables: Mapping[str, str] = os.environ) -> bool:
    """True on Railway. One variable without the other is a mistake, and must not fall back to another login."""
    given = [name for name in (KEY, ACCOUNT) if variables.get(name, "").strip()]
    if len(given) == 1:
        raise LoginError(f"{given[0]} is set and {KEY if given[0] == ACCOUNT else ACCOUNT} is not")
    return bool(given)


def connection_settings(variables: Mapping[str, str] = os.environ) -> dict:
    """What Snowflake's driver needs to connect."""
    if not has_own_login(variables):
        return {"connection_name": "datum", "role": "SYSADMIN", "warehouse": WAREHOUSE}
    try:
        key = base64.b64decode(variables[KEY].strip(), validate=True)
    except binascii.Error:
        raise LoginError(f"{KEY} is not a key on one line, as scripts/make_refresh_key.sh makes it") from None
    return {"account": variables[ACCOUNT].strip(), "user": USER, "private_key": key, "role": ROLE, "warehouse": WAREHOUSE}


@contextmanager
def dbt_options(variables: Mapping[str, str] = os.environ) -> Iterator[list[str]]:
    """What to add to a dbt command: the folder with the settings of the own login, or nothing."""
    if not has_own_login(variables):
        yield []
        return
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "profiles.yml").write_text(DBT_SETTINGS)
        yield ["--profiles-dir", folder, "--target", "prod"]
