"""last_step.py: how the name search's last step joins the app's search.

    the list from before ──▶ places.with_sites() ──▶ put_in_order() ──▶ places.fitting_first() ──▶ the page
                                                         ▲
                                            name_ranking.py finds, measures and orders names

name_ranking.py knows names, places and numbers. This module turns its answer back into the
companies a page shows. A company that only this step found gets its own full record, and the
trade name that brought it here with the record of that registration, so that every card
cites its sources as before (CLAUDE.md rule 3). Labels and reasons are worked out by
places.what_fits(), which this step doesn't touch. places.fitting_first() then lets the
companies into the few a page shows that fit name and place, and the page puts those in
front by the labels it prints (places.comes_first).

The page can do without the step. When a table is missing or a question takes too long, the
app goes on with the list from before (web.app).
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from datum.name_ranking import FROM_BEFORE, NameLookup, Typed, Weighed, in_order, read_fields, row_of, weigh
from datum.search import SHORTLIST_SIZE, Candidate, Company, TradeName, rank, street_parts

HOLDS_ENOUGH, LETTERS_ENOUGH = 0.6, 0.75                    # a company the search before didn't find joins the list from here on: this much of the typed words, or of the letters
A_LETTER_OFF = 0.85                                         # of the letters: one slip in a name of seven letters or more
LAST_STEP_SECONDS = 12.0                                    # after this much of a search's time the page goes on with the list from before (web.app)


@dataclass(frozen=True)
class Reordered:
    """What the step hands back to places.with_sites()."""

    pool: list[Candidate]
    by_location: dict[str, str] = field(default_factory=dict)   # for a company that only this step found, by the name of a location: that location's place_id. The others keep their nearest location first


def close_enough(one: Weighed) -> bool:
    """True when a name that was found only here is near enough to the typed one to be listed. In a small town even the nearest name can be a stranger.

    The typed name alone is judged, without the town or the street that a reading can put into
    it: PONTE VEDRA BEACH REALTY holds most of "Zorblat Ponte Vedra Beach" and nothing of Zorblat.
    And it has to hold something of the rarest typed word, because a name can carry more than a
    town: "Zorblat St Johns Town Center". The lines were drawn on 6,300 test notes. The right
    company came among the first five and was found only here 451 times, and 6 of those fall
    under them.
    """
    name = one.without_town or one.own
    return name.letters >= A_LETTER_OFF or name.rarest > 0 and (name.letters >= LETTERS_ENOUGH or name.words >= HOLDS_ENOUGH)


def better_than_the_address(one: Weighed) -> bool:
    """True when a company answers a note with a street address better than the page of that address does: it stands at the typed address, or its name in the typed place is a letter off.

    That page is what a name nobody has leads to (question Q153), and a stranger with a somewhat
    similar name in the same city may not take its place.
    """
    at_the_address = one.measures["house"] and not (one.measures["zipmiss"] or one.measures["citymiss"])
    return bool(at_the_address) or one.in_typed_place and (one.without_town or one.own).letters >= A_LETTER_OFF


def put_in_order(lookup: NameLookup, companies: Callable[[list[str]], list[Company]], pool: list[Candidate], typed: Typed, business_name: str, city: str = "", zip_code: str = "") -> Reordered:
    """The list from before in its new order, with the companies that only this step found.

    `typed` is what the model read. `business_name` and `zip_code` are what the page says it
    searched for, once it is settled whether a number belongs to the name (search.name_or_zip_code).
    The cards are judged by those.
    """
    before = [candidate.company.document_number for candidate in pool]
    ranked = in_order(weigh(lookup, typed, [row_of(candidate.company) for candidate in pool[:FROM_BEFORE]], before))
    known = {candidate.company.document_number: candidate for candidate in pool}
    # With a typed house number and nobody found by the name so far, the page can still show who is at that address.
    address_left = not pool and bool(street_parts(typed.street)[0])
    ranked = [one for one in ranked if one.row.document_number in known or close_enough(one) and (not address_left or better_than_the_address(one))]
    top = ranked[:SHORTLIST_SIZE]
    new = [one.row for one in ranked if one.row.document_number not in known]

    # A company can hold several trade names. The card of one that is shown carries the name that brought it here.
    carried = [one.row for one in top if one.row.source in "tmc" and one.row.document_number in known and not known[one.row.document_number].every_word]
    registrations = {(row.document_number, row.record_id) for row in [*new, *carried] if row.source in "tmc"}
    trades = {trade.document_number: trade for trade in lookup.trade_names(sorted(registrations))} if registrations else {}
    full = {company.document_number: company for company in companies([row.document_number for row in new])} if new else {}

    def judged(company: Company, trade: TradeName | None) -> Candidate:
        found, = rank([] if trade else [company], business_name, city, limit=None, trade_names=[(company, trade)] if trade else [], zip_code=zip_code)
        return found

    listed = dict(known)
    for row in new:
        company, trade = full.get(row.document_number), trades.get(row.document_number)
        if company is None or row.source in "tmc" and trade is None:   # its record is gone since the lookup table was built
            continue
        found = judged(company, trade)
        listed[row.document_number] = found if row.source != "p" or found.every_word else replace(found, found_by_registered_name=False)   # its card may not say that its registered name was found
    for row in carried:
        trade, held_before = trades.get(row.document_number), known[row.document_number]
        if trade and (held_before.trade_name is None or trade.registration_number != held_before.trade_name.registration_number):
            found = replace(judged(held_before.company, trade), found_by_registered_name=held_before.found_by_registered_name)
            if found.trade_every_word or not held_before.trade_every_word:     # never a name that agrees with less than the one the card has
                listed[row.document_number] = found

    order = [one.row.document_number for one in ranked]
    order += [number for number in before if number not in set(order)]
    return Reordered([listed[number] for number in order if number in listed], {one.row.document_number: one.row.record_id for one in top if one.row.source == "p" and one.row.record_id and one.row.document_number not in known})


def last_step(search_backend, places_backend, read, business_name: str, city: str = "", zip_code: str = "") -> Callable[[list[Candidate]], Reordered] | None:
    """The step as places.with_sites() asks for it, or None when the backend has no lookup tables. `read` holds the fields the model returned."""
    lookup = getattr(search_backend, "name_lookup", None)
    if lookup is None:
        return None

    def reorder(pool: list[Candidate]) -> Reordered:
        with lookup.conn.transaction():                     # a savepoint: when a question fails, the connection can still answer the ones after it
            typed = read_fields(lookup, read.business_name, read.city, read.zip_code, read.street, read.name_with_zip)
            return put_in_order(lookup, places_backend.companies, pool, typed, business_name, city, zip_code)
    return reorder
