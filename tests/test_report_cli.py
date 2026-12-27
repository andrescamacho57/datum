"""test_report_cli.py: offline tests for src/datum/report.py, the terminal command.

The command is a thin wrapper, so what is tested here is the conversation: what it asks,
what it prints, what it saves, and above all what it must never print or save. The
extraction step, the search and the report data are all fakes that are passed in, so no
API key, no database and no keyboard are needed.

Run from ~/datum:  pytest
"""

import ast                                  # parses source code into its structure, without running it
import html                                 # turns &#39; and &#34; on a page back into the characters a person reads
import inspect                              # reads the source of the module under test
import re                                   # the search for the words rule W4 bans
from pathlib import Path                    # the path of extract.py, which one test reads as text
from dataclasses import replace             # a copy of a frozen dataclass with one field changed
from datetime import date, datetime, timezone   # a fetch time in UTC, for a record with a date of its own, and a license's expiration date

import pytest                               # the test runner; parametrize runs one test body over several cases

import report_fixtures as fx                # tests/report_fixtures.py: the fixture rows as objects
from datum import report, wording
from datum.places import FakePlaces
from datum.report_builder import FakeReportBackend, LicenseRow
from datum.search import FakeBackend, TradeName

NOTE = "invented air conditioning boynton beach, ask for the owner Jane Q Doe, cell 904-555-0100"
PRIVATE = ("Jane", "Doe", "904-555-0100", "ask for the owner", "cell")   # words of the note that the extraction step leaves out
FIELDS = {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "", "is_specific": True}


class Talk:
    """Plays the user: it answers each question from a script and keeps everything that was asked and printed."""

    def __init__(self, answers):
        self.answers, self.asked, self.said = list(answers), [], []

    def ask(self, prompt):
        self.asked.append(prompt)
        return self.answers.pop(0)          # running out of answers is an error: the command asked more than the test expected

    def say(self, text):
        self.said.append(str(text))

    @property
    def everything(self):
        return "\n".join(self.asked + self.said)


class NobodyByName(FakeBackend):
    """The name search finds nobody, whatever is typed, and the address search works."""

    def nearest(self, search_key, limit):
        return []


def run(talk, tmp_path, note=NOTE, fields=FIELDS, companies=None, extract=None, trade_names=None, by_name=None, licenses=None, backend=FakeBackend, on=fx.BUILT_ON):
    companies = fx.load_companies() if companies is None else companies
    found_by_name = companies if by_name is None else by_name           # what the registered-name step brings back: every company, unless a test wants fewer
    return report.run(
        note, extract or (lambda text: dict(fields)), backend(found_by_name, trade_names), FakeReportBackend(companies, fx.load_flags(), fx.load_sources(), licenses=licenses),
        ask=talk.ask, say=talk.say, today=lambda: on, reports_dir=tmp_path,
    )


def test_the_typed_note_is_never_printed_back_and_never_saved(tmp_path):
    # The old report.py wrote: How this company was identified: from the note "<the whole note>". The owner's name went into the file.
    talk = Talk(["1"])
    path = run(talk, tmp_path)
    saved = path.read_text()
    assert path == tmp_path / "T26000000001_20261124.md" and "INVENTED AIR CONDITIONING, LLC" in saved
    for word in PRIVATE + (NOTE,):
        assert word not in saved and word not in talk.everything, word
    assert 'from the business name "Invented Air Conditioning", the city "Boynton Beach"' in saved   # the EXTRACTED fields are what is shown
    assert 'I read that as: the business name "Invented Air Conditioning", the city "Boynton Beach"' in talk.everything


def test_the_note_reaches_the_extraction_step_and_nothing_else(tmp_path):
    seen = []

    def extract(text):
        seen.append(text)
        return dict(FIELDS)

    run(Talk(["1"]), tmp_path, extract=extract)
    assert seen == [NOTE]                                                 # one call, with the note as typed


def test_a_vague_note_asks_for_a_name_or_an_address_and_shows_no_company(tmp_path):
    # Acceptance test A2. The old prompt also asked for "an owner's name" (rule W6). Since leg D4 the question is the web page's own
    # (rule S18): it asks for what the two searches use, and no longer for "a street or a city".
    talk = Talk([""])                                                    # Enter alone: nothing to add
    vague = {"business_name": "pool service", "city": "", "street": "Race Track Rd", "is_specific": False}
    assert run(talk, tmp_path, note="the pool guy off race track rd", fields=vague) is None
    assert talk.asked == ["That describes a business but doesn't name one. Add its name, or its street address beginning with the house number. (press Enter if you don't know): "]
    assert "INVENTED" not in talk.everything and list(tmp_path.iterdir()) == []   # no company was shown and no report was written
    assert talk.said[-1].strip() == wording.GIVING_UP


def test_nothing_the_command_can_say_asks_for_an_owner():
    constants = [value for name, value in vars(wording).items() if name.isupper() and isinstance(value, str)]
    assert all("owner" not in text.lower() for text in constants)
    code_lines = [line.split("#")[0] for line in inspect.getsource(report).split('"""')[2].splitlines()]   # the code after the module's docstring, comments cut off
    assert all("owner" not in line.lower() for line in code_lines)


def test_two_companies_with_the_same_name_are_called_a_tie_on_the_shortlist_and_on_the_report(tmp_path):
    # The old report.py wrote "match level Strong" for a company that had tied with another (rule W7).
    first = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    twin = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY),
                   entity_name="INVENTED AIR CONDITIONING INC", name_key="INVENTED AIR CONDITIONING INC", principal_city="BOYNTON BEACH")
    talk = Talk(["2"])
    path = run(talk, tmp_path, companies=[first, twin])
    tie = "2 companies match at the level Strong. Check which one you mean before you open a report.\n"
    assert tie in talk.said and talk.said.index(tie) < next(i for i, line in enumerate(talk.said) if line.startswith("1. "))   # said ABOVE the list
    assert path.name.startswith(fx.NO_FLAG_COMPANY) and "match level Strong" in path.read_text()
    assert "1 other company matched equally well." in path.read_text()
    alone = Talk(["1"])
    assert "matched equally well" not in run(alone, tmp_path, companies=[first]).read_text() and "match at the level" not in alone.everything


def test_a_same_name_company_that_did_not_fit_on_the_list_is_named_and_counted(tmp_path):
    # Seven companies share the name once the legal suffix is ignored. Five fit on the list, and the two with the longest suffixes rank last.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    exact = [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR {suffix}", name_key=f"INVENTED AIR {suffix}")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]
    talk = Talk(["1"])
    fields = {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True}
    path = run(talk, tmp_path, fields=fields, companies=exact)
    assert "2 more companies match at the level Strong and are not on this list." in talk.everything
    assert "   [Strong] INVENTED AIR LTD  (T26000000105)" in talk.said and "   [Strong] INVENTED AIR CORP  (T26000000103)" in talk.said   # each is named with its level and number
    # The five on the list show their place, the street line of their principal address as the state has it (Dec 18, 2026) and their
    # reasons. The two under it cannot be picked, and show no street (question Q140): their line goes from the place to the reasons.
    assert sum(1 for line in talk.said if line.strip().startswith(f"MIAMI, FL  ·  Principal address {base.principal_address_1}  ·  name matches (")) == 5
    assert sum(1 for line in talk.said if line.strip().startswith("MIAMI, FL  ·  name matches (")) == 2
    for under in ("INVENTED AIR LTD", "INVENTED AIR CORP"):
        at = next(n for n, line in enumerate(talk.said) if under in line and line.startswith("   [Strong]"))
        assert "Principal address" not in talk.said[at + 1] and talk.said[at + 1].strip().startswith("MIAMI, FL  ·  name matches (")
    # A company whose record has no street gets no such part, and nothing stands in for it: its line goes from the place straight to the reasons.
    bare = Talk(["1"])
    run(bare, tmp_path, fields=fields, companies=[replace(exact[0], principal_address_1=None)])
    assert [line.strip()[:28] for line in bare.said if line.strip().startswith("MIAMI, FL")] == ["MIAMI, FL  ·  name matches ("]
    # A record with a street and no city: the street is still said, and it leads the line. A street never waits on a city.
    no_city = Talk(["1"])
    run(no_city, tmp_path, fields=fields, companies=[replace(exact[0], principal_city=None)])
    lead = f"Principal address {base.principal_address_1}  ·  name matches ("
    assert [line.strip()[:len(lead)] for line in no_city.said if line.strip().startswith("Principal address")] == [lead]
    # The same seven with their city typed: the two under the list still show no street. The rule does not read what was typed.
    typed_city = Talk(["1"])
    run(typed_city, tmp_path, fields={**fields, "city": "Miami"}, companies=exact)
    assert sum(1 for line in typed_city.said if line.strip().startswith(f"MIAMI, FL  ·  Principal address {base.principal_address_1}  ·  ")) == 5
    assert sum(1 for line in typed_city.said if line.strip().startswith("MIAMI, FL  ·  name matches (")) == 2
    assert "6 other companies matched equally well." in path.read_text() # seven share the name: the one picked and six others, two of them off the list
    # Rule W1: every company the shortlist names, on the list or under it, is followed by where to check it and when it was fetched.
    sources = [line for line in talk.said if line.strip().startswith("Source: ")]
    assert len(sources) == 7 and all(line.endswith("· fetched about 2026-10-22") for line in sources)
    for number in range(101, 108):
        assert any(f"record, document number T26000000{number} (https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber)" in line for line in sources)


