"""extract.py: step 1 of Datum search.

Prompt v7 (2026-12-25): the same reading in half the time. The model now thinks at low effort,
and three things make up for that. Its reply begins with the note, copied word for word
(`typed`), so that no word gets lost on the way to the fields. The fields follow in the order
the prompt works them out in. And the prompt says more: what is no street, the full names of a
few towns, that a place which begins a note belongs to the name, that a five-digit number right
after the name stays there for code to judge (question Q105), and twenty-one whole notes with
their answers, all with invented names. A person in a sentence about their work is left out as
before (question Q40), and a note that is nothing but a name is still searched (question Q91).
The copy of the note is dropped in read_reply(). On 4,000 notes with a known answer the right
company stands first for 3,642, from 3,607, and a note takes 0.88 seconds on average, from 1.85.
docs/model_policy.md has the numbers set by set.

A typed ZIP code (question Q105, 2026-12-24) is read from the note by plain code,
typed_zip_code(), and not by the model.
extract_fields() hands it on as a fifth field, zip_code. When the model had left the number in the
business's name, name_with_zip is that name, because a few hundred companies are registered with
such a number in theirs (search.name_or_zip_code). Until then it was dropped, so
"zentriq roofing 32259" was searched as the name alone.

Prompt v6 (2026-12-16): a Florida county typed after the name, with the word county or
without it, is a place and goes in the city field as it was typed, and so does St Johns or
Saint Johns. Until then the prompt kept a county in the business name, and the search found
no company for "<name> duval county". A word that only joins the name to the place ("in") is
left out. The field is still called city, and the search compares it as before: with a
company's principal city, with the words of its name, and with the county or mailing city of
a trade name's registration (leg F3). After the call, place_out_of_name() takes a place off
the end of the business name when the reply also gives it as the city, in plain code: the
prompt asks for that, and the model does not always do it. Nothing else in the prompt changed.

Prompt v5 (2026-12-11, leg G3): the fields are worked out in order, the street, then the
city, then the business name from what is left. A place the model recognises as a Florida
city, typed after the name, goes in the city and is never repeated in the business name. A
place it does not take for a city, such as a neighborhood or a shopping center, stays in the
name where it was typed (question Q55). The prompt asks the model not to return a person's
name as the business unless the note gives nothing else (Andres's answer to question Q40,
pending a lawyer, Q91). That is a request to the model and not a promise of this step: the
exception lets a name through. When the model holds a name back and its reply has no
business name and no street, the app asks for more details; a reply with a street is searched
by that address. The code fallback below, which would search the note's words, the name
among them, is not used (question Q99).
Numbers and single letters are kept, one typed word is never split and two are never joined,
and a short, plain or odd name still counts as a name. On Dec 11, 2026 it passed the
extraction gate Andres set that day, on the 14 checked cases and on 1,000 held-out notes, and
it passed again on Dec 12, when the saved replies were scored without the code fallback. The gate is decision d31, in
the pull request of branch docs/answers-dec11, and the numbers are in
docs/legs/g3-extraction.md, which arrives with this leg's closing pull request.

Leg G3 (2026-12-11), the change around the prompt. The call no longer
forces a tool. It asks for a reply held to a JSON schema and checks that reply in code, so
the same call runs on Haiku 5.5 and on Sonnet 5.5, which rejects a forced tool choice.
The leg also wrote a code fallback, with_note_fallback(), which makes the note's own words
the business name when the model returns no business name and no street. Nothing calls it:
on Dec 12, 2026 Andres left it out for launch, because it shows and keeps the note's words
(working rule W6) and can search a person's name (question Q99, which waits on his answer
about rule W6 and on the lawyer's).

Prompt v3 (2026-11-25, Phase D, leg D1): the street line now asks for the house number and the
street exactly as typed, without correcting the spelling. The search by address reads the house
number from the start of that field, and it compares the street's words itself, so a corrected
spelling would hide what the contractor typed. Nothing else in the prompt changed.

Prompt v2 (2026-10-27): v1 dropped "really good" from "really good beer" and invented the city
"Surfside" from "surfside luxery homes". v2 adds two general rules: keep ordinary words that
could be part of a name, and never take a city from inside the name.

(Original summary:) Turn messy contractor text into structured fields.

What the command does: it reads the test cases whose ids it is given from a file of cases, asks
Claude to pull the business name, the city and the street out of each, and APPENDS one row per
case to the output file. A row that is already in the output file is never written again. That
is on purpose: a saved row is what the evaluation scores, so it changes only when Andres
decides it does. Until Phase D the command extracted the whole test set and overwrote the
file. From Phase D to leg G3 the rows of cases 1 to 10 in pipeline/seeds/extracted_inputs.csv
were prompt v2's and the rest prompt v3's. In leg G3 (Dec 11, 2026) Andres had all 14 rows
extracted again with prompt v5, after it passed its gate, so the file now holds one prompt.

Run from ~/datum with the project's virtual environment active:
    python src/datum/extract.py --cases 11 12 13
The checked cases are read from pipeline/seeds/test_set.csv and written to
pipeline/seeds/extracted_inputs.csv. For the draft cases, which git ignores (working rule S1):
    python src/datum/extract.py --test-set evals/draft_cases.csv --output evals/draft_extracted.csv --cases 101 102
Needs the environment variable ANTHROPIC_API_KEY (the SDK reads it automatically). Each case is
one paid call to the Claude API, about $0.0003 on Haiku 5.5 (on Dec 25, 2026 prompt v7 read about 2,790 tokens and wrote about 100 per call, over 4,000 calls).
"""

