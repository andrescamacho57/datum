"""models.py: the shapes a report is made of, and the rule that no fact exists without its source (Phase C, leg C3).

    Fact            one thing the app states about a company, with where it was read and when
    Flag            a fact that belongs on the "flags" part of a report, with its date, status and caveat
    Candidate       one company on a shortlist, as a page shows it
    Identification  how a company was picked: the extracted fields, the match level, the evidence
    Report          everything one report page shows

These are Pydantic models. Pydantic is a library that checks a value when an object is
built: a field of the wrong type, a missing field or a field nobody declared raises an
error at that moment, and so a wrong object never exists to be shown. Every model here is
FROZEN, which means its fields cannot be changed after it is built.

The rule this module enforces is CLAUDE.md rule 3 and working rule W1: everything the app
states about a company is a Fact, and a Fact cannot be built without a full source address
and a time-zone-aware fetch time in UTC (Coordinated Universal Time). It is a rule of the
TYPE and not a habit of the code that uses it: there is no way to write a Fact without both.

Rule W6 is enforced the same way. Identification has no field for the note a contractor
typed, and it refuses any field it does not declare, so the note has nowhere to travel.
"""

from datetime import date, datetime         # a fact's fetch time, and the dates on a report
from typing import Literal                  # Literal["a", "b"] = the value must be one of these exact texts
from urllib.parse import urlsplit           # cuts an address into scheme, host and path, to check that it is a full one

from pydantic import BaseModel, ConfigDict, field_validator, model_validator   # the base class, its settings, and hooks that check one field or the whole object

from datum import wording                   # the summary line is built from the flags, with the words of wording.py

Level = Literal["Strong", "Likely", "Possible"]                # the three match levels of search.match_level()


class Frozen(BaseModel):
    """The settings every model here shares."""

    model_config = ConfigDict(
        frozen=True,                        # no field can be assigned after the object is built
        extra="forbid",                     # a field that is not declared is an error, not something quietly dropped
        strict=True,                        # no guessing: the text "2026-11-24" is not accepted where a date is required
    )


class Fact(Frozen):
    """One statement about a company, with the official page to check it on and the time Datum fetched it."""

    text: str                               # what the record says, as the page shows it
    source_url: str                         # the official page the record can be checked on
    citation: str                           # which record on that page: the document, filing or license number to look up
    fetched_at: datetime                    # when Datum fetched the file the record came from, in UTC
    fetched_at_is_approximate: bool         # True when that time is an estimate, and the page then says "about"

    @field_validator("source_url")
    @classmethod
    def a_full_address(cls, value: str) -> str:
        parts = urlsplit(value)             # "https://host/path" → scheme "https", netloc "host"
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("a fact needs a full source address, starting with http:// or https://")
        return value

    @field_validator("fetched_at")
    @classmethod
    def a_utc_time(cls, value: datetime) -> datetime:
        offset = value.utcoffset()          # None when the time has no time zone
        if offset is None:
            raise ValueError("a fact's fetch time needs a time zone: a time without one could be any of 24 hours")
        if offset.total_seconds() != 0:
            raise ValueError("a fact's fetch time must be in UTC: convert it where it is read, not where it is shown")
        return value

    @property
    def fetched_text(self) -> str:
        """"fetched 2026-11-18", or "fetched about 2026-10-22" when the time is an estimate (rule W1)."""
        return wording.fetched_text(self.fetched_at, self.fetched_at_is_approximate)

    @property
    def fetched_line(self) -> str:
        """The same as a line of its own on a card: "Fetched about Oct 22, 2026"."""
        return wording.fetched_line(self.fetched_at, self.fetched_at_is_approximate)


class TradeNameFact(Fact):
    """A name on a trade name registration, with the registration as its source."""

    note: str = ""                          # wording.trade_name_note(): said under the name once the registration's last day has passed (decision d51)


class About(Fact):
    """One sentence on what a company is, with the record that says so as its source (descriptions.py)."""

    detail: str = ""                        # for the report: the record's code and what the official list calls it. "" when a license says it
    opens: str = ""                         # what the source's link opens, when it is not the record's own page (wording.TAX_ROLL_PAGE_LINK)
    trade_source: Fact | None = None        # the registration of the trade name in the sentence, as Candidate.trade_source has it. None when the sentence has none
    trade_source_opens: str = ""            # as Candidate.trade_source_opens