def seven_with_one_name(city):
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    return [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR {suffix}", name_key=f"INVENTED AIR {suffix}", principal_city=city)
            for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]


def test_with_a_city_given_the_counts_say_which_companies_they_cover(tmp_path):
    # The review of leg C3 found that both sentences read as if they counted every company with the name. They count less, and now say so.
    fields = {"business_name": "Invented Air", "city": "Tampa", "street": "", "is_specific": True}
    in_the_city = Talk(["1"])                                            # seven same-name companies IN Tampa: all Strong, two off the list
    path = run(in_the_city, tmp_path, fields=fields, companies=seven_with_one_name("TAMPA"))
    assert "2 more companies match at the level Strong and are not on this list." in in_the_city.everything
    assert path.read_text().count("6 other companies matched equally well.") == 1   # Strong: counted over every candidate, on the list or not
    elsewhere = Talk(["1"])                                              # the same seven in Miami: the name matches and the city does not, so all are Likely
    path = run(elsewhere, tmp_path, fields=fields, companies=seven_with_one_name("MIAMI"))
    assert "not on this list" not in elsewhere.everything                 # nothing is claimed about the two that did not fit: they are not counted
    assert "match level Likely" in path.read_text()
    assert "4 other companies on the shortlist matched equally well." in path.read_text()   # five are shown, and the sentence says its count is of those


def test_a_company_in_a_city_that_only_begins_with_the_one_given_is_not_said_to_be_in_that_city(tmp_path):
    # "Jacksonville" also finds companies in JACKSONVILLE BEACH, because the comparison is "begins with". The sentence has to say that.
    fields = {"business_name": "Invented Air", "city": "Jacksonville", "street": "", "is_specific": True}
    talk = Talk(["1"])
    run(talk, tmp_path, fields=fields, companies=seven_with_one_name("JACKSONVILLE BEACH"))
    assert "JACKSONVILLE BEACH" in talk.everything                        # the registered city is shown on each line, so the reader can see it differs
    assert sum(1 for line in talk.said if "JACKSONVILLE BEACH, FL  ·  " in line and "; principal city on record begins with the city you gave; ACTIVE" in line) == 7
    assert "in the city you gave" not in talk.everything and "city matches" not in talk.everything


def test_a_possible_match_needs_a_yes_before_a_report_is_made(tmp_path):
    fields = {"business_name": "Invented Air Cooling", "city": "", "street": "", "is_specific": True}
    refused = Talk(["1", "n", ""])                                       # pick it, say no, then nothing more to add
    assert run(refused, tmp_path, fields=fields) is None and list(tmp_path.iterdir()) == []
    assert any("That's only a POSSIBLE match" in prompt for prompt in refused.asked)
    accepted = Talk(["1", "y"])
    saved = run(accepted, tmp_path, fields=fields).read_text()
    assert "match level Possible" in saved
    assert "**This is only a POSSIBLE match: the name is similar, and nothing else confirms it is the company you mean.**" in saved   # and the saved report says so at the top


def test_the_terminal_gives_a_trade_name_line_its_own_source_and_keeps_it_out_of_what_stands_under_the_companys(tmp_path):
    # Leg F2. The line about a trade name is a statement of another record, the fictitious-name registration, fetched on
    # another day. On the list the terminal prints that record's source and date right beside the line. The question
    # about a Possible match and the saved report join their reasons under the COMPANY's source, so the line is not there.
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    registered = TradeName(
        document_number=owner.document_number, trade_name="SUNNY SUBS BARTRAM PARK", registration_number="X26000900001", status="active",
        filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 5), source_url="https://dos.fl.gov/sunbiz/search/",
        fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,
    )
    fields = {"business_name": "Sunny Subs Bartram Park", "city": "", "street": "", "is_specific": True}
    talk = Talk(["1", "y"])
    saved = run(talk, tmp_path, fields=fields, trade_names=[(owner, registered)], by_name=[c for c in companies if c is not owner]).read_text()
    printed = talk.everything
    line = "registered with the state to trade under the name SUNNY SUBS BARTRAM PARK (fictitious name registration X26000900001)"
    own_source = " (Source: Florida Division of Corporations fictitious name registration X26000900001 · fetched 2026-12-03 · the state's search page: https://dos.fl.gov/sunbiz/search/)"
    assert line + own_source in printed                                   # the registration's citation and fetch date right beside its line, and its address named as the search page it is (Dec 18, 2026)
    assert printed.count("trade under the name") == 1                     # said once, on the list, and nowhere under the company's source
    question = next(prompt for prompt in talk.asked if "That's only a POSSIBLE match" in prompt)
    assert "trade under" not in question and "not found by its registered name" in question
    assert "trade under" not in saved and "X26000900001" not in saved     # the saved report states nothing of the registration
    assert f"**{wording.POSSIBLE_CAUTION_NOT_BY_NAME}**" in saved and wording.POSSIBLE_CAUTION not in saved   # and its caution does not call the name similar
    # Decision d51: the day after the registration's last day the list says so, with the same source beside it.
    note = "Registered through Dec 31, 2026. Datum has not seen a newer state list, so a renewal may be missing."
    for day, times in ((date(2026, 12, 31), 0), (date(2027, 1, 1), 1)):
        talk = Talk(["1", "y"])
        run(talk, tmp_path, fields=fields, trade_names=[(owner, replace(registered, expiration_date=date(2026, 12, 31)))], by_name=[c for c in companies if c is not owner], on=day)
        assert talk.everything.count(note + own_source) == times == talk.everything.count("Registered through"), day


def test_a_wrong_pick_is_asked_again_and_zero_asks_for_more(tmp_path):
    talk = Talk(["9", "abc", "0", ""])                                   # out of range, not a number, then "add more details", then nothing to add
    assert run(talk, tmp_path) is None
    assert talk.said.count("Please type a number from 0 to 5.") == 2
    assert talk.asked[-1] == "Add the business's full name or its city (press Enter if you don't know): "   # since leg D4: a street appended to a named note is not used


def test_the_command_gives_up_after_three_rounds_and_never_guesses(tmp_path):
    talk = Talk(["0", "more", "0", "more", "0", "more"])
    assert run(talk, tmp_path) is None and talk.answers == []            # three rounds, each "add more details", and then it stops asking
    assert talk.said[-1].strip() == wording.GIVING_UP


def test_others_at_the_same_level_counts_below_the_top_level_among_the_companies_shown():
    from datum.search import search_pool, shortlist
    companies = fx.load_companies()
    short = shortlist(search_pool(FakeBackend(companies), "Invented Air Conditioning", "Boynton Beach"), city_given=True)
    assert short.levels[0] == "Strong" and report.others_at_the_same_level(short, 0) == 0      # one Strong company: no tie
    below = [index for index, level in enumerate(short.levels) if level == "Possible"]
    assert len(below) >= 2 and report.others_at_the_same_level(short, below[0]) == len(below) - 1   # the other Possible companies on the list


class ApiDown(Exception):
    """Stands in for the Claude client's own errors, which are not ValueError."""


