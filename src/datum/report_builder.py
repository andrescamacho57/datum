"""report_builder.py: build the report for one company from the tables the app reads (Phase C, leg C3).

    document number ──▶ ReportBuilder.build() ──▶ Report ──▶ render_markdown()   (the terminal, and files under data/reports/)
                              │                          └─▶ the web templates  (leg C4)
                              ▼
                        ReportBackend   company_search, company_flags, source_coverage

The builder reads through an interface, ReportBackend. The app passes in
PostgresReportBackend, and the tests pass in FakeReportBackend, so the tests need no database
(CLAUDE.md rule 4).

What the builder may and may not say:
  - Every sentence comes from wording.py, or is a mart column copied as it is. For a LINKED
    record (a federal lien, a license) the builder holds no wording of its own: the citation,
    the status, the status note and the caveat are the mart's columns, written by dbt and
    reviewed with the rule that made them.
  - The two flags that come from the company's own record ("Inactive with the state" and
    "New company") follow the flags table of docs/mvp_plan_nov8.md, section 4.
  - A row that is hidden (is_shown false) or that is a possible match (it carries a
    link_reason) is dropped here, whatever the backend hands over. Postgres holds neither
    today (working rule W9), and this is the second lock on the same door.
  - Everything stated about the company is a Fact, with its source address and fetch time
    (working rule W1).
"""

import re                                   # the shape of a document number
from collections.abc import Callable        # the type of "a function that returns today's date"
from dataclasses import dataclass           # writes __init__ and friends for a class of plain fields
from datetime import date, datetime, timezone   # dates on the record, fetch times, and the UTC zone
from typing import Protocol                 # a Protocol describes an interface: "anything with these methods"

from datum import wording                   # every fixed sentence and label
from datum.models import AddressCandidate, Candidate, Fact, Flag, Identification, Report
from datum.search import COMPANY_COLUMNS, AddressMatches, Company, company_from_row, evidence, street_parts, trade_name_evidence, trade_place_evidence, trade_zip_evidence, why_matched, zip_code_agrees, zip_code_matches
from datum.search import Candidate as SearchCandidate           # the search's own candidate: a company with its scores

DOCUMENT_NUMBER = re.compile(r"[A-Z0-9]{5,12}")
# The state's document numbers are 6 or 12 letters and digits (two odd rows are 5 and 11 long).
# Anything else is not a document number, and it is refused before any query is made.


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class FlagRow:
    """One row of company_flags (or, if a backend ever hands one over, of company_possible_matches)."""

    document_number: str
    flag_type: str
    fact_date: date | None
    status: str
    status_note: str | None
    source: str
    source_record_id: str
    source_url: str
    citation: str
    fetched_at: datetime
    caveat: str
    is_shown: bool
    fetched_at_is_approximate: bool
    link_reason: str | None = None          # set only on a possible match. A flag has none


@dataclass(frozen=True)
class SourceRow:
    """One row of source_coverage: a source, whether its flags may be shown, and how fresh its data is."""

    source: str
    label: str
    is_shown: bool
    data_through: date
    data_through_note: str
    source_url: str
    fetched_at: datetime
    fetched_at_is_approximate: bool
    list_order: int


@dataclass(frozen=True)
class TradeNameRow:
    """One name a company is registered to trade under, as a report shows it (leg J1)."""

    registration_number: str
    trade_name: str
    source_url: str                         # the state's search page, where the registration number is looked up (ruling R9)
    fetched_at: datetime
    fetched_at_is_approximate: bool


@dataclass(frozen=True)
class LicenseRow:
    """One DBPR contractor license that names a company, as a card and a report show it (leg K1). No name is in it (rulings R4 and R11)."""

    license_number: str
    occupation_code: str
    license_type: str | None                # the kind in DBPR's words. None for a type code the repo holds no words of DBPR's for
    license_status: str                     # 'current, active', the one status the mart holds (question Q141)
    expiration_date: date | None
    source_url: str                         # DBPR's license search page (ruling R27: no address exists for one license)
    citation: str
    fetched_at: datetime
    fetched_at_is_approximate: bool


LICENSE_COLUMNS = (                         # the columns of company_licenses that LicenseRow holds, in the order its fields are declared
    "license_number", "occupation_code", "license_type", "license_status", "expiration_date",
    "source_url", "citation", "fetched_at", "fetched_at_is_approximate",
)
SHOWN_LICENSE_STATUS = "current, active"    # the only status a page may print (ruling R12 keeps probation and suspension off every page)


FLAG_COLUMNS = (                            # the columns of company_flags that FlagRow holds, in the order its fields are declared
    "document_number", "flag_type", "fact_date", "status", "status_note", "source", "source_record_id",
    "source_url", "citation", "fetched_at", "caveat", "is_shown", "fetched_at_is_approximate",
)
SOURCE_COLUMNS = (                          # the columns of source_coverage, in the order SourceRow's fields are declared
    "source", "label", "is_shown", "data_through", "data_through_note", "source_url",
    "fetched_at", "fetched_at_is_approximate", "list_order",
)


