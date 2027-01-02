"""test_wording.py: offline tests for src/datum/wording.py, the one module that holds every fixed sentence.

Most of wording.py is constants, and a constant is checked by reading it. What is tested
here is the handful of functions that put a sentence together, because each has a case
that is easy to get wrong: one flag or several, a tie or none, an estimated fetch time.

Run from ~/datum:  pytest
"""

import re                                   # looks for a banned word at the start of a word
from datetime import date, datetime, timezone   # the dates these sentences print

import pytest                               # the test runner; pytest.raises checks that an error IS raised

from datum import wording


def test_the_summary_line_counts_flags_and_is_the_exact_no_flags_line_when_there_are_none():
    assert wording.summary_line(0, 3) == "No flags found in the sources checked."     # acceptance test A8, to the letter
    assert wording.summary_line(1, 3) == "1 flag found in 3 sources checked."
    assert wording.summary_line(2, 1) == "2 flags found in 1 source checked."
    assert all(wording.summary_line(count, 3) != wording.NO_FLAGS for count in range(1, 30))   # rule W2: never beside a flag


def test_the_summary_line_counts_open_flags_only_and_names_the_closed_liens_after_them():
    # Questions Q36 and Q101. The sentences are Andres's, given on Dec 11, 2026, with the count and the plural made to fit.
    assert wording.summary_line(0, 3, 1) == "No open flags found in the sources checked. 1 closed lien is shown below."
    assert wording.summary_line(0, 3, 2) == "No open flags found in the sources checked. 2 closed liens are shown below."
    assert wording.summary_line(0, 1, 12) == "No open flags found in the sources checked. 12 closed liens are shown below."
    assert wording.summary_line(1, 3, 1) == "1 flag found in 3 sources checked. 1 closed lien is shown below."
    assert wording.summary_line(2, 3, 1) == "2 flags found in 3 sources checked. 1 closed lien is shown below."
    assert wording.summary_line(2, 1, 12) == "2 flags found in 1 source checked. 12 closed liens are shown below."
    assert wording.summary_line(2, 3, 0) == wording.summary_line(2, 3) == "2 flags found in 3 sources checked."   # no closed lien, and so not a word about one
    assert wording.summary_line(0, 3, 0) == wording.summary_line(0, 3) == wording.NO_FLAGS   # no flag of either kind: the exact line of acceptance test A8
    for closed in range(1, 30):                                            # rule W2: the all-clear never stands above a card, a closed lien's included
        line = wording.summary_line(0, 3, closed)
        assert wording.NO_FLAGS not in line and line.startswith(wording.NO_OPEN_FLAGS + " ")
        assert not [word for word in wording.BANNED_WORDS if re.search(rf"\b{word}", line, flags=re.I)]   # rule W4
    for counts in ((-1, 3, 0), (0, 3, -1), (-1, 3, 2)):
        with pytest.raises(ValueError, match="below 0"):
            wording.summary_line(*counts)


def test_an_estimated_fetch_time_says_about_and_a_measured_one_does_not():
    at = datetime(2026, 11, 18, 7, 10, 57, tzinfo=timezone.utc)
    assert wording.fetched_text(at, False) == "fetched 2026-11-18"
    assert wording.fetched_text(at, True) == "fetched about 2026-11-18"   # rule W1
    assert wording.day_text(date(2026, 3, 4)) == "2026-03-04"


def test_a_tie_is_worded_for_one_other_company_for_several_and_not_at_all_for_none():
    assert (wording.tied_text(0, "Strong"), wording.tied_text(-1, "Likely")) == ("", "")
    assert wording.tied_text(1, "Strong") == "1 other company matched equally well."
    assert wording.tied_text(4, "Strong") == "4 other companies matched equally well."


def test_a_sentence_about_a_count_says_what_the_count_covers():
    # Below the level Strong only the companies on the shortlist are counted, so the sentence may not read as if all were.
    assert wording.tied_text(1, "Likely") == "1 other company on the shortlist matched equally well."
    assert wording.tied_text(3, "Possible") == "3 other companies on the shortlist matched equally well."
    # The line under the shortlist names the level it counts, which is exactly what is in Shortlist.not_shown.
    assert wording.not_shown_text(0) == ""
    assert wording.not_shown_text(1) == "1 more company matches at the level Strong and is not on this list."
    assert wording.not_shown_text(3) == "3 more companies match at the level Strong and are not on this list."
    ignoring = "ignoring capitals and legal endings such as LLC, INC or CORP, counting the word AND and the sign & as the same, and JOE'S and JOES too, and reading anything else that is not a letter A to Z or a digit as a space"
    assert wording.EVIDENCE_EXACT_NAME == f"name matches ({ignoring})" and wording.EVIDENCE_CITY_MATCHES == "principal city on record begins with the city you gave"
    every = [value for name, value in vars(wording).items() if name.isupper() and isinstance(value, str)]
    # Phrases that claimed more than the comparison behind them does. None may come back.
    for phrase in ("exactly this name", "matches exactly", "ignoring LLC/INC", "in the city you gave", "city matches", "punctuation", "spacing"):
        assert not [text for text in every if phrase in text], phrase


