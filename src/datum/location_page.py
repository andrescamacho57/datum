"""location_page.py: which companies the page of one location shows (decision d70).

    a row of the box above the list ──▶ companies_for() ──▶ the location's own company, one that uses the brand at its address, or those of the brand's other locations

A contractor who taps a shop wants to know two things: which shop it is, and which company is behind
it. The record of the shop can name the brand's head company while a local company runs it, or name
nobody. So the page shows every company that a record ties to this very address, and it says for
each one what that record is. When several companies that use the brand gave this address, it is
often an office and the address tells nothing, so the page says that and names none of them for it.
Only when there is none does it show the companies on the record of the brand's other locations near
by, and then it says that this record settles nothing.
"""

import re
from dataclasses import dataclass
from typing import NamedTuple

from datum.brand_box import BrandBox
from datum.chain_box import at_one_address, spelled
from datum.places import Found, Site, principal_lines
from datum.search import Candidate, Company, name_key, typed_words

MOST_COMPANIES = 3                          # how many companies one page shows. Each costs the reads of a report


@dataclass(frozen=True)
class ShownCompany:
    """One company on the page of a location, and what ties it to the page."""

    candidate: Candidate
    tie: str                                # "record": the location's own record names it. "address": it gave the state this address. "brand": it is on the record of another location
    site: Site | None = None                # for "brand", that other location
    line: "Line | None" = None              # for "address", the line of its principal address that is this one


class Line(NamedTuple):
    """One line of a company's principal address, with the fields that at_one_address() reads."""

    street: str
    city: str | None
    zip5: str | None


def uses_the_brand(candidate: Candidate, brand: str) -> bool:
    """True when its registered name or its active trade name begins with the typed words: CHICK-FIL-A MARSH LANDING PKWY does, and the landlord of the building doesn't.

    Both names are read as typed ones, so AND, THE and apostrophes tell nothing apart.
    """
    def words(name: str) -> list[str]:
        return typed_words(name_key(re.sub("['\u2019]", "", name)))

    typed = words(brand)
    names = (candidate.company.entity_name, candidate.trade_name.trade_name if candidate.trade_name else "")
    return bool(typed) and any(words(name)[:len(typed)] == typed or spelled(name) == spelled(brand) for name in names if name)


def gave_the_address(company: Company, site: Site) -> Line | None:
    """The line of its principal address that is this location's, or None. The page says so to a reader, so it has to be in Florida, and the ZIP code or the town has to agree.

    Another ZIP code in the same town doesn't tell two addresses apart: on record it is mostly a
    typing error or the ZIP code of a post office box. The page then shows the company's own.
    """
    zip5 = (company.principal_zip or "")[:5]
    lines = [Line(street, company.principal_city, zip5) for street in principal_lines(company)]
    if company.principal_state != "FL":
        return None
    return next((line for line in lines for record in site.records
                 if at_one_address(line, record) and (zip5 and zip5 == record.zip5 or company.principal_city and record.city)), None)


def companies_for(site: Site, box: BrandBox, found: Found) -> tuple[list[ShownCompany], bool]:
    """The companies of one location of the box, a local one that uses the brand first. Those of other locations only when nothing ties a company to this address.

    The second value is True when several companies that use the brand gave this address, beside the one on the location's record, so that it says nothing about any of them.
    """
    own = site.document_number
    here = [ShownCompany(candidate, "address", line=line) for candidate in found.pool
            if candidate.company.document_number != own and candidate.company.status_code == "A" and uses_the_brand(candidate, box.name) and (line := gave_the_address(candidate.company, site))]
    several = len(here) > 1
    shown = [] if several else here
    if own:
        shown.append(ShownCompany(box.companies[own], "record"))
    if shown:
        return shown, several
    others: dict[str, Site] = {}
    for other in box.shops:                 # in the order of the box, so each company stands beside its first location there
        if other.document_number:
            others.setdefault(other.document_number, other)
    return [ShownCompany(box.companies[number], "brand", other) for number, other in list(others.items())[:MOST_COMPANIES]], several
