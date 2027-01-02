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
from collections.abc import Callable, Iterable   # the type of "a function that returns today's date", and of anything to loop over
from dataclasses import dataclass, replace  # writes __init__ and friends for a class of plain fields, and copies one with a field changed
from datetime import date, datetime, timedelta, timezone   # dates on the record, fetch times, and the UTC zone
from typing import Protocol                 # a Protocol describes an interface: "anything with these methods"

from datum import wording                   # every fixed sentence and label
from datum.descriptions import Description, brand_keys, describe, describe_brand, licensed_trades, own_records
from datum.models import About, AddressCandidate, BusinessHere, Candidate, Difference, Fact, Flag, Glance, Identification, LocationInFront, Report, SiteOnPage, SitesInReport, SitesOnCard, TradeNameFact
from datum.name_lookup import core_key
from datum.places import MOST_SITES, AtAddress, Fit, Found, Place, PlacesBackend, Sign, Site, has_typed_street, names_an_area, nearest_first, on_typed_street, place_that_fits, place_typed, principal_lines, road_on_record, same_town, split_unit, town_in_florida, unit_key, zip_on_no_record
from datum.search import COMPANY_COLUMNS, HOME_UNIT_WORDS, OFFICE_UNIT_WORDS, AddressMatches, Company, TradeName, city_matches, company_from_row, evidence, may_still_be_registered, name_key, same_city, signs_restored, street_parts, trade_name_evidence, trade_place_evidence, trade_zip_evidence, typed_words, words_as_written, zip_code_matches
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
    expiration_date: date                   # the registration's last day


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


def dated_after_its_file(company: Company) -> bool:
    """True when the date on record is later than the state's file that holds it. The company was on record before that date, so no sentence may say "since" it."""
    return company.file_date is not None and company.file_date > company.published_on


def is_new_company(company: Company, built_on: date) -> bool:
    """The rule of the plan's flags table: a date on record within 12 months, or one the filer picked ahead (decision d78).

    A date more than EFFECTIVE_DATE_DAYS after the state's file can't have been picked, so it is a slip (2120 stands for 2012 or 2020)
    and says nothing about how new the company is, not even once that day has passed."""
    return company.file_date is not None and one_year_before(built_on) <= company.file_date <= company.published_on + timedelta(days=EFFECTIVE_DATE_DAYS)


def in_utc(value: datetime) -> datetime:
    """The same moment written in UTC. A time with NO zone is returned as it is, and Fact then refuses it."""
    return value.astimezone(timezone.utc) if value.tzinfo is not None else value


CARE_OF = re.compile(r"%|\u2105|(C/O|ATTN)([^A-Z]|$)|(?<![A-Z])(C\s*[/\\]+\s*[O0]|C[.-]\s*O(?![A-Z])|CARE\s*OF(?!F)|ATTENTION|ATTN(?!EY)|ATT[EN]*(?![A-Z]))", re.IGNORECASE)
# The care-of marks this rule reads: C/O (also with a zero, a backslash, spaces, a period or a dash), CARE OF, ATTN, ATTENTION and ATT,
# mostly also with the name glued to the mark, and a percent sign anywhere, the old clerk's mark for the same thing. It is wide on purpose: a
# line hidden by mistake ("ATT WAY") can still be read on the state's record, and a name once shown can't be taken back. What passes is
# a mark spelled in some other way ("C O"), and a name on a line with no mark at all (question Q140).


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


UNIT_LINE = re.compile(r"#|(" + "|".join(OFFICE_UNIT_WORDS + HOME_UNIT_WORDS) + r")([^A-Z]|$)", re.IGNORECASE)   # how a line that is only a suite or a unit begins


def street_for_head(company: Company) -> str:
    """The street under a report's title: the address lines that street_for_card lets through, or "" when there is none.

    On about 1 in 7 records with a second line, the first is a care-of line or has no digit, and the street is the second.
    But the name of a care-of line can run on into the second ("C/O", then a person and the street), and the head's street
    also goes to the map link. So the second line has to begin with a number, or name a unit behind a first line that is shown.
    """
    first, second = street_for_card(company.principal_address_1), street_for_card(company.principal_address_2)
    if not (second[:1].isdigit() or first and UNIT_LINE.match(second)):
        second = ""
    return ", ".join(line for line in (first, second) if line)


def place_for_card(company: Company) -> str:
    """The city and state of a principal address as a card and the head of a report show them, as the state has them, or "" when the record has no city."""
    if not company.principal_city:          # no city on record: no place is shown, and a state alone is not one
        return ""
    return ", ".join(part for part in (company.principal_city, company.principal_state) if part)



def registration_fact(trade_name: TradeName | TradeNameRow, text: str, note: str = "") -> TradeNameFact:
    """A statement of a trade name's registration, with that registration as its source."""
    return TradeNameFact(
        text=text, note=note, source_url=trade_name.source_url,
        citation=wording.TRADE_NAME_CITATION.format(registration_number=trade_name.registration_number),
        fetched_at=in_utc(trade_name.fetched_at), fetched_at_is_approximate=trade_name.fetched_at_is_approximate,
    )


def trade_source_fact(trade_name: TradeName | TradeNameRow) -> TradeNameFact:
    """The source line of a trade name on a card.

    Question Q79: the link opens the registration's own page when its number has the register's shape, and the
    state's search page otherwise. What the two are, and what the date beside them means, is on the page of matching rules.
    """
    searched = registration_fact(trade_name, wording.TRADE_NAME_SOURCE.format(registration_number=trade_name.registration_number))
    page = registration_page(trade_name.registration_number)
    return searched.model_copy(update={"source_url": page}) if page else searched


def candidate_for_page(candidate: SearchCandidate, level: str, city_given: bool, with_street: bool = True, on: date | None = None) -> Candidate:
    """A search result as a page or the terminal shows it: the name, the place and every reason become Facts.

    Nothing about the company is handed on as bare text, so a shortlist cannot state a
    company's status or city without the address to check it on and the date it was fetched.

    `on` is the day the page is built, and the machine's own day when it is not given.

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
        return registration_fact(candidate.trade_name, text)

    place = place_for_card(company)
    street = street_for_card(company.principal_address_1)
    reasons = tuple(reason_fact(reason) for reason in evidence(candidate, city_given, status_marked=True, trade_name=True))
    return Candidate(
        document_number=company.document_number, name=fact(company.entity_name),
        place=fact(place) if company.principal_city else None,   # no city on record: no place is shown, and none is made up
        street=fact(street) if street and with_street else None,   # the same for the street line: shown as the state has it, or not at all
        level=level, evidence=reasons,
        trade_source=trade_source_fact(candidate.trade_name) if trade_name_line else None,
        trade_source_opens=wording.TRADE_NAME_SOURCE_LINK if trade_name_line and registration_page(candidate.trade_name.registration_number) is None else "",
        status=fact(wording.status_tag(company.status_code)),      # the card's tag: said for every company, a record with no status included
        trade_name=registration_fact(candidate.trade_name, candidate.trade_name.trade_name, wording.trade_name_note(candidate.trade_name.expiration_date, on or date.today())) if trade_name_line else None,   # the pill: the matched name alone, with the registration's source
        mark=fact(wording.INACTIVE_MARK) if company.status_code == "I" else None,   # rule S10: said beside the name, as a Fact with the company record's source,
                                                                                    # and so left out of the reasons above (status_marked)
    )


def street_lines(company: Company) -> tuple[str, ...]:
    """The principal address's street lines that a page may print (decision d80). One with a care-of mark is left out whole, because a person's name can stand beside the mark.

    The name can run on into the second line ("C/O", then a person and the street), so behind such a first line the second has to begin with a number."""
    first, second = company.principal_address_1 or "", company.principal_address_2 or ""
    if CARE_OF.search(first) and not second.strip()[:1].isdigit():
        return ()
    return tuple(line for line in (first, second) if line.strip() and not CARE_OF.search(line))


def has_care_of(company: Company) -> bool:
    """True when street_lines() leaves a line of this address out."""
    return any(CARE_OF.search(line or "") for line in (company.principal_address_1, company.principal_address_2))


def address_text(company: Company) -> str:
    """A company's principal address on one line, as the state has it: its street_lines(), city, then state and ZIP code. Empty when the state has none. It says so when a care-of line is left out."""
    street_and_city = ", ".join([*street_lines(company), *([company.principal_city] if company.principal_city else [])])
    state_and_zip = " ".join(part for part in (company.principal_state, company.principal_zip) if part)
    return ", ".join(part for part in (street_and_city, state_and_zip) if part) + (f" {wording.CARE_OF_LEFT_OUT}" if has_care_of(company) else "")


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


