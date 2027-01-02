"""wording.py: every fixed sentence, label and heading a contractor can be shown (Phase C, leg C3).

Why one module: a reviewer who wants to know what Datum can say to a contractor reads this
file and nothing else. The report builder, the terminal command and the web app all take
their words from here. A test reads the code of the functions that lay out a report or
talk in the terminal, and it fails when one of them holds a sentence of its own.

What is NOT here, on purpose: the wording of a linked record. A federal lien or a license
is described by the mart's own columns (citation, status, status_note, caveat), exactly as
dbt wrote them, so that the text a contractor reads was reviewed with the rule that made it.

Three rules shape these words (docs/prompts/florida_master.md, section 6):
    W2  the summary line counts flags, and a report that shows a flag never says "No flags found".
        A closed federal lien is shown on its card and left out of the count (questions Q36 and Q101)
    W4  a report never reassures. The words in BANNED_WORDS never appear on a page
    W6  the app never asks for an owner's name, and never shows the typed note back
"""

import re                                   # finds each run of letters in an address line (title_case)
from datetime import date, datetime         # the types of the dates these sentences print

# --- Rule W4: words that never appear on a page ---------------------------------------
BANNED_WORDS = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")
# Each one would turn a list of records into a judgment about the business. The tests look
# for them as the START of a word, so "scores" and "recommended" are caught too.

# --- The lines every report carries ---------------------------------------------------
NO_FLAGS = "No flags found in the sources checked."            # the exact line of acceptance test A8. Never "clean"
NO_OPEN_FLAGS = "No open flags found in the sources checked."
CLOSED_LIENS_ONE = "1 closed lien is shown below."
CLOSED_LIENS_MANY = "{count} closed liens are shown below."
# Question Q36, answered by Andres on Dec 10 or 11, 2026, with these sentences given on Dec 11: a released federal lien is not
# counted in the summary, and its card still shows as closed. Since Dec 24, 2026 that holds for every closed federal lien
# (question Q101). When such liens are a report's only flags, NO_FLAGS would stand above a lien card (rule W2 forbids that),
# and a count would call a closed lien a flag found. So the summary then reads NO_OPEN_FLAGS and one of the two sentences after it.
CONFIRMED_ONLY = (
    "Datum links a lien or a license to a company by its name and ZIP code, or by the name alone when the record has no ZIP code. "
    "The street can differ, and so can an ending such as LLC or INC. "
    "A lien or a license with another name or ZIP code, or with more than one possible match, is not shown, so this report can miss one. "
    "A federal tax lien whose status the state's files leave unclear is not shown either."
)
# Rule W4: on EVERY report, with or without flags, in the same words. It says what the report
# cannot see, and because it never changes it hints at nothing about one company. Until Dec 24, 2026 it
# promised that a record "at a different address" is not shown. Rulings R1 and R3 never read the street,
# and 1,259 of the 9,926 liens shown that night had another house number (decision d43). Ruling R45 reads the street
# number of a few liens, but most liens with another street are still shown, so the sentence says that it can differ (decision d75). The last sentence is ruling R7 (decision d49).
DISCLAIMER = "Sourced public-record facts, not advice. Verify on the official record before relying on them."
# Word for word the disclaimer report.py has printed since October.

REPORT_TITLE = "Datum company check: {name}"
BUILT_ON = "Report built {day}"

# --- The company's own record ---------------------------------------------------------
LABEL_LEGAL_NAME = "Legal name"
LABEL_DOCUMENT_NUMBER = "Document number"
LABEL_STATUS = "Status with the state"
LABEL_ENTITY_TYPE = "Entity type"
LABEL_DATE_ON_RECORD = "Date on record"
LABEL_ADDRESS = "Principal address"
LABEL_COMPANY_SOURCE = "Official record"

STATUS_ACTIVE = "Active"
STATUS_INACTIVE = "Inactive"
NOT_ON_RECORD = "Not on record"                                # a gap in the state's data is said plainly and never filled in
DATE_ON_RECORD = "{day} (may be an effective date; confirm on the official record)"   # report.py's wording, unchanged
COMPANY_CITATION = "Florida Division of Corporations (Sunbiz) record, document number {document_number}"
COMPANY_PUBLISHED = "data published {day}"

FILING_TYPES = {                            # plain-English labels for the state's codes, as report.py has had them (🟡 from samples)
    "FLAL": "Florida limited liability company (LLC)",
    "DOMP": "Florida corporation (for profit)",
    "DOMNP": "Florida nonprofit corporation",
    "DOMLP": "Florida limited partnership",
    "FORP": "Out-of-state corporation registered in Florida",
    "FORL": "Out-of-state LLC registered in Florida",
    "FORNP": "Out-of-state nonprofit registered in Florida",
}
# A code that is not in this list is shown as the state writes it. Nothing is guessed.

# --- The two flags that come from the company's own record ------------------------------
# The rule, the wording and the caveat are the flags table of docs/mvp_plan_nov8.md, section 4, word for word.
FLAG_INACTIVE_TITLE = "Inactive with the state"
FLAG_INACTIVE_TEXT = "Inactive with the Florida Division of Corporations"
FLAG_INACTIVE_CAVEAT = "Data as of the snapshot date; changes since then aren't covered until the events file is loaded"
FLAG_NEW_TITLE = "New company"
FLAG_NEW_TEXT = "On record since {day}"
FLAG_NEW_CAVEAT = "May be an effective date"
OUT_OF_STATE_TYPES = frozenset({"FORP", "FORL", "FORNP", "FORLP"})   # formed in another state or country, and registered here
FLAG_NEW_IN_FLORIDA_TITLE = "Newly registered in Florida"
FLAG_NEW_IN_FLORIDA_TEXT = "On record in Florida since {day}"
FLAG_NEW_IN_FLORIDA_CAVEAT = "This company was formed outside Florida and may be older. The date is from its Florida record and may be an effective date"
# Decision d43: for a company from another state the date on record is its Florida registration, and the state's file has no date
# of formation. "New company" stood on a bank and on a university that are not new.
NEW_COMPANY_MONTHS = 12                     # "Date on record within 12 months", from the same table
FLAG_NEW_LISTED_TEXT = "The state lists {day} as its date"
FLAG_NEW_LISTED_IN_FLORIDA_TEXT = "The state lists {day} as the date of its Florida record"
# Decision d78: these two stand when the date is later than the state's own file. A filer may pick a day up to 90 days ahead, so a file of
# October holds companies dated Jan 1, 2027. They were on record in October, and "on record since Jan 1, 2027" would be false.

# --- The summary at the top of a report (Phase D, leg D2; working rule S9) ----------------
# A contractor reads the first lines and stops. They answer "is it real, and is anything on the
# record" from facts the report shows further down, and they give no verdict. The order is the
# rule's: the status as of the day the state published the record, the entity type and the year
# of the date on record, the summary line (summary_line below), and then CONFIRMED_ONLY.
# Since decision d46 the web page opens with the rows of GLANCE_* below, and only the terminal still prints this paragraph.
SUMMARY_STATUS = "{status} with the state as of {day}."
# "As of" the published date, and never "is active": a change after that date is not checked
# (rule W5 lists it), and a company first seen in a daily file has a later date than the snapshot.
SUMMARY_NO_STATUS = "No status with the state is on record as of {day}."
SUMMARY_TYPE_SINCE = "{entity_type}, on record since {year}."
SUMMARY_TYPE_DATE_AHEAD = "{entity_type}, with a date on record in {year}, which is in the future."
# 35 companies have a date on record that has not come yet. "On record since 2120" would be false.
SUMMARY_TYPE_LISTED = "{entity_type}. The state lists {day} as its date."   # decision d78
SUMMARY_TYPE_NO_DATE = "{entity_type}, with no date on record."
SUMMARY_NO_TYPE = "Entity type not on record"                  # stands where the entity type would, when the state has none
HEADING_RECORDS = "The records behind this summary"            # the company record table and the two lists of sources sit under it

# --- The four facts that open a report's page (decision d46) ------------------------------
# Andres's goal of Dec 24, 2026: a contractor knows within ten seconds what they are looking at and what is on the record.
# Each row says what one source holds, with the day that source's data runs through. No row says why somebody is looking.
GLANCE_REGISTRATION = "Florida registration"
GLANCE_LIENS = "Federal tax liens"
GLANCE_AS_OF = "as of {day}"
GLANCE_NO_STATUS = "No status given"
GLANCE_SINCE = "{status}, on record since {since}"
GLANCE_DATE_AHEAD = "{status}, with a date on record in {year}, which is in the future"
GLANCE_LISTED = "{status}. The state lists {day} as its date."                 # decision d78
GLANCE_LISTED_NEW = "{status}, {new}. The state lists {day} as its date."      # {new} is the title of the report's own flag: "new company"
GLANCE_NO_DATE = "{status}, with no date on record"
GLANCE_NO_LIEN = "None shown for this company"             # never "none" and never "none matched": a lien under another name can be missed, and one that
                                                            # is matched is held back when the state's files contradict each other about it (ruling R7)
GLANCE_LIEN_FILED = "Filed {day}"
GLANCE_OPEN_LIEN_FILED = "Open one filed {day}"             # beside a closed one, so that the date can't be read as the closed one's
GLANCE_NEWEST_LIEN = "Newest open one filed {day}"
GLANCE_LICENSES_ACTIVE = "{licenses}, current and active"
GLANCE_LICENSES_INACTIVE = "{licenses}, inactive"
OPEN_RECORD = "Open the state's own record"
FOLD_CAN_MISS = "What this report can miss"                 # holds CONFIRMED_ONLY, which stood in view until decision d46
BACK_TO_RESULTS = "Not the right company? Go back"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# --- A flag card ------------------------------------------------------------------------
HEADING_FLAGS = "Flags"
LABEL_FLAG_DATE = "Date on the record"
LABEL_FLAG_STATUS = "Status"
LABEL_SOURCE = "Source"
FETCHED = "fetched {day}"
FETCHED_ABOUT = "fetched about {day}"       # rule W1: an estimated fetch time is shown with "about"

# --- Sources (rule W5) ------------------------------------------------------------------
HEADING_CHECKED = "Sources checked"
HEADING_NOT_CHECKED = "Not checked"
DATA_THROUGH = "data through {day}"
COMING_SOON = " (coming soon)"              # after three lines of "Not checked" and no other, in the words Andres approved on Dec 17, 2026
COMING_SOON_SOURCES = ("duval",)            # the rows of source_coverage, by their source, whose "Not checked" line ends with COMING_SOON
NOT_CHECKED_ALWAYS = (                      # what no table of flags lists. Datum has loaded none of them, except that since leg F1 it holds the fictitious names
                                            # that companies own. Since leg J1 a report lists some of them, those of registrations owned only by companies,
                                            # and it can't see the registrations a person co-owns (question Q89), so the line names those (question Q128, decision d46)
    "Court cases" + COMING_SOON,
    "UCC (Uniform Commercial Code) filings" + COMING_SOON,
    "Recorded documents in other counties",
    "How a business pays its bills (its payment history)",
    "Electrical and other licenses that are not in DBPR's construction file",
    "Fictitious names (the names a business trades under) that are not listed here, such as ones registered together with a person",
    "Changes to a company's status after the snapshot date",
)

# --- What a page folds away until it is opened ------------------------------------------
# A paragraph that explains how matching or a rule works stands inside a closed <details> element under the first summary,
# and a checked source's note under the second (Dec 17, 2026). No paragraph's words change: only where it stands does.
FOLD_HOW_MATCHED = "How we matched these"
FOLD_PRINCIPAL_COMPARED = "How we compared principal addresses"   # when none matched. "These" would be the locations above it, which matched by another rule
FOLD_MORE_ABOUT_SOURCE = "More about this source"
# Inside a "How we matched these" fold the rule stands as short bulleted groups, under these headings in this order
# (approved by Andres on Dec 17, 2026, with E.M.R.O. CORPORATION, INC. as the example), on an address search and on a
# report. A check mark stands before each typed part that agrees with a company's record, and each says only what the
# record holds. A name search has no groups and no marks since Dec 24, 2026 (decision d45): one short reason for each company.
GROUP_YOU_TYPED = "You typed"
GROUP_MATCHES_WHEN = "A company matches when"
GROUP_LEFT_OUT = "Ignored when comparing street names"
GROUP_STILL_COMPARED = "Still compared, so type them if you have them"
GROUP_WHY = "Why this company matched"
MATCHED_HOUSE = "house number {house_number}"
MATCHED_STREET = "street name {words}"
MATCHED_CITY = "city {city}"
# MATCHED_*: what an address search compared, as the company's record holds it: the house number its address begins
# with, its street name's words once the three things are left out, and its principal city when a city was given.
CHECK_MARK = "✓"
NEW_TAB_MARK = "↗"                          # drawn after a link to an official record; a screen reader is not read it
NEW_TAB = " (opens in a new tab)"           # read aloud after that link, and not shown
MAPS_LINK_NOTE = " (opens in Google Maps)"   # read aloud after an address that links to a map, and not shown, so the address itself is still read (question Q147)

