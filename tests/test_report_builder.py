"""test_report_builder.py: offline tests for src/datum/report_builder.py, which builds the report a contractor reads.

Every report here is built from the rows in tests/fixtures/report/ through FakeReportBackend,
so no database is opened. The flag rows carry the mart's own wording with invented numbers,
and the six companies are invented (the folder's README has the details).

Several of these tests exist because of a fault the old report.py had (the bug hunt of
Nov 19, 2026). Each says which input makes it fail.

Run from ~/datum:  pytest
"""

import re                                   # the search for the words rule W4 bans
from dataclasses import fields as dataclass_fields, replace   # a copy of a frozen dataclass with one field changed, and a dataclass's field names
from datetime import date, datetime, timedelta, timezone   # dates for the "New company" rule and fetch times

import pytest                               # the test runner; pytest.raises checks that an error IS raised

import report_fixtures as fx                # tests/report_fixtures.py: the fixture rows as objects
from datum import report as terminal        # src/datum/report.py, the terminal command
from datum import report_builder as builder_module
from datum import wording
from datum.models import Identification
from datum.places import Found, Site, what_fits
from datum.report_builder import (
    CompanyNotFound, FakeReportBackend, NoHouseNumber, NoSourceChecked, PostgresReportBackend, ReportBuilder, TradeNameRow, address_candidate_for_page, address_text, candidate_for_page,
    address_counts, count_fact, looks_like_a_document_number, one_year_before, registration_page, render_markdown, street_for_card,
    LICENSE_COLUMNS, SHOWN_LICENSE_STATUS, LicenseRow, license_facts, with_licenses, with_locations, with_reasons,
)
from datum.search import Candidate as SearchCandidate
from datum.search import COMPANY_COLUMNS, TradeName, rank

W4_WORDS = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # typed out, NOT read from wording.py: the test must not take its list from the module it checks
BANNED = re.compile(r"\b(" + "|".join(W4_WORDS) + ")", re.IGNORECASE)   # each banned word at the START of a word, so "scores" is caught too
W4_SENTENCE = ("Datum links a lien or a license to a company by its name and ZIP code, or by the name alone when the record has no ZIP code. "
               "The street can differ, and so can an ending such as LLC or INC. A lien or a license with another name or ZIP code, or with more than one possible match, is not shown, so this report can miss one."
              " A federal tax lien whose status the state's files leave unclear is not shown either.")
ALL_COMPANIES = (fx.LIEN_COMPANY, fx.LICENSE_COMPANY, fx.INACTIVE_COMPANY, fx.NEW_COMPANY, fx.NO_FLAG_COMPANY, fx.GAPS_COMPANY)
PICKED = Identification(business_name="Invented Air Conditioning", city="Boynton Beach", level="Strong",
                        evidence=("name matches (ignoring capitals and legal endings such as LLC, INC or CORP, counting the word AND and the sign & as the same, and JOE'S and JOES too, and reading anything else that is not a letter A to Z or a digit as a space)", "principal city on record begins with the city you gave", "ACTIVE"))


def build(document_number, identification=None, extra_flags=None):
    return fx.builder(extra_flags).build(document_number, identification)


def test_a_company_with_two_liens_shows_both_newest_first_in_the_marts_own_words():
    report = build(fx.LIEN_COMPANY)
    rows = {row.source_record_id: row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY}
    assert [flag.fact_date for flag in report.flags] == [date(2026, 11, 16), date(2016, 11, 29)]   # newest first
    for flag in report.flags:
        row = next(r for r in rows.values() if r.citation == flag.title)
        # Every word on a linked record is a mart column, copied as it is. The builder adds none of its own.
        assert (flag.kind, flag.fact.text, flag.fact.citation, flag.status, flag.status_note, flag.caveat) == \
               ("linked_record", row.citation, row.citation, row.status, row.status_note, row.caveat)
        assert (flag.fact.source_url, flag.fact.fetched_at, flag.fact.fetched_at_is_approximate) == (row.source_url, row.fetched_at, row.fetched_at_is_approximate)
    assert report.summary == "1 flag found in 3 sources checked. 1 closed lien is shown below."   # questions Q36 and Q101: the open lien is counted, and the closed one is named
    text = render_markdown(report)
    assert "Status: closed. Certificate of release filed 2026-11-16." in text and "Status: open" in text   # and the closed one still has its card
    # Each flag's OWN source line, found by a filing number that appears nowhere else on the page. A measured fetch time: no "about".
    assert "- Source: [Florida Department of State federal lien filing 26FLR9900001](https://dos.fl.gov/sunbiz/search/) · fetched 2026-11-18" in text
    assert "- Source: [Florida Department of State federal lien filing 19FLR9900002](https://dos.fl.gov/sunbiz/search/) · fetched about 2026-11-18" in text   # this row's fetch time is an estimate
    assert "- Date on the record: 2026-11-16" in text and "- Date on the record: 2016-11-29" in text
    assert text.count("- Open or closed is read from the state's federal lien files published through 2026-11-16.") == 2   # the caveat, once per lien


def test_an_inactive_company_with_no_linked_record_counts_one_flag_and_never_says_no_flags_found():
    # The old rule W2 left the two company-record flags out of the count. That would put "No flags found" beside an inactive company.
    report = build(fx.INACTIVE_COMPANY)
    assert [(flag.kind, flag.title, flag.fact.text, flag.caveat) for flag in report.flags] == [
        ("company_record", "Inactive with the state", "Inactive with the Florida Division of Corporations",
         "Data as of the snapshot date; changes since then aren't covered until the events file is loaded"),   # the plan's flags table, word for word
    ]
    assert report.summary == "1 flag found in 3 sources checked."
    text = render_markdown(report)
    assert wording.NO_FLAGS not in text and "| Status with the state | Inactive |" in text
    assert "### Inactive with the state\n\n- Inactive with the Florida Division of Corporations\n- Data as of the snapshot date;" in text   # the card: title, fact, caveat
    assert "- Source: [Florida Division of Corporations (Sunbiz) record, document number T26000000003](https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber) · fetched about 2026-10-22" in text
    assert "fetched about 2026-10-22" in text                             # the company record's fetch time is an estimate, and the page says so (rule W1)


def test_a_company_on_record_within_twelve_months_is_flagged_as_new_and_one_outside_them_is_not():
    report = build(fx.NEW_COMPANY)
    assert [(flag.title, flag.fact.text, flag.caveat, flag.fact_date) for flag in report.flags] == [
        ("New company", "On record since 2026-06-15", "May be an effective date", date(2026, 6, 15)),   # the plan's flags table, word for word
    ]
    assert "### New company\n\n- On record since 2026-06-15\n- May be an effective date\n- Source: [" in render_markdown(report)   # the card as a contractor reads it
    company = next(c for c in fx.load_companies() if c.document_number == fx.NEW_COMPANY)
    for on_record, flagged in (
        (date(2025, 11, 24), True),                                       # exactly twelve months before the report: still within them
        (date(2025, 11, 23), False),                                      # one day more than twelve months
        (fx.BUILT_ON, True),                                              # dated the day the report is built
        (fx.BUILT_ON + timedelta(days=1), True),                          # still ahead, and the company is new all the same (decision d78)
        (company.published_on + timedelta(days=90), True),                # the furthest day ahead a filer may pick
        (company.published_on + timedelta(days=91), False),               # further than that it is a slip, which says nothing about its age
        (None, False),                                                    # no date on record: nothing is assumed
    ):
        backend = FakeReportBackend([replace(company, file_date=on_record)], [], fx.load_sources())
        flags = ReportBuilder(backend, today=lambda: fx.BUILT_ON).build(fx.NEW_COMPANY, None).flags
        assert [flag.flag_type for flag in flags] == (["new_company"] if flagged else []), on_record
    assert one_year_before(date(2024, 2, 29)) == date(2023, 2, 28)        # the year before a leap day has no Feb 29


def test_a_date_later_than_the_states_own_file_is_given_as_the_states_and_never_as_since():
    # Decision d78. ChatGPT's review of Jan 2, 2027 (I04): a company in the file of Oct 7 was "on record since Jan 1, 2027".
    base = next(c for c in fx.load_companies() if c.document_number == fx.NEW_COMPANY)
    assert base.published_on == date(2026, 10, 7)

    def read(built_on, **change):
        report = ReportBuilder(FakeReportBackend([replace(base, **change)], [], fx.load_sources()), today=lambda: built_on).build(fx.NEW_COMPANY, None)
        return report.glance[0].fact.text, report.headline[1].text, [(flag.title, flag.fact.text, flag.caveat) for flag in report.flags], render_markdown(report)

    llc = "Florida limited liability company (LLC)"
    for built_on in (date(2026, 11, 24), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2), date(2028, 1, 1)):   # the day itself changes nothing
        glance_text, summary, flags, page = read(built_on, file_date=date(2027, 1, 1))
        assert glance_text == "Active, new company. The state lists Jan 1, 2027 as its date."
        assert summary == f"{llc}. The state lists Jan 1, 2027 as its date."
        assert flags == [("New company", "The state lists 2027-01-01 as its date", "May be an effective date")]
        assert "since 20" not in page and "in the future" not in page
    glance_text, _, flags, page = read(date(2028, 1, 2), file_date=date(2027, 1, 1))                   # no longer new, and still never "since"
    assert (glance_text, flags) == ("Active. The state lists Jan 1, 2027 as its date.", []) and "since 20" not in page

    glance_text, _, flags, page = read(date(2026, 12, 31), file_date=date(2027, 1, 1), filing_type="FORL")   # formed elsewhere (d43)
    assert glance_text == "Active, newly registered in Florida. The state lists Jan 1, 2027 as its date."
    assert [flag[:2] for flag in flags] == [("Newly registered in Florida", "The state lists 2027-01-01 as the date of its Florida record")]
    assert "may be older" in flags[0][2] and "new company" not in page.lower()

    slip = date(2027, 1, 6)                                                                            # 91 days after the file
    assert read(date(2027, 1, 5), file_date=slip)[0] == "Active, with a date on record in 2027, which is in the future"
    assert read(date(2027, 1, 6), file_date=slip)[0] == "Active. The state lists Jan 6, 2027 as its date."
    assert read(date(2027, 1, 6), file_date=slip)[2] == []
    assert read(date(2026, 11, 24), file_date=date(2026, 10, 7))[0] == "Active, on record since Oct 7, 2026"   # dated the day of the file: as before


@pytest.mark.parametrize("filing_type", ["FORP", "FORL", "FORNP", "FORLP"])
def test_a_company_formed_elsewhere_is_newly_registered_in_florida_and_never_called_new(filing_type):
    # Decision d43. The hunt of Dec 24, 2026 found "New company" on a bank and a university whose Florida registration alone was new.
    company = replace(next(c for c in fx.load_companies() if c.document_number == fx.NEW_COMPANY), filing_type=filing_type)
    report = ReportBuilder(FakeReportBackend([company], [], fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.NEW_COMPANY, None)
    assert [(flag.title, flag.fact.text) for flag in report.flags] == [("Newly registered in Florida", "On record in Florida since 2026-06-15")]
    assert "may be older" in report.flags[0].caveat
    assert "New company" not in render_markdown(report)


def test_a_company_with_no_flag_says_exactly_the_no_flags_line():
    report = build(fx.NO_FLAG_COMPANY)
    assert report.flags == () and report.summary == "No flags found in the sources checked."
    text = render_markdown(report)
    assert ("**Active with the state as of Oct 7, 2026. Florida limited liability company (LLC), on record since 2015. "
            "No flags found in the sources checked.**") in text and f"## {wording.HEADING_FLAGS}" not in text


@pytest.mark.parametrize("status", ["open", "closed"])                     # an open lien is counted and a closed one is named, and a hidden one is neither
def test_the_count_ignores_a_hidden_flag_and_a_possible_match_even_when_the_backend_hands_them_over(status):
    # Postgres holds neither today (rule W9). This is the worst case: a backend that returns them anyway.
    shown = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY and row.status == status)
    hidden = replace(shown, document_number=fx.NO_FLAG_COMPANY, is_shown=False, source_record_id="26FLR9900091",
                     citation="Florida Department of State federal lien filing 26FLR9900091")
    possible = replace(shown, document_number=fx.NO_FLAG_COMPANY, is_shown=True, link_reason="zip_differs", source_record_id="26FLR9900092",
                       citation="Florida Department of State federal lien filing 26FLR9900092")
    not_a_boolean = replace(shown, document_number=fx.NO_FLAG_COMPANY, is_shown="f", source_record_id="26FLR9900093",
                            citation="Florida Department of State federal lien filing 26FLR9900093")   # a text where True was expected is not "shown"
    report = build(fx.NO_FLAG_COMPANY, extra_flags=[hidden, possible, not_a_boolean])
    assert report.flags == () and report.summary == wording.NO_FLAGS
    text = render_markdown(report)
    for number in ("26FLR9900091", "26FLR9900092", "26FLR9900093"):
        assert number not in text
    counted = build(fx.LIEN_COMPANY, extra_flags=[replace(hidden, document_number=fx.LIEN_COMPANY), replace(possible, document_number=fx.LIEN_COMPANY)])
    assert len(counted.flags) == 2 and counted.summary == "1 flag found in 3 sources checked. 1 closed lien is shown below."   # still the two shown liens and nothing else


