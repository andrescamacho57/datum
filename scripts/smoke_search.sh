#!/usr/bin/env bash
# smoke_search.sh: after a restart, prove that the app is up AND that a search can run.
#
# Run it right after every start or restart, in the same environment as the app's own process:
#     bash scripts/smoke_search.sh        (exit 0 = both checks passed, 1 = one failed, with one sentence saying which)
# When the app was started detached (with nohup and &), that is the same shell, with the same
# `env ...` words in front of this command that stood in front of the start. An app started with
# `env -u ANTHROPIC_API_KEY` is checked with `env -u ANTHROPIC_API_KEY bash scripts/smoke_search.sh`.
# When the app runs in the foreground of a terminal tab, that is a second tab of the same terminal,
# as long as nothing was exported by hand in the first.
#
# Why it exists: the restarts of Dec 15 and Dec 16, 2026 checked /healthz (200) and / (401) and
# nothing else. Both answer without the extraction step, so the app looked healthy while every
# search answered "The search is unavailable right now". This script adds the missing check.
#
# What it checks:
#   1. GET http://127.0.0.1:8000/healthz answers 200: the app's process is running.
#   2. One extraction on a made-up note, built the way create_app_from_environment() in
#      src/datum/web/app.py builds it: import datum.extract, anthropic.Anthropic(), extract_fields().
#      This is one real call to the Claude API, on the model extract.py names.
#
# What it cannot see: check 2 runs in a process of its own, not inside the running app. It
# inherits the environment it is run in, which is why that has to match the app's. A key a shell
# already holds wins over the one in the settings file, because the settings file never replaces
# a variable that is already set. Run without that key, the check passes while an app that was
# started with it still fails. Run with it, the check fails while an app started without it works.
#
# Secrets: the script opens no settings file itself (importing datum.extract loads it, exactly as
# the app does) and prints no key: the API's own message is printed with anything that starts
# with "sk-" replaced by "[key]". The note is invented and names no company.

set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"

# The three overrides exist for tests/test_smoke_search.py, which runs this script offline against
# a stand-in server and a stand-in datum.extract. The host is never an override: the app listens on this machine only.
port="${DATUM_SMOKE_PORT:-8000}"
python="${DATUM_SMOKE_PYTHON:-$root/.venv/bin/python}"
src="${DATUM_SMOKE_SRC:-$root/src}"

# curl prints 000 as the status when nothing answers at all.
code="$(curl -s -o /dev/null -m 5 -w '%{http_code}' "http://127.0.0.1:$port/healthz")"
if [ "$code" != "200" ]; then
  echo "The smoke check failed: /healthz on 127.0.0.1:$port answered $code and not 200, so the app is not running there."
  exit 1
fi

if [ ! -x "$python" ]; then
  echo "The smoke check failed: there is no Python at $python, so the extraction could not be tried; run the script from the main checkout, which holds the virtual environment."
  exit 1
fi

# The quoted 'PY' keeps the shell from touching anything inside the Python text.
PYTHONPATH="$src" "$python" - <<'PY'
import os
import re
import sys

NOTE = "datum smoke check roofing, jacksonville"   # invented, and it goes to the extraction step only, never to the search
FIELDS = ("business_name", "city", "street", "is_specific")
own_key = "ANTHROPIC_API_KEY" in os.environ          # read BEFORE the import below, which loads the settings file


def clean(text: object) -> str:
    """One line, at most 200 characters, with anything that looks like a key replaced."""
    return re.sub(r"sk-[A-Za-z0-9_\-]+", "[key]", " ".join(str(text).split()))[:200]


try:
    import anthropic

    from datum.extract import extract_fields

    fields = extract_fields(anthropic.Anthropic(), NOTE)
    missing = [name for name in FIELDS if name not in fields]
    if missing:
        raise ValueError("the reply lacks " + ", ".join(missing))
except Exception as error:
    body = getattr(error, "body", None)
    api = body.get("error") if isinstance(body, dict) else None
    if isinstance(api, dict):                        # the Claude API answered with an error of its own
        detail = f"HTTP {getattr(error, 'status_code', None)}, {clean(api.get('type'))}: {clean(api.get('message'))}"
    else:
        detail = clean(error)
    inherited = (
        ", and this terminal holds an ANTHROPIC_API_KEY of its own, which an app started from it uses in place of the one in the settings file unless the start removed it with env -u"
        if own_key else ""
    )
    print(f"The smoke check failed: the extraction step raised {type(error).__name__} ({detail}), "
          f"so every search would answer that the search is unavailable{inherited}.")
    sys.exit(1)
PY
if [ $? -ne 0 ]; then
  exit 1
fi

echo "The smoke check passed: /healthz answered 200 and one extraction on a made-up note returned its four fields."
