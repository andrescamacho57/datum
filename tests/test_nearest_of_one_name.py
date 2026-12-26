"""test_nearest_of_one_name.py: which of several companies by one name comes first when a place was typed (decision d62).

Every business, street and number is invented. The case behind it is five pizza shops that
share one trade name, and a list that put a shop 15 miles away above one 7 miles away.
"""

from dataclasses import replace
from datetime import date

import pytest

from datum.places import FakePlaces, Found, fitting_first
from datum.search import TradeName, rank
from test_places import FETCHED, company, place

TYPED = "32259"
NEXT, CLOSE, FURTHER, MIAMI = "32258", "32223", "32207", "33101"      # about 3, 6, 17 and 300 miles from the typed one
MIDDLES = {TYPED: (30.08, -81.58), NEXT: (30.12, -81.56), CLOSE: (30.16, -81.63), FURTHER: (30.32, -81.64), MIAMI: (25.77, -80.20), "JACKSONVILLE": (30.33, -81.66)}


def trades_as(owner, name="QUILL PIZZA", number="X1", mailing_zip="", mailing_city=""):
    return owner, TradeName(document_number=owner.document_number, trade_name=name, registration_number=number, status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                            source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=FETCHED, fetched_at_is_approximate=False, mailing_zip=mailing_zip, mailing_city=mailing_city)


def listed(owners, places=(), typed="quill pizza", city="", zip_code=TYPED, street="", middles=MIDDLES):
    """The order of the list when it came in as `owners` stand: a company, or a (company, trade name) pair."""
    pool = [rank([], typed, city, limit=None, zip_code=zip_code, trade_names=[one])[0] if isinstance(one, tuple) else rank([one], typed, city, limit=None, zip_code=zip_code)[0] for one in owners]
    known = [candidate.company for candidate in pool]
    found = Found(pool, measured_from=zip_code or city)
    return [candidate.company.document_number for candidate in fitting_first(FakePlaces(list(places), known, middles), found, typed, city, zip_code, street)]


FAR_SHOPS = [place("1", "QUILL PIZZA", "FAR", "9 HENDRIX AVE", zip5=FURTHER), place("2", "QUILL PIZZA", "FAR", "7 HENDRIX AVE", zip5=FURTHER)]
NEAR_SHOP = place("3", "QUILL PIZZA", "NEAR", "11 JOSE BLVD", zip5=CLOSE)
FAR, NEAR = company("FAR", "FERN HOLDINGS LLC"), company("NEAR", "QUILL PIZZA MANDARIN LLC")


def test_of_companies_that_share_a_trade_name_the_nearest_shop_comes_first():
    # Both hold one registration, mailed to a third place next door. That address says nothing about which shop is near.
    owners = [trades_as(FAR, mailing_zip=NEXT), trades_as(NEAR, mailing_zip=NEXT)]
    assert listed(owners, [*FAR_SHOPS, NEAR_SHOP]) == ["NEAR", "FAR"]
    in_it = company("IN", "QUILL PIZZA", zip_code=TYPED)
    assert listed([*owners, in_it], [*FAR_SHOPS, NEAR_SHOP]) == ["IN", "NEAR", "FAR"]


def test_a_longer_name_and_a_name_that_is_only_similar_keep_their_places():
    longer, similar = company("LONG", "QUILL PIZZA DURBIN LLC", zip_code=TYPED), company("LIKE", "QUIL PIZZA LLC", zip_code=TYPED)
    assert listed([trades_as(FAR), longer], [FAR_SHOPS[0]]) == ["FAR", "LONG"]
    assert listed([longer, similar]) == ["LONG", "LIKE"]


@pytest.mark.parametrize("typed", ["quillpizza", "Quill Pizza LLC", "QUILL PIZZA"])
def test_spaces_and_a_legal_ending_make_no_other_name(typed):
    assert listed([trades_as(FAR), trades_as(NEAR)], [*FAR_SHOPS, NEAR_SHOP], typed=typed) == ["NEAR", "FAR"]