def closed_liens(document_number, count):
    """`count` copies of the fixture's closed federal lien, as rows of another company. Each gets a filing number of its own."""
    closed = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY and row.status == "closed")
    return [replace(closed, document_number=document_number, source_record_id=f"19FLR99000{n}", citation=f"Florida Department of State federal lien filing 19FLR99000{n}")
            for n in range(40, 40 + count)]


@pytest.mark.parametrize("count, line", [
    (1, "No open flags found in the sources checked. 1 closed lien is shown below."),
    (2, "No open flags found in the sources checked. 2 closed liens are shown below."),
])
def test_a_report_whose_only_flags_are_closed_liens_says_so_and_still_shows_their_cards(count, line):
    # Question Q36 with Andres's sentence of Dec 11, 2026. A count of 0 used to mean the no-flags line, which rule W2 forbids above a card.
    report = build(fx.NO_FLAG_COMPANY, extra_flags=closed_liens(fx.NO_FLAG_COMPANY, count))
    assert len(report.flags) == count and report.summary == line
    text = render_markdown(report)
    assert f"{line}**" in text and wording.NO_FLAGS not in text            # the summary line, and never the all-clear
    assert text.count("Status: closed. Certificate of release filed 2026-11-16.") == count   # each closed lien keeps its card
    assert text.index(line) < text.index(f"## {wording.HEADING_FLAGS}")   # "shown below": the cards come after the line
    assert BANNED.findall(text) == []                                     # rule W4's words are still nowhere on the page


def test_closed_liens_beside_another_flag_are_not_counted_and_get_a_sentence_of_their_own():
    # Question Q101, point 1. The inactive company's own flag is counted, and the two closed liens under it are named after it,
    # so the page never shows a card that the summary leaves out.
    report = build(fx.INACTIVE_COMPANY, extra_flags=closed_liens(fx.INACTIVE_COMPANY, 2))
    assert [flag.is_closed_lien for flag in report.flags] == [False, True, True]
    line = "1 flag found in 3 sources checked. 2 closed liens are shown below."
    text = render_markdown(report)
    assert report.summary == line and f"{line}**" in text
    assert text.index(line) < text.index("Status: closed. Certificate of release filed 2026-11-16.")   # "shown below"
    assert BANNED.findall(text) == []                                     # rule W4


def test_only_a_closed_federal_lien_leaves_the_count():
    # A closed record of another kind, such as a discipline case, is not a lien, and Andres's sentence does not fit it: it stays counted.
    closed = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY and row.status == "closed")
    other_kind = replace(closed, document_number=fx.NO_FLAG_COMPANY, flag_type="dbpr_discipline")
    county_lien = replace(closed, document_number=fx.NO_FLAG_COMPANY, flag_type="duval_lien", source_record_id="19FLR9900052")   # a lien, closed, and not a federal one
    still_open = replace(closed, document_number=fx.NO_FLAG_COMPANY, status="open", source_record_id="19FLR9900050")
    no_status = replace(closed, document_number=fx.NO_FLAG_COMPANY, status=None, source_record_id="19FLR9900051")
    for row in (other_kind, county_lien, still_open, no_status):
        report = build(fx.NO_FLAG_COMPANY, extra_flags=[row])
        assert [flag.is_closed_lien for flag in report.flags] == [False] and report.summary == "1 flag found in 3 sources checked."


def test_a_lien_the_state_dropped_from_its_list_is_shown_and_not_counted():
    # Question Q101, point 2. From the January 2027 list on, a lien can be closed because the list leaves it out, with no release on file.
    # Its card says so in the mart's words, and it leaves the count as a released lien does.
    closed = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY and row.status == "closed")
    note = "Not on the state's list of active federal liens of 2027-01-03."
    dropped = replace(closed, document_number=fx.NO_FLAG_COMPANY, status_note=note, source_record_id="19FLR9900053")
    report = build(fx.NO_FLAG_COMPANY, extra_flags=[dropped])
    assert report.summary == "No open flags found in the sources checked. 1 closed lien is shown below."
    assert f"Status: closed. {note}" in render_markdown(report)


def test_company_record_flags_come_first_and_linked_records_follow_newest_first():
    lien = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY)
    extra = [replace(lien, document_number=fx.INACTIVE_COMPANY), replace(lien, document_number=fx.INACTIVE_COMPANY, fact_date=None, source_record_id="26FLR9900095")]
    report = build(fx.INACTIVE_COMPANY, extra_flags=extra)
    assert [(flag.kind, flag.fact_date) for flag in report.flags] == [("company_record", None), ("linked_record", date(2026, 11, 16)), ("linked_record", None)]
    assert report.summary == "3 flags found in 3 sources checked."        # the summary counts both kinds (rule W2)
    same_day = [replace(lien, document_number=fx.NO_FLAG_COMPANY, source_record_id=number, citation=f"filing {number}") for number in ("26FLR9900097", "26FLR9900096")]
    titles = [flag.title for flag in build(fx.NO_FLAG_COMPANY, extra_flags=same_day).flags]
    assert titles == ["filing 26FLR9900096", "filing 26FLR9900097"]       # two records of one date come in a fixed order, by record number


def test_the_license_company_shows_the_license_line_and_the_lien_with_its_discharge_note():
    text = render_markdown(build(fx.LICENSE_COMPANY))
    assert "### Florida DBPR license CGC9900004" in text
    assert "Status: inactive. License CGC9900004: inactive, expires 2022-08-31." in text
    assert "this line is about the license, not the person" in text      # the mart's caveat, whole
    assert "Status: open. Certificate of discharge recorded on 2022-09-21." in text


def test_a_tie_is_said_on_the_report_of_whichever_company_was_picked():
    # The old report.py wrote "Strong" for a company that had tied with another one (rule W7).
    assert "2 other companies matched equally well." in build(fx.LIEN_COMPANY, PICKED.model_copy(update={"tied_others": 2})).identification.text
    assert build(fx.LIEN_COMPANY, PICKED.model_copy(update={"tied_others": 1})).identification.text.endswith("1 other company matched equally well.")
    assert "matched equally well" not in build(fx.LIEN_COMPANY, PICKED).identification.text   # no tie: nothing is said about one


def test_a_company_picked_at_the_level_possible_says_so_at_the_top_of_its_report():
    caution = "This is only a POSSIBLE match: the name is similar, and nothing else confirms it is the company you mean."
    possible = build(fx.LIEN_COMPANY, PICKED.model_copy(update={"level": "Possible"}))
    text = render_markdown(possible)
    assert possible.caution == caution and text.count(f"**{caution}**") == 1 and text.index(caution) < text.index("flag found")   # before the summary line
    for identification in (PICKED, PICKED.model_copy(update={"level": "Likely"}), None):
        report = build(fx.LIEN_COMPANY, identification)
        assert report.caution == "" and "POSSIBLE" not in render_markdown(report)   # only the level Possible carries it, and "opened by its number" claims no level


def test_the_identification_line_shows_the_extracted_fields_and_no_note():
    # The old report.py wrote the raw note, owner's name included, into the saved report (rule W6).
    identification = build(fx.LIEN_COMPANY, PICKED).identification
    assert identification.citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000001"   # it restates the status, so it cites the record
    line = identification.text
    assert line == ('from the business name "Invented Air Conditioning", the city "Boynton Beach" · match level Strong '
                    "(name matches (ignoring capitals and legal endings such as LLC, INC or CORP, counting the word AND and the sign & as the same, and JOE'S and JOES too, and reading anything else that is not a letter A to Z or a digit as a space); principal city on record begins with the city you gave; ACTIVE) "
                    "· chosen by the user from a shortlist.")
    with_street = PICKED.model_copy(update={"city": "", "street": "Race Track Rd"})
    assert 'the business name "Invented Air Conditioning", the street "Race Track Rd"' in build(fx.LIEN_COMPANY, with_street).identification.text
    opened = render_markdown(build(fx.LIEN_COMPANY))
    assert "**How this company was identified:** opened by its document number, so no match level applies." in opened and "match level Strong" not in opened


@pytest.mark.parametrize("document_number", ALL_COMPANIES)
def test_no_report_holds_a_word_that_reassures_or_judges(document_number):
    # Rule W4. It fails on: clean, safe, risky, trustworthy, reliable, credit, score, recommend, and words that start with one of them.
    for identification in (None, PICKED, PICKED.model_copy(update={"level": "Possible", "tied_others": 3})):
        report = build(document_number, identification)
        text = render_markdown(report)
        assert BANNED.findall(text) == []
        assert text.count(W4_SENTENCE) == 1                               # on every report, with or without flags, in these exact words
        assert "*Sourced public-record facts, not advice. Verify on the official record before relying on them.*" in text
        assert (wording.NO_FLAGS in text) == (len(report.flags) == 0)     # the line is there exactly when no flag is shown


def test_the_check_for_banned_words_can_fail_and_the_fixed_wording_passes_it():
    assert BANNED.findall("No flags found, so this company looks clean. Credit scores are recommended.") == ["clean", "Credit", "score", "recommend"]
    assert BANNED.findall("A safe, reliable and trustworthy choice, not a risky one.") == ["safe", "reliable", "trustworthy", "risky"]   # the other four
    assert wording.BANNED_WORDS == W4_WORDS
    constants = [value for name, value in vars(wording).items() if name.isupper() and name != "BANNED_WORDS"]   # a constant's name is in capitals
    fixed = [value for value in constants if isinstance(value, str)]
    fixed += [item for value in constants if isinstance(value, (tuple, dict)) for item in (value.values() if isinstance(value, dict) else value)]
    assert len(fixed) > 40 and all(BANNED.findall(text) == [] for text in fixed)   # every constant of wording.py but the list of banned words itself


def test_three_lines_of_not_checked_say_coming_soon_and_no_other_line_does():
    # Andres approved the wording on Dec 17, 2026 (question Q126). Typed out, not read from wording.py, so that a changed constant fails here.
    # It fails if the Duval line loses the words, if they land on DBPR discipline or on any other line, or if the court or UCC line loses them.
    soon = [item for item in build(fx.NO_FLAG_COMPANY).sources_not_checked if item.endswith(" (coming soon)")]
    assert soon == [
        "Duval County recorded liens, tax warrants and judgments (coming soon)",
        "Court cases (coming soon)",
        "UCC (Uniform Commercial Code) filings (coming soon)",
    ]
    assert "coming soon" not in " ".join(fact.text for fact in build(fx.NO_FLAG_COMPANY).sources_checked)
    # The Duval line keeps the words when its source is listed as not checked under any label, because they follow the row's source.
    relabelled = [replace(row, label="Duval County recorded documents") if row.source == "duval" else row for row in fx.load_sources()]
    other = ReportBuilder(FakeReportBackend(fx.load_companies(), [], relabelled), today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None)
    assert "Duval County recorded documents (coming soon)" in other.sources_not_checked


def test_the_sources_lists_say_what_was_checked_through_which_date_and_what_was_not():
    report = build(fx.NO_FLAG_COMPANY)
    assert [fact.citation for fact in report.sources_checked] == [
        "Florida Division of Corporations company record (Sunbiz)",
        "Federal tax liens filed with the Florida Department of State",
        "Florida DBPR construction contractor licenses",
    ]                                                                     # only the three sources whose flags may be shown (rule W5)
    assert report.sources_checked[1].text.startswith("Federal tax liens filed with the Florida Department of State: data through 2026-11-16. ")
    assert report.sources_not_checked == (
        "Florida DBPR discipline records against construction license holders",
        "Duval County recorded liens, tax warrants and judgments (coming soon)",
    ) + wording.NOT_CHECKED_ALWAYS                                        # a hidden source is listed as NOT checked, never as checked
    assert "Court cases (coming soon)" in report.sources_not_checked and "UCC (Uniform Commercial Code) filings (coming soon)" in report.sources_not_checked
    text = render_markdown(report)
    assert text.index("## Sources checked") < text.index("## Not checked") < text.index("How this company was identified")
    for fact in report.sources_checked:                                   # every checked source is ON the page, with its date, its address and its fetch date
        assert f"- {fact.text} Source: [{fact.citation}]({fact.source_url}) · {fact.fetched_text}" in text
    assert "- Federal tax liens filed with the Florida Department of State: data through 2026-11-16." in text
    for item in report.sources_not_checked:                               # and so is everything that was NOT checked
        assert f"\n- {item}\n" in text
    assert "\n- Court cases (coming soon)\n" in text and "\n- Duval County recorded liens, tax warrants and judgments (coming soon)\n" in text
    # R: the order is the table's list_order whatever order a backend returns the rows in.
    backwards = FakeReportBackend(fx.load_companies(), [], list(reversed(fx.load_sources())))
    assert ReportBuilder(backwards, today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None).sources_checked == report.sources_checked


