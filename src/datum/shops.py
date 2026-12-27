"""shops.py: the list of shops for a brand that several companies run (decision d67).

    Found ──▶ shop_list() ──▶ Shops ──▶ shops_for_page() ──▶ ShopsOnPage ──▶ shops.html

A contractor who types a brand and a ZIP code knows the shop and not the company. When the
shops near that place belong to several companies, or to companies nobody could settle, a list
of companies puts an office or a home beside a shop, and nobody can see which row is theirs.
So the page asks which shop is meant, one row for each address, and names the company in the
row. Companies that use the name and have no shop near stand below, apart.

It changes no match. A company stands in a row for one of two reasons, and the row's words tell
them apart: a record of the shop has a CONFIRMED link to it, or it uses the brand's name and
the state has this address as its principal address.

shop_list() gives None when a list of companies answers better, and the page stays as it was:
  - no ZIP code or city was typed, or Datum has no position for it
  - a street or a store's number was typed, which says more than the brand
  - fewer than two addresses by that name are near
  - one company runs all of them, or three and more than half: that is a chain, and its card lists its stores (d66)
  - they are no brand: most have more in their name than the typed words, and they are not one kind
    of business. A hundred unlike companies begin with FIRST COAST
  - the company that the list of companies shows first has no shop near, or one of those whose name
    and place both match has none (best_first). Otherwise its shop is the first row
  - one company fits the name and the place best (`alone`), unless it only looks that way: shops or
    restaurants by the name are near, no store or restaurant near is on record for it, and its registered name is not the typed one.
    LUCKY LANE, INC. registered a Chick-fil-A name from an office in the typed ZIP code, five shops are around it
"""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from functools import partial

from datum import wording
from datum.descriptions import kind_of, often_right
from datum.models import Candidate as Card
from datum.models import CompanyOfShop, CompanyWithoutShop, Fact, ShopOnPage, ShopsOnPage
from datum.places import (
    CHAIN_SITES, NEAR_MILES, AtAddress, Fit, Found, Place, PlacesBackend, Sign, Site, TaxRecord, miles_between, on_typed_street, sites_at, split_unit, unit_key,
)
from datum.report_builder import by_address, one_address, place_fact, shown_zip, site_for_page
from datum.search import Candidate, city_key, name_key, rank, typed_words

SHOPS_OPEN = 5                              # how many shops stand in view. A phone shows five and what comes after them
MOST_SHOPS = 25                             # how many more one fold lists
MOST_FARTHER = 10                           # shops outside the reach of the typed place are listed only when they are this few: a chain has hundreds
COMPANIES_OPEN = 3                          # how many companies without a shop near stand in view
MOST_COMPANIES = 5                          # and how many are listed in all. Each shows a street that can be a home, and one search by name shows five of those at most (question Q140)
MOST_ADDRESSES_ASKED = 10                   # for how many companies the address they gave the state is looked up among the records
SHOP_CODES = ("44", "45", "722")            # NAICS, the standard list of kinds of business: stores, and places that serve food and drink. Anything else is a "location"


@dataclass(frozen=True)
class Shop:
    """One address by the brand's name, and the companies on record for it."""

    sites: tuple[Site, ...]                 # more than one when two records of the address could not be put together
    miles: float | None = None              # from the middle of the typed ZIP code or city to the middle of this one's ZIP code: for the order only
    on_its_record: tuple[str, ...] = ()     # the document numbers that a record of the shop is linked to
    at_its_address: tuple[str, ...] = ()    # those of companies that use the name and gave the state this address
    kind: str = ""                          # "a pizza restaurant". "" when no record says it clearly
    first: str = ""                         # the one of them to name first, when the search puts it first (best_first)
    zip5: str = ""                          # the ZIP code its company gave the state with this street, when no record of the shop has one. It measures the distance and is never shown

    @property
    def companies(self) -> tuple[str, ...]:
        return tuple(sorted(self.on_its_record + self.at_its_address, key=lambda number: number != self.first))