import argparse                 # reads --cases, --test-set and --output from the command line
import csv                      # read and write CSV files (built into Python)
import json                     # reads the model's reply, which is JSON text
import re                       # the pattern of a typed ZIP code
import sys                      # the exit code, and the import path
from collections.abc import Callable   # the type of "a function that turns a note into fields"
from pathlib import Path        # build file paths that work on any operating system

import anthropic                # Anthropic's SDK: wraps the HTTPS (REST) calls to the Claude API

from dotenv import load_dotenv   # python-dotenv's function that reads NAME=value lines from a .env file into the environment
load_dotenv()                    # look for a .env file, starting in this file's folder (src/datum) and walking up to ~/datum, then load it

# --- Settings -------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]          # this file is src/datum/extract.py → go up 2 folders to ~/datum
sys.path.insert(0, str(REPO_ROOT / "src"))               # so `import datum.search` works when this file is run as a script

from datum.places import split_unit   # noqa: E402
from datum.search import FILLER_WORDS, city_key, name_key, without_suffixes   # noqa: E402  (the path line above has to come first)

TEST_SET = REPO_ROOT / "pipeline" / "seeds" / "test_set.csv"            # the default input: the hand-checked test cases
OUTPUT = REPO_ROOT / "pipeline" / "seeds" / "extracted_inputs.csv"      # the default output: one row of fields per case
COLUMNS = ("case_id", "input_text", "business_name", "city", "street", "is_specific", "model")   # the output's columns, in file order
MODEL = "claude-haiku-5-5"      # the smallest, cheapest Claude model: extraction is a simple task