def test_a_report_is_refused_when_no_source_may_be_shown():
    # "No flags found in the sources checked." under an empty list of sources would be an all-clear about nothing.
    hidden_everything = [replace(row, is_shown=False) for row in fx.load_sources()]
    for sources in (hidden_everything, []):
        for document_number in (fx.NO_FLAG_COMPANY, fx.INACTIVE_COMPANY):  # with a flag or without one
            with pytest.raises(NoSourceChecked):
                ReportBuilder(FakeReportBackend(fx.load_companies(), [], sources), today=lambda: fx.BUILT_ON).build(document_number, None)
    with pytest.raises(ValueError, match="at least one source checked"):
        wording.summary_line(0, 0)
    with pytest.raises(ValueError, match="at least one source checked"):
        wording.summary_line(2, 0)


def test_the_identification_has_no_default_so_no_caller_can_drop_it_by_accident():
    with pytest.raises(TypeError, match="identification"):
        fx.builder().build(fx.NO_FLAG_COMPANY)                            # a caller must say None in so many words
    by_number = fx.builder().build(fx.NO_FLAG_COMPANY, None).identification.text
    assert by_number == "opened by its document number, so no match level applies." and "search" not in by_number   # it claims nothing about a search


def test_everything_stated_about_the_company_is_a_fact_with_the_company_records_source():
    report = build(fx.LIEN_COMPANY)
    assert [label for label, _ in report.company] == ["Legal name", "Document number", "Status with the state", "Entity type", "Date on record", "Principal address"]
    for _, fact in report.company + (("", report.company_source),):
        assert fact.source_url == "https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber"
        assert fact.citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000001"
        assert fact.fetched_at == datetime(2026, 10, 22, 19, 31, 31, tzinfo=timezone.utc) and fact.fetched_at_is_approximate is True
    values = {label: fact.text for label, fact in report.company}
    assert values["Entity type"] == "Florida limited liability company (LLC)"
    assert values["Date on record"] == "2019-05-06 (may be an effective date; confirm on the official record)"
    assert values["Principal address"] == "1 INVENTED WAY, BOYNTON BEACH, FL 33426"
    assert "data published 2026-10-07" in report.company_source.text
    # ...and the page shows it. Until leg C4 the row showed the citation alone, and the date the state published the file was on no page.
    assert ("| Official record | [Florida Division of Corporations (Sunbiz) record, document number T26000000001, data published 2026-10-07]"
            "(https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber) · fetched about 2026-10-22 |") in render_markdown(report)