class Flag(Frozen):
    """A fact shown under "Flags": something on the public record that a contractor would want to see before a job."""

    kind: Literal["company_record", "linked_record"]           # from the company's own record, or from a record linked to it
    flag_type: str                          # the code: inactive_with_state, new_company, or the mart's flag_type
    title: str                              # the card's heading
    fact: Fact                              # what the record says, with its source and fetch time
    fact_date: date | None                  # the date on the record, when it has one
    status: str | None                      # the mart's status for a linked record (open, closed, inactive)
    status_note: str | None                 # the mart's note on that status, such as a release date
    caveat: str                             # what this line cannot tell the reader

    @property
    def is_closed_lien(self) -> bool:
        """True for a federal tax lien that is closed: it is shown on its card, and the summary does not count it (questions Q36 and Q101).

        The flags mart closes such a lien in four ways: a certificate of release was filed,
        the state's file says that it lapsed or was terminated, the state's newest list of
        active liens leaves it out, or its expiration date passed with no refiling on record
        (ruling R38). All four leave the count, because the card says "closed" and the
        summary's own sentence says "closed lien". A closed record of any other kind, a
        county lien included, stays in the count.
        """
        return self.kind == "linked_record" and self.flag_type == "federal_tax_lien" and self.status == "closed"


MOST_TRADE_NAMES = 5                        # how many trade names a report shows before the fold


class SiteOnPage(Frozen):
    """One location of a business, as a page shows it: what two public records say about one address (leg N2)."""

    name: Fact                              # the name on the record, with that record's source
    street: Fact                            # the street line, with the unit
    place: Fact | None = None               # the city, the state and the ZIP code. None when the record has neither a city nor a ZIP code
    zip_note: str = ""                      # which other official record the ZIP code is from (wording.SITE_ZIP_FROM). "" when a record of the location has it
    records: tuple[Fact, ...]               # every record that lists the location, one Fact each. The text is what its link opens
    company: Fact | None = None             # the legal name of the company that runs it, with the company record's source. None when no record settles which one
    document_number: str = ""
    status: Fact | None = None              # that company's status, as a card's tag says it
    name_above: bool = False                # True for a card's first location when the name right above it is its own: the "Trades as" pill, or the heading of a card without one

    @field_validator("records")
    @classmethod
    def at_least_one_record(cls, value: tuple[Fact, ...]) -> tuple[Fact, ...]:
        if not value:
            raise ValueError("a location needs the record that lists it")
        return value


class SitesOnCard(Frozen):
    """The locations of one company on its shortlist card."""

    label: str = ""                         # what the first location is to the place that was typed (wording.site_label). "" when none was typed
    first: SiteOnPage | None = None         # the one shown beside the principal address. None when no place was typed and there are several
    leads: bool = False                     # True when the first is in or near the place typed, or at the address typed. It then stands before the principal address
    others: tuple[SiteOnPage, ...] = ()     # the ones in the card's fold
    others_line: str = ""                   # the fold's summary, which counts them all when all were read
    not_listed: str = ""                    # how many of them the fold leaves out. "" when none
    nearest: bool = False                   # True when the first is nearer to the typed place than any other that could be placed (report_builder.is_nearest)
    in_zip: bool = False                    # True when a record puts a location on the card in the typed ZIP code
    trades_as: Fact | None = None           # the name on the record of the first location, for an active company: it holds every typed word and is not the company's own name
    choices: tuple[SiteOnPage, ...] = ()    # the locations by the typed name that fit the typed ZIP code or road equally well, the first among them. The card then asks which one is meant (decision d64). Or a few near a place that can't tell them apart (decision d66). () when one fits best
    choices_line: str = ""                  # that question, with how many there are, or the line above the nearby ones
    choices_more: str = ""                  # how many of them the list leaves out. "" when none


class SitesInReport(Frozen):
    """The locations of one company in its report (question Q159). A company with none has no such object."""

    heading: str                            # how many are on record, or no number when not all were read
    first: tuple[SiteOnPage, ...]           # the ones that stand open
    others: tuple[SiteOnPage, ...] = ()     # the ones in the fold
    others_line: str = ""                   # the fold's summary
    not_listed: str = ""                    # how many the fold leaves out. "" when none


class LocationInFront(Frozen):
    """The location that stood first where a report was opened, so that the report can begin with it too."""

    label: str                              # what it is to the typed place, as its card said (wording.site_label)
    site: SiteOnPage
    trades_as: Fact | None = None           # SitesOnCard.trades_as