def test_the_line_above_a_tied_shortlist_names_the_level_and_the_count_and_promises_nothing():
    assert (wording.tie_text(1, "Strong"), wording.tie_text(0, "Strong"), wording.tie_text(3, None)) == ("", "", "")   # one company at the top is no tie
    assert wording.tie_text(2, "Strong") == "2 companies match at the level Strong. Check which one you mean before you open a report."
    assert wording.tie_text(3, "Likely") == "3 companies on this list match at the level Likely. Check which one you mean before you open a report."
    assert wording.tie_text(5, "Possible") == "5 companies on this list match at the level Possible. Check which one you mean before you open a report."
    every = " | ".join(value for name, value in vars(wording).items() if name.isupper() and isinstance(value, str))
    for phrase in ("equally likely", "would help tell them apart", "Try again in a few minutes"):
        assert phrase not in every, phrase                                # three things the app could not stand behind


def test_the_line_under_a_list_that_is_out_of_level_order_is_rule_s12s_sentence_word_for_word():
    # Phase D rule S12 gives the sentence, so it is typed out here and not read from wording.py.
    sentence = "The list is in search order. The level beside each company says how much of the record agrees with what you typed."
    assert wording.search_order_text(True) == wording.SHORTLIST_SEARCH_ORDER == sentence
    assert wording.search_order_text(False) == ""                         # levels that already go from best to worst need no sentence


def test_the_reason_about_a_place_in_a_name_says_what_was_compared_and_claims_no_location():
    # Phase D rule S14. The comparison is "every word of the city is a word of the name", so that is what the reason says.
    # A name that holds a place does not put the company there, so the line says where the WORDS are and nothing about the company's location.
    assert wording.EVIDENCE_CITY_IN_NAME == "every word of the city you gave is in the company's name"


def test_the_identification_line_is_built_from_extracted_fields_and_leaves_out_an_empty_one():
    line = wording.identified_text("Acme Roofing", "", "", "Likely", ("name is similar (93/100)", "ACTIVE"), 0)
    assert line == 'from the business name "Acme Roofing" · match level Likely (name is similar (93/100); ACTIVE) · chosen by the user from a shortlist.'
    full = wording.identified_text("Acme Roofing", "Tampa", "Bay St", "Strong", ("ACTIVE",), 2)
    assert 'the business name "Acme Roofing", the city "Tampa", the street "Bay St"' in full and full.endswith(" 2 other companies matched equally well.")
    likely = wording.identified_text("Acme Roofing", "Tampa", "", "Likely", ("ACTIVE",), 2)
    assert likely.endswith(" 2 other companies on the shortlist matched equally well.")


def test_the_not_checked_list_names_what_the_brief_says_datum_never_looked_at():
    listed = " | ".join(wording.NOT_CHECKED_ALWAYS).lower()
    for subject in ("court cases", "ucc", "other counties", "fictitious names", "after the snapshot date"):
        assert subject in listed                                          # rule W5. The two hidden sources come from the table source_coverage


def test_the_sentence_every_report_carries_and_the_banned_words_are_held_here_as_literal_text():
    # A test that compares a sentence with the constant it came from passes when the constant is emptied. These are typed out.
    assert wording.CONFIRMED_ONLY == ("Datum links a lien or a license to a company by its name and ZIP code, or by the name alone when the record has no ZIP code. "
                                      "The street can differ, and so can an ending such as LLC or INC. A lien or a license with another name or ZIP code, or with more than one possible match, is not shown, so this report can miss one. "
                                      "A federal tax lien whose status the state's files leave unclear is not shown either.")   # rule W4, word for word
    assert wording.BANNED_WORDS == ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # rule W4's eight words
    assert wording.SEARCH_UNAVAILABLE == "The search is unavailable right now, so no company is shown."
    assert wording.REPORT_UNAVAILABLE == "The report is unavailable right now."
    assert wording.POSSIBLE_CAUTION == "This is only a POSSIBLE match: the name is similar, and nothing else confirms it is the company you mean."
    assert wording.POSSIBLE_CAUTION_NOT_BY_NAME == ("This is only a POSSIBLE match: the search did not find this company by its registered name, "
                                                    "and nothing confirms it is the company you mean.")   # leg F2: for a company only a trade name brought back
    assert (wording.possible_caution(True), wording.possible_caution(False)) == (wording.POSSIBLE_CAUTION, wording.POSSIBLE_CAUTION_NOT_BY_NAME)
    assert wording.EVIDENCE_NAME_NOT_FOUND == "not found by its registered name (similarity {similarity}/100)"
    assert wording.EVIDENCE_TRADE_NAME == "registered with the state to trade under the name {trade_name} (fictitious name registration {registration_number})"
    assert wording.TRADE_NAME_SOURCE_LINK == "the state's search page"   # Dec 18, 2026: the link says what it opens
    # Question Q79 (Dec 18, 2026): the address of the registration's own page. The page of matching rules says that the link is built and never checked.
    assert wording.TRADE_NAME_PAGE_ADDRESS == "https://dos.sunbiz.org/scripts/ficidet.exe?action=DETREG&docnum={registration_number}&rdocnum={registration_number}"
    assert wording.TRADE_NAME_CITATION == "Florida Division of Corporations fictitious name registration {registration_number}"
    assert wording.IDENTIFIED_BY_NUMBER == "opened by its document number, so no match level applies."
    assert wording.NOTE_NOT_ON_COMMAND_LINE == ("What you typed after the command was not used. A shell usually keeps each command line in its history file, "
                                                "so that text may be stored there now. Type the note below instead.")
    assert "not kept" not in wording.NOTE_NOT_ON_COMMAND_LINE             # it is shown exactly when the text MAY have been kept, so it must not say otherwise


