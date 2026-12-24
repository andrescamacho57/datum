"""test_synth_build.py: offline tests for evals/synth_build.py, which draws the companies of the synthetic evaluation (leg G1).

Every test reads the invented fixtures under tests/fixtures/sunbiz_cor/ and tests/fixtures/sunbiz_fic/, laid out
in pytest's temporary folder the way data/raw/sunbiz is. No test opens a database or a connection: the list of
companies with a flag, which the command reads from Postgres, is handed to draw() as a plain set.

Run from ~/datum:  pytest
"""

import re                                   # finds a field's position in a staging model's text
import shutil                               # copies a fixture into the temporary folder
import subprocess                           # runs git as a separate program, to ask what it ignores
import zipfile                              # builds the small stand-in for cordata.zip
from collections import Counter
from datetime import date
from pathlib import Path

import pytest                               # the test runner; pytest.raises checks that an error IS raised

from evals.synth_build import (
    COR, EVENT, FIC, NOTES_DIR, OWNER, OWNER_BLOCKS, STYLES, WRITER_COLUMNS, WRITERS_DIR, Company, assemble, corporate_lines, draw, groups_of,
    own_trade_name, read_notes, registration, trade_names, write_batches,
)

REPO_ROOT = Path(__file__).parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures"
STAGING = REPO_ROOT / "pipeline" / "models" / "staging"
HOLDINGS = "T26000000001"                   # the one company of the fixtures that owns a registration that may be drawn
ROOFERS = {f"T260000000{number}": word for number, word in zip(range(10, 14), ("ALDER", "BIRCH", "CEDAR", "DOVE"))}   # four of the sixteen invented roofers


def fic_zip(folder: Path, written: date) -> None:
    """The stand-in for ficdata.zip. The module finds the snapshot's file by the zip's member name and by the day the state wrote it."""
    with zipfile.ZipFile(folder / "ficdata.zip", "w") as bundle:
        info = zipfile.ZipInfo("FICFILE.TXT", date_time=(written.year, written.month, written.day, 0, 0, 0))
        bundle.writestr(info, (FIXTURES / "sunbiz_fic" / "20261104f.txt").read_bytes())


@pytest.fixture
def raw_dir(tmp_path):
    """The fixtures laid out as data/raw/sunbiz is: the corporate snapshot inside its zip, and the fictitious-name snapshot unpacked beside its own."""
    cor, fic = FIXTURES / "sunbiz_cor", FIXTURES / "sunbiz_fic"
    (tmp_path / "quarterly").mkdir()
    (tmp_path / "fic" / "quarterly").mkdir(parents=True)
    with zipfile.ZipFile(tmp_path / "quarterly" / "cordata.zip", "w") as bundle:
        bundle.write(cor / "cordata0.txt", "cordata0.txt")
    shutil.copy(cor / "20261009c.txt", tmp_path)
    fic_zip(tmp_path / "fic" / "quarterly", date(2026, 10, 3))
    shutil.copy(fic / "20261104f.txt", tmp_path / "fic" / "quarterly" / "FICFILE.TXT")
    shutil.copy(fic / "20261104fe.txt", tmp_path / "fic")
    return tmp_path


def small_draw(raw_dir, lines=None, flagged=frozenset({"T26000000010", "T26000000014", "T26000000015", "T26000000016", "T26000000017"}), **options):
    """A draw of two companies per style, one of them with a flag, and a panel of one. Four roofers are given a trade name so that style d can be filled."""
    trade = {**trade_names(raw_dir), **{number: [(f"X{number[1:]}", f"INVENTED {word} SHINGLE SHOP", f"INVENTED {word} ROOFING LLC")] for number, word in ROOFERS.items()}}
    return draw(lines if lines is not None else corporate_lines(raw_dir), trade, set(flagged), per_style=2, flag_quota=1, panel=1, **options)


@pytest.mark.parametrize("layout, model, text", [
    (COR, "stg_sunbiz__cor.sql", "line"), (FIC, "stg_sunbiz__fic_filings.sql", "line"),
    (OWNER, "stg_sunbiz__fic_owners.sql", "block"), (EVENT, "stg_sunbiz__fic_events.sql", "line"),
])
def test_every_field_is_cut_where_the_staging_model_cuts_it(layout, model, text):
    # The repo's parser of these files is SQL. A position that differs from the model's would read another field and say nothing.
    sql = (STAGING / model).read_text()
    for field, (first, length) in layout.items():
        assert re.search(rf"substr\({text}, {first}, {length}\)[^\n]*\bas +{field}\b", sql), f"{model} does not cut {field} at ({first}, {length})"