def test_companies_about_as_near_and_one_nobody_can_place_stay_where_they_were():
    one, two = company("ONE", "QUILL PIZZA LLC", zip_code=NEXT), company("TWO", "QUILL PIZZA INC", zip_code=NEXT)
    assert listed([one, two]) == ["ONE", "TWO"] and listed([two, one]) == ["TWO", "ONE"]
    unplaced = company("LOST", "QUILL PIZZA CO", zip_code="99999")
    shops = [place("4", "QUILL PIZZA", "LOST", zip5="99999"), *FAR_SHOPS, NEAR_SHOP]
    assert listed([trades_as(FAR), unplaced, trades_as(NEAR)], shops) == ["NEAR", "FAR", "LOST"]      # LOST stands last by its label, and between the two it would not have moved


def test_a_mailing_address_moves_nobody():
    mailed = trades_as(company("MAILED", "FERN LLC", zip_code=MIAMI), number="X2", mailing_zip=TYPED)
    shop, near = place("n", "QUILL PIZZA", "NEAR", "1 JOSE BLVD", zip5=NEXT), company("NEAR", "QUILL PIZZA LLC")
    assert listed([near, mailed], [shop]) == ["NEAR", "MAILED"]                                        # a real shop next door does not go behind it
    assert listed([mailed, near], [shop]) == ["MAILED", "NEAR"]                                        # and its office in Miami does not put it behind the shop
    assert listed([mailed, near], [shop, place("m", "QUILL PIZZA", "MAILED", "2 JOSE BLVD", zip5=MIAMI)]) == ["NEAR", "MAILED"]      # its own shop does


def test_a_shop_says_more_than_the_head_office():
    office_near = trades_as(company("FAR", "FERN HOLDINGS LLC", zip_code=NEXT))                       # its office is nearer than any shop, and its shops are not
    assert listed([office_near, trades_as(company("NEAR", "FIR LLC", zip_code=NEXT))], [*FAR_SHOPS, NEAR_SHOP]) == ["NEAR", "FAR"]


def test_an_office_in_the_typed_place_is_never_put_behind_a_shop_that_is_only_near_it():
    # As its label says "Name and place match". With seven of them it would have fallen off the list.
    office_in = company("IN", "QUILL PIZZA LLC", zip_code=TYPED)
    near = [company(f"N{n}", "QUILL PIZZA INC", zip_code=MIAMI) for n in range(6)]
    shops = [place("f", "QUILL PIZZA", "IN", "9 HENDRIX AVE", zip5=FURTHER), *(place(f"n{n}", "QUILL PIZZA", f"N{n}", f"{n + 1} JOSE BLVD", zip5=CLOSE) for n in range(6))]
    assert listed([office_in, *near], shops)[0] == "IN"


def test_a_typed_city_is_one_place_however_a_record_spells_it():
    one, two = (company(number, f"QUILL PIZZA {ending}", city="JACKSONVILLE", zip_code=zip_code) for number, ending, zip_code in (("ONE", "LLC", FURTHER), ("TWO", "INC", NEXT)))
    assert listed([one, two], city="Jacksonville", zip_code="") == ["ONE", "TWO"] and listed([two, one], city="Jacksonville", zip_code="") == ["TWO", "ONE"]
    known = MIDDLES | {"FORT LAUDERDALE": (26.12, -80.14), "33309": (26.19, -80.17), "33316": (26.10, -80.13)}
    for spelled in ("FORT LAUDERDALE", "FT LAUDERDALE"):
        shops = [place("1", "QUILL PIZZA", "ONE", "1 INVENTED ST", zip5="33309", city=spelled), place("2", "QUILL PIZZA", "TWO", "2 INVENTED ST", zip5="33316", city="FORT LAUDERDALE")]
        assert listed([company("ONE", "QUILL PIZZA LLC"), company("TWO", "QUILL PIZZA INC")], shops, city="Fort Lauderdale", zip_code="", middles=known) == ["ONE", "TWO"], spelled