class Difference(Frozen):
    """The typed address beside the one on record, when the two are not the same (decision d47)."""

    headline: str                           # one of wording.MAY_BE_DIFFERENT, or wording.CHECK_THE_STREET when no page but the report may print the one on record
    detail: Fact                            # both addresses, with the source of the one on record. The typed one is what the extraction step read
    says_the_place: bool                    # True when the two show that the whole place differs, and not the street alone beside a typed ZIP code


class CompanyOfShop(Frozen):
    """One company in a row of the list of shops (decision d67)."""

    name: Fact                              # with the company record's source, or with the trade name's registration
    document_number: str
    at: str = ""                            # which location its report begins with, as the `at` of the link. "" for a company that is there by the address it gave the state: that is its principal address
    mark: Fact | None = None                # "Inactive with the state". None for any other company


class ShopOnPage(Frozen):
    """One row of that list: an address, and who is on record for it."""

    site: SiteOnPage                        # the first record's name and street, and every record that lists the address
    kind: str = ""                          # "Pizza restaurant". It is read from one of the site's records. "" when none says it clearly
    label: str = ""                         # "Company" or "Two companies here". "" when no company is known
    companies: tuple[CompanyOfShop, ...] = ()


class CompanyWithoutShop(Frozen):
    """A company that uses the brand's name and has no shop in a row."""

    card: "Candidate"                       # everything its row says comes from here
    address: str = ""                       # the principal address on one line, with its ZIP code
    line: str = ""                          # the trade name it registered, or since when it is on record. Both are its records' words


class ShopsOnPage(Frozen):
    """The page that asks which shop of a brand is meant (decision d67)."""

    heading: str
    lead: str
    near_heading: str
    order: str = ""                         # how the rows are sorted. "" when a row could not be placed
    near: tuple[ShopOnPage, ...]
    more_line: str = ""                     # the fold's summary
    more: tuple[ShopOnPage, ...] = ()
    not_listed: str = ""                    # how many the fold leaves out. "" when none
    without_heading: str = ""
    without_note: str = ""
    without: tuple[CompanyWithoutShop, ...] = ()
    without_more_line: str = ""
    without_more: tuple[CompanyWithoutShop, ...] = ()
    without_not_listed: str = ""
    no_company: str = ""                    # what a row without a company says when it is opened
    note: str = ""
    sources_line: str = ""


class Candidate(Frozen):
    """One company on the shortlist, as a page shows it. Everything it says about the company is a Fact, so it carries its source."""

    document_number: str
    name: Fact                              # the legal name as filed
    place: Fact | None                      # "BOYNTON BEACH, FL". None when the state has no principal city for the company
    street: Fact | None = None              # the street line of the company's principal address, as the state has it, shown under the place so that
    # namesakes in one city can be told apart. None when the record has no street, when its street line holds a care-of mark or no
    # digit (report_builder.street_for_card), and for a company listed under a shortlist, which cannot be picked. It is read from
    # the company's record alone. That record does not say whether the street is an office or somebody's home, and neither does
    # this field (question Q140).
    level: Level                            # the terminal prints it. A page prints the label below
    label: str = ""                         # what of the typed name and place agrees with this company's records (wording.MATCH_LABELS, decision d42)
    mark: Fact | None = None                # "Inactive with the state", shown beside the name of an inactive company (rule S10). None for any other company
    evidence: tuple[Fact, ...]              # the reasons behind the level, from search.evidence()
    trade_source: Fact | None = None        # where the trade name on the card can be looked up. The text is "Trade name registration G26000121587", with that register's
                                            # address and fetch time. None when the card has no trade name
    trade_source_opens: str = ""            # what that link opens when it is not the registration's own page: "the state's search page". "" when it is
    status: Fact | None = None              # the card's status tag (Dec 18, 2026): active, inactive, or that the record has no status, with the company record's source
    trade_name: TradeNameFact | None = None   # the trade name the search matched for this company, as the registration writes it and with the registration's
                                            # source: the card's "Trades as" pill. None when the search found none. A company's other trade names are not here
    why: tuple[Fact, ...] = ()              # why it is on the list, in one or two short sentences for the page's one fold (report_builder.with_reasons)
    reasons: tuple[Fact, ...] = ()          # the sentences on the card itself, when nothing else on it explains the label. Empty for most cards
    different: Difference | None = None     # the typed street or city, when no record of the company has it. None when one has, or when none was typed
    different_zip: Difference | None = None   # the same for the typed ZIP code (report_builder.with_other_zip)
    licenses: tuple[Fact, ...] = ()         # leg K1: the DBPR contractor licenses that name the company and are current and active, each citing its license. () when none
    sites: SitesOnCard | None = None        # leg N2: its locations on record. None when Datum holds none
    about: About | None = None              # what the company is, in one sentence. None when no record says it clearly
    # The reasons are Facts too. "ACTIVE" and "principal city on record is TAMPA, ..." are
    # statements about the company, and "name is similar (93/100)" is worked out from its name,
    # so each carries the company record's source address and fetch time (rule W1, and CLAUDE.md
    # rule 3: a derived value carries its inputs' provenance).

    @property
    def source(self) -> Fact:
        """The fact whose citation, address and fetch time stand for the line: the company's own record.

        The name, the place, the mark and every reason about the company have the same ones.
        One reason can be a statement of another record, the line about a trade name (leg
        F2), and it carries its own citation, address and fetch time. Whatever shows the
        reasons must show that one's source too: the terminal says it beside the line, and a
        card lists it with its own source, from trade_source.
        """
        return self.name


