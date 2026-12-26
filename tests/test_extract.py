"""test_extract.py: offline tests for the command-line side of src/datum/extract.py.

What is under test: the lines of prompt v6 that a rule depends on, the place that code takes off the end of a
business name when the reply gives it twice (Dec 16, 2026), and the option that extracts ONLY the case ids
it is given and appends their rows (Phase D, leg D1). A row that is already in the output
file is what the evaluation scores, so the tests prove that it is neither rewritten nor paid
for twice. (From Phase D to leg G3 the rows of cases 1 to 10 were prompt v2's. Leg G3
extracted all 14 again with prompt v5, by Andres's brief, and the rule for the command stays.)

No call is made to the Claude API: the extraction step is a stand-in function. No secrets file
is read either. Importing extract.py normally loads the local secrets file into the environment,
so the fixture below swaps that loader for one that does nothing before it imports the module,
and it makes building a real API client an error.

Every case below is invented. Run from ~/datum:  pytest
"""

import csv                                  # writes the small files of cases and reads back what was appended
import hashlib                              # the fingerprint of the prompt's text
import importlib                            # imports the module under test by name, inside the fixture
import json                                 # reads a model's reply the way the step does, to compare
import sys                                  # the table of imported modules
import time                                 # how long an odd note takes

import pytest                               # the test runner


@pytest.fixture
def extract(monkeypatch):
    """The module src/datum/extract.py, imported without loading a secrets file and unable to build a real API client."""
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)   # the loader the module calls when it is imported
    monkeypatch.delitem(sys.modules, "datum.extract", raising=False)           # so the import below really runs the module's top level
    module = importlib.import_module("datum.extract")

    def no_client(*args, **kwargs):
        raise AssertionError("a test tried to build a real Claude API client")

    monkeypatch.setattr(module.anthropic, "Anthropic", no_client)
    yield module
    sys.modules.pop("datum.extract", None)                                     # the next test imports it afresh


def write_cases(path, cases):
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case_id", "case_group", "input_text"])
        writer.writerows(cases)


CASES = [("1", "g", "acme roofing jax"), ("2", "g", "best pools"), ("3", "g", "12 invented way"), ("4", "g", "coral electric")]
OLD_ROWS = ("case_id,input_text,business_name,city,street,is_specific,model\r\n"
            "1,acme roofing jax,Acme Roofing,Jacksonville,,True,an-older-model\r\n"
            "2,best pools,Best Pools,,,True,an-older-model\r\n")


def stand_in(handed):
    """An extraction step that records each note it is handed and answers with fixed fields."""
    def extract_one(note):
        handed.append(note)
        return {"business_name": "", "city": "", "street": note, "is_specific": False}
    return extract_one


PROMPT_V6_RULES = [
    # Each is a sentence, or the part of one, that a rule or a checked case depends on, copied from the prompt. Deleting or
    # reversing one in the prompt fails the test below with the rule's own words. The fingerprint in that test catches every
    # other edit, so the prompt cannot change without this list being looked at.
    "You extract search fields from a contractor's note about a commercial client in Florida.",
    "Return ONLY what the note says or clearly implies. Never invent a legal company name.",
    "Work in this order, because each field is what the fields before it left over.",
    # the city, decided before the name (question Q55 as leg G3 reworked it)
    "city: ONLY if the note contains a city name or a common nickname for one (jax -> Jacksonville).",
    "Take a place for a city only when you recognise it as a Florida city, town or community that a mailing address would name",
    "and only when it was typed after the name",
    '("zentriq plumbing ocala" -> city Ocala)',
    "Never take a city from a word that begins the business name or sits inside it",   # prompt v2's fix for the city invented from "surfside luxery homes"
    '("ocala breeze roofing" -> city is empty). Otherwise empty.',                     # the city's default: no guess
    # a county is a place (prompt v6, Dec 16, 2026: until then a county stayed in the name, and the search found no company)
    "A Florida county typed after the name is a place too, with the word county or without it, and so is St Johns or Saint Johns.",
    "It goes in city as it was typed",
    '("zentriq plumbing duval county" -> city Duval County, "zentriq plumbing in polk" -> city Polk, "zentriq plumbing st johns" -> city St Johns)',
    "Never turn a county into a city.",
    "A place you put in city is never repeated in business_name",
    'and neither is a word that only joins the name to it ("zentriq plumbing in polk" -> Zentriq Plumbing)',
    "A place you did not put in city, such as a neighborhood or a shopping center, stays in the business name where it was typed",
    "never drop a typed place",
    # the name
    "business_name: the name of the business, which is every other word that could be part of the name, with common abbreviations expanded",
    "(AC -> Air Conditioning, HVAC stays HVAC, mgmt -> Management, grp -> Group, bros -> Brothers).",
    'Keep ordinary words: business names are often plain phrases (e.g. "best little bakery" -> Best Little Bakery).',   # prompt v2's fix for "really good beer"
    "When unsure whether a word belongs to the name, keep it.",
    "Keep numbers and single letters too",
    "Fix obvious misspellings of ordinary words, but never change a word that may be the business's own invented spelling, and never split one typed word into two or join two into one.",
    'Leave out street names and filler words like "the guy" or "off".',
    # Andres's answer to question Q40, pending a lawyer (question Q91)
    "Never return a person's name as the business unless the note gives nothing else",
    '"dana reyes, she does drywall" return Drywall, and is_specific is false.',
    'A business that is named after a person ("reyes drywall") is a business name, and stays whole.',
    "For a note that is only an address, leave business_name empty.",
    # is_specific
    'is_specific: true if the note names a specific business; false if it only describes one (e.g. "the pool guy") and more details are needed to identify it.',
    "A short, plain or odd name is still a name: when the words could be a business name, answer true.",
]


