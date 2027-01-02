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

import os
import re                                   # patterns for the lines of the Dockerfile and of the requirements files
import subprocess                           # a fresh Python, for the check of what an image must hold
import sys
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


@pytest.mark.parametrize("port", ["abc", "80 80", "-1", "0", "65536", "8000; rm -rf /", "8e3", "²", "８０００", "8000\n9000"])
# "²" and "８０００" (full-width digits) are digits to str.isdigit(): the first is an error to int(), and the second was read as port 8000.
# Both are refused since the review. The last was always refused, and it stays as a case of two ports on two lines.
def test_a_port_that_is_not_a_port_refuses_the_start_and_is_not_repeated(port, capsys):
    status, asked = started_with({"APP_ACCESS_CODE": CODE, "PORT": port})
    assert status == 1 and asked == []
    assert capsys.readouterr().err.strip() == "PORT is not a port number from 1 to 65535, so the app will not start."


def test_serve_hands_uvicorn_the_app_by_name_so_the_app_is_built_from_the_environment(monkeypatch):
    import uvicorn

    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **settings: calls.append((app, settings)))
    serve.serve(serve.Listen("0.0.0.0", 8123))
    assert calls == [("datum.web.app:app", {"host": "0.0.0.0", "port": 8123, "forwarded_allow_ips": "127.0.0.1,::1"})]   # the same name the Mac's start command gives Uvicorn
    # forwarded_allow_ips is given outright: a forwarded address is believed only when the request itself comes from this machine. Left
    # out, Uvicorn would read it from the environment variable FORWARDED_ALLOW_IPS, and a host that set that to * would let a visitor
    # who sends "X-Forwarded-For: 127.0.0.1" pass as this machine.


# --- The Dockerfile ---------------------------------------------------------------------------------------------

def dockerfile_instructions(text: str | None = None) -> list[str]:
    """The Dockerfile's instructions, comments removed, continued lines joined, and each instruction's first word in capitals.

    Docker reads `env` and `ENV` as the same instruction, so the first word is put in capitals here. A test that looked for
    "ENV" alone would not see `env APP_ACCESS_CODE=...`.
    """
    text = (ROOT / "Dockerfile").read_text() if text is None else text
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    joined = [" ".join(part.split()) for part in text.replace("\\\n", " ").splitlines() if part.strip()]
    return [" ".join([line.split()[0].upper()] + line.split()[1:]) for line in joined]


SECRET_NAMES = ("APP_ACCESS_CODE", "ANTHROPIC_API_KEY", "DATUM_PG_DSN", "DATABASE_URL", "APP_ALLOW_OTHER_MACHINES", "FORWARDED_ALLOW_IPS", "PASSWORD", "SECRET", "TOKEN", "KEY")


def test_the_image_holds_no_secret_and_does_not_open_the_app_to_other_machines_by_itself():
    lines = dockerfile_instructions()
    for line in lines:                                                    # EVERY instruction, a RUN line included: `RUN export APP_ACCESS_CODE=...` stays in the image's history
        for name in SECRET_NAMES:
            assert name not in line.upper(), (name, line)                 # a secret, or the switch that lets other machines in, arrives when the container starts
    settings = " ".join(line for line in lines if line.split()[0] in ("ENV", "ARG"))
    assert set(re.findall(r"(\w+)=", settings)) == {"PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED", "PYTHONPATH", "APP_HOST"}   # the four settings it does bake in
    assert not [line for line in lines if line.startswith("ARG")]
    assert [line for line in lines if line.startswith("RUN")] == ["RUN pip install --no-cache-dir -r requirements-app.txt",
                                                                   "RUN useradd --system --no-create-home datum"]   # the two commands the build runs, and no third that could write a setting into a file
    assert lines[-1] == 'CMD ["python", "-m", "datum.web.serve"]'         # the start command that refuses to start without a code
    assert not [line for line in lines if line.startswith("ENTRYPOINT")]  # nothing that runs before it or in its place
    # The checks above read the instruction's first word in any letter case. A Dockerfile written in lower case is read the same way.
    lowered = dockerfile_instructions("from python:3.12-slim\nenv APP_ALLOW_OTHER_MACHINES=yes\ncopy . .\nuser root\n")
    assert lowered == ["FROM python:3.12-slim", "ENV APP_ALLOW_OTHER_MACHINES=yes", "COPY . .", "USER root"]