def about_fact(found: Description, licenses: list[LicenseRow], registrations: dict[str, TradeNameRow]) -> About:
    """A description as its sentence, with the source and fetch time of the record that says it, and of the registration when the sentence holds a trade name."""
    record, kind = found.record, found.kind
    if record is None:                      # said by its contractor licenses: one for each trade in the sentence
        trades = licensed_trades(row.occupation_code for row in licenses)
        cited = [next(row for row in licenses if licensed_trades([row.occupation_code]) == [trade]) for trade in trades]
        oldest = min(cited, key=lambda row: row.fetched_at)
        citation = wording.ABOUT_LICENSES_CITATION.format(numbers=wording.joined(tuple(row.license_number for row in cited))) if len(cited) > 1 else oldest.citation
        return About(text=wording.about_text(kind.one, kind.many, licenses=len(cited)), source_url=oldest.source_url, citation=citation,
                     fetched_at=in_utc(oldest.fetched_at), fetched_at_is_approximate=oldest.fetched_at_is_approximate, opens=wording.LICENSE_SEARCH_LINK)
    brand = record.place_name if found.brand_records else ""
    one_page = found.brand_records or record.source_url.startswith(wording.TAX_ROLL_PAGE)   # many accounts have no page together, and most have none of their own
    registration = registrations.get(core_key(found.trade_name)) if found.trade_name else None
    if brand:
        citation = wording.ABOUT_BRAND_CITATION.format(count=found.brand_records, brand=wording.title_case(brand))
    elif found.several and kind.many:       # "runs restaurants" rests on all of them
        citation = wording.ABOUT_RECORDS_CITATION.format(count=found.records, citation=record.citation)
    else:
        citation = record.citation
    return About(
        text=wording.about_text(kind.one, kind.many, found.trade_name, found.several, brand, name_agrees=found.name_agrees),
        source_url=wording.TAX_ROLL_PAGE if one_page else record.source_url, citation=citation,
        fetched_at=in_utc(record.fetched_at), fetched_at_is_approximate=record.fetched_at_is_approximate,
        detail=wording.ABOUT_DETAIL.format(code=record.industry_code, title=kind.official_title), opens=wording.TAX_ROLL_PAGE_LINK if one_page else "",
        trade_name=found.trade_name, trade_source=trade_source_fact(registration) if registration else None,
        trade_source_opens=wording.TRADE_NAME_SOURCE_LINK if registration and registration_page(registration.registration_number) is None else "",
    )


def about_company(places: PlacesBackend, company: Company, trade_names: list[TradeNameRow], licenses: list[LicenseRow], on: date, matched_trade_name: str = "") -> dict[str, About | str]:
    """What a card or a report says about what the company is, as the field to set. Nothing when no record says it clearly.

    Nothing for a company that is not active, because a tax account says what stood at an address on the first of
    January. Nothing either from a database that was loaded before the stores table held the kinds of business.
    A registration whose last day has passed is not used: the sentence says "trades as", and has no room for the note of decision d51.
    """
    if company.status_code != "A" or not places.tells_kinds():
        return {}
    registrations = {core_key(row.trade_name): row for row in trade_names if row.expiration_date >= on}
    names = [row.trade_name for row in registrations.values()]
    street = company.principal_address_1 or ""
    records = own_records(places.tax_records(company.document_number, street.split(" ")[0], (company.principal_zip or "")[:5]), company.entity_name, street, names)
    held = [row for row in sorted(licenses, key=lambda row: row.license_number) if license_facts([row], on)]          # current and active on this day, as the license line has it

    def sentence(matched: str) -> Description | None:
        in_order = list(dict.fromkeys(filter(None, (matched, *names))))
        found = describe(company.entity_name, in_order, records, matched, [row.occupation_code for row in held])
        if not found and not records:
            by_brand = [brand for name in ([matched] if matched else in_order[:MOST_BRANDS]) if (brand := describe_brand(company.entity_name, name, places.tax_records_named(brand_keys(name))))]
            found = by_brand[0] if by_brand and len({brand.kind.one for brand in by_brand}) == 1 else None
        return found

    matched = registrations.get(core_key(matched_trade_name)) if matched_trade_name else None
    found = sentence(matched.trade_name if matched else "")
    if not found:
        return {}
    about = about_fact(found, held, registrations)
    if store_number(found.trade_name):      # the same without a store's number, for a page that shows another store (about_beside)
        plain = None if found.brand_records else sentence("")     # what a brand's stores are says nothing about the company without the name it shares with them
        if plain and store_number(plain.trade_name):
            plain = replace(plain, trade_name="")
        about = about.model_copy(update={"without_a_store": plain and about_fact(plain, held, registrations)})
    return {"about": about}


def about_beside(about: About | None, pill: Fact | None, in_front: Iterable[Fact], others: Iterable[Fact] = ()) -> About | None:
    """The sentence on what a company is, on a page that is otherwise finished: it names no other store than the page does (decisions d56 and d66).

    `pill` is the trade name on the page, `in_front` the names of the locations it begins with, and `others` those of
    the rest it lists. "This company trades as Publix #1017" above store #1397 reads as that store's name. So a trade
    name with a store's number gives way when a location in front has another number, or when the number is that of a
    location further down. It stays when the pill says that name too.
    """
    if not about or not (number := store_number(about.trade_name)) or pill and bare(pill.text) == bare(about.trade_name):
        return about
    is_a_stores, front, rest = Sign.read(about.trade_name).is_store_number, [place.text for place in in_front], [place.text for place in others]

    def has_another(place: str) -> bool:    # FOREVER 21 #455 is no other store than FOREVER 21, whose number belongs to the name
        return store_number(place) not in ("", number) and (is_a_stores or number not in name_key(place).split())

    further_down = bool(front) and number in map(store_number, rest) and number not in map(store_number, front)
    return about.without_a_store if any(map(has_another, front or rest)) or further_down else about


EFFECTIVE_DATE_DAYS = 90                    # how far ahead Florida lets a filer pick the date: https://dos.fl.gov/sunbiz/start-business/efile/fl-llc/instructions/
MOST_BRANDS = 5                             # how many of a company's trade names are looked up as brands. One company can have dozens
MOST_OPEN = 3                               # how many of a company's locations stand open in its report. The others wait in a fold, because a report is read on a phone
MOST_IN_FOLD = 25                           # how many of a company's other locations a card lists. A chain can have over a thousand
ZIP_REACH = 10                              # miles. 99 in 100 permits stand within 8.2 of the middle of their ZIP code, so a location that is only placed by its ZIP code can be this far from where it was put


