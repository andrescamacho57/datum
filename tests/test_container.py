"""test_container.py: offline tests for what leg E2 added so the web app can run in a container.

    src/datum/web/serve.py   the image's start command: settings from the environment, and no start without an access code
    Dockerfile               the recipe for the image
    .dockerignore            what can never be sent into an image
    requirements-app.txt     the packages the image installs

No test builds an image or starts a server. Docker is not needed, and nothing leaves the machine
(CLAUDE.md rule 4). The files are read as text, and serve.py's functions are called with a
made-up environment and a stand-in for the function that serves.

Run from ~/datum:  pytest
"""

import re                                   # patterns for the lines of the Dockerfile and of the requirements files
from pathlib import Path                    # the repo's files

import pytest                               # the test runner

from datum.web import serve
from datum.web.app import create_app

ROOT = Path(__file__).resolve().parent.parent
CODE = "a-throwaway-code-for-tests"         # not a secret: it exists only inside this file


def started_with(environ: dict) -> tuple[int, list]:
    """Run serve.main with this environment and a stand-in for Uvicorn. Returns the exit status and what was asked to listen."""
    asked = []
    status = serve.main(environ, run=asked.append)
    return status, asked


# --- Rule W8 in a container: no access code, no start --------------------------------------------------

@pytest.mark.parametrize("environ", [
    {},                                                                   # nothing set at all
    {"APP_ACCESS_CODE": ""},                                              # set, and empty
    {"APP_ACCESS_CODE": "   "},                                           # only spaces, which create_app() refuses too
    {"APP_HOST": "0.0.0.0", "PORT": "8000", "APP_ALLOW_OTHER_MACHINES": "yes", "DATUM_PG_DSN": "dbname=datum_dev"},   # every other setting, and no code
    {"app_access_code": CODE},                                            # the wrong letter case is another variable
])
def test_with_no_access_code_nothing_is_asked_to_listen_and_the_exit_status_is_1(environ, capsys):
    status, asked = started_with(environ)
    assert status == 1 and asked == []                                    # the function that serves was never called
    said = capsys.readouterr()
    assert said.err.strip() == "APP_ACCESS_CODE is not set, so the app will not start. Set it and start again." and said.out == ""
    with pytest.raises(serve.SettingsError):
        serve.listen_settings(environ)


def test_the_start_command_and_the_app_refuse_the_same_codes():
    # serve.py checks the code before anything listens, and create_app() checks it again when the app is built. If the two rules
    # drifted apart, a code that serve.py lets through could still stop the app, or the other way round.
    for code in ("", " ", "\t\n", "x", CODE, " padded "):
        try:
            create_app(code, lambda note: {}, lambda: None)
            app_starts = True
        except RuntimeError:
            app_starts = False
        assert serve.access_code_is_set({"APP_ACCESS_CODE": code}) is app_starts, repr(code)


def test_the_access_code_is_never_printed(capsys):
    for environ in ({"APP_ACCESS_CODE": CODE}, {"APP_ACCESS_CODE": CODE, "PORT": "not-a-port-" + CODE}):
        started_with(environ)
        said = capsys.readouterr()
        assert CODE not in said.out and CODE not in said.err              # not on a good start, and not in the refusal of a bad port


# --- The listen address ---------------------------------------------------------------------------------------

def test_the_listen_address_comes_from_the_environment_and_defaults_to_this_machine_only():
    assert started_with({"APP_ACCESS_CODE": CODE}) == (0, [serve.Listen("127.0.0.1", 8000)])   # nothing set: only this machine can reach it
    assert started_with({"APP_ACCESS_CODE": CODE, "APP_HOST": "0.0.0.0", "PORT": "8123"}) == (0, [serve.Listen("0.0.0.0", 8123)])
    assert started_with({"APP_ACCESS_CODE": CODE, "APP_HOST": " ", "PORT": ""}) == (0, [serve.Listen("127.0.0.1", 8000)])   # an empty setting is no setting


@pytest.mark.parametrize("port", ["abc", "80 80", "-1", "0", "65536", "8000; rm -rf /", "8e3"])
def test_a_port_that_is_not_a_port_refuses_the_start_and_is_not_repeated(port, capsys):
    status, asked = started_with({"APP_ACCESS_CODE": CODE, "PORT": port})
    assert status == 1 and asked == []
    assert capsys.readouterr().err.strip() == "PORT is not a port number from 1 to 65535, so the app will not start."


def test_serve_hands_uvicorn_the_app_by_name_so_the_app_is_built_from_the_environment(monkeypatch):
    import uvicorn

    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **settings: calls.append((app, settings)))
    serve.serve(serve.Listen("0.0.0.0", 8123))
    assert calls == [("datum.web.app:app", {"host": "0.0.0.0", "port": 8123})]   # the same name the Mac's start command gives Uvicorn