# --- The license line (leg K1) -------------------------------------------------------------
LICENSE_LABEL = "Licensed as"
# Andres's words of Dec 17, 2026, with his example: "Licensed as: certified roofing contractor (DBPR license
# CCC1234567, current)". A shortlist card and a report show the line for a company that a DBPR contractor license
# names, when that license is current and active in DBPR's file (the mart company_licenses, question Q141) and its
# expiration date has not passed on the day the page is built. A company
# with no such license shows nothing: no line says "no license", because the file leaves out whole kinds of license
# and whole professions, and a missing line must not read as a finding. The kind is DBPR's own name for the license
# type, never a guess from the company's name. Question Q142 holds what the label leaves unsaid: a person holds the
# license and the license names the business (ruling R11), which LICENSE_NOTE says on a report.
LICENSE_LINE = "{kind} (DBPR license {license_number}, {status}{expiration})"
LICENSE_EXPIRATION = ", expiration date {day}"              # as DBPR's file gives it. Not "expires": the file is a snapshot, and four licenses it calls current carried a date
                                                            # that had passed on the day of the file. A license whose date has passed on the day a page is built is not shown at all
LICENSE_KIND_BY_CODE = "DBPR license type {code}"           # for a type code the repo holds none of DBPR's words for (seed dbpr_license_type_map)
LICENSE_MORE_ONE = "and 1 more license"                     # a card shows one license; a report lists every one
LICENSE_MORE_MANY = "and {count} more licenses"
LICENSE_SEARCH_LINK = "DBPR's license search page"
# The link opens DBPR's search form, not the license: DBPR publishes no address for one license (ruling R27). So the
# link is named for what it opens, and the license number stands in the line for the reader to type there.
LICENSE_NOTE = ("From DBPR's construction licensee file. Listed here: each license that names this company and is current and active "
                "in that file, with an expiration date that had not passed on the day this report was built. A license is held by a "
                "person who qualifies the business. What is listed is about the license, not about the person who holds it. "
                "A status that changed after the file was fetched is not here.")
# The caveat the inactive-license flag carries (the macro dbpr_license_flag_rows), in the words that fit lines that
# are not flags, with what the list leaves out. A report prints it once under its licenses. It reads the same under
# one license and under several, and it stays true of a saved report read on a later day.
LICENSE_CARD_NOTE = "Each license here names this company and is held by a person."
# A card is short, so it says the one thing the label "Licensed as" leaves unsaid (ruling R11, question Q142), in the
# small print beside the source. It is about the licenses the card counts, one or several, and not about every
# contractor license: about one in nine of DBPR's contractor licenses names no company.
HEADING_LICENSES = "Contractor licenses"
# A report's licenses stand under a heading of their own, after the flags. Without it they would fall under the last
# flag's heading in a saved report, and a license that is current and active would read as part of a flag.


def license_text(license_type: str | None, occupation_code: str, license_number: str, status: str, expiration_date: date | None) -> str:
    """One license as a line says it: its kind in DBPR's words, in lower case, then the number, the status and the date."""
    kind = license_type.lower() if license_type else LICENSE_KIND_BY_CODE.format(code=occupation_code)
    expiration = LICENSE_EXPIRATION.format(day=day_text(expiration_date)) if expiration_date else ""
    return LICENSE_LINE.format(kind=kind, license_number=license_number, status=status, expiration=expiration)


def license_more_text(count: int) -> str:
    """What a card says after its one license when the company has more. "" when it has no more."""
    if count < 1:
        return ""
    return LICENSE_MORE_ONE if count == 1 else LICENSE_MORE_MANY.format(count=count)


# --- The names a company is registered to trade under (leg J1) ---------------------------
TRADE_NAMES_LABEL = "Also registered to trade under"
MORE_TRADE_NAMES_ONE = "1 more registered trade name"            # the fold under the first few: Walmart's company has 279
MORE_TRADE_NAMES_MANY = "{count} more registered trade names"
# Andres's words of Dec 17, 2026. A report shows the trade names whose registration is active, had not passed its
# expiration date when Datum read the state's list (decision d51), and names its company by the company's own document number, each
# linked to the state's search page with its registration number (ruling R9). It says what the register says and
# nothing about what the company does under the name. Andres also gave a sentence for a company with none, "No trade
# name registration lists this company as its owner." It is not used: under question Q89's working rule no table past
# staging holds the registrations a person co-owns, so Datum can't know that none of them names the company, and the
# sentence would be false for some companies (question Q128).
TRADE_NAME_RAN_TO = "Registered through {day}. Datum has not seen a newer state list, so a renewal may be missing."
# Decision d51, for a registration whose last day has passed since Datum read the state's list. The state publishes a
# whole list four times a year, and a renewal reaches Datum only with the next one (questions Q78 and Q81).


def trade_name_note(expires: date | None, on: date) -> str:
    """What stands under a trade name on the day `on`: "" up to the registration's last day, and the sentence above after it."""
    return TRADE_NAME_RAN_TO.format(day=long_day_text(expires)) if expires and expires < on else ""


# --- How the company was identified (rules W6 and W7) -------------------------------------
LABEL_IDENTIFIED = "How this company was identified"
IDENTIFIED_BY_SEARCH = "from {fields} · {matched} ({evidence}) · chosen by the user from a shortlist."     # `matched` is the card's label, or in the terminal "match level Strong"
IDENTIFIED_BY_NUMBER = "opened by its document number, so no match level applies."
# It does not say "no search was made". The builder cannot know that: it only knows that it
# was handed no identification.
FIELD_BUSINESS_NAME = 'the business name "{value}"'
FIELD_CITY = 'the city "{value}"'
FIELD_ZIP_CODE = 'the ZIP code "{value}"'
FIELD_STREET = 'the street "{value}"'
TIED_ONE = "1 other company matched equally well."
TIED_MANY = "{count} other companies matched equally well."
TIED_ON_LIST_ONE = "1 other company on the shortlist matched equally well."
TIED_ON_LIST_MANY = "{count} other companies on the shortlist matched equally well."
TIED_SAME_LABEL_ONE = "1 other company on the shortlist had the same label."
TIED_SAME_LABEL_MANY = "{count} other companies on the shortlist had the same label."
TIED_WITH_ZIP_ONE = "1 other company{on_list} is at the same match level, which does not count the ZIP code."
TIED_WITH_ZIP_MANY = "{count} other companies{on_list} are at the same match level, which does not count the ZIP code."
# With a ZIP code typed (question Q105), "equally well" could be untrue: two companies at one level can differ in it.
# Two wordings, because the count behind them differs. At the level Strong (the same name, and
# the city agrees when one was given) every candidate the search brought back is counted. At
# the levels Likely and Possible only the companies on the shortlist are counted, and so the
# sentence says "on the shortlist". A sentence must not claim more than its count covers.