@dataclass(frozen=True)
class Shops:
    """What the page lists, before it is put in words."""

    near: tuple[Shop, ...]                  # in and near the typed place, as many as the page shows
    farther: tuple[Shop, ...]               # the few others with the name, when nothing near is left to list
    without: tuple[Candidate, ...]          # companies that use the name and have no shop in a row
    without_open: int                       # how many of those stand in view
    all_without: bool                       # False when there are more of them than are listed
    companies: dict[str, Candidate] = field(default_factory=dict)   # everybody in a row or below, by document number
    are_shops: bool = False                 # whether "shop" fits what is listed
    not_shown: int = 0                      # how many more are near
    all_read: bool = True                   # False when there are more records by the name than were read, so nothing may be counted
    all_farther: bool = True                # False when a shop in `farther` has no distance, or a shorter one than a row above
    best_moved_up: bool = False             # True when the first row is there for its company and not for its distance (best_first)
    all_placed: bool = True                 # False when some shop near has no distance. The page then says nothing of the order


def words_of(name: str) -> tuple[str, ...]:
    """The words of a company's name without its legal ending, for a comparison with the brand's."""
    return tuple(typed_words(name_key(name.replace("'", "").replace("\u2019", ""))))


def begins_with(name: str, words: tuple[str, ...]) -> bool:
    """Whether a name begins with the brand: V PIZZA MANDARIN does, for V PIZZA. BRIGHT SMILE DENTAL is no shop of SMILE DENTAL."""
    return words_of(name)[:len(words)] == words


def within_reach(site: Site) -> bool:
    """In the typed place, or within the 25 miles that count as near it. Site.near says that of a ZIP code only: beside a typed city it leaves out the next town."""
    return site.near or site.miles is not None and site.miles <= NEAR_MILES


def by_the_brand(site: Site, sign: Sign) -> bool:
    return any(sign.fit(record) == 0 and tuple(typed_words(record.name_key)[:len(sign.words)]) == sign.words for record in site.records)


def uses_the_name(candidate: Candidate, words: tuple[str, ...]) -> bool:
    """Whether its registered name begins with the brand, or an active trade name of it does."""
    return begins_with(candidate.company.entity_name, words) or candidate.trade_name is not None and begins_with(candidate.trade_name.trade_name, words)


def is_at(candidate: Candidate, record: Place) -> bool:
    """Whether the company gave the state the address of this record."""
    company = candidate.company
    zip5 = (company.principal_zip or "")[:5]
    same_place = zip5 == record.zip5 if zip5 and record.zip5 else city_key(company.principal_city or "") == city_key(record.city or "") != ""
    return same_place and bool(on_typed_street([record.street], company.principal_address_1 or ""))


def unit_of(candidate: Candidate, second_line: Callable[[str], str | None]) -> str:
    """The unit a company gave the state with its address, on either line. "" when it gave none."""
    company = candidate.company
    return split_unit(company.principal_address_1 or "")[1] or split_unit(f"1 {second_line(company.document_number) or ''}")[1]


def stands_at(candidate: Candidate, records: list[Place], second_line: Callable[[str], str | None]) -> bool:
    """Whether the company gave the state the address of these records. An office in suite 900 is not the shop in unit 120, so the units are compared when both sides have one."""
    if not any(is_at(candidate, record) for record in records):
        return False
    units = {unit_key(record.unit) for record in records if record.unit}
    return not units or not (unit := unit_of(candidate, second_line)) or unit_key(unit) in units


def shops_of(sites: Iterable[Site]) -> list[Shop]:
    """One Shop for each address, in the order the sites come in."""
    sites = list(sites)
    return [Shop(together, on_its_record=tuple(dict.fromkeys(site.document_number for site in together if site.document_number)))
            for first in by_address(sites) if (together := tuple(site for site in sites if one_address(first.records[0], site.records[0])))]


def codes_of(backend: PlacesBackend, shops: Iterable[Shop]) -> dict[str, TaxRecord]:
    """The tax records of these shops that say what kind of business it is, by their place_id."""
    names = sorted({record.name_key for shop in shops for site in shop.sites for record in site.records if record.source == "tax_roll"})
    return {record.place_id: record for record in backend.tax_records_named(names)} if names and backend.tells_kinds() else {}


def records_of(shop: Shop) -> list[Place]:
    return [record for site in shop.sites for record in site.records]


def with_kind(shop: Shop, codes: dict[str, TaxRecord]) -> Shop:
    """The shop with what its own tax record calls it. A code that counties often get wrong is believed only when the name says the same."""
    found = [kind for record in records_of(shop) if (tax := codes.get(record.place_id)) and (kind := kind_of((record.place_name,), tax.industry_code, often_right(tax.industry_code)))]
    return replace(shop, kind=found[0].one if found else "")