def test_prompt_v6_holds_every_rule_a_search_depends_on(extract):
    prompt = " ".join(extract.SYSTEM_PROMPT.split())                      # the prompt as one line, so a sentence that wraps is still found
    for rule in PROMPT_V6_RULES:
        assert rule in prompt, rule
    # The street sentence is word for word what leg D1's brief gave, and it is a line of its own: nothing may follow it on that line.
    # The search by address reads the house number from the start of this field.
    assert ('1. street: the house number and the street exactly as typed (for example "8586 palm pwwy"), '
            "without correcting the spelling, else empty.") in extract.SYSTEM_PROMPT.splitlines()
    assert "a street or road if named" not in prompt                      # prompt v2's street line is gone
    assert "Leave out city names" not in prompt                           # and so is prompt v3's line, which dropped a typed place (question Q55)
    # The order the fields are worked out in is part of the prompt: the city is decided before the name.
    assert prompt.index("1. street:") < prompt.index("2. city:") < prompt.index("3. business_name:") < prompt.index("4. is_specific:")
    assert "shopping center or a county" not in prompt                    # prompt v5 kept a county in the business name
    # The whole text, to the letter. Prompt v6 is the text that was measured on Dec 16, 2026 against the gate of decision d31, and a
    # prompt that is edited is a prompt no gate has seen. Any edit changes this fingerprint: the change that makes one runs the gate,
    # and then writes the new number here. tests/fixtures/extract/note_place_replies.json records the same number.
    assert hashlib.sha256(extract.SYSTEM_PROMPT.encode()).hexdigest() == "7647f17dd01f489c9540e5da3fcec1fd3cd2697208bf6a2194650bea0b766b64"
    # The quick reading's prompt, as it was measured on Dec 25, 2026. The same holds for it.
    assert hashlib.sha256(extract.QUICK.prompt.encode()).hexdigest() == "945353c73758f3b731dab63ebcd7157654e696e74c8ce92a8217201f2a66b4bd"


def test_the_apps_model_is_the_one_that_read_the_committed_seed(extract):
    # The model is part of what the gate of leg G3 judged, as the prompt is: Haiku 5.5 read the 14 checked cases, and the
    # evaluation scores those rows. A switch of MODEL alone would leave the evaluation scoring another model's reading, so the
    # model is pinned here, and a leg that changes it runs its gate and extracts the seed again (question Q100).
    assert extract.MODEL == "claude-haiku-5-5"
    with extract.OUTPUT.open(newline="") as handle:
        models = [row["model"] for row in csv.DictReader(handle)]
    assert len(models) == 14 and set(models) == {extract.MODEL}


def test_only_the_cases_given_are_extracted_and_their_rows_are_appended(extract, tmp_path):
    test_set, output = tmp_path / "cases.csv", tmp_path / "extracted.csv"
    write_cases(test_set, CASES)
    output.write_bytes(OLD_ROWS.encode())
    handed = []
    added = extract.extract_cases(["3"], test_set, output, stand_in(handed), say=lambda line: None)
    assert added == 1 and handed == ["12 invented way"]                   # one call, for case 3 only. Cases 1, 2 and 4 cost nothing
    written = output.read_bytes().decode()
    assert written.startswith(OLD_ROWS)                                   # the rows that were there are unchanged, byte for byte
    assert written[len(OLD_ROWS):] == f"3,12 invented way,,,12 invented way,False,{extract.MODEL}\r\n"   # and one row follows them


def test_a_case_that_already_has_a_row_is_refused_before_any_call_is_made(extract, tmp_path):
    # A row in the output file stays as it is. Asking for one of them again must cost nothing and change nothing.
    test_set, output = tmp_path / "cases.csv", tmp_path / "extracted.csv"
    write_cases(test_set, CASES)
    output.write_bytes(OLD_ROWS.encode())
    handed = []
    with pytest.raises(ValueError, match="case 2 already has a row in extracted.csv"):
        extract.extract_cases(["3", "2"], test_set, output, stand_in(handed), say=lambda line: None)
    assert handed == [] and output.read_bytes().decode() == OLD_ROWS      # not even case 3, which was new, was extracted


def test_an_unknown_id_or_an_id_given_twice_is_refused_before_any_call_is_made(extract, tmp_path):
    test_set, output = tmp_path / "cases.csv", tmp_path / "extracted.csv"
    write_cases(test_set, CASES)
    handed = []
    with pytest.raises(ValueError, match="no case with id 9 in cases.csv"):
        extract.extract_cases(["3", "9"], test_set, output, stand_in(handed), say=lambda line: None)
    with pytest.raises(ValueError, match="case 3 was given more than once"):
        extract.extract_cases(["3", "4", "3"], test_set, output, stand_in(handed), say=lambda line: None)
    assert handed == [] and not output.exists()                           # nothing was called and no file was made


def test_a_new_output_file_starts_with_the_column_names(extract, tmp_path):
    # The draft cases are extracted into a file that does not exist yet (evals/draft_extracted.csv).
    test_set, output = tmp_path / "draft_cases.csv", tmp_path / "draft_extracted.csv"
    write_cases(test_set, CASES)
    extract.extract_cases(["4", "1"], test_set, output, stand_in([]), say=lambda line: None)
    with output.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["case_id"] for row in rows] == ["4", "1"]                 # in the order the ids were given
    assert list(rows[0]) == ["case_id", "input_text", "business_name", "city", "street", "is_specific", "model"]


def test_the_command_cannot_extract_a_whole_file_and_stops_before_it_builds_a_client(extract, capsys):
    # Until Phase D, running the command with nothing after it extracted every case and overwrote the output.
    with pytest.raises(SystemExit) as stopped:
        extract.main([])
    assert stopped.value.code == 2 and "--cases" in capsys.readouterr().err   # argparse's "this option is required", and no client was built


def test_cases_from_another_file_are_never_written_to_the_committed_seed_by_default(extract, tmp_path, capsys):
    # The security review of leg D1 found this slip: --test-set pointed at the draft file with --output left out would have
    # appended unchecked draft notes to pipeline/seeds/extracted_inputs.csv, which git tracks and the repo publishes.
    drafts = tmp_path / "draft_cases.csv"
    write_cases(drafts, CASES)
    before = extract.OUTPUT.read_bytes()
    with pytest.raises(SystemExit) as stopped:
        extract.main(["--test-set", str(drafts), "--cases", "3"])
    assert stopped.value.code == 2 and "--output must name the file to write to" in capsys.readouterr().err
    assert extract.OUTPUT.read_bytes() == before                         # the committed seed was not touched, and no client was built


