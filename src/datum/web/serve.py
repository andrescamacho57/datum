"""serve.py: start the web app from settings in the environment, the way a container does (leg E2).

    python -m datum.web.serve

On the Mac the app is started with `uvicorn datum.web.app:app --host 127.0.0.1`, and that still
works. A container has no command line to type flags into: a host starts the image and passes it
settings as environment variables. This module is the image's start command. It reads the listen
address from the environment, checks the access code BEFORE anything listens, and hands over to
Uvicorn, the program that serves the app.

The settings, all read from the environment:

    APP_ACCESS_CODE            required, unless APP_PUBLIC is "yes". The code a visitor must give. With none, nothing starts (rule W8)
    APP_PUBLIC                 exactly "yes" opens the app to anyone with no access code: the public beta (decision d37,
                               Dec 17, 2026). Anything else keeps the code. datum.web.app reads it too
    APP_HOST                   the address to listen on. Default 127.0.0.1, which only this machine can reach.
                               The Dockerfile sets 0.0.0.0, because inside a container "this machine" is the container
    PORT                       the port to listen on. Default 8000. A host such as Railway sets it
    DATUM_PG_DSN               which Postgres to read. Default "dbname=datum_dev". A postgresql:// address works too.
                               datum.web.app reads it, not this module
    ANTHROPIC_API_KEY          the key for the extraction step. The Claude client reads it, not this module
    APP_ALLOW_OTHER_MACHINES   "yes" lets a request from another machine reach the access-code check. Anything else
                               refuses it with 403. datum.web.app reads it. A container needs it, because every
                               request to a container comes from another machine, and the image does NOT set it.
                               With "yes", a plain GET of /robots.txt also needs no access code (question Q43)
    APP_SEARCHES_PER_VISITOR   searches one network address may run in one window. Default 20
    APP_SEARCH_WINDOW_MINUTES  that window, in minutes. Default 10
    APP_MODEL_CALLS_PER_DAY    calls to the extraction step the whole app may make in one UTC day. Default 2000
    APP_CLIENT_IP_HEADER       the header the host's proxy puts the visitor's address in, X-Real-IP on Railway. Optional.
                               datum.web.limits reads these four, not this module

It fails closed, like the app itself (working rule W8 of docs/prompts/florida_master.md): a
missing access code, or a port that is not a number, stops the start with a message and the exit
status 1. It never falls back to a default code, and it never prints a code.
"""

import os                                   # the environment, where a host puts the settings
import sys                                  # the exit status, and the stream the refusal is written to
from collections.abc import Callable, Mapping   # the types of the environment and of the function that serves
from dataclasses import dataclass           # one small record for the listen address

DEFAULT_HOST = "127.0.0.1"                  # this machine only: the same default as the Mac's start command
DEFAULT_PORT = 8000
APP = "datum.web.app:app"                   # what Uvicorn serves: the thing called `app` in src/datum/web/app.py
TRUSTED_FORWARDERS = "127.0.0.1,::1"
# A proxy tells the app a visitor's address in a header, X-Forwarded-For, and Uvicorn believes that header only when the request
# itself comes from an address on this list. The list is this machine alone, which is Uvicorn's own default. It is given outright,
# because Uvicorn otherwise reads it from the environment variable FORWARDED_ALLOW_IPS, and a host that set that to * would let
# any visitor claim to be 127.0.0.1 and pass the gate's first check. The access code would still be asked for.


class SettingsError(RuntimeError):
    """A setting is missing or cannot be read, so the app will not start."""


@dataclass(frozen=True)
class Listen:
    host: str
    port: int


def access_code_is_set(environ: Mapping[str, str]) -> bool:
    """True when APP_ACCESS_CODE holds something other than spaces. The same rule as create_app() in datum.web.app."""
    return bool(environ.get("APP_ACCESS_CODE", "").strip())


def listen_settings(environ: Mapping[str, str]) -> Listen:
    """Where to listen, from APP_HOST and PORT. Raises SettingsError when the access code is missing or the port is not a port."""
    if not access_code_is_set(environ) and environ.get("APP_PUBLIC") != "yes":   # checked first, so that no other setting can make the app listen
                                                                                # without a code. Only the public beta's exact "yes" (decision d37) can
        raise SettingsError("APP_ACCESS_CODE is not set, so the app will not start. Set it and start again.")
    host = environ.get("APP_HOST", "").strip() or DEFAULT_HOST
    text = environ.get("PORT", "").strip() or str(DEFAULT_PORT)
    if not (text.isascii() and text.isdigit()) or not 1 <= int(text) <= 65535:   # isascii first: "²" is a digit to isdigit() and an error to int()
        raise SettingsError("PORT is not a port number from 1 to 65535, so the app will not start.")   # the value is not repeated: it is not ours to print
    return Listen(host, int(text))


def serve(listen: Listen) -> None:
    """Hand over to Uvicorn. It builds the app from the environment at once, so a start with a bad setting still fails at once."""
    import uvicorn                          # imported here, so the checks above run without it

    uvicorn.run(APP, host=listen.host, port=listen.port, forwarded_allow_ips=TRUSTED_FORWARDERS)


def main(environ: Mapping[str, str] = os.environ, run: Callable[[Listen], None] = serve) -> int:
    """Read the settings and serve. Returns the exit status: 1 when a setting refuses the start."""
    try:
        listen = listen_settings(environ)
    except SettingsError as error:
        print(error, file=sys.stderr)       # the fixed sentence above. It holds no setting's value
        return 1
    run(listen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