# --- The search and the shortlist (the terminal command now, the web app in leg C4) -------
NAME_IGNORING = "ignoring capitals and legal endings such as LLC, INC or CORP, counting the word AND and the sign & as the same, and JOE'S and JOES too, and reading anything else that is not a letter A to Z or a digit as a space"
# Exactly what the name comparison in search.py does before it calls two names the same. It
# puts both in capitals, turns every run of characters that are not A to Z or 0 to 9 into one
# space (search.name_key), and removes the legal endings at the end (search.without_suffixes).
# Since Dec 24, 2026 (question Q152) it also tries both names with every "&" written out as the
# word, and since Andres's answer of the same day with every 'S at the end of a word closed up
# (search.readings, search.possessive_readings). One of the readings has to agree. JOE'S and
# JOES stand for every such pair of words, because the example is shorter than the rule.
# The list of endings is longer than three (CO, LTD, LP, PA and others are on it), which is
# why the phrase says "such as". It does NOT say "ignoring punctuation": A.B.C becomes A B C,
# which is not ABC.
EVIDENCE_EXACT_NAME = f"name matches ({NAME_IGNORING})"
EVIDENCE_SIMILAR_NAME = "name is similar ({similarity}/100)"
EVIDENCE_NAME_NOT_FOUND = "not found by its registered name (similarity {similarity}/100)"
# Leg F2. Said in the place of EVIDENCE_SIMILAR_NAME for a company that only the trade-name
# step brought back and whose registered name does not hold every typed word. Every other
# company on a list was returned by the question asked of the registered names, or holds
# every typed word in its registered name, and "similar" says so. This one is on the list
# because of a trade name, and its registered name can be nothing like the business name
# that was searched. The sentence says exactly that, and gives the measured number without
# calling the name similar. It does not say "similar to what you typed": the number compares
# the registered name with the business name read from the note, which a page shows nearby,
# and a note can be a whole sentence (rule W6).
EVIDENCE_CITY_MATCHES = "principal city on record begins with the city you gave"
# "Begins with", because that is the comparison (search.city_matches): PONTE VEDRA finds a
# company in PONTE VEDRA BEACH. It also means JACKSONVILLE finds one in JACKSONVILLE BEACH,
# which is another city, so the sentence may not say "city matches". The shortlist shows the
# company's city next to it. The city compared is the principal address's, the only one the table holds.
EVIDENCE_CITY_IN_SHORT = "principal city on record is {city}, which is the city you gave in another spelling"
EVIDENCE_OTHER_CITY = "principal city on record is {city}, and that spelling does not begin with the city you gave"
# It used to end "not the city you gave". The comparison is one of spelling, so the sentence
# says only what was compared, and never that the company is in another city. Until question
# Q41 was built, ST AUGUSTINE did not begin with "St. Augustine", because of the full stop.
# Since then search.city_matches() also reads punctuation as a space and ST, ST. and SAINT as
# one word. This sentence is said only when neither reading agrees, so the spelling it quotes
# never begins with what was typed. EVIDENCE_CITY_MATCHES above can now stand beside a record
# spelled another way, such as ST. AUGUSTINE for a typed "Saint Augustine".
EVIDENCE_CITY_IN_ANOTHER_STATE = "principal city on record is {city}, {state}, which is not in Florida"      # the typed Hollywood, and HOLLYWOOD, CA (decision d76)
EVIDENCE_NO_CITY = "no principal city on record for this company"   # the principal address is the only one the table holds
EVIDENCE_CITY_IN_NAME = "every word of the city you gave is in the company's name"
# Phase D rule S14 (leg D3). The extraction step reads a place out of a note as the city, also
# when the place is part of the registered name: "v pizza lake buena vista" came back as the
# business "V Pizza" and the city "Lake Buena Vista". Such a company is moved up the list, and
# this line says why. It says exactly what was compared (search.city_in_name: whole words, in
# any order, legal endings left out), and it is given BESIDE the line about the principal city,
# never in its place. It does not say the company is in that city, and it changes no match level.
EVIDENCE_TRADE_NAME = "registered with the state to trade under the name {trade_name} (fictitious name registration {registration_number})"
# Leg F2. A fictitious name is a name a business trades under that is not its registered name,
# and the state keeps a register of them. A shop is often run by a company whose registered
# name does not hold the name on the sign, and so the name search also looks for the typed
# name among the ACTIVE trade names of companies (the mart company_trade_names, leg F1).
# When it finds one for a company, this line says so beside that company. It says what the
# register says and nothing more: the company is registered to trade under the name. It does
# not say the company uses the name, runs a shop with that name, or is the business the
# contractor means. It gives the registration number, so that a reader can look the
# registration up. Until Dec 18, 2026 it also printed the address of the state's search page
# as text. A card now gives that page once, as a link under the reasons (TRADE_NAME_SOURCE_LINK
# below), and the terminal says it in the line's source. Like EVIDENCE_CITY_IN_NAME it is a reason for the company's place on the list, and the
# level does not read it (rule S4). No owner of a trade name is a person here: the mart holds
# only names whose owner is a registered company.
EVIDENCE_TRADE_PLACE_COUNTY = "that registration names {county} as its county, which is the same name as the place you gave"
# Leg F3, rule P10. What was compared: the city the extraction step returned, and the COUNTY the
# fictitious-name registration above names, each simplified the same way, with ST, ST. and
# SAINT read as one word and a last word COUNTY left off what was typed (search.
# trade_place_agreement). The two had to be equal as a whole. The county is shown as the
# state's file writes it. The line stands directly under EVIDENCE_TRADE_NAME and says why
# the company stands where it does on the list. It says what the registration's record
# gives. It does not say that a shop stands in that county or that the company runs one
# there, and it changes no match level (rule P8).
# "The same name as" is Andres's answer to question Q106 (Dec 15, 2026): the code compares two
# names, and a town can have the name of a county it does not lie in, so the sentence claims
# no more than that the names are equal.
EVIDENCE_TRADE_PLACE_CITY = "that registration gives a mailing address in {city}, which is the place you gave"
# Leg F3, rule P10. What was compared: the city the extraction step returned, and the CITY of
# the MAILING address the registration gave, each simplified the same way and equal as a
# whole. It is used when the county does not agree. When both agree, the county's sentence is
# shown alone. A mailing address is where the state writes to the registration's owner. It is
# not always where a shop stands, and this sentence does not say that it is.
EVIDENCE_ZIP_MATCHES = "principal ZIP code on record is the one you gave"
EVIDENCE_TRADE_ZIP = "that registration gives a mailing address in ZIP code {zip_code}, which is the one you gave"
# Question Q105 (Dec 24, 2026). What was compared: the five digits typed in the note, and the first five digits of the
# company's principal ZIP code or of the mailing ZIP code its trade-name registration gave (search.zip_code_matches). Both
# lines are reasons for the company's place on the list and change no match level. Like EVIDENCE_TRADE_PLACE_CITY, the second
# says where the registration's mail goes and not that a shop stands there.
TRADE_NAME_CITATION = "Florida Division of Corporations fictitious name registration {registration_number}"
TRADE_NAME_SOURCE_LINK = "the state's search page"             # what the register's own address opens: a general search, and not one registration (ruling R9)
TRADE_NAME_PAGE_ADDRESS = "https://dos.sunbiz.org/scripts/ficidet.exe?action=DETREG&docnum={registration_number}&rdocnum={registration_number}"
# Question Q79, answered by Andres on Dec 18, 2026: a person may tap a direct link to a
# registration's own page. That site's robots file disallows every automated client, and a
# tap is a request from the person's own browser, so the link is allowed and no program of
# Datum's requests the address: not to check it, and not in a test. The form of the address
# is the one docs/access/sunbiz.md recorded on Sept 15, 2026, when one such page was opened
# once in a browser to document the site. The page of matching rules says that the link is
# built and that Datum does not check the page. Only a number in the register's own shape
# gets it (report_builder.registration_page); any other keeps the search page, and the card says so.
# What a page writes as the source of the three lines above. Each is a statement of the
# fictitious-name register, which is another record than the company's own, fetched at
# another time, and so its Fact carries this citation and that register's fetch time.
EVIDENCE_ACTIVE = "ACTIVE"
EVIDENCE_INACTIVE = "INACTIVE with the state"
EVIDENCE_NO_STATUS = "status not on record"
# The thirteen lines above (TRADE_NAME_CITATION aside, which is a source and not a reason) are what
# search.evidence() says beside a company. Eight were written in
# search.py in leg C2 and moved here unchanged, so that this file holds them all,
# EVIDENCE_CITY_IN_NAME is leg D3's, and EVIDENCE_TRADE_NAME and EVIDENCE_NAME_NOT_FOUND are leg F2's. They are not all reasons for the match LEVEL. Six are:
# the three about the name and the three about the principal city, which is all match_level()
# reads (EVIDENCE_NAME_NOT_FOUND says the same of the level as EVIDENCE_SIMILAR_NAME: the name is not exact). The three about the status are facts about the company. EVIDENCE_CITY_IN_NAME is a
# reason for the company's place on the list, and the level does not read it (rule S4).
# EVIDENCE_TRADE_NAME is the same kind of reason, and so are leg F3's two, EVIDENCE_TRADE_PLACE_COUNTY and EVIDENCE_TRADE_PLACE_CITY.
INACTIVE_MARK = "Inactive with the state"
# Working rule S10 (leg D2): the shortlist says this BESIDE an inactive company's name. Until
# then the only sign was the last of its reasons, EVIDENCE_INACTIVE above, which Andres did not
# see on Nov 24. On a SHORTLIST that reason is left out when the mark is shown, so the list
# says it once. Everywhere else the reason stays as it was: in the line of a report that says
# how its company was identified, and in the terminal's question about a Possible match.
# The mark is the status on the record and nothing more.
# --- The shortlist card as redesigned on Dec 18, 2026 (question Q146) -----------------------
# Andres gave the card's order and its words on Dec 18, 2026: the name, the trade name the search matched in a small
# pill, the address beside a map pin, one row of tags and the license line. Since Dec 24, 2026 the sources stand on
# the card and the reasons in the page's one fold. Four things about the words:
#   ACTIVE_TAG and INACTIVE_MARK   the status on the company's record, as a tag. NO_STATUS_TAG stands there when the
#                                  record has none, so the gap is said and not filled in. With the tag on the card,
#                                  no reason of the fold repeats the status.
#   match_label()                  what of the typed name and place agrees (decision d42). Until Dec 24, 2026 the match level stood there.
#   LABEL_TRADES_AS                Andres's label for the pill. The name after it is the registration's, as the state
#                                  writes it. Whether the label says more than that is Q146.
#   the WHY_ sentences             further down. The terminal and a report's line keep the EVIDENCE_ lines.
ACTIVE_TAG = "Active with the state"
NO_STATUS_TAG = "Status not on record"
LABEL_TRADES_AS = "Trades as"                                  # the style sheet draws it in capitals; a screen reader reads the words
# What a card says matched (decision d42, Dec 24, 2026). "Possible match" on an active company with a store in the typed ZIP code
# stood above "Strong match" on a closed one in Dallas, because a level never counted a ZIP code or a store. A label says what agrees and gives no grade.
# They stand from the most that agrees to the least, and the tie line and the line about the order read that. The keys are places.Fit: does a name fit, and does a place fit (None when no place was typed, "apart" when the place is that of another location, "city" and "area" when a street was typed and the company has no record on it).
MATCH_LABELS = {
    (True, True): "Name and place match", (True, "city"): "Name and city match", (True, "area"): "Name and area match", (True, "apart"): "Name and place match different records", (True, False): "Only the name matches", (True, None): "Name matches",
    (False, True): "Similar name, place matches", (False, "city"): "Similar name, city matches", (False, "area"): "Similar name, area matches", (False, False): "Similar name only", (False, None): "Similar name",
}
LABEL_MATCHED_BY = "Trade name registration that matched"
MATCHED_BY_ZIP = "The registration of the trade name {trade_name} gives a mailing address in ZIP code {zip_code}."
MATCHED_BY_CITY = "The registration of the trade name {trade_name} gives a mailing address in {city}."
MATCHED_BY_COUNTY = "The registration of the trade name {trade_name} names {county} as its county."
LABEL_MATCHED_AT = "Location on record behind this match"      # on a report that a card's label led to, when a location decided the name, the place or both: the claim stands beside its record
MATCH_CAUTIONS = {
    (True, "apart"): "The name you typed is on record for this company, and a location of this company{in_town} is on record under another name. Check that this is the company you mean.",
    (True, False): "The name matches what you typed, but nothing Datum compared puts this company in the place you typed. Check that this is the company you mean.",
    (True, None): "The name matches, and you gave no house number, city or ZIP code to compare. Check that this is the company you mean.",
    (False, "city"): "The city matches, and the name is only similar to the one you typed. Check that this is the company you mean.",
    (False, "area"): "The area matches, and the name is only similar to the one you typed. Check that this is the company you mean.",
    (False, True): "The place matches, and the name is only similar to the one you typed. Check that this is the company you mean.",
    (False, False): "The name is only similar to the one you typed, and nothing Datum compared puts this company in the place you typed. Check that this is the company you mean.",
    (False, None): "The name is only similar to the one you typed, and you gave no house number, city or ZIP code to compare. Check that this is the company you mean.",
}
# What stands on a card and on a report when no record of the company matched the typed address (decision d47). It shows what was typed and what the record has, and
# leaves the judging to the reader. It never says "is different": 5844 can stand inside 5840-5850, and three reviews of a rule for when to be sure each found it wrong.
MAY_BE_DIFFERENT = {(True, False): "The street may be different.", (False, True): "The city may be different.", (True, True): "The address may be different."}
DIFFERENT_PRINCIPAL = "You typed {typed}. The state has {recorded}."
DIFFERENT_LOCATION = "You typed {typed}. Its location on record is at {recorded}."
DIFFERENT_LOCATION_ZIP = "You typed {typed}. Its location on record is in {recorded}."
ZIP_MAY_BE_DIFFERENT = "The ZIP code may be different."
A_ZIP_CODE = "ZIP code {zip_code}"
CHECK_THE_STREET = "Check the street."             # the record's street line is one that a card may not print (question Q140), so there is nothing to put beside the typed one (decision d49)
STREET_IN_REPORT = "You typed {typed}. The principal address is in the report."
STREET_BELOW = "You typed {typed}. The principal address is further down this page."      # the same line, on the report itself
CARE_OF_IN_REPORT = "You typed {typed}. The principal address in the report leaves out a \"care of\" line. The state's own record has it whole."     # decision d80: true also when what is left is no street, such as "7TH FL"
CARE_OF_BELOW = "You typed {typed}. The principal address further down this page leaves out a \"care of\" line. The state's own record has it whole."
CARE_OF_LEFT_OUT = "(a \"care of\" line is left out)"     # behind a principal address, so that nobody takes it for the whole record (decision d80)
# Why a company is on a page's list, in one or two short sentences (Andres, Dec 24, 2026, on a draft). They stand in the one fold under the list,
# and each follows from places.Fit, the comparison behind the card's label, so the two cannot disagree. The rules themselves, which are the same for
# every search, are on the page "How Datum matches companies" (site_text.MATCHING_SECTIONS).
# A name is called the one that was typed, or said to hold every typed word, only when it does so sign for sign. Otherwise it "matches", which is the label's own word
# and says that the rules decided: they read A+ as A, and JOE'S and JOES as one.
WHY_NAME = {
    "typed": "The name you typed.", "holds": "Its name holds every word you typed.", "matches": "Its name matches the one you typed.", "similar": "A similar name.",
    "trade typed": "Its trade name is the name you typed.", "trade holds": "Its trade name holds every word you typed.",
    "trade matches": "Its trade name matches the one you typed.", "trade similar": "Its trade name is similar.",
    "site typed": "The name {name}, on record for one of its locations, is the name you typed.", "site holds": "The name {name}, on record for one of its locations, holds every word you typed.",
    "site matches": "The name {name}, on record for one of its locations, matches the one you typed.", "site similar": "The name {name}, on record for one of its locations, is similar.",
}
WHY_NAME_AND_PLACE = "The name you typed, and its principal address is in {place}."          # both on the company's own record, so one sentence and one source
WHY_TRADE_NAME_AND_PLACE = {
    "trade typed": "Its trade name is the name you typed, and was registered {registered}.",
    "trade holds": "Its trade name holds every word you typed, and was registered {registered}.",
    "trade matches": "Its trade name matches the one you typed, and was registered {registered}.",
    "trade similar": "Its trade name is similar, and was registered {registered}.",
}
WHY_PLACE = "Its principal address is in {place}."
WHY_PLACE_STREET = "Its principal address is at the house number and street you typed{in_place}."
WHY_PLACE_TRADE = "Its trade name was registered {registered}."
WHY_PLACE_SITE = "It has a location on record in {place}."
WHY_PLACE_SITE_NEAR = "It has a location on record near the place you typed."           # a record with a position and neither a city nor a ZIP code of its own
WHY_PLACE_SITE_STREET = "It has a location on record at the house number and street you typed{in_place}."
WHY_PLACE_APART = "It has a location on record in {place}, under another name."
WHY_PLACE_APART_NEAR = "It has a location on record near the place you typed, under another name."
IN_PLACE = ", in {place}"
# A reason about a place prints the town on record and leaves the comparing to the reader: "Orange" also finds ORANGE PARK, which is not near Orange County.
WHY_NO_PLACE = "No principal city is on record."
WHY_CITY_IN_NAME = "Its name holds every word of the city you typed."                                       # rule S14: a reason for the company's place on the list
MAILS_TO_ZIP = "with a mailing address in ZIP code {zip_code}"
MAILS_TO_CITY = "with a mailing address in {city}"
NAMES_COUNTY = "with {county} as its county"
# A line on the card itself, shown only when the names and addresses on the card do not explain the label. A search for a chain and a ZIP code
# can find an owner two towns away, because the trade name's registration has a mailing address in that ZIP code.
CARD_PLACE_BY_TRADE = "The place matches through its trade name, which was registered {registered}."
CARD_PLACE_BY_SITE = "The place matches through another location on record."
CARD_NAME_BY_SITE = "The name matches through {name}, a location on record."
CARD_NAME_BY_TRADE = "The name matches through {name}, a registered trade name."
CARD_SIMILAR_BY_TRADE = "The similar name is {name}, a registered trade name."
CARD_SIMILAR_BY_SITE = "The similar name is {name}, a location on record."
MATCHING_RULES_LINK = "Read the matching rules"
YOU_TYPED = "You typed {fields}."
REASONS_LEAVE_OUT = 'The reasons below leave out "the", "and" and legal endings such as LLC, INC and COMPANY.'   # stands once above them, on every list, so that "every word you typed" is true under it (search.words_as_written)
MORE_SOURCES_ONE = "1 more source"
MORE_SOURCES_MANY = "{count} more sources"
LABEL_SOURCES = "Sources"
TRADE_NAME_SOURCE = "Trade name registration {registration_number}"
TIE_STRONG = "{count} companies match at the level Strong. Check which one you mean before you open a report."
TIE_BY_LABEL = {
    (True, "city"): "{count} companies on this list match the name and the city you typed. Check which one you mean before you open a report.",
    (True, "area"): "{count} companies on this list match the name and the area you typed. Check which one you mean before you open a report.",
    (False, "city"): "{count} companies on this list match the city you typed and have a similar name. Check which one you mean before you open a report.",
    (False, "area"): "{count} companies on this list match the area you typed and have a similar name. Check which one you mean before you open a report.",
    (True, True): "{count} companies on this list match the name and the place you typed. Check which one you mean before you open a report.",
    (True, False): "{count} companies on this list match the name you typed. Check which one you mean before you open a report.",
    (False, True): "{count} companies on this list match the place you typed and have a similar name. Check which one you mean before you open a report.",
    (False, False): "{count} companies on this list have a name similar to the one you typed. Check which one you mean before you open a report.",
}
TIE_ON_LIST = "{count} companies on this list match at the level {level}. Check which one you mean before you open a report."
# Shown ABOVE the shortlist when more than one company shares the top level (rule W7). Each
# says what it counts, as the tie sentences on a report do: at Strong every candidate the
# search brought back, at Likely and Possible the companies on the list. The sentence before
# it, from October, read "These look about equally likely ... A street or a city would help
# tell them apart": it stood under the whole list, so "these" took in companies that were not
# tied, and it asked for a city when one had been given and for a street the search never uses.
SHORTLIST_SEARCH_ORDER = "The list is in search order. The level beside each company says how much of the record agrees with what you typed."
PAGE_FIT_FIRST = "The active company with a matching name that comes closest to the place you typed stands first. The others are in search order."
PAGE_SEARCH_ORDER = "The list is in search order. The label beside each company says what of the name and place you typed agrees with its records."
LEVEL_WITHOUT_ZIP = "A level does not count the ZIP code."     # follows that line when a ZIP code was typed (question Q105)
# Phase D rule S12 (leg D3), word for word. A shortlist shows its companies in the order the
# search ranked them, and no longer best level first. The sentence is shown once, UNDER the
# list, and only when a company with a lower level stands above one with a higher level,
# because only then could the order be read as a mistake. It gives no reason to prefer one
# company: it says what the order is and what a level is.
POSSIBLE_CAUTION = "This is only a POSSIBLE match: the name is similar, and nothing else confirms it is the company you mean."
# At the top of a report the TERMINAL makes for a company picked at that level, unless the company gets
# POSSIBLE_CAUTION_NOT_BY_NAME below (leg F2). A page says it with MATCH_CAUTIONS since decision d42.
POSSIBLE_CAUTION_NOT_BY_NAME = "This is only a POSSIBLE match: the search did not find this company by its registered name, and nothing confirms it is the company you mean."
# Leg F2. The caution for a company that only the trade-name step brought back and whose
# registered name does not hold every typed word, so the sentence above, "the name is
# similar", would be false for it. This one says what happened and claims nothing about the
# trade name: on a shortlist the trade-name line stands among the reasons under it, with its
# own source, and on a report that line is not given at all, so the caution may not lean on it either.
# That is why it says "nothing confirms" and not "nothing else confirms": on a report "else"
# would point at a reason the page never states. At the level Possible neither the name nor
# the city confirms the company (rule S4), so "nothing" is what the level means. Question
# Q83 asks Andres whether this is the sentence he wants.