# The instructions the model follows on every call. Kept short and specific.
SYSTEM_PROMPT = """You extract search fields from a contractor's note about a commercial client in Florida.
Return ONLY what the note says or clearly implies. Never invent a legal company name.
First write the note again in typed, word for word. Then work in this order, because each field is what the fields before it left over.
1. street: the house number and the street exactly as typed (for example "8586 palm pwwy"), without correcting the spelling, else empty.
   A street has a word in it. A five-digit number that stands alone right after the name ("zentriq plumbing 32259") is no street:
   it stays in business_name. After a street or a city it is a ZIP code, and it goes in no field.
2. city: ONLY if the note contains a city name or a common nickname for one (jax -> Jacksonville).
   Write its full name: ft lauderdale -> Fort Lauderdale, pt charlotte -> Port Charlotte, st pete -> St Petersburg,
   boca -> Boca Raton, west palm -> West Palm Beach, cocoa bch -> Cocoa Beach.
   Otherwise add no word that was not typed: ponte vedra stays Ponte Vedra.
   A town at the end of the note is nearly always the city, also when it is a small one ("zentriq group margate" -> city Margate).
   Take a place for a city only when you recognise it as a Florida city, town or community
   that a mailing address would name, such as Ocala, Plantation, Gotha, Miami Beach or Key West,
   and only when it was typed after the name ("zentriq plumbing ocala" -> city Ocala).
   A Florida county typed after the name is a place too, with the word county or without it,
   and so is St Johns or Saint Johns. It goes in city as it was typed
   ("zentriq plumbing duval county" -> city Duval County, "zentriq plumbing in polk" -> city Polk,
   "zentriq plumbing st johns" -> city St Johns). Never turn a county into a city.
   Never take a city from a word that begins the business name or sits inside it
   ("ocala breeze roofing" -> city is empty). When the note BEGINS with a place, that place is a part of
   the name, also when it is a well-known city, and city is empty. Otherwise empty.
3. business_name: the name of the business, which is every other word that could be part of
   the name, with common abbreviations expanded
   (AC -> Air Conditioning, HVAC stays HVAC, mgmt -> Management, grp -> Group, bros -> Brothers).
   A place you put in city is never repeated in business_name ("zentriq plumbing ocala" ->
   Zentriq Plumbing), and neither is a word that only joins the name to it
   ("zentriq plumbing in polk" -> Zentriq Plumbing). A place you did not put in city, such
   as a neighborhood or a shopping center, stays in the business name where it was typed
   ("zentriq plumbing lake nona" -> Zentriq Plumbing Lake Nona): never drop a typed place.
   Keep ordinary words: business names are often plain phrases (e.g. "best little bakery" ->
   Best Little Bakery). When unsure whether a word belongs to the name, keep it. Keep numbers
   and single letters too ("harbor 9" -> Harbor 9). A number of one to four digits with no street word after it is a part of
   the name ("quil 2759" -> Quil 2759), at its start too ("1 quil freight" -> 1 Quil Freight).
   Words that stand before a house number are the name ("le quil 171 fern ave" -> Le Quil).
   Fix obvious misspellings of ordinary words, but never change a word that may be the business's
   own invented spelling, and never split one typed word into two or join two into one.
   Leave out street names and filler words like "the guy" or "off".
   Never return a person's name as the business unless the note gives nothing else: for
   "dana reyes, she does drywall" return Drywall, and is_specific is false. A business that is
   named after a person ("reyes drywall") is a business name, and stays whole.
   For a note that is only an address, leave business_name empty.
4. is_specific: true if the note names a specific business; false if it only describes one
   (e.g. "the pool guy", "somebody who does floors") and more details are needed to identify it. A short, plain or odd name
   is still a name, and so is a phrase or a slogan: when the words could be a business name, answer true and keep every one of them.
   But a person in a sentence about their work ("dana reyes, she does drywall") is still left out. Many names sound like a description ("for sure gutters", "window point", "lets fix it usa").
Last, see that every typed word stands in street, city or business_name. Only these may be missing: a ZIP code after a street
or a city, the number of a suite, a person in a sentence
about their work, a joining word before a place, and words like "the guy" or "off".

Whole notes and their fields:
"zentriq plumbing lake wales" -> street "", city "Lake Wales", business_name "Zentriq Plumbing", true
"zentriq halal 32779" -> street "", city "", business_name "Zentriq Halal 32779", true
"quil fern 4800 n federal hwy boca" -> street "4800 n federal hwy", city "Boca Raton", business_name "Quil Fern", true
"zentriq of naples 4142 quil fern ave ne naples" -> street "4142 quil fern ave ne", city "Naples", business_name "Zentriq of Naples", true
"sunrise quil roofing" -> street "", city "", business_name "Sunrise Quil Roofing", true
"hollywood luxry pools" -> street "", city "", business_name "Hollywood Luxury Pools", true
"pretty good coffee" -> street "", city "", business_name "Pretty Good Coffee", true
"for sure gutters sarasota" -> street "", city "Sarasota", business_name "For Sure Gutters", true
"window point" -> street "", city "", business_name "Window Point", true
"jo reyes, they do gutters in ocala" -> street "", city "Ocala", business_name "Gutters", false
"dana reyes handyman ocala" -> street "", city "Ocala", business_name "Dana Reyes Handyman", true
"dana q reyes" -> street "", city "", business_name "Dana Q Reyes", true
"1200 zentriq blvd suite 200 ocala" -> street "1200 zentriq blvd", city "Ocala", business_name "", false
"lets fix it usa" -> street "", city "", business_name "Lets Fix It USA", true
"quil 2759" -> street "", city "", business_name "Quil 2759", true
"hold it steady coach 1560 quilfern st deltona" -> street "1560 quilfern st", city "Deltona", business_name "Hold It Steady Coach", true
"cc quil oaks place plb" -> street "", city "", business_name "CC Quil Oaks Place PLB", true
"quil marine ponte vedra" -> street "", city "Ponte Vedra", business_name "Quil Marine", true
"101 via zentriq aventura" -> street "101 via zentriq", city "Aventura", business_name "", false
"zentriq holdngs & suplies st pete" -> street "", city "St Petersburg", business_name "Zentriq Holdings & Supplies", true
"the fence guy off quilfern rd" -> street "quilfern rd", city "", business_name "", false"""