def test_the_owner_blocks_are_where_the_staging_model_puts_them():
    first, length, slots = OWNER_BLOCKS
    sql = (STAGING / "stg_sunbiz__fic_owners.sql").read_text()
    assert f"substr(l.line, {first} + {length} * (s.owner_seq - 1), {length})" in sql and f"rowcount => {slots}" in sql


def test_only_an_active_registration_owned_by_companies_alone_is_read(raw_dir):
    # The fixture holds six registrations: one company, one person, a company and a person, a company with no document number,
    # two companies whose owners an event changes, and one company whose registration an event cancels. Only the first may be drawn.
    assert trade_names(raw_dir) == {HOLDINGS: [("X26000900001", "INVENTED COFFEE HOUSE", "INVENTED HOLDINGS LLC")]}
    (raw_dir / "fic" / "20261104fe.txt").unlink()                  # without the events, the two registrations they act on come back
    assert set(trade_names(raw_dir)) == {HOLDINGS, "T26000000003", "T26000000004", "T26000000005"}


def test_a_daily_file_older_than_the_snapshot_is_not_read(raw_dir):
    # The next snapshot already holds what came before it. An older daily file would bring back a registration that has
    # left the list, and an older event would take away one that is on it.
    fic = raw_dir / "fic"
    fic_zip(fic / "quarterly", date(2027, 1, 3))
    first, *others = (fic / "quarterly" / "FICFILE.TXT").read_bytes().splitlines(keepends=True)
    (fic / "quarterly" / "20270103_FICFILE.TXT").write_bytes(b"".join(others))   # the registration of HOLDINGS has left the list
    (fic / "20261104f.txt").write_bytes(first)                     # and a daily file from November still holds it, beside November's events
    assert set(trade_names(raw_dir)) == {"T26000000003", "T26000000004", "T26000000005"}
    (fic / "20270103f.txt").write_bytes(first)                     # a daily file of the snapshot's own day is newer than the snapshot
    assert set(trade_names(raw_dir)) == {HOLDINGS, "T26000000003", "T26000000004", "T26000000005"}


def test_a_registration_that_expires_too_soon_or_is_cancelled_by_a_later_file_is_left_out(raw_dir):
    assert trade_names(raw_dir, date(2032, 1, 1)) == {}            # every registration in the fixture expires on Dec 31, 2031
    first, _ = FIC["status_code"]
    line = (FIXTURES / "sunbiz_fic" / "20261104f.txt").read_text(encoding="latin-1").split("\n")[0]
    (raw_dir / "fic" / "20261105f.txt").write_text(line[:first - 1] + "C" + line[first:] + "\n", encoding="latin-1", newline="")   # the next day's file cancels it
    assert trade_names(raw_dir) == {}


def test_a_registration_with_a_cancellation_date_or_an_owner_the_line_cannot_show_is_left_out():
    # The mart leaves these four out too: behind an owner count the line has no room for, there may be a person.
    line = (FIXTURES / "sunbiz_fic" / "20261104f.txt").read_text(encoding="latin-1").split("\n")[0]
    assert registration(line) == ("INVENTED COFFEE HOUSE", [("T26000000001", "INVENTED HOLDINGS LLC")])
    for field, text in (("cancellation_date", "01152026"), ("owner_count", "00002"), ("owner_count", "     "), ("more_than_ten_owners", "Y")):
        first, _ = FIC[field]
        assert registration(line[:first - 1] + text + line[first - 1 + len(text):]) is None, f"{field} {text!r}"


