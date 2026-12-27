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

from dataclasses import dataclass
from typing import NamedTuple

from datum.brand_box import BrandBox
from datum.chain_box import at_one_address
from datum.places import Found, Sign, Site, principal_lines
from datum.search import Candidate, name_key

MOST_COMPANIES = 3                          # how many companies one page shows. Each costs the reads of a report


@dataclass(frozen=True)
class ShownCompany:
    """One company on the page of a location, and what ties it to the page."""

    candidate: Candidate
    tie: str                                # "record": the location's own record names it. "address": it gave the state this address. "brand": it is on the record of another location
    site: Site | None = None                # for "brand", that other location


class Line(NamedTuple):
    """One line of a company's principal address, with the fields that at_one_address() reads."""

    street: str
    city: str | None
    zip5: str | None


def uses_the_brand(candidate: Candidate, words: tuple[str, ...]) -> bool:
    """True when its registered name or its active trade name begins with the typed words: CHICK-FIL-A MARSH LANDING PKWY does, and the landlord of the building doesn't."""
    names = (candidate.company.entity_name, candidate.trade_name.trade_name if candidate.trade_name else "")
    return bool(words) and any(tuple(name_key(name.replace("'", "")).split()[:len(words)]) == words for name in names)


def companies_for(site: Site, box: BrandBox, found: Found) -> tuple[list[ShownCompany], bool]:
    """The companies of one location of the box, a local one that uses the brand first. Those of other locations only when nothing ties a company to this address.

    The second value is True when several companies that use the brand gave this address, so that it says nothing about any of them.
    """
    words = Sign.read(box.name).words
    own = site.document_number

    def is_at_the_address(candidate: Candidate) -> bool:
        company = candidate.company
        lines = [Line(street, company.principal_city, (company.principal_zip or "")[:5]) for street in principal_lines(company)]
        return any(at_one_address(line, record) for line in lines for record in site.records)

    local = [ShownCompany(candidate, "address") for candidate in found.pool
             if candidate.company.document_number != own and candidate.company.status_code == "A" and uses_the_brand(candidate, words) and is_at_the_address(candidate)]
    several = len(local) > 1
    shown = [] if several else local
    if own:
        shown.append(ShownCompany(box.companies[own], "record"))
    if shown:
        return shown, several
    others: dict[str, Site] = {}
    for other in box.shops:                 # in the order of the box, so each company stands beside its first location there
        if other.document_number:
            others.setdefault(other.document_number, other)
    return [ShownCompany(box.companies[number], "brand", other) for number, other in list(others.items())[:MOST_COMPANIES]], several