# The exact shape we want back. The API holds the reply to this JSON schema (a "structured
# output"), so the reply is one piece of JSON text with these five fields and nothing else. The
# model writes them in this order, and with little thought before the reply, the reply is where
# it works them out: first the note again, then what the prompt takes out of it first.
# Until leg G3 the same schema was a tool that the call forced the model to use. Sonnet 5.5
# rejects a forced tool choice, so that call could run on Haiku 5.5 only. This one runs on both.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "typed": {"type": "string"},
        "street": {"type": "string"},
        "city": {"type": "string"},
        "business_name": {"type": "string"},
        "is_specific": {"type": "boolean"},
    },
    "required": ["typed", "street", "city", "business_name", "is_specific"],   # all five fields must be present
    "additionalProperties": False,                                             # and no sixth one
}
FIELD_TYPES = {"typed": str, "business_name": str, "city": str, "street": str, "is_specific": bool}   # what read_reply() checks, field by field
NOT_JSON = object()   # stands for a reply that could not be read as JSON. Not None: the JSON text `null` reads as None, and that is JSON
MAX_TOKENS = 2000   # the cap on the reply. Both models think before they answer and thinking counts toward the cap, so it sits far above the few fields a reply holds
EFFORT = "low"      # how much the model thinks before it answers. With prompt v5 this left the name empty for more notes (leg G3). Prompt v7 was written for it


def reply_as_json(response):
    """What the model's reply holds, read as JSON, or a ValueError with a fixed text when it is no finished answer.

    The schema is the API's promise, and this is the check of that promise. A reply that
    stopped for any reason but a finished answer (the model declined, or the reply hit the
    cap) is refused, and so is a reply with no text, and text that is not JSON. No message
    here or in read_reply() holds the reply or the note: an error message ends up on a
    screen or in a log, and the note must not (working rule W6).
    """
    # Each message below is fixed text. None is built from the reply, which can repeat the note's own words (rule W6), and the
    # test that no error is built from the note reads this function too, since the reply is handed to it.
    if response.stop_reason == "refusal":                # the model declined
        raise ValueError("the model stopped with refusal before it returned the fields")
    if response.stop_reason == "max_tokens":             # the reply hit the cap, so the fields are cut short
        raise ValueError("the model stopped with max_tokens before it returned the fields")
    if response.stop_reason != "end_turn":               # any other stop that is not a finished answer
        raise ValueError("the model stopped before it returned the fields")
    text = next((block.text for block in response.content if block.type == "text"), None)   # a thinking block can come before the text
    if text is None:
        raise ValueError("the model's reply holds no text")
    try:
        fields = json.loads(text)
    except json.JSONDecodeError:
        fields = NOT_JSON                                # refused below, outside this block: an error raised in here would carry
                                                         # the decoder's error along with it, and that error holds the reply's text
    if fields is NOT_JSON:
        raise ValueError("the model's reply is not JSON")
    return fields


def read_reply(response) -> dict:
    """The four fields of the model's reply that a search uses, checked in code: a field missing or added, or a value of the wrong kind, raises ValueError.

    The fifth field, the model's copy of the note, ends here (working rule W6).
    """
    fields = reply_as_json(response)
    if not isinstance(fields, dict) or set(fields) != set(FIELD_TYPES):
        raise ValueError("the model's reply does not hold exactly the five fields")
    for name, kind in FIELD_TYPES.items():               # the name comes from FIELD_TYPES, never from the reply
        if type(fields[name]) is not kind:               # type(), not isinstance(): True would pass as a number
            raise ValueError(f"the model's reply has the wrong kind of value in {name}")
    return {name: fields[name] for name in FIELD_TYPES if name != "typed"}


def ask_model(client: anthropic.Anthropic, note: str) -> dict:
    """Send one note to Claude and return the four fields it read, checked by read_reply()."""
    response = client.messages.create(                   # one HTTPS POST to the Messages API
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": REPLY_SCHEMA}},
        # No tool and no tool_choice: Sonnet 5.5 answers a forced tool choice with an error, and the schema above does the tool's job.
        # No temperature setting: the API rejects it for these models. Repeatability comes
        # from saving the output to a CSV instead: the eval always scores that saved file.
        messages=[{"role": "user", "content": note}],    # the contractor's note is the user message
    )
    return read_reply(response)