def place_fact(place: Place, text: str) -> Fact:
    """A statement of a location's record, with that record's source and fetch time."""
    return Fact(text=text, source_url=place.source_url, citation=place.citation,
                fetched_at=in_utc(place.fetched_at), fetched_at_is_approximate=place.fetched_at_is_approximate)


def shown_zip(site: Site, typed_zip: str = "") -> Place | None:
    """The record whose ZIP code a page shows for a location: one that has the typed ZIP code if there is one, then one that has a ZIP code of its own, then one whose ZIP code is from a record the page can name."""
    own = [record for record in site.records if record.zip5 and record.zip_from == "record"]
    named = own or [record for record in site.records if record.zip5 and record.zip_from in wording.SITE_ZIP_FROM]
    return next((record for record in named if record.zip5 == typed_zip), named[0] if named else None)


def has_zip(site: Site, zip_code: str) -> bool:
    """True when any record puts the location in this ZIP code, also one that the page does not print (wording.SITE_ZIP_FROM). A page may not say then that nothing on it is there."""
    return bool(zip_code) and any(record.zip5 == zip_code for record in site.records)


def site_for_page(site: Site, company: Company | None = None, typed_zip: str = "") -> SiteOnPage:
    """A location as a page shows it. The name and the street are the first record's, and a field that record leaves out comes from the next one, with its own source.

    `company` is the company that runs it, when the page has to name it. A card leaves it out, because the card is the company's.
    """
    first = site.records[0]

    def holding(field: str) -> Place:                              # the first record that has this field, so that the Fact cites the record it came from
        return next((record for record in site.records if getattr(record, field)), first)

    unit, zip_record = holding("unit"), shown_zip(site, typed_zip)
    city = zip_record if zip_record and zip_record.city else holding("city")   # from one record with the ZIP code where it can be
    zip_code = zip_record.zip5 if zip_record else ""
    street = f"{first.street} UNIT {unit.unit}" if unit.unit else first.street
    place = f"{city.city}, FL {zip_code}".strip() if city.city else f"FLORIDA {zip_code}" if zip_code else ""
    return SiteOnPage(
        name=place_fact(first, first.place_name), street=place_fact(unit if unit.unit else first, street),
        place=place_fact(city if city.city else zip_record, place) if place else None, zip_note=wording.SITE_ZIP_FROM.get(zip_record.zip_from, "") if zip_record else "",
        records=tuple(place_fact(record, wording.TAX_ROLL_PAGE_LINK if record.source_url.startswith(wording.TAX_ROLL_PAGE) else record.citation) for record in site.records),
        company=company_fact(company, company.entity_name) if company else None, document_number=company.document_number if company else "",
        status=company_fact(company, wording.status_tag(company.status_code)) if company else None,
    )


def is_nearest(site: Site, others: tuple[Site, ...], zip_code: str = "", measured_from: str = "") -> bool:
    """True when no other location that could be placed can be as near to the typed place. One that is only placed by its ZIP code can be ZIP_REACH miles from there, one placed by a neighbor's ZIP code twice as far (ruling R36), and two equally near leave no nearest.

    Distances are from the MIDDLE of the typed ZIP code or city. So a location outside it is not the nearest while another one is in it, however far that one is from the middle.
    """
    def inside(one: Site) -> bool:
        return has_zip(one, zip_code) or (any(city_matches(measured_from, record.city) for record in one.records) if zip_code else one.near)

    if any(map(inside, others)) and not inside(site):
        return False

    def doubt(one: Site) -> int:
        return 0 if one.has_position else ZIP_REACH if any(record.zip5 for record in one.records) else 2 * ZIP_REACH

    return site.miles is not None and all(site.miles + doubt(site) < other.miles - doubt(other) for other in others if other.miles is not None)


def businesses_here(sites: tuple[Site, ...], shown: dict[Site, SiteOnPage]) -> list[BusinessHere]:
    """The locations at an address as cards, in the order they came. Units of one street line with one company and one name share a card, because they read as one business listed again and again.

    Another name stays apart, even with the same company: a liquor store and a smoke shop in one plaza are two places to a visitor. So does a location with no company or no unit on record, and one whose records do not agree on one street line, town and ZIP code, or name no ZIP code of their own: an address that is not known for sure is not the same address as another.
    """
    def written(site: Site) -> str:                                 # SMITH, INC. is SMITH INC. But A+ TUTORING is not A TUTORING, and CLUB 3.5 is not CLUB 35
        return " ".join(re.sub(r"['\u2019]|[.,](?!\d)", "", site.records[0].place_name.upper()).split())

    alike: dict[tuple, list[Site]] = {}
    for site in sites:
        said_of_it = [{getattr(record, field) for record in site.records if getattr(record, field)} for field in ("street", "city", "zip5")]      # every record counts, and not only the one the card prints
        whole = site.document_number and site.first("unit") and all(len(values) == 1 for values in said_of_it) and any(record.zip5 and record.zip_from == "record" for record in site.records)
        alike.setdefault((site.document_number, written(site), *(min(values) for values in said_of_it)) if whole else (site,), []).append(site)
    made = []
    for first, *others in alike.values():
        # One unit can have two accounts, which are two sites. So the units are counted, and not the sites.
        named: dict[str, str] = {}
        for site in (first, *others):
            named.setdefault(unit_key(site.first("unit")), site.first("unit"))
        units, several = list(named.values()), len(named) > 1

        def said(unit: str | None) -> str:                         # a permit that names no unit must not seem to name one
            return wording.UNIT_HERE.format(unit=unit) if several and unit else ""

        made.append(BusinessHere(
            site=shown[first], street=place_fact(first.records[0], first.records[0].street) if several else shown[first].street,
            units=wording.units_here_text(units) if several else "", locations=1 + len(others),
            records=tuple(fact for site in (first, *others) for fact in shown[site].records),
            record_units=tuple(said(record.unit) for site in (first, *others) for record in site.records)))
    return made


def left_out_counts(at: AtAddress, companies: dict[str, Company]) -> list[Fact]:
    """The sentences that COUNT the locations at an address whose company is not active, or has no status on record (rule S6). Each cites the company records that say so, as address_counts() does."""
    def count(sites: list[Site], one: str, many: str) -> Fact | None:
        text = wording.count_text(len(sites), one, many)
        named = tuple({site.document_number: companies[site.document_number] for site in sites if site.document_number in companies}.values())
        return count_fact(text, named) or (place_fact(sites[0].records[0], text) if sites else None)   # with no company record to cite, the location's own

    inactive = [site for site in at.left_out if site.document_number in companies and companies[site.document_number].status_code == "I"]
    no_status = [site for site in at.left_out if site not in inactive]
    return [fact for fact in (count(inactive, wording.SITE_NOT_ACTIVE_ONE, wording.SITE_NOT_ACTIVE_MANY), count(no_status, wording.SITE_NO_STATUS_ONE, wording.SITE_NO_STATUS_MANY)) if fact]


def bare(name: str) -> str:
    """A name without its punctuation and in one case. A store's number and a legal ending stay, because a page that leaves a name out may not lose them."""
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", name.upper().replace("'", "")).split())


def store_number(name: str) -> str:
    """The number of a store in its name, without leading zeros: 54 in PUBLIX # 0054. "" when the name has none."""
    return Sign.read(name).number.lstrip("0")