class CompanyNotFound(LookupError):
    """No company has this document number. The web app answers it with a plain 404 page."""


class NoSourceChecked(RuntimeError):
    """source_coverage lists no source whose flags may be shown, so there is nothing a report could truthfully say it checked."""


class NoHouseNumber(ValueError):
    """A company is said to be found by its address, and the street holds no house number. The address search compares nothing
    without one, so a report would describe a comparison that never ran. The app and the terminal never build such an
    identification: they make one only for a company the address search listed."""


class ReportBackend(Protocol):
    """Anything that can hand over a company, its flag rows and the list of sources."""

    def company(self, document_number: str) -> Company | None:
        """The company with this document number, or None."""
        ...

    def flags(self, document_number: str) -> list[FlagRow]:
        """The flag rows of this company. Order does not matter: the builder sorts them."""
        ...

    def sources(self) -> list[SourceRow]:
        """Every row of source_coverage."""
        ...

    def trade_names(self, document_number: str, on: date) -> list[TradeNameRow]:
        """The trade names a report built on this day shows (leg J1): active, not expired on that day, on a registration that names the company by number."""
        ...

    def licenses(self, document_number: str, on: date) -> list[LicenseRow]:
        """The DBPR contractor licenses a page built on this day shows for a company (leg K1): current and active in DBPR's file, and not past their expiration date. Empty when it has none."""
        ...


def looks_like_a_document_number(text: str) -> bool:
    """True when the text has the shape of a document number. It says nothing about whether such a company exists."""
    return bool(DOCUMENT_NUMBER.fullmatch(text))


def one_year_before(day: date) -> date:
    """The same day twelve months earlier. Feb 29 goes to Feb 28, because the year before has no Feb 29."""
    try:
        return day.replace(year=day.year - 1)
    except ValueError:                      # only Feb 29 raises this
        return day.replace(year=day.year - 1, day=28)


def in_utc(value: datetime) -> datetime:
    """The same moment written in UTC. A time with NO zone is returned as it is, and Fact then refuses it."""
    return value.astimezone(timezone.utc) if value.tzinfo is not None else value


CARE_OF = re.compile(r"(^|[^A-Z])(C/O|C/0|CARE OF|ATTN|ATTENTION)([^A-Z]|$)|%", re.IGNORECASE)
# The care-of marks this rule reads, and not every way a line can say it: C/O (and C/0 with a zero), CARE OF, ATTN and
# ATTENTION, each with no letter right before or after it, and a percent sign anywhere, the old clerk's mark for the same
# thing. Rarer spellings pass ("C / O", "ATT:", a mark with the name glued to it): 79 lines of the 12,337,847 on Dec 18, 2026.


REGISTRATION_NUMBER = re.compile(r"G[0-9]{11}")   # a fictitious-name registration number as the state's register writes one: G and eleven digits.
                                                  # [0-9] and not \d, which in Python also matches the digits of other scripts


def registration_page(registration_number: str) -> str | None:
    """The address of the state's own page for one fictitious-name registration, or None when the number is not in the register's shape.

    Question Q79 (answered Dec 18, 2026): a card may link there for a person to tap. The
    address is only ever built, here, from a number that is the letter G and eleven of the
    digits 0 to 9, so nothing else can reach the link. On Dec 18, 2026 that was 472,502 of
    the 472,531 registrations in the local database (477,606 of its 477,635 rows, one per
    company per registration); the other 29 keep the state's search page. No program of
    Datum's requests this address (the site's robots file disallows it).
    """
    if not REGISTRATION_NUMBER.fullmatch(registration_number or ""):
        return None
    return wording.TRADE_NAME_PAGE_ADDRESS.format(registration_number=registration_number)


def street_for_card(line: str | None) -> str:
    """The street line of a principal address as a shortlist card may show it, or "" when the card shows none.

    The state's first address line is not always a street. On Dec 18, 2026, of 12,988,435
    companies in the local database, 375,952 had a line with a care-of mark ("C/O", "%",
    "ATTN"), and 88,620 more had a line with no digit in it. What stands beside such a mark,
    or alone on a line with no digit, can be a person's name, and no rule here can tell a
    person from a firm. A card is shown
    for five companies at once, before the reader has picked one, so it shows the line only
    when it holds a digit and no care-of mark, and otherwise nothing: 12,337,847 lines pass.
    Nothing is cut out of a line and shown in part, because a line cut by a pattern could
    keep half a name. Spaces at the two ends are dropped and nothing else is changed.
    """
    street = (line or "").strip()
    if not street or not any(character.isdigit() for character in street) or CARE_OF.search(street):
        return ""
    return street


def place_for_card(company: Company) -> str:
    """The city and state of a principal address as a card and the head of a report show them, as the state has them, or "" when the record has no city."""
    if not company.principal_city:          # no city on record: no place is shown, and a state alone is not one
        return ""
    return ", ".join(part for part in (company.principal_city, company.principal_state) if part)