POSSIBLE_CAUTION_ZIP = "This is only a POSSIBLE match: the name is similar and the ZIP code agrees, and nothing else confirms it is the company you mean."
POSSIBLE_CAUTION_ZIP_NOT_BY_NAME = "This is only a POSSIBLE match: the search did not find this company by its registered name. The ZIP code agrees, and nothing else confirms it is the company you mean."
# Question Q105: the same two, for a company with the typed ZIP code, which the reasons beside them say. It is the principal one,
# because a report does not give the line about the trade name's registration.


POSSIBLE_CAUTION_SHORT = "This is only a POSSIBLE match: the name is similar."
POSSIBLE_CAUTION_SHORT_NOT_BY_NAME = "This is only a POSSIBLE match: the search did not find this company by its registered name."


def possible_caution(found_by_registered_name: bool, zip_agrees: bool = False, more_agrees: bool = False) -> str:
    """The caution for a company rated Possible: the usual one, or the one for a company that only a trade name brought back and whose registered name lacks a typed word. Each has a second form for a company with the typed ZIP code.

    `more_agrees` stops the caution before the words that nothing else confirms the company, which something beside it would contradict: a ZIP code on
    the trade name's registration, which the list showed and the report does not print."""
    if more_agrees:                         # asked first, because the caution for a ZIP code says that nothing beside it confirms the company
        return POSSIBLE_CAUTION_SHORT if found_by_registered_name else POSSIBLE_CAUTION_SHORT_NOT_BY_NAME
    if zip_agrees:
        return POSSIBLE_CAUTION_ZIP if found_by_registered_name else POSSIBLE_CAUTION_ZIP_NOT_BY_NAME
    return POSSIBLE_CAUTION if found_by_registered_name else POSSIBLE_CAUTION_NOT_BY_NAME



NO_ZIP_ON_LIST = ("No company on this list has the ZIP code {zip_code} in its principal address, or in the mailing address of the trade name listed with it. "
                  "A store's own address can be on neither.")
# Question Q105. Shown ABOVE the list when a ZIP code was typed and it agrees with no company there, so that nobody reads a
# list of companies elsewhere as companies near that ZIP code. It speaks of the list and of the two addresses each company on
# it was compared by, because a company can hold a second trade name that is not listed, and it never says that no such company exists.


NO_ZIP_BUT_LOCATIONS = "No address on this page has the ZIP code {zip_code} on record."
NEAREST_IS_SHOWN = "A company with locations on record is shown with the nearest one Datum could place."
# Leg N2: the same place on the page, when it shows a location. "Could place", because a few records give neither a position nor a ZIP code.
# Neither sentence is said when a card shows a location in or near the typed ZIP code (Andres, Dec 24, 2026). The location's own label says
# where it is, and the sentence only made the reader doubt it. With nothing near, it keeps a company far away from passing for a local one.


def no_zip_text(zip_code: str, agrees: bool, locations: bool = False, nearest: bool = False) -> str:
    """The sentence for a typed ZIP code that nothing on the page has or is near. Empty when something is.

    `locations` is True when the page shows a location, and `nearest` when every card's
    location is the nearest one to the typed place that could be worked out.
    """
    if not zip_code or agrees:
        return ""
    if not locations:
        return NO_ZIP_ON_LIST.format(zip_code=zip_code)
    return NO_ZIP_BUT_LOCATIONS.format(zip_code=zip_code) + (f" {NEAREST_IS_SHOWN}" if nearest else "")


MORE_NAMESAKES_ONE = "1 more company has the {what} you typed and is not on this list."
MORE_NAMESAKES_MANY = "{count} more companies have the {what} you typed and are not on this list."
# The page's form of the two sentences below, which the terminal keeps: they count the candidates rated Strong that did not fit on the list.
SHORTLIST_NOT_SHOWN_ONE = "1 more company matches at the level Strong and is not on this list."
SHORTLIST_NOT_SHOWN_MANY = "{count} more companies match at the level Strong and are not on this list."
# The sentence names the LEVEL, because that is exactly what is counted: the candidates rated
# Strong that did not fit on the list (search.shortlist). It does not restate what Strong means.
# Each of those companies is then shown with its own reasons, as the companies on the list are.
ASK_FOR_MORE = "Add the business's full name or its city"
# The terminal's question after a search that ended without a report. What is typed here is ADDED
# to the note, and the note is read again. After the name search, a fuller name or the city ranks
# the companies better. After an address search, a name sends the note to the name search, and a
# city narrows the companies, which helps only when there were too many to list: after an address
# search that found nobody, a city cannot help (round 1 of leg D4's review), and the sentence
# printed just above it advises checking the address instead. A street does not help here: once
# the note names a business, the name search runs, and the street is used only when that search finds nobody (rule S5, question Q153). Until leg D4 this asked for "a street or a city". The terminal's question for a note
# that names no business is the web page's own, ASK_FOR_A_BUSINESS_ON_A_PAGE below (rule S18), and
# the terminal's old version of it, ASK_FOR_A_BUSINESS, was removed in leg D4 because nothing used it.
POSSIBLE_ONLY = (
    "That's only a POSSIBLE match: {evidence}. Nothing else confirms it's the company you mean. "
    "Make the report anyway? (y/N): "
)
GIVING_UP = (
    "I can't identify this business from what I have, so I won't guess. "
    "Run it again when you have its name and its city, or its street address beginning with the house number."
)
# Until leg D4 it ended "its name, a street or a city". A new run is a new search, so both of the
# things the two searches use are offered, as the web page's search box offers them.
READ_AS = "I read that as: {fields}"       # the terminal shows the EXTRACTED fields, never the note itself
READ_BACK = "Read as: {words}"            # a page's own, shorter line above its results (decision d48)
EDIT_SEARCH = "Edit"
EDIT_SEARCH_ALOUD = "your search"           # these two are for a screen reader, which hears a link without what stands around it
OPEN_REPORT = "Open the report"
OPEN_REPORT_ALOUD = "for {name}"
PICK = "Pick 1-{count}, or 0 to add more details: "
PICK_AGAIN = "Please type a number from 0 to {count}."
PRESS_ENTER = " (press Enter if you don't know): "
SAVED_TO = "Saved to {path}"
DESCRIBE_THE_CLIENT = "Describe the client: "
NOTE_NOT_ON_COMMAND_LINE = (
    "What you typed after the command was not used. A shell usually keeps each command line in its history file, "
    "so that text may be stored there now. Type the note below instead."
)
# It is shown only when something WAS typed after the command, so it must not say that the note
# is kept nowhere: that text may already be in the history file, and the user should know.
EXTRACTION_ERROR_KIND = "The extraction step stopped with this kind of error: {kind}."
# The kind is the error's class name, such as APIConnectionError. A class name cannot hold the
# note. The error's own message can, and so it is never printed.
SEARCH_UNAVAILABLE = "The search is unavailable right now, so no company is shown."
SEARCH_UNFINISHED = "Datum could not finish this search, so it can't say whether a company matches. Try again in a minute, or type the business's full name."   # nothing was found, and a part of the records could not be read: that is no "No company matches"
LOCATIONS_NOT_READ = "Datum could not read the business locations on record just now, so a match can be missing here. Try again in a minute."     # above a list that was made without them
# It does not say "try again in a few minutes". A wrong API key does not pass in a few minutes.