@pytest.mark.parametrize("error_class", [ValueError, RuntimeError, KeyError, ConnectionError, ApiDown])
def test_a_failed_extraction_says_two_fixed_sentences_and_never_the_errors_own_words(tmp_path, error_class):
    # extract.py used to raise ValueError("No fields returned for: <the whole note>"), and nothing caught it, so a traceback printed the note.
    def broken(text):
        raise error_class(f"No fields returned for: {text!r}")           # the worst case: an error that quotes the note

    talk = Talk([])                                                      # it must not ask anything either
    assert run(talk, tmp_path, extract=broken) is None
    assert talk.said == ["\nThe search is unavailable right now, so no company is shown.",
                         f"The extraction step stopped with this kind of error: {error_class.__name__}."]   # the class name only: it cannot hold the note
    for word in PRIVATE + (NOTE, "No fields returned"):
        assert word not in talk.everything
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("missing", ["business_name", "city", "street", "is_specific"])
def test_a_reply_with_any_one_field_missing_is_a_failed_extraction_too(tmp_path, missing):
    # One field at a time. A reply with no is_specific must not be searched as if the note had named a business (acceptance test A2).
    reply = {name: value for name, value in FIELDS.items() if name != missing}
    talk = Talk([])
    assert run(talk, tmp_path, extract=lambda text: dict(reply)) is None
    assert talk.said == ["\n" + wording.SEARCH_UNAVAILABLE, "The extraction step stopped with this kind of error: KeyError."]
    assert "INVENTED" not in talk.everything and list(tmp_path.iterdir()) == []


def names_used(node):
    """Every variable name read anywhere inside a piece of parsed code."""
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def bound_names(target):
    """Every name a binding target gives a value to: `a`, `a, b`, `[a, *b]`."""
    return {child.id for child in ast.walk(target) if isinstance(child, ast.Name)}


GROWING_METHODS = frozenset({"append", "extend", "add", "update", "insert", "setdefault"})   # the methods that put a value INTO a list, a set or a dict


def spread(function, holding):
    """Add to `holding` every name of the function that is given a value built from a name already in it. Returns True when it grew.

    A value reaches a new name through `=`, `+=`, an annotated `=`, `:=`, a `for` loop, a
    comprehension's `for`, `with ... as`, a method that puts it into a list, a set or a
    dict (`kept.append(word)`), and `except ... as error` when the `try` block used the note,
    because an error's own message can quote what it was given. The API's reply counts as
    built from the note: the model can repeat the note's words in it.
    """
    before = len(holding)
    for node in ast.walk(function):
        pairs = []
        if isinstance(node, ast.Assign):
            pairs = [(target, node.value) for target in node.targets]
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            pairs = [(node.target, node.value)]
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            pairs = [(node.target, node.iter)]
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            pairs = [(item.optional_vars, item.context_expr) for item in node.items if item.optional_vars is not None]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in GROWING_METHODS:
            pairs = [(node.func.value, argument) for argument in (*node.args, *(keyword.value for keyword in node.keywords))]
        for target, value in pairs:
            if names_used(value) & holding:
                holding |= bound_names(target)
        if isinstance(node, ast.Try) and used_in(node.body) & holding:
            holding |= {handler.name for handler in node.handlers if handler.name}
    return len(holding) > before


def used_in(statements):
    """Every variable name read anywhere inside a list of statements."""
    return set().union(*(names_used(statement) for statement in statements)) if statements else set()


def note_holders(source):
    """{function name: (the function, the names in it that hold the note or something built from it)}, for one module's source.

    The note enters at any parameter called `note`, whatever kind of parameter it is, and
    at the second parameter of extract_fields(client, note), whatever it is called. From
    there it is followed through every binding inside a function (spread() above) and
    into every other function of the module that is called with such a name: the
    parameter that receives it then holds the note too. That is repeated until nothing new
    is found.
    """
    tree = ast.parse(source)
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    holding = {name: set() for name in functions}
    for name, function in functions.items():
        arguments = function.args
        every = [a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)]
        if "note" in every:
            holding[name].add("note")
        if name == "extract_fields" and len(arguments.args) > 1:
            holding[name].add(arguments.args[1].arg)
    grew = True
    while grew:
        grew = False
        for name, function in functions.items():
            if not holding[name]:
                continue
            grew |= spread(function, holding[name])
            for call in (node for node in ast.walk(function) if isinstance(node, ast.Call)):
                callee = functions.get(call.func.id) if isinstance(call.func, ast.Name) else None
                if callee is None:
                    continue
                positional = [a.arg for a in (*callee.args.posonlyargs, *callee.args.args)]
                received = [positional[at] for at, argument in enumerate(call.args) if at < len(positional) and names_used(argument) & holding[name]]
                received += [keyword.arg for keyword in call.keywords if keyword.arg and names_used(keyword.value) & holding[name]]
                new = set(received) - holding[callee.name]
                if new:
                    holding[callee.name] |= new
                    grew = True
    return {name: (functions[name], names) for name, names in holding.items() if names}


def raises_that_quote_the_note(source):
    """Every place in the module's source where an error could carry the note: a list of the raise and assert statements found.

    Three kinds are found in a function that holds the note. A `raise` that uses a name
    holding it. An `assert` whose message uses one. And any `raise` inside an `except`
    block whose `try` block used the note: Python hands the caught error along with the
    new one, and the caught error can hold what it was given.
    WHAT THIS DOES NOT SEE, so that nobody reads more into a pass than is there: a
    function declared with `*words` or `**fields` and called with the note; a call through
    another module or an attribute (`helpers.check(note)`); a name at module level; and
    anything built at run time (`getattr`, `eval`). The extraction step uses none of these.
    """
    found = []
    for function, names in note_holders(source).values():
        for node in ast.walk(function):
            if isinstance(node, ast.Raise) and names_used(node) & names:
                found.append(node)
            elif isinstance(node, ast.Assert) and node.msg is not None and names_used(node.msg) & names:
                found.append(node)
            elif isinstance(node, ast.Try) and used_in(node.body) & names:
                found += [child for handler in node.handlers for child in ast.walk(handler)
                          if isinstance(child, ast.Raise) and child not in found]
    return list(dict.fromkeys(found))


def test_no_error_raised_by_the_extraction_step_is_built_from_the_note():
    # extract.py is parsed and not imported: importing it loads the API key, and the offline suite needs no key. Parsing sees the
    # STRUCTURE of the code, so it catches the note in an f-string, joined with +, passed to format(), renamed, or copied to another name first.
    source = (Path(report.__file__).parent / "extract.py").read_text()
    assert "raise " in source and raises_that_quote_the_note(source) == []
    two = (Path(report.__file__).parent / "extract_two.py").read_text()          # the reading of a note that names two businesses
    assert "raise " in two and raises_that_quote_the_note(two) == []
    # Since leg G3 five functions of extract.py are handed the note or something built from it: the three that take it, usable(),
    # which is handed its words, and read_reply(), which is handed the API's reply. The reply counts, because the model can repeat
    # the note in it. The extraction step calls neither with_note_fallback() nor usable() (question Q99). They are still followed
    # here, because they take a note whoever calls them.
    # Since Dec 16, 2026 there is a sixth, place_out_of_name(), which is handed the fields of the reply. It raises nothing.
    # Since Dec 24 there are two more, which read a ZIP code from the note and take it off the reply's fields. They raise nothing either.
    # Since Dec 26 as_the_model_gets_it() and is_one_word() look whether the note is one word. They raise nothing either.
    assert set(note_holders(source)) == {"extract_fields", "ask_model", "with_note_fallback", "usable", "read_reply", "reply_as_json", "with_zip_and_unit", "place_out_of_name", "typed_zip_code", "zip_code_off_the_end", "name_without_zip_code", "typed_unit", "as_the_model_gets_it", "is_one_word"}
    for body in ('raise ValueError(f"x {note!r}")', 'raise ValueError("x " + note)', 'raise ValueError("x {}".format(note))',
                 'text = note\n    raise ValueError(f"x {text!r}")', 'text = note\n    copy = text[:80]\n    raise ValueError(copy)',
                 'for word in note.split():\n        raise ValueError(word)',                          # a name bound by a loop
                 'if (short := note[:9]):\n        raise ValueError(short)',                          # a name bound inside an expression
                 'typed = [word for word in note.split()]\n    for words in (typed, typed):\n        raise ValueError(" ".join(words))',
                 'text = ""\n    text += note\n    raise ValueError(text)',
                 'kept = []\n    for word in note.split():\n        kept.append(word)\n    raise ValueError(" ".join(kept))',   # put into a list by a method
                 'seen = set()\n    seen.update(note.split())\n    raise ValueError(str(seen))',
                 'try:\n        number = int(note)\n    except ValueError as error:\n        raise ValueError(f"not a number: {error}")',   # an error that quotes what it was given
                 'try:\n        number = int(note)\n    except ValueError as error:\n        problem = str(error)\n    raise ValueError(problem)',   # and one that leaves its block
                 'try:\n        city = CITIES[note]\n    except KeyError:\n        raise ValueError("no city")',     # the caught error travels with the new one
                 'try:\n        city = CITIES[note]\n    except KeyError:\n        raise ValueError("no city") from None',
                 'assert note.strip(), f"empty {note!r}"'):
        for signature in ("def extract_fields(client, note)", "def ask_model(client, note)", "def with_note_fallback(note, fields)",
                          "def anything(client, *, note)", "async def anything(note)"):
            assert len(raises_that_quote_the_note(f"{signature}:\n    {body}")) == 1, (signature, body)
    assert len(raises_that_quote_the_note('def extract_fields(client, text):\n    raise ValueError(f"x {text!r}")')) == 1   # the parameter under another name
    # The note's words handed on to another function of the module: a raise built from them there is found too.
    handed_on = ('def with_note_fallback(note, fields):\n    words = note.split()\n    return usable(words)\n\n'
                 'def usable(words):\n    raise ValueError(f"nothing usable in {words}")')
    assert len(raises_that_quote_the_note(handed_on)) == 1
    assert len(raises_that_quote_the_note(handed_on.replace("usable(words)", "usable(checked=words)").replace("def usable(words)", "def usable(*, checked)")
                                          .replace("in {words}", "in {checked}"))) == 1
    # The API's reply is followed too: a raise built from it is found, in the function that made the call and in the one that reads it.
    assert len(raises_that_quote_the_note('def ask_model(client, note):\n    response = client.messages.create(content=note)\n'
                                          '    raise ValueError(f"bad reply {response.content}")')) == 1
    assert len(raises_that_quote_the_note('def ask_model(client, note):\n    response = client.messages.create(content=note)\n    return read_reply(response)\n\n'
                                          'def read_reply(response):\n    raise ValueError(f"stopped with {response.stop_reason}")')) == 1
    # What is NOT the note: a function that is never handed it, a raise of fixed text, and a raise in an except block whose try never touched the note.
    assert raises_that_quote_the_note('def read_rows(path):\n    raise ValueError(f"no file {path}")') == []
    assert raises_that_quote_the_note('def ask_model(client, note):\n    if not note:\n        raise ValueError("an empty note")') == []
    assert raises_that_quote_the_note('def ask_model(client, note):\n    try:\n        limit = int(LIMIT)\n    except ValueError:\n        raise ValueError("a bad limit")') == []