def candidate_for_page(candidate: SearchCandidate, level: str, city_given: bool, with_street: bool = True) -> Candidate:
    """A search result as a page or the terminal shows it: the name, the place and every reason become Facts.

    Nothing about the company is handed on as bare text, so a shortlist cannot state a
    company's status or city without the address to check it on and the date it was fetched.

    with_street is False for the companies listed UNDER a shortlist, the Strong matches that
    did not fit on it. There can be as many of those as the rest of the search pool, which
    holds up to 200 companies found by their registered name and up to 200 more found by a
    trade name (for each spelling of an "and", see search.and_spellings), and none of them can
    be picked from there. A street is on a card so that a
    reader can tell which company to pick, so only the cards that can be picked carry one:
    five streets a name search at most, and never a page of hundreds (question Q140).
    """
    company = candidate.company

    def fact(text: str) -> Fact:
        return Fact(
            text=text, source_url=company.source_url,
            citation=wording.COMPANY_CITATION.format(document_number=company.document_number),
            fetched_at=in_utc(company.fetched_at), fetched_at_is_approximate=company.fetched_at_is_approximate,
        )

    trade_name_line = trade_name_evidence(candidate)               # leg F2: None unless the search found an active trade name for this company
    trade_place_line = trade_place_evidence(candidate)             # leg F3: None unless that registration's county or mailing city is the place given
    trade_zip_line = trade_zip_evidence(candidate)                 # question Q105: None unless that registration's mailing ZIP code is the one typed

    def reason_fact(text: str) -> Fact:
        # A reason as a Fact. The line about a trade name, and the line about that registration's
        # place (leg F3), are statements of the fictitious-name register, so they carry THAT
        # record's source and fetch time. (A comment and not a
        # docstring: a test reads every text inside this function, and a docstring of a
        # nested function would count as a sentence nobody reviewed.)
        if text not in (trade_name_line, trade_place_line, trade_zip_line):        # every other reason is about the company's own record, or worked out from it
            return fact(text)
        return from_the_registration(text)

    def from_the_registration(text: str) -> Fact:                  # a line with the fictitious-name registration's own address, citation and fetch time
        trade_name = candidate.trade_name
        return Fact(
            text=text, source_url=trade_name.source_url,
            citation=wording.TRADE_NAME_CITATION.format(registration_number=trade_name.registration_number),
            fetched_at=in_utc(trade_name.fetched_at), fetched_at_is_approximate=trade_name.fetched_at_is_approximate,
        )

    def trade_source_fact() -> Fact:                               # the one source line under a card's reasons
        # Question Q79: the link opens the registration's own page when its number has the
        # register's shape, and the state's search page otherwise. The citation and the fetch
        # time are the registration's either way: only the address and the sentence about it change.
        searched = from_the_registration(wording.TRADE_NAME_SOURCE_NOTE)
        page = registration_page(candidate.trade_name.registration_number)
        if page is None:
            return searched
        return Fact(text=wording.TRADE_NAME_PAGE_NOTE, source_url=page, citation=searched.citation,
                    fetched_at=searched.fetched_at, fetched_at_is_approximate=searched.fetched_at_is_approximate)

    place = place_for_card(company)
    street = street_for_card(company.principal_address_1)
    why = tuple(from_the_registration(sentence) if of_registration else fact(sentence) for sentence, of_registration in why_matched(candidate, city_given))
    reasons = tuple(reason_fact(reason) for reason in evidence(candidate, city_given, status_marked=True, trade_name=True))
    # The reasons that say a typed part AGREES with a record, which a fold marks with a check (question Q129). A similar name is
    # not agreement, however close, so "name is similar (N/100)" gets no mark, and a trade name gets one only when it holds every
    # typed word, which is also when its registration's place may count (rule P6).
    # A ZIP code is asked for a name that fits, a typing slip included (question Q105), so its line is agreement wherever it is said.
    agreeing = {trade_name_line, trade_place_line, trade_zip_line} if candidate.trade_every_word else {trade_zip_line}
    if candidate.exact_name:
        agreeing.add(wording.EVIDENCE_EXACT_NAME)
    if candidate.zip_match:
        agreeing.add(wording.EVIDENCE_ZIP_MATCHES)
    if city_given and candidate.city_match:
        agreeing.add(wording.EVIDENCE_CITY_MATCHES)
    if city_given and candidate.city_in_name:
        agreeing.add(wording.EVIDENCE_CITY_IN_NAME)
    return Candidate(
        document_number=company.document_number, name=fact(company.entity_name),
        place=fact(place) if company.principal_city else None,   # no city on record: no place is shown, and none is made up
        street=fact(street) if street and with_street else None,   # the same for the street line: shown as the state has it, or not at all
        level=level, evidence=reasons, matched=tuple(reason for reason in reasons if reason.text in agreeing),
        found_by_registered_name=candidate.found_by_registered_name, zip_agrees=zip_code_agrees(candidate),
        trade_source=trade_source_fact() if trade_name_line else None,   # said once under the reasons, in place of a link after each trade-name line
        status=fact(wording.status_tag(company.status_code)),      # the card's tag: said for every company, a record with no status included
        trade_name=from_the_registration(candidate.trade_name.trade_name) if trade_name_line else None,   # the pill: the matched name alone, with the registration's source
        why=why,
        mark=fact(wording.INACTIVE_MARK) if company.status_code == "I" else None,   # rule S10: said beside the name, as a Fact with the company record's source,
                                                                                    # and so left out of the reasons above (status_marked)
    )