# --- The web app (leg C4) -----------------------------------------------------------------
APP_NAME = "Datum"
SEARCH_HEADING = "Check a company"
SEARCH_LABEL = "Describe the client"
SEARCH_HINT = "A business name with its city or ZIP code works best. No name? Type the street address, house number first."
# Rule W6: the app never asks for an owner's name. Until leg D1 this line asked for "a street or
# a city", and the search used no street (question Q42). It now says what the two searches use:
# the name search reads the name and the city, and the address search reads a street that
# begins with a house number, when the note names no business. The ZIP code joined it on Dec 25, 2026: the search has read one
# since the day before (question Q105), the search box did not say so, and Andres asked to tell people "very simply" that a place helps.
SEARCH_BUTTON = "Search"
SEARCH_AGREE = ("By searching, you agree to our ", "terms", ". Check the official record before you rely on it.")
# Decision d61: beside every Search button, because a link at the bottom of a page alone may bind nobody. The middle part is the link to /terms.
SEARCH_AGAIN = "Search again"
SHORTLIST_HEADING = "Which company do you mean?"
BOX_HEADING = "Which {name} do you mean?"
BOX_SHOPS_ONE = "{name} location in {city}"
BOX_SHOPS_MANY = "{name} locations in {city}"
BOX_COMPANY = "Company registered under this name"
BOX_COMPANY_NOTE_ONE = "An active company in the state's register. The record of the location above does not say whether this company runs it."
BOX_COMPANY_NOTE_MANY = "An active company in the state's register. The records of the locations above do not say whether this company runs them."
BOX_LIST = "All companies on the list"
BRAND_IN_ZIP = "{name} in or near ZIP code {place}"          # the box of a brand that several companies run (decision d69)
BRAND_IN_CITY = "{name} in or near {place}"
BRAND_COMPANY = "Company on its record:"
BRAND_NO_COMPANY = "Its record does not settle which company runs it"
BRAND_LEADER = "The first company on the list below"
BRAND_NOTE = "Tap a location to see what the records say about its company. There can be locations that these records do not have."
BRAND_MORE_ONE = "1 more location"
BRAND_MORE_MANY = "{count} more locations"
BRAND_NOT_LISTED_ONE = "1 more is not listed here."
BRAND_NOT_LISTED_MANY = "{count} more are not listed here."
# The page of one location of that box (decision d70).
LOCATION_BACK = "Back to the list"
LOCATION_NAME = "On record as"
LOCATION_ONE = "The company on record for this location"
LOCATION_MANY = "The companies on record at this street address"
LOCATION_ADDRESS = "A company that uses this name and gave the state this street address"
LOCATION_ADDRESS_NOTE = "Datum matched no company to the location's own record. Your contract shows which company is your client."
LOCATION_CHECK = "Your contract shows which company is your client."
LOCATION_OPEN = "Its record does not settle which company runs it"
LOCATION_OPEN_NOTE = "Each company below is on record for another location by this name. A separate company can run this one, and your contract shows which company is your client."
LOCATION_SEVERAL = "More than one active company that uses this name gave the state this street address, so Datum names none of them for it."
LOCATION_WHY_RECORD = "Datum matched this location's record to this company."
LOCATION_WHY_ADDRESS = "Gave the state this street address as its principal address. Datum did not compare the suite or unit."
THIS_STREET = "this street address"     # stands for a line with a care-of mark in the sentence below (decision d80)
LOCATION_WHY_ADDRESS_ZIP = "Gave the state {street} in this town, with ZIP code {zip_code}, as its principal address. Datum did not compare the suite or unit."
LOCATION_WHY_TRADE_NAME = "Registered the trade name {name}."
LOCATION_WHY_OTHER = "Datum matched the record of another location, {street}, to this company."
LOCATION_REPORT = "Open the full report"
LOCATION_OTHER_NAME = "Another name on your contract?"
LOCATION_GONE = "This list of locations is no longer kept. Search again to see it."
# Decision d67: the box above the list for a chain whose locations in the typed city name no company.
ONE_COMPANY_HEADING = "Is this the company you mean?"
ONE_COMPANY_MORE_ONE = "No, show 1 other company"
ONE_COMPANY_MORE_MANY = "No, show {count} other companies"
# Decision d42: when one company alone fits both the typed name and the typed place, the page asks about that one, and the rest of the list waits behind one tap.
NOTE_EMPTY = "Nothing was typed. Type the business's name with its city or ZIP code, or a street address that begins with its house number."
NOTE_TOO_LONG = "That is too long to search for. Type the business's name with its city or ZIP code, or a street address that begins with its house number."
ASK_FOR_A_BUSINESS_ON_A_PAGE = "That describes a business but doesn't name one. Add its name, or its street address beginning with the house number."
# Acceptance test A2. Since leg D4 the terminal asks this very sentence too (rule S18), because it
# has the search by address now, so the page and the terminal cannot drift apart.
MAYBE_ITS_NAME_HEADING = "Is that the business's name?"
MAYBE_ITS_NAME_ONE = "If so, look at the company below: it has that name, or one very close to it. If not, add its name or its street address."
MAYBE_ITS_NAME_MANY = "If so, look for it below: these companies have that name, or one very close to it. If not, add its name or its street address."
MAYBE_ITS_NAME_MORE = "At least 1 more active company has that name, or one very close to it, and is not on this list."
# Decision d50: the same question, when active companies go by the words that were read as a description (search.companies_that_go_by).
# It asks and does not say that a listed company is the one meant: "the painter" describes somebody, and is a registered name as well.
LOOKS_LIKE_A_LICENSE_NUMBER = "That looks like a license number. Datum searches by a business's name or its street address. DBPR, the state's licensing agency, has a search by license number."
# DBPR stands for the Department of Business and Professional Regulation. The page links to that search under this sentence.
NO_COMPANY_FOUND = "No company with a name close to that was found. Check the spelling of the business's name."
NO_COMPANY_FOUND_SO_ADDRESS = "No company with a name close to that was found, so Datum looked for the street address you gave."
ADDRESS_ZIP_NOT_COMPARED = "This search doesn't compare the ZIP code you typed with a company's principal address, so check the one in each address below."
NO_ACTIVE_AT_ADDRESS_EITHER = "No active company matches the street address you gave either."
NO_ACTIVE_AT_ADDRESS_IN_CITY_EITHER = "No active company matches the street address and the city you gave either."
TOO_MANY_AT_ADDRESS_EITHER = "The street address you gave is on the records of too many companies to list them."
# Question Q153, answered by Andres on Dec 24, 2026: a name search that finds nobody goes on to the address in the note.
# The first line stands above the companies the address search lists, so that nobody reads them as companies with a name
# close to the one typed. The second follows it when a ZIP code was typed, because the page prints that ZIP code among the
# things it read, and a list from another town would look like its answer. One of the others follows NO_COMPANY_FOUND when the address lists nobody. Neither gives a
# count or says that a company is there without being active: the reader asked for a name, and an address can be a home.
# "Matches" is the address search's word, because its comparison leaves parts of a street out (ADDRESS_COMPARED).
REPORT_UNAVAILABLE = "The report is unavailable right now."
REQUEST_NOT_READ = "That could not be read as a search. Type the business's name in the box."   # a form that was not sent by the search box

# --- The search by address (Phase D, leg D1; working rules S5 to S8) ------------------------
ADDRESS_HEADING = "Companies by principal address"
ADDRESS_MATCH_HOUSE = "its principal address on record begins with the house number {house_number}"
ADDRESS_MATCH_STREET = "every word of its street name is among the words you typed once three things are left out of both"
ADDRESS_LEFT_OUT = (
    "the kind of street, such as ST or PKWY",
    "a direction (N, S, E, W, NORTH, SOUTH, EAST, WEST, NE, NW, SE or SW)",
    "an office unit word (STE, SUITE, BLDG, FL, FLOOR, RM or ROOM) with the one word after it, unless that word is a unit word too",
)
ADDRESS_EMPTY_STREET = "A street name with no word left after that matches nothing."
ADDRESS_JOINED = ("Words that stand side by side may be written as one, so RACE TRACK and RACETRACK are the same. "
                  "That never joins a number, a word that is left out, or an APT, UNIT or LOT, and a single letter at the end only to other single letters, as in P G A.")