def test_the_note_is_read_at_a_prompt_and_never_from_the_command_line():
    # A note typed after the command may be written to the shell's history file. Rule W6: the note is never stored.
    talk = Talk(["invented air conditioning boynton beach"])
    assert report.read_note(["jane", "doe", "roofing"], talk.ask, talk.say) == "invented air conditioning boynton beach"
    assert talk.said == [wording.NOTE_NOT_ON_COMMAND_LINE] and talk.asked == ["Describe the client: "]
    assert "jane" not in talk.everything                                  # what was typed after the command is neither used nor shown back
    quiet = Talk(["a note"])
    assert report.read_note([], quiet.ask, quiet.say) == "a note" and quiet.said == []


def uses_of_the_command_line(source):
    """(every use of argv in main() or imported at the top of the module, the uses that are an argument of read_note)."""
    tree = ast.parse(source)
    main = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "main")

    def argv_nodes(node):
        return [child for child in ast.walk(node)
                if (isinstance(child, ast.Attribute) and child.attr in ("argv", "orig_argv")) or (isinstance(child, ast.Name) and child.id in ("argv", "orig_argv"))]

    imported = [alias for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) for alias in node.names if alias.name in ("argv", "orig_argv")]
    handed_over = [node for call in ast.walk(main) if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "read_note"
                   for argument in call.args for node in argv_nodes(argument)]
    return argv_nodes(main) + imported, handed_over


def test_main_hands_the_command_line_to_read_note_and_uses_it_nowhere_else():
    # Parsed, so that the command line joined into the note is seen however it is spelled.
    every_use, handed_over = uses_of_the_command_line(inspect.getsource(report))
    assert len(every_use) == 1 and len(handed_over) == 1                  # one use in all, and it is the argument of read_note
    for bad in ('    note = " ".join(sys.argv[1:]) or read_note([])',
                '    note = " ".join(sys.argv[1:]) or read_note(sys.argv[1:])',
                '    from sys import argv\n    note = " ".join(argv[1:]) or read_note(sys.argv[1:])',
                '    note = read_note(arguments=sys.argv[1:])\n    extra = sys.orig_argv'):
        every_use, handed_over = uses_of_the_command_line("def main():\n" + bad)
        assert len(every_use) != 1 or len(handed_over) != 1, bad          # each bad spelling is told apart from the good one


def test_a_vague_note_shows_no_company_until_a_second_extraction_names_one(tmp_path):
    # Acceptance test A2. Without the jump back to the top of the loop, the first, vague extraction would be searched and a shortlist shown.
    vague = {"business_name": "Air Conditioning", "city": "", "street": "", "is_specific": False}   # a search by name would list companies for it, and none of them goes by those words
    seen_before_second_call = []
    calls = []

    def extract(text):
        calls.append(text)
        if len(calls) == 1:
            return dict(vague)
        seen_before_second_call.extend(talk.said)                         # everything printed up to the second extraction
        return dict(FIELDS)

    talk = Talk(["invented air conditioning in boynton beach", "1"])
    path = run(talk, tmp_path, note="the ac guy", extract=extract)
    assert calls == ["the ac guy", "the ac guy invented air conditioning in boynton beach"]   # the answer is added to the note and extracted again
    assert seen_before_second_call == []                                  # nothing at all was printed about any company before that
    assert path is not None and "INVENTED AIR CONDITIONING, LLC" in talk.everything


def test_a_description_that_is_a_registered_name_is_asked_about_and_the_company_is_listed_under_the_question(tmp_path):
    # Decision d50, as on the page (rule S18). It fails if the question is not said first, or if picking no company stops the conversation without asking again.
    maybe = {"business_name": "Invented Air Conditioning", "city": "", "street": "", "is_specific": False}
    talk = Talk(["1"])
    assert run(talk, tmp_path, fields=maybe) is not None
    question = next(at for at, line in enumerate(talk.said) if wording.MAYBE_ITS_NAME_ONE in line)
    assert question < next(at for at, line in enumerate(talk.said) if "INVENTED AIR CONDITIONING, LLC" in line)
    refused = Talk(["0", ""])
    assert run(refused, tmp_path, fields=maybe) is None and len(refused.asked) == 2


def test_the_terminal_counts_nobody_beyond_the_list_under_the_question(tmp_path):
    # As on the page: an inactive company is not listed there, so a count of everyone with the name would leave it out and be wrong.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    people = [replace(base, document_number=f"T2600000070{n}", entity_name="ZENTRIQ PAINTER LLC", name_key="ZENTRIQ PAINTER LLC", status_code="I" if n > 6 else "A") for n in range(10)]
    maybe = {"business_name": "Zentriq painter", "city": "", "street": "", "is_specific": False}
    talk = Talk(["1"])
    saved = run(talk, tmp_path, fields=maybe, companies=people).read_text()
    assert f"{wording.MAYBE_ITS_NAME_MORE} {wording.PLACE_HINT}" in talk.everything and "match at the level" not in talk.everything and "matches at the level" not in talk.everything
    assert "4 other companies on the shortlist matched equally well." in saved


def test_a_reply_that_calls_the_note_specific_and_gives_no_name_is_treated_as_naming_no_business(tmp_path):
    # Without this, the terminal would print: I read that as: the business name "" - and then search for nothing.
    talk = Talk([""])
    assert run(talk, tmp_path, fields={"business_name": "   ", "city": "Tampa", "street": "", "is_specific": True}) is None
    assert talk.asked == ["That describes a business but doesn't name one. Add its name, or its street address beginning with the house number. (press Enter if you don't know): "]
    assert not [line for line in talk.said if "I read that as" in line] and "INVENTED" not in talk.everything


def test_pressing_enter_at_the_possible_match_question_means_no(tmp_path):
    # The prompt ends in (y/N). A report for a Possible match that nobody confirmed would point at a company on a guess.
    fields = {"business_name": "Invented Air Cooling", "city": "", "street": "", "is_specific": True}
    for answer in ("", " ", "yes please", "N", "no"):                    # only the single letter y, in either case, is a yes
        talk = Talk(["1", answer, ""])
        assert run(talk, tmp_path, fields=fields) is None and list(tmp_path.iterdir()) == [], answer
    assert run(Talk(["1", " Y "]), tmp_path, fields=fields) is not None


def test_a_pick_one_past_the_end_of_the_list_is_asked_again(tmp_path):
    talk = Talk(["6", "²", "1"])                                         # five companies are listed: 6 is not one of them, and "²" is not a number to int()
    path = run(talk, tmp_path)
    assert talk.said.count("Please type a number from 0 to 5.") == 2 and path is not None