def by_the_brand_alone(shop: Shop, sign: Sign) -> bool:
    """Whether a record calls it by the brand and nothing else but a store number or a legal ending: TARGET # 0844, and not TARGET COPY."""
    return any(Sign.read(record.place_name).words == sign.words for record in records_of(shop))


def usual_kind(shops: list[Shop], codes: dict[str, TaxRecord]) -> tuple[str, bool]:
    """The first four digits of the code that most of these shops have, and whether more than half of all of them have it. A shop without a code is no proof that they are alike."""
    kinds = Counter(kind for shop in shops for kind in {codes[record.place_id].industry_code[:4] for record in records_of(shop) if record.place_id in codes})
    kind, count = kinds.most_common(1)[0] if kinds else ("", 0)
    return kind, count * 2 > len(shops)


def one_runs_them(shops: list[Shop]) -> bool:
    """Whether one company runs all of these shops, or so many that it is the chain behind the brand. Two of three is no chain."""
    owners = Counter(number for shop in shops for number in shop.on_its_record)
    most = owners.most_common(1)[0][1] if owners else 0
    return most == len(shops) or most >= CHAIN_SITES and most * 2 > len(shops)


def under_another_name(backend: PlacesBackend, candidate: Candidate, usual: str, second_line: Callable[[str], str | None]) -> tuple[list[Shop], dict[str, TaxRecord]]:
    """The shops at the address a company gave the state, when the records there have another name. Whether they are near the typed place is not known yet.

    V PIZZA FLEMING LLC gave the state the address of its restaurant, and the county has the
    account under V US17, LLC. That settles something only when one business there is of the
    kind that most shops by the brand's name are: a plaza with two restaurants says nothing.
    Neither does the restaurant in another unit of the tower where the company has its office.
    """
    company = candidate.company
    line, unit = split_unit(company.principal_address_1 or "")
    there = sites_at(backend, line, company.principal_city or "", (company.principal_zip or "")[:5], unit) if line else AtAddress()
    sites = [replace(site, near=False, miles=None) for site in (there.in_unit or there.others) if any(is_at(candidate, record) for record in site.records)]
    if any(site.first("unit") for site in sites):
        unit = unit_of(candidate, second_line)
    if unit:
        sites = [site for site in sites if not site.first("unit") or any(unit_key(record.unit) == unit_key(unit) for record in site.records)]
    told: dict[str, TaxRecord] = {}
    for number in {site.document_number for site in sites}:
        told |= codes_near(backend, number, [site for site in sites if site.document_number == number][:1])
    return shops_of(site for site in sites if any(record.place_id in told and told[record.place_id].industry_code.startswith(usual) for record in site.records)), told


def codes_near(backend: PlacesBackend, number: str, sites: Iterable[Site]) -> dict[str, TaxRecord]:
    """The tax records that say what kind of business a company runs at these sites, by their place_id. Without a number, those of the sites that no company was settled for."""
    first = [site.records[0] for site in sites]
    return {record.place_id: record for place in first for record in backend.tax_records(number, place.house_number or "", place.zip5 or "")}


def has_a_shop_near(backend: PlacesBackend, number: str, sites: Iterable[Site]) -> bool:
    """Whether a store or restaurant in or near the typed place is linked to this company, by whatever name: LUCKY OAK INC can run the brand's restaurant and have its tax account under its own name."""
    near = [site for site in sites if within_reach(site)]
    codes = codes_near(backend, number, near[:1]) if near and backend.tells_kinds() else {}
    return any(record.source == "fdacs" or record.place_id not in codes or codes[record.place_id].industry_code.startswith(SHOP_CODES) for site in near for record in site.records)


def zip_of(shop: Shop, typed_zip: str) -> str:
    """The ZIP code a reader can check the order by: the one its row shows, or the one its company gave the state. "" when there is none."""
    return next((found.zip5 or "" for site in shop.sites if (found := shown_zip(site, typed_zip))), "") or shop.zip5


