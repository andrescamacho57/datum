"""last_step.py: how the name search's last step joins the app's search.

    the list from before ──▶ places.with_sites() ──▶ put_in_order() ──▶ places.fitting_first() ──▶ the page
                                                         ▲
                                            name_ranking.py finds, measures and orders names

name_ranking.py knows names, places and numbers. This module turns its answer back into the
companies a page shows. A company that only this step found gets its own full record, and the
trade name that brought it here with the record of that registration, so that every card
cites its sources as before (CLAUDE.md rule 3). Labels and reasons are worked out by
places.what_fits(), which this step doesn't touch. places.fitting_first() then lets the
companies that fit name and place into the few a page shows, and the page groups those by
the labels it prints (places.label_group).

The page can do without the step. When a table is missing or a question takes too long, the
app goes on with the list from before (web.app).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from datum.name_lookup import core_key
from datum.name_ranking import FROM_BEFORE, NameLookup, Typed, Weighed, in_order, is_one_of, nobody_active_has, read_fields, row_of, short, weigh, written_as
from datum.places import Found, Sign, what_fits
from datum.search import Candidate, Company, TradeName, rank, street_parts

HOLDS_ENOUGH, LETTERS_ENOUGH = 0.6, 0.75                    # a company the search before didn't find joins the list from here on: this much of the typed words, or of the letters
A_LETTER_OFF = 0.85                                         # of the letters: one slip in a name of seven letters or more
TRADES = "tmc"                                              # the kinds of rows that a trade name's registration makes: its name with the owner's address, its mailing address and its county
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
    weighed = weigh(lookup, typed, [row_of(candidate.company) for candidate in pool[:FROM_BEFORE]], before)
    known = {candidate.company.document_number: candidate for candidate in pool}
    # With a typed house number and nobody found by the name so far, the page can still show who is at that address.
    address_left = not pool and bool(street_parts(typed.street)[0])
    # Every name is judged before one is chosen for its company, so that an unrelated name at the typed address can't speak for a company that has the typed one too.
    weighed = [one for one in weighed if one.row.document_number in known or close_enough(one) and (not address_left or better_than_the_address(one))]
    ranked = in_order(weighed)
    new = [one.row.document_number for one in ranked if one.row.document_number not in known]
    full = {company.document_number: company for company in companies(new)} if new else {}

    # A company can hold several trade names, and a card has room for one. Three can matter: the one that brought it here, the one it had, and its best one in the typed place.
    in_place = {one.row.document_number: one.row for one in in_order([one for one in weighed if one.row.source in TRADES and one.here])}
    named = {one.row.document_number: one.row for one in in_order([one for one in weighed if close_enough(one)])}
    rows = {(number := one.row.document_number): [named.get(number, one.row), in_place.get(number, one.row)] for one in ranked}
    registrations = sorted({(row.document_number, row.record_id) for both in rows.values() for row in both if row.source in TRADES})
    trades = {(trade.document_number, trade.registration_number): trade for trade in lookup.trade_names(registrations)} if registrations else {}

    def judged(company: Company, trade: TradeName | None) -> Candidate:
        found, = rank([] if trade else [company], business_name, city, limit=None, trade_names=[(company, trade)] if trade else [], zip_code=zip_code)
        return found

    def card_of(number: str) -> Candidate | None:
        """The company with the trade name under which its card agrees with the most of what was typed, by the function that writes the card's label. None when its record is gone since the lookup tables were built."""
        held_before, company = known.get(number), known[number].company if number in known else full.get(number)
        if company is None or held_before and held_before.every_word:       # its registered name says it all
            return held_before
        found_by, here = rows[number]
        own = held_before or (judged(company, None) if found_by.source not in TRADES else None)
        by_trade, in_the_place = (judged(company, trade) if (trade := trades.get((number, row.record_id))) else None for row in (found_by, here))
        # A trade name takes the place of the names the card has only when it is as near to the typed one, and its place counts only when it holds every typed word (rules P6 and P7):
        # HARBOR CAFE may not stand on a card for "Quil Fern" because it is the one registered in the typed ZIP code.
        if by_trade and own and not (by_trade.trade_every_word or by_trade.trade_similarity >= max(own.similarity, own.trade_similarity)):
            by_trade = None
        if in_the_place and not in_the_place.trade_every_word:
            in_the_place = None

        def agrees(one: Candidate) -> tuple:
            fit = what_fits(Found([one]), business_name, city, zip_code, typed.street)[number]
            return fit.both, fit.name
        best = max((one for one in (by_trade, own, in_the_place) if one), key=agrees, default=None)     # the first of equals stays
        # Its card may not say that its registered name was found when another name was.
        return best and replace(best, found_by_registered_name=held_before.found_by_registered_name if held_before else found_by.source == "r" or best.every_word)

    listed = known | {number: card for number in rows if (card := card_of(number))}
    order = [one.row.document_number for one in ranked]
    order += [number for number in before if number not in set(order)]
    return Reordered([listed[number] for number in order if number in listed], {one.row.document_number: one.row.record_id for one in ranked if one.row.source == "p" and one.row.record_id and one.row.document_number not in known})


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


def on_a_location(found: Found, business_name: str) -> bool:
    """True when a location on record goes by the typed name, a store number aside, and its company is active or not settled. Also when that can't be known, because not every location by the name was read."""
    def sorted_words(words) -> list[str]:
        return sorted(short(word) for word in words)
    words, spellings = Sign.read(business_name).words, written_as(" ".join(Sign.read(business_name).words))
    if spellings is None or not found.all_named:
        return True
    closed = {candidate.company.document_number for candidate in found.pool if candidate.company.status_code == "I"}
    sites = [*found.without_a_company, *(site for number, named in found.by_name.items() if number not in closed for site in named)]
    return any(is_one_of(record.name_key, spellings) or sorted_words(record.name_key.split()) == sorted_words(words) for site in sites for record in site.records)


def only_closed_companies_have(search_backend, read, business_name: str, city: str, zip_code: str, found: Found, listed: Sequence[Candidate]) -> bool:
    """True when the companies on the list with exactly the typed name are all inactive, there is one at least, and no active company of the whole register has the name (question Q125).

    False without the lookup tables, and when a location goes by the name or the locations can't be read: a business may be trading under it then.
    """
    lookup = getattr(search_backend, "name_lookup", None)
    named = {candidate.company.status_code for candidate in listed if core_key(candidate.company.entity_name) == core_key(business_name)}
    if lookup is None or named != {"I"} or on_a_location(found, business_name):     # a company with no status on record is a doubt too
        return False
    with lookup.conn.transaction():                         # a savepoint, as in last_step()
        return nobody_active_has(lookup, read_fields(lookup, business_name, city, zip_code, read.street, read.name_with_zip), business_name)