def address_text(company: Company) -> str:
    """A company's principal address on one line, as the state has it: street, city, then state and ZIP code. Empty when the state has none."""
    street_and_city = ", ".join(part for part in (company.principal_address_1, company.principal_city) if part)
    state_and_zip = " ".join(part for part in (company.principal_state, company.principal_zip) if part)
    return ", ".join(part for part in (street_and_city, state_and_zip) if part)


def license_facts(rows: list[LicenseRow], on: date) -> tuple[Fact, ...]:
    """A company's licenses as a card and a report built on this day state them: one Fact each, in the order of their numbers.

    Each Fact carries the license's own source and fetch time, which are DBPR's and not the
    company record's (CLAUDE.md rule 3). A row whose status is not the one a page may print is
    left out here as well: the mart holds no such row and Postgres refuses one, and this is
    the third lock on the same door (ruling R12).

    A license whose expiration date is before `on`, or that has no date, is left out too, as
    a trade name is. The file is a snapshot: "current, active" is what it said on the day it
    was fetched, and a page built after the license's own date must not go on saying it. The
    license may have been renewed since. The page then says nothing, which is never a
    finding, where the old words could be untrue.
    """
    return tuple(
        Fact(
            text=wording.license_text(row.license_type, row.occupation_code, row.license_number, row.license_status, row.expiration_date),
            source_url=row.source_url, citation=row.citation,
            fetched_at=in_utc(row.fetched_at), fetched_at_is_approximate=row.fetched_at_is_approximate,
        )
        for row in sorted(rows, key=lambda row: row.license_number)
        if row.license_status == SHOWN_LICENSE_STATUS and row.expiration_date is not None and row.expiration_date >= on
    )


def with_licenses(candidate: Candidate, rows: list[LicenseRow], on: date) -> Candidate:
    """The same card, with the licenses a page built on this day shows for the company. A company with none gets the card back as it was."""
    facts = license_facts(rows, on)
    return candidate.model_copy(update={"licenses": facts}) if facts else candidate


def company_fact(company: Company, text: str) -> Fact:
    """A statement about a company, or worked out from its record, as a Fact with that record's source and fetch time."""
    return Fact(
        text=text, source_url=company.source_url,
        citation=wording.COMPANY_CITATION.format(document_number=company.document_number),
        fetched_at=in_utc(company.fetched_at), fetched_at_is_approximate=company.fetched_at_is_approximate,
    )


def address_matched(company: Company, house_number: str, city_given: bool) -> tuple[Fact, ...]:
    """What an address search compared, as this company's record holds it: the house number, the street name's words
    street_matches() compared, and the principal city when a city was given. Empty when there is no house number."""
    if not house_number:
        return ()
    words = street_parts(company.principal_address_1 or "")[1]   # the record's street words once units, types and directions are left out
    parts = [wording.MATCHED_HOUSE.format(house_number=house_number), wording.MATCHED_STREET.format(words=" ".join(words))]
    if city_given and company.principal_city:
        parts.append(wording.MATCHED_CITY.format(city=company.principal_city))
    return tuple(company_fact(company, part) for part in parts)


def address_candidate_for_page(company: Company, house_number: str = "", city_given: bool = False) -> AddressCandidate:
    """A company an address search found, as a page shows it: its name and its principal address, both Facts with the company record's source."""
    return AddressCandidate(document_number=company.document_number, name=company_fact(company, company.entity_name),
                            address=company_fact(company, address_text(company)), matched=address_matched(company, house_number, city_given))


def count_fact(text: str, companies: tuple[Company, ...]) -> Fact | None:
    """A sentence that COUNTS companies without listing them, as a Fact that cites the records the count was made from. None for no companies.

    A count is a derived value, and a derived value carries its inputs' provenance (CLAUDE.md
    rule 3). The companies all come from the state's company records, so the sentence cites
    that source. Its fetch time is the OLDEST of the companies' fetch times, and it is marked
    as an estimate when any of them is one: the count is only as fresh as its oldest input.
    """
    if not companies:
        return None
    return Fact(
        text=text, source_url=companies[0].source_url, citation=wording.COMPANY_RECORDS_CITATION,
        fetched_at=min(in_utc(company.fetched_at) for company in companies),
        fetched_at_is_approximate=any(company.fetched_at_is_approximate for company in companies),
    )