def test_nothing_the_terminal_prints_in_a_whole_conversation_holds_a_banned_word(tmp_path):
    w4_words = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # typed out, not read from wording.py
    banned = re.compile(r"\b(" + "|".join(w4_words) + ")", re.IGNORECASE)
    talk = Talk(["0", "more", "1"])                                      # a shortlist, "add more details", a second shortlist, a pick, the report
    assert run(talk, tmp_path) is not None
    assert len(talk.said) > 20 and banned.findall(talk.everything) == []


def test_the_terminal_marks_an_inactive_company_beside_its_name_and_says_it_once(tmp_path):
    # Working rule S10 (leg D2). The terminal's shortlist is built from the same page candidates as the web app's.
    talk = Talk(["0", ""])                                                # look at the list, add nothing, and stop
    run(talk, tmp_path)
    lines = [line for line in talk.said if "INVENTED ROOFING CORP" in line]
    assert len(lines) == 1 and lines[0].endswith("INVENTED ROOFING CORP  (T26000000003)  ·  Inactive with the state")
    assert sum(line.count("Inactive with the state") for line in talk.said) == 1 and not [line for line in talk.said if "INACTIVE" in line]
    assert not [line for line in talk.said if "INVENTED AIR CONDITIONING, LLC" in line and "Inactive" in line]   # an active company is not marked


def test_the_terminals_question_about_a_possible_match_still_gives_an_inactive_companys_status(tmp_path):
    # The shortlist marks the company beside its name (rule S10). The question that follows a pick, and the saved report's line,
    # are not the shortlist, and they keep the status among the reasons, as they have since October.
    inactive = [c for c in fx.load_companies() if c.document_number == fx.INACTIVE_COMPANY]
    talk = Talk(["1", "y"])
    path = run(talk, tmp_path, fields={"business_name": "Invented Roofers", "city": "", "street": "", "is_specific": True}, companies=inactive)
    question = next(prompt for prompt in talk.asked if "POSSIBLE match" in prompt)
    assert "INACTIVE with the state. Nothing else confirms" in question
    assert "INACTIVE with the state) · chosen by the user from a shortlist." in path.read_text()
    assert [line for line in talk.said if line.endswith("(T26000000003)  ·  Inactive with the state")]   # and the shortlist line above it has the mark


def test_the_terminal_lists_the_companies_in_rank_order_and_says_so_when_a_lower_level_comes_first(tmp_path):
    # Phase D rule S12 (leg D3). The terminal prints the same Shortlist the page shows, so it is in rank order too, and it says the
    # rule's sentence once, after the list and before it asks for a pick. Until leg D3 the two Likely companies were printed first.
    sentence = "The list is in search order. The level beside each company says how much of the record agrees with what you typed."
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    rows = (("ACME ROOFING AND SIDING INC", "TAMPA"), ("ACME ROOFERS INC", "JACKSONVILLE"), ("ACME ROOFER INC", "JACKSONVILLE"),
            ("ACME ROOFINGS", "TAMPA"), ("ACME ROOFERS OF TAMPA INC", "TAMPA"))
    five = [replace(base, document_number=f"T2600000020{n}", entity_name=name, name_key=name, principal_city=city) for n, (name, city) in enumerate(rows, start=1)]
    acme = {"business_name": "Acme Roofing", "city": "Jacksonville", "street": "", "is_specific": True}
    talk = Talk(["0", ""])                                               # look at the list, add nothing, stop
    run(talk, tmp_path, note="acme roofing jacksonville", fields=acme, companies=five)
    numbered = [line for line in talk.said if re.match(r"\d\. \[", line)]
    assert [re.match(r"\d\. \[(\w+)\]", line).group(1) for line in numbered] == ["Possible", "Likely", "Likely", "Possible", "Possible"]
    assert talk.said.count(sentence) == 1 and talk.said.index(sentence) > talk.said.index(numbered[-1])   # once, under the list
    assert "2 companies on this list match at the level Likely." in talk.everything   # the tie reads the best level on the list
    # Five Possible companies are already in level order, so nothing is said about the order.
    talk = Talk(["0", ""])
    run(talk, tmp_path, fields={"business_name": "Invented Air Cooling", "city": "", "street": "", "is_specific": True})
    assert sentence not in talk.everything and len([line for line in talk.said if re.match(r"\d\. \[Possible\]", line)]) == 5


# --- Rule S18 (leg D4): the terminal takes the same path as the web app -----------------------------------

ADDRESS_NOTE = {"business_name": "<UNKNOWN>", "city": "", "street": "8586 palm pwwy", "is_specific": False}
# What the extraction step returned for the note "8586 palm pwwy" on Nov 25, 2026: no business, and the street as typed.


def palm_pkwy(active=1, inactive=2):
    """Invented companies whose principal address is 8586 Palm Pkwy, written three ways, plus the fixture companies."""
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    spellings = ("8586 PALM PKWY", "8586 PALM PARKWAY STE 4", "8586 Palm Pkwy., Suite 210")
    companies = [replace(base, document_number=f"T260000002{n:02d}", entity_name=f"INVENTED PIZZA {n} LLC", name_key=f"INVENTED PIZZA {n} LLC",
                         status_code="A", principal_address_1=spellings[n % 3], principal_city="ORLANDO", principal_zip="32836") for n in range(active)]
    companies += [replace(base, document_number=f"T260000003{n:02d}", entity_name=f"INVENTED TILE {n} INC", name_key=f"INVENTED TILE {n} INC",
                          status_code="I", principal_address_1=spellings[(n + 1) % 3], principal_city="ORLANDO", principal_zip="32836") for n in range(inactive)]
    return fx.load_companies() + companies


def test_an_address_alone_gets_the_address_search_in_the_terminal_and_a_report_of_the_company_picked(tmp_path):
    # Phase D rule S18. Until leg D4 the terminal asked "That describes a business but doesn't name one" for this note, and this test
    # fails on that: the question was asked, and nothing was listed.
    talk = Talk(["1"])
    path = run(talk, tmp_path, note="8586 palm pwwy", fields=ADDRESS_NOTE, companies=palm_pkwy())
    assert path == tmp_path / "T26000000200_20261124.md"
    said = talk.said
    assert 'I read that as: the street "8586 palm pwwy"' in "\n".join(said)
    assert said.index("1 active company matches.") < said.index("1. INVENTED PIZZA 0 LLC  (T26000000200)")
    assert "   Principal address 8586 PALM PKWY, ORLANDO, FL 32836" in said   # the address as the state has it, to compare with what was typed
    counted = next(line for line in said if line.startswith("2 inactive companies also match and are not listed."))
    assert "Source: Florida Division of Corporations (Sunbiz) company records (" in counted   # the count cites the records, as on the page
    assert said.count("A company's principal address is the address it gave the state, which is not always where it does business.") == 1
    assert "TILE" not in talk.everything and "T260000003" not in talk.everything   # the inactive companies are counted and never listed (rule S6)
    assert talk.asked == ["\nPick 1-1, or 0 to add more details: "]   # no question about a Possible match: a company found by its address has no level
    saved = path.read_text()
    assert ('from the street "8586 palm pwwy" · found by its principal address on record · chosen by the user from the active companies listed. '
            + wording.address_compared_text("8586", city_given=False)) in saved   # the saved report carries the one description too
    assert "made only of words" not in saved
    assert "match level" not in saved


def test_an_address_with_only_inactive_companies_in_the_terminal_asks_for_the_name_and_lists_nobody(tmp_path):
    talk = Talk([""])                                                    # nothing to pick, so it asks for more, and Enter alone stops
    assert run(talk, tmp_path, note="8586 palm pwwy", fields=ADDRESS_NOTE, companies=palm_pkwy(active=0, inactive=2)) is None
    said = talk.said
    assert said.index("No active company matches.") < next(i for i, line in enumerate(said) if line.startswith("2 inactive companies"))
    assert said.count("Type the business's name to look for it with the name search, which lists inactive companies too.") == 1   # rule S16
    assert talk.asked == ["Add the business's full name or its city (press Enter if you don't know): "] and "TILE" not in talk.everything


NAME_AND_ADDRESS = {"business_name": "Claire Plaza Center", "city": "", "street": "8586 palm pwwy", "is_specific": True}