def names_another_store(trade_name: str, typed: str, site: Site | None, explained: bool) -> bool:
    """True when a registered trade name carries the number of another store than the one a card shows.

    A chain registers the name of each store, and the search finds one of them by its words
    alone: PUBLIX #1017 for a "publix" at the address of #1397. `site` is the location the
    card begins with, or None. A number that was typed stays, and so does the location's own.
    A number may only be a part of a name (STUDIO 54), so without a # or a word such as STORE
    it counts as a store's only beside a location that has another one. `explained` is True
    when the card says without the trade name why the company is there.
    """
    name, number = Sign.read(trade_name), store_number(trade_name)
    if not number or number in (word.lstrip("0") for word in name_key(typed).split()):
        return False
    if site and any(number in (word.lstrip("0") for word in name_key(record.place_name).split()) for record in site.records):
        return False
    return bool(site) and any(store_number(record.place_name) for record in site.records) or name.is_store_number and explained


MOST_CHOICES = 8                            # how many locations a card asks about by itself. More is no question any more, and a chain has a dozen on one highway


def equally_good(sites: tuple[Site, ...], sign: Sign, city: str, zip_code: str, street: str) -> list[Site]:
    """The locations by the typed name that fit the typed place equally well, one for each address, or [] when no question is asked (decision d64).

    The question names the one thing that was compared, and every location that has it is
    counted: the typed ZIP code, or a road that was typed with no ZIP code and no city. Any
    other place says more than that, or less, and the card then puts one location in front.
    """
    if sites[0].here or bool(zip_code) == bool(street.strip()) or street.strip() and city.strip():
        return []
    sign = sign.for_order()

    def fits(site: Site) -> bool:
        record = shown_zip(site, zip_code)                 # by a ZIP code that the page prints, because the card says so
        return min(map(sign.fit, site.records)) == 0 and (bool(record) and record.zip5 == zip_code if zip_code else site.on_road)

    addresses = by_address(filter(fits, sites))
    return addresses if len(addresses) > 1 else []


MOST_NEARBY = 3                             # how many locations a card lists when the typed place alone can't say which one is meant. The rest wait in the fold


def some_nearby(sites: tuple[Site, ...], sign: Sign, city: str, zip_code: str, street: str = "", measured_from: str = "", principal_in_zip: bool = False) -> list[Site]:
    """The first few locations by the typed name near a place that can't tell them apart, one for each address, or [] when the card puts one in front (decision d66).

    The place is a ZIP code that no location of the company is in, or a city. The order is
    nearest_first()'s and the card doesn't speak of it: distances run from the middle of the
    typed place, and the reader may stand at its edge. A location near the ZIP code whose
    records have none may be in it, and then it fits best, so the card stays as it was.
    """
    if street.strip() or not measured_from or zip_code and (
            measured_from != zip_code or principal_in_zip or any(has_zip(site, zip_code) or site.near and not site.first("zip5") for site in sites)):
        return []
    sign = sign.for_order()
    addresses = by_address(site for site in sites if site.near and min(map(sign.fit, site.records)) == 0)
    return addresses[:MOST_NEARBY] if len(addresses) > 1 else []


def by_address(sites: Iterable[Site]) -> list[Site]:
    """The first location at each address, in the order they come in."""
    addresses: list[Site] = []
    for site in sites:
        if not any(one_address(site.records[0], other.records[0]) for other in addresses):
            addresses.append(site)
    return addresses


def one_address(one: Place, other: Place) -> bool:
    """True for one house number on one road in one town, however its records spell it: 100 RACETRACK RD and 100 RACE TRACK RD. The units of one plaza are one place to go."""
    first, second = road_on_record(one.street), road_on_record(other.street)
    if not first.number or not second.number:
        return one.street == other.street and same_town(one, other)
    return first.number == second.number and first.whole.agrees(second.whole) and same_town(one, other)


def with_locations(candidate: Candidate, sites: tuple[Site, ...], business_name: str, zip_code: str = "", place_given: bool = False, measured_from: str = "", all_read: bool = True,
                   principal_in_zip: bool = False, compared: bool = False, city: str = "", street: str = "") -> Candidate:
    """The same card with the company's locations on record, in the order they come in (places.nearest_first). A company with none gets the card back as it was.

    With a place typed, the first location stands beside the principal address and the others in a fold.
    With none typed, no location is nearer than another, so all of them stand in the fold, unless there is only one.
    `principal_in_zip` is True when the principal address itself is in the typed ZIP code. A location that is only near it then stands second.
    `compared` is True when a city, a ZIP code or a street with its house number was typed (places.place_compared). It moves no location: with it, no store's number stands over the principal address.
    `all_read` is False when the company has more locations than were read: then nothing is counted and none is called the nearest.
    When several locations fit the typed ZIP code or road equally well, the card asks which one is meant (equally_good). When none is in the ZIP code, or a city was typed, it lists a few nearby ones (some_nearby).
    A trade name that names another store than the first location leaves the card, with its source (names_another_store).
    """
    sign, own_name = Sign.read(business_name), Sign.read(candidate.name.text).words
    fits_own_name = bool(sign.words) and set(sign.words) <= set(own_name)

    def right_store(card: Candidate, site: Site | None = None, explained: bool = fits_own_name) -> Candidate:
        if card.trade_name and names_another_store(card.trade_name.text, business_name, site, explained):
            return card.model_copy(update={"trade_name": None, "trade_source": None, "trade_source_opens": ""})
        return card

    if not sites:
        return right_store(candidate)
    choices = equally_good(sites, sign, city, zip_code, street) if all_read else []
    nearby = some_nearby(sites, sign, city, zip_code, street, measured_from, principal_in_zip) if all_read and not choices else []
    choices = choices or nearby
    in_front = place_given or sites[0].here or sites[0].on_road or len(sites) == 1
    first, others = (sites[0], sites[1:]) if in_front else (None, sites)
    if choices:
        first, others = choices[0], tuple(site for site in sites if site not in choices[:MOST_CHOICES])

    def by_typed_name(site: Site) -> Place | None:
        """The record whose name holds every typed word (wording.EVERY_WORD_BUT). The company's own legal name, read as the mart reads a location's name, is left out: on a tax account it is only the same name once more, and confirms nothing."""
        return next((record for record in site.records if sign.fit(record) < 2 and tuple(typed_words(record.name_key)) != own_name), None)

    on_sign = by_typed_name(first) if first and candidate.status and candidate.status.text == wording.ACTIVE_TAG else None
    nearest = bool(first and all_read and is_nearest(first, others, zip_code, measured_from))
    listed = [site for site in (first, *others[:MOST_IN_FOLD]) if site]
    in_zip = any(has_zip(site, zip_code) for site in listed)
    prints_zip = bool(first and zip_code and (record := shown_zip(first, zip_code)) and record.zip5 == zip_code)

    trades_as = place_fact(on_sign, on_sign.place_name) if on_sign else None
    on_page = site_for_page(first, typed_zip=zip_code) if first else None
    leads = bool(first and (first.here or first.on_road or prints_zip or first.near and not principal_in_zip))
    candidate = right_store(candidate, first if leads else None, fits_own_name or bool(leads and trades_as))
    if compared and not leads and on_sign and store_number(on_sign.place_name):
        trades_as = None                    # the pill would give that store's number to the principal address under it. The location says its name itself
    if choices:                             # no name or number of one store may stand above a list of several. A number that was typed is a part of the name: FOREVER 21
        typed_too = {word.lstrip("0") for word in name_key(business_name).split()} | {""}
        if trades_as and (store_number(trades_as.text) not in typed_too or any(bare(site.records[0].place_name) != bare(trades_as.text) for site in choices)):
            trades_as = None
        registered = candidate.trade_name.text if candidate.trade_name else ""
        of_one_store = Sign.read(registered).is_store_number and any(store_number(site.records[0].place_name) != store_number(registered) for site in choices)   # 5 FELLOWS #5 above #8 and #9
        if store_number(registered) not in typed_too or of_one_store:
            candidate = candidate.model_copy(update={"trade_name": None, "trade_source": None, "trade_source_opens": ""})
    said_above = {bare(shown.text) for shown in (candidate.name, candidate.trade_name or trades_as) if shown}
    if on_page and leads:                   # a location that does not lead stands under the principal address, and a name above that one would be read as the name there
        # A registered trade name stands in the pill before a location's name. "Trades as CINEMARK PALACE 20" is no name of the theater under it, so that one keeps its own.
        above = candidate.trade_name or trades_as or candidate.name
        on_page = on_page.model_copy(update={"name_above": bare(above.text) == bare(on_page.name.text)})
    one, many, some = (wording.OTHER_SITES_ONE, wording.OTHER_SITES_MANY, wording.OTHER_SITES_SOME) if in_front else (wording.SITES_ONE, wording.SITES_MANY, wording.SITES_SOME)
    not_listed = len(others) - MOST_IN_FOLD
    on_card = SitesOnCard(
        label=wording.site_label(first.here, prints_zip, first.near, nearest and len(sites) > 1 and not nearby and all(site.miles is not None for site in sites), zip_code, measured_from, first.on_road) if first else "",   # the report of each listed location has this label, so it may not say "nearest"
        first=on_page, leads=leads,
        others=tuple(site_for_page(site, typed_zip=zip_code) for site in others[:MOST_IN_FOLD]),
        others_line=wording.count_text(len(others), one, many) if all_read else some,
        not_listed="" if not_listed <= 0 else wording.SITES_NOT_LISTED.format(count=not_listed) if all_read else wording.SITES_NOT_LISTED_SOME,
        nearest=nearest, in_zip=in_zip, trades_as=trades_as,
        choices=tuple(shown.model_copy(update={"name_above": bare(shown.name.text) in said_above}) for shown in (site_for_page(site, typed_zip=zip_code) for site in choices[:MOST_CHOICES])),
        choices_line="" if not choices else wording.nearby_text(zip_code, measured_from) if nearby else wording.WHICH_ONE_ROAD.format(count=len(choices)) if choices[0].on_road else wording.WHICH_ONE_ZIP.format(count=len(choices), zip_code=zip_code),
        choices_more=wording.WHICH_ONE_MORE.format(count=len(choices) - MOST_CHOICES) if len(choices) > MOST_CHOICES else "",
    )
    return candidate.model_copy(update={"sites": on_card})