def test_the_two_company_record_flags_use_the_plans_wording_word_for_word():
    # docs/mvp_plan_nov8.md, section 4, the first two rows of the flags table.
    assert wording.FLAG_INACTIVE_TEXT == "Inactive with the Florida Division of Corporations"
    assert wording.FLAG_INACTIVE_CAVEAT == "Data as of the snapshot date; changes since then aren't covered until the events file is loaded"
    assert wording.FLAG_NEW_TEXT.format(day="2026-03-14") == "On record since 2026-03-14" and wording.FLAG_NEW_CAVEAT == "May be an effective date"
    assert wording.FLAG_NEW_LISTED_TEXT.format(day="2027-01-01") == "The state lists 2027-01-01 as its date"
    assert wording.DISCLAIMER == "Sourced public-record facts, not advice. Verify on the official record before relying on them."


def test_the_sentences_of_an_address_search_are_held_here_as_literal_text():
    # Phase D, leg D1. Rule S8's sentence is typed out word for word, and so is every sentence that counts companies.
    assert wording.PRINCIPAL_ADDRESS_NOTE == "A company's principal address is the address it gave the state, which is not always where it does business."
    assert wording.count_text(0, wording.ADDRESS_INACTIVE_ONE, wording.ADDRESS_INACTIVE_MANY) == ""   # no sentence about no companies
    assert wording.count_text(1, wording.ADDRESS_INACTIVE_ONE, wording.ADDRESS_INACTIVE_MANY) == "1 inactive company also matches and is not listed."
    assert wording.count_text(2, wording.ADDRESS_INACTIVE_ONE, wording.ADDRESS_INACTIVE_MANY) == "2 inactive companies also match and are not listed."
    assert wording.count_text(1, wording.ADDRESS_ACTIVE_ONE, wording.ADDRESS_ACTIVE_MANY) == "1 active company matches."
    assert wording.count_text(3, wording.ADDRESS_NO_STATUS_ONE, wording.ADDRESS_NO_STATUS_MANY) == "3 companies with no status on record also match and are not listed."
    assert "inactive" not in wording.ADDRESS_NO_STATUS_ONE + wording.ADDRESS_NO_STATUS_MANY   # no status on record is never called inactive
    assert wording.ADDRESS_TOO_MANY == "That house number and street name are on the records of too many companies to list them. Add the business's name."
    # Both sentences for "no match", word for word. Since round 3 of leg D4's review each holds the ONE description of the
    # comparison, ADDRESS_COMPARED, and says nothing of its own about what was compared: two shorter restatements of the rule had each
    # missed a case. "No company matches." makes no claim about any record.
    assert wording.address_not_found_text("8586", city_given=False) == "No company matches. A company matches when its principal address on record begins with the house number 8586, and every word of its street name is among the words you typed once three things are left out of both: the kind of street, such as ST or PKWY; a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW); and an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too. A street name with no word left after that matches nothing. Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200. An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too. You gave no city, so a match can be in any city. Check the house number and the spelling of the street's name, and add the apartment, unit or lot number if the address has one."
    assert wording.address_not_found_text("8586", city_given=True) == "No company matches. A company matches when its principal address on record begins with the house number 8586, and every word of its street name is among the words you typed once three things are left out of both: the kind of street, such as ST or PKWY; a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW); and an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too. A street name with no word left after that matches nothing. Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200. An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too. Its principal city on record also begins with the city you gave. Check the house number, the spelling of the street's name and the city, and add the apartment, unit or lot number if the address has one."
    assert wording.address_compared_text("8586", city_given=False).endswith("so both have to be typed too. You gave no city, so a match can be in any city.")
    assert wording.address_compared_text("8586", city_given=True).endswith("so both have to be typed too. Its principal city on record also begins with the city you gave.")