def address_counts(found: AddressMatches) -> list[Fact]:
    """The sentences under an address search that COUNT the companies it does not list (working rule S6), each a Fact with its source.

    First the inactive companies, then the ones with no status on record. A count of none
    gives no sentence. The web page and the terminal both take their counts from here, so
    that one note gets the same answer in both (Phase D rule S18).
    """
    return [fact for fact in (
        count_fact(wording.count_text(len(found.inactive), wording.ADDRESS_INACTIVE_ONE, wording.ADDRESS_INACTIVE_MANY), found.inactive),
        count_fact(wording.count_text(len(found.no_status), wording.ADDRESS_NO_STATUS_ONE, wording.ADDRESS_NO_STATUS_MANY), found.no_status),
    ) if fact is not None]


class ReportBuilder:
    """Builds a Report for one document number. It reads through a ReportBackend and takes its words from wording.py."""

    def __init__(self, backend: ReportBackend, today: Callable[[], date] = date.today):
        self.backend = backend
        self.today = today                  # passed in so that a test can fix the date. "New company" depends on it

    def build(self, document_number: str, identification: Identification | None) -> Report:
        """The report for one company. `identification` says how it was picked, and it has no default on purpose.

        A caller that knows of no search passes None in so many words, and the report then
        says it was opened by its document number. A caller cannot leave the argument out by
        accident and get that sentence for a company that WAS found by a search.
        """
        if not looks_like_a_document_number(document_number):
            raise CompanyNotFound(document_number)
        company = self.backend.company(document_number)
        if company is None:
            raise CompanyNotFound(document_number)
        built_on = self.today()

        def fact(text: str) -> Fact:        # a statement about the company, carrying the company record's source and fetch time
            return Fact(
                text=text, source_url=company.source_url,
                citation=wording.COMPANY_CITATION.format(document_number=company.document_number),
                fetched_at=in_utc(company.fetched_at), fetched_at_is_approximate=company.fetched_at_is_approximate,
            )

        status_on_record = {"A": wording.STATUS_ACTIVE, "I": wording.STATUS_INACTIVE}.get(company.status_code)   # None when the state has no status
        entity_type_on_record = wording.FILING_TYPES.get(company.filing_type, company.filing_type) or None         # None when the state has no type
        status = status_on_record or wording.NOT_ON_RECORD
        entity_type = entity_type_on_record or wording.NOT_ON_RECORD
        # The summary at the top (rule S9) is built here, from the very values the rows below are built from, so the
        # two cannot say different things: one status, one entity type, one date on record, one published date.
        headline = (
            fact(wording.summary_status_text(status_on_record, company.published_on)),
            fact(wording.summary_record_text(entity_type_on_record, company.file_date, built_on)),
        )
        on_record = wording.DATE_ON_RECORD.format(day=wording.day_text(company.file_date)) if company.file_date else wording.NOT_ON_RECORD
        address = address_text(company) or wording.NOT_ON_RECORD
        rows = (
            (wording.LABEL_LEGAL_NAME, fact(company.entity_name)),
            (wording.LABEL_DOCUMENT_NUMBER, fact(company.document_number)),
            (wording.LABEL_STATUS, fact(status)),
            (wording.LABEL_ENTITY_TYPE, fact(entity_type)),
            (wording.LABEL_DATE_ON_RECORD, fact(on_record)),
            (wording.LABEL_ADDRESS, fact(address)),
        )
        company_source = fact(
            wording.COMPANY_CITATION.format(document_number=company.document_number)
            + ", " + wording.COMPANY_PUBLISHED.format(day=wording.day_text(company.published_on))
        )

        flags = self.company_record_flags(company, built_on, fact) + self.linked_flags(self.backend.flags(company.document_number))

        sources = sorted(self.backend.sources(), key=lambda row: row.list_order)
        checked = tuple(
            Fact(
                text=f"{row.label}: {wording.DATA_THROUGH.format(day=wording.day_text(row.data_through))}. {row.data_through_note}",
                source_url=row.source_url, citation=row.label,
                fetched_at=in_utc(row.fetched_at), fetched_at_is_approximate=row.fetched_at_is_approximate,
            )
            for row in sources if row.is_shown   # rule W5: a source is "checked" only when its flags may be shown
        )
        trade_names = tuple(
            Fact(
                text=row.trade_name, source_url=row.source_url,
                citation=wording.TRADE_NAME_CITATION.format(registration_number=row.registration_number),
                fetched_at=in_utc(row.fetched_at), fetched_at_is_approximate=row.fetched_at_is_approximate,
            )
            for row in sorted(self.backend.trade_names(company.document_number, built_on), key=lambda row: (row.trade_name, row.registration_number))
        )
        licenses = license_facts(self.backend.licenses(company.document_number, built_on), built_on)   # leg K1: () for a company no current, active license names
        not_checked = tuple(
            row.label + (wording.COMING_SOON if row.source in wording.COMING_SOON_SOURCES else "")   # by the row's source, so a new label keeps it
            for row in sources if not row.is_shown
        ) + wording.NOT_CHECKED_ALWAYS
        if not checked:                     # nothing may be shown from any source: refuse, and never print "No flags found" about nothing
            raise NoSourceChecked(document_number)

        identified_more = ""                # the sentence of the line that states the search's rule, which the page folds. Only an address search has one
        identified_groups, identified_matched = (), ()
        if identification is None:
            identified = fact(wording.IDENTIFIED_BY_NUMBER)
        elif identification.found_by == "address":
            house_number = street_parts(identification.street)[0]   # the house number the address search read, from the same extracted street
            if not house_number:
                raise NoHouseNumber()       # no argument: the street came from a note, and an error may be logged
            identified = fact(wording.identified_by_address_text(identification.street, identification.city, identification.tied_others, house_number))
            identified_more = wording.address_compared_text(house_number, city_given=bool(identification.city))   # the last sentence of that line
            identified_groups = wording.address_rule_groups(identification.street, identification.city, house_number)   # the same clauses, as a page's groups
            identified_matched = address_matched(company, house_number, city_given=bool(identification.city))
        else:
            identified = fact(wording.identified_text(
                identification.business_name, identification.city, identification.street,
                identification.level, identification.evidence, identification.tied_others, identification.zip_code,
            ))
        return Report(
            document_number=company.document_number, built_on=built_on, name=company.entity_name,
            headline=headline, company=rows, company_source=company_source, flags=flags,
            sources_checked=checked, sources_not_checked=not_checked, identification=identified,
            sources_checked_more=tuple(row.data_through_note.strip() for row in sources if row.is_shown), identification_more=identified_more,
            identification_groups=identified_groups, identification_matched=identified_matched, trade_names=trade_names, licenses=licenses,
            caution=wording.possible_caution(identification.found_by_registered_name, zip_code_matches(identification.zip_code, company.principal_zip), identification.registration_zip_agrees) if identification is not None and identification.level == "Possible" else "",
            # The head of the page repeats the address for a reader telling namesakes apart, laid out as a card lays it out and
            # under a card's rule: a street line with a care-of mark or no digit is not repeated, and the city and state then
            # stand alone (question Q140). The row below still shows the record whole.
            head_street=fact(street_for_card(company.principal_address_1)) if street_for_card(company.principal_address_1) else None,
            head_place=fact(place_for_card(company)) if place_for_card(company) else None,
            # The pill is taken from the report's own list of trade names, by the registration number the search matched, and never from
            # the search itself: a registration that list does not hold gets no pill (the list keeps only registrations linked to the company
            # by its document number, and the search also reads the few linked by name and ZIP code; or it expired in the hour a pick lasts), so the
            # pill never says a name whose registration and source are not on this page.
            head_trade_name=next((name for name in trade_names if identification is not None and identification.trade_registration
                                  and name.citation == wording.TRADE_NAME_CITATION.format(registration_number=identification.trade_registration)), None),
            head_status=fact(wording.status_tag(company.status_code)),
            head_level=identification.level if identification is not None else None,
        )

    @staticmethod
    def company_record_flags(company: Company, built_on: date, fact: Callable[[str], Fact]) -> tuple[Flag, ...]:
        """The two flags that need no link, by the rules of the plan's flags table (section 4)."""
        flags = []
        if company.status_code == "I":      # the rule: status_code = 'I'
            flags.append(Flag(
                kind="company_record", flag_type="inactive_with_state", title=wording.FLAG_INACTIVE_TITLE,
                fact=fact(wording.FLAG_INACTIVE_TEXT), fact_date=None, status=None, status_note=None,
                caveat=wording.FLAG_INACTIVE_CAVEAT,
            ))
        on_record = company.file_date
        if on_record is not None and one_year_before(built_on) <= on_record <= built_on:   # the rule: date on record within 12 months
            # A date in the future is not "within 12 months". It is shown in the company's own
            # record, with its "may be an effective date" note, and it raises no flag.
            flags.append(Flag(
                kind="company_record", flag_type="new_company", title=wording.FLAG_NEW_TITLE,
                fact=fact(wording.FLAG_NEW_TEXT.format(day=wording.day_text(on_record))), fact_date=on_record,
                status=None, status_note=None, caveat=wording.FLAG_NEW_CAVEAT,
            ))
        return tuple(flags)

    @staticmethod
    def linked_flags(rows: list[FlagRow]) -> tuple[Flag, ...]:
        """One Flag per shown flag row, newest first. Every word on it is a mart column."""
        shown = [row for row in rows if row.is_shown is True and row.link_reason is None]
        # is_shown must be exactly True, and a row with a link_reason is a possible match (rule W3):
        # neither a hidden record nor a possible match is shown or counted, whatever the backend returned.
        shown.sort(key=lambda row: row.source_record_id)                    # a fixed order among records of the same date
        shown.sort(key=lambda row: row.fact_date or date.min, reverse=True)   # newest first. Python's sort keeps the order above for equal dates
        return tuple(
            Flag(
                kind="linked_record", flag_type=row.flag_type, title=row.citation,
                fact=Fact(
                    text=row.citation, source_url=row.source_url, citation=row.citation,
                    fetched_at=in_utc(row.fetched_at), fetched_at_is_approximate=row.fetched_at_is_approximate,
                ),
                fact_date=row.fact_date, status=row.status, status_note=row.status_note, caveat=row.caveat,
            )
            for row in shown
        )