class AddressCandidate(Frozen):
    """One company on the list an address search shows. It has no match level: working rule S4 keeps the three levels for the name search."""

    document_number: str
    name: Fact                              # the legal name as filed
    address: Fact                           # the principal address as the state has it, so the reader can compare it with what was typed
    matched: tuple[Fact, ...] = ()          # what the search compared, as this record holds it: the fold's "why" group (Dec 17, 2026)
    here: tuple[SiteOnPage, ...] = ()       # leg N2: the locations on record that match the address too and that the company runs
    here_not_listed: str = ""               # how many more of them there are. "" when none

    @property
    def source(self) -> Fact:
        """The fact whose citation, address and fetch time stand for the whole line. Both facts here have the same ones."""
        return self.name


class Identification(Frozen):
    """How a company was picked, from the EXTRACTED fields and one number of the state's register. There is no field for the typed note (rule W6).

    A company is found by its NAME (a business name, a match level and the evidence behind
    it) or by its ADDRESS (a street, and no level and no business name: the note named none).
    The object refuses a mix of the two, so a report can never print a match level for a
    company that was found by its address.
    """

    found_by: Literal["name", "address"] = "name"
    business_name: str = ""                 # what the extraction step read as the business's name. Empty when found by address
    city: str = ""
    zip_code: str = ""                      # the typed ZIP code, five digits. "" when the note gave none. In a search by address it sorts the locations in the report, and picks which one of a location's ZIP codes on record is printed
    registration_zip_agrees: bool = False   # True when the registration of a trade name that fits gives that ZIP code. The report's caution may not deny it
    street: str = ""
    level: Level | None = None              # the match level of the name search. None when found by address
    name_fits: bool | None = None           # places.Fit of the card this company was picked from, and None when the terminal picked it: does a name fit,
    place_fits: bool | Literal["apart", "city", "area"] | None = None   # and does a place (None too when no place was typed, "apart" when only a location with another name is there). They say what matched on the report, in place of the level
    different: Difference | None = None     # the line of the card that says the typed street or city is not the one on record
    different_zip: Difference | None = None   # the line about the typed ZIP code. A report shows it also when the page said it once above its list
    name_not_found: str = ""                # the business name the extraction step read, when the name search listed nobody and the address was tried instead
    matched_at: SiteOnPage | None = None    # the location on record that decided one of the two, with its sources, when no record of the company's own did
    matched_by: Fact | None = None          # what a trade name's registration says, with its source, when its place is the one that matched
    evidence: tuple[str, ...] = ()
    tied_others: int = 0                    # how many OTHER companies matched equally well (rule W7)
    tied_on_list: bool = False              # True when tied_others counts only companies on the list, whatever the level (search.listed_only)
    found_by_registered_name: bool = True   # False when only the trade-name step brought the company back and its registered name lacks a typed word (leg F2). It picks the caution a report shows at the level Possible
    location: LocationInFront | None = None   # the location the card began with, or the one that was picked on an address page. None when the principal address came first
    trade_registration: str = ""            # the registration number of the trade name the search matched for this company, the one in its card's pill. "" when
                                            # none. A number of the state's register, never typed text: the report looks the name up among its own trade names

    @field_validator("tied_others")
    @classmethod
    def not_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("tied_others counts companies, so it cannot be below 0")
        return value

    @model_validator(mode="after")
    def one_kind_or_the_other(self) -> "Identification":
        if self.found_by == "name" and (not self.business_name or self.level is None):
            raise ValueError("a company found by its name needs the business name and a match level")
        if self.found_by == "address" and (not self.street or self.business_name or self.level is not None or self.evidence or self.trade_registration):
            raise ValueError("a company found by its address needs the street, and takes no business name, no match level, no evidence and no trade name")
        return self