def test_a_trade_name_is_the_companys_own_only_when_the_owners_name_agrees():
    holdings = Company(HOLDINGS, "INVENTED HOLDINGS LLC", "101 INVENTED WAY", "TESTVILLE", "FL", "99999")
    assert own_trade_name(holdings, [("X1", "INVENTED COFFEE HOUSE", "INVENTED HOLDINGS, L.L.C.")]) == ("X1", "INVENTED COFFEE HOUSE")
    assert own_trade_name(holdings, [("X1", "INVENTED COFFEE HOUSE", "INVENTED OTHER LLC")]) is None   # the document number of one company and the name of another
    assert own_trade_name(holdings, [("X1", "INVENTED HOLDINGS", "INVENTED HOLDINGS LLC")]) is None    # a trade name that is the legal name is no other name
    long_named = Company("T26000000040", "INVENTED EXTRAORDINARILY LONG NAMED HOLDINGS COMPANY TESTVILLE LLC", "1 INVENTED WAY", "TESTVILLE", "FL", "99999")
    cut_short = long_named.entity_name[:55]                        # the owner's name field holds 55 characters, and this name is cut inside its last word
    assert cut_short.endswith("COMPANY TE") and own_trade_name(long_named, [("X1", "INVENTED SHOP", cut_short)]) == ("X1", "INVENTED SHOP")
    assert own_trade_name(long_named, [("X1", "INVENTED SHOP", "INVENTED EXTRAORDINARILY LONG")]) is None   # a short name that only begins the same way is another owner


def test_a_company_qualifies_only_for_the_styles_its_record_can_carry():
    def company(name="INVENTED ALDER ROOFING LLC", address="200 INVENTED AVE", city="TESTVILLE", state="FL"):
        return Company("T26000000010", name, address, city, state, "99999")
    assert groups_of(company(), ("X1", "INVENTED SHOP")) == {"a", "b", "c", "d", "e", "panel"}
    assert groups_of(company(), None) == {"a", "b", "c", "e"}
    assert groups_of(company(address="PO BOX 12 INVENTED STATION"), None) == {"a", "b", "e"}             # no house number to search by
    assert groups_of(company(state="NY"), ("X1", "INVENTED SHOP")) == {"a", "d", "e"}                     # a principal city outside Florida is no job site
    assert groups_of(company(name="ABCD LLC", city=""), None) == {"a"}                                    # too short a name to mistype
    assert groups_of(company(name="ABCD LLC"), ("X1", "INVENTED SHOP")) == {"a", "b", "c", "d", "panel"}  # the panel's three conditions do not include the name's length
    assert groups_of(company(address="200"), ("X1", "INVENTED SHOP")) == {"a", "b", "d", "e"}             # a house number with no street after it cannot be searched, so no panel


def test_a_daily_file_replaces_the_snapshots_line_for_the_same_company(raw_dir):
    lines = [(line[:12].decode(), line[204:205]) for line in corporate_lines(raw_dir)]
    assert len(lines) == 27 and len(dict(lines)) == 27             # 26 in the snapshot and 1 only in the daily file: no company comes twice
    assert dict(lines)["T26000000034"] == b"I" and "T26000000037" in dict(lines)


def test_the_draw_fills_every_style_from_companies_that_qualify(raw_dir):
    rows = small_draw(raw_dir)
    main, panel = [row for row in rows if row["group"] == "main"], [row for row in rows if row["group"] == "panel"]
    assert Counter(row["style"] for row in main) == dict.fromkeys(STYLES, 2) and len({row["document_number"] for row in main}) == 10
    assert all(any(row["has_flag"] for row in main if row["style"] == style) for style in STYLES)    # one place in each style is kept for a company with a flag
    assert not {row["document_number"] for row in rows} & {"T26000000032", "T26000000033", "T26000000034"}   # inactive, filed in 2026, made inactive by the daily file
    assert all(bool(row["trade_name"]) == (row["style"] == "d") for row in rows)                     # a writer sees a trade name only for the trade-name note
    assert all(row["principal_state"] == "FL" and row["principal_address_1"][0].isdigit() for row in rows if row["style"] == "c")
    assert [row["style"] for row in panel] == list(STYLES) and len({row["document_number"] for row in panel}) == 1
    assert len({row["writer"] for row in panel}) == 5 and not {row["document_number"] for row in panel} & {row["document_number"] for row in main}
    assert all(row["same_name_count"] == (row["document_number"] in ("T26000000030", "T26000000031")) for row in rows)   # only the two NAMESAKE POOLS share a name


def test_the_draw_depends_on_the_seed_and_not_on_the_order_of_the_lines(raw_dir):
    lines = list(corporate_lines(raw_dir))
    assert small_draw(raw_dir, lines) == small_draw(raw_dir, lines[::-1])
    assert small_draw(raw_dir, lines) != small_draw(raw_dir, lines, seed=7)