def test_the_sentence_about_what_an_address_search_compares_names_exactly_the_words_the_search_leaves_out():
    # Phase D rule S15 (leg D4). The sentence is typed out, and then checked against the search's own lists, so that it cannot
    # name a direction or a unit word the search does not leave out, or leave one out that it does. Until leg D4 it named four
    # directions and no unit, and the two sentences for "no match" advised adding a suite, which is no longer compared.
    import re
    from datum.search import DIRECTIONS, HOME_UNIT_WORDS, OFFICE_UNIT_WORDS
    assert wording.ADDRESS_COMPARED == (
        'A company matches when its principal address on record begins with the house number {house_number}, and every word of its street name '
        'is among the words you typed once three things are left out of both: the kind of street, such as ST or PKWY; '
        'a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW); '
        'and an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too. '
        'A street name with no word left after that matches nothing. '
        'Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. '
        'That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A. '
        'Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200. '
        'An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too.'
    )
    # Each clause is what the code does: punctuation is read as a space, only the one word after the unit word goes, a unit word is
    # never taken as another's number, and APT is compared like any other word.
    from datum.search import street_parts
    assert street_parts("12 made up rd ste 400-b") == ("12", ("MADE", "UP", "B")) and street_parts("12 made up rd ste.400") == ("12", ("MADE", "UP"))
    assert street_parts("12 made up rd bldg apt 305") == ("12", ("MADE", "UP", "APT", "305"))
    assert street_parts("12 made up rd ste200") == ("12", ("MADE", "UP", "STE200"))   # and a unit written as one word is compared, as the sentence says
    named = re.findall(r"\(([^)]*)\)", wording.ADDRESS_COMPARED)          # the two lists in brackets
    assert set(re.findall(r"[A-Z]+", named[0])) == set(DIRECTIONS) and len(DIRECTIONS) == 12
    assert tuple(re.findall(r"[A-Z]+", named[1])) == OFFICE_UNIT_WORDS
    assert HOME_UNIT_WORDS == ("APT", "UNIT", "LOT")                      # the three the last sentence says are still compared
    for sentence in (wording.ADDRESS_NOT_FOUND, wording.ADDRESS_NOT_FOUND_IN_CITY):
        assert sentence.endswith("and add the apartment, unit or lot number if the address has one.") and "suite" not in sentence.lower()


def test_the_sentence_for_an_address_with_only_inactive_companies_asks_for_the_name_and_says_no_number():
    # Phase D rule S16. Typed out here, so that a change to the words is a change to this test too.
    assert wording.ADDRESS_ONLY_INACTIVE == "Type the business's name to look for it with the name search, which lists inactive companies too."
    assert wording.only_inactive_text(0, 1) == wording.only_inactive_text(0, 7) == wording.ADDRESS_ONLY_INACTIVE   # no active company, and at least one inactive one
    assert wording.only_inactive_text(1, 2) == wording.only_inactive_text(0, 0) == wording.only_inactive_text(3, 0) == ""   # an active one, or no inactive one: nothing


def test_the_identification_line_of_an_address_search_names_the_street_and_no_match_level():
    line = wording.identified_by_address_text("8586 palm pwwy", "", 0, "8586")
    assert line == ('from the street "8586 palm pwwy" · found by its principal address on record · chosen by the user from the active companies listed. '
                    + wording.address_compared_text("8586", city_given=False))
    assert "level" not in line                                            # rule S4 keeps the three levels for the name search
    with_city = wording.identified_by_address_text("8586 palm pwwy", "Orlando", 1, "8586")
    assert 'from the street "8586 palm pwwy", the city "Orlando" ·' in with_city
    assert with_city.endswith(" 1 other active company was listed with it. " + wording.address_compared_text("8586", city_given=True))
    assert " 4 other active companies were listed with it. A company matches when " in wording.identified_by_address_text("12 made up rd", "", 4, "12")


def test_no_text_that_wording_defines_holds_the_retired_phrase_made_only_of_words():
    # The review of Nov 26, 2026 found the report's line still carrying a shorter description of the comparison, "a street name made
    # only of words that were typed", which rule S15 had made untrue: an office unit and a direction on the record are never typed.
    # The report now shows ADDRESS_COMPARED itself (the line's own test above pins it word for word). What this test checks is
    # narrow: no text that wording.py defines at its top level holds that exact phrase. It does not catch the same idea restated in
    # other words, text inside a tuple or a function, or a template.
    restated = [name for name, value in vars(wording).items() if isinstance(value, str) and "made only of words" in value]
    assert restated == []


def test_the_pages_ask_for_what_the_two_searches_use_and_no_longer_for_a_street_beside_a_name():
    # Question Q42: until leg D1 the pages asked for "a street or a city", and the search used no street.
    asked = "the business's name with its city or ZIP code, or a street address that begins with its house number."
    assert wording.SEARCH_HINT == "A business name with its city or ZIP code works best. No name? Type the street address, house number first."
    assert wording.NOTE_EMPTY == "Nothing was typed. Type " + asked and wording.NOTE_TOO_LONG == "That is too long to search for. Type " + asked
    assert wording.ASK_FOR_A_BUSINESS_ON_A_PAGE == "That describes a business but doesn't name one. Add its name, or its street address beginning with the house number."
    for page_sentence in (wording.SEARCH_HINT, wording.NOTE_EMPTY, wording.NOTE_TOO_LONG, wording.ASK_FOR_A_BUSINESS_ON_A_PAGE):
        assert "a street or a city" not in page_sentence
    # Since leg D4 the terminal has the search by address too (rule S18). It asks the page's own question, its old version is gone,
    # and its two other sentences ask for what the searches use.
    assert not hasattr(wording, "ASK_FOR_A_BUSINESS")
    assert wording.ASK_FOR_MORE == "Add the business's full name or its city"
    assert wording.GIVING_UP == ("I can't identify this business from what I have, so I won't guess. "
                                 "Run it again when you have its name and its city, or its street address beginning with the house number.")
    every = [value for name, value in vars(wording).items() if name.isupper() and isinstance(value, str)]
    assert not [text for text in every if "a street or a city" in text]   # no sentence anywhere still offers "a street or a city"