class Extracted(Frozen):
    """What the extraction step read from a note, checked: its texts and a yes-or-no. The note itself is not here."""

    business_name: str
    city: str
    street: str
    is_specific: bool                       # False = the note names no business, so the search must ask and not answer
    zip_code: str = ""                      # the Florida ZIP code typed in the note, five digits. "" when there is none
    name_with_zip: str = ""                 # the business's name with that number in it, when the model read it so. It can be a part of the name: search.name_or_zip_code() looks
    unit: str = ""                          # the unit typed right behind the street, such as "#8". Only the locations on record are compared with it (places.sites_at)


class PayerAndSite(Frozen):
    """A note that names the business that pays and the job site, each part read as a note of its own (extract_two.py)."""

    payer: Extracted
    job_site: Extracted


def read_payer_and_site(reply: dict) -> PayerAndSite | None:
    """The two parts of a reply that has them, each checked by read_extracted(). None for the reply to any other note."""
    return PayerAndSite(payer=read_extracted(reply["payer"]), job_site=read_extracted(reply["job_site"])) if "payer" in reply else None


def read_extracted(reply: dict) -> Extracted:
    """Check the extraction step's reply and trim it. Any fault in the reply raises an error here, where the caller expects one.

    The reply comes from a model, so it is checked like any outside input: a missing field,
    a number where a text belongs, or a text where True or False belongs is an error. A city
    or a street the reply leaves empty (or sends as nothing at all) is an empty text. Spaces
    around a value are removed, so a city of three spaces is no city. The ZIP code, the
    name with it, and the unit are not the model's: extract.py adds them, and a reply without them has none.
    """
    return Extracted(
        business_name=reply["business_name"].strip(),
        city=(reply["city"] or "").strip(),
        street=(reply["street"] or "").strip(),
        is_specific=reply["is_specific"],
        zip_code=reply.get("zip_code", ""),
        name_with_zip=reply.get("name_with_zip", ""),
        unit=reply.get("unit", ""),
    )


class Glance(Frozen):
    """One of the rows that open a report's page (decision d46): what one source holds, and the day its data runs through."""

    label: str
    fact: Fact                              # the answer. One that counts records carries the oldest fetch time among them
    detail: Fact | None = None              # a smaller line under it
    as_of: date | None                      # None when the source is not among the ones a report may call checked