# --- Leg G3: the call that forces no tool, the check of its reply, and the code fallback, which nothing calls ----------

class Block:
    """One content block of a reply, as the SDK hands it over: a kind, and the text when the kind is text."""
    def __init__(self, kind, text=""):
        self.type, self.text = kind, text


class Reply:
    def __init__(self, text=None, stop_reason="end_turn", blocks=None):
        self.stop_reason = stop_reason
        self.content = blocks if blocks is not None else ([] if text is None else [Block("text", text)])


class Client:
    """Stands where the Claude API client stands: it records what it was asked and answers with a fixed reply."""
    def __init__(self, reply):
        self.reply, self.asked, self.messages = reply, [], self

    def create(self, **request):
        self.asked.append(request)
        return self.reply


GOOD = '{"business_name": "Zebra Glass", "city": "Ocala", "street": "", "is_specific": true}'


def test_the_call_forces_no_tool_and_asks_for_a_reply_held_to_the_schema(extract):
    # Sonnet 5.5 answers a forced tool choice with an error, so a call that names one can run on Haiku only.
    client = Client(Reply(GOOD))
    assert extract.ask_model(client, "zebra glass ocala", extract.CAREFUL) == {"business_name": "Zebra Glass", "city": "Ocala", "street": "", "is_specific": True}
    (request,) = client.asked                                             # one call for one note
    assert "tool_choice" not in request and "tools" not in request
    assert request["output_config"]["format"] == {"type": "json_schema", "schema": extract.REPLY_SCHEMA}
    assert list(request["output_config"]["format"]["schema"]["properties"]) == ["business_name", "city", "street", "is_specific"]
    assert request["model"] == extract.MODEL and request["system"] == extract.SYSTEM_PROMPT
    assert request["max_tokens"] == extract.MAX_TOKENS >= 1000            # the model thinks before it answers, and a low cap would cut the reply short
    assert request["output_config"]["effort"] == extract.CAREFUL.effort == "medium"
    assert request["messages"] == [{"role": "user", "content": "zebra glass ocala"}]
    assert extract.REPLY_SCHEMA["additionalProperties"] is False and sorted(extract.REPLY_SCHEMA["required"]) == sorted(extract.FIELD_TYPES)


def test_a_thinking_block_before_the_text_is_passed_over(extract):
    reply = Reply(blocks=[Block("thinking"), Block("text", GOOD)])
    assert extract.read_reply(reply)["business_name"] == "Zebra Glass"


@pytest.mark.parametrize("reply, said", [
    (Reply(GOOD, stop_reason="refusal"), "stopped with refusal"),                      # the model declined
    (Reply(GOOD[:30], stop_reason="max_tokens"), "stopped with max_tokens"),           # the reply was cut short
    (Reply(GOOD, stop_reason="pause_turn"), "stopped before it returned the fields"),  # any other stop that is not a finished answer
    (Reply(GOOD, stop_reason="zebra glass ocala"), "stopped before it returned the fields"),   # and the stop reason itself is never quoted
    (Reply(blocks=[Block("thinking")]), "holds no text"),
    (Reply("zebra glass in ocala"), "is not JSON"),
    (Reply('["Zebra Glass", "Ocala"]'), "exactly the four fields"),                    # JSON, and not an object
    (Reply("null"), "exactly the four fields"),                                        # JSON's null is JSON, and not the four fields
    (Reply('{"business_name": "Zebra Glass", "city": "Ocala", "street": ""}'), "exactly the four fields"),   # a field missing
    (Reply(GOOD[:-1] + ', "owner": "x"}'), "exactly the four fields"),                 # a fifth field
    (Reply(GOOD.replace("true", '"true"')), "wrong kind of value in is_specific"),     # a text where True or False belongs
    (Reply(GOOD.replace("true", "1")), "wrong kind of value in is_specific"),          # a number is not a yes or a no
    (Reply(GOOD.replace('"Ocala"', "null")), "wrong kind of value in city"),
    (Reply(GOOD.replace('"Zebra Glass"', "7")), "wrong kind of value in business_name"),
])
def test_a_reply_that_breaks_the_schema_is_refused_in_code(extract, reply, said):
    with pytest.raises(ValueError, match=said) as refused:
        extract.read_reply(reply)
    assert "zebra" not in str(refused.value).lower() and "ocala" not in str(refused.value).lower()   # no message holds the reply or the note (rule W6)
    assert refused.value.__cause__ is None and refused.value.__context__ is None   # the JSON decoder's error holds the reply's text, so no error carries it along


def fields(business_name="", city="", street="", is_specific=False):
    return {"business_name": business_name, "city": city, "street": street, "is_specific": is_specific}


# The next two tests are of with_note_fallback() called directly. The extraction step does not call it (Andres's answer of Dec 12, 2026,
# question Q99), and the last test of this file pins that. These two keep the function's rules written down for the day it is decided.