def with_reasons(card: Candidate, found: SearchCandidate, fit: Fit, business_name: str, compared: bool, city: str, zip_given: bool = False) -> Candidate:
    """The same card with why the company is on the list, in one or two short sentences, each with the record it states.

    `fit` is the comparison behind the card's label, so a sentence cannot say more or less
    than the label does. `compared` is False when no place was typed: then no sentence
    speaks of one. The last step decides whether the card itself needs a line: it does when
    the label rests on a record that nothing else on the card shows.
    """
    company, trade, by_name, by_place = found.company, found.trade_name, fit.name_record, fit.place_record

    def own(text: str) -> Fact:
        return company_fact(company, text)

    def printed(town: str | None, zip_code: str | None) -> str:
        """A place as its record has it: the town, and the ZIP code when one was typed."""
        return ", ".join(part for part in (wording.place_title_case(town or ""), f"ZIP code {zip_code[:5]}" if zip_given and re.match("[0-9]{5}", zip_code or "") else "") if part)

    def in_place(place: str) -> str:
        return wording.IN_PLACE.format(place=place) if place else ""

    town = company.principal_city and f"{company.principal_city}, {company.principal_state}" if company.principal_state not in (None, "", "FL") else company.principal_city
    place = printed(town, company.principal_zip)
    place_there = printed(by_place.city, by_place.zip5 if by_place.zip_from == "record" else None) if by_place else ""   # a ZIP code that another record gave is not this one's statement

    def said(name: str) -> str:            # how much a sentence may claim for a name that fits: no more than its very words show
        typed, words = words_as_written(business_name), words_as_written(name)
        return "typed" if typed == words else "holds" if typed and set(typed) <= set(words) else "matches"

    if fit.registered_name:
        name = said(company.entity_name)
    elif fit.name and fit.own_name:
        name = f"trade {said(trade.trade_name)}"
    elif fit.name:
        name = f"site {said(by_name.place_name)}"
    elif by_name:                           # another store by the typed name: closer to it than whatever the company is called
        name = "site similar"
    else:
        name = "similar" if found.found_by_registered_name or trade is None else "trade similar"
    of_trade, of_site = name.startswith("trade"), name.startswith("site")

    pill_gone = trade is not None and card.trade_name is None      # with_locations() took it away, because it names another store: then each sentence about it says its name

    def of_registration(text: str) -> Fact:
        return registration_fact(trade, wording.naming_the_trade_name(text, trade.trade_name) if pill_gone else text)

    def about_the_name() -> Fact:
        text = wording.WHY_NAME[name]
        return place_fact(by_name, text.format(name=by_name.place_name)) if of_site else of_registration(text) if of_trade else own(text)

    if not compared:
        why = (about_the_name(),)
    elif fit.agrees is None:
        why = (about_the_name(), place_fact(by_place, wording.WHY_PLACE_APART.format(place=place_there) if place_there else wording.WHY_PLACE_APART_NEAR))
    elif fit.registered_with and of_trade:
        why = (of_registration(wording.WHY_TRADE_NAME_AND_PLACE[name].format(registered=fit.registered_with)),)
    elif fit.registered_with:
        why = (about_the_name(), of_registration(wording.WHY_PLACE_TRADE.format(registered=fit.registered_with)))
    elif by_place:
        text = wording.WHY_PLACE_SITE_STREET if fit.site.here else wording.WHY_PLACE_SITE if place_there else wording.WHY_PLACE_SITE_NEAR
        why = (about_the_name(), place_fact(by_place, text.format(place=place_there, in_place=in_place(place_there))))
    elif fit.at_street:                     # a neighbor's ZIP code will do for the street, so the town can be another one than the typed one
        why = (about_the_name(), own(wording.WHY_PLACE_STREET.format(in_place=in_place(place))))
    elif fit.agrees and name == "typed":
        why = (own(wording.WHY_NAME_AND_PLACE.format(place=place)),)
    else:
        why = (about_the_name(), own(wording.WHY_PLACE.format(place=place) if place else wording.WHY_NO_PLACE))
    if city.strip() and found.city_in_name and not fit.agrees and set(words_as_written(city)) <= set(words_as_written(company.entity_name)):   # the S of LUIGI'S is not the S of S. Miami
        why += (own(wording.WHY_CITY_IN_NAME),)

    in_view = card.sites.first if card.sites else None
    names_shown = [shown.text for shown in (card.trade_name or (card.sites and card.sites.trades_as), in_view and in_view.name) if shown]   # the pill holds one name, the registered trade name before a location's
    reasons = ()
    if of_site and by_name.place_name not in names_shown:
        reasons += (place_fact(by_name, (wording.CARD_NAME_BY_SITE if fit.name else wording.CARD_SIMILAR_BY_SITE).format(name=by_name.place_name)),)
    if of_trade and pill_gone and not (card.sites and card.sites.trades_as):   # no location's name took its place
        reasons += (registration_fact(trade, (wording.CARD_NAME_BY_TRADE if fit.name else wording.CARD_SIMILAR_BY_TRADE).format(name=trade.trade_name)),)
    if compared and fit.registered_with:
        reasons += (of_registration(wording.CARD_PLACE_BY_TRADE.format(registered=fit.registered_with)),)
    elif compared and by_place and by_place.citation not in [record.citation for record in (in_view.records if in_view else ())]:
        reasons += (place_fact(by_place, wording.CARD_PLACE_BY_SITE),)
    return card.model_copy(update={"why": why, "reasons": reasons})