def test_the_draw_stops_when_the_places_kept_for_flagged_companies_cannot_be_filled(raw_dir):
    with pytest.raises(ValueError, match="5 places kept for companies with a flag"):
        small_draw(raw_dir, flagged=frozenset())


def test_a_style_with_no_flagged_company_passes_its_place_on_to_the_next_style(raw_dir):
    # None of these five flagged roofers has a trade name, so style d, which draws first, cannot fill the place it keeps for one.
    rows = small_draw(raw_dir, flagged=frozenset(f"T260000000{number}" for number in range(14, 19)))
    flagged = Counter(row["style"] for row in rows if row["has_flag"] and row["group"] == "main")
    assert flagged == {"c": 2, "b": 1, "a": 1, "e": 1}             # style c, which draws next, takes its own place and the one style d could not fill


def test_notes_are_read_from_every_file_of_a_folder_and_a_second_note_for_a_case_is_an_error(tmp_path):
    (tmp_path / "writer_01.csv").write_text('case_id,note\n1,"alder roofing"\n')
    (tmp_path / "writer_02.csv").write_text('case_id,note\n2,"birch roof testville"\n')
    assert read_notes(tmp_path) == {"1": "alder roofing", "2": "birch roof testville"}
    (tmp_path / "writer_03.csv").write_text('case_id,note\n2,"another note"\n')
    with pytest.raises(ValueError, match="case 2 has a second note in writer_03.csv"):
        read_notes(tmp_path)


def test_a_note_that_breaks_a_rule_is_refused_by_its_id_alone(raw_dir):
    rows = small_draw(raw_dir)[:4]
    notes = {"1": "  alder   roofing ", "2": "roofing", "3": "one two three four five six seven eight", "4": rows[3]["entity_name"].lower().replace(",", "")}
    cases, refused = assemble(rows, notes)
    assert refused == ["2", "3", "4"]                              # one word, eight words, and the legal name copied
    assert cases[0]["input_text"] == "alder roofing" and cases[0]["expected_document_number"] == rows[0]["document_number"]
    assert assemble(rows, {})[1] == ["1", "2", "3", "4"]           # a case with no note at all is refused too


def test_a_writers_file_holds_the_register_fields_and_never_a_document_number(raw_dir, tmp_path):
    rows = small_draw(raw_dir)
    assert write_batches(rows, tmp_path) == 6                      # one writer for the ten cases, and five for the panel's one company
    texts = [path.read_text() for path in sorted(tmp_path.glob("writer_*.csv"))]
    assert all(text.splitlines()[0] == ",".join(WRITER_COLUMNS) for text in texts) and not any("T260000000" in text for text in texts)
    assert [len(text.splitlines()) for text in texts] == [11, 2, 2, 2, 2, 2]


@pytest.mark.parametrize("path", ["companies.csv", "cases.csv", "extracted.csv", "panel.csv", "panel_extracted.csv", "results.csv", "scores.md", "codex_cases.csv",
                                  str((WRITERS_DIR / "writer_01.csv").relative_to(REPO_ROOT / "evals"))[len("synth_"):],   # the folder `draw` writes the writers' files into by default
                                  str((NOTES_DIR / "writer_01.csv").relative_to(REPO_ROOT / "evals"))[len("synth_"):]])     # and the folder `assemble` reads their notes from
def test_every_file_of_the_synthetic_evaluation_is_ignored_by_git(path):
    # The files hold real company names and principal addresses that nobody has checked, and the repo is public (rule S1's reason).
    # codex_cases.csv is a second writer's file: the ignore rules are patterns, so that one is covered before it exists. The last
    # two are inside folders, which a pattern with one star does not reach, so the folders have a pattern of their own.
    result = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", f"evals/synth_{path}"], cwd=REPO_ROOT, check=False)
    assert result.returncode == 0, f"evals/synth_{path} is not ignored, so `git add .` would publish it"   # 0 = ignored, 1 = not ignored
    for script in ("evals/synth_build.py", "evals/synth_run.py"):  # and the patterns must not swallow the two scripts
        assert subprocess.run(["git", "check-ignore", "--quiet", "--no-index", script], cwd=REPO_ROOT, check=False).returncode == 1