def test_the_documented_way_to_run_the_image_on_the_mac_opens_it_to_this_machine_only_and_types_no_secret():
    # Rule W8: only the Mac itself can reach the app. `-p 8000:8000` would publish the port on every network the Mac is on, and with
    # APP_ALLOW_OTHER_MACHINES=yes, which a container needs, any machine on the same Wi-Fi would reach the access-code check over plain
    # http. So the run line in the Dockerfile's own comment publishes on 127.0.0.1. It also passes each secret by NAME (`-e NAME`,
    # which hands over the shell's value) and never as NAME=value, which the shell would save in its history file.
    comment = "\n".join(line for line in (ROOT / "Dockerfile").read_text().splitlines() if line.lstrip().startswith("#"))
    run_line = " ".join(re.search(r"docker run .*?datum-app", comment.replace("#", " "), flags=re.DOTALL).group(0).replace("\\", " ").split())
    published = re.findall(r"(?<!\S)(?:-p|--publish)[\s=]*(\S+)", run_line)                        # every port the line publishes, however the flag is written
    assert published == ["127.0.0.1:8000:8000"], published                                         # one port, and to this machine only
    assert not re.findall(r"(?<!\S)(-P|--publish-all|--network[\s=]+host|--net[\s=]+host)(?!\S)", run_line)   # and nothing that publishes every port, or shares the Mac's own network
    for name in ("APP_ACCESS_CODE", "DATUM_PG_DSN", "ANTHROPIC_API_KEY"):
        assert f"-e {name} " in run_line and f"{name}=" not in run_line, name
    assert "-e APP_ALLOW_OTHER_MACHINES=yes" in run_line                  # not a secret, and the container answers nobody without it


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


def gitignore_secrets() -> list[str]:
    """The patterns of .gitignore's "Secrets" block: every pattern from the line that begins "# Secrets" to the first blank line after it."""
    lines = (ROOT / ".gitignore").read_text().splitlines()
    start = next(at for at, line in enumerate(lines) if line.startswith("# Secrets"))
    block = []
    for line in lines[start + 1:]:
        if not line.strip():
            break
        if not line.startswith(("#", "!")):   # a comment, or the one exception for the offline dbt profile, which holds no credentials
            block.append(line.strip())
    return block


def in_any_folder(pattern: str) -> str:
    return "**/" + pattern


def test_the_ignore_file_keeps_the_data_and_every_secret_out_of_an_image():
    ignored = patterns(ROOT / ".dockerignore")
    for pattern in ("data/", ".git/", "tests/", ".DS_Store"):
        assert pattern in ignored, pattern
    # Whatever must stay out of git must stay out of an image. The list is READ from .gitignore's "Secrets" block, so a pattern
    # added there later fails this test until it is here too.
    secrets = gitignore_secrets()
    assert secrets == [".env", ".env.*", "*.p8", "*.pem", ".snowflake/", "profiles.yml"]   # the block as it is today. A new line there changes this list on purpose
    # A .dockerignore pattern matches at the top of the repo only, where a .gitignore pattern matches in every folder. src/ is copied
    # into the image, so each pattern must be here twice: as it is, and with **/ in front, which means "in any folder".
    for pattern in secrets + ["data/", ".DS_Store"]:
        assert pattern in ignored, pattern
        assert in_any_folder(pattern) in ignored, in_any_folder(pattern)
    assert not [pattern for pattern in ignored if pattern.startswith("!")]   # no exception that lets something back in
    for needed in ("src/", "src", "requirements-app.txt", "*.txt", "*"):
        assert needed not in ignored, needed                              # and it does not ignore the two things the Dockerfile copies


# --- requirements-app.txt ----------------------------------------------------------------------------------------------

def pins(path: Path) -> list[str]:
    return [match.group(0) for line in path.read_text().splitlines() if (match := re.match(r"^[A-Za-z0-9_.\-]+==[^\s#]+", line))]