def render_markdown(report: Report) -> str:
    """The report as Markdown text, for the terminal and for the files under data/reports/.

    This function only lays out. Every word it writes is a field of the report, a mart
    column carried by the report, or a label from wording.py.
    """
    def cited(fact: Fact) -> str:           # "[citation](address) · fetched 2026-11-18"
        return f"[{fact.citation}]({fact.source_url}) · {fact.fetched_text}"

    lines = [
        f"# {wording.REPORT_TITLE.format(name=report.name)}", "",
        wording.BUILT_ON.format(day=wording.day_text(report.built_on)), "",
        *([f"**{report.caution}**", ""] if report.caution else []),   # a Possible match says so before anything else is read
        f"**{' '.join(fact.text for fact in report.headline)} {report.summary}**", "",   # the summary (rule S9): status, type and year, then the count of flags
        report.confirmed_only, "",          # rule W4's sentence, right after the summary line, on every report
    ]
    if report.trade_names:                  # leg J1: near the top, the names the company is registered to trade under, each with its registration
        lines += [f"**{wording.TRADE_NAMES_LABEL}:**", ""]
        lines += [f"- {fact.text} ({wording.LABEL_SOURCE}: {cited(fact)})" for fact in report.trade_names]
        lines.append("")
    if report.flags:
        lines += [f"## {wording.HEADING_FLAGS}", ""]
        for flag in report.flags:
            lines.append(f"### {flag.title}")
            lines.append("")
            if flag.kind == "company_record":
                lines.append(f"- {flag.fact.text}")
            if flag.kind == "linked_record" and flag.fact_date:
                lines.append(f"- {wording.LABEL_FLAG_DATE}: {wording.day_text(flag.fact_date)}")
            if flag.status:
                lines.append(f"- {wording.LABEL_FLAG_STATUS}: {flag.status}" + (f". {flag.status_note}" if flag.status_note else ""))
            lines.append(f"- {flag.caveat}")
            lines.append(f"- {wording.LABEL_SOURCE}: {cited(flag.fact)}")
            lines.append("")
    if report.licenses:                     # leg K1: under the flags and never between the summary and them, the licenses that name the company, each with its source, and the caveat once
        lines += [f"## {wording.HEADING_LICENSES}", "", f"**{wording.LICENSE_LABEL}:**", ""]   # a heading of their own: under "## Flags" they would read as part of the last flag
        lines += [f"- {fact.text} ({wording.LABEL_SOURCE}: {cited(fact)})" for fact in report.licenses]
        lines += ["", wording.LICENSE_NOTE, ""]
    lines += [f"## {wording.HEADING_RECORDS}", "", "| | |", "|---|---|"]   # the details: the company's record, then what was and was not checked
    lines += [f"| {label} | {fact.text.replace('|', chr(92) + '|')} |" for label, fact in report.company]   # a "|" in a name would end the table cell, so it is written as \|
    source = report.company_source          # its text is the citation AND the date the state published the file, so the text is what is shown
    lines += [f"| {wording.LABEL_COMPANY_SOURCE} | [{source.text}]({source.source_url}) · {source.fetched_text} |", ""]
    lines += [f"### {wording.HEADING_CHECKED}", ""]
    lines += [f"- {fact.text} {wording.LABEL_SOURCE}: {cited(fact)}" for fact in report.sources_checked]
    lines += ["", f"### {wording.HEADING_NOT_CHECKED}", ""]
    lines += [f"- {item}" for item in report.sources_not_checked]
    lines += ["", f"**{wording.LABEL_IDENTIFIED}:** {report.identification.text}", "", f"*{report.disclaimer}*", ""]
    return "\n".join(lines)


