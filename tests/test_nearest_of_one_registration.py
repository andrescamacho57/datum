"""test_nearest_of_one_registration.py: which of several companies that share one trade name registration comes first when a place was typed (decision d65).

Every business, street and number is invented. The case behind it is five pizza shops that
share one registration, and a list that put a shop 15 miles away above one 7 miles away.
"""

from dataclasses import replace
from datetime import date

from datum import places as places_module
from datum.places import FakePlaces, Found, fitting_first
from datum.search import TradeName, rank
from datum.web import site_text
from test_places import FETCHED, company, place

TYPED = "32259"
NEXT, CLOSE, FURTHER, MIAMI = "32258", "32223", "32207", "33101"      # about 3, 6, 17 and 300 miles from the typed one
MIDDLES = {TYPED: (30.08, -81.58), NEXT: (30.12, -81.56), CLOSE: (30.16, -81.63), FURTHER: (30.32, -81.64), MIAMI: (25.77, -80.20), "JACKSONVILLE": (30.33, -81.66)}


def owner(number, name="FERN HOLDINGS LLC", registration="X1", mailed=NEXT, **address):
    """A company with a registration of QUILL PIZZA. X1 is the shared one, mailed to a place next door."""
    one = company(number, name, **address)
    return one, TradeName(document_number=number, trade_name="QUILL PIZZA", registration_number=registration, status="active", filed_date=date(2024, 1, 1), expiration_date=date(2031, 1, 1),
                          source_url="https://dos.sunbiz.org/ficinam.html", fetched_at=FETCHED, fetched_at_is_approximate=False, mailing_zip=mailed, mailing_city="JACKSONVILLE")


def listed(owners, places=(), city="", zip_code=TYPED, street="", middles=MIDDLES, typed="quill pizza"):
    """The order of the list when it came in as `owners` stand."""
    pool = [rank([], typed, city, limit=None, zip_code=zip_code, trade_names=[one])[0] for one in owners]
    found = Found(pool, measured_from=zip_code or city)
    return [candidate.company.document_number for candidate in fitting_first(FakePlaces(list(places), [one for one, _ in owners], middles), found, typed, city, zip_code, street)]


def shop(number, zip_code, city="JACKSONVILLE", street="1 JOSE BLVD", name="QUILL PIZZA"):
    return place(f"{number}{zip_code}", name, number, street, zip5=zip_code, city=city)


FAR, NEAR = owner("FAR"), owner("NEAR", "QUILL PIZZA MANDARIN LLC")
SHOPS = [shop("FAR", FURTHER), shop("NEAR", CLOSE)]


def test_of_companies_that_share_a_registration_the_nearest_shop_comes_first():
    assert listed([FAR, NEAR], SHOPS) == ["NEAR", "FAR"]
    assert listed([FAR, NEAR], [*SHOPS, shop("FAR", MIAMI, street="2 JOSE BLVD"), shop("NEAR", MIAMI, street="3 JOSE BLVD")]) == ["NEAR", "FAR"]      # the nearest of its shops
    assert listed([FAR, NEAR], SHOPS, zip_code="", city="") == ["FAR", "NEAR"]                          # with no place typed nothing is near
    for typed, name in (("quillpizza", "QUILL PIZZA #4"), ("quillpizza", "QUILL PIZZA NORTH"), ("quill pizza", "QUILLPIZZA #4")):      # spaces and store numbers say nothing
        assert listed([FAR, NEAR], [shop("FAR", FURTHER), shop("NEAR", CLOSE, name=name)], typed=typed) == ["NEAR", "FAR"], (typed, name)


def test_companies_that_only_have_equal_names_stay_where_the_score_put_them():
    # The first form of this rule moved them too, and the full test showed searches that got worse.
    assert listed([FAR, owner("NEAR", registration="X2")], SHOPS) == ["FAR", "NEAR"]
    others = [owner("B", registration="X2"), FAR, NEAR]
    assert listed(others, [*SHOPS, shop("B", FURTHER, street="4 ELM ST")]) == ["B", "NEAR", "FAR"]      # and the ones that do share trade only their own places


def test_a_company_whose_own_name_was_typed_never_goes_behind_a_nearer_one():
    shops = [shop("RIGHT", FURTHER), shop("OTHER", CLOSE)]
    assert listed([owner("RIGHT", "QUILL PIZZA LLC"), owner("OTHER")], shops) == ["RIGHT", "OTHER"]
    right, other = owner("RIGHT", "QUILL PIZZA MANDARIN LLC"), owner("OTHER", "QUILL PIZZA FLEMING LLC")
    for typed in ("quill pizza mandarin llc", "quill pizza manderin"):                                  # a longer name than the shared one says which company is meant
        assert listed([right, other], shops, typed=typed) == ["RIGHT", "OTHER"], typed
    assert listed([right, other], shops, typed="quillpizza") == ["OTHER", "RIGHT"]                      # and the shared one, in one word, does not