def with_difference(card: Candidate, search: Found, found: SearchCandidate, fit: Fit, city: str = "", zip_code: str = "", street: str = "") -> Candidate:
    """The same card with a line that says the typed street or city is not the one on record. No line when a record of the company has it.

    The typed address stands beside the one the card shows first: a location in or near the
    typed place, or else the principal address. A street line the card leaves out (a care-of
    mark, or no digit) is not printed here either. It always says "may be": 5844 can
    stand inside 5840-5850, Mandarin is in Jacksonville, and three reviews of a rule for when to
    be sure each found lines that claimed too much. Both addresses are there to compare.
    """
    on_street, company = has_typed_street(search, found, city, zip_code, street), found.company
    if on_street or on_street is None and fit.agrees is not False:
        return card
    location = card.sites.first if card.sites and card.sites.leads else None
    if location and location.street and on_street is False and on_typed_street([split_unit(location.street.text)[0]], street):
        location = None                     # the typed street, and in another town: the principal address says more
    if location:
        on_record, place = location.street, location.place.text if location.place else ""
        town = next((record.city for record in search.sites[company.document_number][0].records if record.city), "")
        typed_town = same_city(city, town)
        line, lines = on_record.text if on_record else "", [split_unit(on_record.text)[0]] if on_record else []
    else:
        on_record, place, town = card.street, place_for_card(company), company.principal_city or ""
        typed_town = same_city(city, town_in_florida(company))         # HOLLYWOOD, CA is not the typed Hollywood
        second = street_for_card(company.principal_address_2)
        line = ", ".join([on_record.text] + [second] * second[:1].isdigit()) if on_record else ""    # no other second line: a name can stand behind a suite
        lines = principal_lines(company)
    another_street = on_street is False and bool(line) and not on_typed_street(lines, street)
    another_city = bool(city.strip() and town) and not (typed_town or names_an_area(city) or place_that_fits(search, found, fit, city, zip_code, street) == "city")
    if not (another_street or another_city):
        # The record has an address line, and none that a card may print (a care-of line, or no digit). The report's own row has the ones without a care-of mark.
        unseen = principal_lines(company) if on_street is False and not line else []
        if not unseen or on_typed_street(unseen, street):
            return card
        text = (wording.CARE_OF_IN_REPORT if has_care_of(company) else wording.STREET_IN_REPORT).format(typed=wording.title_case(street).rstrip("."))
        return card.model_copy(update={"different": Difference(headline=wording.CHECK_THE_STREET, detail=company_fact(company, text), says_the_place=False)})
    typed = ", ".join(part for part in (wording.title_case(street) if another_street else "", wording.title_case(city) if another_city else "") if part)
    recorded = ", ".join(part for part in (wording.title_case(line) if another_street else "", wording.place_title_case(place) if another_city else "") if part)
    text = (wording.DIFFERENT_LOCATION if location else wording.DIFFERENT_PRINCIPAL).format(typed=typed.rstrip("."), recorded=recorded.rstrip("."))   # the sentence brings its own period: "700 UNIVERSE BLVD."
    return card.model_copy(update={"different": Difference(
        headline=wording.MAY_BE_DIFFERENT[another_street, another_city],
        detail=(location.place if another_city else on_record).model_copy(update={"text": text}) if location else company_fact(company, text),
        says_the_place=another_city or not (city.strip() or zip_code))})


def zip_difference(address: Fact, typed: str, recorded: str, text: str) -> Difference:
    """The line for a typed ZIP code, beside the one on record."""
    detail = text.format(typed=wording.A_ZIP_CODE.format(zip_code=typed), recorded=wording.A_ZIP_CODE.format(zip_code=recorded[:5]))
    return Difference(headline=wording.ZIP_MAY_BE_DIFFERENT, detail=address.model_copy(update={"text": detail}), says_the_place=False)


def other_zip(company: Company | None, site: Site | None, zip_code: str) -> Difference | None:
    """The line for a typed ZIP code that is not the one on record: the location's when there is one, or else the principal address's."""
    record = shown_zip(site, zip_code) if site else None
    if record:
        return zip_difference(place_fact(record, ""), zip_code, record.zip5, wording.DIFFERENT_LOCATION_ZIP)
    return zip_difference(company_fact(company, ""), zip_code, company.principal_zip, wording.DIFFERENT_PRINCIPAL) if company and not site and re.fullmatch("(?!0{5}|9{5})[0-9]{5}(-?[0-9]{4})?", (company.principal_zip or "").strip()) else None      # a foreign postal code and a filler such as 00000 are no ZIP code


def with_other_zip(card: Candidate, search: Found, found: SearchCandidate, zip_code: str = "") -> Candidate:
    """The same card with a line for a typed ZIP code that is on no record of the company. A review of Dec 26, 2026 found it lost on the way to the report.

    No line beside one that shows two cities: that one says already that the place differs.
    """
    if not zip_on_no_record(search, found, zip_code) or card.different and card.different.says_the_place:
        return card
    leads = bool(card.sites and card.sites.leads)
    return card.model_copy(update={"different_zip": other_zip(found.company, search.sites[found.company.document_number][0] if leads else None, zip_code)})


def zip_at_address(company: Company | None, site: Site | None, there: Iterable[Site], zip_code: str, measured_from: str) -> Difference | None:
    """The ZIP code's line for a report opened from an address page: about the location that was picked, or about the principal address when `site` is None. `there` are the company's locations at that address.

    It asks what places.zip_on_no_record() asks, of the records at this address alone.
    """
    there = list(there)
    on_record = {record.zip5 for one in there for record in one.records} | {(company.principal_zip or "")[:5] if company else ""}
    near = measured_from == zip_code and any(one.near for one in there)
    return other_zip(company, site, zip_code) if zip_code and zip_code not in on_record and not near else None


def difference_in_report(identification: Identification) -> Difference | None:
    """The line of with_difference() as the report shows it. A card points to the report for an address it can't print, and the report points to its own row."""
    different, typed = identification.different, wording.title_case(identification.street).rstrip(".")
    on_the_report = {wording.STREET_IN_REPORT.format(typed=typed): wording.STREET_BELOW, wording.CARE_OF_IN_REPORT.format(typed=typed): wording.CARE_OF_BELOW}
    if different is None or different.detail.text not in on_the_report:
        return different
    text = on_the_report[different.detail.text].format(typed=typed)
    return different.model_copy(update={"detail": different.detail.model_copy(update={"text": text})})


def location_in_front(card: Candidate) -> LocationInFront | None:
    """The location a card begins with, for its report. None when the card begins with the principal address, or asks which of several locations is meant."""
    return LocationInFront(label=card.sites.label, site=card.sites.first, trades_as=card.sites.trades_as) if card.sites and card.sites.first and card.sites.leads and not card.sites.choices else None


def chosen_locations(card: Candidate) -> dict[str, LocationInFront]:
    """The location a report begins with after one of a card's choices was picked, by the `at` of its link. {} for a card that asks nothing."""
    # Each with its name: the card can leave it out because its heading says it, and the report has rows without that heading.
    return {str(at): LocationInFront(label=card.sites.label, site=site.model_copy(update={"name_above": False})) for at, site in enumerate(card.sites.choices, start=1)} if card.sites else {}