def test_the_summary_sentences_say_the_status_as_of_a_date_and_never_fill_a_gap():
    # Phase D, leg D2 (working rule S9). The example in the brief: "Active with the state as of Oct 7, 2026. Florida limited
    # liability company, on record since 2022."
    assert wording.long_day_text(date(2026, 10, 7)) == "Oct 7, 2026" and wording.long_day_text(date(2027, 1, 31)) == "Jan 31, 2027"
    assert [wording.long_day_text(date(2026, month, 1))[:3] for month in range(1, 13)] == ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    assert wording.summary_status_text("Active", date(2026, 10, 7)) == "Active with the state as of Oct 7, 2026."
    assert wording.summary_status_text("Inactive", date(2026, 11, 5)) == "Inactive with the state as of Nov 5, 2026."
    assert wording.summary_status_text(None, date(2026, 10, 7)) == "No status with the state is on record as of Oct 7, 2026."   # a missing status is not "Inactive"
    today = date(2026, 11, 25)
    llc = "Florida limited liability company (LLC)"
    assert wording.summary_record_text(llc, date(2022, 3, 14), today, False) == "Florida limited liability company (LLC), on record since 2022."
    assert wording.summary_record_text(llc, today, today, False) == "Florida limited liability company (LLC), on record since 2026."   # today is not the future
    assert wording.summary_record_text(llc, date(2120, 1, 1), today, False) == "Florida limited liability company (LLC), with a date on record in 2120, which is in the future."
    assert wording.summary_record_text(llc, None, today, False) == "Florida limited liability company (LLC), with no date on record."
    assert wording.summary_record_text(None, date(2022, 3, 14), today, False) == "Entity type not on record, on record since 2022."
    assert wording.summary_record_text("TRUST", None, today, False) == "TRUST, with no date on record."   # a code with no label is shown as the state writes it
    assert wording.summary_record_text(llc, date(2027, 1, 1), today, True) == "Florida limited liability company (LLC). The state lists Jan 1, 2027 as its date."   # decision d78
    assert wording.HEADING_RECORDS == "The records behind this summary"


def test_the_two_sentences_about_a_registrations_place_say_what_the_record_gives_and_claim_no_location():
    # Leg F3, rule P10. Typed out word for word: a test that compares a sentence with its own constant passes when the constant is emptied.
    assert wording.EVIDENCE_TRADE_PLACE_COUNTY == "that registration names {county} as its county, which is the same name as the place you gave"
    assert wording.EVIDENCE_TRADE_PLACE_CITY == "that registration gives a mailing address in {city}, which is the place you gave"
    assert "mailing address" in wording.EVIDENCE_TRADE_PLACE_CITY         # the city is that of a mailing address, and the sentence says so
    banned = re.compile(r"\b(" + "|".join(wording.BANNED_WORDS) + r")\b", re.IGNORECASE)
    for sentence in (wording.EVIDENCE_TRADE_PLACE_COUNTY, wording.EVIDENCE_TRADE_PLACE_CITY):
        assert not banned.search(sentence)                                # rule W4 holds for the new lines
        for claim in ("shop", "store", "located", "location", "runs", "operates", "stands", "is in "):   # neither says where a shop is or that the company runs one there
            assert claim not in sentence.lower(), claim