ADDRESS_PUNCTUATION = "Punctuation counts as a space, so in STE 400-B the B is still compared, and so is a unit written as one word, such as STE200."
ADDRESS_HOME_UNITS = "An apartment, unit or lot on the record is compared, the word and its number, so both have to be typed too."
ADDRESS_COMPARED = (
    "A company matches when " + ADDRESS_MATCH_HOUSE + ", and " + ADDRESS_MATCH_STREET + ": "
    + ADDRESS_LEFT_OUT[0] + "; " + ADDRESS_LEFT_OUT[1] + "; and " + ADDRESS_LEFT_OUT[2] + ". "
    + ADDRESS_EMPTY_STREET + " " + ADDRESS_JOINED + " " + ADDRESS_PUNCTUATION + " " + ADDRESS_HOME_UNITS
)
# Since Dec 17, 2026 the sentence is put together from its clauses above, and its words are unchanged (a test pins
# them). A page folds the clauses into the groups of address_rule_groups() below, and a message, the terminal and a
# saved report still print the one sentence, so the groups and the sentence are the same words and cannot drift apart.
# Phase D rule S15 (leg D4) changed the comparison, and so this sentence: it names all twelve
# directions and the seven office unit words, because those are exactly the words
# search.street_parts() leaves out, and it says that APT, UNIT and LOT are still compared.
# THIS IS THE ONE DESCRIPTION OF THE COMPARISON. The page shows it under every address search
# that found a company, the sentences for "no match" below show it too, and so does the report of
# a company picked from an address search (IDENTIFIED_BY_ADDRESS, since the review of Nov 26, 2026). Round 3 of leg D4's
# review found that each prose restatement of the rule had missed a case, three rounds running,
# so there is now only this one, and it follows the code clause by clause:
#   "begins with the house number"     the first word of the address is the house number (street_parts)
#   "left out of both"                 the cut applies to the record and to the note (rule S15)
#   "unless that word is a unit word"  without_office_units() never takes a unit word as a number
#   "no word left ... matches nothing" street_matches() returns False for an empty street
#   "may be written as one"            joined_neighbors(), on the typed side and on the record's (decision d79)
#   "Punctuation counts as a space"    name_key() turns every run of other characters into one space
#   "the word and its number"          APT, UNIT and LOT are words like any other: both are compared
# "The one word after it, its number or letter" is the cut (search.without_office_units): the word
# after a unit word goes with it unless that word is itself a unit word, so "FL STE 300" loses FL
# alone and then STE 300, and "BLDG APT 305" keeps APT 305, which the last sentence covers. Round 1
# of leg D4's review found that the first version, "with the number or letter after it", claimed
# more: a unit number written with a hyphen is two words once punctuation is read as a space, so
# its second part stays and is compared, and a unit word glued to its number, such as STE200, is
# one word that is not a unit word, so it is compared. The sentence now names both. Round 2 found
# that a street with nothing left, such as SOUTH ST now that SOUTH is a direction, matches nothing
# (search.street_matches), and the sentence did not say so: it does now.
# Exactly the comparison of search.street_matches(). Every line below says "matches" and never
# "has this address", because the comparison is looser than that: 8586 PALM AVE matches
# "8586 palm pkwy", and so does a street made of fewer words than were typed. Round 1 of leg
# D1's review found that the first wording, "has this principal address", claimed more than was
# checked, above all for the companies that are counted and not shown. Each LISTED company is
# shown with its own address as the state has it (without a care-of line), so the reader can compare.
ADDRESS_COMPARED_CITY = "Its principal city on record also begins with the city you gave."
ADDRESS_COMPARED_NO_CITY = "You gave no city, so a match can be in any city."
ADDRESS_ACTIVE_ONE = "1 active company matches."
ADDRESS_ACTIVE_MANY = "{count} active companies match. They are in document-number order, which says nothing about which one you mean."
ADDRESS_NO_ACTIVE = "No active company matches."
ADDRESS_INACTIVE_ONE = "1 inactive company also matches and is not listed."
ADDRESS_INACTIVE_MANY = "{count} inactive companies also match and are not listed."
# Rule S6: an address search lists only the active companies and says how many inactive ones
# there are, in one sentence. Whether they should be listed is Andres's call (question Q45).
ADDRESS_ONLY_INACTIVE = "Type the business's name to look for it with the name search, which lists inactive companies too."
# Phase D rule S16 (leg D4; question Q45). When an address search finds no active company and at
# least one inactive one, the page says "No active company matches." and gives the count of
# inactive ones, and until leg D4 it stopped there. A contractor whose client is inactive got no
# next step. This sentence comes after the count and asks for the business's name, because the
# name search does not filter by status (rule S2) and marks an inactive company beside its name
# (rule S10). It does not repeat the count, and it names none of the companies: an address can
# be a home, and rule S6 lists none of the inactive companies there.
ADDRESS_NO_STATUS_ONE = "1 company with no status on record also matches and is not listed."
ADDRESS_NO_STATUS_MANY = "{count} companies with no status on record also match and are not listed."
# A company with no status on record is not called inactive (CLAUDE.md rule 3). Every company has a status today.
PRINCIPAL_ADDRESS_NOTE = "A company's principal address is the address it gave the state, which is not always where it does business."
# Rule S8, word for word: once, under the results of every address search.
ADDRESS_NOT_FOUND = (
    "No company matches. {compared} "
    "Check the house number and the spelling of the street's name, and add the apartment, unit or lot number if the address has one."
)
ADDRESS_NOT_FOUND_IN_CITY = (
    "No company matches. {compared} "
    "Check the house number, the spelling of the street's name and the city, and add the apartment, unit or lot number if the address has one."
)
# Each says what was compared, so that it does not read as "no company is at this address".
# Round 1 of leg D4's review found a record that the first version denied: a note that types
# "suite 200" leaves SUITE and 200 out (rule S15, the typed side), and a record that writes the
# same unit as "#200" keeps 200, because a number after # is still compared. That record is
# not matched, and yet its street IS made only of words that were typed. Round 2 found a second
# record the next version denied: a street with nothing left once the street type and the
# direction are gone, such as SOUTH ST, which matches nothing (search.street_matches). So each
# sentence now says "No company matches." and then states the rule a match follows, which is true
# of every record, in place of a claim about what no record has. Round 3 found four more records
# that version described wrongly (a unit number with a hyphen, a BLDG followed by APT, and a
# record whose first word is not its house number), because it was a second, shorter description
# of the rule. So {compared} is now filled with ADDRESS_COMPARED itself, the one description, and
# the sentence of its own says only "No company matches." and what to check. Whether the typed side
# should keep the unit's number is question Q62.
# Until leg D4 both advised adding "the suite or unit". A suite is no longer compared (rule
# S15), so that advice could not help. A record that holds an apartment, a unit or a lot still
# matches only when it was typed too, and so the advice is now about those three. The
# second is shown when a city was read from the note: the city is then part of the comparison,
# and a company with that house number and street in ANOTHER city is not a match. Round 2 of
# leg D1's review found that one sentence for both cases denied such a company's record.
ADDRESS_TOO_MANY = "That house number and street name are on the records of too many companies to list them. Add the business's name."
# It gives no count. The search stops reading at a limit, before the city is compared, so it
# cannot say how many companies there are, and a sentence with a number would need a source.
COMPANY_RECORDS_CITATION = "Florida Division of Corporations (Sunbiz) company records"
# What a count of companies cites. One company cites its own record, with its document number.
IDENTIFIED_BY_ADDRESS = "from {fields} · found by its principal address on record · chosen by the user from the active companies listed."
# Until the review of Nov 26, 2026 this line, the one a saved report keeps, carried its own shorter
# description of the comparison: "the same house number, and a street name made only of words that
# were typed". Rule S15 made that untrue, because a record's office unit and direction are left out
# and never have to be typed, and round 3 of leg D4's review had replaced every other restatement.
# So the line says only how the company was found and picked, and identified_by_address_text()
# follows it with ADDRESS_COMPARED itself, the one description.
IDENTIFIED_BY_LOCATION = "from {fields} · chosen by the user from the locations on record listed for that address."
ADDRESS_OTHERS_ONE = "1 other active company was listed with it."
ADDRESS_OTHERS_MANY = "{count} other active companies were listed with it."
# Rule W7 for an address: every company on the list matched equally, so the report of whichever
# one was picked says how many others were on it. No match level is given, because rule S4
# keeps the three levels for the name search.

# --- The look of the pages (leg E1) -----------------------------------------------------------
# Leg E1 gave the app its own design and changed no sentence above. These are the only pieces
# of interface text it added. None of them says anything about a company.
NAV_NEW_SEARCH = "New search"
# The link in the header of every page, back to the search box. It is not SEARCH_AGAIN, because
# that heading stands UNDER a page's results, and a second "Search again" above them would be
# the first one a reader of the page's text met.
SKIP_TO_CONTENT = "Skip to content"
# The first thing the Tab key reaches on a page. It is off the screen until then, and it lets
# someone who uses a keyboard or a screen reader jump over the header.
SEARCH_BUSY = "Searching…"
# What the Search button says from the tap until the answer arrives, which takes a second or two.
# The search form's script, static/datum.js, puts it there, and a page with no script never shows it.
SEARCH_EXAMPLE = "For example: florida power and light juno beach"
# One example under the search box, typed the way a contractor types. A visitor may type it as it
# stands, so it has to find an active company at once. The made-up "acme roofing jacksonville" of
# leg E1 found five inactive companies, none of them in Jacksonville (question Q124). This one is
# a utility that everybody in Florida knows. On Dec 24, 2026 it was the one company on the page,
# active, and its report had no flag.

RESULTS_GONE = "This list of companies is no longer kept. Search again to see it."   # a list has an address of its own for an hour at most (decision d44)
NOT_FOUND_HEADING = "Not found"
NOT_FOUND = "Nothing was found at this address."
# One sentence for every 404, whether the address is unknown, the document number has the
# wrong shape or no company has it. It never repeats what was typed into the address.


KEPT_IN_CAPITALS = frozenset({"N", "S", "E", "W", "NE", "NW", "SE", "SW", "PO", "US", "SR", "CR"})
# Words of an address that stay in capitals in title_case(): the compass points, PO as in PO BOX, and US, SR and CR as in
# US HIGHWAY 1, SR 13 and CR 210. A short list on purpose: a word that is not on it is shown as a name is.
ORDINAL_ENDINGS = frozenset({"ST", "ND", "RD", "TH"})          # 1ST, 2ND, 3RD, 4TH: lower case right after a digit


# --- The locations two public records list (leg N2) ----------------------------------------
# A location comes from a state food store permit or from a county's business property tax roll. Every sentence says "on
# record" and none says that a business is open, because neither record says so (ruling R34). None gives a distance: the
# page says which one is nearest, and a number of miles would look measured from the reader's door.
LABEL_COMPANY = "Company"
SITE_HERE = "On record at the house number and street you typed"
SITE_ON_ROAD = "On record on a street with the name you typed"
SITE_IN_ZIP = "In ZIP code {zip_code}"
SITE_NEAREST = "This company's nearest location on record to {place}"
SITE_NEAR = "In or near {place}"
SITE_ANYWHERE = "Location on record"
# Which one a card says is wording.site_label()'s to decide. "Nearest" is said only of one of several, when Datum could place every location of the company.
# It says whose nearest it is, because cards stand beside each other: "Nearest location on record to Orlando" stood over a shop in Gainesville while another company had one closer.
SITE_ZIP_FROM = {
    "mailing_address": "The ZIP code is from the mailing address of the tax account, which is this same address.",
    "company_address": "The ZIP code is from the company's principal address, which is this same address.",
}
# Ruling R35: a record of the location leaves its ZIP code out, and Datum took it from another official record. The page says which. A ZIP code
# that other businesses' records give the same address ("same_address") is not here: it helps to find the location, and is not shown, because its record is not on the page.
WHICH_ONE_ZIP = "This company has locations by the name you typed at {count} addresses in ZIP code {zip_code}. Which one do you mean?"
WHICH_ONE_ROAD = "This company has locations by the name you typed at {count} addresses on a street with the name you typed. Which one do you mean?"
WHICH_ONE_MORE = "Not in this list: {count} more."
# The count is this one company's: another company on the page can run stores by the same name. An address and not a location is counted: a store and the pharmacy inside it are two records and one place to go (decision d64).
NEARBY_ZIP = "No location of this company found with ZIP code {zip_code} on record. Some nearby:"
NEARBY_CITY = "Some locations on record in or near {city}:"
# "Some" and never "the nearest" (decision d66): distances run from the middle of the typed place, and the reader may stand at its edge. "Found", because a record that settles no company can be this company's all the same.
# The first one speaks of the ZIP code on the records, and not of where the stores are: a record without one may belong to a store that is there.
SITES_ONE = "1 Florida location found on record"
SITES_MANY = "{count} Florida locations found on record"
OTHER_SITES_ONE = "1 other Florida location found on record"
OTHER_SITES_MANY = "{count} other Florida locations found on record"
SITES_SOME = "Florida locations found on record"
OTHER_SITES_SOME = "Other Florida locations found on record"
# With no count, for the few companies that have more locations than one search reads.
SITES_NOT_LISTED = "{count} more not listed here."
SITES_NOT_LISTED_SOME = "More are on record than are listed here."
REPORT_SITES_ONE_MORE = "1 more location"
REPORT_SITES_MORE = "{count} more locations"
REPORT_SITES_SOME_MORE = "More locations"
SITES_HINT = "Add a city or a ZIP code to your search to see the locations near it."
PLACE_HINT = "To find the right one faster, add its city or ZIP code to your search."
# Above a list of two or more companies, when the search gave no place to compare. SITES_HINT asks for the same thing, so the page shows one of the two. maybe_more_text() ends with it too.
SITES_NOTE = ("A location is on record when a state food store permit or a county's business property tax roll lists it. "
              "The record does not say whether the business is open there today.")
SITE_WITHOUT_A_COMPANY = "The record does not settle which company runs this location, so Datum names none."
SITES_WITHOUT_A_COMPANY = "The records do not settle which company runs these locations, so Datum names none."
HEADING_SITES_WITHOUT_A_COMPANY = "Locations under this name with no company named"
HEADING_SITE_WITHOUT_A_COMPANY = "A location under this name with no company named"
EVERY_WORD_BUT = "every word of the business name you typed, apart from a location's number and what stands behind it, a legal ending, \"the\" and \"and\""
NO_COMPANY_FOUND_BUT_LOCATION = f"No company with a name close to that was found. This location is on record under a name that holds {EVERY_WORD_BUT}."
NO_COMPANY_FOUND_BUT_LOCATIONS = f"No company with a name close to that was found. These locations are on record under names that hold {EVERY_WORD_BUT}."
TAX_ROLL_PAGE = "https://floridarevenue.com/"
TAX_ROLL_PAGE_LINK = "the state's tax roll page"
# Outside Jacksonville a tax account has no page of its own, so its link is named for what it opens, and the citation gives the county and the account number.
HEADING_AT_ADDRESS = "Businesses on record that match this address"
HEADING_IN_UNIT = "Matches in unit {unit}"
HEADING_PRINCIPAL_HERE = "By principal address"
HEADING_SITES_HERE = "By location on record"
HEADING_OTHER_SITES_HERE = "Other matching locations on record"
UNIT_HERE = "Unit {unit}"
UNITS_HERE = "{count} units on record: {units}"
MOST_UNITS_NAMED = 8                        # on one card. Its fold has the record of every unit
ON_RECORD_HERE_AS = "Location on record"
# "Match" and never "at this address": the comparison forgives a wrong kind of street or a neighboring town, and every line prints the address on record.
SITE_NOT_ACTIVE_ONE = "1 location that matches belongs to a company that is not active with the state, so it is not listed."
SITE_NOT_ACTIVE_MANY = "{count} locations that match belong to companies that are not active with the state, so they are not listed."
SITE_NO_STATUS_ONE = "1 location that matches belongs to a company with no status on record, so it is not listed."
SITE_NO_STATUS_MANY = "{count} locations that match belong to companies with no status on record, so they are not listed."
# Rule S6, for a location: an address page names active companies only, and says how much it leaves out.
NO_ACTIVE_PRINCIPAL_HERE = "No active company has a matching principal address."
TOO_MANY_PRINCIPAL_HERE = "Too many companies have a matching principal address to list them."
TOO_MANY_PRINCIPAL_ADD_A_NAME = "Add the business's name to find one."   # only for a note that gave no name