def test_every_package_of_the_image_is_pinned_exactly_as_requirements_txt_pins_it():
    app, everything = pins(ROOT / "requirements-app.txt"), pins(ROOT / "requirements.txt")
    assert len(app) == 28 and len(set(app)) == 28
    assert set(app) <= set(everything), sorted(set(app) - set(everything))   # a version is chosen in one place only
    lines = [line for line in (ROOT / "requirements-app.txt").read_text().splitlines() if line.strip() and not line.startswith("#")]
    assert lines == app                                                   # nothing but exact pins: no range, no address, no option
    names = {pin.split("==")[0].lower() for pin in app}
    assert {"fastapi", "uvicorn", "jinja2", "python-multipart", "psycopg", "psycopg-binary", "anthropic", "pydantic", "python-dotenv"} <= names
    assert not names & {"pytest", "ruff", "playwright", "snowflake-connector-python", "dbt-core", "dbt-snowflake", "paramiko"}   # nothing the app does not serve with


# --- The public beta (decision d37, Dec 17, 2026) -------------------------------------------------------

def test_the_public_beta_starts_without_a_code_and_only_on_the_exact_word_yes():
    status, asked = started_with({"APP_PUBLIC": "yes", "APP_HOST": "0.0.0.0", "PORT": "8080"})
    assert status == 0 and asked == [serve.Listen("0.0.0.0", 8080)]
    for setting in ("Yes", "true", "1", " yes", ""):                      # a slip keeps the code, and with no code nothing starts
        assert started_with({"APP_PUBLIC": setting}) == (1, []), setting


def test_no_railway_file_names_one_recipe_for_both_services():
    """A railway.json at the root wins over each service's own settings: on Dec 24, 2026 it put the web app into the refresh service (Q134)."""
    assert not [name for name in ("railway.json", "railway.toml") if (ROOT / name).exists()]
    assert (ROOT / "Dockerfile").is_file()                                # the name Railway looks for when a service names no recipe: the app


# --- The refresh programs' image (decision d39) ---------------------------------------------------------

def test_the_refresh_image_holds_the_source_and_its_own_short_list_of_packages():
    lines = dockerfile_instructions((ROOT / "Dockerfile.refresh").read_text())
    assert lines == [
        "FROM python:3.12-slim",
        "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src",   # no secret, and no setting beside these three
        "WORKDIR /app",
        "ADD --checksum=sha256:f6effdfb84bc94348ff7295cd73b64530468571659f1a99ad2a85dc05886769d "
        "https://public.cdn.getdbt.com/fs/cli/fs-v2.0.12-x86_64-unknown-linux-gnu.tar.gz /tmp/dbt.tar.gz",     # one file, known by its sum
        "RUN tar -xzf /tmp/dbt.tar.gz -C /usr/local/bin dbt && rm /tmp/dbt.tar.gz",
        "COPY requirements-refresh.txt .",
        "RUN pip install --no-cache-dir -r requirements-refresh.txt",
        "RUN useradd --system --create-home datum",
        "COPY src/ src/",
        "COPY --chown=datum pipeline/ pipeline/",
        "USER datum",                                                     # not root when the program runs
        'CMD ["python", "-m", "datum.nightly", "look"]',                  # the one that changes nothing
    ]
    refresh = pins(ROOT / "requirements-refresh.txt")
    assert set(refresh) <= set(pins(ROOT / "requirements.txt"))           # a version is chosen in one place only
    assert [line for line in (ROOT / "requirements-refresh.txt").read_text().splitlines() if not line.startswith("#")] == refresh


def test_the_night_needs_no_package_that_its_image_lacks():
    """Starts the program's imports in a fresh Python that refuses every installed package the refresh image does not list."""
    listed = {pin.split("==")[0].lower() for pin in pins(ROOT / "requirements-refresh.txt")}
    code = f"""
import sys
from importlib.metadata import packages_distributions
owners = packages_distributions()
class OnlyListed:
    def find_spec(self, name, path=None, target=None):
        if any(owner.lower() not in {listed!r} for owner in owners.get(name, ())):
            raise ModuleNotFoundError(name)
sys.meta_path.insert(0, OnlyListed())
import datum.nightly, datum.source_visit, snowflake.connector
"""
    done = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
