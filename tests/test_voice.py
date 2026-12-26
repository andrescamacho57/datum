"""test_voice.py: runs static/voice.js, the microphone in the search box, against a stand-in page and a stand-in browser ear.

The script runs in Node (a program that runs JavaScript with no browser), with no network. GitHub's machine has
Node, so there a missing Node fails. On a machine without it these tests are skipped.

Run from ~/datum:  pytest tests/test_voice.py
"""

import json                                 # the steps go to Node, and what happened comes back, as JSON
import os                                   # whether this is GitHub's machine
import shutil                               # finds Node
import subprocess                           # runs it
import sys                                  # the import path
from pathlib import Path                    # where the script is

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:   # scripts/ is not a package, so its folder goes on the import path
    sys.path.insert(0, str(ROOT / "scripts"))

import preview_pages                        # noqa: E402  its SPOKEN table: what a browser hears, and what the box has to hold

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None and not os.environ.get("CI"), reason="Node is not installed")

# A page of five parts, a clock that moves only when a step says so, and an ear that hears what a step says.
PAGE = """
let now = 0, timers = [], ears = [], sent = 0, focused = 0;
const part = (extra) => Object.assign({on: {}, classes: new Set(), hidden: true, textContent: "",
  addEventListener(name, run) { (this.on[name] = this.on[name] || []).push(run); }, fire(name) { (this.on[name] || []).forEach((run) => run({})); },
  focus() { focused += 1; }, getAttribute(name) { return name; },
  classList: {toggle() {}, add() {}}}, extra);
const form = part({querySelector: () => part({}), submit() { sent += 1; }, requestSubmit() { sent += 1; }});
const box = part({value: "", maxLength: 500, form}), says = part({}), name = part({});
const mic = part({querySelector: () => name});
global.document = {querySelector: (which) => ({".mic": mic, "#note": box, ".heard": says})[which]};
global.window = part({isSecureContext: true, setTimeout(run, wait) { timers.push({run, at: now + wait}); return timers.length; }, clearTimeout(id) { if (timers[id - 1]) { timers[id - 1].run = null; } },
  SpeechRecognition: class { constructor() { ears.push(this); this.calls = []; } start() { this.calls.push("start"); this.onstart(); } stop() { this.calls.push("stop"); } abort() { this.calls.push("abort"); }}});
const steps = {
  tap() { mic.fire("click"); }, type(text) { box.value = text; box.fire("input"); }, send() { form.fire("submit"); }, leave() { window.fire("pagehide"); }, show() { window.fire("pageshow"); },
  hear(...pieces) { ears.at(-1).onresult({results: pieces.map((transcript) => [{transcript}])}); }, end() { ears.at(-1).onend(); },
  fail(error) { ears.at(-1).onerror({error}); ears.at(-1).onend(); },
  wait(ms) { const until = now + ms; for (;;) { const next = timers.filter((t) => t.run && t.at <= until).sort((a, b) => a.at - b.at)[0]; if (!next) { break; } now = next.at; const run = next.run; next.run = null; run(); } now = until; },
};
"""


def play(*steps):
    """Run the script, do these steps in order, and say what the page then holds."""
    script = (ROOT / "src" / "datum" / "web" / "static" / "voice.js").read_text()
    report = 'console.log(JSON.stringify({box: box.value, says: says.textContent, name: name.textContent, ears: ears.length, calls: ears.length ? ears.at(-1).calls : [], sent, focused, shown: !mic.hidden}));'
    code = f"{PAGE}\n{script}\nfor (const [step, ...given] of {json.dumps(steps)}) {{ steps[step](...given); }}\n{report}"
    done = subprocess.run([NODE or "node", "-e", code], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_a_zip_code_and_a_house_number_are_joined_and_a_names_own_numbers_are_left_alone():
    written = {spoken: play(["tap"], ["hear", spoken])["box"] for spoken in preview_pages.SPOKEN}
    assert written == preview_pages.SPOKEN and len(written) == 20


@pytest.mark.parametrize(("pieces", "box"), [
    (("Publix", "three two two five nine"), "Publix 32259"),                          # a pause between the name and the ZIP code
    (("Publix", "Publix Super", "Publix Super Markets"), "Publix Super Markets"),     # a phone that repeats itself
    (("Publix", "Publix", "Ocala", "Ocala"), "Publix Ocala"), (("Publix", "publix"), "publix"), (("", "Publix", ""), "Publix"),
])
def test_the_pieces_a_browser_gives_become_one_line_with_nothing_twice(pieces, box):
    assert play(["tap"], ["hear", *pieces])["box"] == box


def test_whoever_types_while_it_listens_keeps_what_they_typed_and_nothing_is_sent_or_focused():
    typed = play(["tap"], ["hear", "Colvers"], ["type", "Culvers"], ["hear", "Colvers 32223"], ["end"], ["wait", 30000])
    assert typed["box"] == "Culvers" and "abort" in typed["calls"] and typed["says"] == "" and typed["sent"] == typed["focused"] == 0


@pytest.mark.parametrize("leaving", ["send", "leave"])
def test_after_the_form_is_sent_or_the_page_is_left_nothing_heard_changes_the_box(leaving):
    assert play(["tap"], ["hear", "Publix"], [leaving], ["hear", "Something else"])["box"] == "Publix"


def test_it_stops_after_a_pause_and_never_starts_by_itself_or_presses_search():
    assert play(["tap"], ["hear", "Publix"], ["wait", 2100])["calls"] == ["start"]
    ended = play(["show"], ["tap"], ["hear", "Publix"], ["wait", 2200], ["end"], ["show"], ["wait", 60000])
    assert ended["calls"] == ["start", "stop"] and ended["ears"] == 1 and ended["sent"] == ended["focused"] == 0
    assert ended["says"] == "data-check" and ended["name"] == "data-start" and ended["shown"]
    assert play(["show"], ["wait", 60000])["ears"] == 0


def test_a_browser_that_never_stops_is_cut_off_even_when_it_keeps_on_hearing():
    noisy = [step for _ in range(11) for step in (["hear", "word"], ["wait", 2000])]
    cut = play(["tap"], *noisy, ["hear", "words after it was told to stop"], ["wait", 2000], ["hear", "too late"])
    assert cut["calls"] == ["start", "stop", "abort"] and cut["name"] == "data-start" and cut["box"] != "too late"


@pytest.mark.parametrize(("error", "says"), [("not-allowed", "data-blocked"), ("audio-capture", "data-blocked"), ("no-speech", "data-nothing"),
                                             ("network", "data-unable"), ("service-not-allowed", "data-unable"), ("aborted", "data-unable")])
def test_each_failure_has_its_own_sentence_and_leaves_what_was_typed(error, says):
    failed = play(["type", "Publix"], ["tap"], ["fail", error])
    assert (failed["says"], failed["box"], failed["name"]) == (says, "Publix", "data-start")