class Report(Frozen):
    """Everything one report page shows. Both the terminal and the web app lay out this object and add no sentence of their own."""

    document_number: str
    built_on: date                          # the day the report was built
    name: str                               # the legal name, for the title
    headline: tuple[Fact, Fact]             # the summary's first two sentences (rule S9): the status as of the published date, and the entity
                                            # type with the year on record. Each is a Fact, built from the same values as the rows below
    company: tuple[tuple[str, Fact], ...]   # the company's own record: (label, fact) rows in display order
    head_street: Fact | None = None         # the street under the title, from the record's two address lines (report_builder.street_for_head). None when it has none, or only
    # lines that a card would not show either: a care-of mark or no digit. The address row of the table below shows both lines whole.
    head_place: Fact | None = None          # the city and state under it, shown also when the street is not (question Q140). None when the record has no principal city
    # The pill of a shortlist card, at the head of the page too (Dec 18, 2026). It is one of `trade_names` below, the one the
    # search matched, so its source stands on the same page; None when the report was not opened from such a card or its own list does not hold that registration.
    head_trade_name: TradeNameFact | None = None
    location: LocationInFront | None = None   # Identification.location. It stands above the principal address, as on the card, and its name is the pill when there is no trade name
    glance: tuple[Glance, ...] = ()         # the page's first rows. The terminal prints `headline` and `summary` in their place
    glance_not_checked: str = ""            # the row under them. It is about Datum and not about the company, so it is no Fact
    company_source: Fact                    # the line that cites the company record as a whole
    flags: tuple[Flag, ...]                 # the company-record flags first, then the linked records, newest first
    sources_checked: tuple[Fact, ...]       # one line per source whose flags may be shown (rule W5)
    sources_not_checked: tuple[str, ...]    # what Datum did not look at, so that nobody reads silence as "nothing found"
    identification: Fact                    # the line that says how this company was picked (rules W6 and W7). It restates
                                            # the company's status and city as evidence, so it is a Fact with the company record's source
    different: Difference | None = None     # the typed address beside the one on record, from the card that led here
    different_zip: Difference | None = None   # the line about the typed ZIP code
    caution: str                            # one of wording.MATCH_CAUTIONS, unless the name and the place both matched or the very name was typed with no place.
                                            # In the terminal wording.possible_caution(...) for a company picked at the level Possible. Otherwise empty
    # The page folds the end of some lines into a closed <details> element (Dec 17, 2026). These two fields name that end, and
    # the whole line stays in the Fact above, so the terminal and a saved report print every word as before.
    sources_checked_more: tuple[str, ...]   # for each source checked, in the same order, the note its line ends with. "" when it has none
    identification_more: str                # the sentence the identification line ends with that states the rule of the search. "" when none
    # A page shows the folded rule of an address search as bulleted groups (Dec 17, 2026): wording.address_rule_groups()
    # and, for GROUP_WHY, what the search compared as this company's record holds it. Both empty unless found by address.
    identification_groups: tuple[tuple[str, tuple[str, ...]], ...] = ()
    identification_matched: tuple[Fact, ...] = ()
    matched_at: SiteOnPage | None = None    # Identification.matched_at and matched_by, shown right under the identification line
    matched_by: Fact | None = None
    sites: SitesInReport | None = None      # the company's locations on record. The web app adds them, and the terminal's report has none
    about: About | None = None              # what the company is, as on a card. The web app adds it too
    trade_names: tuple[TradeNameFact, ...] = ()   # leg J1: the names the company is registered to trade under, each citing its registration
    licenses: tuple[Fact, ...] = ()         # leg K1: the DBPR contractor licenses that name the company and are current and active in DBPR's file. () when none

    @field_validator("sources_checked")
    @classmethod
    def at_least_one_source(cls, value: tuple[Fact, ...]) -> tuple[Fact, ...]:
        if not value:                       # a report whose summary speaks of "the sources checked" must have checked one
            raise ValueError("a report needs at least one source checked: with none, it has nothing to say")
        return value

    @model_validator(mode="after")
    def the_folded_parts_are_the_ends_of_their_lines(self) -> "Report":
        # The page shows a line up to its folded end and the end inside the fold. If the end were not the line's own end,
        # a word could be shown twice or not at all, so a report whose parts do not fit together is refused.
        if len(self.sources_checked_more) != len(self.sources_checked):
            raise ValueError("each source checked needs its folded note, empty when it has none")
        for fact, more in zip(self.sources_checked, self.sources_checked_more):
            if not fact.text.startswith(fact.citation + ": ") or not fact.text.rstrip().endswith(more):
                raise ValueError("a source's line must begin with its name and end with its folded note")
        if not self.identification.text.endswith(self.identification_more):
            raise ValueError("the identification line must end with its folded sentence")
        return self

    @property
    def checked_lines(self) -> tuple[tuple[Fact, str, str], ...]:
        """Each source checked as the page lays it out: its Fact, the words between its name and its note, and the note."""
        return tuple(
            (fact, fact.text.rstrip()[len(fact.citation):len(fact.text.rstrip()) - len(more)].rstrip(), more)
            for fact, more in zip(self.sources_checked, self.sources_checked_more)
        )

    @property
    def trade_names_in_view(self) -> tuple[TradeNameFact, ...]:
        return self.trade_names[:MOST_TRADE_NAMES]

    @property
    def trade_names_in_fold(self) -> tuple[TradeNameFact, ...]:
        return self.trade_names[MOST_TRADE_NAMES:]

    @property
    def identification_line(self) -> str:
        """The identification line up to its folded sentence: what was typed and how the company was found."""
        return self.identification.text[:len(self.identification.text) - len(self.identification_more)].rstrip()

    # The next three are not fields. They are worked out from the fields above each time they
    # are read, so no code path can store a summary that disagrees with the flags (rule W2).

    @property
    def summary(self) -> str:
        """The summary line. It counts the flags this report shows, closed federal liens aside, and gives those a sentence of their own (questions Q36 and Q101)."""
        closed = sum(flag.is_closed_lien for flag in self.flags)
        return wording.summary_line(len(self.flags) - closed, len(self.sources_checked), closed)

    @property
    def confirmed_only(self) -> str:
        """The sentence every report carries, flags or no flags (rule W4)."""
        return wording.CONFIRMED_ONLY

    @property
    def disclaimer(self) -> str:
        return wording.DISCLAIMER