# --- What a company is ("This company trades as Sinsations. The county tax record lists it as a bar or nightclub.") ---
# Each sentence names the record that says so, because a county can have the kind of business wrong: about 1 in 20 do not fit what the web says
# (docs/access/tax-roll.md). What the record says is then still told truly. The words for a kind are in business_kinds.csv.
ABOUT_IS = "This company is {one}, according to {source}."
ABOUT_RUNS = "This company runs {many} in Florida, according to {source}."
ABOUT_TRADES_AS = "This company trades as {trade_name}, {one}, according to {source}."
ABOUT_TRADES_AS_AND_RUNS = "This company trades as {trade_name} and runs {many} in Florida, according to {source}."
# When no name says what the business does, the county's record is the only one that does, so the sentence is about the record.
ABOUT_LISTED = "The county tax record lists this company as {one}."
ABOUT_LISTED_TRADES_AS = "This company trades as {trade_name}. The county tax record lists it as {one}."
ABOUT_BRAND = "This company trades as {trade_name}. County tax records list {brand} as {one}."
ABOUT_TAX_RECORD = "its county tax record"
ABOUT_TAX_RECORDS = "its county tax records"
ABOUT_LICENSE = "a state contractor license that names it"
ABOUT_LICENSES = "state contractor licenses that name it"         # never "its": a person holds the license, and it names the business (ruling R11)
ABOUT_DETAIL = "The record's code for the kind of business is {code}. The official list calls it \"{title}\". A code can be wrong or out of date."
ABOUT_BRAND_CITATION = "{count} business property tax accounts under the name {brand}"
ABOUT_RECORDS_CITATION = "{count} business property tax accounts of this company, one of them {citation}"
ABOUT_LICENSES_CITATION = "Florida DBPR licenses {numbers}"
FOLD_ABOUT = "The record that says so"


def about_text(one: str, many: str, trade_name: str = "", several: bool = False, brand: str = "", licenses: int = 0, name_agrees: bool = True) -> str:
    """The sentence on what a company is. `several` is True when its records are of places in more than one town, `brand` is set when the records are of other stores by its trade name,
    `licenses` is how many contractor licenses say it, when no tax record does, and `name_agrees` is False when the code alone says it."""
    trade_name = title_case(trade_name)
    if brand:
        return ABOUT_BRAND.format(trade_name=trade_name, brand=title_case(brand), one=one)
    runs = bool(many) and several           # a firm, such as a contractor, is one business wherever it works. The records are of Florida's counties alone
    if runs:
        sentence = ABOUT_TRADES_AS_AND_RUNS if trade_name else ABOUT_RUNS
    elif name_agrees:
        sentence = ABOUT_TRADES_AS if trade_name else ABOUT_IS
    else:
        sentence = ABOUT_LISTED_TRADES_AS if trade_name else ABOUT_LISTED
    source = ABOUT_TAX_RECORDS if runs else ABOUT_TAX_RECORD if not licenses else ABOUT_LICENSE if licenses == 1 else ABOUT_LICENSES
    return sentence.format(one=one, many=many, trade_name=trade_name, source=source)


def nearby_text(zip_code: str, measured_from: str) -> str:
    """The line above a card's few nearby locations (report_builder.some_nearby)."""
    return NEARBY_ZIP.format(zip_code=zip_code) if zip_code else NEARBY_CITY.format(city=title_case(measured_from))


def brand_heading(name: str, zip_code: str, measured_from: str) -> str:
    """What the box of a brand holds (decision d69): the locations by that name in or near the typed ZIP code, or the typed city."""
    return BRAND_IN_ZIP.format(name=name, place=zip_code) if zip_code else BRAND_IN_CITY.format(name=name, place=title_case(measured_from))


def site_label(here: bool, in_zip: bool, near: bool, nearest: bool, zip_code: str, measured_from: str, on_road: bool = False) -> str:
    """What a card says about the first of a company's locations. `on_road` is True when it is on the typed street, and no house number was typed. `nearest` is True when it is one of several, no other one is nearer and every one could be placed, and `measured_from` is the typed place that distances were measured from, "" when there was none."""
    place = (f"ZIP code {measured_from}" if measured_from == zip_code else title_case(measured_from)) if measured_from else ""
    if here:
        return SITE_HERE
    if on_road:
        return SITE_ON_ROAD
    if in_zip:
        return SITE_IN_ZIP.format(zip_code=zip_code)
    if place and nearest and (zip_code or not near):       # in a typed city the first is one of several, so it is not called the nearest
        return SITE_NEAREST.format(place=place)
    return SITE_NEAR.format(place=place) if place and near else SITE_ANYWHERE


def title_case(text: str) -> str:
    """An address line of the state's file, which is all capitals, in the letter case of a street sign: 2560 EMERSON STREET as 2560 Emerson Street.

    Only the case of letters changes. No character is added, dropped or moved, so the
    line still holds what the record holds, spaces and punctuation included. A word whose
    letters do not keep their count or their places when their case changes, such as one
    with the German ß, is left exactly as the record has it. Each run of
    letters gets a capital first letter and small letters after it, with four exceptions:
    a word of KEPT_IN_CAPITALS stays in capitals; an ordinal's ending right after a digit
    is small (103RD as 103rd); any other letters right after a digit stay as the record
    has them (a unit such as 400B); and one letter after an apostrophe that follows a
    letter is small (JOHN'S as John's, while a quoted unit such as 'A' stays). A letter is
    any letter, so PEÑA is Peña. Nothing is guessed beyond that: MCDONALD is shown as Mcdonald.
    """
    def one(found: re.Match) -> str:
        word, shown = found.group(0), cased(found)
        # Whatever branch chose the case: each character must be the record's own, in its other case at most, and turn back
        # into it. A word that fails is shown exactly as recorded (İ, whose small form is two characters; µ, whose capital is a Greek letter).
        same = len(shown) == len(word) and all(a == b or (a.upper() == b and b.lower() == a) or (a.lower() == b and b.upper() == a) for a, b in zip(word, shown))
        return shown if same else word

    def cased(found: re.Match) -> str:
        word, before = found.group(0), found.string[found.start() - 1] if found.start() else ""
        if before.isdigit():
            return word.lower() if word.upper() in ORDINAL_ENDINGS else word
        if before and before in "'’" and len(word) == 1 and found.string[found.start() - 2:found.start() - 1].isalpha():   # `before` is empty at the start of a line, and an empty text is "in" every text
            return word.lower()
        if word.upper() in KEPT_IN_CAPITALS:
            return word.upper()
        return word[0].upper() + word[1:].lower()

    return re.sub(r"[^\W\d_]+", one, text)                    # each run of letters of any alphabet: a word character that is no digit and no underscore


def place_title_case(text: str) -> str:
    """A card's "CITY, STATE" with the city in title case and the state as the record writes it: JACKSONVILLE, FL as Jacksonville, FL.

    The part after the last comma is the state and is not touched. A place with no comma is a city alone.
    """
    city, comma, state = text.rpartition(",")
    return title_case(city) + comma + state if comma else title_case(text)


def status_tag(status_code: str | None) -> str:
    """The tag a shortlist card shows for the status on a company's record: active, inactive, or that the record has none."""
    return ACTIVE_TAG if status_code == "A" else INACTIVE_MARK if status_code == "I" else NO_STATUS_TAG


def day_text(value: date | datetime) -> str:
    """A date the way every page writes it: 2026-11-24. A fetch time is shown as its UTC date."""
    return value.strftime("%Y-%m-%d")


def long_day_text(value: date) -> str:
    """A date the way the summary writes it: Oct 7, 2026. The month names are spelled here, so the text does not depend on the machine's language."""
    return f"{MONTHS[value.month - 1]} {value.day}, {value.year}"


def summary_status_text(status: str | None, published_on: date) -> str:
    """The summary's first sentence: the status with the state as of the day the record was published. `status` is None when the state has none."""
    day = long_day_text(published_on)
    return SUMMARY_STATUS.format(status=status, day=day) if status else SUMMARY_NO_STATUS.format(day=day)


def summary_record_text(entity_type: str | None, on_record: date | None, built_on: date, listed: bool) -> str:
    """The summary's second sentence: the entity type and the year of the date on record. A gap is said, and a date still to come is not called "since".
    `listed` says that the date is given as the day the state lists (decision d78)."""
    entity_type = entity_type or SUMMARY_NO_TYPE
    if on_record is None:
        return SUMMARY_TYPE_NO_DATE.format(entity_type=entity_type)
    if listed:
        return SUMMARY_TYPE_LISTED.format(entity_type=entity_type, day=long_day_text(on_record))
    sentence = SUMMARY_TYPE_DATE_AHEAD if on_record > built_on else SUMMARY_TYPE_SINCE
    return sentence.format(entity_type=entity_type, year=on_record.year)


def glance_registration_text(status: str | None, on_record: date | None, built_on: date, listed: bool, new_title: str | None) -> str:
    """The first row's answer. A company on record for less than a year gets the whole date, because the year alone hides how new it is.
    `new_title` is the title of the report's flag for a new company, and None when it has none. `listed` is as in summary_record_text."""
    status = status or GLANCE_NO_STATUS
    if on_record is None:
        return GLANCE_NO_DATE.format(status=status)
    if listed:
        sentence = GLANCE_LISTED_NEW if new_title else GLANCE_LISTED
        return sentence.format(status=status, new=new_title and new_title[0].lower() + new_title[1:], day=long_day_text(on_record))
    if on_record > built_on:
        return GLANCE_DATE_AHEAD.format(status=status, year=on_record.year)
    return GLANCE_SINCE.format(status=status, since=long_day_text(on_record) if new_title else on_record.year)


def glance_liens_text(open_liens: int, closed_liens: int) -> str:
    """The second row's answer: how many liens the report lists of each kind. A kind it lists none of is left out, because a matched
    lien can be held back (ruling R7), so "none open" could be false. That is why the row never says it."""
    counts = [f"{count} {kind}" for count, kind in ((open_liens, "open"), (closed_liens, "closed")) if count]
    return ", ".join(counts) or GLANCE_NO_LIEN


def licenses_text(license_types: list[str | None], count: int) -> str:
    """"2 plumbing licenses", or "3 licenses" when they are of more than one kind or of a kind without a name in DBPR's words."""
    kinds = {(kind or "").lower().removeprefix("certified ").removeprefix("registered ") for kind in license_types}
    kind = kinds.pop() if len(kinds) == 1 else ""
    if kind not in ("general contractor", "building contractor", "residential contractor"):   # a "building license" would read as a permit
        kind = kind.removesuffix(" contractor")
    return f"{count} {kind + ' ' if kind else ''}license{'' if count == 1 else 's'}"


def not_checked_text(liens_checked: bool, county_checked: bool) -> str:
    """The last row: the big things a report doesn't look at. The whole list stands further down, under HEADING_NOT_CHECKED."""
    text = ("" if liens_checked else "federal tax liens, ") + ("liens in other counties" if county_checked else "county liens") + ", court cases and payment history"
    return text[0].upper() + text[1:]


def summary_line(flag_count: int, sources_checked: int, closed_liens: int = 0) -> str:
    """The summary line (rule W2). With no flag shown it is exactly NO_FLAGS, and with a flag shown it never is.

    flag_count is the flags a report shows that are not closed federal liens, and closed_liens
    is how many of those it shows (models.Flag.is_closed_lien says which they are). The count in the sentence is flag_count
    alone, and a second sentence says how many closed liens are shown below, so every card on
    the page is named above it. When closed liens are the only flags, the line says that no
    open flag was found, so it never reads as an all-clear above a card.
    """
    if sources_checked < 1:                 # "No flags found in the sources checked" with nothing checked would be an all-clear about nothing
        raise ValueError("a summary line needs at least one source checked")
    if flag_count < 0 or closed_liens < 0:
        raise ValueError("a summary line counts flags, so neither count can be below 0")
    closed = CLOSED_LIENS_ONE if closed_liens == 1 else CLOSED_LIENS_MANY.format(count=closed_liens)
    if flag_count == 0:
        return f"{NO_OPEN_FLAGS} {closed}" if closed_liens else NO_FLAGS
    flags = "1 flag found" if flag_count == 1 else f"{flag_count} flags found"
    sources = "1 source checked" if sources_checked == 1 else f"{sources_checked} sources checked"
    return f"{flags} in {sources}. {closed}" if closed_liens else f"{flags} in {sources}."