def test_the_sentences_about_a_typed_zip_code_are_held_here_as_literal_text():
    # Question Q105 (Dec 24, 2026). It fails if a sentence starts to say where a store is, or that no company with the ZIP code exists.
    assert wording.EVIDENCE_ZIP_MATCHES == "principal ZIP code on record is the one you gave"
    assert wording.EVIDENCE_TRADE_ZIP == "that registration gives a mailing address in ZIP code {zip_code}, which is the one you gave"
    assert wording.no_zip_text("32259", False) == (
        "No company on this list has the ZIP code 32259 in its principal address, or in the mailing address of the trade name listed with it. "
        "A store's own address can be on neither.")
    assert wording.no_zip_text("32259", True) == wording.no_zip_text("", False) == ""
    assert wording.name_typed("Acme Roofing", "Tampa", "Bay St", "33602") == (
        'the business name "Acme Roofing"', 'the city "Tampa"', 'the ZIP code "33602"', 'the street "Bay St"')
    assert 'the city "Tampa", the ZIP code "33602"' in wording.identified_text("Acme Roofing", "Tampa", "", "Likely", ("ACTIVE",), 0, "33602")
    # What a match level leaves out is said wherever a sentence about a level or a tie would otherwise be untrue beside a ZIP code.
    assert wording.tied_text(1, "Strong", True) == "1 other company is at the same match level, which does not count the ZIP code."
    assert wording.tied_text(3, "Possible", True) == "3 other companies on the shortlist are at the same match level, which does not count the ZIP code."
    assert wording.tied_text(0, "Strong", True) == "" and "equally well" in wording.identified_text("Acme", "", "", "Strong", (), 1)
    assert "is at the same match level" in wording.identified_text("Acme", "", "", "Strong", (), 1, "33602")
    assert wording.search_order_text(True, True) == wording.SHORTLIST_SEARCH_ORDER + " A level does not count the ZIP code." and wording.search_order_text(False, True) == ""
    assert wording.possible_caution(True, True) == "This is only a POSSIBLE match: the name is similar and the ZIP code agrees, and nothing else confirms it is the company you mean."
    assert wording.possible_caution(False, True) == ("This is only a POSSIBLE match: the search did not find this company by its registered name. "
                                                     "The ZIP code agrees, and nothing else confirms it is the company you mean.")
    assert wording.possible_caution(True, False, True) == "This is only a POSSIBLE match: the name is similar."
    assert wording.possible_caution(False, False, True) == "This is only a POSSIBLE match: the search did not find this company by its registered name."
    assert wording.possible_caution(True, True, True) == wording.POSSIBLE_CAUTION_SHORT   # the longer one would deny the second thing that agrees (leg N2)
    for text in (wording.EVIDENCE_ZIP_MATCHES, wording.EVIDENCE_TRADE_ZIP, wording.NO_ZIP_ON_LIST, wording.LEVEL_WITHOUT_ZIP, wording.TIED_WITH_ZIP_ONE,
                 wording.TIED_WITH_ZIP_MANY, wording.POSSIBLE_CAUTION_ZIP, wording.POSSIBLE_CAUTION_ZIP_NOT_BY_NAME):
        assert not [word for word in wording.BANNED_WORDS if re.search(rf"\b{word}", text, flags=re.I)], text   # rule W4


# --- The license line (leg K1) --------------------------------------------------------------

def test_a_license_is_said_in_dbprs_words_with_its_number_status_and_date():
    said = wording.license_text("Certified Roofing Contractor", "CCC", "CCC0000001", "current, active", date(2027, 8, 31))
    assert said == "certified roofing contractor (DBPR license CCC0000001, current, active, expiration date 2027-08-31)"
    # A type code the repo holds no words of DBPR's for is said as the code, and never turned into a trade by a guess.
    assert wording.license_text(None, "RA", "RA0000001", "current, active", date(2027, 8, 31)) == "DBPR license type RA (DBPR license RA0000001, current, active, expiration date 2027-08-31)"
    assert wording.license_text("", "RA", "RA0000001", "current, active", None) == "DBPR license type RA (DBPR license RA0000001, current, active)"
    # "expires" would say the license is good until that day. Four licenses the file calls current carry a date already past, so the line gives the date and no more.
    assert "expire" not in wording.LICENSE_EXPIRATION and "valid" not in wording.LICENSE_LINE + wording.LICENSE_EXPIRATION + wording.LICENSE_NOTE + wording.LICENSE_CARD_NOTE


def test_a_card_says_how_many_more_licenses_and_nothing_when_there_is_one():
    assert [wording.license_more_text(count) for count in (-1, 0, 1, 2, 8)] == ["", "", "and 1 more license", "and 2 more licenses", "and 8 more licenses"]


def test_the_license_words_hold_no_banned_word_and_name_no_person():
    words = " ".join((wording.LICENSE_LABEL, wording.LICENSE_LINE, wording.LICENSE_EXPIRATION, wording.LICENSE_KIND_BY_CODE, wording.LICENSE_MORE_ONE,
                      wording.LICENSE_MORE_MANY, wording.LICENSE_SEARCH_LINK, wording.LICENSE_NOTE, wording.LICENSE_CARD_NOTE, wording.HEADING_LICENSES))
    assert not [word for word in wording.BANNED_WORDS if re.search(rf"\b{word}", words, flags=re.I)]   # rule W4
    assert wording.LICENSE_LABEL == "Licensed as"                # Andres's words of Dec 17, 2026
    assert "not about the person who holds it" in wording.LICENSE_NOTE and "held by a person who qualifies the business" in wording.LICENSE_NOTE   # ruling R11, as the license flag says it
    # The caveat says what the list is and what it is not: the licenses current and active IN THE FILE, and nothing after the file's day.
    assert "current and active in that file" in wording.LICENSE_NOTE and "A status that changed after the file was fetched is not here." in wording.LICENSE_NOTE
    # One sentence for one license and for several, and true of a saved report read on a later day.
    assert "These lines" not in wording.LICENSE_NOTE and "the licenses" not in wording.LICENSE_NOTE and "had not passed on the day this report was built" in wording.LICENSE_NOTE
    assert wording.HEADING_LICENSES == "Contractor licenses"
    assert wording.LICENSE_CARD_NOTE == "Each license here names this company and is held by a person."   # what the label leaves unsaid, on the card itself (question Q142)
    assert wording.LICENSE_SEARCH_LINK == "DBPR's license search page"   # ruling R27: the link opens a search form, and is named for that