def under_its_pill(location: LocationInFront | None, trade_name: Fact | None) -> LocationInFront | None:
    """The same location, with its own name left out only when the report's pill right above it says that name."""
    pill = trade_name or location and location.trades_as
    return location and location.model_copy(update={"site": location.site.model_copy(update={"name_above": bool(pill) and bare(pill.text) == bare(location.site.name.text)})})


def sites_in_report(backend: PlacesBackend, document_number: str, identification: Identification | None) -> SitesInReport | None:
    """The company's locations on record for its report, in the order of its card, with the first MOST_OPEN standing open. None when no record lists one.

    The page doesn't say how they are sorted: three reviews found such a sentence untrue in rare cases (question Q163)."""
    business_name, city, zip_code, street = (identification.business_name, identification.city, identification.zip_code, identification.street) if identification else ("", "", "", "")
    records = backend.of_companies([document_number], city, zip_code)
    if not records:
        return None
    sites, all_read = nearest_first(records, place_typed(backend, records, city, zip_code, street), Sign.read(business_name)), len(records) < MOST_SITES
    first, others = (tuple(site_for_page(site, typed_zip=zip_code) for site in part) for part in (sites[:MOST_OPEN], sites[MOST_OPEN:MOST_OPEN + MOST_IN_FOLD]))
    not_listed = len(sites) - len(first) - len(others)
    return SitesInReport(
        heading=wording.count_text(len(sites), wording.SITES_ONE, wording.SITES_MANY) if all_read else wording.SITES_SOME,
        first=first, others=others,
        others_line="" if not others else wording.count_text(len(sites) - len(first), wording.REPORT_SITES_ONE_MORE, wording.REPORT_SITES_MORE) if all_read else wording.REPORT_SITES_SOME_MORE,
        not_listed="" if not_listed <= 0 else wording.SITES_NOT_LISTED.format(count=not_listed) if all_read else wording.SITES_NOT_LISTED_SOME,
    )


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
    line = company.principal_address_1 or ""
    parts = [wording.MATCHED_HOUSE.format(house_number=house_number)]
    if not CARE_OF.search(line):           # the words of such a line can be a person's name (decision d80)
        parts.append(wording.MATCHED_STREET.format(words=" ".join(street_parts(line)[1])))   # the record's street words once units, types and directions are left out
    if city_given and company.principal_city:
        parts.append(wording.MATCHED_CITY.format(city=company.principal_city))
    return tuple(company_fact(company, part) for part in parts)


def address_candidate_for_page(company: Company, house_number: str = "", city_given: bool = False, here: tuple[tuple[SiteOnPage, ...], str] = ((), "")) -> AddressCandidate:
    """A company an address search found, as a page shows it: its name and its principal address, both Facts with the company record's source. `here` are the locations it runs there, and the line for those left out."""
    return AddressCandidate(document_number=company.document_number, name=company_fact(company, company.entity_name),
                            address=company_fact(company, address_text(company)), matched=address_matched(company, house_number, city_given),
                            here=here[0], here_not_listed=here[1])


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