class PostgresReportBackend:
    """Reads five tables from Postgres. Every value a person supplies travels as a parameter, never as SQL text."""

    COMPANY_SQL = f"select {', '.join(COMPANY_COLUMNS)} from company_search where document_number = %(document_number)s"
    FLAGS_SQL = f"select {', '.join(FLAG_COLUMNS)} from company_flags where document_number = %(document_number)s and is_shown"
    SOURCES_SQL = f"select {', '.join(SOURCE_COLUMNS)} from source_coverage order by list_order"
    TRADE_NAME_COLUMNS = "registration_number, trade_name, source_url, fetched_at, fetched_at_is_approximate"
    TRADE_NAMES_SQL = (
        f"select {TRADE_NAME_COLUMNS} from company_trade_names where document_number = %(document_number)s "
        "and status = 'active' and expiration_date >= %(on)s and linked_by_document_number"
    )
    # Leg J1. Active; not expired on the day the report is built, which is the search's own rule (search.py: the state's
    # letter can still say active for a registration whose date has passed, and a page must not say a company "is
    # registered" under a name that ran out), and which a NULL date fails too; and a registration that names the company
    # by its document number. The primary key's index finds a company's rows.
    LICENSES_SQL = (
        f"select {', '.join(LICENSE_COLUMNS)} from company_licenses where document_number = %(document_number)s "
        f"and license_status = '{SHOWN_LICENSE_STATUS}' and expiration_date >= %(on)s order by license_number"
    )
    HAS_LICENSES_SQL = "select to_regclass('company_licenses') is not null"
    # Leg K1. The status test repeats what the table already promises with its CHECK. The date test is the one the trade
    # names have: a page built on the day `on` shows no license whose own date has passed, and none without a date (a
    # comparison with NULL is never true). HAS_LICENSES_SQL asks Postgres
    # whether the table is there at all: a database loaded before leg K1 has none, and a search or a report must not
    # fail for a line that is left out when there is nothing to say. to_regclass gives NULL for a name that is no table.
    # %(document_number)s is a PLACEHOLDER: the driver sends the value apart from the SQL. The
    # f-strings above only paste in the column lists, which are constants of this code.
    # "and is_shown" repeats what the table already promises with its CHECK (rule W9).

    def __init__(self, conn):
        self.conn = conn                    # an open psycopg connection
        self.has_licenses: bool | None = None   # whether this database holds the table company_licenses. None until licenses() first asks
        conn.execute("select set_config('TimeZone', %s, false)", ("UTC",))   # this session only: fetch times come back in UTC

    def company(self, document_number: str) -> Company | None:
        row = self.conn.execute(self.COMPANY_SQL, {"document_number": document_number}).fetchone()
        return company_from_row(row) if row else None

    def flags(self, document_number: str) -> list[FlagRow]:
        rows = self.conn.execute(self.FLAGS_SQL, {"document_number": document_number}).fetchall()
        return [FlagRow(*row) for row in rows]

    def sources(self) -> list[SourceRow]:
        return [SourceRow(*row) for row in self.conn.execute(self.SOURCES_SQL).fetchall()]

    def trade_names(self, document_number: str, on: date) -> list[TradeNameRow]:
        rows = self.conn.execute(self.TRADE_NAMES_SQL, {"document_number": document_number, "on": on}).fetchall()
        return [TradeNameRow(*row) for row in rows]

    def licenses(self, document_number: str, on: date) -> list[LicenseRow]:
        if self.has_licenses is None:       # asked once for each connection, and only by a page that shows licenses
            self.has_licenses = bool(self.conn.execute(self.HAS_LICENSES_SQL).fetchone()[0])
        if not self.has_licenses:           # a database loaded before leg K1: no table, so no line, and nothing is said about licenses
            return []
        rows = self.conn.execute(self.LICENSES_SQL, {"document_number": document_number, "on": on}).fetchall()
        return [LicenseRow(*row) for row in rows]