def test_a_name_that_finds_nobody_goes_on_to_the_address_in_the_terminal_and_a_report_of_the_company_picked(tmp_path):
    # Question Q153, as on the page.
    talk = Talk(["1"])
    path = run(talk, tmp_path, fields=NAME_AND_ADDRESS, companies=palm_pkwy(), backend=NobodyByName)
    said = [line.strip() for line in talk.said]
    lead = "No company with a name close to that was found, so Datum looked for the street address you gave."
    assert said.index(lead) < said.index("1 active company matches.") < said.index("1. INVENTED PIZZA 0 LLC  (T26000000200)")
    assert path == tmp_path / "T26000000200_20261124.md"
    assert 'from the street "8586 palm pwwy" · found by its principal address on record' in path.read_text() and "Claire" not in path.read_text()


def test_the_fallback_in_the_terminal_compares_the_city_and_says_that_it_did_not_compare_the_zip_code(tmp_path):
    fields = {**NAME_AND_ADDRESS, "city": "Orlando", "zip_code": "33109"}
    talk = Talk(["1"])
    path = run(talk, tmp_path, note="claire plaza center 8586 palm pwwy orlando 33109", fields=fields, companies=palm_pkwy(), backend=NobodyByName)
    assert ("No company with a name close to that was found, so Datum looked for the street address you gave. "
            "This search doesn't compare the ZIP code you typed with a company's principal address, so check the one in each address below.") in talk.said
    assert "Its principal city on record also begins with the city you gave." in talk.everything and "1 active company matches." in talk.said
    assert 'from the street "8586 palm pwwy", the city "Orlando" · found by its principal address on record' in path.read_text()
    other_city = Talk([""])
    assert run(other_city, tmp_path, fields={**fields, "city": "Tampa"}, companies=palm_pkwy(), backend=NobodyByName) is None
    assert ("No company with a name close to that was found. Check the spelling of the business's name. "
            "No active company matches the street address and the city you gave either.") in other_city.said


def test_picking_nobody_at_the_address_asks_for_more_as_after_any_list(tmp_path):
    talk = Talk(["0", ""])
    assert run(talk, tmp_path, fields=NAME_AND_ADDRESS, companies=palm_pkwy(), backend=NobodyByName) is None
    assert talk.asked[1].startswith("Add the business's full name or its city") and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("companies,street,sentence", [
    (lambda: palm_pkwy(active=0, inactive=2), "8586 palm pwwy", " No active company matches the street address you gave either."),
    (lambda: palm_pkwy(active=40, inactive=11), "8586 palm pwwy", " The street address you gave is on the records of too many companies to list them."),
    (palm_pkwy, "Palm Pkwy", ""),
])
def test_a_name_and_an_address_that_both_list_nobody_say_so_in_the_terminal(tmp_path, companies, street, sentence):
    talk = Talk([""])
    assert run(talk, tmp_path, fields={**NAME_AND_ADDRESS, "street": street}, companies=companies(), backend=NobodyByName) is None
    assert talk.said.count("No company with a name close to that was found. Check the spelling of the business's name." + sentence) == 1
    assert "INVENTED" not in talk.everything and "inactive" not in talk.everything


def web_answer(fields, companies):
    """The web app's answer to one note, with the same stand-ins the terminal gets: the page, as HTML."""
    from contextlib import contextmanager                             # turns a function with one `yield` into something to open with `with`
    from fastapi.testclient import TestClient                         # calls the app without a server
    from datum.web.app import create_app

    @contextmanager
    def open_backends():
        yield FakeBackend(companies), FakeReportBackend(companies, fx.load_flags(), fx.load_sources()), FakePlaces()

    code = "a-throwaway-code-for-tests"                                # not a secret: it exists only inside this test
    browser = TestClient(create_app(code, lambda note: dict(fields), open_backends, today=lambda: fx.BUILT_ON), client=("127.0.0.1", 50000))
    browser.auth = ("anyone", code)
    return browser.post("/search", data={"note": "a note"}).text


ADDRESS_SENTENCES = (wording.ADDRESS_TOO_MANY, "No company matches. A company matches when")   # the two answers of an address search that list nobody


def kind_on_the_page(page):
    heading = re.search(r"<h1>(.*?)</h1>", page).group(1)
    text = html.unescape(page)
    if heading in (wording.SHORTLIST_HEADING, wording.ONE_COMPANY_HEADING) or wording.NO_COMPANY_FOUND in text:   # the name search, with a list or with no company close to the name
        return "name"
    if heading == wording.ADDRESS_HEADING or any(sentence in text for sentence in ADDRESS_SENTENCES):
        return "address"
    return "ask" if wording.ASK_FOR_A_BUSINESS_ON_A_PAGE in text else "something else"


def kind_in_the_terminal(talk):
    if any(re.match(r"\d+\. \[(Strong|Likely|Possible)\]", line) for line in talk.said) or wording.NO_COMPANY_FOUND in talk.said:
        return "name"
    if any(line.startswith("A company matches when its principal address") for line in talk.said) or any(s in line for line in talk.said for s in ADDRESS_SENTENCES):
        return "address"
    return "ask" if talk.asked and talk.asked[0].startswith(wording.ASK_FOR_A_BUSINESS_ON_A_PAGE) else "something else"


def fixed_sentences(fields):
    """Every fixed sentence an answer to this note could hold, built with the page's own wording, so both sides can be searched for them."""
    street, city = fields["street"], fields["city"]
    by_address = wording.READ_AS.format(fields=", ".join(
        part for part in (wording.FIELD_STREET.format(value=street), wording.FIELD_CITY.format(value=city) if city else "") if part))
    by_name = wording.READ_AS.format(fields=", ".join(
        part for part in (wording.FIELD_BUSINESS_NAME.format(value=fields["business_name"]), wording.FIELD_CITY.format(value=city) if city else "",
                          wording.FIELD_STREET.format(value=street) if street else "") if part))
    house = street.split()[0] if street.split() and street.split()[0][0].isdigit() else ""
    sentences = [by_address, by_name, wording.address_compared_text(house, city_given=bool(city)), wording.ADDRESS_NO_ACTIVE, wording.ADDRESS_ONLY_INACTIVE,
                 wording.PRINCIPAL_ADDRESS_NOTE, wording.ADDRESS_TOO_MANY, wording.address_not_found_text(house, city_given=bool(city)), wording.NO_COMPANY_FOUND]
    for count in (1, 2, 3):
        sentences += [wording.count_text(count, wording.ADDRESS_ACTIVE_ONE, wording.ADDRESS_ACTIVE_MANY),
                      wording.count_text(count, wording.ADDRESS_INACTIVE_ONE, wording.ADDRESS_INACTIVE_MANY),
                      wording.count_text(count, wording.ADDRESS_NO_STATUS_ONE, wording.ADDRESS_NO_STATUS_MANY)]
    return sentences


def with_one_in_miami():
    """The fixture of palm_pkwy(), plus an active company with the same house number and street name in Miami."""
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    return palm_pkwy() + [replace(base, document_number="T26000000250", entity_name="INVENTED GLASS OF MIAMI LLC", name_key="INVENTED GLASS OF MIAMI LLC",
                                  status_code="A", principal_address_1="8586 PALM AVE", principal_city="MIAMI")]


def with_no_status_only():
    """One company at 8586 Palm Pkwy, with no status on record, plus the fixture companies."""
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    return fx.load_companies() + [replace(base, document_number="T26000000401", entity_name="INVENTED GLASS LLC", name_key="INVENTED GLASS LLC",
                                          status_code=None, principal_address_1="8586 PALM PKWY", principal_city="ORLANDO")]