def glance_rows(registration: Glance, flags: tuple[Flag, ...], license_rows: list[LicenseRow], licenses: tuple[Fact, ...], sources: list[SourceRow]) -> tuple[Glance, ...]:
    """The rows that open a report's page: the registration, the federal liens, and the licenses when there is one (decision d46).

    Every number is counted from the very flags and licenses the page lists further down, so
    the two cannot disagree. A source that may not be shown gets no row, and a company with no
    license on record gets no license row, because a missing one is no finding (leg K1).
    """
    shown = {row.source: row for row in sources if row.is_shown}

    def counted(text: str, records: list[Fact]) -> Fact:   # a count is as fresh as its oldest input, as in count_fact()
        first = records[0]
        return first.model_copy(update={"text": text, "fetched_at": min(record.fetched_at for record in records),
                                        "fetched_at_is_approximate": any(record.fetched_at_is_approximate for record in records)})

    rows = [registration]
    source = shown.get("sunbiz_flr")
    if source:
        liens = [flag for flag in flags if flag.flag_type == "federal_tax_lien"]
        still_open = [flag for flag in liens if not flag.is_closed_lien]
        text, detail = wording.glance_liens_text(len(still_open), len(liens) - len(still_open)), None
        if still_open and all(flag.fact_date for flag in still_open):
            newest = max(still_open, key=lambda flag: flag.fact_date)
            line = wording.GLANCE_NEWEST_LIEN if len(still_open) > 1 else wording.GLANCE_OPEN_LIEN_FILED if len(liens) > 1 else wording.GLANCE_LIEN_FILED
            detail = newest.fact.model_copy(update={"text": line.format(day=wording.long_day_text(newest.fact_date))})
        none_found = Fact(text=text, source_url=source.source_url, citation=source.label, fetched_at=in_utc(source.fetched_at),
                          fetched_at_is_approximate=source.fetched_at_is_approximate)
        rows.append(Glance(label=wording.GLANCE_LIENS, fact=counted(text, [flag.fact for flag in liens]) if liens else none_found, detail=detail, as_of=source.data_through))
    inactive = [flag.fact for flag in flags if flag.flag_type == "dbpr_license_inactive"]
    lines = []
    if licenses:
        listed = {fact.citation for fact in licenses}
        lines.append(counted(wording.GLANCE_LICENSES_ACTIVE.format(licenses=wording.licenses_text([row.license_type for row in license_rows if row.citation in listed], len(licenses))), list(licenses)))
    if inactive:
        lines.append(counted(wording.GLANCE_LICENSES_INACTIVE.format(licenses=wording.licenses_text([], len(inactive))), inactive))
    if lines:
        source = shown.get("dbpr_license")
        rows.append(Glance(label=wording.HEADING_LICENSES, fact=lines[0], detail=lines[1] if len(lines) > 1 else None, as_of=source.data_through if source else None))
    return tuple(rows)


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
        is_new = is_new_company(company, built_on)
        listed = dated_after_its_file(company) and (is_new or company.file_date <= built_on)   # a slip such as 2120 is still said to lie in the future
        # The summary at the top (rule S9) is built here, from the very values the rows below are built from, so the
        # two cannot say different things: one status, one entity type, one date on record, one published date.
        headline = (
            fact(wording.summary_status_text(status_on_record, company.published_on)),
            fact(wording.summary_record_text(entity_type_on_record, company.file_date, built_on, listed)),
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

        registration = Glance(
            label=wording.GLANCE_REGISTRATION, as_of=company.published_on,
            fact=fact(wording.glance_registration_text(status_on_record, company.file_date, built_on, listed,
                                                       next((flag.title for flag in flags if flag.flag_type == "new_company"), None))),
        )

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
            registration_fact(row, row.trade_name, wording.trade_name_note(row.expiration_date, built_on))
            for row in sorted(self.backend.trade_names(company.document_number, built_on), key=lambda row: (row.trade_name, row.registration_number))
        )
        # The pill is taken from the report's own list of trade names, by the registration number the search matched, and never from
        # the search itself: a registration that list does not hold gets no pill (the list keeps only registrations linked to the company
        # by its document number, and the search also reads the few linked by name and ZIP code), so the
        # pill never says a name whose registration and source are not on this page.
        head_trade_name = next((name for name in trade_names if identification is not None and identification.trade_registration
                                and name.citation == wording.TRADE_NAME_CITATION.format(registration_number=identification.trade_registration)), None)
        location = under_its_pill(identification.location, head_trade_name) if identification else None
        number = store_number(location.site.name.text) if location else ""
        # The page folds a long list, so the one in the pill and the ones with the number of the location above come first.
        trade_names = tuple(sorted(trade_names, key=lambda name: (name is not head_trade_name, not number or store_number(name.text) != number)))
        license_rows = self.backend.licenses(company.document_number, built_on)
        licenses = license_facts(license_rows, built_on)   # leg K1: () for a company no current, active license names
        not_checked = tuple(
            row.label + (wording.COMING_SOON if row.source in wording.COMING_SOON_SOURCES else "")   # by the row's source, so a new label keeps it
            for row in sources if not row.is_shown
        ) + wording.NOT_CHECKED_ALWAYS
        if not checked:                     # nothing may be shown from any source: refuse, and never print "No flags found" about nothing
            raise NoSourceChecked(document_number)

        identified_more = ""                # the sentence of the line that states the search's rule, which the page folds. Only an address search has one
        identified_groups, identified_matched = (), ()
        matched = (identification.name_fits, identification.place_fits) if identification is not None else (None, None)
        label = wording.MATCH_LABELS.get(matched, "")   # "" when no page led here
        if identification is None:
            identified = fact(wording.IDENTIFIED_BY_NUMBER)
        elif identification.found_by == "address" and location:
            identified = fact(wording.identified_by_location_text(identification.street, identification.city, identification.zip_code))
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
                identification.level, identification.evidence, identification.tied_others, identification.zip_code, label, identification.tied_on_list,
            ))
        if label:                           # a page led here: it says what matched, and the terminal says it by the level
            the_very_name = matched == (True, None) and identification.level != "Possible"
            both_shown = matched == (True, False) and identification.different is not None and identification.different.says_the_place   # the line that shows both addresses says it already
            caution = "" if the_very_name or both_shown else wording.MATCH_CAUTIONS.get(matched, "")
            if matched == (True, "apart"):  # the town as its record has it, because "near" was untrue for Orange and a location in Orange Park
                town = identification.matched_at.place if identification.matched_at else None
                caution = caution.format(in_town=f" in {wording.place_title_case(town.text)}" if town else "")
        elif identification is not None and identification.level == "Possible":
            caution = wording.possible_caution(identification.found_by_registered_name, zip_code_matches(identification.zip_code, company.principal_zip), identification.registration_zip_agrees)
        else:
            caution = wording.NAME_NOT_FOUND.format(business_name=identification.name_not_found) if identification is not None and identification.name_not_found else ""
        return Report(
            document_number=company.document_number, built_on=built_on, name=company.entity_name,
            headline=headline, glance=glance_rows(registration, flags, license_rows, licenses, sources),
            glance_not_checked=wording.not_checked_text(*(any(row.source == source and row.is_shown for row in sources) for source in ("sunbiz_flr", "duval"))), company=rows, company_source=company_source, flags=flags,
            sources_checked=checked, sources_not_checked=not_checked, identification=identified,
            sources_checked_more=tuple(row.data_through_note.strip() for row in sources if row.is_shown), identification_more=identified_more,
            identification_groups=identified_groups, identification_matched=identified_matched, matched_at=identification.matched_at if identification else None,
            matched_by=identification.matched_by if identification else None, trade_names=trade_names, licenses=licenses,
            caution=caution, different=difference_in_report(identification) if identification else None, different_zip=identification.different_zip if identification else None,
            # The head of the page repeats the address for a reader telling namesakes apart, laid out as a card lays it out and
            # under a card's rule: a street line with a care-of mark or no digit is not repeated, and the city and state then
            # stand alone (question Q140). The row below shows the lines without a care-of mark (decision d80).
            head_street=fact(street_for_head(company)) if street_for_head(company) else None,
            head_place=fact(place_for_card(company)) if place_for_card(company) else None,
            head_trade_name=head_trade_name, location=location,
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
        if is_new_company(company, built_on):
            listed = dated_after_its_file(company)
            title, text, caveat = wording.FLAG_NEW_TITLE, wording.FLAG_NEW_LISTED_TEXT if listed else wording.FLAG_NEW_TEXT, wording.FLAG_NEW_CAVEAT
            if company.filing_type in wording.OUT_OF_STATE_TYPES:   # only its Florida registration is new (decision d43)
                title, caveat = wording.FLAG_NEW_IN_FLORIDA_TITLE, wording.FLAG_NEW_IN_FLORIDA_CAVEAT
                text = wording.FLAG_NEW_LISTED_IN_FLORIDA_TEXT if listed else wording.FLAG_NEW_IN_FLORIDA_TEXT
            flags.append(Flag(
                kind="company_record", flag_type="new_company", title=title,
                fact=fact(text.format(day=wording.day_text(company.file_date))), fact_date=company.file_date,
                status=None, status_note=None, caveat=caveat,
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
        lines += [f"- {fact.text} ({wording.LABEL_SOURCE}: {cited(fact)})" + (f" {fact.note}" if fact.note else "") for fact in report.trade_names]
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

    COMPANY_SQL = (
        f"select {', '.join(COMPANY_COLUMNS)}, to_jsonb(company_search) ->> 'principal_address_2' "
        "from company_search where document_number = %(document_number)s"
    )
    # The second address line is read through to_jsonb, which turns the row into JSON: a database loaded before
    # that column existed then gives NULL, where naming the column would be an error and no report would open.
    FLAGS_SQL = f"select {', '.join(FLAG_COLUMNS)} from company_flags where document_number = %(document_number)s and is_shown"
    SOURCES_SQL = f"select {', '.join(SOURCE_COLUMNS)} from source_coverage order by list_order"
    TRADE_NAME_COLUMNS = "registration_number, trade_name, source_url, fetched_at, fetched_at_is_approximate, expiration_date"
    TRADE_NAMES_SQL = (
        f"select {TRADE_NAME_COLUMNS} from company_trade_names where document_number = %(document_number)s "
        "and status = 'active' and (expiration_date >= %(on)s or fetched_at < expiration_date + 1) and linked_by_document_number"
    )
    # Leg J1. Active; not run out when Datum read the state's list, or still in force on the day the report is built, which is the
    # search's rule too (search.may_still_be_registered, decision d51) and which a NULL date fails; and a registration that names the company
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
        return [replace(row, trade_name=signs_restored(row.trade_name)) for row in (TradeNameRow(*values) for values in rows)]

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
                 trade_names: dict[str, list[TradeNameRow]] | None = None,
                 licenses: dict[str, list[LicenseRow]] | None = None):
        self.companies = {company.document_number: company for company in companies}
        self.flag_rows = list(flags)
        self.source_rows = list(sources)
        self.trade_name_rows = dict(trade_names or {})   # leg J1: document number → rows, each already active and linked by number
        self.license_rows = dict(licenses or {})   # leg K1: document number → rows. Like the flags, EVERY row is handed over, whatever its status or date: license_facts() decides

    def company(self, document_number: str) -> Company | None:
        return self.companies.get(document_number)

    def flags(self, document_number: str) -> list[FlagRow]:
        return [row for row in self.flag_rows if row.document_number == document_number]

    def sources(self) -> list[SourceRow]:
        return list(self.source_rows)

    def trade_names(self, document_number: str, on: date) -> list[TradeNameRow]:
        return [row for row in self.trade_name_rows.get(document_number, []) if may_still_be_registered(row.expiration_date, row.fetched_at, on)]   # the date test of TRADE_NAMES_SQL

    def licenses(self, document_number: str, on: date) -> list[LicenseRow]:
        return list(self.license_rows.get(document_number, []))