@pytest.mark.parametrize("note, read, searched_as", [
    # 3. No name and no street: the words the model did not put in the city become the name.
    ("zq florida ocala", fields(city="Ocala"), "zq florida"),
    ("ZQ Florida, Ocala", fields(city="ocala"), "ZQ Florida,"),          # compared in capitals with punctuation aside, returned as typed
    ("brightnook awesome", fields(), "brightnook awesome"),
    ("brightnook awesome", fields(business_name="<unknown>"), "brightnook awesome"),   # a placeholder in angle brackets is no name
    ("brightnook awesome", fields(business_name=" -- "), "brightnook awesome"),        # nor is a name with no letter and no digit
    # 4. Every word went to the city, or what is left is not usable: the whole note becomes the name.
    ("port ocala 1", fields(city="Port Ocala"), "port ocala 1"),
    ("the ocala", fields(city="Ocala"), "the ocala"),
    # Three things the fallback cannot see, and one it decides by rule 4 (the note that is only a city). Each is pinned here so that
    # a change to it is a decision, and each is on the leg report's list.
    ("zq roofing jax", fields(city="Jacksonville"), "zq roofing jax"),   # a city the model wrote another way than it was typed stays in the name
    ("jordan invented ocala", fields(city="Ocala"), "jordan invented"),  # a person's name beside a city is searched (question Q99, and Q91 for the lawyer)
    ("ocala", fields(city="Ocala"), "ocala"),                            # a note that is only a city is searched as a name, by rule 4
    ("the tile guy", fields(), "the tile guy"),                          # a description the model returned with no name and no street is searched like a name
    ("the tile guy ocala", fields(city="Ocala"), "the tile guy"),        # with a city or without one: code cannot tell it from "zq florida ocala"
])
def test_with_no_name_and_no_street_the_notes_words_are_searched(extract, note, read, searched_as):
    from datum.search import search_kind
    out = extract.with_note_fallback(note, read)
    assert out == {**read, "business_name": searched_as, "is_specific": True}
    assert search_kind(out["business_name"], out["street"], out["is_specific"]) == "name"   # the app now searches where it asked


@pytest.mark.parametrize("note, read, kind", [
    ("zebra glass ocala", fields("Zebra Glass", "Ocala", is_specific=True), "name"),    # 1. a name came back
    ("the tile guy", fields("Tile"), "ask"),                                            # a name the model marked as a description: the app asks
    ("12 invented way ocala", fields(city="Ocala", street="12 invented way"), "address"),   # 2. a street with a house number: the address search
    ("12 parkway", fields(street="12 parkway"), "ask"),                                 # 2. a house number with nothing to compare: the question stays
    # 2. A street with no house number. The model read a place, so the note is asked about and never searched by name (rule S7,
    # acceptance test A2: a description never shows a company).
    ("the tile guy off invented track rd", fields(street="invented track rd"), "ask"),
    ("4th st south", fields(street="4th st south"), "ask"),
    ("zq works off invented rd", fields(street="invented rd"), "ask"),
    ("zq works ocala off invented rd", fields(city="Ocala", street="invented rd"), "ask"),
    ("12 & the", fields(), "ask"),                                                      # 5. no usable word in the note
    ("1 2 3", fields(city=""), "ask"),
    ("", fields(), "ask"),
])
def test_the_fallback_leaves_every_other_reply_alone(extract, note, read, kind):
    from datum.search import search_kind
    assert extract.with_note_fallback(note, read) is read
    assert search_kind(read["business_name"], read["street"], read["is_specific"]) == kind   # and the app does with it what it did before


@pytest.mark.parametrize("note, reply", [
    ("zq florida ocala", '{"business_name": "", "city": "Ocala", "street": "", "is_specific": false}'),      # the fallback would search "zq florida"
    ("jordan invented ocala", '{"business_name": "", "city": "Ocala", "street": "", "is_specific": false}'),  # and here a person's name
    ("brightnook awesome", '{"business_name": "<unknown>", "city": "", "street": "", "is_specific": false}'),
])
def test_the_extraction_step_is_the_call_alone_and_the_notes_words_never_become_the_name(extract, note, reply):
    # Andres left the code fallback out for launch on Dec 12, 2026 (question Q99: rule W6, and the lawyer). This fails the day
    # extract_fields() calls with_note_fallback() again, so turning the fallback on is a decision and not a side effect.
    from datum.search import search_kind
    client = Client(Reply(reply))
    out = extract.extract_fields(client, note)                            # both readings say the same here
    assert out == {**json.loads(reply), "zip_code": "", "name_with_zip": "", "unit": ""}                   # the model's reply as it came: no word of the note was added
    assert extract.with_note_fallback(note, out) != out                   # and the fallback would have changed it, so the line above can fail
    assert search_kind(out["business_name"], out["street"], out["is_specific"]) == "ask"   # the app asks for more details, as it does on main


# --- Dec 25, 2026: a quick reading, and a careful one when code can see that the quick one may not be enough ----------

class TwoReplies(Client):
    """Answers the quick reading with the first reply and the careful one with the second."""
    def create(self, **request):
        super().create(**request)
        return self.reply[len(self.asked) - 1]


def reply_with(**read):
    return Reply(json.dumps(fields(**{"is_specific": True, **read})))


def test_a_good_quick_reading_is_the_only_one(extract):
    # Fails if every note is read twice, or if the quick reading is asked for with the careful one's settings, which takes twice as long.
    client = TwoReplies([reply_with(business_name="Zebra Glass", city="Ocala")])
    asked_the_cap = []
    read = extract.extract_fields(client, "zebra glass ocala", may_ask_again=lambda: asked_the_cap.append(1) or True)
    assert read["business_name"] == "Zebra Glass" and asked_the_cap == []   # and a second call that isn't made is not counted
    (request,) = client.asked
    assert request["system"] == extract.QUICK.prompt and request["output_config"]["effort"] == "low"
    assert list(request["output_config"]["format"]["schema"]["properties"]) == ["street", "city", "business_name", "is_specific"]


@pytest.mark.parametrize("note, quick", [
    ("zebra 1123", reply_with(business_name="Zebra")),                                                        # a number is gone
    ("le quill 171 24th ave ne ocala", reply_with(street="171 24th ave ne", city="Ocala", is_specific=False)),   # the name is gone
    ("bright zebra 34470", reply_with(business_name="Bright")),                                               # a word is gone, beside a ZIP code that belongs in no field
    ("we fly zebra", reply_with(is_specific=False)),                                                          # nothing to search: the page would ask
    ("the painter", reply_with(business_name="Painter", is_specific=False)),                                  # no word is gone, and the page would ask all the same
    ("a & b zebra tampa", reply_with(business_name="A & B Zebra")),                                           # the town is gone, and the single letters don't vouch for it
    ("zebra 12 1123", reply_with(business_name="Zebra 1235")),                                                # a number can't be another one with the same first digit
    ("zebra glass ocala", Reply(GOOD[:30], stop_reason="max_tokens")),                                        # a reply that is refused
])
def test_a_quick_reading_that_is_not_enough_is_followed_by_the_careful_one(extract, note, quick):
    careful = reply_with(business_name="Careful Zebra")
    client = TwoReplies([quick, careful])
    assert extract.extract_fields(client, note)["business_name"] == "Careful Zebra"
    assert [request["system"] for request in client.asked] == [extract.QUICK.prompt, extract.SYSTEM_PROMPT]
    assert [request["messages"][0]["content"] for request in client.asked] == [note, note]