def usable(words: list[str]) -> bool:
    """True when at least one of the words could be searched: it holds a letter, and it is not AND or THE."""
    return any(word not in FILLER_WORDS and any(letter.isalpha() for letter in word) for word in name_key(" ".join(words)).split())


def with_note_fallback(note: str, fields: dict) -> dict:
    """The model's fields, or the note's own words as the business name when the model returned no way to search.

    NOT USED. Nothing calls this: not the app, not the terminal's report and not this
    file's command (Andres's answer of Dec 12, 2026). After it the note's own words are a
    business name that a page shows and the app keeps, which working rule W6 says never
    happens to a note, and it can search a person's name. Calling it from extract_fields()
    waits on Andres's answer about rule W6 and on the lawyer's about a person's name
    (question Q99). It stays here with its tests so that turning it on is one line and a
    decision, and not a rewrite.

    Plain code, no model (CLAUDE.md rule 1). The model sometimes returns no business name for
    a note that is nothing but a name, such as a short or odd one, and the app then asks
    for more details about a note it could have searched. The rule:
      1. A business name came back: nothing changes. An empty name, a name with no letter
         or digit, and a placeholder in angle brackets all count as no name.
      2. A street came back: nothing changes. With a house number, the address search or
         the question about a street with nothing to compare stays as search_kind()
         decides. Without one the model read a place and not a name, and the app asks, as
         rule S7 says of "the pool guy off race track rd" and "4th st south": a note is
         never searched by name because its street could not be searched.
      3. Otherwise the note's words that the model did not put in the city become the
         business name, and the note counts as naming a business.
      4. If none of those words is usable, the whole note becomes the business name.
      5. If the note itself has no usable word, nothing changes, and the app asks.
    A reply with a name that the model marked as naming no specific business is left alone:
    the model read a description, and the app asks.

    What this cannot see, and what the leg report lists as not verified: a description that
    the model returns with no name and no street, with a city or without one, is searched
    like a name, and so is a person's name, alone or beside a city (question Q99, and Q91
    for the lawyer). A city the model wrote another way than it was typed, such as
    Jacksonville for "jax", stays in the words that are searched.
    """
    name = fields["business_name"].strip()
    if name_key(name) and not (name.startswith("<") and name.endswith(">")):
        return fields
    if name_key(fields["street"]):
        return fields
    in_city = set(name_key(fields["city"]).split())
    typed = [word for word in note.split() if name_key(word)]
    left = [word for word in typed if not set(name_key(word).split()) <= in_city]
    for words in (left, typed):
        if usable(words):
            return {**fields, "business_name": " ".join(words), "is_specific": True}
    return fields


JOINING_WORDS = frozenset({"IN"})
# A word that only joins a name to the place after it, as in "zentriq plumbing in polk". It is left off the end of a name only
# when a place was just taken off after it, so a name that ends in the word and has no place behind it keeps it.


def place_out_of_name(fields: dict) -> dict:
    """The reply's fields, with the place taken off the end of the business name when the reply also gives it as the city.

    Plain code, no model (CLAUDE.md rule 1). The prompt says a place put in city is never
    repeated in the business name, and the model sometimes repeats it: on Dec 16, 2026 the
    live app read one note as a name that ended in a city and as that same city, and the
    search found no company, because no registered name holds the city's words. The rule:
      - the reply gives a city and a business name of two words or more, or nothing changes;
      - the last words of the name are compared with the city as the search compares two
        places (city_key: capitals, punctuation aside, ST and SAINT one word). A last word
        COUNTY may stand on one side and not on the other, as in the search's comparison
        with a registration's county;
      - when they are the same place, those words leave the name, and so does a joining
        word left at its end ("Zentriq Plumbing In" becomes Zentriq Plumbing);
      - the name is never emptied, and never cut down to words the search cannot use: a
        name that is nothing but the place, or the place after THE or a joining word,
        stays as it came.
    A place at the START of a name or inside it is left alone: the prompt never takes a
    city from there, and the search looks for a city's words in a company's name itself
    (rule S14). Only the reply is read here, never the note (working rule W6).
    """
    place = city_key(fields["city"]).split()
    words = fields["business_name"].split()
    if not place or place == ["COUNTY"] or len(words) < 2:
        return fields
    same_place = {tuple(place), tuple(place[:-1]) if place[-1] == "COUNTY" else tuple(place + ["COUNTY"])}
    longest = len(place) + 1                             # the place, and one more word for COUNTY: a longer ending cannot be the place
    for start in range(max(1, len(words) - longest), len(words)):   # the longest ending first, and never the whole name. Only the
                                                         # last few words are read, so a very long name costs nothing more
        if tuple(city_key(" ".join(words[start:])).split()) in same_place:
            kept = words[:start]
            if name_key(kept[-1]) in JOINING_WORDS:
                kept = kept[:-1]
            return {**fields, "business_name": " ".join(kept)} if usable(kept) else fields
    return fields


