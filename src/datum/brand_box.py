"""brand_box.py: the box above the list for a brand whose locations near the typed place belong to other companies than the list begins with (decision d69).

    Found ──▶ brand_box() ──▶ the locations called V PIZZA in or near 32259, each with the company of its own record

A contractor who types a brand and a ZIP code knows the shop and not the company behind it.
When several companies run the brand's shops, or when a company that only registered the name
stands first, the list alone doesn't show which row is the shop. The box shows the shops, and
each one opens the report of its company. The list under it keeps its order, and the company it
begins with has a row in the box too, because it can be the right one without a location on record.

Two larger forms, a page of shops in place of the list, were dropped on Dec 27, 2026: they
guessed a shop's company from equal addresses, and hid companies that the list had found. So a
company stands here for one reason only: a record of that very location is linked to it.
"""

from dataclasses import dataclass
from itertools import chain as together

from datum.chain_box import at_one_address, spelled
from datum.places import Found, Sign, Site
from datum.search import Candidate


@dataclass(frozen=True)
class BrandBox:
    """What the box shows."""

    name: str                                               # the brand as it was typed
    shops: tuple[Site, ...]                                 # in or near the typed place, by exactly that name or by a longer one of a company that is registered to trade under it
    companies: dict[str, Candidate]                         # the company of each location that has one, by document number
    first: Candidate                                        # the company the list begins with, which the page never hides behind the box


def brand_box(found: Found, business_name: str, zip_code: str, street: str, first: Candidate, alone: bool) -> BrandBox | None:
    """The box, or None when the list answers better.

    `first` is the company the list begins with, and `alone` is True when it is the only one whose name and place both match.
    """
    sign = Sign.read(business_name)
    if street.strip() or sign.number or not found.measured_from or zip_code and found.measured_from != zip_code or not found.all_named:
        return None
    typed = spelled(business_name)
    # A location of V PIZZA MANDARIN LLC is a V Pizza when that company is registered to trade as V PIZZA. Its gas station is none, because its name begins otherwise.
    brand = {candidate.company.document_number for candidate in found.pool if candidate.trade_name and spelled(candidate.trade_name.trade_name) == typed}
    named = [site for site in together(*found.by_name.values(), found.without_a_company)
             if site.near                           # in the typed ZIP code or within 25 miles of it, or in the typed city when no ZIP code was typed
             and (site.document_number in brand and any(record.name_key.split()[:len(sign.words)] == [*sign.words] for record in site.records)
                  or any(typed in (spelled(record.place_name), spelled(record.name_key)) for record in site.records))]
    settled = [site for site in named if site.document_number]
    # A record without a company may be of a shop that another record names one for, also under another name. Only the records that the search read can tell.
    known = [site for site in together(*found.by_name.values(), *found.sites.values(), *found.unlisted.values()) if site.document_number]
    shops = [site for site in named if site.document_number or not any(at_one_address(one, other) for near in known for one in site.records for other in near.records)]
    owners = {site.document_number for site in settled}
    companies = {candidate.company.document_number: candidate for candidate in found.pool if candidate.company.document_number in owners}
    if len(settled) < 2 or owners - companies.keys():        # one location is no choice, and a company that the search didn't read can't be named, while a row may not say that there is none
        return None
    number = first.company.document_number
    of_first = sum(site.document_number == number for site in shops)
    if alone and of_first or spelled(first.company.entity_name) == typed:
        return None                                         # the list begins with the one that was meant
    if owners == {number} or of_first * 2 > len(shops):      # a chain that one company runs: its card lists its locations (decision d66)
        return None
    # The typed ZIP code first. Then the rows that open a report, because a row that names no company answers nothing.
    shops.sort(key=lambda site: (not any(zip_code and record.zip5 == zip_code for record in site.records), not site.document_number, site.miles is None, site.miles or 0, site.records[0].street, site.records[0].place_id))
    return BrandBox(business_name, tuple(shops), companies, first)