def test_a_gap_in_the_states_record_is_said_and_never_filled_in():
    values = {label: fact.text for label, fact in build(fx.GAPS_COMPANY).company}
    assert (values["Date on record"], values["Principal address"]) == ("Not on record", "Not on record")
    assert values["Entity type"] == "TRUST"                               # a code with no label is shown as the state writes it
    text = render_markdown(build(fx.GAPS_COMPANY))
    assert "None" not in text
    no_status = replace(next(c for c in fx.load_companies() if c.document_number == fx.GAPS_COMPANY), status_code=None, filing_type=None)
    report = ReportBuilder(FakeReportBackend([no_status], [], fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.GAPS_COMPANY, None)
    values = {label: fact.text for label, fact in report.company}
    assert (values["Status with the state"], values["Entity type"]) == ("Not on record", "Not on record")
    assert report.flags == ()                                             # no status on record is not "inactive"


def test_a_fetch_time_in_another_zone_is_converted_and_one_with_no_zone_is_refused():
    company = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    lien = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY)
    eastern = replace(lien, document_number=fx.NO_FLAG_COMPANY, fetched_at=lien.fetched_at.astimezone(timezone(timedelta(hours=-5))))
    report = ReportBuilder(FakeReportBackend([company], [eastern], fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None)
    assert report.flags[0].fact.fetched_at == lien.fetched_at and report.flags[0].fact.fetched_at.utcoffset() == timedelta(0)
    naive = replace(eastern, fetched_at=lien.fetched_at.replace(tzinfo=None))
    with pytest.raises(ValueError, match="needs a time zone"):
        ReportBuilder(FakeReportBackend([company], [naive], fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None)


def test_a_number_that_names_no_company_or_is_not_a_number_at_all_is_not_found():
    class NeverAsked:
        def company(self, document_number):
            raise AssertionError("the backend was asked about something that is not a document number")

    for text in ("", "T2600000000X!", "../../etc", "t26000000001", "T260000000012345", "T26 000000001", "' or 1=1 --"):
        assert not looks_like_a_document_number(text)
        with pytest.raises(CompanyNotFound):
            ReportBuilder(NeverAsked()).build(text, None)                       # refused before any query is made
    assert looks_like_a_document_number("T26000000001") and looks_like_a_document_number("688030")
    with pytest.raises(CompanyNotFound):
        build("T26000000099")                                             # the right shape, and no such company


def test_the_functions_that_lay_out_a_report_or_talk_in_the_terminal_hold_no_sentence_of_their_own():
    # Every sentence must come from wording.py or from a mart column. A text of two or more words written inside these
    # functions would be wording nobody reviewed. Codes such as "company_record" and marks such as "|---|---|" are fine.
    def texts(code):
        for constant in code.co_consts:
            if isinstance(constant, str):
                yield constant
            elif hasattr(constant, "co_consts"):                          # a function or a comprehension nested inside
                yield from texts(constant)

    a_sentence = re.compile(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}")                # two words with a space between
    functions = (render_markdown, ReportBuilder.build, ReportBuilder.company_record_flags, ReportBuilder.linked_flags, candidate_for_page,
                 address_candidate_for_page, address_text, count_fact, address_counts,
                 terminal.run, terminal.show_shortlist, terminal.source_line, terminal.pick, terminal.read_note, terminal.others_at_the_same_level,
                 terminal.save_report, terminal.show_address_results, terminal.by_address)
    for function in functions:
        written = [text for text in texts(function.__code__) if text != function.__doc__ and a_sentence.search(text)]
        assert written == [], (function.__name__, written)
    # A sentence kept in a module-level name and printed from there would slip past the check above, so those are read too.
    for module in (builder_module, terminal):
        kept = [name for name, value in vars(module).items() if isinstance(value, str) and not name.startswith("__") and a_sentence.search(value)]
        assert kept == [], (module.__name__, kept)
    # main() is not in the list: it holds the connection text "dbname=datum_dev" and prints nothing itself.


def test_a_search_result_becomes_a_page_candidate_whose_name_and_place_are_facts():
    companies = {c.document_number: c for c in fx.load_companies()}
    found = SearchCandidate(company=companies[fx.LIEN_COMPANY], similarity=100, city_match=True, exact_name=True, every_word=True)
    candidate = candidate_for_page(found, "Strong", city_given=True)
    assert (candidate.name.text, candidate.place.text, candidate.level) == ("INVENTED AIR CONDITIONING, LLC", "BOYNTON BEACH, FL", "Strong")
    assert candidate.street.text == "1 INVENTED WAY"                      # the street line of the principal address, as the state has it (Dec 18, 2026)
    assert [reason.text for reason in candidate.evidence] == ["name matches (ignoring capitals and legal endings such as LLC, INC or CORP, counting the word AND and the sign & as the same, and JOE'S and JOES too, and reading anything else that is not a letter A to Z or a digit as a space)", "principal city on record begins with the city you gave", "ACTIVE"]
    for fact in (candidate.name, candidate.place, candidate.street) + candidate.evidence:   # rule W1: the status, the city and the street are stated with their source, like the name
        assert fact.source_url == companies[fx.LIEN_COMPANY].source_url and fact.fetched_at_is_approximate is True
        assert fact.citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000001"
    assert candidate.mark is None                                         # an active company carries no mark (rule S10)
    marked = candidate_for_page(SearchCandidate(company=companies[fx.INACTIVE_COMPANY], similarity=100, city_match=False, exact_name=True, every_word=True), "Likely", city_given=True)
    assert marked.mark.text == "Inactive with the state" and marked.mark.source_url == companies[fx.INACTIVE_COMPANY].source_url   # the mark is a Fact with the company record's source
    assert marked.mark.citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000003"
    assert [reason.text for reason in marked.evidence][-1].startswith("principal city on record is TAMPA")   # and the status is not said again among the reasons
    no_city = candidate_for_page(SearchCandidate(company=companies[fx.GAPS_COMPANY], similarity=90, city_match=False, exact_name=False, every_word=False), "Possible", city_given=True)
    assert no_city.place is None                                          # no city on record: no place is shown
    # The same for the street: a record with none, or with spaces only, gives no line, and nothing is made up in its place.
    for missing in (None, "", "   "):
        bare = replace(companies[fx.LIEN_COMPANY], principal_address_1=missing)
        assert candidate_for_page(replace(found, company=bare), "Strong", city_given=True).street is None
    # And the line is the record's street and nothing else: no city, state or ZIP code is joined to it, and no person's name is read from anywhere.
    spaced = replace(companies[fx.LIEN_COMPANY], principal_address_1=" 12  INVENTED TRACK RD STE 4 ")
    assert candidate_for_page(replace(found, company=spaced), "Strong", city_given=True).street.text == "12  INVENTED TRACK RD STE 4"
    # A line that says "in care of", or holds no digit, can carry a person's name, and a card shows none of it: not the name,
    # and not the part after it either. Every line here is invented.
    for held_back in ("C/O INVENTED PERSON 12 INVENTED WAY", "c/o Invented Person", "C/0 INVENTED HOLDINGS 5 INVENTED WAY", "12 INVENTED WAY C/O I PERSON",
                      "% INVENTED PERSON 12 INVENTED WAY", "%INVENTED 12 INVENTED WAY", "ATTN: I PERSON 12 INVENTED WAY", "ATTENTION I PERSON 9 INVENTED WAY",
                      "CARE OF I PERSON 12 INVENTED WAY", "c/o Invented Person 12 Invented Way", "Attn I Person 12 Invented Way", "INVENTED PERSON", "ONE INVENTED PLAZA",
                      # a percent sign in the middle of a line; a mark that touches a comma or a digit on either side; each mark in lower case
                      "12 INVENTED WAY % INVENTED PERSON", "12 INVENTED WAY,C/O I PERSON", "12 INVENTED WAY STE 4C/O I PERSON", "12 INVENTED WAY ATTN2 I PERSON",
                      "Care of I Person 12 Invented Way", "attention I Person 9 Invented Way", "c/0 Invented Holdings 5 Invented Way",
                      # the rarer spellings: spaces or a backslash in the mark, a colon or a period behind ATT, and the name glued to the mark
                      "C / O INVENTED PERSON 12 INVENTED WAY", "C/ O INVENTED 12", "C\\O INVENTED PERSON 12", "C/OINVENTED 12", "ATT: I PERSON 12", "ATT. I PERSON 12", "ATTN:INVENTED 12", "ATTNINVENTED PERSON 12",
                      "ATT I PERSON 12", "ATT- I PERSON 12", "ATTEN: I PERSON 12", "ATTENTIONINVENTED 12", "CARE  OF I PERSON 12", "CAREOF I PERSON 12", "CARE OFINVENTED 12",
                      "1 INVENTED STC/O I PERSON", "1 INVENTED STATTN: I PERSON", "C.O. I PERSON 12", "C//O I PERSON 12", "C-O I PERSON 12", "\u2105 I PERSON 12"):
        assert street_for_card(held_back) == "", held_back
        assert candidate_for_page(replace(found, company=replace(spaced, principal_address_1=held_back)), "Strong", city_given=True).street is None, held_back
    # The marks are read as words of their own: a street that merely holds their letters is shown.
    # Nor is a line changed in any way but its outer spaces: mixed case stays, and a digit counts wherever it stands.
    for shown in ("12 ATTNEY ROW", "7 CARE OFFICE PARK", "450 MCINVENTED RD", "PO BOX 12", "1 INVENTED WAY STE C/1", "12 MEDICARE OF INVENTED BLVD", "12 Attney Row",
                  "12 MATT. ROW", "12 ATTIC WAY", "12 ABC/OCEAN WAY", "12 C OCEAN WAY", "12 CO RD 210", "#12 INVENTED WAY"):
        assert street_for_card(f"  {shown} ") == shown
    assert street_for_card(None) == street_for_card("") == street_for_card("   ") == ""
    # The head of a report repeats the address as a card lays it out, under the same rule, and the row of the table is never changed by it.
    whole = fx.builder().build(fx.LIEN_COMPANY, None)
    assert (whole.head_street.text, whole.head_place.text) == ("1 INVENTED WAY", "BOYNTON BEACH, FL")
    assert dict(whole.company)[wording.LABEL_ADDRESS].text == "1 INVENTED WAY, BOYNTON BEACH, FL 33426"
    for fact in (whole.head_street, whole.head_place):                    # each line of the head is a Fact with the company record's source (rule W1)
        assert fact.source_url == companies[fx.LIEN_COMPANY].source_url and fact.citation == whole.company[0][1].citation
    gaps = fx.builder().build(fx.GAPS_COMPANY, None)
    assert gaps.head_street is None and gaps.head_place is None
    in_care_of = [replace(company, principal_address_1="% INVENTED PERSON 12 INVENTED WAY") if company.document_number == fx.LIEN_COMPANY else company for company in fx.load_companies()]
    held = ReportBuilder(FakeReportBackend(in_care_of, fx.load_flags(), fx.load_sources()), lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None)
    assert held.head_street is None and held.head_place.text == "BOYNTON BEACH, FL"   # question Q140: the care-of line is hidden, and the city and state stand alone
    assert dict(held.company)[wording.LABEL_ADDRESS].text == "BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"   # decision d80: the row leaves it out too
    assert "PERSON" not in held.model_dump_json() and "PERSON" not in render_markdown(held)
    # A record with a city and no street line shows the city and state alone as well, and its row still says the city.
    for missing in (None, "   "):
        no_street = [replace(company, principal_address_1=missing) if company.document_number == fx.LIEN_COMPANY else company for company in fx.load_companies()]
        bare = ReportBuilder(FakeReportBackend(no_street, fx.load_flags(), fx.load_sources()), lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None)
        assert bare.head_street is None and bare.head_place.text == "BOYNTON BEACH, FL" and dict(bare.company)[wording.LABEL_ADDRESS].text.endswith("BOYNTON BEACH, FL 33426")
    # The second address line (decision d43): the row shows both lines as the state has them, but for one with a care-of mark. The head shows each line that a card
    # could show, so a suite stands behind its street, and the street is found when the first line is a care-of line or a building's name.
    # A name can run on from a care-of line into the second, so a second line that begins with a word stays out, unless it is a unit behind a street.
    for first, second, head, row in (
        ("1 INVENTED WAY", "SUITE 400", "1 INVENTED WAY, SUITE 400", "1 INVENTED WAY, SUITE 400, BOYNTON BEACH, FL 33426"),
        ("C/O INVENTED PERSON", "1 INVENTED WAY", "1 INVENTED WAY", "1 INVENTED WAY, BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
        ("INVENTED PLAZA", "1 INVENTED WAY", "1 INVENTED WAY", "INVENTED PLAZA, 1 INVENTED WAY, BOYNTON BEACH, FL 33426"),
        ("1 INVENTED WAY", "#400", "1 INVENTED WAY, #400", "1 INVENTED WAY, #400, BOYNTON BEACH, FL 33426"),
        ("C/O", "INVENTED PERSON 12 INVENTED WAY", None, "BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
        ("1 INVENTED WAY C/O INVENTED", "PERSON 2ND FLOOR", None, "BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
        ("C/O INVENTED PERSON", "SUITE 4 PERSON", None, "BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
        ("1 INVENTED WAY", "STE 4 C/O I PERSON", "1 INVENTED WAY", "1 INVENTED WAY, BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
        ("C/O INVENTED PERSON", "ATTN I PERSON 7", None, "BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
        ("1 INVENTED WAY", "INVENTED PERSON 7", "1 INVENTED WAY", "1 INVENTED WAY, INVENTED PERSON 7, BOYNTON BEACH, FL 33426"),
        ("1 INVENTED WAY", "LOTTE PERSON 7", "1 INVENTED WAY", "1 INVENTED WAY, LOTTE PERSON 7, BOYNTON BEACH, FL 33426"),
        ("INVENTED TOWER", "SUITE 400", None, "INVENTED TOWER, SUITE 400, BOYNTON BEACH, FL 33426"),   # a suite alone is no street
        ("1 INVENTED WAY", "ATTN: I PERSON 7", "1 INVENTED WAY", "1 INVENTED WAY, BOYNTON BEACH, FL 33426 (a \"care of\" line is left out)"),
    ):
        two_lines = [replace(company, principal_address_1=first, principal_address_2=second) if company.document_number == fx.LIEN_COMPANY else company for company in fx.load_companies()]
        both = ReportBuilder(FakeReportBackend(two_lines, fx.load_flags(), fx.load_sources()), lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None)
        assert (both.head_street and both.head_street.text, dict(both.company)[wording.LABEL_ADDRESS].text) == (head, row)
    # And a street never waits on a city at the head either. A state alone is no place, on a card or at the head.
    cityless = [replace(company, principal_city=None) if company.document_number == fx.LIEN_COMPANY else company for company in fx.load_companies()]
    streeted = ReportBuilder(FakeReportBackend(cityless, fx.load_flags(), fx.load_sources()), lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None)
    assert streeted.head_street.text == "1 INVENTED WAY" and streeted.head_place is None
    # A street never waits on a city: a record with a street and no city gives the street and no place.
    street_only = candidate_for_page(replace(found, company=replace(spaced, principal_city=None)), "Possible", city_given=True)
    assert street_only.place is None and street_only.street.text == "12  INVENTED TRACK RD STE 4"
    # A company found through its trade name alone is a card that can be picked like any other, and carries its street.
    by_trade_name = candidate_for_page(replace(found, found_by_registered_name=False), "Possible", city_given=True)
    assert by_trade_name.street.text == "1 INVENTED WAY"
    # The companies listed under a shortlist cannot be picked from there, and carry none (question Q140). Everything else on them is the same.
    under_the_list = candidate_for_page(found, "Strong", city_given=True, with_street=False)
    assert under_the_list.street is None and candidate.model_copy(update={"street": None}) == under_the_list
    assert [reason.text for reason in no_city.evidence] == ["name is similar (90/100)", "no principal city on record for this company", "ACTIVE"]


def test_a_card_carries_its_status_tag_and_its_matched_trade_name_each_with_its_own_source():
    # The card's tag and pill are Facts (Dec 18, 2026, question Q146). The tag cites the company's record. The pill cites the registration,
    # which is another record with another fetch time. This fails if one loses its source or takes the wrong one.
    companies = {c.document_number: c for c in fx.load_companies()}
    company = companies[fx.NO_FLAG_COMPANY]
    registered = sunny_subs(company)
    found = SearchCandidate(company=company, similarity=41, city_match=False, exact_name=False, every_word=False, trade_name=registered,
                            trade_every_word=True, trade_similarity=100, found_by_registered_name=False, trade_place_agrees=True, trade_place_by_county=True)
    card = candidate_for_page(found, "Possible", city_given=True)
    assert card.status.text == "Active with the state" and card.status.citation == card.name.citation and card.status.source_url == company.source_url
    assert card.trade_name.text == "INVENTED SUNNY SUBS"                   # the matched name alone, as the registration writes it
    assert card.trade_name.citation == "Florida Division of Corporations fictitious name registration X26000900001"
    assert card.trade_name.fetched_at == registered.fetched_at and card.trade_name.source_url == registered.source_url
    assert [reason.text for reason in card.evidence][-1] == "ACTIVE"      # the terminal's reasons are unchanged
    # A company the search matched by no trade name has no pill, and the three statuses give the three tags.
    plain = SearchCandidate(company=companies[fx.LIEN_COMPANY], similarity=100, city_match=True, exact_name=True, every_word=True, city_in_name=True)
    exact = candidate_for_page(plain, "Strong", city_given=True)
    assert exact.trade_name is None and exact.trade_source is None and exact.trade_source_opens == ""
    inactive = candidate_for_page(replace(plain, company=companies[fx.INACTIVE_COMPANY]), "Likely", city_given=False)
    assert inactive.status.text == inactive.mark.text == "Inactive with the state"
    no_status = candidate_for_page(replace(plain, company=replace(companies[fx.LIEN_COMPANY], status_code=None)), "Strong", city_given=False)
    assert no_status.status.text == "Status not on record"                # a gap in the record is said, and never filled in
    assert candidate_for_page(replace(plain, company=replace(companies[fx.LIEN_COMPANY], principal_city=None)), "Likely", city_given=True).place is None


def sunny_subs(company, **changes):
    """An invented trade name of this company, registered in Duval County with a mailing address in Jacksonville."""
    return replace(TradeName(
        document_number=company.document_number, trade_name="INVENTED SUNNY SUBS", registration_number="X26000900001", status="active",
        filed_date=date(2026, 8, 31), expiration_date=date(2031, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
        fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,
        registration_county="DUVAL", mailing_city="JACKSONVILLE", mailing_zip="32259"), **changes)


def reasoned(company, typed, city="", zip_code="", street="", trade_name=None, sites=()):
    """The card of one company with its reasons, through the real ranking, the real comparison behind the label and the real sentences."""
    found = rank([] if trade_name else [company], typed, city, limit=None, trade_names=[(company, trade_name)] if trade_name else [], zip_code=zip_code)
    fit = what_fits(Found(found, {company.document_number: sites} if sites else {}), typed, city, zip_code, street=street)[company.document_number]
    compared = bool(city or zip_code or street)
    card = with_locations(candidate_for_page(found[0], "Possible", bool(city)), sites, typed)
    return with_reasons(card, found[0], fit, typed, compared, city, bool(zip_code)), wording.MATCH_LABELS[fit.name, ("apart" if fit.agrees is None else fit.agrees) if compared else None]


def test_each_reason_is_short_follows_the_label_and_cites_the_record_it_states():
    # Andres, Dec 24, 2026. Every kind of match, with the label a card shows, the sentences of the fold and the one line a card may need. The
    # words are typed out. It fails if a sentence and a label disagree, if a sentence cites another record than the one it states, or if the
    # card says more than it needs: it has a line of its own only when the place comes from a record that the address on it doesn't show.
    own = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY), entity_name="INVENTED HARBOR LLC", name_key="INVENTED HARBOR LLC",
                  principal_address_1="12 QUARTZ RD", principal_city="ST. AUGUSTINE", principal_state="FL", principal_zip="320841234")
    trade, company, by_name = sunny_subs(own), "company", "registration"
    both, only, close, place_only = "Name and place match", "Only the name matches", "Similar name only", "Similar name, place matches"
    cases = [
        (dict(typed="Invented Harbor"), "Name matches", [("The name you typed.", company)], None),
        (dict(typed="Invented Harbor", city="Saint Augustine"), both, [("The name you typed, and its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Harbor", zip_code="32084"), both, [("The name you typed, and its principal address is in St. Augustine, ZIP code 32084.", company)], None),
        (dict(typed="Invented Harbor", street="12 Quartz Rd", city="Saint Augustine"), both,
         [("The name you typed.", company), ("Its principal address is at the house number and street you typed, in St. Augustine.", company)], None),
        (dict(typed="Harbor", city="Saint Augustine"), both, [("Its name holds every word you typed.", company), ("Its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Harbor", city="Tampa"), only, [("The name you typed.", company), ("Its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Harbor", zip_code="32250"), only, [("The name you typed.", company), ("Its principal address is in St. Augustine, ZIP code 32084.", company)], None),   # both, so that a city that has the typed ZIP code too doesn't read as a contradiction
        (dict(typed="Invented Harbor L.L.C.", city="Saint Augustine"), both, [("The name you typed, and its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Harbor Inc", city="Saint Augustine"), both,
         [("The name you typed, and its principal address is in St. Augustine.", company)], None),   # the page says once, above the reasons, that they leave the ending out
        (dict(typed="Harbor Inc"), "Name matches", [("Its name holds every word you typed.", company)], None),
        (dict(typed="Sunny Subs LLC", trade_name=trade), "Name matches", [("Its trade name holds every word you typed.", by_name)], None),
        (dict(typed="The Harbor and Invented"), "Name matches", [("Its name holds every word you typed.", company)], None),   # and "the" and "and"
        (dict(typed="Invented Sunny Subs LLC", trade_name=replace(trade, trade_name="INVENTED SUNNY SUBS INC")), "Name matches", [("Its trade name is the name you typed.", by_name)], None),   # a trade name's ending is left out as a registered name's is
        (dict(typed="Invented+ Harbor"), "Name matches", [("Its name matches the one you typed.", company)], None),   # the rules read + as a space. The sentence says no more than the label
        (dict(typed="Invented+ Harbor", city="Saint Augustine"), both, [("Its name matches the one you typed.", company), ("Its principal address is in St. Augustine.", company)], None),
        (dict(typed="Sunny Sub's", trade_name=trade, zip_code="32259"), both, [("Its trade name matches the one you typed, and was registered with a mailing address in ZIP code 32259.", by_name)],
         "The place matches through its trade name, which was registered with a mailing address in ZIP code 32259."),
        (dict(typed="Invented Harbr", city="Tampa"), close, [("A similar name.", company), ("Its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Harbr", city="Saint Augustine"), place_only, [("A similar name.", company), ("Its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Sunny Subs", trade_name=trade), "Name matches", [("Its trade name is the name you typed.", by_name)], None),
        (dict(typed="Sunny Subs", trade_name=trade, city="Tampa"), only, [("Its trade name holds every word you typed.", by_name), ("Its principal address is in St. Augustine.", company)], None),
        (dict(typed="Invented Sunny Subs", trade_name=trade, zip_code="32259"), both,
         [("Its trade name is the name you typed, and was registered with a mailing address in ZIP code 32259.", by_name)],
         "The place matches through its trade name, which was registered with a mailing address in ZIP code 32259."),
        (dict(typed="Sunny Subs", trade_name=trade, city="Duval"), both, [("Its trade name holds every word you typed, and was registered with Duval as its county.", by_name)],
         "The place matches through its trade name, which was registered with Duval as its county."),
        (dict(typed="Invented Suny Sub", trade_name=trade, city="Jacksonville"), place_only, [("Its trade name is similar, and was registered with a mailing address in Jacksonville.", by_name)],
         "The place matches through its trade name, which was registered with a mailing address in Jacksonville."),
    ]
    for asked, label, sentences, line in cases:
        card, shown = reasoned(own, **asked)
        cites = {card.source.citation: company, "Florida Division of Corporations fictitious name registration X26000900001": by_name}
        assert (shown, [(reason.text, cites[reason.citation]) for reason in card.why]) == (label, sentences), asked
        assert [reason.text for reason in card.reasons] == ([line] if line else []), asked
        assert all(cites[reason.citation] == by_name and reason.fetched_at == trade.fetched_at for reason in card.reasons)
    away, _ = reasoned(replace(own, principal_city="ATLANTA", principal_state="GA"), "Invented Harbor", city="Tampa")
    assert away.why[1].text == "Its principal address is in Atlanta, GA."  # another state is said, because the page is about Florida
    blank, _ = reasoned(replace(own, principal_city=None), "Invented Harbor", city="Tampa")
    assert blank.why[1].text == "No principal city is on record."          # a gap is said as a gap
    in_name, _ = reasoned(replace(own, entity_name="INVENTED HARBOR TAMPA LLC", name_key="INVENTED HARBOR TAMPA LLC"), "Invented Harbor", city="Tampa")
    assert [reason.text for reason in in_name.why][1:] == ["Its principal address is in St. Augustine.", "Its name holds every word of the city you typed."]
    apart, _ = reasoned(replace(own, entity_name="INVENTED'S MIAMI HARBOR LLC", name_key="INVENTED S MIAMI HARBOR LLC"), "Invented Harbor", city="S. Miami")
    assert [reason.text for reason in apart.why][1:] == ["Its principal address is in St. Augustine."]   # the S of INVENTED'S is not the S of S. Miami, though the order of the list reads it so
    turned, _ = reasoned(replace(own, entity_name="INVENTED HARBOR OF CITY PLANT LLC", name_key="INVENTED HARBOR OF CITY PLANT LLC"), "Invented Harbor", city="Plant City")
    assert turned.why[-1].text == "Its name holds every word of the city you typed."   # the words can stand in another order, so it does not say that the name holds Plant City


def test_a_reason_that_rests_on_a_location_cites_the_location_and_the_card_says_it_only_when_no_location_is_in_view():
    own = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY), entity_name="LEGAL HOLDINGS LLC", name_key="LEGAL HOLDINGS LLC", principal_city="TAMPA", principal_zip="33601")
    permit = "Florida food store permit 9001"

    def lines(typed, *stores, **asked):
        card, label = reasoned(own, typed, sites=tuple(Site((store,)) for store in stores), **asked)
        return label, [(reason.text, reason.citation) for reason in card.why], card

    sign = fx.a_location("9001", "QUILL & FERN #4", own.document_number)    # in Boynton Beach, ZIP code 33426
    label, why, card = lines("quill and fern", sign, zip_code="33426")
    assert label == "Name and place match" and why == [("The name QUILL & FERN #4, on record for one of its locations, holds every word you typed.", permit), ("It has a location on record in Boynton Beach, ZIP code 33426.", permit)]
    assert card.reasons == () and card.sites.trades_as.text == "QUILL & FERN #4"   # the pill says it
    label, why, card = lines("quill and fern", fx.a_location("9002", "QUILL & FERN #5", own.document_number, "7 INVENTED AVE", zip5="33101", city="MIAMI"), fx.a_location("9001", "OTHER SIGN", own.document_number), zip_code="33426")
    assert label == "Name and place match different records" and why == [("The name QUILL & FERN #5, on record for one of its locations, holds every word you typed.", "Florida food store permit 9002"),
                                                                        ("It has a location on record in Boynton Beach, ZIP code 33426, under another name.", permit)]
    assert card.sites.first is None and [reason.text for reason in card.reasons] == ["The name matches through QUILL & FERN #5, a location on record.", "The place matches through another location on record."]   # nothing in view has either
    # The location in view has another name than the typed one, and the one with the typed name is in another town: the card has to say where the name came from.
    found = rank([own], "quill and fern", "", limit=None, zip_code="33426")
    stores = (Site((fx.a_location("9001", "OTHER SIGN", own.document_number),)), Site((fx.a_location("9002", "QUILL & FERN #5", own.document_number, "7 INVENTED AVE", zip5="33101", city="MIAMI"),)))
    card = with_locations(candidate_for_page(found[0], "Possible", False), stores, "quill and fern", "33426", place_given=True)
    card = with_reasons(card, found[0], what_fits(Found(found, {own.document_number: stores}), "quill and fern", zip_code="33426")[own.document_number], "quill and fern", True, "", True)
    assert card.sites.first.name.text == "OTHER SIGN" and card.sites.trades_as is None and [reason.text for reason in card.reasons] == ["The name matches through QUILL & FERN #5, a location on record."]
    # A company that is not active trades as nothing today, so it has no pill and may show no location. Then the card itself says where the name came from.
    gone = replace(own, status_code="I")
    card, _ = reasoned(gone, "quill and fern", sites=(Site((sign,)),))
    out_of_view = with_reasons(card.model_copy(update={"sites": None}), rank([gone], "quill and fern", "", limit=None)[0],
                               what_fits(Found(rank([gone], "quill and fern", "", limit=None), {gone.document_number: (Site((sign,)),)}), "quill and fern")[gone.document_number], "quill and fern", False, "")
    assert [(reason.text, reason.citation) for reason in out_of_view.reasons] == [("The name matches through QUILL & FERN #4, a location on record.", permit)]


def test_the_line_about_a_trade_name_is_a_fact_with_the_registrations_own_source_and_fetch_time():
    # Leg F2. The line states what the fictitious-name register says, which is another record than the company's own and was
    # fetched at another time. Before leg F2 every reason carried the company record's source, and this test fails on that.
    company = {c.document_number: c for c in fx.load_companies()}[fx.NO_FLAG_COMPANY]
    registered = TradeName(
        document_number=company.document_number, trade_name="INVENTED SUNNY SUBS", registration_number="X26000900001", status="active",
        filed_date=date(2026, 8, 31), expiration_date=date(2031, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
        fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,
    )
    found = SearchCandidate(company=company, similarity=61, city_match=False, exact_name=False, every_word=False,
                            trade_name=registered, trade_every_word=True, trade_similarity=100)
    candidate = candidate_for_page(found, "Possible", city_given=False)
    name_line, trade_line, status_line = candidate.evidence
    assert trade_line.text == "registered with the state to trade under the name INVENTED SUNNY SUBS (fictitious name registration X26000900001)"
    # The registration as a source of the card: its number, its address, its citation and its fetch time. It fails if the line takes the company
    # record's source or loses the number. The address is the state's search page, so the card says what the link opens.
    assert candidate.trade_source == trade_line.model_copy(update={"text": "Trade name registration X26000900001"})
    assert candidate.trade_source_opens == "the state's search page"
    assert candidate_for_page(replace(found, trade_name=None, trade_every_word=False, trade_similarity=0), "Possible", city_given=False).trade_source is None
    # Question Q79 (Dec 18, 2026). A number in the register's shape, G and eleven digits (this one is invented), gets the address of the
    # registration's own page, typed out here. Only the card's source line changes: its address and its number. The citation and the
    # fetch time stay the registration's, and each reason line keeps the address the register's row carries.
    invented = "G" + "00" + "999" + "123456"   # built from pieces and not written out: no file of the repo may hold a number of the real shape.
                                               # Mixed digits, so a rule for zeros alone fails
    page = "https://dos.sunbiz.org/scripts/ficidet.exe?action=DETREG&docnum=" + invented + "&rdocnum=" + invented
    direct = candidate_for_page(replace(found, trade_name=replace(registered, registration_number=invented)), "Possible", city_given=False)
    assert direct.trade_source == direct.evidence[1].model_copy(update={"text": "Trade name registration " + invented, "source_url": page}) and direct.trade_source_opens == ""
    assert direct.evidence[1].source_url == "https://dos.fl.gov/sunbiz/search/" and invented in direct.evidence[1].citation
    assert registration_page(invented) == page
    # Anything that is not exactly G and eleven digits builds no address, so no other text can reach the link.
    for other in ("X26000900001", invented.lower(), invented[:-1], invented + "0", invented + "\n", " " + invented, invented[:-1] + "&", invented[:6] + " " + invented[7:],
                  "G" + "\u0661" * 11, "G" + "\uff11" * 11, "", None):   # the two before the last: digits of another script, which \d would accept
        assert registration_page(other) is None, other
    assert trade_line.source_url == "https://dos.fl.gov/sunbiz/search/"
    assert trade_line.citation == "Florida Division of Corporations fictitious name registration X26000900001"
    assert trade_line.fetched_at == registered.fetched_at and trade_line.fetched_at_is_approximate is False   # measured, where the company record's is an estimate
    for fact in (candidate.name, name_line, status_line):                # everything else is still cited to the company's own record
        assert fact.source_url == company.source_url and fact.citation.endswith("document number " + fx.NO_FLAG_COMPANY)
        assert fact.fetched_at_is_approximate is True
    assert candidate.level == "Possible"                                  # the level handed in is the level shown: a trade name changes none
    plain = candidate_for_page(replace(found, trade_name=None, trade_every_word=False, trade_similarity=0), "Possible", city_given=False)
    assert [reason.text for reason in plain.evidence] == [name_line.text, status_line.text]   # and with no trade name the line is not there


def test_a_name_with_a_table_mark_in_it_does_not_break_the_table():
    company = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY), entity_name="INVENTED A|B LLC")
    text = render_markdown(ReportBuilder(FakeReportBackend([company], [], fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None))
    assert "| Legal name | INVENTED A\\|B LLC |" in text


class RecordingConnection:
    """Stands in for a psycopg connection: it keeps what it was asked and answers from the fixture rows."""

    def __init__(self, rows):
        self.rows, self.asked = rows, []

    def execute(self, sql, params=None):
        self.asked.append((sql, params))
        return self

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def test_the_postgres_backend_sends_the_document_number_as_a_value_and_asks_for_shown_flags_only():
    for sql in (PostgresReportBackend.COMPANY_SQL, PostgresReportBackend.FLAGS_SQL):
        assert sql.count("%(document_number)s") == 1 and "'" not in sql.replace("'principal_address_2'", "") and "{" not in sql
    assert PostgresReportBackend.FLAGS_SQL.endswith("from company_flags where document_number = %(document_number)s and is_shown")
    assert "company_possible_matches" not in PostgresReportBackend.COMPANY_SQL + PostgresReportBackend.FLAGS_SQL + PostgresReportBackend.SOURCES_SQL
    lien = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY)
    as_a_row = tuple(getattr(lien, name) for name in ("document_number", "flag_type", "fact_date", "status", "status_note", "source", "source_record_id",
                                                      "source_url", "citation", "fetched_at", "caveat", "is_shown", "fetched_at_is_approximate"))
    conn = RecordingConnection([as_a_row])
    backend = PostgresReportBackend(conn)
    assert conn.asked[0] == ("select set_config('TimeZone', %s, false)", ("UTC",))   # this session only: fetch times come back in UTC
    assert backend.flags("T1'; drop table company_flags; --") == [lien]   # the columns map onto FlagRow's fields in order
    assert conn.asked[-1][1] == {"document_number": "T1'; drop table company_flags; --"} and "drop table" not in conn.asked[-1][0]
    assert PostgresReportBackend(RecordingConnection([])).company("T26000000001") is None


def test_a_report_reads_the_second_address_line_and_still_opens_on_a_database_loaded_before_it():
    company = next(c for c in fx.load_companies() if c.document_number == fx.LIEN_COMPANY)
    row = tuple(getattr(company, column) for column in COMPANY_COLUMNS)
    assert PostgresReportBackend(RecordingConnection([row + ("SUITE 400",)])).company(fx.LIEN_COMPANY) == replace(company, principal_address_2="SUITE 400")
    assert PostgresReportBackend(RecordingConnection([row + (None,)])).company(fx.LIEN_COMPANY) == company   # what to_jsonb gives for a column that is not there
    assert "to_jsonb(company_search) ->> 'principal_address_2'" in PostgresReportBackend.COMPANY_SQL          # a plain column name would be an error there
    assert "principal_address_2" not in COMPANY_COLUMNS                   # the search would read it for every company, and it would fail before the load


def test_a_company_found_by_its_address_says_so_on_its_report_and_claims_no_match_level():
    # Phase D, leg D1. The identification line is built from the extracted street and city, and it carries the company record's source.
    how = Identification(found_by="address", street="1 invented wy", city="Boynton Beach", tied_others=1)
    report = fx.builder().build(fx.LIEN_COMPANY, how)
    assert report.identification.text == (
        'from the street "1 invented wy", the city "Boynton Beach" · found by its principal address on record · chosen by the user from the active '
        "companies listed. 1 other active company was listed with it. " + wording.address_compared_text("1", city_given=True))   # the one description, with the typed house number
    assert report.identification.citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000001"
    assert report.caution == "" and "match level" not in render_markdown(report)   # no level was claimed, so there is nothing to caution about


def test_the_house_number_on_an_address_report_is_the_one_the_search_compared():
    # Review of Nov 26, 2026. The report names the house number as street_parts() reads it, which is the number the address search
    # compared and the results page shows: "12-b" is simplified to the words 12 and B, and 12 is the house number.
    how = Identification(found_by="address", street="12-b invented wy")
    text = fx.builder().build(fx.LIEN_COMPANY, how).identification.text
    assert text.endswith(wording.address_compared_text("12", city_given=False)) and "house number 12," in text
    # A street with no house number can never come from an address search, which compares nothing without one. A report built from
    # such a street would describe a comparison that never ran, so the builder refuses it.
    with pytest.raises(NoHouseNumber):
        fx.builder().build(fx.LIEN_COMPANY, Identification(found_by="address", street="main st"))


def test_a_company_on_an_address_list_shows_its_address_as_the_state_has_it():
    companies = {c.document_number: c for c in fx.load_companies()}
    shown = address_candidate_for_page(companies[fx.NO_FLAG_COMPANY])
    assert (shown.name.text, shown.address.text) == ("INVENTED ELECTRIC LLC", "5 INVENTED WAY, MIAMI, FL 33130")
    assert shown.address.source_url == companies[fx.NO_FLAG_COMPANY].source_url and shown.address.fetched_at_is_approximate is True   # rule W1: the address is a Fact
    assert shown.address.citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000005"
    assert address_text(companies[fx.GAPS_COMPANY]) == ""                 # no address on record: nothing is made up, and the report says "Not on record"


def test_a_count_of_companies_cites_the_records_it_was_made_from_and_is_as_fresh_as_its_oldest_input():
    # CLAUDE.md rule 3: a derived value carries its inputs' provenance. "2 inactive companies ..." is derived from two company records.
    base = next(c for c in fx.load_companies() if c.document_number == fx.INACTIVE_COMPANY)
    older = replace(base, fetched_at=base.fetched_at - timedelta(days=30), fetched_at_is_approximate=False)
    counted = count_fact("2 inactive companies also match and are not listed.", (base, older))
    assert counted.text.startswith("2 inactive companies") and counted.citation == "Florida Division of Corporations (Sunbiz) company records"
    assert counted.source_url == base.source_url and counted.fetched_at == older.fetched_at   # the OLDEST fetch time of the two
    assert counted.fetched_at_is_approximate is True                      # one of the two times is an estimate, so the count's is
    assert count_fact("x", (older,)).fetched_at_is_approximate is False and count_fact("", ()) is None   # no companies: no sentence and no fact


# --- The summary at the top (Phase D, leg D2; working rule S9) ------------------------------------------

MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")   # typed out, not read from wording.py
SUMMARY = re.compile(r"\*\*((Active|Inactive) with the state as of ([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\. (.+?), on record since (\d{4})\. (No flags found in the sources checked\.|(\d+) flags? found in \d+ sources? checked\.(?: (\d+) closed liens? (?:is|are) shown below\.)?))\*\*")
FIVE_REPORTS = (fx.LIEN_COMPANY, fx.LICENSE_COMPANY, fx.INACTIVE_COMPANY, fx.NEW_COMPANY, fx.NO_FLAG_COMPANY)   # the five kinds of report leg C3 built


def table_row(text, label):
    """The value of one row of the company record table in a rendered report."""
    return re.search(rf"^\| {re.escape(label)} \| (.+) \|$", text, flags=re.M).group(1)


@pytest.mark.parametrize("document_number", FIVE_REPORTS)
def test_the_summary_at_the_top_agrees_with_the_facts_below_it(document_number):
    # The summary is built from the same values as the rows under it. This test reads both off the RENDERED report and compares
    # them, so it fails if the two ever come from different places: the status, the year, the count of flags and the date.
    company = next(c for c in fx.load_companies() if c.document_number == document_number)
    text = render_markdown(build(document_number))
    summary = SUMMARY.search(text)
    assert summary, text[:300]
    whole, status, month, day_of_month, year_published, entity_type, year_on_record, count_line, count, closed_named = summary.groups()
    assert status == table_row(text, "Status with the state")             # the status in the summary is the status in the table
    assert entity_type == table_row(text, "Entity type")
    assert year_on_record == table_row(text, "Date on record")[:4] == str(company.file_date.year)
    cards = text[:text.index("## The records behind this summary")].count("\n### ")   # one heading per flag card, all above the records
    assert cards == len(build(document_number).flags)                     # the cards on the page are the report's flags
    closed_liens = text.count("- Status: closed")                         # in these five reports the only closed records are federal liens
    assert count_line == "No flags found in the sources checked." if cards == 0 else count == str(cards - closed_liens)   # and the summary counts exactly those cards, closed liens aside (question Q36)
    assert closed_named == (str(closed_liens) if closed_liens else None)  # the closed ones are named after the count (question Q101)
    assert closed_liens == (1 if document_number == fx.LIEN_COMPANY else 0)   # so the lines above are not passing on a count of nothing
    assert (int(year_published), MONTH_NAMES.index(month) + 1, int(day_of_month)) == (company.published_on.year, company.published_on.month, company.published_on.day)
    assert f"data published {company.published_on:%Y-%m-%d}" in table_row(text, "Official record")   # the same date, as the table writes it
    assert text.count(whole) == 1 and text.count("with the state as of") == 1   # the summary is in the report once, not a second time lower down
    after = text[summary.end():].lstrip("\n")
    assert after.startswith(W4_SENTENCE + "\n")                           # rule W4's sentence comes right after the summary line
    assert text.index(whole) < text.index("## The records behind this summary") < text.index("| Legal name |") < text.index("### Sources checked") < text.index("### Not checked")
    assert BANNED.findall(text) == [] and text.count(W4_SENTENCE) == 1


def test_the_summarys_date_is_the_records_own_published_date_and_not_the_snapshots():
    # A company first seen in a daily file has a later published date than the quarterly snapshot. The summary must give ITS date.
    daily = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY), published_on=date(2026, 11, 5), status_code="I")
    report = ReportBuilder(FakeReportBackend([daily], [], fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None)
    assert report.headline[0].text == "Inactive with the state as of Nov 5, 2026."
    assert "data published 2026-11-05" in report.company_source.text and report.headline[0].source_url == daily.source_url   # the summary's fact cites the company record
    assert report.headline[0].citation == "Florida Division of Corporations (Sunbiz) record, document number T26000000005"


def test_the_summary_says_a_gap_in_the_record_and_never_fills_it_in():
    gaps = render_markdown(build(fx.GAPS_COMPANY))                         # no date on record, and an entity-type code with no label
    assert "**Active with the state as of Oct 7, 2026. TRUST, with no date on record. No flags found in the sources checked.**" in gaps
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)

    def summary_of(company):
        return " ".join(fact.text for fact in ReportBuilder(FakeReportBackend([company], [], fx.load_sources()), today=lambda: fx.BUILT_ON).build(company.document_number, None).headline)

    assert summary_of(replace(base, status_code=None)) == "No status with the state is on record as of Oct 7, 2026. Florida limited liability company (LLC), on record since 2015."
    assert summary_of(replace(base, filing_type=None)) == "Active with the state as of Oct 7, 2026. Entity type not on record, on record since 2015."
    assert summary_of(replace(base, file_date=date(2120, 1, 1))).endswith("with a date on record in 2120, which is in the future.")   # not "on record since 2120"
    # "The future" is measured from the day the report is BUILT, which the builder is told, and not from the machine's clock. The day
    # after fx.BUILT_ON is Nov 25, 2026, which for the machine is today or earlier, so this fails if the builder asks the clock.
    early = replace(base, published_on=date(2026, 8, 1))                   # more than 90 days before, so no filer can have picked the day (decision d78)
    assert summary_of(replace(early, file_date=fx.BUILT_ON + timedelta(days=1))).endswith("with a date on record in 2026, which is in the future.")
    assert summary_of(replace(early, file_date=fx.BUILT_ON)).endswith("The state lists Nov 24, 2026 as its date.")   # the day itself is not the future
    assert "None" not in gaps and "None" not in summary_of(replace(base, status_code=None, filing_type=None, file_date=None))


def test_a_possible_match_still_says_so_before_the_summary():
    picked = Identification(business_name="Invented Electric", level="Possible", evidence=("name is similar (90/100)", "ACTIVE"))
    text = render_markdown(build(fx.NO_FLAG_COMPANY, picked))
    assert text.index(wording.POSSIBLE_CAUTION) < text.index("Active with the state as of")   # the caution is the first thing read, then the summary


def test_the_line_about_a_registrations_place_is_a_fact_with_the_registrations_own_source_and_fetch_time():
    # Leg F3, rule P10. The line states what the fictitious-name registration's record gives, so it is cited to that record
    # and never to the company's. With the place line cited as the company's, as every reason was before leg F2, this fails.
    company = {c.document_number: c for c in fx.load_companies()}[fx.NO_FLAG_COMPANY]
    registered = TradeName(
        document_number=company.document_number, trade_name="INVENTED SUNNY SUBS", registration_number="X26000900001", status="active",
        filed_date=date(2026, 8, 31), expiration_date=date(2031, 12, 31), source_url="https://dos.fl.gov/sunbiz/search/",
        fetched_at=datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc), fetched_at_is_approximate=False,
        registration_county="INVENTIA", mailing_city="INVENTVILLE", mailing_zip="99990",
    )
    found = SearchCandidate(company=company, similarity=61, city_match=False, exact_name=False, every_word=False,
                            trade_name=registered, trade_every_word=True, trade_similarity=100, trade_place_agrees=True, trade_place_by_county=True)
    candidate = candidate_for_page(found, "Possible", city_given=True)
    name_line, trade_line, place_line, city_line, status_line = candidate.evidence
    assert place_line.text == "that registration names INVENTIA as its county, which is the same name as the place you gave"
    assert "X26000900001" in trade_line.text                              # directly under the line that names the registration
    for line in (trade_line, place_line):
        assert line.source_url == "https://dos.fl.gov/sunbiz/search/"
        assert line.citation == "Florida Division of Corporations fictitious name registration X26000900001"
        assert line.fetched_at == registered.fetched_at and line.fetched_at_is_approximate is False
    for fact in (candidate.name, name_line, city_line, status_line):     # everything else is still cited to the company's own record
        assert fact.source_url == company.source_url and fact.citation.endswith("document number " + fx.NO_FLAG_COMPANY)
    assert city_line.text.startswith("principal city on record is ")      # the line about the company's own city is still there, beside it
    assert candidate.level == "Possible"                                  # the level handed in is the level shown: a registration's place changes none
    assert "99990" not in " ".join(reason.text for reason in candidate.evidence)   # rule P9: no page shows the zip code
    by_city = candidate_for_page(replace(found, trade_place_by_county=False), "Possible", city_given=True).evidence[2]
    assert by_city.text == "that registration gives a mailing address in INVENTVILLE, which is the place you gave"
    assert by_city.citation == trade_line.citation
    plain = candidate_for_page(replace(found, trade_place_agrees=False, trade_place_by_county=False), "Possible", city_given=True)
    assert [reason.text for reason in plain.evidence] == [name_line.text, trade_line.text, city_line.text, status_line.text]   # and when the rule did not apply the line is not there


# --- Leg J1: the names a company is registered to trade under ------------------------------------------------------------
FIC_SEARCH = "https://dos.fl.gov/sunbiz/search/"
FIC_FETCHED = datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)
FICTITIOUS = "Fictitious names (the names a business trades under) that are not listed here, such as ones registered together with a person"     # typed out, not read from wording.py


def a_trade_name(name, number, approximate=False, expires=date(2029, 12, 31)):
    return TradeNameRow(registration_number=number, trade_name=name, source_url=FIC_SEARCH, fetched_at=FIC_FETCHED, fetched_at_is_approximate=approximate, expiration_date=expires)


def with_trade_names(trade_names, document_number=fx.NO_FLAG_COMPANY):
    backend = FakeReportBackend(fx.load_companies(), fx.load_flags(), fx.load_sources(), trade_names=trade_names)
    return ReportBuilder(backend, today=lambda: fx.BUILT_ON).build(document_number, None)




def test_a_report_lists_its_companys_trade_names_in_order_each_citing_its_registration():
    names = {fx.NO_FLAG_COMPANY: [a_trade_name("INVENTED ZEPHYR", "Z26000000002"), a_trade_name("INVENTED ACORN", "Z26000000001", approximate=True)]}
    report = with_trade_names(names)
    assert [fact.text for fact in report.trade_names] == ["INVENTED ACORN", "INVENTED ZEPHYR"]   # in the order of their names
    assert report.trade_names[0].citation == "Florida Division of Corporations fictitious name registration Z26000000001"
    assert report.trade_names[0].source_url == FIC_SEARCH and report.trade_names[0].fetched_text == "fetched about 2026-12-03"   # rule W1: an estimate says "about"
    text = render_markdown(report)
    assert ("**Also registered to trade under:**\n\n- INVENTED ACORN (Source: [Florida Division of Corporations fictitious name registration Z26000000001]"
            f"({FIC_SEARCH}) · fetched about 2026-12-03)") in text
    assert text.index("Also registered to trade under") < text.index("## The records behind this summary")   # near the top
    assert with_trade_names(names, document_number=fx.LIEN_COMPANY).trade_names == ()   # the same backend gives another company none of them


def test_a_trade_name_that_had_run_out_when_the_states_list_was_read_is_not_shown():
    # Review round 1 of leg J1. The state's letter can still say active after the date passes. The list was read on Dec 3, 2026.
    names = {fx.NO_FLAG_COMPANY: [a_trade_name("INVENTED ACORN", "Z26000000001", expires=fx.BUILT_ON),          # expires the day the report is built: still in force
                                  a_trade_name("INVENTED BIRCH", "Z26000000003", expires=date(2026, 11, 23))]}  # expired the day before
    assert [fact.text for fact in with_trade_names(names).trade_names] == ["INVENTED ACORN"]


NEWER_LIST = "Registered through Dec 31, 2026. Datum has not seen a newer state list, so a renewal may be missing."


def test_a_trade_name_that_ran_out_since_the_states_list_stays_with_a_note_until_a_newer_list_is_read():
    # Decision d51. About 60,000 registrations run out on Dec 31, 2026, and which of them were renewed is on the state's January list.
    def on(day, fetched=FIC_FETCHED):
        row = replace(a_trade_name("INVENTED ACORN", "Z26000000001", expires=date(2026, 12, 31)), fetched_at=fetched)
        backend = FakeReportBackend(fx.load_companies(), [], fx.load_sources(), trade_names={fx.NO_FLAG_COMPANY: [row]})
        return ReportBuilder(backend, today=lambda: day).build(fx.NO_FLAG_COMPANY, Identification(business_name="Invented Acorn", level="Strong", trade_registration="Z26000000001"))

    last_day, next_day = on(date(2026, 12, 31)), on(date(2027, 1, 1))
    assert [(fact.text, fact.note) for fact in last_day.trade_names] == [("INVENTED ACORN", "")] and "Registered through" not in render_markdown(last_day)
    assert [(fact.text, fact.note) for fact in next_day.trade_names] == [("INVENTED ACORN", NEWER_LIST)]
    assert next_day.head_trade_name.note == NEWER_LIST                     # the pill at the head of the page says it too
    assert f"fetched 2026-12-03) {NEWER_LIST}\n" in render_markdown(next_day)
    # The January list, read on Jan 4, 2027: a renewed registration comes back with a later date, and this one still ends in 2026.
    assert on(date(2027, 1, 5), fetched=datetime(2027, 1, 4, 15, 0, tzinfo=timezone.utc)).trade_names == ()
    # A card, with the same row as the search reads it.
    company = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    registered = TradeName(company.document_number, "INVENTED ACORN", "Z26000000001", "active", None, date(2026, 12, 31), FIC_SEARCH, FIC_FETCHED, False)
    found = rank([], "invented acorn", trade_names=[(company, registered)])[0]
    assert candidate_for_page(found, "Possible", False, on=date(2026, 12, 31)).trade_name.note == ""
    assert candidate_for_page(found, "Possible", False, on=date(2027, 1, 1)).trade_name.note == NEWER_LIST


def test_a_report_says_no_sentence_of_its_own_without_trade_names_and_keeps_the_fictitious_names_unchecked():
    # Question Q128. Under Q89's working rule no table past staging holds the registrations a person co-owns, so Datum can't know
    # that none names the company: "No trade name registration lists this company as its owner." is never said, and the
    # report keeps saying that it did not check the fictitious names as a whole. It fails if either changes.
    none = with_trade_names({})
    assert none.trade_names == () and FICTITIOUS in none.sources_not_checked
    assert "trade name registration" not in render_markdown(none).lower() and "Also registered" not in render_markdown(none)
    some = with_trade_names({fx.NO_FLAG_COMPANY: [a_trade_name("INVENTED ACORN", "Z26000000001")]})
    assert FICTITIOUS in some.sources_not_checked                          # the names shown are true; the list may not be whole


def test_the_report_for_emro_corporation_shows_sinsations_citing_registration_g19000058120():
    # A real case Andres checked on Dec 17, 2026 (tests/fixtures/report_cases/). It fails if the report loses the name or cites
    # another registration. Which registrations a report may read is the query's rule, pinned in the Postgres backend's test below.
    backend = FakeReportBackend(fx.load_companies(fx.CASES), [], fx.load_sources(), trade_names=fx.case_report_trade_names())
    report = ReportBuilder(backend, today=lambda: date(2026, 12, 17)).build(fx.EMRO, None)
    assert report.name == "E.M.R.O. CORPORATION, INC."
    assert [(fact.text, fact.citation, fact.source_url) for fact in report.trade_names] == [
        ("SINSATIONS", "Florida Division of Corporations fictitious name registration G19000058120", "https://dos.fl.gov/sunbiz/search/"),
    ]
    assert "**Also registered to trade under:**\n\n- SINSATIONS (Source: [Florida Division of Corporations fictitious name registration G19000058120]" in render_markdown(report)


def test_the_postgres_backend_reads_only_the_trade_names_a_report_may_show_and_sends_its_values_as_values():
    sql = PostgresReportBackend.TRADE_NAMES_SQL
    assert sql.count("%(document_number)s") == 1 and sql.count("%(on)s") == 1 and "{" not in sql
    for condition in ("status = 'active'", "(expiration_date >= %(on)s or fetched_at < expiration_date + 1)", "linked_by_document_number"):
        assert condition in sql, condition
    assert sql.endswith("where document_number = %(document_number)s and status = 'active' and (expiration_date >= %(on)s or fetched_at < expiration_date + 1) and linked_by_document_number")   # the whole
    # condition, word for word: a NOT, an OR or a dropped clause fails here (review round 2 of Dec 17, 2026 found that "not linked_by_document_number" passed)
    row = ("Z26000000001", "INVENTED ACORN", FIC_SEARCH, FIC_FETCHED, False, date(2029, 12, 31))
    conn = RecordingConnection([row])
    backend = PostgresReportBackend(conn)
    assert backend.trade_names("T1'; drop table company_trade_names; --", fx.BUILT_ON) == [a_trade_name("INVENTED ACORN", "Z26000000001")]   # columns map onto TradeNameRow in order
    assert conn.asked[-1][1] == {"document_number": "T1'; drop table company_trade_names; --", "on": fx.BUILT_ON}
    assert "drop table" not in conn.asked[-1][0]
    garbled = PostgresReportBackend(RecordingConnection([("Z26000000001", "ZELMA\u00e2\u0080\u0099S ACORN", FIC_SEARCH, FIC_FETCHED, False, date(2029, 12, 31))]))
    assert [row.trade_name for row in garbled.trade_names("T1", fx.BUILT_ON)] == ["ZELMA\u2019S ACORN"]   # stored with a garbled apostrophe, shown with the real one


# --- What a fold says each company matched on (Dec 17, 2026) ------------------------------------------------------------

def test_an_address_match_states_the_house_number_the_street_words_compared_and_the_city_only_when_one_was_given():
    # The words are the record's, once its office unit, street type and direction are left out, as search.street_matches() compares them.
    # It fails if a suite's number is shown as compared, if an apartment is dropped, or if a city is claimed when none was typed.
    company = replace(next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY),
                      principal_address_1="8586 N Ocean Dr Ste 200 Apt 305", principal_city="ORLANDO")
    matched = builder_module.address_matched(company, "8586", city_given=True)
    assert [fact.text for fact in matched] == ["house number 8586", "street name OCEAN APT 305", "city ORLANDO"]
    assert all(fact.citation == f"Florida Division of Corporations (Sunbiz) record, document number {fx.NO_FLAG_COMPANY}" for fact in matched)   # each cites the record
    assert [fact.text for fact in builder_module.address_matched(company, "8586", city_given=False)] == ["house number 8586", "street name OCEAN APT 305"]
    assert builder_module.address_matched(company, "", city_given=True) == ()
    named = replace(company, principal_address_1="8586 PALM PKWY C/O I PERSON")      # found by someone who typed the name: the card doesn't repeat it (decision d80)
    assert [fact.text for fact in builder_module.address_matched(named, "8586", city_given=False)] == ["house number 8586"]



# --- The license line (leg K1) --------------------------------------------------------------
DBPR_SEARCH = "https://www.myfloridalicense.com/portalsearches/VerifyLicensee"
LICENSE_FETCHED = datetime(2026, 11, 12, 6, 49, 42, tzinfo=timezone.utc)
ON = fx.BUILT_ON                            # the day the page is built: 2026-11-24


def a_license(number: str, kind: str | None = "Certified Roofing Contractor", status: str = "current, active", expires: date | None = date(2027, 8, 31)) -> LicenseRow:
    """An invented license row, as the mart company_licenses holds one. No name is in it, because the mart has none."""
    return LicenseRow(number, number[:-7], kind, status, expires, DBPR_SEARCH, f"Florida DBPR license {number}", LICENSE_FETCHED, True)


def test_a_license_row_holds_no_name_and_its_columns_are_the_fields_in_order():
    assert LICENSE_COLUMNS == tuple(field.name for field in dataclass_fields(LicenseRow))
    assert not [name for name in LICENSE_COLUMNS if "name" in name or "holder" in name or "licensee" in name]   # rulings R4 and R11: a person holds the license
    assert SHOWN_LICENSE_STATUS == "current, active"


def test_licenses_become_facts_with_dbprs_source_in_number_order_and_only_the_status_a_page_may_print():
    rows = [a_license("CGC0000002", "Certified General Contractor"), a_license("CCC0000001"), a_license("RA0000003", None),
            a_license("CCC0000009", status="current, probation"), a_license("CCC0000008", status="suspended")]
    facts = license_facts(rows, ON)
    assert [fact.text for fact in facts] == [
        "certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31)",
        "certified general contractor (DBPR license CGC0000002, current, active, expiration date 2027-08-31)",
        "DBPR license type RA (DBPR license RA0000003, current, active, expiration date 2027-08-31)",
    ]
    for fact, number in zip(facts, ("CCC0000001", "CGC0000002", "RA0000003")):
        # The license's own source and fetch time, which are DBPR's and not the company record's (CLAUDE.md rule 3).
        assert (fact.source_url, fact.citation, fact.fetched_at, fact.fetched_at_is_approximate) == (DBPR_SEARCH, f"Florida DBPR license {number}", LICENSE_FETCHED, True)
    assert license_facts([], ON) == ()
    assert license_facts([a_license("CCC0000009", status="current, probation")], ON) == ()   # ruling R12: nothing about discipline reaches a page


def test_a_license_whose_date_has_passed_on_the_day_the_page_is_built_is_not_shown():
    # The file is a snapshot. "current, active" is what it said on its day, and a page built after the license's own
    # expiration date must not go on saying it. The same rule as a trade name's: the date itself still counts, and no date fails.
    day_before, same_day, day_after = (a_license(number, expires=expires) for number, expires in
                                       (("CCC0000001", ON - timedelta(days=1)), ("CCC0000002", ON), ("CCC0000003", ON + timedelta(days=1))))
    undated = a_license("CCC0000004", expires=None)
    assert [fact.citation[-10:] for fact in license_facts([day_before, same_day, day_after, undated], ON)] == ["CCC0000002", "CCC0000003"]
    assert [fact.citation[-10:] for fact in license_facts([day_before, same_day, day_after, undated], ON - timedelta(days=1))] == ["CCC0000001", "CCC0000002", "CCC0000003"]
    assert license_facts([day_before, same_day, day_after], ON + timedelta(days=2)) == ()
    company = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    card = candidate_for_page(SearchCandidate(company=company, similarity=100, exact_name=True, city_match=False, every_word=True), "Strong", city_given=False)
    assert with_licenses(card, [day_before, undated], ON) is card         # a card whose only licenses are past their date is the card with no line
    # A report reads the day it is built, and no other day.
    backend = FakeReportBackend(fx.load_companies(), fx.load_flags(), fx.load_sources(), licenses={fx.NO_FLAG_COMPANY: [day_before, same_day]})
    assert [fact.citation[-10:] for fact in ReportBuilder(backend, today=lambda: ON).build(fx.NO_FLAG_COMPANY, None).licenses] == ["CCC0000002"]
    assert ReportBuilder(backend, today=lambda: ON + timedelta(days=1)).build(fx.NO_FLAG_COMPANY, None).licenses == ()


def test_a_card_gets_its_licenses_and_a_card_with_none_is_the_card_it_was():
    company = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    card = candidate_for_page(SearchCandidate(company=company, similarity=100, exact_name=True, city_match=False, every_word=True), "Strong", city_given=False)
    assert card.licenses == () and with_licenses(card, [], ON) is card
    assert with_licenses(card, [a_license("CCC0000009", status="current, probation")], ON) is card
    licensed = with_licenses(card, [a_license("CGC0000002", "Certified General Contractor"), a_license("CCC0000001")], ON)
    assert [fact.citation for fact in licensed.licenses] == ["Florida DBPR license CCC0000001", "Florida DBPR license CGC0000002"]
    assert licensed.model_copy(update={"licenses": ()}) == card         # nothing else on the card changes: no level, no reason, no mark


def test_a_report_lists_every_license_with_its_source_and_the_caveat_once_and_says_nothing_when_there_is_none():
    licenses = {fx.NO_FLAG_COMPANY: [a_license("CGC0000002", "Certified General Contractor"), a_license("CCC0000001")]}
    backend = FakeReportBackend(fx.load_companies(), fx.load_flags(), fx.load_sources(), licenses=licenses)
    report = ReportBuilder(backend, today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None)
    assert [fact.citation for fact in report.licenses] == ["Florida DBPR license CCC0000001", "Florida DBPR license CGC0000002"]
    assert report.flags == () and "No flags found" in report.summary      # a license is not a flag: the count of flags does not move
    text = render_markdown(report)
    assert ("\n## Contractor licenses\n\n**Licensed as:**\n\n"   # the heading on a report with no flag too
            f"- certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31) (Source: [Florida DBPR license CCC0000001]({DBPR_SEARCH}) · fetched about 2026-11-12)\n"
            f"- certified general contractor (DBPR license CGC0000002, current, active, expiration date 2027-08-31) (Source: [Florida DBPR license CGC0000002]({DBPR_SEARCH}) · fetched about 2026-11-12)\n\n"
            + wording.LICENSE_NOTE + "\n") in text
    assert text.count(wording.LICENSE_NOTE) == 1 and text.index("**Licensed as:**") < text.index("## The records behind this summary")
    # With a flag on the report the licenses stand UNDER the flags, never between the summary and them.
    flagged = FakeReportBackend(fx.load_companies(), fx.load_flags(), fx.load_sources(), licenses={fx.LIEN_COMPANY: licenses[fx.NO_FLAG_COMPANY]})
    with_flags = render_markdown(ReportBuilder(flagged, today=lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None))
    assert (with_flags.index("## Flags") < with_flags.index("\n## Contractor licenses\n\n**Licensed as:**\n")
            < with_flags.index("## The records behind this summary"))    # a heading of their own, so they are not read as part of the last flag
    # And with a trade name too: the trade names, then the flags, then the licenses with their caveat, then the records.
    all_three = FakeReportBackend(fx.load_companies(), fx.load_flags(), fx.load_sources(), licenses={fx.LIEN_COMPANY: licenses[fx.NO_FLAG_COMPANY]},
                                  trade_names={fx.LIEN_COMPANY: [a_trade_name("INVENTED ACORN CO", "Z26000000001")]})
    whole = render_markdown(ReportBuilder(all_three, today=lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None))
    assert (whole.index("**Also registered to trade under:**") < whole.index("## Flags") < whole.index("## Contractor licenses") < whole.index("**Licensed as:**")
            < whole.index(wording.LICENSE_NOTE) < whole.index("## The records behind this summary"))
    # A company no license names: no line, no caveat and no sentence about licenses. The file leaves out whole kinds of license, so "none" is not said.
    other = ReportBuilder(backend, today=lambda: fx.BUILT_ON).build(fx.LIEN_COMPANY, None)
    assert other.licenses == () and "Licensed as" not in render_markdown(other) and wording.LICENSE_NOTE not in render_markdown(other)
    assert wording.HEADING_LICENSES not in render_markdown(other)         # nor a heading with nothing under it


def test_the_postgres_backend_reads_a_companys_licenses_by_value_and_reads_nothing_from_a_database_without_the_table():
    sql = PostgresReportBackend.LICENSES_SQL
    assert sql == ("select license_number, occupation_code, license_type, license_status, expiration_date, source_url, citation, fetched_at, fetched_at_is_approximate "
                   "from company_licenses where document_number = %(document_number)s and license_status = 'current, active' "
                   "and expiration_date >= %(on)s order by license_number")
    assert "name" not in sql.replace("document_number", "") and "{" not in sql
    row = a_license("CCC0000001")
    conn = RecordingConnection([tuple(getattr(row, name) for name in LICENSE_COLUMNS)])
    conn.fetchone = lambda: (True,)                                       # the table is there
    backend = PostgresReportBackend(conn)
    hostile = "T1'; drop table company_licenses; --"
    assert backend.licenses(hostile, ON) == [row] and backend.licenses(hostile, ON) == [row]
    asked = [sql for sql, _ in conn.asked]
    assert asked.count(PostgresReportBackend.HAS_LICENSES_SQL) == 1       # asked once for a connection, not once for a card
    assert conn.asked[-1] == (sql, {"document_number": hostile, "on": ON}) and "drop table" not in conn.asked[-1][0]   # the day travels as a value too
    # A database loaded before leg K1 has no such table: no line, and no query that would fail the whole page.
    old = RecordingConnection([])
    old.fetchone = lambda: (False,)
    before = PostgresReportBackend(old)
    assert before.licenses("T26000000001", ON) == [] and before.licenses("T26000000002", ON) == []
    assert [sql for sql, _ in old.asked].count(sql) == 0 and [sql for sql, _ in old.asked].count(PostgresReportBackend.HAS_LICENSES_SQL) == 1



def test_licenses_of_one_type_stand_in_the_order_of_their_numbers():
    facts = license_facts([a_license("CCC0000002"), a_license("CCC0000001")], ON)
    assert [fact.citation for fact in facts] == ["Florida DBPR license CCC0000001", "Florida DBPR license CCC0000002"]


def test_a_license_fetched_in_another_time_zone_is_stated_in_utc():
    eastern = replace(a_license("CCC0000001"), fetched_at=LICENSE_FETCHED.astimezone(timezone(timedelta(hours=-5))))
    (fact,) = license_facts([eastern], ON)
    assert fact.fetched_at == LICENSE_FETCHED and fact.fetched_at.utcoffset() == timedelta(0)


def test_a_report_reads_its_licenses_for_the_day_it_is_built():
    asked = []

    class Counting(FakeReportBackend):
        def licenses(self, document_number, on):
            asked.append(on)
            return super().licenses(document_number, on)

    ReportBuilder(Counting(fx.load_companies(), fx.load_flags(), fx.load_sources()), today=lambda: fx.BUILT_ON).build(fx.NO_FLAG_COMPANY, None)
    assert asked == [fx.BUILT_ON]                                         # the day handed to the backend, which is the day Postgres compares with


def test_the_head_of_a_report_carries_the_matched_trade_name_with_its_registrations_source():
    # Dec 18, 2026. The pill is the very Fact of the report's own list, so its source and fetch time are the registration's and never the
    # company record's (CLAUDE.md rule 3).
    fetched = datetime(2026, 12, 3, 20, 41, 49, tzinfo=timezone.utc)
    rows = [TradeNameRow("X26000900002", "INVENTED A NAME", "https://dos.fl.gov/sunbiz/search/", fetched, False, date(2029, 12, 31)),
            TradeNameRow("X26000900001", "INVENTED SUBS", "https://example.test/registration", fetched, True, date(2029, 12, 31))]
    companies = fx.load_companies()
    company = next(c for c in companies if c.document_number == fx.NO_FLAG_COMPANY)
    build = ReportBuilder(FakeReportBackend(companies, [], fx.load_sources(), trade_names={fx.NO_FLAG_COMPANY: rows}), today=lambda: fx.BUILT_ON).build
    picked = Identification(business_name="Invented Subs", level="Possible", trade_registration="X26000900001")
    report = build(fx.NO_FLAG_COMPANY, picked)
    assert report.head_trade_name is not None and any(report.head_trade_name is name for name in report.trade_names)
    assert (report.head_trade_name.text, report.head_trade_name.source_url, report.head_trade_name.fetched_at, report.head_trade_name.fetched_at_is_approximate) == (
        "INVENTED SUBS", "https://example.test/registration", fetched, True)
    assert report.head_trade_name.source_url != company.source_url and "X26000900001" in report.head_trade_name.citation
    assert build(fx.NO_FLAG_COMPANY, None).head_trade_name is None
    assert build(fx.NO_FLAG_COMPANY, Identification(business_name="Invented Subs", level="Possible", trade_registration="X26000900009")).head_trade_name is None


# --- The four facts that open a report's page (decision d46) ---

def glance(companies=None, flags=(), sources=None, licenses=(), document_number=fx.NO_FLAG_COMPANY):
    backend = FakeReportBackend(companies or fx.load_companies(), list(flags), sources or fx.load_sources(), licenses={document_number: list(licenses)})
    return ReportBuilder(backend, today=lambda: fx.BUILT_ON).build(document_number, None)


def test_the_first_row_says_the_status_and_the_day_or_year_on_record_and_fills_no_gap():
    base = next(c for c in fx.load_companies() if c.document_number == fx.NO_FLAG_COMPANY)
    for change, said in (({}, "Active, on record since 2015"), ({"status_code": "I"}, "Inactive, on record since 2015"), ({"status_code": None}, "No status given, on record since 2015"),
                         ({"file_date": None}, "Active, with no date on record"), ({"file_date": date(2120, 1, 1)}, "Active, with a date on record in 2120, which is in the future"),
                         ({"file_date": date(2025, 11, 24)}, "Active, on record since Nov 24, 2025"),   # a year ago to the day: still new, so the whole date
                         ({"file_date": date(2025, 11, 23)}, "Active, on record since 2025")):
        row = glance([replace(base, **change)]).glance[0]
        assert (row.label, row.fact.text, row.as_of, row.detail) == ("Florida registration", said, base.published_on, None)
        assert (row.fact.source_url, row.fact.fetched_at) == (base.source_url, base.fetched_at)


def test_the_lien_row_counts_the_liens_the_page_lists_and_is_as_fresh_as_the_oldest_of_them():
    row = next(row for row in fx.load_flags() if row.document_number == fx.LIEN_COMPANY and row.status == "open")
    lien = replace(row, document_number=fx.NO_FLAG_COMPANY, fact_date=date(2024, 3, 9))
    newer = replace(lien, source_record_id="N", fact_date=date(2024, 8, 23), citation="the newer one")
    closed = replace(lien, source_record_id="C", status="closed", fact_date=date(2025, 1, 1), fetched_at=lien.fetched_at - timedelta(days=3), fetched_at_is_approximate=True)
    hidden = replace(lien, source_record_id="H", is_shown=False)          # the page lists no such record, so the row may not count it
    for flags, said, detail in (([], "None shown for this company", None), ([lien, hidden], "1 open", "Filed Mar 9, 2024"), ([lien, closed], "1 open, 1 closed", "Open one filed Mar 9, 2024"),
                                ([lien, newer, closed], "2 open, 1 closed", "Newest open one filed Aug 23, 2024"), ([closed], "1 closed", None),
                                ([newer, replace(lien, fact_date=None)], "2 open", None)):   # with a date missing, nobody knows which is the newest
        liens = glance(flags=flags).glance[1]
        assert (liens.label, liens.fact.text, liens.detail and liens.detail.text, liens.as_of) == ("Federal tax liens", said, detail, date(2026, 11, 16))
        oldest = min((flag.fetched_at for flag in flags if flag.is_shown), default=datetime(2026, 11, 18, 7, 10, 58, tzinfo=timezone.utc))
        assert liens.fact.fetched_at == oldest and liens.fact.fetched_at_is_approximate == (closed in flags) and liens.fact.source_url == FIC_SEARCH
    assert glance(flags=[lien, newer]).glance[1].detail.citation == "the newer one"   # the day cites the lien it is the day of


def test_a_source_that_is_not_shown_gets_no_row_and_is_named_as_not_checked():
    shown = {"sunbiz_flr": False, "duval": True}
    sources = [replace(row, is_shown=shown.get(row.source, row.is_shown)) for row in fx.load_sources()]
    report = glance(sources=sources)
    assert [row.label for row in report.glance] == ["Florida registration"]   # it fails if a lien file nobody may show reads as "None shown"
    assert report.glance_not_checked == "Federal tax liens, liens in other counties, court cases and payment history"
    assert glance().glance_not_checked == "County liens, court cases and payment history"


def test_the_license_row_names_one_kind_counts_several_and_is_left_out_with_no_license():
    def a_license(number, kind, days=0):
        return LicenseRow(number, "X", kind, "current, active", date(2029, 12, 31), "https://www.myfloridalicense.com/portalsearches/VerifyLicensee", f"Florida DBPR license {number}",
                          datetime(2026, 11, 12, tzinfo=timezone.utc) - timedelta(days=days), False)

    plumbing, registered, roofing = a_license("CFC1", "Certified Plumbing Contractor"), a_license("RF1", "Registered Plumbing Contractor", days=5), a_license("CCC1", "Certified Roofing Contractor")
    general, unknown = a_license("CGC1", "Certified General Contractor"), a_license("Q1", None)
    expired = replace(roofing, license_number="CCC2", citation="Florida DBPR license CCC2", expiration_date=date(2026, 1, 1))   # the page doesn't list it, so its kind may not count
    for licenses, said in (([plumbing, registered, expired], "2 plumbing licenses, current and active"), ([general], "1 general contractor license, current and active"),
                           ([plumbing, roofing, general], "3 licenses, current and active"), ([unknown], "1 license, current and active")):
        row = glance(licenses=licenses).glance[2]
        assert (row.label, row.fact.text, row.detail, row.as_of) == ("Contractor licenses", said, None, date(2026, 11, 10))
    assert glance(licenses=[plumbing, registered]).glance[2].fact.fetched_at == registered.fetched_at
    assert len(glance(licenses=[expired]).glance) == len(glance().glance) == 2   # leg K1: a missing license is no finding, so no row speaks of one
    flag = replace(next(row for row in fx.load_flags() if row.flag_type == "dbpr_license_inactive"), document_number=fx.NO_FLAG_COMPANY)
    both = glance(licenses=[plumbing], flags=[flag]).glance[2]
    assert (both.fact.text, both.detail.text) == ("1 plumbing license, current and active", "1 license, inactive")