FLORIDA_ZIP = re.compile(r"(?P<label>[#$]\s*|\b(?:box|ste|suite|unit|apt|apartment|lot)\b\.?\s*#?\s*)?(?<![\w#$-])(?P<code>3[234][0-9]{3})(?:-[0-9]{4})?(?![\w-]|[.,][0-9])", re.ASCII | re.IGNORECASE)
# A number shaped like a Florida ZIP code: five digits that begin with 32, 33 or 34, alone or with the four more digits of a
# ZIP+4, which are not kept. A letter, a digit, #, $ or a hyphen right before it, or a letter, a digit or a hyphen right after
# it, makes it a part of something else: a unit, an amount, a phone number. So does a decimal after it. `label` is what says
# before the number that it counts something else: # or $, or a box, a suite, a unit, an apartment or a lot.


def typed_zip_code(note: str, street: str) -> str:
    """The Florida ZIP code a note gives, or "" when it gives none or more than one.

    Plain code, no model (CLAUDE.md rule 1). A house number can have the same shape
    ("33101 Invented Rd"), so a number that begins the street the model read is passed over
    once. Two different codes give none: nothing here can tell which one is the client's,
    and a gap is never filled with a guess (rule 3). What this cannot see: a house number
    whose street the model did not read, or a plain amount ("owes 33000 dollars"), is taken
    for a ZIP code. The page then shows it as one, so the reader can see it.
    """
    typed = [found["code"] for found in FLORIDA_ZIP.finditer(note) if not found["label"]]
    house_number = FLORIDA_ZIP.match(street.strip())
    if house_number and not house_number["label"] and house_number["code"] in typed:
        typed.remove(house_number["code"])                # the first one only: "33101 invented rd, miami 33101" gives the house and the ZIP code
    return typed[0] if len(set(typed)) == 1 else ""


def lone_word(note: str) -> tuple[str, str]:
    """The word and the Florida ZIP code of a note that is one word, or one word and that number. "" and "" for any other note.

    The model reads these alone, in quotation marks, as the notes in its prompt stand. As it came,
    "Target 32259" was read as a label and its number: the word was lost, and the app asked for a
    name. So were Goal, Focus and Guess (Dec 26, 2026; docs/model_policy.md has the numbers). Any
    other note goes to the model as it was typed, because quotation marks around all of them made
    it take a name such as "411 zentriq" for a street.

    Plain code, no model (CLAUDE.md rule 1). A number that counts something else ("suite 33101")
    is no ZIP code, so its note is two words.
    """
    codes = [found for found in FLORIDA_ZIP.finditer(note) if not found["label"]]
    rest = f"{note[:codes[0].start()]} {note[codes[0].end():]}" if len(codes) == 1 else note
    words = [word for word in rest.split() if name_key(word)]
    code = codes[0]["code"] if codes else ""
    if len(words) != 1 or not usable([without_suffixes(f"{code} {name_key(words[0])}")]):   # for "33139, Inc." the number is the name
        return "", ""
    return words[0].strip(",.;:-()"), code


def zip_code_off_the_end(text: str, zip_code: str) -> str:
    """A field of the reply without the typed ZIP code at its end. A field that would be left with nothing to search stays whole.

    The prompt has no field for a ZIP code and says to keep numbers, so the model can leave
    it at the end of the city or the street. name_without_zip_code() below is the name's.
    """
    kept = re.sub(rf"[\s,]*(?<![\w-]){zip_code}(-[0-9]{{4}})?\s*$", "", text) if zip_code else text
    return kept if usable([kept]) else text