@pytest.mark.parametrize("note, read", [
    ("zebra ac jax", fields("Zebra Air Conditioning", "Jacksonville")),                    # short forms written out
    ("zebra hoa 34470", {**fields("Zebra Homeowners Association"), "zip_code": "34470"}),
    ("the zebra guy off quill rd", fields("Zebra", street="quill rd")),                    # words around a name
    ("zebra holdngs & suplies st pete", fields("Zebra Holdings & Supplies", "St Petersburg")),   # slips corrected
    ("zebra 12 quill rd #8 ocala", {**fields("Zebra", "Ocala", "12 quill rd"), "unit": "#8"}),
    ("ft lauderdale zebra's", fields("Fort Lauderdale Zebra's")),
    ("", fields()),
])
def test_a_word_that_came_back_another_way_is_not_left_out(extract, note, read):
    # Fails if ordinary notes are read twice, which would take back most of the time saved.
    assert not extract.leaves_a_word_out(note, {"unit": "", "zip_code": "", **read})


def test_a_failed_request_is_not_followed_by_a_second_reading(extract):
    # Fails if an outage makes the app ask twice as often. The client has tried a failed request again already.
    class Down(Client):
        def create(self, **request):
            super().create(**request)
            raise ConnectionError
    client = Down(None)
    with pytest.raises(ConnectionError):
        extract.extract_fields(client, "zebra glass ocala")
    assert len(client.asked) == 1


def test_the_careful_reading_counts_against_the_days_allowance(extract):
    # Fails if a note can cost a call that the daily cap never sees. With none left, a quick reading stands, and one that was refused stays refused.
    client = TwoReplies([reply_with(business_name="Zebra")])
    assert extract.extract_fields(client, "zebra 1123", may_ask_again=lambda: False)["business_name"] == "Zebra" and len(client.asked) == 1
    with pytest.raises(ValueError, match="no call is left for a careful one"):
        extract.extract_fields(TwoReplies([Reply(GOOD[:30], stop_reason="max_tokens")]), "zebra 1123", may_ask_again=lambda: False)


# --- Dec 16, 2026: a place the reply gives twice, and the six lookups that were dead ends in the live app -------------

@pytest.mark.parametrize("read, name", [
    # The shape of the live reply of Dec 16, 2026: the city is in the city field AND still ends the business name.
    (fields("Brightnook Super Markets Lakeland", "Lakeland", is_specific=True), "Brightnook Super Markets"),
    (fields("Zentriq Roofing Duval County", "Duval County", is_specific=True), "Zentriq Roofing"),
    (fields("Zentriq Roofing Duval County", "Duval", is_specific=True), "Zentriq Roofing"),         # COUNTY on one side only
    (fields("Zentriq Roofing Duval", "Duval County", is_specific=True), "Zentriq Roofing"),
    (fields("Zentriq Roofing In Duval County", "Duval County", is_specific=True), "Zentriq Roofing"),   # the joining word goes with the place
    (fields("Harbor 9 Plumbing LLC St. Johns", "saint johns", is_specific=True), "Harbor 9 Plumbing LLC"),   # ST, ST. and SAINT are one word
    (fields("Quillon Tile Miami-Dade", "miami dade", is_specific=True), "Quillon Tile"),             # punctuation is read as a space
    (fields("Check In Ocala", "Ocala", is_specific=True), "Check"),                                   # a known cost: IN goes with the place it stands before
])
def test_a_place_the_reply_also_gives_as_the_city_leaves_the_end_of_the_name(extract, read, name):
    assert extract.place_out_of_name(read) == {**read, "business_name": name}


@pytest.mark.parametrize("read", [
    fields("Zentriq Roofing", "Duval County", is_specific=True),          # nothing is repeated
    fields("Zentriq Roofing Duval County", "", is_specific=True),         # no city came back: code does not decide what a place is
    fields("Ocala Breeze Roofing", "Ocala", is_specific=True),            # a place that BEGINS the name stays (rule S14 reads it there)
    fields("Zentriq Ocala Roofing", "Ocala", is_specific=True),           # and so does one inside it
    fields("Ocala", "Ocala", is_specific=True),                           # the name is never emptied
    fields("Lake Buena Vista", "Lake Buena Vista", is_specific=True),
    fields("In Ocala", "Ocala", is_specific=True),                        # nor cut down to a joining word
    fields("The Ocala", "Ocala", is_specific=True),                       # or to a word the search leaves out
    fields("Zentriq Plug In", "Ocala", is_specific=True),                 # IN at the end of a name with no place behind it stays
    fields("Lake County", "County", is_specific=True),                    # the word COUNTY alone is no place
    fields("Zentriq Roofing Polk", "Duval County", is_specific=True),     # another place
    fields("", "Ocala", street="12 invented way"),                        # no name at all
])
def test_every_other_reply_is_left_as_it_came(extract, read):
    assert extract.place_out_of_name(read) is read


def test_only_the_last_words_of_a_long_name_are_compared(extract, monkeypatch):
    # The security pass of Dec 16, 2026: the first version keyed every ending of the name, which is quadratic work on a long reply.
    calls = []
    real = extract.city_key
    monkeypatch.setattr(extract, "city_key", lambda text: calls.append(text) or real(text))
    read = fields(" ".join(["a"] * 5000) + " Duval County", "Duval County", is_specific=True)
    assert extract.place_out_of_name(read)["business_name"] == " ".join(["a"] * 5000)
    assert len(calls) <= 5                                                # the city once, and at most three endings of the name


