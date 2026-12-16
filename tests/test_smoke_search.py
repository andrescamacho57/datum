"""Offline tests for scripts/smoke_search.sh, the check that is run after every restart of the app.

The script asks the running app for /healthz and then runs one extraction. Here both are
stand-ins, so no test reaches the network or needs a key (CLAUDE.md rule 4): the app is a tiny
server on this machine that answers /healthz, and `datum.extract` and `anthropic` are two fake
modules in a temporary folder, which the script is pointed at through its DATUM_SMOKE_* settings.
"""
import http.server
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "smoke_search.sh"

GOOD_REPLY = 'return {"business_name": "X", "city": "Y", "street": "", "is_specific": True}'
SHORT_REPLY = 'return {"business_name": "X", "city": "Y"}'
# What the SDK raises for a rejected key, as the script reads it: a class name, a status and the API's own error body.
# The message carries text shaped like a key, to prove that the script never prints one.
REJECTED_KEY = (
    "error = AuthenticationError('rejected')\n"
    "    error.status_code = 401\n"
    "    error.body = {'error': {'type': 'authentication_error', 'message': 'invalid x-api-key sk-ant-notarealkey123'}}\n"
    "    raise error"
)


def healthz_server(status: int) -> http.server.HTTPServer:
    """A server on a free port of this machine that answers every GET with the given status."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            self.end_headers()

        def log_message(self, *args):   # keep the test output quiet
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def app_up():
    server = healthz_server(200)
    yield server.server_address[1]
    server.shutdown()


def fake_src(folder: Path, extract_body: str, on_import: str = "") -> Path:
    """A stand-in for src/: an `anthropic` with a client class, and a `datum.extract` whose extract_fields runs the given body.

    `on_import` is a line that runs when datum.extract is imported, as the real one loads the settings file then.
    """
    (folder / "datum").mkdir()
    (folder / "datum" / "__init__.py").write_text("")
    (folder / "anthropic.py").write_text("class Anthropic:\n    pass\n")
    (folder / "datum" / "extract.py").write_text(
        f"import os\n\n{on_import}\n\n\n"
        "class AuthenticationError(Exception):\n    pass\n\n\n"
        f"def extract_fields(client, note):\n    {extract_body}\n"
    )
    return folder


def run(port: int, src: Path, own_key: bool = False) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ["PATH"], "DATUM_SMOKE_PORT": str(port), "DATUM_SMOKE_PYTHON": sys.executable, "DATUM_SMOKE_SRC": str(src)}
    if own_key:
        env["ANTHROPIC_API_KEY"] = "placeholder-not-a-key"
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)


def test_passes_when_the_app_answers_and_the_extraction_returns_its_fields(app_up, tmp_path):
    result = run(app_up, fake_src(tmp_path, GOOD_REPLY))
    assert result.returncode == 0
    assert result.stdout.startswith("The smoke check passed")


def test_fails_in_one_sentence_when_the_key_is_rejected_and_prints_no_key(app_up, tmp_path):
    result = run(app_up, fake_src(tmp_path, REJECTED_KEY))
    assert result.returncode == 1
    assert result.stdout.count("\n") == 1                      # one sentence, on one line
    assert "AuthenticationError (HTTP 401, authentication_error: invalid x-api-key [key])" in result.stdout
    assert "sk-ant" not in result.stdout + result.stderr
    assert "this terminal holds" not in result.stdout          # no key was in the environment, so no such claim


def test_says_so_when_the_terminal_holds_a_key_of_its_own(app_up, tmp_path):
    result = run(app_up, fake_src(tmp_path, REJECTED_KEY), own_key=True)
    assert result.returncode == 1
    assert "this terminal holds an ANTHROPIC_API_KEY of its own" in result.stdout
    assert "placeholder-not-a-key" not in result.stdout + result.stderr


def test_a_key_that_only_the_settings_file_gave_is_not_blamed_on_the_terminal(app_up, tmp_path):
    # The real datum.extract puts the settings file's key into the environment when it is imported.
    # The script has to look for the terminal's own key before that, or every failure would blame the terminal.
    loads_key = 'os.environ["ANTHROPIC_API_KEY"] = "placeholder-from-the-settings-file"'
    result = run(app_up, fake_src(tmp_path, REJECTED_KEY, on_import=loads_key))
    assert result.returncode == 1
    assert "AuthenticationError" in result.stdout
    assert "this terminal holds" not in result.stdout


def test_fails_when_the_reply_lacks_a_field(app_up, tmp_path):
    result = run(app_up, fake_src(tmp_path, SHORT_REPLY))
    assert result.returncode == 1
    assert "ValueError (the reply lacks street, is_specific)" in result.stdout


def test_fails_on_healthz_before_any_extraction_is_tried(tmp_path):
    server = healthz_server(503)
    try:
        # The extraction would pass, so only the /healthz check can be what fails here.
        # Importing the stand-in leaves a marker file, which shows whether the extraction was started at all.
        marker = tmp_path / "extraction_was_tried"
        result = run(server.server_address[1], fake_src(tmp_path, GOOD_REPLY, on_import=f"open({str(marker)!r}, 'w').close()"))
    finally:
        server.shutdown()
    assert result.returncode == 1
    assert "/healthz" in result.stdout and "answered 503 and not 200" in result.stdout
    assert not marker.exists()                                  # no call to the Claude API is paid for while the app is down


def test_fails_when_nothing_listens(tmp_path):
    with socket.socket() as probe:                              # find a free port, then close it again so that nothing answers there
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    result = run(port, fake_src(tmp_path, GOOD_REPLY))
    assert result.returncode == 1
    assert "answered 000 and not 200" in result.stdout