class FakeReportBackend:
    """For the tests: companies, flag rows and source rows held in memory. No database, no network.

    It hands over EVERY flag row it holds for a company, hidden rows and possible matches
    included. A real backend never has those, and that is the point: the tests give the
    builder the worst case and check that it still shows and counts only what it may.
    """

    def __init__(self, companies: list[Company], flags: list[FlagRow], sources: list[SourceRow],
                 trade_names: dict[str, list[tuple[TradeNameRow, date]]] | None = None,
                 licenses: dict[str, list[LicenseRow]] | None = None):
        self.companies = {company.document_number: company for company in companies}
        self.flag_rows = list(flags)
        self.source_rows = list(sources)
        self.trade_name_rows = dict(trade_names or {})   # leg J1: document number → (row, expiration date), each already active and linked by number
        self.license_rows = dict(licenses or {})   # leg K1: document number → rows. Like the flags, EVERY row is handed over, whatever its status or date: license_facts() decides

    def company(self, document_number: str) -> Company | None:
        return self.companies.get(document_number)

    def flags(self, document_number: str) -> list[FlagRow]:
        return [row for row in self.flag_rows if row.document_number == document_number]

    def sources(self) -> list[SourceRow]:
        return list(self.source_rows)

    def trade_names(self, document_number: str, on: date) -> list[TradeNameRow]:
        return [row for row, expires in self.trade_name_rows.get(document_number, []) if expires >= on]   # the date test of TRADE_NAMES_SQL

    def licenses(self, document_number: str, on: date) -> list[LicenseRow]:
        return list(self.license_rows.get(document_number, []))