def name_without_zip_code(name: str, zip_code: str) -> str | None:
    """The business name without the typed ZIP code, wherever it stands in it, and without an IN right before it.

    None when the number is not in the name. "" when nothing the search can use is left, as for "33139, Inc.".
    """
    number = rf"(?:\s+in)?[\s,]*(?:\({zip_code}\)|(?<![\w#$-]){zip_code}(?:-[0-9]{{4}})?(?![\w-]))"
    kept, times = re.subn(number, "", name, flags=re.IGNORECASE) if zip_code else (name, 0)
    if not times:
        return None
    kept = " ".join(kept.split()).strip(" ,")
    return kept if usable([without_suffixes(f"{zip_code} {name_key(kept)}")]) else ""   # without_suffixes() takes INC off only behind another word


ENDS = r"(?= ?(?:,|$))"                                                  # a comma or the note's end comes next
UNIT_NUMBER = r"(?![0-9]+(?:st|nd|rd|th)\b|[0-9]{3} [0-9]{3}[ -])[a-z]{0,2}-?[0-9][a-z0-9]{0,4}(?:-[a-z0-9]{1,3})?"   # not 2ND FLOOR, and not a phone number
SPACE = r"[ .:]{0,2}(?:# ?)?"                                               # between the word and its number: "ste. #200"
BUILDING = rf"\b(?:bldg|building)\b{SPACE}(?:[a-z]?[0-9]{{1,4}}[a-z]?|[a-z])\b[ ,.]{{0,3}}"
TYPED_UNIT = re.compile(rf"[ ,.]{{0,3}}(?:{BUILDING})?(\b(?:ste|suite|unit|apt|apartment)\b{SPACE}(?:{UNIT_NUMBER}|[b-hj-z]|[ai]{ENDS})|\# ?(?:(?!1\b){UNIT_NUMBER}|1{ENDS}|[a-z]{ENDS}))(?![\w-])",
                        re.ASCII | re.IGNORECASE)
# A unit as it stands right behind a street: "#8", "suite 200", "unit B", or the suite behind "building 4". A building alone is
# none, because suite 4 is another place than building 4. "#1 roofer" and "apt a few doors down" are none either.
# Every repeat has a small limit, because a run of spaces between two open ones once took minutes. typed_unit() makes each run one space.


def typed_unit(note: str, street: str, business_name: str) -> str:
    """The unit a note gives right behind its street, as it was typed: "#8" for "11112 San Jose Blvd #8, Jacksonville". "" when there is none.

    Plain code, no model (CLAUDE.md rule 1). The prompt asks for the house number and the
    street, so the model leaves the unit out. It stays apart from the street, because the
    search by address compares a street's words: with "#8" among them, a company on SW 8 ST
    would match. There is none when the street is not in the note as the model gives it,
    when the street holds a unit already, or when the number is a word of the business name.
    """
    note, street = " ".join(note.split()), " ".join(street.split())
    if not street or split_unit(street)[1]:
        return ""
    typed = re.search(rf"(?<!\w){re.escape(street)}(?!\w)", note, re.IGNORECASE)
    found = typed and TYPED_UNIT.match(note, typed.end())
    unit = found[1] if found else ""
    return "" if set(name_key(unit).split()[-1:]) & set(name_key(business_name).split()) else unit


def extract_fields(client: anthropic.Anthropic, note: str) -> dict:
    """The extraction step, as the app and the command run it: one call to Claude, its reply as read_reply() checked it, the typed ZIP code and the typed unit beside it, and the place taken off the end of the name when the reply gives it twice.

    The code fallback is not applied (question Q99): a reply with no business name and no
    street goes to the search as it came, and the app asks for more details.
    """
    word, code = lone_word(note)
    fields = ask_model(client, f'"{word}"' if word else note)
    if code and fields["business_name"].strip() and code not in fields["business_name"] and not fields["city"].strip() and not fields["street"].strip():
        # Beside a name the number can be a part of it, and the register decides (question Q105). So it goes back where it was typed.
        pair = (code, fields["business_name"]) if note.find(code) < note.find(word) else (fields["business_name"], code)
        fields["business_name"] = " ".join(pair)
    return with_zip_and_unit(note, fields, typed_zip_code(note, fields["street"]))