def test_the_extraction_step_takes_a_repeated_place_off_the_name(extract):
    client = Client(Reply('{"business_name": "Brightnook Super Markets Lakeland", "city": "Lakeland", "street": "", "is_specific": true}'))
    assert extract.extract_fields(client, "brightnook super markets lakeland") == {**fields("Brightnook Super Markets", "Lakeland", is_specific=True), "zip_code": "", "name_with_zip": "", "unit": ""}
    assert len(client.asked) == 1


def note_place_replies():
    """The six real replies of tests/fixtures/extract/note_place_replies.json, each with the fields the step must hand on and the company the search then lists first."""
    from pathlib import Path
    saved = json.loads((Path(__file__).parent / "fixtures" / "extract" / "note_place_replies.json").read_text())
    expected = {
        "zentriq roofing duval county": ("Zentriq Roofing", "Duval County", "ZENTRIQ ROOFING LLC"),
        "zentriq roofing in duval county": ("Zentriq Roofing", "Duval County", "ZENTRIQ ROOFING LLC"),
        "zentriq roofing duval": ("Zentriq Roofing", "Duval", "ZENTRIQ ROOFING LLC"),
        "harbor 9 plumbing llc st johns": ("Harbor 9 Plumbing LLC", "st johns", "HARBOR 9 PLUMBING LLC"),
        "brightnook super markets lakeland": ("Brightnook Super Markets", "Lakeland", "BRIGHTNOOK SUPER MARKETS, INC."),
        # The sixth is NOT fixed, and this pins it: the reading is right, and the company meant, whose registered word is one
        # letter longer than the typed one, stands below a namesake that holds the typed word exactly (question Q114).
        "veskel jacksonvile": ("Veskel", "Jacksonville", "VESKEL SOLUTIONS LLC"),
    }
    assert [row["note"] for row in saved["replies"]] == list(expected)
    return saved, [(row, *expected[row["note"]]) for row in saved["replies"]]


def test_five_dead_ends_of_dec_16_are_read_with_the_place_out_of_the_name_and_the_sixth_is_pinned_as_it_is(extract):
    from datetime import date, datetime, timezone
    from datum.search import Company, FakeBackend, name_key, search_kind, search_pool

    def company(number, name, city):
        return Company(number, name, name_key(name), "A", "FLAL", date(2020, 1, 2), "1 INVENTED WAY", city, "FL", "32099", date(2026, 10, 1),
                       "https://example.test/company/" + number, datetime(2026, 10, 2, tzinfo=timezone.utc), False)

    # Invented companies. A reading that left the place in the name fails the line that compares the fields, and then finds no
    # name that holds every typed word (the last line). A reading that DROPPED the place fails the line that compares the fields
    # too. Only the St Johns case also needs the place for the order: its namesake has the same name in another city.
    backend = FakeBackend([
        company("T00000000011", "ZENTRIQ ROOF REPAIR INC", "OCALA"), company("T00000000012", "ZENTRIQ ROOFING LLC", "JACKSONVILLE"),
        company("T00000000021", "HARBOR 9 PLUMBING LLC", "MIAMI"), company("T00000000022", "HARBOR 9 PLUMBING LLC", "SAINT JOHNS"),
        company("T00000000031", "BRIGHTNOOK SUPER MARKETS, INC.", "LAKELAND"), company("T00000000032", "BRIGHTNOOK MARKETS OF TAMPA LLC", "TAMPA"),
        company("T00000000041", "THE VESKELL COMPANY", "JACKSONVILLE"), company("T00000000042", "VESKEL SOLUTIONS LLC", "OCALA"),
    ])
    saved, replies = note_place_replies()
    assert saved["model"] == extract.MODEL and saved["effort"] == extract.CAREFUL.effort
    assert saved["prompt_sha256"] == hashlib.sha256(extract.SYSTEM_PROMPT.encode()).hexdigest()   # the replies are this prompt's: a prompt change captures them again
    for row, name, place, company_name in replies:
        out = extract.fields_of(row["note"], extract.read_reply(Reply(row["reply_text"], stop_reason=row["stop_reason"])))
        assert out == {**fields(name, place, is_specific=True), "zip_code": "", "name_with_zip": "", "unit": ""}, row["note"]
        place_words = set(name_key(place).split()) | {"COUNTY", "IN"}
        assert not place_words & set(name_key(out["business_name"]).split()), row["note"]      # no word of the place, and no joining word, is left in the name
        assert search_kind(out["business_name"], out["street"], out["is_specific"]) == "name"
        pool = search_pool(backend, out["business_name"], out["city"])
        assert pool[0].company.entity_name == company_name and pool[0].every_word, row["note"]
        if row["note"] == "harbor 9 plumbing llc st johns":
            assert pool[0].company.document_number == "T00000000022"      # the one in SAINT JOHNS, above its namesake in MIAMI: the place decided the order
    meant = [found for found in pool if found.company.entity_name == "THE VESKELL COMPANY"]   # the pool of the sixth note, the last of the loop
    assert len(meant) == 1 and not meant[0].every_word and pool.index(meant[0]) > 0         # in the pool, and not first: question Q114
    # The same search on the reading the live app made on Dec 16 finds no name that holds every typed word: that is the dead end.
    assert not any(found.every_word for found in search_pool(backend, "Zentriq Roofing Duval County", ""))


# --- Dec 24, 2026: a typed ZIP code (question Q105) -----------------------------------------------------------------