def test_the_words_of_the_redesigned_card_are_held_here_as_literal_text_and_hold_no_banned_word():
    # Dec 18, 2026 (question Q146). Every tag, label and sentence of the shortlist card, typed out, so that a change to one is a
    # change to this test. It fails if a sentence about the registered name's number uses the word rule W4 bans for it, or if a
    # sentence starts to say something about the business where it now says what was compared.
    assert (wording.ACTIVE_TAG, wording.INACTIVE_MARK, wording.NO_STATUS_TAG) == ("Active with the state", "Inactive with the state", "Status not on record")
    assert [wording.status_tag(code) for code in ("A", "I", None, "", "X")] == [
        "Active with the state", "Inactive with the state", "Status not on record", "Status not on record", "Status not on record"]   # a code that is neither is a gap, never "inactive"
    assert list(wording.MATCH_LABELS.values()) == [
        "Name and place match", "Name and city match", "Name and area match", "Name and place match different records", "Only the name matches", "Name matches",
        "Similar name, place matches", "Similar name, city matches", "Similar name, area matches", "Similar name only", "Similar name"]   # decisions d42 and d47
    assert wording.MAY_BE_DIFFERENT == {
        (True, False): "The street may be different.", (False, True): "The city may be different.", (True, True): "The address may be different."}
    assert (wording.DIFFERENT_PRINCIPAL, wording.DIFFERENT_LOCATION) == ("You typed {typed}. The state has {recorded}.", "You typed {typed}. Its location on record is at {recorded}.")
    assert (wording.CHECK_THE_STREET, wording.STREET_IN_REPORT, wording.STREET_BELOW) == (   # decision d49
        "Check the street.", "You typed {typed}. The full principal address is in the report.", "You typed {typed}. The full principal address is further down this page.")
    assert (wording.LABEL_TRADES_AS, wording.FOLD_HOW_MATCHED, wording.MATCHING_RULES_LINK) == ("Trades as", "How we matched these", "Read the matching rules")
    assert (wording.count_text(1, wording.ONE_COMPANY_MORE_ONE, wording.ONE_COMPANY_MORE_MANY), wording.count_text(4, wording.ONE_COMPANY_MORE_ONE, wording.ONE_COMPANY_MORE_MANY)) == ("No, show 1 other company", "No, show 4 other companies")
    # Andres, Dec 24, 2026: short sentences, and no number for how alike two names are.
    assert wording.WHY_NAME == {
        "typed": "The name you typed.", "holds": "Its name holds every word you typed.", "matches": "Its name matches the one you typed.", "similar": "A similar name.",
        "trade typed": "Its trade name is the name you typed.", "trade holds": "Its trade name holds every word you typed.", "trade matches": "Its trade name matches the one you typed.", "trade similar": "Its trade name is similar.",
        "site typed": "The name {name}, on record for one of its locations, is the name you typed.", "site matches": "The name {name}, on record for one of its locations, matches the one you typed.",
        "site holds": "The name {name}, on record for one of its locations, holds every word you typed.", "site similar": "The name {name}, on record for one of its locations, is similar.",
    }
    assert wording.WHY_TRADE_NAME_AND_PLACE == {
        "trade typed": "Its trade name is the name you typed, and was registered {registered}.",
        "trade holds": "Its trade name holds every word you typed, and was registered {registered}.",
        "trade matches": "Its trade name matches the one you typed, and was registered {registered}.",
        "trade similar": "Its trade name is similar, and was registered {registered}.",
    }
    sentences = {
        "WHY_NAME_AND_PLACE": "The name you typed, and its principal address is in {place}.",
        "WHY_PLACE": "Its principal address is in {place}.",
        "WHY_PLACE_STREET": "Its principal address is at the house number and street you typed{in_place}.",
        "WHY_PLACE_TRADE": "Its trade name was registered {registered}.",
        "WHY_PLACE_SITE": "It has a location on record in {place}.",
        "WHY_PLACE_SITE_NEAR": "It has a location on record near the place you typed.",
        "WHY_PLACE_SITE_STREET": "It has a location on record at the house number and street you typed{in_place}.",
        "WHY_PLACE_APART": "It has a location on record in {place}, under another name.",
        "WHY_PLACE_APART_NEAR": "It has a location on record near the place you typed, under another name.",
        "WHY_NO_PLACE": "No principal city is on record.",
        "WHY_CITY_IN_NAME": "Its name holds every word of the city you typed.",
    }
    assert {name: text for name, text in vars(wording).items() if name.startswith("WHY_") and isinstance(text, str)} == sentences   # these, and no other
    assert wording.REASONS_LEAVE_OUT == 'The reasons below leave out "the", "and" and legal endings such as LLC, INC and COMPANY.'
    on_the_card = {"CARD_PLACE_BY_TRADE": "The place matches through its trade name, which was registered {registered}.", "CARD_PLACE_BY_SITE": "The place matches through another location on record.",
                   "CARD_NAME_BY_SITE": "The name matches through {name}, a location on record.", "CARD_SIMILAR_BY_SITE": "The similar name is {name}, a location on record.",
                   "CARD_NAME_BY_TRADE": "The name matches through {name}, a registered trade name.", "CARD_SIMILAR_BY_TRADE": "The similar name is {name}, a registered trade name."}
    assert {name: text for name, text in vars(wording).items() if name.startswith("CARD_")} == on_the_card
    assert (wording.MAILS_TO_ZIP, wording.MAILS_TO_CITY, wording.NAMES_COUNTY) == ("with a mailing address in ZIP code {zip_code}", "with a mailing address in {city}", "with {county} as its county")
    whole = [*wording.WHY_NAME.values(), *wording.WHY_TRADE_NAME_AND_PLACE.values(), *sentences.values(), *on_the_card.values()]
    for text in whole + [wording.ACTIVE_TAG, wording.NO_STATUS_TAG, *wording.MATCH_LABELS.values(), wording.LABEL_TRADES_AS, wording.FOLD_HOW_MATCHED]:
        assert not [word for word in wording.BANNED_WORDS if re.search(rf"\b{word}", text, flags=re.I)], text   # rule W4
        assert not re.search(r"\b(owner|shop|store|located|operates|runs|uses)\b", text, flags=re.I), text      # what the register says, and nothing about where or how the business works
    for text in whole:
        assert text[0].isupper() and text.endswith(".") and len(text.split()) <= 16, text   # whole sentences, and short ones