def in_order(backend: PlacesBackend, shops: list[Shop], city: str, zip_code: str) -> list[Shop]:
    """The shops by how far the middle of their ZIP code is from the middle of the typed one, or of the typed city. Every row is measured the same way, so the page may say how it is sorted.

    A shop without any ZIP code has no distance (None) and stands last. In middles() the key ""
    is the typed city itself, so an empty ZIP code is never looked up there.
    """
    zips = {id(shop): zip_of(shop, zip_code) or next((record.zip5 or record.near_zip5 for record in records_of(shop) if record.zip5 or record.near_zip5), "") for shop in shops}
    middles = backend.middles(sorted({zip5 for zip5 in zips.values() if zip5} | ({zip_code} if zip_code else set())), "" if zip_code else city)
    start = middles.get(zip_code) if zip_code else middles.get("")

    def miles(zip5: str | None) -> float | None:
        return None if not zip5 else 0.0 if zip5 == zip_code else miles_between(start, middles.get(zip5))
    placed = [replace(shop, miles=miles(zips[id(shop)])) for shop in shops]
    return sorted(placed, key=lambda shop: (shop.miles is None, shop.miles or 0))      # sorted() keeps equals in the order they came in, which is nearest_first()'s


def shop_list(backend: PlacesBackend, found: Found, fits: dict[str, Fit], business_name: str, city: str = "", zip_code: str = "", street: str = "", alone: str = "",
              second_line: Callable[[str], str | None] = lambda number: None) -> Shops | None:
    """The shops by the typed name near the typed place, with their companies, or None when the list of companies is the better page.

    `second_line` reads the second address line of a company by its document number. No search fetches it, and an office can have its suite there.
    """
    sign = Sign.read(business_name)
    if not sign.words or sign.is_store_number or street.strip() or not found.pool or not found.measured_from or zip_code and found.measured_from != zip_code:
        return None
    by_brand = [site for site in found.named if by_the_brand(site, sign)]
    near = shops_of(filter(within_reach, by_brand))
    if len(near) < 2 or one_runs_them(near) or alone and has_a_shop_near(backend, alone, found.sites.get(alone, ())):
        return None
    codes = codes_of(backend, near)
    usual, one_kind = usual_kind(near, codes)
    if not one_kind and sum(by_the_brand_alone(shop, sign) for shop in near) * 2 <= len(near):
        return None

    users = [candidate for candidate in found.pool if uses_the_name(candidate, sign.words) and fits[candidate.company.document_number].own_name]
    lost = shops_of(site for site in by_brand if not within_reach(site) and not any(record.zip5 or record.near_zip5 for record in site.records))
    by_its_name = {site.document_number for site in by_brand}
    added: list[Shop] = []                  # shops the search read no distance for: they count when their ZIP code is near enough
    asked = 0
    for candidate in users:
        company = candidate.company
        number, zip5 = company.document_number, (company.principal_zip or "")[:5]
        if company.status_code != "A" or any(stands_at(candidate, records_of(shop), second_line) for shop in near + added):
            continue
        own = next((shop for shop in lost if stands_at(candidate, records_of(shop), second_line)
                    or number in shop.on_its_record and on_typed_street([record.street for record in records_of(shop)], company.principal_address_1 or "")), None)
        if own:
            lost.remove(own)
            added.append(replace(own, zip5=zip5))
        elif usual and number not in by_its_name and asked < MOST_ADDRESSES_ASKED:   # with a shop on record under the brand's name, what else is at its office says nothing
            asked += 1
            there, told = under_another_name(backend, candidate, usual, second_line)
            if len(there) == 1 and len(there[0].sites) == 1:
                added += there
                codes |= told

    near.sort(key=lambda shop: not by_the_brand_alone(shop, sign))           # in one ZIP code, TARGET stands before TARGET COPY
    ordered = [replace(shop, sites=tuple(replace(site, near=True) for site in shop.sites)) for shop in in_order(backend, near + added, city, zip_code)
               if any(map(within_reach, shop.sites)) or shop.miles is not None and shop.miles <= NEAR_MILES]
    listed_near = {record.place_id for shop in ordered for record in records_of(shop)}
    if alone and any(alone in shop.companies or any(stands_at(candidate, records_of(shop), second_line) for candidate in users if candidate.company.document_number == alone) for shop in ordered):
        return None                         # one of these shops is its own, also when the page would not show that row
    others = [] if len(ordered) > SHOPS_OPEN or not found.all_named else shops_of(site for site in by_brand if not within_reach(site) and site.records[0].place_id not in listed_near)
    farther = in_order(backend, others, city, zip_code) if len(others) <= MOST_FARTHER else []
    shown = ordered[:SHOPS_OPEN + MOST_SHOPS]
    rows = [with_kind(shop, codes | (codes_of(backend, farther) if farther else {})) for shop in shown + farther]
    # A company that uses the name stands in the row of its address, also one that has another shop, and a closed one with its mark.
    for candidate in sorted(users, key=lambda candidate: candidate.company.status_code != "A"):
        for at, shop in enumerate(rows):
            if candidate.company.document_number not in shop.companies and stands_at(candidate, records_of(shop), second_line):
                rows[at] = replace(shop, at_its_address=(*shop.at_its_address, candidate.company.document_number))
    in_a_row = {number for shop in rows for number in shop.companies}   # in one that the page shows

    without = [candidate for candidate in users if candidate.company.document_number not in in_a_row]
    without.sort(key=lambda candidate: (candidate.company.document_number != alone, candidate.company.status_code != "A", fits[candidate.company.document_number].agrees is not True))
    fitting = sum(candidate.company.status_code == "A" and fits[candidate.company.document_number].agrees is True for candidate in without)
    listed = without[:MOST_COMPANIES]
    numbers = [candidate.company.document_number for candidate in listed]
    known = {candidate.company.document_number: candidate for candidate in found.pool}
    missing = sorted(in_a_row - set(known))
    known |= {candidate.company.document_number: candidate for candidate in (rank(backend.companies(missing), business_name, city, limit=None, zip_code=zip_code) if missing else [])}
    rows = [replace(shop, on_its_record=tuple(number for number in shop.on_its_record if number in known)) for shop in rows]
    companies = {number: known[number] for number in [*(number for shop in rows for number in shop.companies), *numbers]}
    if found.pool[0].company.document_number not in companies:
        return None

    kinds = [codes[record.place_id].industry_code.startswith(SHOP_CODES) if record.place_id in codes else record.source == "fdacs" for shop in ordered for record in records_of(shop)]
    are_shops = sum(kinds) * 3 >= len(kinds) * 2
    if alone and (not are_shops or alone not in numbers or words_of(companies[alone].company.entity_name) == sign.words):
        return None
    return Shops(
        near=tuple(rows[:len(shown)]), farther=tuple(rows[len(shown):]), not_shown=len(ordered) - len(shown), without=tuple(listed), without_open=min(max(fitting, 1), COMPANIES_OPEN),
        all_without=len(listed) == len(without),
        companies=companies, are_shops=are_shops, all_read=found.all_named, all_placed=all(shop.miles is not None and zip_of(shop, zip_code) for shop in ordered),
        all_farther=all(shop.miles is not None and shop.miles >= max((near.miles or 0 for near in ordered), default=0) for shop in farther),
    )