@pytest.mark.parametrize("note, street, zip_code", [
    ("zentriq roofing 32259", "", "32259"),
    ("32259 zentriq roofing", "", "32259"),
    ("Zentriq Roofing, 12 Invented Way, Jacksonville, FL 32223-1234.", "12 Invented Way", "32223"),    # the four more digits of a ZIP+4 are not kept
    ("zentriq roofing jax,32223", "", "32223"),
    ("zentriq roofing 32000 34999", "", ""),                              # two codes: no guess about which one is meant
    ("zentriq roofing 32259, zip 32259", "", "32259"),                    # one code, typed twice
    ("33101 invented rd miami", "33101 invented rd", ""),                 # the house number of the street the model read
    ("33101 invented rd miami 33130", "33101 Invented Rd", "33130"),
    ("33101 invented rd miami 33101", "33101 invented rd", "33101"),      # the house number is passed over once, and the ZIP code after it counts
    ("zentriq roofing 31999", "", ""), ("zentriq roofing 35000", "", ""), # the two numbers beside the range
    ("zentriq roofing 10011", "", ""),                                    # another state's
    ("zentriq roofing 3225", "", ""), ("zentriq roofing 322590", "", ""),
    ("zentriq roofing 904-32259", "", ""), ("zentriq roofing 32259-12", "", ""), ("zentriq roofing 32259-12345", "", ""),
    ("zentriq roofing #32259", "", ""), ("zentriq roofing $32259", "", ""), ("zentriq roofing A32259", "", ""), ("zentriq roofing 32259B", "", ""),
    ("zentriq roofing # 32259", "", ""), ("zentriq roofing owes $ 33000", "", ""), ("zentriq roofing owes 33000.50", "", ""), ("zentriq roofing owes 33000,50", "", ""),
    ("zentriq roofing 32259.", "", "32259"), ("zentriq roofing 32259, miami", "", "32259"),              # a full stop or a comma ends a sentence, not a number
    ("zentriq roofing PO Box 33101 miami", "", ""), ("zentriq roofing P.O. Box 33101, Miami FL 33131", "", "33131"),     # a box is numbered, and does not hide the ZIP code
    ("zentriq roofing suite 33101", "", ""), ("zentriq roofing ste 33101", "", ""), ("zentriq roofing unit 33101", "", ""),
    ("zentriq roofing apt 33101", "", ""), ("zentriq roofing lot 33101", "", ""), 
    ("zentriq roofing apartment 33101", "", ""), ("zentriq roofing apt. 33101", "", ""), ("zentriq roofing ste. #33101", "", ""), ("zentriq roofing suite   33101", "", ""),
    ("zentriq parking lot, 33101", "", "33101"), ("zentriq roofing box 33101, miami 33101", "Box 33101", "33101"),   # a comma ends the lot, and a box is no house number
    ("zentriq mailbox 33101", "", "33101"), ("zentriq waste 33101", "", "33101"), ("zentriq ensuite 33101", "", "33101"),               # none of these is one of those words
    ("zentriq preunit 33101", "", "33101"), ("zentriq rapt 33101", "", "33101"), ("zentriq pilot 33101", "", "33101"), ("zentriq units 33101", "", "33101"),
    ("zentriq roofing 12 invented rd 33101", "12 invented rd 33101", "33101"),                          # a ZIP code at the end of the street the model read is no house number
    ("33101b invented rd", "33101 invented rd", ""),                      # the street begins with a number that the note holds only inside a longer one
    ("zentriq roofing", "", ""), ("", "", ""),
])
def test_a_typed_florida_zip_code_is_read_by_plain_code(extract, note, street, zip_code):
    assert extract.typed_zip_code(note, street) == zip_code


@pytest.mark.parametrize("text, kept", [
    ("Zentriq Roofing 32259", "Zentriq Roofing"), ("Jacksonville, FL 32259", "Jacksonville, FL"), ("Zentriq Roofing, 32259-1234 ", "Zentriq Roofing"),
    ("32259", "32259"), ("The 32259", "The 32259"),                       # never cut down to nothing the search can use
    ("Zentriq 32259 Roofing", "Zentriq 32259 Roofing"), ("Zentriq 132259", "Zentriq 132259"), ("Zentriq Roofing 32258", "Zentriq Roofing 32258"), ("", ""),
])
def test_the_typed_zip_code_leaves_the_end_of_a_field_and_nothing_else(extract, text, kept):
    assert extract.zip_code_off_the_end(text, "32259") == kept
    assert extract.zip_code_off_the_end(text, "") == text                 # no ZIP code was typed: nothing changes


def test_the_extraction_step_hands_on_the_zip_code_and_takes_it_out_of_the_other_fields(extract):
    from datum.models import read_extracted
    client = Client(Reply('{"business_name": "Zentriq Roofing Ocala 34470", "city": "Ocala 34470", "street": "", "is_specific": true}'))
    out = extract.extract_fields(client, "zentriq roofing ocala 34470")
    assert out == {**fields("Zentriq Roofing", "Ocala", is_specific=True), "zip_code": "34470", "name_with_zip": "Zentriq Roofing Ocala 34470", "unit": ""}   # the ZIP code goes first, so the place behind it is found too
    assert (read_extracted(out).zip_code, read_extracted(out).name_with_zip) == ("34470", "Zentriq Roofing Ocala 34470") and len(client.asked) == 1


def test_the_extraction_step_passes_over_the_house_number_of_the_street_and_cleans_the_street(extract):
    client = Client(Reply('{"business_name": "Zentriq Roofing", "city": "Miami", "street": "33101 Invented Rd", "is_specific": true}'))
    assert extract.extract_fields(client, "zentriq roofing 33101 invented rd miami")["zip_code"] == ""
    client = Client(Reply('{"business_name": "Zentriq Roofing", "city": "", "street": "12 Invented Rd 33101", "is_specific": true}'))
    out = extract.extract_fields(client, "zentriq roofing 12 invented rd 33101")
    assert (out["street"], out["zip_code"], out["name_with_zip"]) == ("12 Invented Rd", "33101", "")   # the number was not in the name