def test_an_owners_other_address_does_not_say_where_the_shop_is():
    pizza, gas = owner("PIZZA", mailed=TYPED), owner("GAS", "ZEBRA LLC", mailed=TYPED, zip_code=TYPED)      # its head office is in the typed ZIP code
    near, permit, account = shop("PIZZA", CLOSE), shop("GAS", TYPED, name="ZEBRA MART"), shop("GAS", TYPED, name="ZEBRA LLC")
    account = replace(account, place_id="roll", source="tax_roll")                                      # the tax roll writes the company's name where it has no store's
    for others in ([], [permit], [account], [permit, account], [permit, account, shop("GAS", FURTHER, street="2 ELM ST")]):
        assert listed([pizza, gas], [near, *others]) == ["PIZZA", "GAS"], others
        assert listed([pizza, gas], [near, *others], zip_code="", city="Jacksonville") == ["PIZZA", "GAS"], others
    assert listed([gas, pizza], [near, permit, account]) == ["GAS", "PIZZA"]                            # it is not pushed down for it either
    assert listed([pizza, gas], [shop("PIZZA", FURTHER), shop("GAS", CLOSE), permit]) == ["GAS", "PIZZA"]      # its pizza shop is the nearer one


def test_in_one_step_of_five_miles_the_score_decides_and_the_typed_zip_code_is_a_step_of_its_own():
    middles = MIDDLES | {"1": (30.08, -81.70), "2": (30.08, -81.69), "3": (30.08, -81.65), "5": (30.08, -81.67)}      # 7.2, 6.6, 4.2 and 5.4 miles
    def order(*numbers):
        return listed([owner(number, mailed=TYPED) for number in numbers], [shop(number, TYPED if number == "0" else number) for number in numbers], middles=middles)      # mailed there, they all have one label
    assert order("1", "2") == ["1", "2"] and order("2", "1") == ["2", "1"]
    assert order("5", "3") == ["3", "5"] and order("1", "3") == ["3", "1"]
    assert order("3", "0") == ["0", "3"]


def test_a_company_that_is_closed_or_in_another_group_does_not_move():
    company_, trade = NEAR
    assert listed([FAR, (replace(company_, status_code="I"), trade)], SHOPS) == ["FAR", "NEAR"]
    middles = MIDDLES | {"MIAMI": (25.77, -80.20), "6": (26.20, -80.20)}                                # 30 miles from Miami
    office, near = owner("OFFICE", city="MIAMI", zip_code=MIAMI), owner("NEAR")                          # the office alone gives the first the better label
    assert listed([office, near], [shop("OFFICE", CLOSE), shop("NEAR", "6", city="HAZELTON")], zip_code="", city="Miami", middles=middles) == ["OFFICE", "NEAR"]


def test_a_typed_city_is_one_place_and_a_zip_code_beside_it_decides():
    city, also, outside = owner("CITY", mailed=MIAMI), owner("ALSO", mailed=MIAMI), owner("OUT", mailed=MIAMI)
    shops = [shop("CITY", FURTHER), shop("ALSO", CLOSE), shop("OUT", "4", city="ORANGE PARK")]
    middles = MIDDLES | {"4": (30.33, -81.70)}              # 2 miles from the middle of the city, and not in it
    def order(*owners, **typed):
        return listed(list(owners), shops, middles=middles, city="Jacksonville", **typed)
    assert order(city, also, zip_code="") == ["CITY", "ALSO"] and order(also, city, zip_code="") == ["ALSO", "CITY"]
    assert order(outside, also, zip_code="") == ["ALSO", "OUT"]                                         # 12 miles from the middle, and in the city
    assert order(outside, also, zip_code="32260") == ["ALSO", "OUT"]                                    # nothing is on record in 32260, so the city decides
    assert order(city, also, zip_code=TYPED) == ["ALSO", "CITY"]


def test_a_typed_road_leaves_the_order_of_distance_alone():
    assert listed([FAR, NEAR], SHOPS, street="Elm St") == ["FAR", "NEAR"]                                # nobody is on it


def test_when_not_every_site_was_read_nobody_is_called_the_nearest(monkeypatch):
    monkeypatch.setattr(places_module, "MOST_SITES", 2)
    assert listed([FAR, NEAR], SHOPS) == ["FAR", "NEAR"]


def test_the_page_of_matching_rules_says_so():
    text = " ".join(line for _, lines in site_text.MATCHING_SECTIONS for line in lines)                 # each part of it is one of the tests above
    for part in ("first the ones with such a location in the ZIP code you typed, or in the city when you typed no ZIP code that Datum can place, then the others in steps of about five miles",
                 "One with no location by that name that Datum can measure to keeps its place, and so does one whose own registered name is the name you typed", "When you typed a road without a house number, none of them moves for its distance"):
        assert part in text