def best_first(shops: Shops, today: list[str], fitting: set[str]) -> Shops | None:
    """The list with the shop of the best-fitting company on top, or None when the list of companies answers better.

    `today` are the companies that the list of companies would show, in its order, and `fitting`
    those of them whose name and place both match. Five shops that name nobody must not push
    down the company that a contractor finds first today, so the first one needs a row among the
    near shops, and so does each one that fits. The full test of Dec 27, 2026 found 43 searches
    of 4,927 that got worse without this.
    """
    rows = {number: at for at, shop in reversed(list(enumerate(shops.near))) for number in shop.companies}
    if today[0] not in rows or any(number not in rows for number in fitting):
        return None
    at = rows[today[0]]
    return replace(shops, near=(replace(shops.near[at], first=today[0]), *shops.near[:at], *shops.near[at + 1:]), best_moved_up=at > 0)


def why_at_the_address(shops: Shops, number: str) -> Fact | None:
    """Why a company whose name is not like the typed one is on the page: its shop is where a company that uses the brand's name said it is."""
    shop = next((shop for shop in shops.near + shops.farther if number in shop.on_its_record and shop.at_its_address), None)
    record = shop and next(site for site in shop.sites if site.document_number == number).records[0]
    return place_fact(record, wording.WHY_AT_THE_ADDRESS.format(name=shops.companies[shop.at_its_address[0]].company.entity_name)) if record else None