def test_a_source_line_gives_its_day_in_words_and_says_when_the_day_is_an_estimate():
    at = datetime(2026, 12, 3, 20, 41, tzinfo=timezone.utc)
    assert (wording.fetched_line(at, False), wording.fetched_line(at, True)) == ("Fetched Dec 3, 2026", "Fetched about Dec 3, 2026")   # rule W1


def test_what_was_typed_is_listed_as_a_sentence_lists_things():
    assert [wording.joined(parts) for parts in ((), ("a",), ("a", "b"), ("a", "b", "c"))] == ["", "a", "a and b", "a, b and c"]


def test_an_address_line_in_title_case_changes_the_case_of_letters_and_nothing_else():
    # Dec 18, 2026. The state's file is in capitals, and a card shows a street as a street sign writes it. It fails if the
    # function adds, drops or moves a character, lowers a compass point, or writes an ordinal as 103Rd. Every line is invented.
    cases = {
        "2560 EMERSON STREET": "2560 Emerson Street",
        "12  INVENTED TRACK RD STE 4": "12  Invented Track Rd Ste 4",     # the record's two spaces stay
        "450 NW 103RD ST": "450 NW 103rd St",                             # a compass point stays in capitals, and an ordinal's ending is small
        "1 SE 2ND AVE": "1 SE 2nd Ave", "7 N 1ST ST": "7 N 1st St", "9 E 44TH PL S": "9 E 44th Pl S",
        "PO BOX 12": "PO Box 12", "5500 US HIGHWAY 1 N": "5500 US Highway 1 N", "100 SR 13": "100 SR 13", "12 CR 210 W": "12 CR 210 W",
        "400B INVENTED WAY": "400B Invented Way", "12 INVENTED WAY STE 4C": "12 Invented Way Ste 4C",   # letters after a digit that are no ordinal stay as the record has them
        "8 ST. JOHN'S AVE": "8 St. John's Ave", "3 O'INVENTED CT": "3 O'Invented Ct",
        "450 MCINVENTED RD": "450 Mcinvented Rd",                          # nothing is guessed about a name
        "12 CALLE PEÑA": "12 Calle Peña", "4 BLDG 'A' ST": "4 Bldg 'A' St",   # a letter outside A to Z is a letter, and a quoted unit letter is no possessive (review round 1)
        "12 invented way": "12 Invented Way", "#12 INVENTED-TRACK RD": "#12 Invented-Track Rd",
        "5 ßX RD": "5 ßX Rd", "12 KİRAZ ST": "12 KİRAZ St", "2 ﬁELD RD": "2 ﬁELD Rd",   # a word whose case change would add or swap a character stays as recorded (review round 2)
        "12 JOHN'İ ST": "12 John'İ St", "3 µM ST": "3 µM St", "5 ſW RD": "5 ſW Rd", "9 ſTREET": "9 ſTREET",   # in every branch, and also when the swap keeps the length (review round 3)
        "": "", "   ": "   ", "12345": "12345",
    }
    for line, shown in cases.items():
        assert wording.title_case(line) == shown, line
        assert wording.title_case(line).upper() == line.upper() and len(wording.title_case(line)) == len(line)   # the same characters in the same places, case aside
        assert all(a == b or (a.lower() == b and b.upper() == a) or (a.upper() == b and b.lower() == a) for a, b in zip(line, wording.title_case(line))), line   # character by character, each is the record's own in its other case at most, and turns back into it
    places = {"JACKSONVILLE, FL": "Jacksonville, FL", "FORT  LAUDERDALE, FL": "Fort  Lauderdale, FL", "ST. AUGUSTINE, FL": "St. Augustine, FL",
              "PONTE VEDRA BEACH": "Ponte Vedra Beach", "N MIAMI BEACH, FL": "N Miami Beach, FL", "INVENTED CITY, ON": "Invented City, ON", "": ""}
    for place, shown in places.items():
        assert wording.place_title_case(place) == shown, place            # the city in title case, and the state after the last comma as the record writes it