@pytest.mark.parametrize("note, street, name, unit", [
    ("Claire Lane Center, 11112 San Jose Blvd #8, Jacksonville, FL 32223", "11112 San Jose Blvd", "Claire Lane Center", "#8"),   # Andres's note of Dec 23, 2026
    ("11112 san jose blvd, suite 8 jacksonville", "11112 San Jose Blvd", "", "suite 8"), ("12 invented rd # 8", "12 invented rd", "", "# 8"),
    ("12 invented rd ste. #200-b miami", "12 invented rd", "", "ste. #200-b"), ("12 invented  rd\nunit b miami", "12 invented rd", "", "unit b"), ("12 invented rd unit a, miami", "12 invented rd", "", "unit a"),
    ("12 invented rd bldg 4, miami", "12 invented rd", "", ""), ("12 invented rd, building 4, suite 200, miami", "12 invented rd", "", "suite 200"), ("12 invented rd building b #7", "12 invented rd", "", "#7"),
    ("12 invented rd #1, miami", "12 invented rd", "", "#1"), ("12 invented rd suite 1 miami", "12 invented rd", "", "suite 1"), ("12 invented rd #12 miami", "12 invented rd", "", "#12"),
    # What the street holds already, and a bare number, which says nothing of what it counts.
    ("12 invented rd #8 miami", "12 invented rd #8", "", ""), ("12 invented rd miami 33101", "12 invented rd", "", ""), ("12 invented rd 8 miami", "12 invented rd", "", ""),
    # Ordinary words.
    ("12 invented rd building 3 decks", "12 invented rd", "", ""), ("12 invented rd building a deck", "12 invented rd", "", ""), ("12 invented rd unit is empty", "12 invented rd", "", ""),
    ("12 invented rd unit i think", "12 invented rd", "", ""), ("12 invented rd apt a few doors down", "12 invented rd", "", ""), ("12 invented rd #1 roofer in town", "12 invented rd", "", ""),
    ("12 invented rd building #4 miami", "12 invented rd", "", ""), ("12 invented rd building #3 decks", "12 invented rd", "", ""), ("12 invented rd suite 2nd floor", "12 invented rd", "", ""),
    ("12 invented rd # 904 555 0100", "12 invented rd", "", ""), ("12 invented rd #904-555-0100", "12 invented rd", "", ""), ("12 invented rd #8 33101", "12 invented rd", "", "#8"), ("12 invented rd #8 904-555-0100", "12 invented rd", "", "#8"),
    ("12 invented rd bay harbor islands", "12 invented rd", "", ""), ("12 invented rd suites 4", "12 invented rd", "", ""), ("12 invented rd #123456789", "12 invented rd", "", ""),
    # Not right behind the street, a part of the name, or not the street that the note holds.
    ("12 invented rd, miami, zentriq unit 8", "12 invented rd", "Zentriq", ""), ("12 invented rd unit 8 storage", "12 invented rd", "Unit 8 Storage", ""), ("12 invented rd #8 choice pools", "12 invented rd", "8 Choice Pools", ""),
    ("112 invented rd #8", "12 invented rd", "", ""), ("12 inventd rd #8", "12 invented rd", "", ""), ("zentriq #8", "", "Zentriq", ""), ("", "", "", ""),
])
def test_a_unit_typed_right_behind_the_street_is_read_by_plain_code(extract, note, street, name, unit):
    assert extract.typed_unit(note, street, name) == unit


@pytest.mark.parametrize("filler", [" ", ".", ",", " .", "#", "# ", "bldg ", "a "])
def test_no_note_makes_the_unit_pattern_slow(extract, filler):
    # Found by the second review: open repeats side by side took minutes on 500 characters, and the app waits meanwhile.
    started = time.perf_counter()
    for note in (f"12 invented rd bldg{filler * 240}suite{filler * 240}!"[:500], f"12 invented rd suite{filler * 480}!"[:500], f"12 invented rd{filler * 480}!"[:500]):
        extract.typed_unit(note, "12 invented rd", "")
    assert time.perf_counter() - started < 0.5


def test_the_extraction_step_hands_on_the_unit_apart_from_the_street(extract):
    # Among the street's words the number would make a company on SW 8 ST match (question Q62).
    from datum.models import read_extracted
    client = Client(Reply('{"business_name": "Claire Lane Center", "city": "Jacksonville", "street": "11112 San Jose Blvd", "is_specific": true}'))
    out = read_extracted(extract.extract_fields(client, "Claire Lane Center, 11112 San Jose Blvd #8, Jacksonville, FL 32223"))
    assert (out.business_name, out.street, out.unit, out.zip_code) == ("Claire Lane Center", "11112 San Jose Blvd", "#8", "32223")


@pytest.mark.parametrize("name, city, searched, with_the_number", [
    ("Zentriq Roofing 34470", "", "Zentriq Roofing", "Zentriq Roofing 34470"),
    ("Zentriq 34470 Ocala", "Ocala", "Zentriq", "Zentriq 34470"),         # the place behind it, which the model gave twice: it leaves both
    ("Zentriq Roofing, 34470, Inc.", "", "Zentriq Roofing, Inc.", "Zentriq Roofing, 34470, Inc."),
    ("34470 Zentriq", "", "Zentriq", "34470 Zentriq"), ("Zentriq (34470)", "", "Zentriq", "Zentriq (34470)"), ("Zentriq 34470-1234 Roofing", "", "Zentriq Roofing", "Zentriq 34470-1234 Roofing"),
    ("Zentriq Roofing in 34470", "", "Zentriq Roofing", "Zentriq Roofing in 34470"),
    ("Zentriq #34470", "", "Zentriq #34470", ""), ("Zentriq 134470", "", "Zentriq 134470", ""), ("Zentriq", "Ocala 34470", "Zentriq", ""), ("Zentriq, ", "", "Zentriq, ", ""),
])
def test_a_zip_code_leaves_the_name_wherever_it_stands_and_the_name_with_it_is_kept_beside(extract, name, city, searched, with_the_number):
    client = Client(Reply(json.dumps({"business_name": name, "city": city, "street": "", "is_specific": True})))
    out = extract.extract_fields(client, f"{name} {city} 34470")
    assert (out["business_name"], out["zip_code"], out["name_with_zip"]) == (searched, "34470", with_the_number)


@pytest.mark.parametrize("name", ["34470, Inc.", "34470", "The 34470 LLC"])
def test_a_number_that_is_all_the_name_there_is_is_no_zip_code(extract, name):
    # Found by the third review on the real register: a business registered as nothing but such a number left the page.
    client = Client(Reply(json.dumps({"business_name": name, "city": "", "street": "", "is_specific": True})))
    out = extract.extract_fields(client, name)
    assert (out["business_name"], out["zip_code"], out["name_with_zip"]) == (name, "", "")