@pytest.mark.parametrize("label,fields,companies,kind,listed", [
    ("a business named", FIELDS, None, "name", 5),                   # five companies, in whatever order the name search ranks them
    ("a business named, and no company close to it", FIELDS, "none", "name", []),
    ("an address with one active company", ADDRESS_NOTE, "one", "address", ["T26000000200"]),
    ("an address with a city given", {**ADDRESS_NOTE, "city": "Orlando"}, "one and Miami", "address", ["T26000000200"]),
    ("an address with only inactive companies", ADDRESS_NOTE, "inactive", "address", []),
    ("an address where the only company has no status", ADDRESS_NOTE, "no status", "address", []),
    ("an address with too many companies", ADDRESS_NOTE, "crowded", "address", []),
    ("an address nobody has", {**ADDRESS_NOTE, "street": "12 made up rd"}, "one", "address", []),
    ("an address nobody has, with a city given", {**ADDRESS_NOTE, "street": "12 made up rd", "city": "Orlando"}, "one", "address", []),
    ("no business and no house number", {"business_name": "pool service", "city": "", "street": "Race Track Rd", "is_specific": False}, None, "ask", []),
])
def test_the_terminal_and_the_web_app_give_the_same_kind_of_answer_and_the_same_companies_for_one_note(tmp_path, label, fields, companies, kind, listed):
    # Phase D rule S18: one note gets the same answer in both places. Until leg D4 the address notes got the address search on the page
    # and a question in the terminal, and this test fails on that. Round 1 of leg D4's review found the first version too narrow, and
    # it now also compares, for every note: the same companies in the same order, each listed company followed by its address and its
    # source in the terminal, and every fixed sentence on both sides or on neither, in the same order.
    companies = {None: fx.load_companies(), "none": [], "one": palm_pkwy(), "one and Miami": with_one_in_miami(), "inactive": palm_pkwy(active=0, inactive=2),
                 "no status": with_no_status_only(), "crowded": palm_pkwy(active=40, inactive=11)}[companies]
    page = web_answer(fields, companies)
    talk = Talk(["0", ""] if listed else [""])                           # look at the list and pick nothing, or add nothing, so the run stops
    assert run(talk, tmp_path, note="a note", fields=fields, companies=companies) is None and list(tmp_path.iterdir()) == []   # 0, or nothing to pick: no report
    assert kind_on_the_page(page) == kind_in_the_terminal(talk) == kind, label
    on_the_page = re.findall(r'<h[23]><a href="/company/(T\d{11})\?from=', page)
    numbered = [at for at, line in enumerate(talk.said) if re.match(r"\d+\. ", line)]
    in_the_terminal = [re.search(r"\((T\d{11})\)", talk.said[at]).group(1) for at in numbered]
    assert on_the_page == in_the_terminal, label                           # the same companies, in the same order
    assert (len(on_the_page) == listed) if isinstance(listed, int) else (on_the_page == listed), label
    for at in numbered:                                                    # each company the terminal lists is followed by its source (rule W1)
        assert talk.said[at + 2].startswith("   Source: Florida Division of Corporations (Sunbiz) record, document number T"), (label, talk.said[at + 2])
    why = re.sub(r'<p class="matched-name">[^<]*</p>', " ", page)          # a fold names each listed company again, under "Why this company matched": the order is the cards'
    visible = html.unescape(" ".join(re.sub(r"<[^>]+>", " ", why).split()))
    said = "\n".join(talk.said)
    names = {c.document_number: c.entity_name for c in companies}
    listed_names = [names[number] for number in on_the_page]              # the listed companies take part in the order too (round 2 of the review)
    house = fields["street"].split()[0] if fields["street"].split() and fields["street"].split()[0][0].isdigit() else ""
    compared = wording.address_compared_text(house, city_given=bool(fields["city"]))
    if compared in said and compared not in visible:                      # since Dec 17, 2026 a page folds the one description into groups, clause by clause:
        for _, items in wording.address_rule_groups(fields["street"], fields["city"], house)[1:]:   # every clause the terminal says is on the page
            for item in items:
                assert html.escape(item, quote=False) in why, (label, item)
        said = said.replace(compared, "")
    folded = wording.FOLD_HOW_MATCHED in visible                           # since Dec 24, 2026 a page with that fold says in it what was typed, and not a second time above the cards
    assert folded == ("You typed" in visible), label
    for read_as in fixed_sentences(fields)[:2]:
        assert not (folded and read_as in visible), label
        said = said.replace(read_as, "") if folded else said
    present = [sentence for sentence in fixed_sentences(fields) + listed_names if sentence in visible or sentence in said]
    for sentence in present:
        assert (sentence in visible) == (sentence in said), (label, sentence)   # every fixed sentence is on both, or on neither
    assert sorted(present, key=visible.index) == sorted(present, key=said.index), label   # and in the same order


def test_the_terminal_reports_on_the_company_picked_from_an_address_list_and_counts_the_others(tmp_path):
    # Round 1 of leg D4's review: nothing checked which company the terminal reports on after an address list, or its count of the others.
    talk = Talk(["2"])                                                  # three active companies at one address, two of them at suites: pick the second
    path = run(talk, tmp_path, note="8586 palm pwwy", fields=ADDRESS_NOTE, companies=palm_pkwy(active=3, inactive=0))
    assert [line for line in talk.said if re.match(r"\d+\. ", line)] == [
        "1. INVENTED PIZZA 0 LLC  (T26000000200)", "2. INVENTED PIZZA 1 LLC  (T26000000201)", "3. INVENTED PIZZA 2 LLC  (T26000000202)"]
    assert path == tmp_path / "T26000000201_20261124.md"                # the company typed, and not the first or the last
    assert "2 other active companies were listed with it." in path.read_text()   # rule W7, as on the report the page opens


def test_a_name_added_after_an_address_search_sends_the_note_to_the_name_search(tmp_path):
    # Rule S16's sentence asks for the business's name. In the terminal what is typed next is added to the note, and the note is read
    # again: once it names a business, the name search runs (rule S5). Round 1 of leg D4's review found nothing tested that path.
    notes = []

    def extract(note):
        notes.append(note)
        return dict(FIELDS) if "invented air" in note else dict(ADDRESS_NOTE)

    talk = Talk(["invented air conditioning", "1"])
    path = run(talk, tmp_path, note="8586 palm pwwy", extract=extract, companies=palm_pkwy(active=0, inactive=2))
    assert notes == ["8586 palm pwwy", "8586 palm pwwy invented air conditioning"]
    assert "Type the business's name to look for it with the name search, which lists inactive companies too." in talk.said
    assert talk.asked[0] == "Add the business's full name or its city (press Enter if you don't know): "
    assert [line for line in talk.said if re.match(r"1\. \[", line)] and path == tmp_path / "T26000000001_20261124.md"


def test_the_terminal_prints_a_registrations_place_with_the_registrations_source_and_keeps_it_out_of_the_question_and_the_report(tmp_path):
    # Leg F3, rule P10. Like the trade-name line, the line about the registration's place is printed on the list with that
    # record's own source, and it is left out of the question about a Possible match and of the saved report (question Q84).
    companies = fx.load_companies()
    owner = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    registered = TradeName(
        document_number=owner.document_number, trade_name="SUNNY SUBS", registration_number="X26000900001", status="active",
        filed_date=fx.BUILT_ON, expiration_date=fx.BUILT_ON.replace(year=fx.BUILT_ON.year + 5), source_url="https://dos.fl.gov/sunbiz/search/",
        fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,
        registration_county="MULTIPLE", mailing_city="INVENTVILLE", mailing_zip="99990",
    )
    fields = {"business_name": "Sunny Subs", "city": "Inventville", "street": "", "is_specific": True}
    talk = Talk(["1", "y"])
    saved = run(talk, tmp_path, fields=fields, trade_names=[(owner, registered)], by_name=[c for c in companies if c is not owner]).read_text()
    printed = talk.everything
    line = "that registration gives a mailing address in INVENTVILLE, which is the place you gave"
    own_source = " (Source: Florida Division of Corporations fictitious name registration X26000900001 · fetched 2026-12-03 · the state's search page: https://dos.fl.gov/sunbiz/search/)"
    assert line + own_source in printed                                   # the registration's citation and fetch date right beside the line, and its address named as the search page
    assert printed.count("that registration") == 1                        # said once, on the list
    question = next(prompt for prompt in talk.asked if "That's only a POSSIBLE match" in prompt)
    assert "that registration" not in question and "INVENTVILLE" not in question
    assert "that registration" not in saved and "INVENTVILLE" not in saved and "99990" not in saved + printed


# --- The license line (leg K1) --------------------------------------------------------------

def test_the_terminals_shortlist_says_a_companys_license_under_its_source_and_nothing_for_a_company_without_one(tmp_path):
    search = "https://www.myfloridalicense.com/portalsearches/VerifyLicensee"
    fetched = datetime(2026, 11, 12, 6, 49, 42, tzinfo=timezone.utc)
    rows = [LicenseRow(number, number[:3], kind, "current, active", date(2027, 8, 31), search, f"Florida DBPR license {number}", fetched, True)
            for number, kind in (("CGC0000002", "Certified General Contractor"), ("CCC0000001", "Certified Roofing Contractor"))]
    talk = Talk(["1"])
    path = run(talk, tmp_path, licenses={fx.LIEN_COMPANY: rows, "T26000000099": rows})
    lines = [line.strip() for line in talk.said if line.strip().startswith("Licensed as:")]
    assert lines == ["Licensed as: certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31) and 1 more license "
                     f"(Each license here names this company and is held by a person. Source: Florida DBPR license CCC0000001 ({search}) · fetched about 2026-11-12)"]
    assert "**Licensed as:**" in path.read_text() and path.read_text().count("Florida DBPR license C") == 2   # the saved report lists both
    # With no license on file for any company on the list, the terminal says nothing about licenses.
    quiet = Talk(["1"])
    saved = run(quiet, tmp_path / "none")
    assert "Licensed as" not in quiet.everything and "Licensed as" not in saved.read_text()
    assert wording.LICENSE_CARD_NOTE not in quiet.everything and "held by a person" not in quiet.everything   # nor the card's sentence on its own
    # A license whose date has passed on the day of the run is not printed, in the terminal or in the saved report.
    past = [LicenseRow("CCC0000001", "CCC", "Certified Roofing Contractor", "current, active", date(2026, 8, 31), search, "Florida DBPR license CCC0000001", fetched, True)]
    late = Talk(["1"])
    late_saved = run(late, tmp_path / "past", licenses={fx.LIEN_COMPANY: past})
    assert "Licensed as" not in late.everything and "Licensed as" not in late_saved.read_text()