def shops_for_page(shops: Shops, cards: dict[str, Card], business_name: str, city: str = "", zip_code: str = "", on: date | None = None) -> tuple[ShopsOnPage, dict[str, Site]]:
    """The list in words, and for each link "document number@row" the location its report begins with. `cards` are the companies as a card shows them, so a name, an address or a status is said the same way on both."""
    opens: dict[str, Site] = {}

    def row(at: int, shop: Shop) -> ShopOnPage:
        def company(number: str) -> CompanyOfShop:
            own = next((site for site in shop.sites if site.document_number == number), None)
            if own:                         # a company that is here by the address it gave the state has no record of the shop to begin its report with
                opens[f"{number}@{at}"] = own
            return CompanyOfShop(name=cards[number].name, document_number=number, at=str(at) if own else "", mark=cards[number].mark)
        numbers = shop.companies
        # A record under another name is named: a contractor has to see that the noodle shop at the address is not the pizza shop. A company of the row can say that name already.
        listed_as = next((record.place_name for record in records_of(shop)[:1] if words_of(record.place_name) not in {words_of(cards[number].name.text) for number in numbers}
                          and not begins_with(record.place_name, words)), "")
        return ShopOnPage(
            site=site_for_page(Site(tuple(records_of(shop))), typed_zip=zip_code), kind=wording.kind_text(shop.kind), companies=tuple(map(company, numbers)),
            label=(f"{wording.SHOP_LISTED_AS.format(name=listed_as)}. " if numbers and listed_as else "") + (wording.shop_companies_label(len(numbers), not shop.on_its_record) if numbers else ""),
        )

    def without(candidate: Candidate) -> CompanyWithoutShop:
        company, card = candidate.company, cards[candidate.company.document_number]
        town = card.place and " ".join(filter(None, (wording.place_title_case(card.place.text).removesuffix(", FL"), (company.principal_zip or "")[:5])))
        address = ", ".join(filter(None, (card.street and wording.title_case(card.street.text), town)))
        if not begins_with(company.entity_name, words) and card.trade_name:
            return CompanyWithoutShop(card=card, address=address, line=wording.SHOP_REGISTERED_NAME.format(name=card.trade_name.text))
        since = company.file_date if company.file_date and company.file_date <= (on or date.today()) else None
        return CompanyWithoutShop(card=card, address=address, line=wording.SHOP_ON_RECORD_SINCE.format(year=since.year) if since else "")

    words = Sign.read(business_name).words
    say = partial(wording.shop_words, are_shops=shops.are_shops)
    rows = [row(at, shop) for at, shop in enumerate(shops.near + shops.farther, start=1)]
    near, more, farther = rows[:len(shops.near)][:SHOPS_OPEN], rows[SHOPS_OPEN:len(shops.near)], rows[len(shops.near):]
    left_out = shops.not_shown
    if not more:
        one, many = (wording.SHOPS_FARTHER_ONE, wording.SHOPS_FARTHER_MANY) if shops.all_farther else (wording.SHOPS_OTHER_ONE, wording.SHOPS_OTHER_MANY)
        more_line = wording.shop_count_text(len(farther), one, many, shops.are_shops)
    elif shops.all_read:
        more_line = wording.shop_count_text(len(more) + left_out, wording.SHOPS_MORE_ONE, wording.SHOPS_MORE_MANY, shops.are_shops)
    else:
        more_line = say(wording.SHOPS_MORE_SOME)
    below = [without(candidate) for candidate in shops.without]
    place = zip_code or wording.title_case(city)
    folded = len(below) - shops.without_open
    return ShopsOnPage(
        heading=wording.SHOPS_HEADING.format(name=business_name), lead=say(wording.SHOPS_LEAD), order="" if not shops.all_placed else say(wording.SHOPS_ORDER_BEST_FIRST) if shops.best_moved_up else wording.SHOPS_ORDER,
        near_heading=say(wording.SHOPS_NEAR_ZIP, zip_code=zip_code) if zip_code else say(wording.SHOPS_NEAR_CITY, city=place),
        near=tuple(near), more_line=more_line, more=tuple(more or farther),
        not_listed="" if left_out <= 0 else wording.SITES_NOT_LISTED.format(count=left_out) if shops.all_read else wording.SITES_NOT_LISTED_SOME,
        without_heading="" if not below else wording.WITHOUT_SHOP_HEADING,
        without_note="" if not below else say(wording.WITHOUT_SHOP_NOTE),
        without=tuple(below[:shops.without_open]), without_more=tuple(below[shops.without_open:]),
        without_more_line=wording.count_text(folded, wording.WITHOUT_SHOP_MORE_ONE, wording.WITHOUT_SHOP_MORE_MANY) if shops.all_without else wording.WITHOUT_SHOP_MORE_SOME,
        without_not_listed="" if shops.all_without else wording.SITES_NOT_LISTED_SOME,
        no_company=say(wording.SHOP_NO_COMPANY), note=say(wording.SHOPS_NOTE), sources_line=say(wording.FOLD_SHOP_SOURCES),
    ), opens