def fetched_text(fetched_at: datetime, is_approximate: bool) -> str:
    """"fetched 2026-11-18", or "fetched about 2026-10-22" when the time is an estimate (rule W1)."""
    return (FETCHED_ABOUT if is_approximate else FETCHED).format(day=day_text(fetched_at))


def fetched_line(fetched_at: datetime, is_approximate: bool) -> str:
    """fetched_text() as a line of its own on a card: "Fetched about Oct 22, 2026"."""
    text = (FETCHED_ABOUT if is_approximate else FETCHED).format(day=long_day_text(fetched_at))
    return text[0].upper() + text[1:]


def joined(parts: tuple[str, ...]) -> str:
    """Parts as a sentence lists them: "a", "a and b", "a, b and c"."""
    return " and ".join(filter(None, (", ".join(parts[:-1]), parts[-1]))) if parts else ""


def tied_text(others: int, level: str, zip_given: bool = False, on_list: bool = False) -> str:
    """How many other companies matched equally well (rule W7). Empty when there is no tie.

    The level decides the wording, because it decides what was counted: at Strong the whole
    pool of candidates, and at Likely or Possible the companies on the shortlist. With
    `on_list` only those on the shortlist were counted at Strong too (search.listed_only).
    """
    if others <= 0:
        return ""
    if zip_given:
        return (TIED_WITH_ZIP_ONE if others == 1 else TIED_WITH_ZIP_MANY).format(count=others, on_list="" if level == "Strong" and not on_list else " on the shortlist")
    if level == "Strong" and not on_list:
        return TIED_ONE if others == 1 else TIED_MANY.format(count=others)
    return TIED_ON_LIST_ONE if others == 1 else TIED_ON_LIST_MANY.format(count=others)


def tie_text(count: int, level: str | None) -> str:
    """The line above a shortlist whose top level is shared by `count` companies (rule W7). Empty when there is no tie."""
    if count <= 1 or level is None:
        return ""
    return TIE_STRONG.format(count=count) if level == "Strong" else TIE_ON_LIST.format(count=count, level=level)


def label_tie_text(labels: list[tuple[bool, bool | str | None]]) -> str:
    """The line above a page's shortlist when the companies that agree with the most of what was typed are more than one (rule W7). Empty when there is one."""
    best = min(labels, key=list(MATCH_LABELS).index)
    count = labels.count(best)
    return TIE_BY_LABEL[best[0], best[1] if best[1] in ("city", "area") else best[1] is True].format(count=count) if count > 1 else ""


def page_order_text(labels: list[tuple[bool, bool | str | None]], moved_up: bool = False) -> str:
    """The line that says a page's shortlist is in search order (rule S12), but for the one company that decision d42 moved up. Empty when the labels already go from the most that agrees to the least."""
    if moved_up:
        return PAGE_FIT_FIRST
    places = [list(MATCH_LABELS).index(label) for label in labels]
    return "" if places == sorted(places) else PAGE_SEARCH_ORDER


def more_namesakes_text(count: int, city_given: bool) -> str:
    """A page's line for the companies with the typed name that did not fit on its list. Empty when there are none."""
    what = "name and city" if city_given else "name"
    return count_text(count, MORE_NAMESAKES_ONE.replace("{what}", what), MORE_NAMESAKES_MANY.replace("{what}", what))


def maybe_more_text(more: bool, place_given: bool) -> str:
    """For the companies under a question: says that some did not fit on the list, and asks for a place when none was typed. It gives no count, because the search reads only so many."""
    return "" if not more else MAYBE_ITS_NAME_MORE if place_given else f"{MAYBE_ITS_NAME_MORE} {PLACE_HINT}"


def search_order_text(lower_level_above_higher: bool, zip_given: bool = False) -> str:
    """The line under a shortlist that says its order is the search's (rule S12). Empty when the levels already go from best to worst."""
    if not lower_level_above_higher:
        return ""
    return f"{SHORTLIST_SEARCH_ORDER} {LEVEL_WITHOUT_ZIP}" if zip_given else SHORTLIST_SEARCH_ORDER


def not_shown_text(count: int) -> str:
    """The shortlist's line for the Strong candidates it counts and does not list. Empty when there are none."""
    if count <= 0:
        return ""
    return SHORTLIST_NOT_SHOWN_ONE if count == 1 else SHORTLIST_NOT_SHOWN_MANY.format(count=count)


def count_text(count: int, one: str, many: str) -> str:
    """One of two sentences about a count of companies: `one` for 1, `many` with the number filled in for more. Empty for none."""
    if count <= 0:
        return ""
    return one if count == 1 else many.format(count=count)


def address_rule_groups(street: str, city: str, house_number: str, typed: tuple[str, ...] = ()) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The rule of an address search as (heading, bullets) groups, the first four of a fold: every clause of
    address_compared_text(), word for word, and what was typed. GROUP_WHY, the fifth, is per company and comes from the page.
    `typed` is what a note gave whose name was searched first. The street and the city are all that an address search reads."""
    typed = typed or (FIELD_STREET.format(value=street),) + ((FIELD_CITY.format(value=city),) if city else ())
    return (
        (GROUP_YOU_TYPED, typed),
        (GROUP_MATCHES_WHEN, (ADDRESS_MATCH_HOUSE.format(house_number=house_number), ADDRESS_MATCH_STREET,
                              ADDRESS_COMPARED_CITY if city else ADDRESS_COMPARED_NO_CITY, ADDRESS_JOINED)),
        (GROUP_LEFT_OUT, ADDRESS_LEFT_OUT + (ADDRESS_EMPTY_STREET,)),
        (GROUP_STILL_COMPARED, (ADDRESS_PUNCTUATION, ADDRESS_HOME_UNITS)),   # in the order of the sentence
    )


def name_typed(business_name: str, city: str, street: str, zip_code: str = "") -> tuple[str, ...]:
    """What a name search read from the note, for the line above its list and the GROUP_YOU_TYPED group of its fold."""
    return tuple(part for part in (FIELD_BUSINESS_NAME.format(value=business_name), FIELD_CITY.format(value=city) if city else "",
                                   FIELD_ZIP_CODE.format(value=zip_code) if zip_code else "",
                                   FIELD_STREET.format(value=street) if street else "") if part)


def words_read(business_name: str, city: str, street: str, zip_code: str = "") -> str:
    """What the extraction step read from a note, as words that can be searched again. A page shows them above its list and in its search box."""
    return ", ".join(part for part in (business_name, street, city, zip_code) if part)


def units_here_text(units: list[str]) -> str:
    """The units of one business at one address: "5 units on record: A, B, C, D and F"."""
    named, rest = units[:MOST_UNITS_NAMED], len(units) - MOST_UNITS_NAMED
    parts = [*named, f"{rest} more"] if rest > 0 else named
    return UNITS_HERE.format(count=len(units), units=f"{', '.join(parts[:-1])} and {parts[-1]}")


def address_heading(locations: bool) -> str:
    """The heading of an address page, which says "principal address" only when that is all it lists."""
    return HEADING_AT_ADDRESS if locations else ADDRESS_HEADING


def address_tried_text(zip_given: bool) -> str:
    """What stands above the companies at the address, when a name search listed nobody and the address in the note was tried."""
    return f"{NO_COMPANY_FOUND_SO_ADDRESS} {ADDRESS_ZIP_NOT_COMPARED}" if zip_given else NO_COMPANY_FOUND_SO_ADDRESS


# A note that names the business that pays and another one at the job site (review of Dec 26, 2026). Until then the page showed the job site and said nothing of the other.
WHICH_BUSINESS_HEADING = "Which business should Datum check?"
WHICH_BUSINESS = "Datum read one name for who pays and one for the job site, and it checks one at a time."
LABEL_PAYER = "Who pays"
LABEL_JOB_SITE = "Job site"
CHECK_THIS_BUSINESS = "Check this business"
PAYER_SEARCHED = "This search is for who pays."
JOB_SITE_READ = "Datum read the job site as {address}."
PAYER_ADDRESS_READ = "Datum read the address of who pays as {address}."
JOB_SITE_SEARCHED = "This search is for the job site."
PAYER_NOT_READ = "Datum read no business name for who pays. If a business pays, search for its name to check it."


NAME_NOT_FOUND = "No company with a name close to \"{business_name}\" was found. This company is here by its address alone. Check that this is the company you mean."


def nobody_found_text(address_tried: bool, too_many_there: bool = False, city_given: bool = False) -> str:
    """What a page says when a name search lists nobody, and the address in the note, if one was tried, lists nobody either.

    With a city, the search left out a company at the same street address in another city, so the sentence names the city too.
    """
    if not address_tried:
        return NO_COMPANY_FOUND
    if too_many_there:
        return f"{NO_COMPANY_FOUND} {TOO_MANY_AT_ADDRESS_EITHER}"
    return f"{NO_COMPANY_FOUND} {NO_ACTIVE_AT_ADDRESS_IN_CITY_EITHER if city_given else NO_ACTIVE_AT_ADDRESS_EITHER}"


def address_compared_text(house_number: str, city_given: bool) -> str:
    """The sentence that says what an address search compared, and a second one about the city: compared, or not given."""
    return f"{ADDRESS_COMPARED.format(house_number=house_number)} {ADDRESS_COMPARED_CITY if city_given else ADDRESS_COMPARED_NO_CITY}"


def only_inactive_text(active: int, inactive: int) -> str:
    """Rule S16's sentence, for an address search with no active match and at least one inactive one. Empty in every other case."""
    return ADDRESS_ONLY_INACTIVE if inactive > 0 and active == 0 else ""


def address_not_found_text(house_number: str, city_given: bool) -> str:
    """The sentences for an address search that matched nobody: "No company matches.", the one description of the comparison, and what to check."""
    return (ADDRESS_NOT_FOUND_IN_CITY if city_given else ADDRESS_NOT_FOUND).format(compared=address_compared_text(house_number, city_given))


def naming_the_trade_name(text: str, name: str) -> str:
    """A sentence about "its trade name" with that name in it, for a card whose pill doesn't say it."""
    return re.sub("([Ii]ts trade name)", lambda found: f"{found[1]} {name}", text, count=1)


def identified_by_location_text(street: str, city: str, zip_code: str) -> str:
    """The identification line of a company opened from a location on an address page. It never says that the principal address matched, because that is not what led there."""
    return IDENTIFIED_BY_LOCATION.format(fields=", ".join(name_typed("", city, street, zip_code)[1:]))   # [1:]: no business name was typed


def identified_by_address_text(street: str, city: str, others_listed: int, house_number: str) -> str:
    """The identification line of a company picked from an address search, built from the EXTRACTED street and city only (rule W6), then the one description of the comparison."""
    fields = [FIELD_STREET.format(value=street)]
    if city:
        fields.append(FIELD_CITY.format(value=city))
    line = IDENTIFIED_BY_ADDRESS.format(fields=", ".join(fields))
    others = count_text(others_listed, ADDRESS_OTHERS_ONE, ADDRESS_OTHERS_MANY)
    return " ".join(part for part in (line, others, address_compared_text(house_number, city_given=bool(city))) if part)


def identified_text(business_name: str, city: str, street: str, level: str, evidence: tuple[str, ...], tied_others: int, zip_code: str = "", label: str = "", tied_on_list: bool = False) -> str:
    """The identification line, built from the EXTRACTED fields only. The typed note is not an input (rule W6). `label` is what the card said matched, when a page led here."""
    fields = name_typed(business_name, city, street, zip_code)
    line = IDENTIFIED_BY_SEARCH.format(fields=", ".join(fields), matched=label[:1].lower() + label[1:] if label else f"match level {level}", evidence="; ".join(evidence))
    tied = count_text(tied_others, TIED_SAME_LABEL_ONE, TIED_SAME_LABEL_MANY) if label else tied_text(tied_others, level, bool(zip_code), tied_on_list)
    return f"{line} {tied}" if tied else line