def a_terminal_license(number):
    return LicenseRow(number, number[:3], "Certified Roofing Contractor", "current, active", date(2027, 8, 31), "https://www.myfloridalicense.com/portalsearches/VerifyLicensee",
                      f"Florida DBPR license {number}", datetime(2026, 11, 12, 6, 49, 42, tzinfo=timezone.utc), True)


def test_the_terminal_gives_no_license_line_to_a_company_under_the_list_and_reads_none_for_it(tmp_path):
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    seven = [replace(base, document_number=f"T2600000010{n}", entity_name=f"INVENTED AIR {suffix}", name_key=f"INVENTED AIR {suffix}")
             for n, suffix in enumerate(("LLC", "INC", "CORP", "CO", "LTD", "LP", "PA"), start=1)]
    asked, days = [], []

    class Counting(FakeReportBackend):
        def licenses(self, document_number, on):
            asked.append(document_number)
            days.append(on)
            return super().licenses(document_number, on)

    talk = Talk(["1"])
    report.run("invented air", lambda text: {"business_name": "Invented Air", "city": "", "street": "", "is_specific": True}, FakeBackend(seven),
               Counting(seven, [], fx.load_sources(), licenses={company.document_number: [a_terminal_license("CCC0000001")] for company in seven}),
               ask=talk.ask, say=talk.say, today=lambda: fx.BUILT_ON, reports_dir=tmp_path)
    assert sum(line.count("(T2600000010") for line in talk.said) == 7      # five on the list and two named under it
    assert sum(line.strip().startswith("Licensed as:") for line in talk.said) == 5
    assert len(set(asked)) == 5 and len(asked) == 6                       # five for the list, one for the report of the company picked
    assert set(days) == {fx.BUILT_ON}                                     # each read asks for the day of the run


def test_the_terminal_says_one_license_with_no_count_right_under_the_companys_source_and_counts_three(tmp_path):
    talk = Talk(["1"])
    run(talk, tmp_path, licenses={fx.LIEN_COMPANY: [a_terminal_license("CCC0000001")]})
    said = [line.strip() for line in talk.said]
    line = ("Licensed as: certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31) "
            "(Each license here names this company and is held by a person. Source: Florida DBPR license CCC0000001 (https://www.myfloridalicense.com/portalsearches/VerifyLicensee) · fetched about 2026-11-12)")
    assert said.count(line) == 1 and "more license" not in talk.everything
    assert said[said.index(line) - 1].startswith(f"Source: Florida Division of Corporations (Sunbiz) record, document number {fx.LIEN_COMPANY} (")   # under the company's own source
    three = Talk(["1"])
    run(three, tmp_path / "three", licenses={fx.LIEN_COMPANY: [a_terminal_license(number) for number in ("CCC0000003", "CCC0000001", "CCC0000002")]})
    assert [line.strip().split(") ")[1] for line in three.said if line.strip().startswith("Licensed as:")] == [
        "and 2 more licenses (Each license here names this company and is held by a person. Source: Florida DBPR license CCC0000001 (https://www.myfloridalicense.com/portalsearches/VerifyLicensee"]


def test_the_terminal_counts_a_licenses_date_from_the_day_of_the_run_and_not_from_the_machines_clock(tmp_path):
    talk = Talk(["1"])
    run(talk, tmp_path, licenses={fx.LIEN_COMPANY: [replace(a_terminal_license("CCC0000001"), expiration_date=fx.BUILT_ON)]})   # the run's day is fx.BUILT_ON; every real day after it is past this date
    assert sum(line.strip().startswith("Licensed as:") for line in talk.said) == 1


def test_the_terminal_ranks_by_a_typed_zip_code_and_says_when_nobody_listed_has_it(tmp_path):
    # Question Q105 and rule S18: the terminal and the page make the same search and say the same sentences.
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    first, second = (replace(base, document_number=f"T2600000020{n}", entity_name="ZENTRIQ PLUMBING LLC", name_key="ZENTRIQ PLUMBING LLC", principal_zip=code)
                     for n, code in ((1, "33130"), (2, "32259")))
    fields = {"business_name": "Zentriq Plumbing", "city": "", "street": "", "is_specific": True, "zip_code": "32259"}
    talk = Talk(["1"])
    saved = run(talk, tmp_path, fields=fields, companies=[first, second]).read_text()
    assert "T26000000202" in saved and 'the business name "Zentriq Plumbing", the ZIP code "32259"' in saved
    assert "principal ZIP code on record is the one you gave" in saved and "No company on this list has the ZIP code" not in talk.everything
    named = replace(second, document_number="T26000000203", entity_name="ZENTRIQ PLUMBING 32259 LLC", name_key="ZENTRIQ PLUMBING 32259 LLC")
    in_name = Talk(["1"])                   # the number is a part of a registered name (search.name_or_zip_code), as on the page
    saved = run(in_name, tmp_path, fields={**fields, "name_with_zip": "Zentriq Plumbing 32259"}, companies=[first, second, named]).read_text()
    assert "T26000000203" in saved and 'the business name "Zentriq Plumbing 32259"' in saved and "ZIP code" not in in_name.everything.replace(wording.CONFIRMED_ONLY, "")   # that sentence is on every report
    maybe = Talk(["1"])                     # and the same when the note was read as a description (decision d50): the number is settled before the lookup
    saved = run(maybe, tmp_path, fields={**fields, "is_specific": False, "name_with_zip": "Zentriq Plumbing 32259"}, companies=[first, second, named]).read_text()
    assert "T26000000203" in saved and wording.MAYBE_ITS_NAME_ONE in maybe.everything and "T26000000202" not in maybe.everything
    behind = Talk(["1"])                    # the same companies, and the number typed somewhere else than in the name
    assert "T26000000202" in run(behind, tmp_path, fields=fields, companies=[first, second, named]).read_text() and 'the ZIP code "32259"' in behind.everything
    alone = Talk(["1"])
    saved = run(alone, tmp_path, fields=fields, companies=[first]).read_text()
    assert "\n" + wording.no_zip_text("32259", False) in alone.said and "the one you gave" not in saved


def test_the_terminal_reads_back_a_zip_code_and_never_denies_one_that_a_trade_name_on_the_list_has(tmp_path):
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    owner = replace(base, document_number="T26000000211", entity_name="INVENTED HOLDINGS LLC", name_key="INVENTED HOLDINGS LLC", principal_zip="33130")
    exact = replace(owner, document_number="T26000000212", entity_name="ZENTRIQ PLUMBING LLC", name_key="ZENTRIQ PLUMBING LLC")
    trade = TradeName(document_number="T26000000211", trade_name="ZENTRIQ PLUMBING", registration_number="X26000900001", status="active",
                      filed_date=date(2020, 1, 1), expiration_date=date(2029, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
                      fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False, mailing_zip="32259")
    fields = {"business_name": "Zentriq Plumbing", "city": "", "street": "", "is_specific": True, "zip_code": "32259"}
    talk = Talk(["0", ""])
    assert run(talk, tmp_path, fields=fields, companies=[owner, exact], by_name=[exact], trade_names=[(owner, trade)]) is None
    said = talk.everything
    assert 'I read that as: the business name "Zentriq Plumbing", the ZIP code "32259"' in said and "No company on this list has the ZIP code" not in said
    assert "The level beside each company says how much of the record agrees with what you typed. A level does not count the ZIP code." in said
    (line,) = [line for line in talk.said if "gives a mailing address in ZIP code 32259" in line]
    assert "X26000900001" in line.split("gives a mailing address in ZIP code 32259")[1]      # the registration's own source, right after its statement (CLAUDE.md rule 3)