def with_zip_and_unit(note: str, fields: dict, zip_code: str) -> dict:
    """The fields of one business with the typed ZIP code and unit beside them, and with the place and that number taken off its name. Plain code, no model."""
    fields = {**fields, **{name: zip_code_off_the_end(fields[name], zip_code) for name in ("city", "street")}}
    fields["unit"] = typed_unit(note, fields["street"], fields["business_name"])
    as_read = place_out_of_name(fields)                    # the name with the number where the model left it
    name = name_without_zip_code(as_read["business_name"], zip_code)
    if name is None:
        return {**as_read, "zip_code": zip_code, "name_with_zip": ""}
    if name == "":                                          # the number is all the name there is, so it is no ZIP code
        return {**as_read, "zip_code": "", "name_with_zip": ""}
    # The place is looked for again, because the number can have stood behind it ("Zentriq Ocala 34470").
    return {**place_out_of_name({**fields, "business_name": name}), "zip_code": zip_code, "name_with_zip": as_read["business_name"]}


def read_rows(path: Path) -> list[dict]:
    """Every row of a CSV file, each as a dict keyed by column name. A file that does not exist yet has no rows."""
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def extract_cases(case_ids: list[str], test_set: Path, output: Path, extract: Callable[[str], dict],
                  say: Callable[[str], None] = print) -> int:
    """Extract ONLY the cases whose ids are given, and append one row for each to the output file. Returns how many rows were added.

    Everything is checked before the first call is made, so a mistake costs nothing: an id
    that is not in the file of cases, an id given twice, or an id that already has a row in
    the output. That last check is what keeps a row from ever being extracted twice. The
    rows already in the output file are not rewritten: the file is opened for appending.
    """
    cases = {row["case_id"]: row for row in read_rows(test_set)}
    already = {row["case_id"] for row in read_rows(output)}
    unknown = [case_id for case_id in case_ids if case_id not in cases]
    done = [case_id for case_id in case_ids if case_id in already]
    twice = sorted({case_id for case_id in case_ids if case_ids.count(case_id) > 1})
    if unknown:
        raise ValueError(f"no case with id {', '.join(unknown)} in {test_set.name}, so nothing was extracted")
    if done:
        raise ValueError(f"case {', '.join(done)} already has a row in {output.name}. A case is never extracted twice, so nothing was extracted")
    if twice:
        raise ValueError(f"case {', '.join(twice)} was given more than once, so nothing was extracted")
    # None of these messages holds a note: an error message ends up on a screen or in a log (working rule W6).

    new_file = not output.exists()
    with output.open("a", newline="") as f:              # "a" = append: what is already in the file stays byte for byte
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if new_file:
            writer.writeheader()                         # a new file starts with the column names
        for case_id in case_ids:
            case = cases[case_id]
            fields = extract(case["input_text"])         # one paid call
            writer.writerow({
                "case_id": case_id,                      # the join key back to the file of cases
                "input_text": case["input_text"],
                "business_name": fields["business_name"],
                "city": fields["city"],
                "street": fields["street"],
                "is_specific": fields["is_specific"],
                "model": MODEL,                          # provenance: which model produced this row
            })
            say(f'{case_id:>3}  {case["input_text"]:<35} -> {fields}')   # show progress as it runs
    return len(case_ids)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract the search fields of the test cases whose ids are given, and append them to the output file.")
    parser.add_argument("--cases", nargs="+", required=True, metavar="ID",
                        help="the case ids to extract. Required: there is no way to extract a whole file, because that would extract old cases again")
    parser.add_argument("--test-set", type=Path, default=TEST_SET, help="the file of cases to read (default: the hand-checked test set)")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="the file to append the extracted rows to (default: the committed seed)")
    args = parser.parse_args(argv)
    if args.test_set.resolve() != TEST_SET.resolve() and args.output.resolve() == OUTPUT.resolve():
        # Any file of cases but the checked test set is a file of DRAFTS, and the default output is the seed that git tracks. Without
        # this stop, leaving --output out would write unchecked draft notes into a public file (working rule S1).
        parser.error("--test-set names a file other than the checked test set, so --output must name the file to write to. "
                     "The default output is the committed seed, which may only hold checked cases")

    client = anthropic.Anthropic()                       # reads ANTHROPIC_API_KEY from the environment
    try:
        added = extract_cases(args.cases, args.test_set, args.output, lambda note: extract_fields(client, note))
    except ValueError as error:                          # one of the three checks above. Its message names ids and files, never a note
        print(f"NOT EXTRACTED: {error}")
        return 1
    print(f"\nAppended {added} rows to {args.output}")
    return 0


if __name__ == "__main__":                               # run main() only when executed directly, not when imported
    sys.exit(main())                                     # run main and pass its result to the shell