def test_with_a_city_and_a_zip_code_the_zip_code_decides_when_datum_can_place_it():
    in_the_city, next_door = company("CITY", "QUILL PIZZA LLC", city="JACKSONVILLE", zip_code=FURTHER), company("NEXT", "QUILL PIZZA INC")
    shops = [place("c", "QUILL PIZZA", "CITY", "1 JOSE BLVD", zip5=FURTHER), place("n", "QUILL PIZZA", "NEXT", "2 JOSE BLVD", zip5=NEXT, city="ORANGE PARK")]      # 11 and 5 miles from the typed ZIP code
    assert listed([in_the_city, next_door], shops, city="Jacksonville", zip_code=CLOSE) == ["NEXT", "CITY"]
    also = company("ALSO", "QUILL PIZZA INC", city="JACKSONVILLE", zip_code=CLOSE)
    for order in ([in_the_city, also], [also, in_the_city]):                                           # 32260 has no middle: then the city is one place, as without a ZIP code
        assert listed(order, city="Jacksonville", zip_code="32260") == [one.document_number for one in order]


def test_a_company_with_the_typed_city_in_its_name_keeps_its_place_until_a_location_says_where_it_is():
    named, other = trades_as(company("NAMED", "FERN STORAGE JACKSONVILLE LLC", city="MIAMI", zip_code=MIAMI)), trades_as(company("OUT", "FERN LLC", city="ORLANDO", zip_code=NEXT))
    assert listed([named, other], city="Jacksonville", zip_code="") == ["NAMED", "OUT"]                # its office in Miami does not put it behind
    assert listed([other, named], city="Jacksonville", zip_code="") == ["OUT", "NAMED"]                # and its name does not put it in front
    shop = place("m", "QUILL PIZZA", "NAMED", "1 INVENTED ST", zip5=MIAMI, city="MIAMI")
    assert listed([named, other], [shop], city="Jacksonville", zip_code="") == ["OUT", "NAMED"]


def test_distances_count_in_steps_of_five_miles():
    shop = {number: place(number, "QUILL PIZZA", number, f"{at} JOSE BLVD", zip5=CLOSE, at=(30.08 + miles / 69.1, -81.58)) for at, (number, miles) in enumerate((("SIX", 6), ("NINE", 9), ("ELEVEN", 11)), start=1)}
    owners = {number: company(number, "QUILL PIZZA LLC") for number in shop}
    assert listed([owners["NINE"], owners["SIX"]], shop.values()) == ["NINE", "SIX"]                   # both between five and ten
    assert listed([owners["ELEVEN"], owners["NINE"]], shop.values()) == ["NINE", "ELEVEN"]


def test_the_typed_address_comes_before_a_nearer_one():
    in_the_zip, at_it = place("5", "QUILL PIZZA", "IN", "1 OTHER RD", zip5=TYPED), replace(FAR_SHOPS[0], street="9 HENDRIX AVE", zip5=TYPED)
    owners = [trades_as(company("IN", "FIR LLC")), trades_as(FAR)]                                     # both in the ZIP code, so only the street tells them apart
    assert listed(owners, [at_it, in_the_zip]) == ["IN", "FAR"] and listed(owners, [at_it, in_the_zip], street="9 Hendrix Ave") == ["FAR", "IN"]


def test_with_no_place_typed_and_for_a_company_that_is_closed_nothing_moves():
    assert listed([trades_as(FAR), trades_as(NEAR)], [*FAR_SHOPS, NEAR_SHOP], zip_code="") == ["FAR", "NEAR"]
    open_far, closed_near = company("ONE", "QUILL PIZZA INC", zip_code=FURTHER), company("SHUT", "QUILL PIZZA LLC", status="I", zip_code=NEXT)
    assert listed([open_far, closed_near]) == ["ONE", "SHUT"]
    assert listed([open_far, replace(closed_near, status_code="A")]) == ["SHUT", "ONE"]                # it would, if it were open