# --- The Dockerfile ---------------------------------------------------------------------------------------------

def dockerfile_instructions() -> list[str]:
    """The Dockerfile's instructions, comments removed and continued lines joined."""
    text = "\n".join(line for line in (ROOT / "Dockerfile").read_text().splitlines() if not line.lstrip().startswith("#"))
    return [" ".join(part.split()) for part in text.replace("\\\n", " ").splitlines() if part.strip()]


def test_the_image_holds_no_secret_and_does_not_open_the_app_to_other_machines_by_itself():
    lines = dockerfile_instructions()
    settings = " ".join(line for line in lines if line.split()[0] in ("ENV", "ARG"))
    for name in ("APP_ACCESS_CODE", "ANTHROPIC_API_KEY", "DATUM_PG_DSN", "DATABASE_URL", "APP_ALLOW_OTHER_MACHINES", "PASSWORD", "SECRET", "TOKEN", "KEY"):
        assert name not in settings.upper(), name                         # a secret, or the switch that lets other machines in, arrives when the container starts
    assert set(re.findall(r"(\w+)=", settings)) == {"PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED", "PYTHONPATH", "APP_HOST"}   # the four settings it does bake in
    assert not [line for line in lines if line.startswith("ARG")]
    assert lines[-1] == 'CMD ["python", "-m", "datum.web.serve"]'         # the start command that refuses to start without a code
    assert not [line for line in lines if line.startswith("ENTRYPOINT")]  # nothing that runs before it or in its place


def test_the_image_copies_only_the_package_list_and_the_source_and_runs_as_an_ordinary_user():
    lines = dockerfile_instructions()
    copies = [line for line in lines if line.split()[0] in ("COPY", "ADD")]
    assert copies == ["COPY requirements-app.txt .", "COPY src/ src/"]    # no `COPY . .`, which would carry the whole folder in
    assert lines[0] == "FROM python:3.12-slim" and sum(line.startswith("FROM") for line in lines) == 1
    assert "RUN pip install --no-cache-dir -r requirements-app.txt" in lines
    users = [line for line in lines if line.startswith("USER")]
    assert users == ["USER datum"] and lines.index("USER datum") > lines.index("COPY src/ src/")   # not root when the app runs
    assert not re.findall(r"curl|wget|https?://", " ".join(lines))        # the build fetches nothing but the pinned packages


# --- .dockerignore --------------------------------------------------------------------------------------------------

def patterns(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")]


def test_the_ignore_file_keeps_the_data_and_every_secret_out_of_an_image():
    ignored = patterns(ROOT / ".dockerignore")
    for pattern in ("data/", ".env", ".env.*", "*.p8", "*.pem", ".snowflake/", "profiles.yml", "**/profiles.yml", ".git/", "tests/"):
        assert pattern in ignored, pattern
    # Every secrets pattern of .gitignore is here too: whatever must stay out of git must stay out of an image.
    git_ignored = patterns(ROOT / ".gitignore")
    secrets = [pattern for pattern in git_ignored if pattern in (".env", ".env.*", "*.p8", "*.pem", ".snowflake/", "profiles.yml")]
    assert len(secrets) == 6                                              # the six that .gitignore lists under "Secrets"
    assert set(secrets) <= set(ignored)
    assert not [pattern for pattern in ignored if pattern.startswith("!")]   # no exception that lets something back in
    for needed in ("src/", "src", "requirements-app.txt", "*.txt", "*"):
        assert needed not in ignored, needed                              # and it does not ignore the two things the Dockerfile copies


# --- requirements-app.txt ----------------------------------------------------------------------------------------------

def pins(path: Path) -> list[str]:
    return [match.group(0) for line in path.read_text().splitlines() if (match := re.match(r"^[A-Za-z0-9_.\-]+==[^\s#]+", line))]


def test_every_package_of_the_image_is_pinned_exactly_as_requirements_txt_pins_it():
    app, everything = pins(ROOT / "requirements-app.txt"), pins(ROOT / "requirements.txt")
    assert len(app) == 27 and len(set(app)) == 27
    assert set(app) <= set(everything), sorted(set(app) - set(everything))   # a version is chosen in one place only
    lines = [line for line in (ROOT / "requirements-app.txt").read_text().splitlines() if line.strip() and not line.startswith("#")]
    assert lines == app                                                   # nothing but exact pins: no range, no address, no option
    names = {pin.split("==")[0].lower() for pin in app}
    assert {"fastapi", "uvicorn", "jinja2", "python-multipart", "psycopg", "psycopg-binary", "anthropic", "pydantic", "python-dotenv"} <= names
    assert not names & {"pytest", "ruff", "playwright", "snowflake-connector-python", "dbt-core", "dbt-snowflake", "paramiko"}   # nothing the app does not serve with
