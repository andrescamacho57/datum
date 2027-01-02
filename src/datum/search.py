"""search.py: find the company a contractor means, from an extracted business name and city (Phase C, leg C2; the search by address added in Phase D, leg D1).

The search has two steps, and the split is the point of this module:

    1. RETRIEVE   ask the database for the companies whose names are near the one typed.
                  This step is fast and rough. It reads an index over a narrow table of names,
                  and it brings back a pool of candidates (200 by default) out of 13 million
                  companies, each fetched in full from company_search by its document number.
                  Since leg D3 the pool is filled first with the names that hold every typed
                  word, and then with the nearest names (Phase D rule S11). Since leg F2 a
                  second question is asked the same way of the active TRADE names, the names
                  a company is registered with the state to trade under, and the companies
                  it finds join the pool (up to 200 registrations more). A name typed with
                  "and" or "&" is looked up in both spellings, because a register writes
                  either, and the companies registered with the other one join the pool
                  (and_spellings and search_pool say how). Step 2 counts the two as one
                  word (readings).
    2. RERANK     put that small pool in order, in plain Python, by Phase D rule S2: first
                  the companies whose name holds every typed word, then the ones with the
                  typed ZIP code on record (question Q105), then the ones whose
                  principal city agrees with the city given or whose name holds that
                  city's words (rule S14), then the higher Jaro-Winkler similarity, then
                  the document number as a fixed tie-break. Since leg F2 a trade name
                  that holds every typed word counts in the first step, and within a
                  step a company that is there by its own registered name stands before
                  one that is there through a trade name alone (by_words_then_city says
                  what each means). Since leg F3 the city step also counts a company
                  whose trade name holds every typed word, when that registration's
                  county or mailing city is the place given (trade_place_agreement). Last, an active company is
                  put before an inactive one among companies that match the typed
                  name equally or nearly equally (active_before_inactive says what
                  that means, and why status never outranks a stronger name).
                  Since Dec 18, 2026 a company that trades under the typed name, to
                  within two points, is then put at the top of its group of the first
                  two steps, under the group's exact registered names
                  (typed_trade_names_first).
                  Keep the best five. Until leg D3 the order was search version 1's
                  (snowflake/11_score_search_v1.sql): similarity first, then the city.

How rule S2 came to be the order (RANK_ORDER below is the one line that says which order
the app uses). Leg D1 built it (by_words_then_city) and its one permitted variant
(by_city_then_words), and switched neither on: on Nov 25, 2026 both moved checked case 9's
expected company from first to second on the page a contractor saw, because the page then
showed its five companies by match level. Leg D3 took that cause away (rule S12: the page
is in rank order, in shortlist() below) and then switched rule S2 on (rule S13), after
measuring that no checked case was worse than on main, by rank or on the page (rule S17).
The evaluation can still score search version 1's order, or the variant, beside the app's
(python -m evals.run --backend postgres --try-order v1).

Step 2 can only order what step 1 brought back. A company that is not in the pool is never
ranked, whatever the order is. Leg D1's report shows a case where that decided the answer:
for "v pizza orlando" the right company stood 2,861st in step 1's order and was never among
the 200. Rule S11 is the answer to it, and it lives in step 1's query (NEAREST_SQL).

This pattern is called retrieve-then-rerank. A careful score over 13 million names takes
Snowflake about a minute. A careful score over 200 names takes Python a millisecond.

The database sits behind an interface, SearchBackend. The app passes in PostgresBackend,
and the tests pass in FakeBackend, so the tests run with no database and no network
(CLAUDE.md rule 4). The scoring is plain code (CLAUDE.md rule 1: anything a test can
assert is plain Python, never a model call).

Also here, because the report and the shortlist both need them: the match LEVEL (Strong,
Likely or Possible), the EVIDENCE behind it, and the count of candidates that TIE at the
top level (working rule W7: a tie is said out loud). They follow the rules src/datum/report.py
has used since October.

The search by ADDRESS (Phase D, leg D1; working rules S5 to S8) is the second half of this
module. A contractor often knows a job by its address and not by the client's legal name.
When a note names no business and its street begins with a house number, the app looks for
the companies whose PRINCIPAL address has that house number and that street. It lists only
the active ones, and it says how many inactive ones it left out. search_kind() decides
which of the two searches a note gets, in one place, for the app and the evaluation alike.
Since Dec 24, 2026 a note whose name search finds nobody goes on to the address it gives
(address_after_no_name, question Q153).

No names of people are involved: every name here is a registered business name.
"""

import re                                   # regular expressions, for the simplified name and the legal suffixes
from collections.abc import Callable, Iterator   # the type of "a function that gives a candidate its sort key", and of one that hands out its answers one by one
from dataclasses import dataclass, replace  # dataclass writes __init__ and friends for a class of plain fields
from datetime import date, datetime, timezone   # the types of a company's dates and fetch time, and the UTC zone
from fractions import Fraction              # exact fractions, so a score never depends on rounding error
from typing import Protocol                 # a Protocol describes an interface: "anything with these methods"

from datum import wording                   # every sentence a contractor can be shown, the reasons for a match level included

# --- Settings -------------------------------------------------------------------------
CANDIDATE_POOL = 200                        # how many companies step 1 brings back for step 2 to score, for each question it is asked (see and_spellings)
SHORTLIST_SIZE = 5                          # how many the contractor is shown
PREFIX_WEIGHT = Fraction(1, 10)             # Winkler's bonus per shared leading letter
PREFIX_LETTERS = 4                          # the bonus counts at most this many leading letters
BONUS_FLOOR = Fraction(7, 10)               # the bonus applies only when the plain Jaro score is above this

SUFFIX_PATTERN = re.compile(r"( (L L C|LLC|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LP|LLP|LLLP|PA|PLLC))+$")
# Trailing legal suffixes, removed from BOTH names before the exact-name comparison. This is the
# pattern report.py has used since October, unchanged. It is NOT the linking rule's suffix list
# (pipeline/macros/company_matching.sql): that one decides which company a lien belongs to, and
# this one only decides whether to call a typed name an exact match.

LEVELS = ("Strong", "Likely", "Possible")   # the three match levels, best first

STREET_TYPES = frozenset({
    "PKWY", "PARKWAY", "ST", "STREET", "AVE", "AVENUE", "RD", "ROAD", "BLVD", "BOULEVARD", "DR", "DRIVE", "LN", "LANE",
    "CT", "COURT", "WAY", "CIR", "CIRCLE", "HWY", "HIGHWAY", "PL", "PLACE", "TER", "TERRACE", "TRL", "TRAIL",
})
# The kinds of street, short and spelled out. Working rule S5 lists sixteen of them "and the
# like". These are those sixteen, the other spelling of each, and three more pairs (PL and
# PLACE, TER and TERRACE, TRL and TRAIL). The search by address ignores them on both sides,
# because the street type is where the abbreviations and the typing mistakes are: PKWY,
# PARKWAY and a mistyped PWWY all name the same street.
DIRECTIONS = frozenset({"N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST", "NE", "NW", "SE", "SW"})
# Twelve directions. Rule S5 listed N, S, E and W, and Phase D rule S15 (leg D4) added the four spelled out and the four between
# them. Until then a record that said SOUTH or SE matched only a note that said the same.
IGNORED_STREET_WORDS = STREET_TYPES | DIRECTIONS
OFFICE_UNIT_WORDS = ("STE", "SUITE", "BLDG", "FL", "FLOOR", "RM", "ROOM")
# Phase D rule S15 (leg D4): an OFFICE unit word and the one word right after it, its number or letter, are left out when streets
# are compared, on the stored side and on the typed side. A contractor types a building's address and not its suite, and until
# leg D4 a record that said "STE 200" was found only when the note said it too.
HOME_UNIT_WORDS = ("APT", "UNIT", "LOT")
# These three are NOT left out, and neither is a number that stood after a # sign (name_key turns # into a space, so #200 is
# compared as the word 200). They often mark an apartment or a mobile-home lot, which is a home, and leaving them out would let
# one typed address list the companies of every apartment or lot there. That waits for the lawyer (question Q54). They are named
# here for one reason only: a unit word is never taken as another unit word's number, so "BLDG APT 305" keeps APT 305.
OFFICE_UNIT_PATTERN = (
    " (?:" + "|".join(OFFICE_UNIT_WORDS) + ")"
    "(?: (?!(?:" + "|".join(OFFICE_UNIT_WORDS + HOME_UNIT_WORDS) + ")(?: |$))[A-Z0-9]+)?(?= |$)"
)
# The same rule as without_office_units() below, as a pattern for a street written with one space before every word. The loader
# holds this very text inside the statement that fills company_search_addresses, so that Postgres can cut 13 million addresses
# once. A test checks that the loader's text is this one, and another that the pattern and the function give the same TEXT,
# spaces included: AT_HOUSE_NUMBER_SQL splits a stored street on single spaces, so a stray space would become an empty word.
# A CAUTION FOR WHOEVER EDITS IT: two engines read this pattern, Python's re in that test and Postgres's own in the loader, and
# the test can only run Python's. Keep to what both read the same way: (?:...), (?!...), (?=...), |, ? and $. Postgres reads \b
# as a backspace, for example, so a pattern that uses it would pass the test and cut nothing in the database. After any change,
# run the pattern through Postgres too (leg D4's report, check 3, shows how) before the table is rebuilt.
# Reading it: a space and an office unit word; then, if there is one, a space and one more word that is NOT itself a unit word
# ((?!...) means "not followed by"); and the match must end at a space or at the end ((?=...) means "followed by").
ORDINAL = re.compile(r"[0-9]+(ST|ND|RD|TH)")
# A numbered street: 1ST, 2ND, 3RD, 4TH, 101ST. It begins with a digit and it is NOT a house
# number. "4th st south" names a street and no house on it, so it has no house number
# (working rule S7). "123A" does not fit this pattern, and it is a house number.
MOST_AT_AN_ADDRESS = 50                     # an address with more companies than this lists none of them (see address_search)
ADDRESS_FETCH = 1000                        # how many companies with the right house number and street the database may hand over for one search


@dataclass(frozen=True)                     # frozen = fields can't change after creation
class Company:
    """One row of company_search: a company as the state has it, with where and when that was read."""

    document_number: str                    # the state's ID for the company
    entity_name: str                        # the legal name as filed
    name_key: str                           # the simplified name the search compares against
    status_code: str | None                 # A = active, I = inactive
    filing_type: str | None                 # the state's code for the kind of company
    file_date: date | None                  # the date on record with the state
    principal_address_1: str | None
    principal_city: str | None
    principal_state: str | None
    principal_zip: str | None
    published_on: date                      # the date the state published the file the row came from
    source_url: str                         # the official page to check the record on (CLAUDE.md rule 3)
    fetched_at: datetime                    # when Datum fetched that file, UTC (CLAUDE.md rule 3)
    fetched_at_is_approximate: bool         # True when that time is an estimate
    principal_address_2: str | None = None  # the second address line. Only a report reads it, so no search fetches it and it is not in COMPANY_COLUMNS

    def __post_init__(self) -> None:        # runs right after __init__: refuse a company that breaks rule 3
        if "://" not in (self.source_url or ""):                   # must be a full address: scheme://host/path
            raise ValueError(f"{self.document_number}: a company needs a full source address, got {self.source_url!r}")
        offset = self.fetched_at.utcoffset() if isinstance(self.fetched_at, datetime) else None   # None when there is no time, or no time zone
        if offset is None or offset.total_seconds() != 0:          # a time with no zone is ambiguous, and one in another zone breaks the field's promise
            raise ValueError(f"{self.document_number}: fetched_at must be a time-zone-aware UTC datetime")


@dataclass(frozen=True)
class TradeName:
    """One row of company_trade_names: a name a company is registered with the state to trade under (leg F2).

    A trade name (the state calls it a fictitious name) is a name a business trades under
    that is not its registered name. The row says what the state's register says and
    nothing more: this company is registered to trade under this name. It does not say the
    company uses the name, or that a shop with the name on its sign is run by the company.
    No owner's name is here: the mart behind this row holds companies only (leg F1).
    """

    document_number: str                    # the company that is registered to trade under the name
    trade_name: str                         # the fictitious name, as registered
    registration_number: str                # the registration's own number, which a reader types into the state's search
    status: str                             # active, cancelled or expired. The search reads only the active ones
    filed_date: date | None                 # the date the registration was filed
    expiration_date: date | None            # the date the registration expires
    source_url: str                         # the state's search page to check the registration on (CLAUDE.md rule 3)
    fetched_at: datetime                    # when Datum fetched the file the registration came from, UTC (CLAUDE.md rule 3)
    fetched_at_is_approximate: bool         # True when that time is an estimate
    registration_county: str | None = None  # leg F3: the county the registration names, as the state's file writes it. MULTIPLE is one of its values
    mailing_city: str | None = None         # leg F3: the city of the MAILING address the registration gave, which is not always where a shop stands. None when that address is not in Florida
    mailing_zip: str | None = None          # leg F3: the first five digits of that address's zip code. Compared with a typed ZIP code since Dec 24, 2026 (question Q105)
    # The three are statements of the registration's record, like the name itself. None of them is a street line or an owner's
    # name: the mart behind this row holds neither (rule P1 of docs/prompts/trade_name_places.md).

    def __post_init__(self) -> None:        # runs right after __init__: refuse a trade name that breaks rule 3, as Company does
        if "://" not in (self.source_url or ""):                   # must be a full address: scheme://host/path
            raise ValueError(f"{self.registration_number}: a trade name needs a full source address, got {self.source_url!r}")
        offset = self.fetched_at.utcoffset() if isinstance(self.fetched_at, datetime) else None   # None when there is no time, or no time zone
        if offset is None or offset.total_seconds() != 0:          # a time with no zone is ambiguous, and one in another zone breaks the field's promise
            raise ValueError(f"{self.registration_number}: fetched_at must be a time-zone-aware UTC datetime")


@dataclass(frozen=True)
class Candidate:
    """A company with the evidence that it is the one the contractor means."""

    company: Company
    similarity: int                         # Jaro-Winkler similarity of the two simplified names, 0 to 100, with "and" and "&" as one word (name_similarity)
    city_match: bool                        # True when a city was given and the company's city starts with it
    exact_name: bool                        # True when the two names are equal once legal suffixes are removed, with "and" and "&" as one word (same_name)
    every_word: bool                        # True when every word of the typed name is among the words of the company's name, legal suffixes, AND and THE aside
    city_in_name: bool = False              # True when a city was given and every word of it is among the words of the company's NAME (Phase D rule S14).
                                            # It counts for the ORDER only. The match level never reads it (rule S4)
    trade_name: TradeName | None = None     # an ACTIVE trade name of this company that is close to the typed name, when the search found one (leg F2).
                                            # When the company has several, the one that fits the typed name best (see best_trade_names)
    trade_every_word: bool = False          # True when every word of the typed name is among the words of that trade name
    trade_similarity: int = 0               # Jaro-Winkler similarity of the typed name and that trade name, 0 to 100. 0 when there is none
    found_by_registered_name: bool = True   # False when only the trade-name step brought the company back: the question asked of the registered names did not return it, and its registered name does not hold every typed word
    trade_place_agrees: bool = False        # leg F3, rule P6: True when a city was given, that trade name holds every typed word, and the place given is that registration's county or mailing city
    trade_place_by_county: bool = False     # True when it is the COUNTY that agrees. False beside trade_place_agrees True means only the mailing city does. It decides which sentence a card shows
    trades_under_typed_name: bool = False   # True when the trade name this candidate CARRIES is the typed name, or within TRADE_NAME_FIRST_WITHIN points of it
    zip_match: bool = False                 # True when a ZIP code was typed and the company's PRINCIPAL ZIP code is that one (question Q105)
    trade_zip_agrees: bool = False          # True when a ZIP code was typed, that trade name fits the typed one (fits_the_typed_name), and its registration's mailing ZIP code is that one
    zip_comes_first: bool = False           # True when one of the two agrees and a name of the company fits the typed one: the ZIP code then decides its place
    city_in_short: bool = False             # True when the company's city is the typed one only once FT is read as FORT (same_city). Two sentences read it, and neither the order nor a match level does
    # No match level reads the three ZIP fields. They count for the order, for the lines that say a ZIP code agrees and for the caution.
    # The seven trade-name fields count for the ORDER only, as city_in_name does. The match
    # level never reads them (rule S4): a level is a claim about how much of the company's own
    # record agrees with what was typed, and a trade name is another record, which the page
    # shows on a line of its own (wording.EVIDENCE_TRADE_NAME).


@dataclass(frozen=True)
class Shortlist:
    """What the contractor is shown: the candidates in the order they are shown, each with its level, and whether the top is a tie."""

    candidates: tuple[Candidate, ...]       # the ones shown: the best five by rank, IN RANK ORDER (Phase D rule S12)
    levels: tuple[str, ...]                 # the level of each shown candidate, in the same order
    top_level: str | None                   # the best level found. None when there is no candidate at all
    tied_at_top: int                        # how many candidates share top_level. More than 1 is a tie (rule W7)
    not_shown: tuple[Candidate, ...]        # the candidates counted in tied_at_top that are NOT among the ones shown, in rank order
    city_given: bool                        # whether the contractor's note named a city

    # not_shown holds the companies themselves, not only how many there are. A count of
    # companies that the object does not carry would be a statement with no source behind
    # it (CLAUDE.md rule 3): a page could say "one more company has this exact name" and
    # could not name it or cite it. Only a Strong (exact-name) candidate can be here.

    @property
    def tied_not_shown(self) -> int:
        """How many of the tied candidates are not on the list shown."""
        return len(self.not_shown)

    @property
    def lower_level_above_higher(self) -> bool:
        """True when some company on the list is shown ABOVE one with a better level (Phase D rule S12).

        The list is in rank order, and the rank and the level are worked out from different
        things, so a Possible can stand above a Likely. A page then says once, under the
        list, that the list is in search order (wording.SHORTLIST_SEARCH_ORDER). When the
        levels already go from best to worst, nothing needs saying.
        """
        places = [LEVELS.index(level) for level in self.levels]    # 0 for Strong, 1 for Likely, 2 for Possible
        return places != sorted(places)


class SearchBackend(Protocol):
    """Anything that can bring back the companies whose names are nearest to a search key.

    A Protocol is an interface without inheritance: a class does not have to say it
    implements SearchBackend. It only has to have this method with this shape.
    """

    def nearest(self, search_key: str, limit: int) -> list[Company]:
        """Up to `limit` companies whose name_key is nearest to search_key. Order does not matter: the caller reranks."""
        ...


class TradeNameBackend(Protocol):
    """Anything that can also bring back the companies with an ACTIVE trade name near a search key (leg F2).

    It is a second, optional interface. PostgresBackend and the tests' FakeBackend have this
    method. The evaluation's Snowflake backend has none, and its two Postgres baselines of leg
    C2 set theirs to None (evals/run.py). search_pool() reads no trade names from such a
    backend, so leg F2 changed nothing for those three. The second spelling of an "and"
    (and_spellings) is asked of every backend, of those three too.
    """

    def by_trade_name(self, search_key: str, limit: int) -> list[tuple[Company, TradeName]]:
        """Up to `limit` (company, trade name) pairs whose trade name is near search_key. A company with two such names comes twice."""
        ...


NAME_KEY_PATTERN = "[^A-Z0-9]+"
# What name_key() turns into one space: every run of characters that are not a capital letter
# or a digit. The loader simplifies a trade name with the same pattern in SQL
# (load_postgres.TRADE_NAMES_FILL_SQL), and a test checks that it is this very text, so the
# two cannot drift apart without a test failing.


def name_key(name: str) -> str:
    """A simplified name: capitals, with every run of punctuation and spaces turned into one space.

    "Acme, L.L.C." becomes "ACME L L C". This is the same rule entity_lookup.sql uses for its
    name_key column, so a typed name and a registered name are simplified the same way.
    """
    return re.sub(NAME_KEY_PATTERN, " ", name.upper()).strip()


GARBLED = re.compile("[\u0080-\u00ff]{2,}")
# Two or more characters in a row that each fit in one byte and are no plain letter, digit or
# sign: the only place a garbled sign can be. A real \u00e9 mostly stands alone.


def signs_restored(text: str) -> str:
    """A name with its garbled signs read right: TOMATO\u00e2\u0080\u0099S becomes TOMATO\u2019S, and CAF\u00c3\u00a9 becomes CAF\u00e9.

    The state's trade-name file has fields of a fixed width in bytes, so Datum loads each byte
    as one character (snowflake/02_raw_layer.sql). But the names are written in UTF-8, where
    a sign outside A to Z takes two to four bytes. The bytes are all still there, so they are
    put together again here. What does not read as UTF-8 stays as it is, and so does every
    name on record that was right already (counted on Dec 24, 2026).
    """
    def as_utf_8(found: re.Match) -> str:
        try:
            return found.group().encode("latin-1").decode("utf-8")   # latin-1: one character is one byte, both ways
        except UnicodeDecodeError:
            return found.group()
    text = GARBLED.sub(as_utf_8, text)
    text = text.replace("'\u0080\u0099", "'")                         # eight names: the first of an apostrophe's three bytes is an apostrophe already
    return re.sub("[\u0091-\u0097]", lambda found: found.group().encode("latin-1").decode("cp1252"), text)   # two names: a quote or a dash in the older code of Windows


def jaro_winkler_similarity(left: str, right: str) -> int:
    """Jaro-Winkler similarity of two texts, as a whole number from 0 to 100.

    It returns what Snowflake's JAROWINKLER_SIMILARITY returns, which the test proves on
    name pairs captured from Snowflake (tests/fixtures/search/jarowinkler_pairs.csv). Three
    details were learned from that capture, and each has a pair in the fixture that needs it:
      - upper and lower case are the same letter
      - the result is cut down to a whole number, never rounded up (0.6667 is 66)
      - the bonus for a shared beginning is added only when the plain score is above 0.7
    Two empty texts score 0, as they do in Snowflake.

    How the plain (Jaro) score works: a letter of one text MATCHES a letter of the other when
    they are equal and no further apart than half the longer text's length, minus one. With m
    matches, and t of them out of order (counted in pairs), the score is the average of three
    fractions: m over each text's length, and (m - t) over m. Winkler's bonus then moves the
    score toward 1 for each of the first four letters the two texts share, because a typo is
    less likely at the start of a name than at its end.
    """
    left, right = left.upper(), right.upper()
    if not left or not right:
        return 0
    window = max(max(len(left), len(right)) // 2 - 1, 0)           # how far apart two equal letters may be and still match
    left_matched = [False] * len(left)
    right_matched = [False] * len(right)
    matches = 0
    for i, letter in enumerate(left):                              # for each letter on the left, the first free equal letter in its window
        for j in range(max(0, i - window), min(len(right), i + window + 1)):
            if not right_matched[j] and right[j] == letter:
                left_matched[i] = right_matched[j] = True
                matches += 1
                break
    if matches == 0:
        return 0
    left_letters = [letter for letter, used in zip(left, left_matched) if used]      # the matched letters, in each text's own order
    right_letters = [letter for letter, used in zip(right, right_matched) if used]
    transpositions = sum(a != b for a, b in zip(left_letters, right_letters)) // 2   # each swapped pair shows up twice
    jaro = (Fraction(matches, len(left)) + Fraction(matches, len(right)) + Fraction(matches - transpositions, matches)) / 3
    score = jaro
    if jaro > BONUS_FLOOR:
        prefix = 0
        for a, b in zip(left[:PREFIX_LETTERS], right[:PREFIX_LETTERS]):   # count the shared leading letters, 4 at most
            if a != b:
                break
            prefix += 1
        score = jaro + prefix * PREFIX_WEIGHT * (1 - jaro)
    return int(score * 100)                                        # int() cuts a fraction down to the whole number below it


APOSTROPHE = "['\u2019\u2018`\u00b4]"
# The signs that stand for an apostrophe: the plain one, the curly \u2019 that a phone types,
# and three signs typed in its place. The state's trade-name file is stored with garbled ones,
# and signs_restored() has read those right before a name gets here.
POSSESSIVE = re.compile(f"(?<=[A-Z0-9]){APOSTROPHE}S(?![A-Z0-9])")
# An 'S at the end of a word, in capitals: JOE'S, and not O'SHEA.
LONGER_POSSESSIVE = re.compile(f"(?<=[A-Z0-9]{{2}}){APOSTROPHE}S(?![A-Z0-9])")
# The same behind two letters or more: JOE'S, and not J'S. Only the lookup asks for this one (other_spellings).


def possessives_closed_up(name: str, pattern: re.Pattern = POSSESSIVE) -> str:
    """The name in capitals with every 'S written as a plain S: "Joe's Pizza" becomes JOES PIZZA. Every other sign stays."""
    return pattern.sub("S", name.upper())


def possessive_readings(typed_name: str, name: str) -> list[tuple[str, str]]:
    """The one or two ways two names are read, so that JOES and JOE'S count as one word: as written, and when either has an 'S, both with it closed up.

    Andres decided this on Dec 24, 2026. name_key() turns the apostrophe into a space, so
    JOE'S is stored as the two words JOE S, and a typed "joes" was in no part of it. The
    first reading stays, so a typed "joe s" is still the name JOE'S too.
    """
    if POSSESSIVE.search(typed_name.upper()) or POSSESSIVE.search(name.upper()):
        return [(typed_name, name), (possessives_closed_up(typed_name), possessives_closed_up(name))]
    return [(typed_name, name)]


def with_and_written_out(name: str) -> str:
    """The simplified name with every "&" read as the word: "Marlow & Finch, LLC" becomes MARLOW AND FINCH LLC.

    It is read from the name as it is written, because name_key() turns "&" into a space
    and no longer says where one was.
    """
    return name_key(name.replace("&", " and "))


def readings(typed_name: str, name: str) -> list[tuple[str, str]]:
    """The ways the typed name and a name on record are compared, so that "and" and "&" count as one word (question Q152), and "joes" and "joe's" do.

    First both names simplified, which is the only reading when neither has a "&" or an 'S.
    When one of them has a "&", both are also read with every "&" written out as the word,
    and the caller takes the better answer. So "Marlow and Finch" is the same name as MARLOW
    & FINCH. The first reading stays beside the second, so a typed "Marlow Finch" still is as
    well. An 'S adds its own reading the same way (possessive_readings).
    """
    pairs = []
    for typed, known in possessive_readings(typed_name, name):
        pairs.append((name_key(typed), name_key(known)))
        if "&" in typed or "&" in known:
            pairs.append((with_and_written_out(typed), with_and_written_out(known)))
    return pairs


def name_similarity(typed_name: str, name: str) -> int:
    """How close a registered name or a trade name is to the typed one, from 0 to 100, by the better of its readings()."""
    return max(jaro_winkler_similarity(typed, key) for typed, key in readings(typed_name, name))


def name_similarity_without_endings(typed_name: str, name: str) -> int:
    """name_similarity() with the trailing legal suffixes left out of both names."""
    return max(jaro_winkler_similarity(without_suffixes(typed), without_suffixes(key)) for typed, key in readings(typed_name, name))


def same_name(typed_name: str, name: str) -> bool:
    """True when two names are equal by one of their readings(), with the trailing legal suffixes left out of both."""
    return any(without_suffixes(typed) == without_suffixes(key) for typed, key in readings(typed_name, name))


SAINT_WORDS = frozenset({"ST", "SAINT"})
# The spellings of Saint that count as one word in a city (question Q41, answered by Andres on Dec 10 or 11, 2026). "St." is
# among them once its full stop has been read as a space.


def one_saint(words: list[str]) -> list[str]:
    """The same words, with ST and SAINT both written SAINT."""
    return ["SAINT" if word in SAINT_WORDS else word for word in words]


def city_key(city: str) -> str:
    """A city simplified for comparison: capitals, punctuation and extra spaces read as one space, and ST, ST. and SAINT written as one word.

    "St. Augustine", "ST AUGUSTINE" and "Saint Augustine" all become "SAINT AUGUSTINE". A
    city is compared as words, so the number of spaces between two words cannot matter:
    "FORT  LAUDERDALE", as the state writes 12,723 principal cities, becomes "FORT LAUDERDALE".
    Only a character that is neither a letter nor a digit is read as a space. A letter with
    an accent stays a letter, where name_key() would cut the word at it: "Miamí" must not
    become "MIAM", which is the start of another city's name.
    """
    key = city.upper()
    if not key.replace(" ", "").isalnum():                         # most towns on record are letters and spaces, and one search compares thousands of them
        key = "".join(letter if letter.isalnum() else " " for letter in key)
    return " ".join(one_saint(key.split()))


def city_matches(given_city: str, company_city: str | None) -> bool:
    """True when a city was given and the company's city starts with it ("PONTE VEDRA" matches "PONTE VEDRA BEACH").

    Two readings count, and either is enough. The first is the spelling as it stands, in
    capitals, which is the whole comparison until question Q41 was built: nothing that agreed
    then stops agreeing now. The second is city_key() of both, which is what lets "St.
    Augustine" and "Saint Augustine" agree with ST AUGUSTINE, and "Fort Lauderdale" with the
    state's "FORT  LAUDERDALE".
    """
    as_typed, on_record = given_city.strip().upper(), (company_city or "").upper()
    wanted = city_key(given_city)
    return (bool(as_typed) and on_record.startswith(as_typed)) or (bool(wanted) and city_key(on_record).startswith(wanted))


CITY_SHORT_FORMS = {"FT": "FORT", "MT": "MOUNT", "PT": "PORT", "N": "NORTH", "S": "SOUTH", "E": "EAST", "W": "WEST", "BCH": "BEACH", "SPGS": "SPRINGS", "JAX": "JACKSONVILLE", "WPB": "WEST PALM BEACH"}
# How the state's file shortens the words of Florida's cities. One active company in six in the cities called Fort has FT. The order
# of the list does not read this: there a city still agrees as city_matches() says.


def long_form(city: str | None) -> str:
    return " ".join(CITY_SHORT_FORMS.get(word, word) for word in city_key(city or "").split())


def same_city(typed: str, on_record: str | None) -> bool:
    """city_matches(), and "Fort Pierce" is FT PIERCE."""
    if not typed.strip():                                          # with no city typed none agrees. A chain's stores ask this 28,000 times
        return False
    return city_matches(typed, on_record) or city_matches(long_form(typed), long_form(on_record))


NO_ONE_COUNTY = "MULTIPLE"
# What the state's file writes as the county of a registration that names no single county. It is a value of the record and
# not a place, so it agrees with nothing, also when a contractor types the word (leg F3, rule P5).


def place_key(place: str | None) -> str:
    """A place simplified for the comparison of rule P5 (leg F3): city_key() of it, and an empty text for a place that is not on record.

    The one function both sides of every comparison go through: the place a contractor
    gave, and a registration's county and mailing city. So "saint johns", "St Johns" and
    the register's ST. JOHNS all become SAINT JOHNS (question Q41's fold, in city_key).
    """
    return city_key(place or "")


def trade_place_agreement(given_city: str, trade_name: "TradeName | None") -> str | None:
    """Which place of a trade name's registration is the place a contractor gave: "county", "city", or None when neither is (leg F3, rule P5).

    Two texts are the same place when their place keys are EQUAL. This is the whole key and
    not the "begins with" test city_matches() uses for a company's principal city: whole
    equality claims less. The rules, in order:
      - no city given, or no trade name: nothing agrees;
      - a county or a city that the record writes as MULTIPLE agrees with nothing, so the word
        agrees with nothing when a contractor types it either;
      - the county is asked first. A last word COUNTY is left off the TYPED side for this
        one comparison, so "St Johns County" agrees with the county ST. JOHNS;
      - then the mailing city, with the typed place as it stands.
    When both agree the answer is "county", because a card then shows the county's
    sentence alone. An empty key agrees with nothing, so a registration with no city on
    record (a mailing address outside Florida) cannot agree through its city.
    """
    typed = place_key(given_city)
    if not typed or trade_name is None:
        return None
    typed_words = typed.split()
    typed_for_county = " ".join(typed_words[:-1]) if typed_words[-1] == "COUNTY" else typed   # "SAINT JOHNS COUNTY" is compared as SAINT JOHNS. The word alone leaves nothing
    county = place_key(trade_name.registration_county)
    if county and county != NO_ONE_COUNTY and county == typed_for_county:
        return "county"
    city = place_key(trade_name.mailing_city)
    if city != NO_ONE_COUNTY and city == typed:                   # typed is never empty here, so an empty city cannot be equal to it
        return "city"
    return None


def without_suffixes(key: str) -> str:
    """A simplified name with its trailing legal suffixes removed, for the exact-name comparison."""
    return SUFFIX_PATTERN.sub("", key)


FILLER_WORDS = frozenset({"AND", "THE"})
# The every-word test leaves these out of what was typed. name_key() turns "&" into a space, so
# "A&B ROOFING LLC" can never hold a typed AND, and a registered name often lacks a THE that a
# contractor types. Since leg D3 the every-word test outranks the city and the similarity, so
# either word put any name that spells it out above the company meant (review of Nov 26, 2026).


def words_as_written(name: str) -> list[str]:
    """The words of a name as it is written, sign for sign, without the legal ending and FILLER_WORDS, and with a full stop or a comma left off.

    It is for what a page SAYS about a name, never for matching. The comparisons above read
    A+ as A and JOE'S as JOE S, which is right for finding a company and wrong for a
    sentence such as "the name you typed". Here A+ stays A+, so a sentence that rests on
    this can only say too little.
    """
    words = [word.strip(".") for word in re.split(r"[\s,]+", name.upper().replace("\u2019", "'")) if word.strip(".")]
    while len(words) > 1 and SUFFIX_PATTERN.fullmatch(" " + words[-1].replace(".", "")):
        words.pop()
    return [word for word in words if word not in FILLER_WORDS | {"&"}]


def typed_words(search_key: str) -> list[str]:
    """The words of a typed name that the every-word test looks for: trailing legal suffixes and FILLER_WORDS left out.

    A typed name made only of those words keeps them, as a name that is only a legal suffix
    does: there would otherwise be no word left to look for.
    """
    words = (without_suffixes(search_key) or search_key).split()
    return [word for word in words if word not in FILLER_WORDS] or words


def holds_every_word(search_key: str, company_key: str) -> bool:
    """True when every word of the typed name is among the words of the company's name, with trailing legal suffixes left out of both, and AND and THE left out of the typed name.

    "V PIZZA" is held by "V PIZZA LAKE BUENA VISTA LLC": both of its words are there. It is
    not held by "VA PIZZA LLC". Whole words are compared, so ROOFING is not held by ROOFINGS.
    A typed name that is nothing but a legal suffix, such as "LLC", keeps its words, as it
    does in the index lookup: there would otherwise be no word left to look for.
    "A AND B ROOFING" is held by "A&B ROOFING LLC", whose simplified name is A B ROOFING LLC.
    """
    typed = typed_words(search_key)
    words = set((without_suffixes(company_key) or company_key).split())
    return bool(typed) and all(word in words for word in typed)


def name_holds_every_word(typed_name: str, name: str) -> bool:
    """holds_every_word() for two names as they are written, so that a typed "joes" is held by JOE'S PIZZA and a typed "joe's" by JOES PIZZA."""
    return any(holds_every_word(name_key(typed), name_key(known)) for typed, known in possessive_readings(typed_name, name))


def city_in_name(given_city: str, company_key: str) -> bool:
    """True when a city was given and every word of it is among the words of the company's name, with trailing legal suffixes left out (Phase D rule S14).

    "Lake Buena Vista" is in "V PIZZA LAKE BUENA VISTA LLC": all three words are there. Why
    this exists: the extraction step moves a place out of the business name even when the
    place is part of the registered name. "v pizza lake buena vista" came back as the
    business "V Pizza" and the city "Lake Buena Vista", and that company's principal city
    is Orlando, so by city_matches() alone the city could never agree. The city is
    simplified the way a name is, so "St. Augustine" is the two words ST and AUGUSTINE.
    Whole words are compared, as in holds_every_word(). ST and SAINT are one word here too
    (question Q41), in the city and in the name: "Saint Augustine" is in "ST AUGUSTINE
    ROOFING LLC".
    """
    wanted = one_saint(name_key(given_city).split())
    words = set(one_saint((without_suffixes(company_key) or company_key).split()))
    return bool(wanted) and all(word in words for word in wanted)


def city_agrees_for_order(candidate: Candidate) -> bool:
    """Step (2) of rule S2, as rule S14 and leg F3 amended it: the company's principal city agrees with the city given, OR the city's words are in its name, OR the place given is the county or the mailing city of the trade name's registration.

    The third test is leg F3's rule P6 (trade_place_agrees, worked out in rank()). A brand's
    shops are run by many companies, each registered to trade under the brand's name, and
    the place a contractor types is often the one thing that tells them apart.
    This is for the ORDER of the candidates and for nothing else. match_level() reads
    city_match alone, so neither a place in a company's name nor a place on a trade name's
    registration ever raises a level (rules S4 and P8).
    """
    return candidate.city_match or candidate.city_in_name or candidate.trade_place_agrees


def zip_code_matches(typed_zip: str, zip_on_record: str | None) -> bool:
    """True when a ZIP code was typed and the first five digits on record are that one. The state writes some with four more digits, with a hyphen or without."""
    return bool(typed_zip) and (zip_on_record or "")[:5] == typed_zip


TYPING_SLIP = 90
# From this Jaro-Winkler similarity on, a word counts as the typed one with a slip in it: POOL for POOLS is 96, POOLS for
# POOLZ 92 and PAINTING for PAINTNG 97, where HEALTH for HEATNG is under it.


def fits_the_typed_name(search_key: str, key: str) -> bool:
    """True when every typed word is among the words of a name, or is one of them but for a typing slip. Legal suffixes, AND and THE are left out of what was typed.

    It is asked about a name whose record has the typed ZIP code, and about a name that holds
    the typed number (name_or_zip_code). The every-word test alone would be too strict there:
    "zentriq pools" is ZENTRIQ POOL'S but for a letter. With no test at all, a ZIP code would put any name before the one meant.
    """
    words = key.split()
    return all(any(jaro_winkler_similarity(typed, word) >= TYPING_SLIP for word in words) for typed in typed_words(search_key))


def name_fits(typed_name: str, name: str) -> bool:
    """fits_the_typed_name() for two names as they are written, with JOES and JOE'S as one word."""
    return any(fits_the_typed_name(name_key(typed), name_key(known)) for typed, known in possessive_readings(typed_name, name))


def place_for_order(candidate: Candidate) -> int:
    """Step (2) of rule S2 as question Q105 amended it: 0 when the typed ZIP code agrees, 1 when the city does, 2 when neither does.

    Andres chose on Dec 24, 2026 that an exact ZIP code ranks first. It is the most exact
    place a person can type. It counts only for a company with a name that fits the typed one
    (fits_the_typed_name), registered or a trade name. Two ZIP codes agree when they are EQUAL. Counting the ones that
    share their first three digits as near was measured the day before: more companies lost
    first place with it, so it is not done, and nothing here knows how far one ZIP code is from another.
    """
    if candidate.zip_comes_first:
        return 0
    return 1 if city_agrees_for_order(candidate) else 2


def holds_every_word_for_order(candidate: Candidate) -> bool:
    """Step (1) of rule S2, as leg F2 amended it: the company's registered name holds every typed word, OR one of its active trade names does.

    Since Dec 18, 2026 a company that trades under the typed name to within
    TRADE_NAME_FIRST_WITHIN points passes this step too. A typed SUNNY SUB is that near the
    trade name SUNNY SUBS without holding its word, and typed_trade_names_first() could not
    move up a company that this step had already put in the lower group.

    This is for the ORDER of the candidates and for nothing else. match_level() reads
    exact_name and city_match alone, so a trade name never raises a level (rule S4).
    """
    return candidate.every_word or candidate.trade_every_word or candidate.trades_under_typed_name


def through_a_trade_name_alone(candidate: Candidate) -> bool:
    """True when the company owes its place to a trade name and not to its own registered name.

    Two cases, and in both the registered name does NOT hold every typed word:
      - the company's trade name holds every typed word, so it passes step (1) of rule S2
        through the trade name alone;
      - or the company is in the pool only because the trade-name step found it: the
        question asked of the registered names did not bring it back, and its trade name
        is near the typed name without holding every word of it.
    The first case does not ask who found the company: a company that BOTH questions
    returned, whose registered name lacks a typed word and whose trade name holds them all,
    is there through its trade name alone too, with found_by_registered_name True.
    Such a company stands AFTER the companies that are there by their own registered names,
    within the same step of the order (see by_words_then_city), and it is ordered by its
    trade name. A company's own name is its own record. A trade name is another record,
    which says the company is registered to trade under the name and not that it does.

    What this does and does not keep from before leg F2. A company with no trade name is
    ordered against every other such company exactly as it was. A company can still stand
    lower than it did. Four ways are known, and the tests show each one. The review found
    this list short twice, so read it as what is known and the sort key as the rule:
      - a company NONE of whose names, registered or trade, holds every typed word now
        stands below every company with a trade name that holds them all, with a city
        given or without one, because step (1) comes first. The typed name ACME ROOFING
        puts a company trading as ACME ROOFING above ACME ROOF REPAIR INC;
      - with a city given, a company in that city that is there through a trade name
        stands above a company elsewhere in the same group of step (1), because the city
        comes before step (3). That holds whether or not its trade name holds every word;
      - a company whose REGISTERED name holds every typed word, and that the question asked
        of the registered names did not return (its limit was full, or the name fell
        under that question's word-similarity cut-off), now joins through its trade name. It is there by its own
        name and takes the place that name gives it, which can be above a company that
        was found before;
      - the companies a trade name lifts into the first group of step (1) are ordered among
        themselves by the trade name's similarity (step 4), so one of them can stand below
        another that it stood above when both were ordered by their registered names.
    And a company the search already found, whose own name lacks a typed word, moves UP
    into the first group of step (1) when its trade name holds them all.
    """
    if candidate.trade_name is None or candidate.every_word:
        return False
    return candidate.trade_every_word or not candidate.found_by_registered_name


def similarity_for_order(candidate: Candidate) -> int:
    """Step (4) of the order: the trade name's similarity for a company that is there through a trade name alone, and the registered name's for every other company.

    For the ORDER only: the reason a page gives about the name still reports the registered
    name (see evidence), and the trade name has a line of its own.
    The first version of leg F2 took the higher of the two for every company. A trade name
    has no legal ending, so a company that trades under exactly the typed name measured
    100, and the company whose REGISTERED name is the typed name measured a little less
    (ACME ROOFING against ACME ROOFING LLC). On Dec 4, 2026 the live search for a restaurant
    brand then listed four of the brand's operators above the brand's own company, the only
    Strong match on the page. A registered name is now compared with registered names only.
    """
    return candidate.trade_similarity if through_a_trade_name_alone(candidate) else candidate.similarity


def by_similarity_then_city(candidate: Candidate) -> tuple:
    """Search version 1's order, as a sort key: the highest similarity first, then a company in the city given, then the document number.

    Python sorts tuples left to right. The minus sign puts 95 before 88, and False sorts
    before True, so "not city_match" puts a city match first. The document number is a fixed
    order, so a rerun can never flip two equal candidates. City breaks a tie and is never a
    filter: a company's registered city is its principal address, which can differ from the
    job site. The app used this order until leg D3, and it is kept so that the evaluation
    can score it beside the app's (--try-order v1) and so that its tests still run.
    """
    return (-candidate.similarity, not candidate.city_match, candidate.company.document_number)


def by_words_then_city(candidate: Candidate) -> tuple:
    """Working rule S2, as a sort key. THE ORDER THE APP USES since leg D3 (Phase D rule S13; see RANK_ORDER).

      1. a company whose name holds every typed word comes first, and since leg F2 so does a
         company with an active TRADE name that holds every typed word
         (holds_every_word_for_order above; "not ..." is False for both);
      2. then a company with the typed ZIP code, as its principal ZIP code or as the mailing
         ZIP code of a trade name, when a name of the company fits the typed one (question
         Q105; place_for_order above), and then a company whose principal city agrees with the city given, or whose name holds
         every word of that city (Phase D rule S14), or, since leg F3, whose trade name
         holds every typed word on a registration whose county or mailing city is the
         place given (rule P6; city_agrees_for_order above);
      3. then, since leg F2, a company that is there by its own registered name comes
         before one that is there through a trade name alone (through_a_trade_name_alone
         above; False sorts before True). Among the companies of step 1's first group
         that means: the ones whose REGISTERED name holds every typed word first. Among
         the rest it means: the ones the question asked of the registered names returned
         first. The city still comes first: with a city given, a shop's operator in that
         city stands above a namesake elsewhere;
      4. then the higher Jaro-Winkler similarity (the minus sign puts 95 before 88): of the
         trade name for a company that is there through a trade name alone, and of the
         registered name for every other (similarity_for_order above);
      5. then the similarity of the REGISTERED name. It only matters among companies that are
         there through a trade name alone: a brand's shops are run by many companies, each
         registered to trade under exactly the brand's name, so step 4 ties them all;
      6. then the document number, a fixed order, so a rerun can never flip two equal candidates.

    For a company with no trade name, steps 3 and 5 change nothing, so two such companies
    stand in the order rule S2 gave them before leg F2. A company's place can still change:
    the docstring of through_a_trade_name_alone above lists the cases that are known.

    The key is not the whole order. Since Dec 18, 2026 rank() also passes the sorted list to
    typed_trade_names_first() below, which puts the companies that trade under the typed name
    at the top of their group of steps 1 and 2, under the group's exact registered names.
    And when a second lookup, for the other spelling of an "and", adds companies,
    search_pool() lets a longer name pass the ones under the typed name on the page only by the typed ZIP code
    (typed_names_keep_their_places).

    Status is not in the key. Until Dec 17, 2026 it was nowhere in the order, so that a
    dissolved client was never hidden behind an active namesake. It now breaks a tie: rank() passes the list this key sorted to active_before_inactive() below,
    which moves an active company above an inactive one among companies that match the typed
    name equally or nearly equally (question Q113).
    """
    return (not holds_every_word_for_order(candidate), place_for_order(candidate), through_a_trade_name_alone(candidate),
            -similarity_for_order(candidate), -candidate.similarity, candidate.company.document_number)


def by_city_then_words(candidate: Candidate) -> tuple:
    """The one variant working rule S3 allowed: rule S2 with its first two parts swapped. Not used by the app.

    A company in the city given comes first, then one whose name holds every typed word,
    then the higher similarity, then the document number. It reads the PRINCIPAL city alone,
    exactly as leg D1 measured it. Rule S14 amended step (2) of rule S2 and nothing else, so
    a city in a company's name does not count here, and --try-order s2-city-first still
    scores the variant that was measured on Nov 25, 2026.
    """
    return (not candidate.city_match, not candidate.every_word, -candidate.similarity, candidate.company.document_number)


ACTIVE_FIRST_WITHIN = 2
# How many points of similarity, of 100, still count as "nearly equal" when an active company is
# put before an inactive one (active_before_inactive below; question Q113, Dec 17, 2026).


def active_before_inactive(candidates: list[Candidate], within: int = ACTIVE_FIRST_WITHIN) -> list[Candidate]:
    """Put an active company before an inactive one among candidates that match the typed name equally or nearly equally. Nothing else moves.

    `candidates` is a list by_words_then_city has sorted, and rank() calls this once. It is
    not written to be applied twice: a band is measured from its leader, and after one pass
    a band's first company is no longer its nearest. The rule (question Q113, built on
    Dec 17, 2026, when Andres asked for it) reads two things as "equal or nearly equal", and
    both only among companies of one GROUP (tie_group): they agree on steps 1 to 3 of rule
    S2, which are that every typed word is held or not, the place agrees or not, and the
    company is there by its own name or through a trade name alone, and they agree on
    whether the PRINCIPAL city is the place given, which is what a match level reads.

      1. THE EXACT NAME (exact_names_active_first). Companies whose name is the typed name
         once legal endings are left out match equally, whatever their similarity: the
         similarity differs only by the ending. The typed name ZENTRIQ ROOFING is 96 against
         ZENTRIQ ROOFING CO and 93 against ZENTRIQ ROOFING COMPANY, and a contractor rarely
         types the ending. Among them an active company stands before an inactive one,
         as long as only companies of their own group stand between the two.
      2. A LONGER NAME (near_names_active_first). The other companies are cut into BANDS,
         from the top. A band starts at a company that is not in a band yet, its leader.
         The companies right after the leader join its band for as long as each one agrees
         with it on the group, does not have the exact name, and has a similarity (step
         4 of rule S2, similarity_for_order) no more than `within` points under the
         LEADER's. The first company that fails a test ends the band. Inside a band the
         active companies come first.

    In part 2 the active companies of a band keep the order they had among themselves, and
    so do the rest. Part 1 can move an active company with the exact name past longer names
    of its group, other active ones included, and exact_names_active_first says when.

    Why 2 points for the longer names: `within` is the widest gap that is still "the same
    strength". Names in one group that differ by one short word or one letter stand 1 or 2
    points apart (ZENTRIQ ROOFING & REMODELING INC 90, ZENTRIQ ROOFING & INSULATING
    COMPANY 88). The widths 0 to 6, 8 and 10 were scored on Dec 17, 2026 on the 1,000
    held-out notes, the five-tries panel and the checked test set, and the report of leg I1
    (docs/legs/i1-active-first.md) gives the table. No width made a count worse, and 2 is
    the narrowest width at which both checked cases that were second came first. A wider
    band put at most two more notes of the 1,000 first and one more in the first five, and
    at that width status would carry a company past a name that is clearly nearer, so it
    was not taken.

    What status can never do: lift a company whose name lacks a typed word above one that
    holds them all, lift one elsewhere above one in the place given (by step 2 of rule S2,
    or by its principal city), lift one that is there through a trade name alone above one
    that is there by its own name, lift a longer name above an exact name that stood above
    it, or lift a longer name past a name more than `within` points nearer than its band's
    leader. Two exact names it reorders have the same match level, and so do two longer
    names of a band; a longer name that an exact name passes has a lower one. So status
    never puts a lower level above a higher one. A dissolved client with the exact name therefore keeps its
    place above every longer name it stood above, and no company is ever left out: an
    inactive one keeps its place or moves down, with "Inactive with the state" beside its
    name (rule S10). The order by_words_then_city gives can itself put a longer name above
    an exact name with a long ending (ZENTRIQ ROOFING II CO, 94, above ZENTRIQ ROOFING
    INCORPORATED, 90), and this function does not undo that.

    A company with no status on record is not treated as active, and is not called inactive
    either (CLAUDE.md rule 3): it stays in the order it had among the inactive ones.
    """
    return near_names_active_first(exact_names_active_first(candidates), within)


def exact_names_active_first(candidates: list[Candidate]) -> list[Candidate]:
    """Part 1 of active_before_inactive: among the exact names of one group that stand with only their own group between them, the active companies move up to stand before the first one that is not active.

    The exact names of a group need not stand side by side: ZENTRIQ ROOFING INCORPORATED
    scores 90 against the typed ZENTRIQ ROOFING, under longer names such as ZENTRIQ ROOFING
    II CO (94). An active company with the exact name passes those too on its way up, even
    by more than ACTIVE_FIRST_WITHIN points and whatever their status. So the order of two
    companies can depend on a third (and once an exact name has moved out from between two
    longer names, those two can share a band in part 2): with an inactive ZENTRIQ ROOFING
    CO (96) at the top, the active INCORPORATED stands above II CO, and with no inactive
    exact name above it, it stays under II CO where the similarity put it. It was chosen
    over the other way to put an active exact name before an inactive one, which is to
    move the inactive one DOWN past the longer names, because that would put a dissolved
    client with the exact name under companies with other names. A company that is passed
    is in the same group, so its match level is the lower of the two or the same, never the
    higher. It moves down one place and keeps its order.

    The walk up stops at the first company of another group. Groups that differ only by
    the principal city stand mixed in the sorted list, so an inactive company with the
    exact name that stands above a company of another group is out of reach, and the
    active one stays under both. Status is then not applied at all, which is the safe side.
    """
    ordered: list[Candidate] = []
    for candidate in candidates:
        place = None
        if candidate.exact_name and not is_not_active(candidate):
            group = tie_group(candidate)
            at = len(ordered)
            while at > 0 and tie_group(ordered[at - 1]) == group:      # walk up through the companies of this group that stand right above
                at -= 1
                if ordered[at].exact_name and is_not_active(ordered[at]):
                    place = at                                         # the highest exact name there that is not active
        if place is None:
            ordered.append(candidate)
        else:
            ordered.insert(place, candidate)                           # everything from that place on moves down one, and the next active one lands after this one
    return ordered


def near_names_active_first(candidates: list[Candidate], within: int = ACTIVE_FIRST_WITHIN) -> list[Candidate]:
    """Part 2 of active_before_inactive: among longer names that stand side by side within `within` points of the first of them, the active companies come first."""
    ordered: list[Candidate] = []
    band: list[Candidate] = []
    for candidate in candidates:
        if band:
            leader = band[0]
            joins = (not candidate.exact_name and tie_group(candidate) == tie_group(leader)
                     and similarity_for_order(leader) - similarity_for_order(candidate) <= within)
            if not joins:                                          # close the band that is open
                ordered.extend(sorted(band, key=is_not_active))    # sorted() is stable, so equal keys keep the order they came in
                band = []
        if candidate.exact_name:                                   # an exact name is in no band: part 1 has placed it, and no longer name passes it
            ordered.append(candidate)
        else:
            band.append(candidate)
    ordered.extend(sorted(band, key=is_not_active))
    return ordered


def tie_group(candidate: Candidate) -> tuple:
    """What two candidates must share before status may decide between them: steps 1 to 3 of rule S2, and whether the principal city agrees.

    Step 2 of rule S2 counts a place in three ways: the company's principal city, a city
    among the words of its name (rule S14) and the place on a trade name's registration
    (rule P6). A match level reads the principal city alone (match_level). Without the last
    part here, an active company elsewhere whose NAME holds the city would stand in one
    group with an inactive company IN the city, and status would put a Likely above a
    Strong. With it, two exact names of a group have the same level, and so do two longer
    names of a group; a longer name has a lower level than an exact name of its group.
    """
    return (*by_words_then_city(candidate)[:3], candidate.city_match)


TRADE_NAME_FIRST_WITHIN = 2
# How far under 100 a trade name's similarity may be and still count as the name the person
# typed (Andres, Dec 17, 2026: "an exact match, or within 2 of 100 similarity points"). On this
# scale two points are about one letter added or dropped at the end of a name of a dozen
# letters: a typed SUNNY SUB against the trade name SUNNY SUBS. A second word is further off
# than that, so SUNNY SUBS BARTRAM PARK is not "the typed name" for a typed SUNNY SUBS.


def typed_trade_names_first(candidates: list[Candidate]) -> list[Candidate]:
    """Put the companies that trade under the typed name at the top of their group, under the group's exact registered names.

    `candidates` is the list by_words_then_city sorted and active_before_inactive() then
    went over, and rank() calls this once, last. A GROUP here is the companies that agree on
    steps 1 and 2 of rule S2: every typed word is held or not, and the place agrees or not.
    The sort has put each group in one run. A run with no company that trades under the
    typed name is left exactly as it is. In a run that has one, the order becomes:
      1. the companies whose REGISTERED name is the typed name (exact_name), in the order
         they had;
      2. the companies that trade under the typed name (trades_under_typed_name) and are
         not in part 1, an active one ahead of one that is not active only past neighbours of
         its own level (active_first_at_each_level), and otherwise in the order they had;
      3. everyone else, in the order they had.

    Why (Dec 18, 2026). A person types the name on the sign, which is often a trade name, and
    the company that registered it has a legal name that looks nothing like it. Until this
    rule such a company stood under every company of its group that is there by its own
    registered name, however loosely that name fits (step 3 of rule S2): a search for one
    shop put its operator fourth, under three longer names. Andres asked for the company at
    the top of the list, above the companies matched only by a similar registered name, with
    the city and then active above inactive as the order among such companies. What was
    built differs from that in the places below, and question Q139 in
    docs/open_questions.md holds them for him:
      - the rule does not come before the city. With it first, two checked cases fell from
        first to sixth: a brand's shops are each registered to trade under exactly the
        brand's name, so the shops elsewhere stood above the one company in the city typed.
        This pass works inside a group of steps 1 and 2 and never across two. Step 1 itself
        changed with it, in one way that does cross the city: holds_every_word_for_order()
        counts a trade name within two points as the typed name, so a company trading as
        ZEPHYR LANES, for a typed ZEPHYR LANE, is now in the upper group of step 1 although
        that trade name lacks the typed word. It stands above a company in the city typed
        whose own name lacks a typed word too. Before this rule both were in the lower
        group and the city decided between them;
      - a company whose REGISTERED name is the typed name stands above a company that only
        trades under the name. It is the Strong match of such a list, and since Dec 4, 2026
        it leads its list (similarity_for_order says what happened that day). Part 1 holds
        EVERY exact name of the group and not only the ones that already led it: the
        sort orders registered names by similarity alone, an exact name with a long legal
        ending can measure under a longer name, and the first review round showed five
        operators of one trade name pushing such a company from second place to seventh.
        So in a group with a company in part 2, an exact name can move UP past a longer
        name, and a company of part 2 that stood above an exact name moves down past it;
      - only the trade name a candidate CARRIES counts. A company can hold a registration
        of exactly the typed name and carry another, longer one, because the longer one is
        registered in the place typed, or hold one a letter off and carry a longer one that
        holds every typed word (best_trade_names prefers both). Its card shows the longer one, so
        it is not moved: a company never stands first for a registration its card does not
        show (CLAUDE.md rule 3). It keeps the place the carried registration earns.

    Why the active ones lead part 2: this rule counts every trade name there as the typed
    name, the one at 98 and the one at 100 alike, so it has nothing about the name to order
    them by. And active_before_inactive() never compared them when one is there by its own
    name and another through its trade name alone (they are in different tie groups).

    Why a pass over the sorted list and not one more part of the sort key: a key part for
    "has the typed name" would put every exact name above every longer one in EVERY group,
    which changes the order of lists that hold no trade name at all. This pass changes a
    group only when a company in it trades under the typed name. Like every trade-name
    field it is for the ORDER only: match_level() reads exact_name and the principal city,
    so trading under the typed name raises no level (rule S4).
    """
    result: list[Candidate] = []
    start = 0
    while start < len(candidates):
        group = by_words_then_city(candidates[start])[:2]              # steps 1 and 2 of rule S2
        end = start
        while end < len(candidates) and by_words_then_city(candidates[end])[:2] == group:
            end += 1
        run = candidates[start:end]
        trading = [c for c in run if c.trades_under_typed_name and not c.exact_name]   # part 2 of the docstring
        if trading:
            exact = [c for c in run if c.exact_name]                   # part 1
            others = [c for c in run if not c.exact_name and not c.trades_under_typed_name]   # part 3
            run = exact + active_first_at_each_level(trading) + others   # each part in the order it had, but for the status step inside part 2
        result += run
        start = end
    return result


def active_first_at_each_level(trading: list[Candidate]) -> list[Candidate]:
    """The companies of part 2, with an active one moved ahead of one that is not active only past neighbours of its own level.

    Two companies of one group can still differ in what sets their level: one has its
    PRINCIPAL city in the place typed (city_match, which makes it Likely), the other is in
    the group because a trade name's registration names the place (which makes nothing: it
    stays Possible). Status must never put the lower level above the higher one, which is
    the promise active_before_inactive() makes for its own pass, and it keeps it the same
    way: it stops at the first company of another kind. So the list is read as stretches of
    neighbours whose principal city agrees alike, and the active ones lead inside each
    stretch. No company leaves its stretch, so none passes a company of another level, in
    either direction. An inactive Likely, an active Possible and an active Likely, in that
    order, stay in that order: the second review round's first answer moved the last one
    to the front and so dropped the first one under the Possible.
    """
    result: list[Candidate] = []
    start = 0
    while start < len(trading):
        end = start
        while end < len(trading) and trading[end].city_match is trading[start].city_match:
            end += 1
        result += sorted(trading[start:end], key=is_not_active)    # sorted() is stable: the active ones first, otherwise the order they had
        start = end
    return result


def is_not_active(candidate: Candidate) -> bool:
    """False for an active company, so that sorting by it puts the active ones first (False sorts before True)."""
    return candidate.company.status_code != "A"


RANK_ORDER = by_words_then_city
# The order the app's name search uses: rule S2, switched on in leg D3 by Phase D rule S13
# (question Q52, answered by Andres on Nov 26, 2026: yes, if it passes the gate of rule S17).
# It passed. With rules S11 and S12 built, the scratch script of rule S17 found no checked case
# worse than on main at 051a928, by rank or on the page, and checked case 11 ("v pizza orlando")
# went from 17th to first. Until then this line named search version 1's order: on Nov 25, 2026
# rule S2 had moved checked case 9's expected company from first to second ON THE PAGE, because
# the page then showed its five companies by match level, and rule S12 removed that cause.


def best_trade_names(business_name: str, trade_names: list[tuple[Company, TradeName]], city: str = "", zip_code: str = "") -> dict[str, tuple[TradeName, bool, int]]:
    """For each company, the one ACTIVE trade name that fits the typed name best, with its two scores.

    The answer maps a document number to (trade name, holds every typed word, similarity).
    A company can be registered under many names, and a candidate carries one: first a name
    that holds every typed word, then among those a name whose registration's mailing ZIP
    code is the one typed (question Q105), then (leg F3, rule P7) one whose
    registration's county or mailing city is the place given, then the higher similarity,
    then the registration that runs longest, so that a name registered again is not shown by
    the one that ran out, then the registration number, a fixed order, so a rerun can never pick another. A trade name that is not
    active is skipped here, whatever the backend handed over: the database's query already
    leaves those out, and this is the second lock on the same door.

    Why the place is in the choice: a company can hold several registrations of one brand,
    one for each shop. The registration whose place moves the company up the list must be
    the one the candidate carries and the card shows, or a card could name one registration
    while the order was decided by another. A place only counts on a name that holds every
    typed word, here as in rank(): the place of a name that is merely near the typed name
    moves no company (rule P6), so it must not decide which name is carried either. The
    first review round found that it did, and that a company found through near names alone
    could then carry the less similar one and stand lower for no rule's sake. With no city
    given nothing agrees, the second term is the same for every name, and the choice is
    exactly what it was before leg F3.
    """
    best: dict[str, tuple[tuple, TradeName, bool, int]] = {}       # document number → (sort key, trade name, every word, similarity)
    for company, trade_name in trade_names:
        if trade_name.status != "active":                          # a cancelled or expired name is not a name the company trades under today
            continue
        every_word = name_holds_every_word(business_name, trade_name.trade_name)
        similarity = name_similarity(business_name, trade_name.trade_name)
        place_agrees = every_word and trade_place_agreement(city, trade_name) is not None   # rule P7: False for every name when no city was given, and for a name that lacks a typed word
        zip_agrees = zip_code_matches(zip_code, trade_name.mailing_zip) and name_fits(business_name, trade_name.trade_name)
        sort_key = (not every_word, not zip_agrees, not place_agrees, -similarity, -(trade_name.expiration_date or date.min).toordinal(), trade_name.registration_number)
        held = best.get(company.document_number)
        if held is None or sort_key < held[0]:                     # tuples compare left to right, so the smaller key is the better fit
            best[company.document_number] = (sort_key, trade_name, every_word, similarity)
    return {number: (trade_name, every_word, similarity) for number, (_, trade_name, every_word, similarity) in best.items()}


def rank(companies: list[Company], business_name: str, city: str = "", limit: int | None = SHORTLIST_SIZE,
         order: Callable[[Candidate], tuple] = RANK_ORDER,
         trade_names: list[tuple[Company, TradeName]] | None = None, zip_code: str = "") -> list[Candidate]:
    """Step 2: score a pool of companies against the typed name and keep the best `limit` (all of them when limit is None).

    The order is RANK_ORDER, rule S2's, and then active_before_inactive(), which puts an
    active company before an inactive one among near-equal matches. `order` exists so that
    the evaluation can sort the same pool by search version 1's order or by rule S2's
    variant and show the result beside the app's. The app never passes it. The two other
    orders are kept as they were measured, so status reorders nothing in them.

    `trade_names` is what the trade-name step found (leg F2): pairs of a company and one of
    its active trade names. A company found ONLY through a trade name joins the pool here,
    and a company found both ways is in the pool once, with its trade name beside it.
    """
    found = best_trade_names(business_name, trade_names or [], city, zip_code)
    pool = {company.document_number: company for company in companies}   # a dict keeps the order things were put in, and each document number once
    by_registered_name = set(pool)                                 # the companies the registered-name step brought back, before the trade-name step adds any
    for company, _ in trade_names or []:
        if company.document_number in found:                       # only a company whose trade name was kept: one with nothing but inactive names does not join
            pool.setdefault(company.document_number, company)      # setdefault adds the company only when it is not in the pool yet
    candidates = []
    for company in pool.values():
        trade_name, trade_every_word, trade_similarity = found.get(company.document_number, (None, False, 0))
        agreement = trade_place_agreement(city, trade_name) if trade_every_word else None   # rule P6: a place on a registration whose name lacks a typed word says nothing about the name typed
        zip_match = zip_code_matches(zip_code, company.principal_zip)
        trade_zip_agrees = trade_name is not None and zip_code_matches(zip_code, trade_name.mailing_zip) and name_fits(business_name, trade_name.trade_name)
        every_word = name_holds_every_word(business_name, company.entity_name)
        candidates.append(Candidate(
            company=company,
            similarity=name_similarity(business_name, company.entity_name),
            city_match=city_matches(city, company.principal_city),
            city_in_short=same_city(city, company.principal_city) and not city_matches(city, company.principal_city),
            exact_name=same_name(business_name, company.entity_name),
            every_word=every_word,
            city_in_name=city_in_name(city, company.name_key),
            trade_name=trade_name, trade_every_word=trade_every_word, trade_similarity=trade_similarity,
            trade_place_agrees=agreement is not None, trade_place_by_county=agreement == "county",
            zip_match=zip_match, trade_zip_agrees=trade_zip_agrees,
            zip_comes_first=trade_zip_agrees or zip_match and any(name_fits(business_name, name) for name in (company.entity_name, trade_name.trade_name if trade_name else "")),
            trades_under_typed_name=trade_name is not None and trade_similarity >= 100 - TRADE_NAME_FIRST_WITHIN,   # the carried name, which is the one the card shows
            found_by_registered_name=company.document_number in by_registered_name or every_word,   # a name that holds every typed word is never said to be "not found": the registered-name step can leave such a company out, when its limit is full or the name falls under its word-similarity cut-off
        ))
    candidates.sort(key=order)
    if order is by_words_then_city:                                # the app's order. The two older orders stay as they were measured
        candidates = typed_trade_names_first(active_before_inactive(candidates))
    return candidates[:limit]                                      # a slice up to None is the whole list


BETWEEN_TWO_WORDS = re.compile(r"(?<=[A-Z0-9]) AND (?=[A-Z0-9])")
# The word AND with a word on both sides of it, in a simplified name. Only there does it stand where a "&" could.


def and_spellings(business_name: str) -> list[str]:
    """The simplified names step 1 is asked for: the typed name's, then the same name with its "and" written the other way.

    A register writes "Marlow and Finch" with the word or with a "&", and a contractor types
    either. name_key() turns "&" into a space, so MARLOW & FINCH is stored as MARLOW FINCH,
    and the four trigrams of a typed AND are then in no part of it. The word similarity of
    step 1 counts them as a difference. With fewer than 12 trigrams in the other words, which
    is about ten letters, that nearly always puts the stored name under the cut-off of 0.75
    although every other letter agrees (SMITH AND SONS against SMITH SONS is 0.714), and a
    somewhat longer name falls under it when a letter differs as well. The same happens the
    other way round, to a typed "&" and a registered AND. So step 1 is asked once for each
    spelling, and search_pool() says which of the answers are kept.

    A name with neither gives one spelling, so it is asked for once, as before. A name that
    holds both gives three: as typed, every one as "&", every one as AND.
    """
    typed = name_key(business_name)
    as_ampersand = BETWEEN_TWO_WORDS.sub(" ", typed)               # MARLOW AND FINCH becomes MARLOW FINCH, which is what "&" is stored as
    as_word = with_and_written_out(business_name)
    return list(dict.fromkeys([typed, as_ampersand, as_word]))     # a dict keeps the first of each and the order they came in


PLURAL_WORDS = frozenset("""
ACCESSORIES ACQUISITIONS ACRES ADVENTURES ADVISORS AESTHETICS APARTMENTS ASSETS ASSOCIATES ATLAS BRANDS
CABINETS CENTERS CHARLES CHARTERS CITRUS CLEANERS COMMUNICATIONS COMPANIES CONCEPTS CONSULTANTS CREATIONS
DAVIS DESIGNS DEVELOPERS DISTRIBUTORS DOORS DREAMS ELECTRONICS ENTERPRISES ESTATES EVENTS EXPERTS FARMS
FASHIONS FILMS FLOORS FLOWERS FOODS GARDENS GAS GIFTS GRAPHICS HANDS HOLDINGS HOMES IMPORTS IMPROVEMENTS
INDUSTRIES INNOVATIONS INSPECTIONS INSTALLATIONS INTERIORS INVERSIONES INVESTMENTS INVESTORS JAMES JONES LABS
LAKES LAS LOGISTICS LOS MINISTRIES MOTORS MULTISERVICES MYERS NAILS NAPLES OAKS OASIS OFFICES OPERATIONS PALMS
PARTNERS PARTS PAVERS PINELLAS PINES PLUS POOLS PRODUCTIONS PRODUCTS PROFESSIONALS PROMOTIONS PROPERTIES
RECORDS RENOVATIONS RENTALS REPAIRS RESOURCES SALES SERVICES SHORES SOLUTIONS SPECIALISTS SPORTS SPRINGS
STRATEGIES STUDIOS SUPPLIES SYSTEMS TECHNOLOGIES THOMAS TOURS TRANS VENTURES VILLAS WINDOWS WORKS
""".split())
# Words in S that a lookup never splits into two (possessive_spelling), because on the register
# they are hardly ever written with an 'S. SERVICES stands in 681,484 company names and SERVICE'S
# in 694. The list is every word in S, those in SS aside, that stood in 5,000 names or more on
# Dec 24, 2026, with an 'S in under 1 of 100. They are also the words whose lookup is slowest.
# Only the lookup reads this list: in the comparison SERVICES and SERVICE'S are one word.


def possessive_spelling(key: str) -> str:
    """A simplified name with every word that can hold an 'S split the way the register stores it: JOES PIZZA becomes JOE S PIZZA."""
    return " ".join(f"{word[:-1]} S" if can_hold_an_apostrophe(word) else word for word in key.split())


def can_hold_an_apostrophe(word: str) -> bool:
    """True for a word in S that a lookup splits, because it can be a name with its 'S closed up: JOES, and not GLASS or SERVICES.

    A word of two letters is not split, and a typed J'S is not asked for closed up either
    (LONGER_POSSESSIVE). J S SERVICES is the slowest kind of name there is:
    with that lookup "js services" took 8 seconds in place of 5 on a copy of the register. A
    J'S that the typed spelling finds still counts as JS. Of 110 such names typed without
    the apostrophe, 93 come first that way, 107 with the lookup, and 64 did before.
    """
    return len(word) > 2 and word.endswith("S") and not word.endswith("SS") and word not in PLURAL_WORDS


NEAR_WORD = 80
# From this Jaro-Winkler similarity on, a word of a registered name counts as the word that was typed:
# NOBLE for NOBLES is 96, SON for SONS 94, and CO for COMPANY 80. One initial for another is 0.


def near(typed_word: str, word: str) -> bool:
    """True when a word of a registered name is the typed word, or close enough to it (NEAR_WORD)."""
    return jaro_winkler_similarity(typed_word, word) >= NEAR_WORD


def joined_by_and(name: str) -> list[tuple[str, str]]:
    """The two words that each "and" of a name joins, a "&" read as the word: MARLOW & FINCH, INC. gives [(MARLOW, FINCH)]."""
    words = with_and_written_out(name).split()
    return [(left, right) for left, middle, right in zip(words, words[1:], words[2:]) if middle == "AND"]


def fits_but_for_the_and(typed_name: str, registered_name: str) -> bool:
    """True when a registered name can be the typed name, whichever way each of them writes its "and".

    Two things have to hold, each word to within NEAR_WORD. An "and" or a "&" of the
    registered name joins the same two words as one of the typed name, in the same order.
    And the registered name has every typed word, legal endings, AND and THE aside
    (typed_words). It may go on: IBIS & REED ROOFING, LLC fits a typed "Ibis and Reeds".
    One reading of an 'S is enough (possessive_readings): closed up, the "and" of JOE'S & SONS
    joins JOES and SONS, and as written it joins S and SONS, which a typed "joe s and sons" needs.
    """
    return any(joins_the_same_words(typed, registered) for typed, registered in possessive_readings(typed_name, registered_name))


def joins_the_same_words(typed_name: str, registered_name: str) -> bool:
    """The test of fits_but_for_the_and() for two names in one reading."""
    registered_words = name_key(registered_name).split()
    return (any(near(typed_left, left) and near(typed_right, right)
                for typed_left, typed_right in joined_by_and(typed_name) for left, right in joined_by_and(registered_name))
            and all(any(near(typed_word, word) for word in registered_words) for typed_word in typed_words(name_key(typed_name))))


POSSESSIVE_WORD = re.compile(f"[A-Z0-9]+{APOSTROPHE}S(?![A-Z0-9])")


def fits_but_for_the_apostrophe(typed_name: str, registered_name: str) -> bool:
    """True when a registered name can be the typed name, whichever of the two writes an 'S without its apostrophe.

    Two things have to hold, each word but for a typing slip. The registered name has every
    typed word (name_fits). And a typed word in S is a word that one of the two names writes
    with an 'S. Without that, "joe roofing" would bring in every JOE'S ROOFING.
    """
    possessives = {name_key(possessives_closed_up(word)) for name in (typed_name, registered_name) for word in POSSESSIVE_WORD.findall(name.upper())}
    typed = [word for word in typed_words(name_key(possessives_closed_up(typed_name))) if word.endswith("S")]
    return any(jaro_winkler_similarity(word, possessive) >= TYPING_SLIP for word in typed for possessive in possessives) and name_fits(typed_name, registered_name)


def fits_but_for_both(typed_name: str, registered_name: str) -> bool:
    """True when both tests above hold: JOE'S & SONS for a typed "joes and sons"."""
    return fits_but_for_the_and(typed_name, registered_name) and fits_but_for_the_apostrophe(typed_name, registered_name)


def other_spellings(business_name: str) -> list[tuple[str, Callable[[str, str], bool]]]:
    """The other simplified names step 1 is asked for, each with the test that a name it brings back has to pass.

    First the other spellings of an "and" (and_spellings). Then the same spellings with their
    'S written the other way, because the register's JOE'S PIZZA is stored as JOE S PIZZA: a
    typed "joes pizza" is asked for as JOE S PIZZA too, and a typed "joe's pizza" as JOES
    PIZZA. A name with no "and" and no word that can hold an 'S has none, so it costs no lookup.
    """
    typed, *by_and = and_spellings(business_name)
    if POSSESSIVE.search(business_name.upper()):
        by_apostrophe, *by_both = and_spellings(possessives_closed_up(business_name, LONGER_POSSESSIVE))
    else:
        by_apostrophe, *by_both = [possessive_spelling(key) for key in (typed, *by_and)]
    tests = [*((key, fits_but_for_the_and) for key in by_and), (by_apostrophe, fits_but_for_the_apostrophe), *((key, fits_but_for_both) for key in by_both)]
    asked: dict[str, Callable[[str, str], bool]] = {}
    for key, test in tests:
        if key != typed:
            asked.setdefault(key, test)                            # one question for each spelling, with the first test that names it
    return list(asked.items())


def under_the_typed_name(typed_name: str, candidate: Candidate) -> bool:
    """True when the company is registered under the typed name or trades under it, or within TRADE_NAME_FIRST_WITHIN points of it.

    Legal endings do not count on either side: MARLOW AND SONS LLC is 98 to a typed "Marlow
    and Son". "And" and "&" are one word here too (readings), so MARLOW & SONS LLC is as well.
    """
    registered = name_similarity_without_endings(typed_name, candidate.company.entity_name)
    return registered >= 100 - TRADE_NAME_FIRST_WITHIN or candidate.trades_under_typed_name


def typed_names_keep_their_places(typed_name: str, found: list[Candidate], everyone: list[Candidate]) -> list[Candidate]:
    """`everyone` in order, except that a longer name the other spelling brought back passes a company under the typed name only by the typed ZIP code.

    `found` is what the typed spelling brings back, in order, and `everyone` holds the
    companies that only the other spelling brings back as well. When a company on the page
    `found` makes is under_the_typed_name, three kinds of company come first, in the order
    of `everyone`: that page down to the last such company, every company in the typed place
    that is under the typed name, and every company with the typed ZIP code whose name fits
    the typed one (question Q105: an exact ZIP code ranks first).
    Everyone else follows. A namesake somewhere else is not lifted: for "Smith and Sons" and a
    city, a page of SMITH & SONS companies elsewhere would take the place of the one with a
    longer name in that city, which the first review found on the real register.

    Without this, rule S2 puts the typed city before the nearer name: for "Ibis and Reed" and
    a city, five IBIS & REED companies in that city, all with longer names, would take the
    page from IBIS AND REED, INC. of another city. Between IBIS AND REED, INC. and IBIS &
    REED, INC. the city does decide, because both are the name typed (question Q152).
    """
    places = [place for place, candidate in enumerate(found[:SHORTLIST_SIZE], start=1) if under_the_typed_name(typed_name, candidate)]
    if not places:
        return everyone
    on_the_page = {candidate.company.document_number for candidate in found[:max(places)]}

    def comes_first(candidate: Candidate) -> bool:
        return (candidate.company.document_number in on_the_page
                or place_for_order(candidate) < 2 and under_the_typed_name(typed_name, candidate)
                or candidate.zip_comes_first)

    return sorted(everyone, key=lambda candidate: not comes_first(candidate))   # sorted() keeps the order of equal keys, so each part stays in the order of `everyone`


def search_pool(backend: SearchBackend, business_name: str, city: str = "", pool: int = CANDIDATE_POOL,
                order: Callable[[Candidate], tuple] = RANK_ORDER, zip_code: str = "") -> list[Candidate]:
    """Both steps, keeping the WHOLE reranked pool. The shortlist is built from this, so that it can see every tie.

    Step 1 is asked once for each spelling of an "and" and of an 'S (other_spellings), up to
    `pool` names a question. Everything the typed spelling finds is kept. The others are asked
    for one reason, to find the same name registered with them, and two rules hold them to that:

      1. Of their answers only the ones that fit the typed name but for the "and" or the
         apostrophe are kept (other_spellings names the test for each). It can be a broad
         question: "Marlow and Company" is asked for as MARLOW COMPANY too, the lookup leaves
         a legal ending out, and so it brings back every kind of MARLOW.
      2. A longer name that they add passes a company that is on the page under the
         typed name only by the typed ZIP code (typed_names_keep_their_places).

    The reviews of this change found both cases on the real register. No saved test note
    shows either.

    Step 2 is the same for all of them: it compares each name with the typed one and counts
    "and" and "&" as one word, and JOES and JOE'S (readings).
    """
    if not name_key(business_name):                                # nothing to search for: no candidates, and no guess
        return []
    by_trade_name = getattr(backend, "by_trade_name", None)        # the trade-name step (leg F2). None for a backend that has none, or that switched it off
    typed, others = name_key(business_name), other_spellings(business_name)
    companies = backend.nearest(typed, pool)                       # step 1: the registered names near the typed name
    trade_names = by_trade_name(typed, pool) if by_trade_name else []   # and the active trade names near it, each with its company
    found = rank(companies, business_name, city, limit=None, order=order, trade_names=trade_names, zip_code=zip_code)
    added = [company for spelling, fits in others for company in backend.nearest(spelling, pool) if fits(business_name, company.entity_name)]
    added_trade_names = [(company, trade_name) for spelling, fits in others if by_trade_name
                         for company, trade_name in by_trade_name(spelling, pool) if fits(business_name, trade_name.trade_name)]
    if not added and not added_trade_names:                        # no other spelling, or nothing under it
        return found
    everyone = rank(companies + added, business_name, city, limit=None, order=order, trade_names=trade_names + added_trade_names, zip_code=zip_code)   # rank() lists a company once, however many questions found it
    return typed_names_keep_their_places(business_name, found, everyone)


MOST_BY_ONE_NAME = 2000
# How many registrations everyone_by_that_name() reads for one spelling. SALON and FLORIDA SERVICES have more.

ELISION = re.compile("^(O(?=[^AEIOU])|[DL](?=[AEIOU]))([A-Z]{4,})$")
# A word that can be a name with an apostrophe after its first letter: ONEIL and OBRIEN, DANGELO and LOREAL.


def everyone_by_that_name(backend: "PostgresBackend | FakeBackend", business_name: str) -> list[tuple[Company, TradeName | None]] | None:
    """Every company whose registered name or active trade name holds every typed word, or None when there are too many to read (decision d42).

    Step 1 looks for the names NEAREST to the typed one, and stops at a limit. So a typed "Gulf
    Builders" never brings back a GULF BREEZE BUILDERS, and a typed "Aztec" only 200 of 524.
    That is right for a list, and not enough to say that one company alone fits. This asks for
    the words themselves, with and without the apostrophe each of them can hide. A company
    comes once for each name that holds them, with the trade name when it is one.
    """
    typed = name_key(business_name)
    closed_up = name_key(re.sub("['\u2019]", "", business_name))    # a typed "O'Dell" can be ODELL
    asked = [(typed, ""), (closed_up, ""), *((key, "") for key, _ in other_spellings(business_name))]
    for word in typed.split():                                     # other_spellings() splits every word at once: "tonys builders" is TONY S BUILDER S there, and no name has both
        elided = ELISION.sub(r"\1 \2", word)
        for apart in (possessive_spelling(word), elided, possessive_spelling(elided)):
            if apart != word:
                asked.append((re.sub(rf"\b{word}\b", apart, typed), apart))
    spellings: dict[tuple[str, ...], tuple[str, str]] = {}
    for key, together in asked:
        spellings.setdefault(tuple(typed_words(key)), (key, together))   # AND is no typed word, so the two spellings of an "and" are one question
    everyone = []
    for spelling, together in spellings.values():
        if max(map(len, typed_words(spelling)), default=0) < 3:    # the index is made of runs of three characters, so it cannot look up a shorter word
            return None
        for found in (backend.registered_with(spelling, MOST_BY_ONE_NAME, together), backend.trading_with(spelling, MOST_BY_ONE_NAME, together)):
            if len(found) >= MOST_BY_ONE_NAME:
                return None
            everyone += found
    return everyone


def name_or_zip_code(backend: SearchBackend, business_name: str, zip_code: str, name_with_zip: str) -> tuple[str, str]:
    """The business name and the ZIP code to search with, once it is settled what a number in a typed name is (question Q105).

    "zentriq 33109" can mean Zentriq in that ZIP code, or a business registered as ZENTRIQ
    33109: a chain numbers its stores, and some names hold a ZIP code. The register can
    tell. When a registered name or an active trade name holds that very number and every
    other typed word, but for a typing slip, the number is a part of the name, and the search
    is the one from before ZIP codes were read. Otherwise it is a ZIP code. Without the slip,
    a misspelled "33109 investmnts" was searched as INVESTMNTS, and 33109 INVESTMENTS LLC
    left the page: of 552 such names typed with one letter missing, 159 were among the first
    five, where 383 had been before ZIP codes were read (the check of Dec 24, 2026).
    `name_with_zip` is the name as the model read it, with the number in it, and "" when the
    number stood somewhere else. Then the register is not asked.

    Of a company with several trade names, only the one the search carries is looked at, and
    with a slip that is the one most like the typed name (best_trade_names).

    A closed company's name counts too, because Datum shows inactive companies. So a name
    that holds the number by chance keeps the ZIP code from counting, as before.
    """
    for found in search_pool(backend, name_with_zip) if name_with_zip else ():
        names = [found.company.entity_name, *([found.trade_name.trade_name] if found.trade_name else [])]
        # The number is compared whole: one digit away is another store, or another ZIP code.
        if any(zip_code in name_key(name).split() and name_fits(name_with_zip, name) for name in names):
            return name_with_zip, ""
    return business_name, zip_code


def search(backend: SearchBackend, business_name: str, city: str = "", limit: int = SHORTLIST_SIZE, pool: int = CANDIDATE_POOL) -> list[Candidate]:
    """Both steps, keeping the best `limit` candidates in rank order. These are the five a page shows, top to bottom, and what the evaluation scores."""
    return search_pool(backend, business_name, city, pool)[:limit]


def match_level(candidate: Candidate, city_given: bool) -> str:
    """Turn the evidence into a level. Rules, not tuned numbers, so they are easy to explain.

    Strong    the same name, and the city agrees (or no city was given)
    Likely    one of the two signals
    Possible  only a similar-looking name
    "The city agrees" means the company's PRINCIPAL city (city_match). A city found among
    the words of a company's name (city_in_name, rule S14) moves the company up the list
    and never changes its level: rule S4 keeps the levels as they were. The same holds for a
    place on a trade name's registration (trade_place_agrees, leg F3's rule P8).
    A level is shown with its evidence and never as a percentage: a percentage would claim
    "right N% of the time", and nothing measured backs that up.
    """
    if candidate.exact_name and (not city_given or candidate.city_match):
        return "Strong"
    if candidate.exact_name or candidate.city_match:
        return "Likely"
    return "Possible"


def evidence(candidate: Candidate, city_given: bool, status_marked: bool = False, trade_name: bool = False) -> list[str]:
    """What a page says beside a company, in words the contractor can check: the name, the city when one was given, and the status.

    These are the three lines report.py has given since October. Only the first two are
    behind the match LEVEL: match_level() reads the name and the principal city, and never
    the status, which is a fact about the company and not about the match. Leg D3 added a
    fourth line, shown only when it applies: the words of the city given are in the
    company's name (Phase D rule S14). That one is a reason for the company's PLACE on the
    list and not for its level, and the line about the principal city is still given beside it.
    Leg F2 added a fifth, also a reason for the place and not for the level: the company is
    registered with the state to trade under a name close to the one typed
    (trade_name_evidence below). It is given only when `trade_name` is True, because it is
    a statement of ANOTHER record, the fictitious-name registration, with a source and a
    fetch time of its own. A caller that asks for it must show it with that source, as
    report_builder.candidate_for_page does. The two callers that join the reasons into one
    sentence under the company's source, the line of a report that says how its company was
    identified and the terminal's question about a Possible match, leave it False, so that
    nothing is stated under a source it did not come from (CLAUDE.md rule 3). Leg F2 also
    changed the first reason for one kind of company: one that only the trade-name step
    brought back, and whose registered name lacks a typed word, is not said to have a
    similar name. Two gaps in the data are
    said plainly and never filled in (CLAUDE.md rule 3): a company with no principal city on
    record is not "registered in None", and a company with no status on record is not called inactive.
    The words themselves live in wording.py, with every other sentence a contractor can be shown.

    `status_marked` is for a SHORTLIST (working rule S10, leg D2). A shortlist says "Inactive
    with the state" beside an inactive company's name, and so it passes True, and that
    company's status is left out of the reasons: it is said once, where it is seen first.
    Every other caller leaves it False and gets all three reasons, as before: the line of a
    report that says how its company was identified, and the terminal's question about a
    Possible match, keep every fact they had.
    """
    if candidate.exact_name:
        reasons = [wording.EVIDENCE_EXACT_NAME]
    elif candidate.found_by_registered_name:
        reasons = [wording.EVIDENCE_SIMILAR_NAME.format(similarity=candidate.similarity)]
    else:                                   # leg F2: only a trade name brought this company back, and its registered name does not hold every typed word, so the name is not called similar
        reasons = [wording.EVIDENCE_NAME_NOT_FOUND.format(similarity=candidate.similarity)]
    trade_name_line = trade_name_evidence(candidate) if trade_name else None   # leg F2: said right after the line about the registered name, and only when it was asked for
    if trade_name_line:
        reasons.append(trade_name_line)
        trade_place_line = trade_place_evidence(candidate)     # leg F3, rule P10: directly under the trade-name line, and left out wherever that line is left out
        if trade_place_line:
            reasons.append(trade_place_line)
        trade_zip_line = trade_zip_evidence(candidate)
        if trade_zip_line:
            reasons.append(trade_zip_line)
    if candidate.zip_match:                 # said only when it agrees: with no ZIP code typed, or another one on record, there is no line
        reasons.append(wording.EVIDENCE_ZIP_MATCHES)
    if city_given:
        state = (candidate.company.principal_state or "").strip()
        if (candidate.city_match or candidate.city_in_short) and state.upper() not in ("", "FL"):      # decision d76
            reasons.append(wording.EVIDENCE_CITY_IN_ANOTHER_STATE.format(city=candidate.company.principal_city, state=state))
        elif candidate.city_match:
            reasons.append(wording.EVIDENCE_CITY_MATCHES)
        elif candidate.city_in_short:
            reasons.append(wording.EVIDENCE_CITY_IN_SHORT.format(city=candidate.company.principal_city))
        elif candidate.company.principal_city:
            reasons.append(wording.EVIDENCE_OTHER_CITY.format(city=candidate.company.principal_city))
        else:
            reasons.append(wording.EVIDENCE_NO_CITY)
        if candidate.city_in_name:          # rule S14: said beside the line about the principal city, never in its place. It explains the company's place on the list
            reasons.append(wording.EVIDENCE_CITY_IN_NAME)
    status = candidate.company.status_code
    if not (status_marked and status == "I"):   # on a shortlist an inactive company's status is the mark beside its name, so it is not said a second time
        reasons.append(wording.EVIDENCE_ACTIVE if status == "A" else wording.EVIDENCE_INACTIVE if status == "I" else wording.EVIDENCE_NO_STATUS)
    return reasons


def trade_name_evidence(candidate: Candidate) -> str | None:
    """The one line a page says about a company's trade name, or None when the search found none for it (leg F2).

    The line says what the state's register says: the company is registered to trade under
    the name. It gives the registration number, so a reader can look the registration up, and
    the page it is looked up on is the source of the line's Fact. It is a reason for the company's PLACE on the list and never
    for its level, like the line about a city in a name (rule S4). The words live in
    wording.py. A page turns this line into a Fact with the REGISTRATION's own source and
    fetch time, which are not the company record's (report_builder.candidate_for_page).
    """
    trade_name = candidate.trade_name
    if trade_name is None:
        return None
    return wording.EVIDENCE_TRADE_NAME.format(
        trade_name=trade_name.trade_name, registration_number=trade_name.registration_number,
    )


def trade_place_evidence(candidate: Candidate) -> str | None:
    """The one line a page says about the PLACE of a company's trade-name registration, or None when rule P6 did not apply to it (leg F3, rule P10).

    It says what the registration's record gives: the county the registration names, with
    the words that it is the same name as the place the contractor gave (question Q106), or
    the city of the mailing address it gave, with the words that it is the place given.
    It does not say that a shop stands there or that the company runs one there, because a
    mailing address is not a shop's address. The county and the city are shown as the
    record writes them. When both agree, the county's sentence is shown alone. Like the
    trade-name line it is a reason for the company's PLACE on the list and never for its
    level, and a page turns it into a Fact with the REGISTRATION's own source and fetch
    time (report_builder.candidate_for_page).
    """
    trade_name = candidate.trade_name
    if trade_name is None or not candidate.trade_place_agrees:
        return None
    if candidate.trade_place_by_county:
        return wording.EVIDENCE_TRADE_PLACE_COUNTY.format(county=trade_name.registration_county)
    return wording.EVIDENCE_TRADE_PLACE_CITY.format(city=trade_name.mailing_city)


def trade_zip_evidence(candidate: Candidate) -> str | None:
    """The one line a page says when a trade-name registration gives a mailing address in the typed ZIP code, or None (question Q105).

    A statement of the registration's record, as trade_place_evidence() above is, with the
    same limit: a mailing address is not always where a shop stands.
    """
    if candidate.trade_name is None or not candidate.trade_zip_agrees:
        return None
    return wording.EVIDENCE_TRADE_ZIP.format(zip_code=candidate.trade_name.mailing_zip)


def has_zip_code(candidate: Candidate, zip_code: str) -> bool:
    """True when a record a card shows has the ZIP code: the company's principal address, or the mailing address of the trade name on the card, however close that name is."""
    return candidate.zip_match or candidate.trade_name is not None and zip_code_matches(zip_code, candidate.trade_name.mailing_zip)


def shortlist(pool: list[Candidate], city_given: bool, limit: int = SHORTLIST_SIZE) -> Shortlist:
    """Pick the candidates to show from a ranked pool, give each its level, and count the tie at the top (working rule W7).

    `pool` is the whole reranked pool from search_pool(), in rank order.

    WHO IS SHOWN, AND IN WHAT ORDER: the best `limit` by rank, in rank order (Phase D rule
    S12, leg D3). Each has its level beside it. Until leg D3 the five were re-sorted by
    level, best first, and so the company at the top of a page could be another one than the
    first by rank. The evaluation scored one order and a contractor saw another, which is
    what moved checked case 9 to second on the page under rule S2 (question Q51). Now the
    two are the same list. Nobody is brought in from further down the pool: doing that by
    level would let a weak name in the right city push out the best-ranked company.

    THE TOP LEVEL is the BEST level found, and never simply the first card's level, because
    the first card is no longer the one with the best level.

    HOW THE TIE IS COUNTED:
      - Strong means the SAME NAME (and the city agrees, or none was given). Those are
        counted over the WHOLE pool, because a company with the exact name can rank sixth,
        behind five other names, and a count over the five shown would miss it. not_shown
        holds the ones that did not fit on the list, each with its own source address and
        fetch time, so a page can name them and cite them.
      - Likely and Possible are counted among the candidates shown only. Over the whole
        pool those counts would mostly measure how wide the retrieve step cast its net,
        and that says nothing about the companies.
    The two review rounds of leg C2 found one gap each in earlier versions of this function.
    """
    shown = tuple(pool[:limit])                                    # rank order, exactly as the evaluation scores them
    levels = tuple(match_level(c, city_given) for c in shown)
    strong_further_down = tuple(c for c in pool[limit:] if match_level(c, city_given) == "Strong")   # same-name companies that did not fit on the list
    strong_shown = levels.count("Strong")
    if strong_shown or strong_further_down:
        top_level, tied = "Strong", strong_shown + len(strong_further_down)
    else:
        top_level = min(levels, key=LEVELS.index) if levels else None   # the best level among the five, wherever on the list it stands
        tied = levels.count(top_level) if levels else 0
    return Shortlist(
        candidates=shown, levels=levels,
        top_level=top_level, tied_at_top=tied, not_shown=strong_further_down, city_given=city_given,
    )


COMPANY_COLUMNS = (                         # the columns of company_search, in the order Company's fields are declared. The second address line, its last field, is the report's own
    "document_number", "entity_name", "name_key", "status_code", "filing_type", "file_date",
    "principal_address_1", "principal_city", "principal_state", "principal_zip",
    "published_on", "source_url", "fetched_at", "fetched_at_is_approximate",
)


def may_still_be_registered(expires: date, fetched_at: datetime, on: date) -> bool:
    """Whether a page of the day `on` may show an active trade name registration that runs to `expires` (decision d51).

    Up to its last day it may. After it, only while the state's list it was read from is from
    that day or before, because a renewal is on a later list. Each load of a new list brings a
    new fetch time, so a name that was not renewed leaves the pages with that load.
    """
    return expires >= on or fetched_at.astimezone(timezone.utc).date() <= expires


TRADE_NAME_COLUMNS = (                      # the columns of company_trade_names, in the order TradeName's fields are declared
    "document_number", "trade_name", "registration_number", "status", "filed_date", "expiration_date",
    "source_url", "fetched_at", "fetched_at_is_approximate",
    "registration_county", "mailing_city", "mailing_zip",          # leg F3: the registration's county, and the city and five-digit zip code of its mailing address
)


class PostgresBackend:
    """Step 1 against Postgres: the names that CONTAIN something close to the typed name, read from the trigram index.

    A trigram is a run of three characters. pg_trgm, a Postgres extension, cuts every name
    into its trigrams, and the loader builds an index that lists, for each trigram, the
    names that hold it.

    The names are searched in company_search_names, the NARROW table the loader builds: one
    row per company, holding its document number and its simplified name and nothing else.
    The index only says which rows MIGHT match, so Postgres has to open each of those rows to
    check it, and for a name made of common words that is thousands of rows. Opening them in
    a table of 0.85 GB whose rows are in name order reads far fewer pages than opening them
    in company_search, which is 3 GB with the rows in no useful order. The 200 companies
    that are kept are then read in full from company_search, by document number, so every
    Company still carries its source address and fetch time. The loader refuses to swap the
    tables in unless both hold the same companies. Leg C2's report has the timings of this
    approach and of the two before it.

    The comparison is WORD SIMILARITY, the operator <%. It asks whether the typed name is
    close to some stretch of the registered name, so "CINEMARK" is a full match inside
    "CINEMARK USA INC". Plain trigram similarity (the operator %) compares the two whole
    texts, which punishes a registered name for being longer than what was typed, and a
    contractor nearly always types less than the legal name.

    Why the threshold is high (0.75): the index can only skip its longest lists (the
    trigrams of common words such as ING or FLORIDA) when a match needs most of the typed
    trigrams. At the default threshold of plain similarity (0.3) Postgres reads every one
    of those lists and then fetches about 100,000 rows to check them, which took 7 to 10
    seconds a search on this data. The leg report of leg C2 has both measurements.

    The trailing legal suffix is left out of what is sent to the index. LLC and INC are in
    millions of names, so their trigrams cost the most and tell nothing apart. The rerank
    step still scores the full typed name.

    WHICH 200 ARE KEPT (Phase D rule S11, leg D3). Many more names can pass the comparison
    than the pool holds. The names that hold every typed word are kept first, and then the
    names nearest to the typed name as a whole, as before. The comments under NEAREST_SQL
    read the query term by term.
    """

    WORD_SIMILARITY_THRESHOLD = 0.75        # how close a stretch of a registered name must be to the typed name
    WORK_MEMORY = "64MB"                    # room for this session to hold the list of matching rows exactly, not page by page

    NEAREST_SQL = (
        f"select {', '.join('c.' + column for column in COMPANY_COLUMNS)} "
        "from (select document_number from company_search_names "
        "where %(key)s <%% name_key "
        "order by not (case when string_to_array(name_key, ' ') @> %(words)s::text[] "
        "then string_to_array(regexp_replace(name_key, %(suffixes)s, ''), ' ') @> %(words)s::text[] "
        "else false end), "
        "name_key <-> %(key)s, document_number "
        "limit %(limit)s) as nearest "
        "join company_search as c using (document_number)"
    )
    # The part in brackets is a SUBQUERY: it runs first, against the narrow table, and gives back
    # the document numbers of the names it keeps. The join then looks each of those numbers up in
    # company_search through its primary key, which is one quick lookup per company.
    # %(key)s, %(suffixes)s, %(words)s and %(limit)s are PLACEHOLDERS: the driver sends the values
    # apart from the SQL, so nothing a contractor types can ever be read as SQL (that is how SQL
    # injection is prevented). The three pairs of quotes in the text hold nothing or one space,
    # and nothing typed is ever put between them.
    #
    # WHERE keeps the names that pass. The operator is <% ("is word-similar to"), and because %
    # also marks a placeholder here, a literal one is typed twice.
    #
    # ORDER BY decides which 200 of the names that pass are kept, and it has three terms.
    #
    #   1. not (case when string_to_array(name_key, ' ') @> %(words)s::text[]
    #                 then string_to_array(regexp_replace(name_key, %(suffixes)s, ''), ' ') @> %(words)s::text[]
    #                 else false end)
    #      Phase D rule S11 (leg D3): the names that hold EVERY TYPED WORD come first. Piece by piece:
    #        string_to_array(name_key, ' ')               the name cut into its words, as an array
    #        @> %(words)s::text[]                         "contains": true when every typed word is
    #                                                     one of those words. ::text[] tells
    #                                                     Postgres the value is an array of texts
    #        regexp_replace(name_key, %(suffixes)s, '')   the name with its trailing legal endings
    #                                                     cut off. %(suffixes)s is SUFFIX_PATTERN,
    #                                                     the same pattern without_suffixes() uses
    #        case when A then B else false end            B is worked out only for a name where A
    #                                                     is true. CASE is how SQL promises that order
    #        not (...)                                    Postgres sorts false before true, so "not"
    #                                                     puts the names that hold every word first
    #      B alone is the rule: it is holds_every_word(), written a second time so that the
    #      database can apply it BEFORE the limit. A is the same test on the whole name, legal
    #      endings included. Cutting the endings off only removes words, so a name that fails A
    #      fails B too, and the answer is B's for every name. A is there for speed. It is cheap,
    #      and the pattern match in B is not: for a common word tens of thousands of names pass
    #      the WHERE, and a first version that ran the pattern on every one of them took the
    #      search past its one-second target. With A in front, the pattern runs only on the few
    #      names that hold the typed words (3,876 of 558,647 over the 210 searches of the speed check).
    #      Until leg D3 the 200 kept were simply the nearest names as a whole, and a long legal
    #      name is far from a short trade name: for the key V PIZZA, 10,062 names pass the WHERE,
    #      and V PIZZA LAKE BUENA VISTA LLC stood 2,861st among them.
    #   2. name_key <-> %(key)s
    #      <-> is the plain trigram DISTANCE between two texts (0 = the same trigrams). Among the
    #      names that hold every word, and then among the ones that do not, the names closest to
    #      the typed name as a whole come first, as they did before.
    #   3. document_number
    #      It settles a tie the same way on every run.

    def __init__(self, conn, name_lookup=None):
        self.conn = conn                    # an open psycopg connection
        self.name_lookup = name_lookup      # the questions of the search's last step (name_ranking.PostgresNameLookup), or None to leave that step out
        conn.execute("select set_config('pg_trgm.word_similarity_threshold', %s, false)", (str(self.WORD_SIMILARITY_THRESHOLD),))
        conn.execute("select set_config('work_mem', %s, false)", (self.WORK_MEMORY,))
        conn.execute("select set_config('TimeZone', %s, false)", ("UTC",))
        # set_config(name, value, false) sets a setting for this connection only, and it takes the
        # value as a parameter. Nothing on the server is changed for anybody else.
        # TimeZone: Postgres stores fetched_at as a moment in time and hands it back in the
        # connection's zone, which by default is the Mac's own. Asking for UTC here, and
        # converting again in nearest(), means a Company never carries a local time.

    def nearest(self, search_key: str, limit: int) -> list[Company]:
        key = without_suffixes(search_key) or search_key           # "LLC" alone would leave nothing: then send it as typed
        rows = self.conn.execute(self.NEAREST_SQL, {
            "key": key, "limit": limit,
            "words": typed_words(search_key),                      # the words holds_every_word() looks for: legal endings, AND and THE left out
            "suffixes": SUFFIX_PATTERN.pattern,                    # the one list of legal endings, sent as a value so that the query and Python cannot drift apart
            # Two cautions about that value. It is a PATTERN that Postgres runs, so it must always be this module's own constant
            # and never anything a caller or a contractor supplied. And two engines now read it, Python's and Postgres's: it must
            # stay in the syntax both read the same way (groups, |, + and $), with nothing only Python knows, such as \Z or a lookbehind.
        }).fetchall()
        return [company_from_row(row) for row in rows]

    MAY_STILL_BE_REGISTERED = (
        "(expiration_date >= current_date or (select own.fetched_at < own.expiration_date + 1 from company_trade_names as own "
        "where own.document_number = narrow.document_number and own.registration_number = narrow.registration_number))"
    )
    # may_still_be_registered() above, for the two queries on the narrow table of trade names. The narrow table has no
    # fetch time, so a name whose last day has passed is looked up in the full table by its key. The connection's time
    # zone is UTC (see __init__), and both dates are read in it.
    TRADE_NAMES_SQL = (
        f"select {', '.join('c.' + column for column in COMPANY_COLUMNS)}, "
        f"{', '.join('t.' + column for column in TRADE_NAME_COLUMNS)} "
        "from (select document_number, registration_number from company_search_trade_names as narrow "
        f"where %(key)s <%% name_key and {MAY_STILL_BE_REGISTERED} "
        "order by not (case when string_to_array(name_key, ' ') @> %(words)s::text[] "
        "then string_to_array(regexp_replace(name_key, %(suffixes)s, ''), ' ') @> %(words)s::text[] "
        "else false end), "
        "name_key <-> %(key)s, document_number, registration_number "
        "limit %(limit)s) as nearest "
        "join company_trade_names as t using (document_number, registration_number) "
        "join company_search as c using (document_number) "
        "where t.status = 'active'"
    )
    # The trade-name step (leg F2). It is NEAREST_SQL pointed at another narrow table, and it
    # is read the same way: the subquery in brackets runs first and gives back the
    # registrations it keeps, and the two joins then fetch each registration's full row from
    # company_trade_names and its company's full row from company_search, by their keys.
    #
    # company_search_trade_names is the narrow table the loader builds from the ACTIVE trade
    # names: a company's document number, a registration number, the simplified trade name
    # and the expiration date. No owner of a trade name is in it or in company_trade_names:
    # the mart behind both holds a company's registered trade names and nothing about a person.
    #
    # WHERE has two conditions.
    #   %(key)s <%% name_key              the same word-similarity test as NEAREST_SQL: the typed
    #                                     name is close to some stretch of the trade name
    #   MAY_STILL_BE_REGISTERED           a registration whose expiration date had passed when
    #                                     Datum read the state's list is left out: the state's
    #                                     letter can still say active for it. One that ran out
    #                                     since stays, with a note under it (decision d51)
    # ORDER BY is NEAREST_SQL's, term for term: the trade names that hold every typed word
    # first (rule S11's term), then the nearest as a whole, then the two numbers of the key,
    # which settle a tie the same way on every run.
    # The last line, t.status = 'active', asks the full table again what the narrow table was
    # built from. It can only remove a row.

    def by_trade_name(self, search_key: str, limit: int) -> list[tuple[Company, TradeName]]:
        """Up to `limit` active trade names near search_key, each with the company registered under it. A company with two such names comes twice."""
        key = without_suffixes(search_key) or search_key           # the same key nearest() sends
        rows = self.conn.execute(self.TRADE_NAMES_SQL, {
            "key": key, "limit": limit,
            "words": typed_words(search_key),                      # the words holds_every_word() looks for
            "suffixes": SUFFIX_PATTERN.pattern,                    # this module's own constant, never a caller's text (see nearest)
        }).fetchall()
        split = len(COMPANY_COLUMNS)                               # the company's columns come first, then the trade name's
        return [(company_from_row(row[:split]), trade_name_from_row(row[split:])) for row in rows]

    REGISTERED_WITH_SQL = (
        f"select {', '.join('c.' + column for column in COMPANY_COLUMNS)} "
        "from (select document_number from company_search_names where {holds_the_words} limit %(limit)s) as held "
        "join company_search as c using (document_number)"
    )
    TRADING_WITH_SQL = (
        f"select {', '.join('c.' + column for column in COMPANY_COLUMNS)}, "
        f"{', '.join('t.' + column for column in TRADE_NAME_COLUMNS)} "
        "from (select document_number, registration_number from company_search_trade_names as narrow "
        f"where {{holds_the_words}} and {MAY_STILL_BE_REGISTERED} limit %(limit)s) as held "
        "join company_trade_names as t using (document_number, registration_number) "
        "join company_search as c using (document_number)"
    )
    # The two questions of everyone_by_that_name(). {holds_the_words} becomes the condition that
    # holding() writes, and only that: the typed words travel beside the SQL as values.

    def holding(self, sql: str, search_key: str, limit: int, together: str = "") -> list[tuple]:
        """The rows whose name holds every word of the key. Asked inside a savepoint, so that a failure leaves the connection able to answer.

        `@>` is the rule, whole word against whole word, and no index answers it. The `like`
        conditions say less, that the letters stand somewhere in the name, and the trigram
        index answers those: it leaves a few hundred names of 13 million to compare. They
        are written out one by one because Postgres does not use that index for `like all`.
        `together` are two of the words that have to stand side by side.
        """
        words = typed_words(search_key)
        letters = {f"like_{at}": f"%{word}%" for at, word in enumerate([*words, *filter(None, [together])])}
        condition = " and ".join([*(f"name_key like %({name})s" for name in letters), "string_to_array(name_key, ' ') @> %(words)s::text[]"])
        with self.conn.transaction():
            return self.conn.execute(sql.replace("{holds_the_words}", condition), {"words": words, "limit": limit, **letters}).fetchall()

    def registered_with(self, search_key: str, limit: int, together: str = "") -> list[tuple[Company, None]]:
        """Up to `limit` companies whose registered name holds every word of the key, in no order."""
        return [(company_from_row(row), None) for row in self.holding(self.REGISTERED_WITH_SQL, search_key, limit, together)]

    def trading_with(self, search_key: str, limit: int, together: str = "") -> list[tuple[Company, TradeName]]:
        """The same for active trade names, each with its company."""
        split = len(COMPANY_COLUMNS)
        return [(company_from_row(row[:split]), trade_name_from_row(row[split:])) for row in self.holding(self.TRADING_WITH_SQL, search_key, limit, together)]

    AT_HOUSE_NUMBER_SQL = (
        f"select {', '.join('c.' + column for column in COMPANY_COLUMNS)}, found.street_words "
        "from (select document_number, street_words from company_search_addresses "
        "where house_number = %(house_number)s "
        "and (string_to_array(street_words, ' ') <@ %(allowed)s::text[] "
        "or string_to_array(street_words, ' ') <@ %(pieces)s::text[] and replace(street_words, ' ', '') like any(%(holding)s::text[])) "
        "and not (string_to_array(street_words, ' ') <@ %(ignored)s::text[]) "
        "order by document_number limit %(limit)s) as found "
        "join company_search as c using (document_number) "
        "order by c.document_number"
    )
    # The search by address, against company_search_addresses, the narrow table the loader cuts
    # from every principal address. The index finds the rows with the house number. For each,
    # string_to_array turns the stored street back into its words, and <@ ("is contained in")
    # keeps the row when every one of those words is in the list `allowed`: the words that were
    # typed and their neighbors joined (decision d79), plus the street types and directions the
    # search ignores. The `or` finds RACE TRACK for a typed RACETRACK: the street is made of
    # pieces of the typed words, and with its spaces taken out it holds one of them whole. That
    # second half keeps MAIN ST away from MAINE ST, because rows that don't match would use up
    # the limit, and the page would say that too many companies are there. The last condition
    # drops a street that is nothing but ignored words. Together they let through every street that
    # street_matches() accepts (but for a joined word past the eighth of a typed line) and few others, so that the database can cut the list before the limit, and
    # address_search() applies street_matches() itself to every row that comes back.
    # Rule S15 (leg D4) did not change this text. The office units are left out of the STORED
    # street by the loader, when it fills the table, and out of the TYPED words by
    # street_parts(), before they are sent. The eight new directions arrive in the two lists.
    # So the query compares what is left on both sides, as before. Against a table that was
    # filled before leg D4 it is only stricter than the rule, never looser: a stored "STE 200"
    # is then still there, and it is not among the allowed words.
    # As in NEAREST_SQL, only document numbers leave the narrow table, and every company is
    # read in full from company_search. The six values travel as parameters.

    def at_house_number(self, house_number: str, typed_words: tuple[str, ...], limit: int, pieces: frozenset[str] = frozenset()) -> list[tuple[Company, str]]:
        ignored = sorted(IGNORED_STREET_WORDS)
        rows = self.conn.execute(self.AT_HOUSE_NUMBER_SQL, {
            "house_number": house_number, "allowed": list(typed_words) + ignored, "ignored": ignored, "limit": limit,
            "pieces": sorted(pieces | IGNORED_STREET_WORDS | set(typed_words)), "holding": [f"%{word}%" for word in typed_words if word.isalpha() and len(word) > 1],
        }).fetchall()
        return [(company_from_row(row[:-1]), row[-1]) for row in rows]   # the last column is the stored street; the rest is the company


def company_from_row(row) -> Company:
    """One database row, in COMPANY_COLUMNS order, as a Company whose fetch time is in UTC. A report's row has the second address line behind it.

    A fetch time that arrives with another zone is the same moment written differently, so
    it is converted. One that arrives with NO zone is ambiguous, and Company refuses it.
    """
    values = list(row)
    at = COMPANY_COLUMNS.index("fetched_at")                       # found by name, so a reordered column list can't shift it
    if isinstance(values[at], datetime) and values[at].tzinfo is not None:
        values[at] = values[at].astimezone(timezone.utc)
    return Company(*values)


def trade_name_from_row(row) -> TradeName:
    """One database row, in TRADE_NAME_COLUMNS order, as a TradeName whose fetch time is in UTC (as company_from_row does) and whose name has its real signs."""
    values = list(row)
    at = TRADE_NAME_COLUMNS.index("fetched_at")                    # found by name, so a reordered column list can't shift it
    if isinstance(values[at], datetime) and values[at].tzinfo is not None:
        values[at] = values[at].astimezone(timezone.utc)
    name = TRADE_NAME_COLUMNS.index("trade_name")
    values[name] = signs_restored(values[name])
    return TradeName(*values)


class FakeBackend:
    """Step 1 for the tests: a fixed list of companies held in memory. No database, no network.

    It returns every company it holds, whatever the key, up to the limit. That is a fair
    stand-in, because step 1 only promises a pool that CONTAINS the right company, and the
    order and the scoring are step 2's job, which runs for real in the tests. The trade
    names it is given are handed back the same way, whatever their status: leaving out an
    inactive one is best_trade_names()'s job, which also runs for real in the tests.
    """

    def __init__(self, companies: list[Company], trade_names: list[tuple[Company, TradeName]] | None = None):
        self.companies = list(companies)
        self.trade_names = list(trade_names or [])                 # (company, trade name) pairs the trade-name step hands back
        self.calls: list[tuple[str, int]] = []                     # every (search key, limit) asked for, so a test can check them
        self.trade_name_calls: list[tuple[str, int]] = []          # the same, for the trade-name step
        self.address_calls: list[tuple[str, tuple[str, ...], int]] = []   # every (house number, typed words, limit) asked for

    def nearest(self, search_key: str, limit: int) -> list[Company]:
        self.calls.append((search_key, limit))
        return self.companies[:limit]

    def by_trade_name(self, search_key: str, limit: int) -> list[tuple[Company, TradeName]]:
        self.trade_name_calls.append((search_key, limit))
        return self.trade_names[:limit]

    def registered_with(self, search_key: str, limit: int, together: str = "") -> list[tuple[Company, None]]:
        """Those whose name holds every word of the key, as Postgres compares them: whole words, legal endings included."""
        return [(company, None) for company in self.companies if set(typed_words(search_key)) <= set(company.name_key.split()) and together in company.name_key][:limit]

    def trading_with(self, search_key: str, limit: int, together: str = "") -> list[tuple[Company, TradeName]]:
        return [(company, trade) for company, trade in self.trade_names if set(typed_words(search_key)) <= set(name_key(trade.trade_name).split()) and together in name_key(trade.trade_name)][:limit]

    def at_house_number(self, house_number: str, typed_words: tuple[str, ...], limit: int, pieces: frozenset[str] = frozenset()) -> list[tuple[Company, str]]:
        """Every company it holds whose principal address begins with this house number, with the words after the number.

        The address is cut the way the loader cuts it: simplified like a name, the first word
        is the house number, the rest is the street with its office units left out (rule
        S15). It does NOT compare the street. That is street_matches()'s job, which runs for
        real in the tests.
        """
        self.address_calls.append((house_number, typed_words, limit))
        found = []
        for company in self.companies:      # in the order they are held, NOT sorted: putting the answer in document-number order is address_search()'s job
            words = name_key(company.principal_address_1 or "").split()
            if words and words[0] == house_number:
                found.append((company, " ".join(without_office_units(words[1:]))))
        return found[:limit]


# --- The search by address (Phase D, leg D1; working rules S5 to S8) ---------------------------

def without_office_units(words: list[str]) -> list[str]:
    """A street's words with every office unit left out: the unit word, and the one word right after it (Phase D rule S15).

    "PALM PKWY STE 200" gives PALM PKWY. "OCEAN DR BLDG 2 APT 305" gives OCEAN DR APT 305:
    the building is left out, and the apartment stays, because APT, UNIT and LOT are still
    compared. A unit word is never taken as another unit word's number, so "FL STE 300"
    leaves out FL alone and then STE 300, and "BLDG APT 305" leaves out BLDG alone.

    One known gap, which the rule names: a floor written number first, as in "2ND FL",
    loses FL and keeps 2ND, so a note has to hold 2ND to match it.

    No office unit word is left in what this returns, so running it twice changes nothing.
    That matters: the loader has already cut the stored streets, and street_matches() cuts
    whatever it is handed again.
    """
    kept, at = [], 0
    while at < len(words):
        if words[at] in OFFICE_UNIT_WORDS:
            at += 1                                                # the unit word itself
            if at < len(words) and words[at] not in OFFICE_UNIT_WORDS and words[at] not in HOME_UNIT_WORDS:
                at += 1                                            # and the one word after it: its number or letter
            continue
        kept.append(words[at])
        at += 1
    return kept


def street_parts(street: str) -> tuple[str | None, tuple[str, ...]]:
    """(the house number, the street's words that are compared) for a street as the extraction step returned it or as the state has it.

    The text is simplified the way a name is (capitals, anything that is not a letter or a
    digit becomes a space). The first word is the house number when it begins with a digit:
    "8586 palm pwwy" gives "8586", and "123A Main St" gives "123A". The one exception is a
    numbered street: in "4th st south" the first word names the street, so there is no
    house number. The words after the house number are the street. Office units are left
    out of them first (rule S15: "ste 200" goes, "apt 5" stays), and then the street types
    and the twelve directions. A street with no house number gives (None, ()).
    The loader makes the same cut of the house number and the office units when it builds
    company_search_addresses, which is what lets a typed street and a stored one be
    compared word for word.
    """
    words = name_key(street).split()
    if not words or not words[0][0].isdigit() or ORDINAL.fullmatch(words[0]):   # name_key leaves only A to Z and 0 to 9, so this is a plain digit
        return None, ()
    return words[0], tuple(word for word in without_office_units(words[1:]) if word not in IGNORED_STREET_WORDS)


MOST_JOINED_WORDS, MOST_JOINED_LETTERS, MOST_WORDS_JOINED_FROM = 4, 24, 8     # PONCE DE LEON is three words and eleven letters. The limits, and looking at the first eight words
                                                                             # of a typed street alone, keep a long line from asking the database for thousands of pieces


def can_be_one_word(words: list[str]) -> bool:
    """Whether the words of a street that stand side by side may be written as one (decision d79): RACE TRACK as RACETRACK, O BRIEN, P G A.

    A number is never joined, because 1 17 is not 11 7, and neither is a street type, a direction or a unit word. A single letter never ends a longer word, because 10 PALM A is
    unit A on Palm and not 10 PALMA. Both searches by address ask here, the one for companies and the one for shops (places.py)."""
    return (1 < len(words) <= MOST_JOINED_WORDS and sum(map(len, words)) <= MOST_JOINED_LETTERS
            and all(word.isalpha() and word not in IGNORED_STREET_WORDS and word not in HOME_UNIT_WORDS for word in words)
            and (len(words[-1]) > 1 or all(len(word) == 1 for word in words)))


def joined_neighbors(words: list[str], at: int) -> Iterator[tuple[str, int]]:
    """What the word at this place makes together with the words right behind it, and the place after them."""
    for end in range(at + 2, min(at + MOST_JOINED_WORDS, len(words)) + 1):
        if can_be_one_word(words[at:end]):
            yield "".join(words[at:end]), end


def street_spellings(street: str) -> tuple[str, ...]:
    """street_parts()'s words of a typed street, and its neighbors as one word. street_matches() compares a record with these."""
    compared = street_parts(street)[1]
    words = without_office_units(name_key(street).split()[1:])[:MOST_WORDS_JOINED_FROM]
    return compared + tuple(joined for at in range(len(words)) for joined, _ in joined_neighbors(words, at)) if compared else ()


def street_pieces(street: str) -> frozenset[str]:
    """Every piece of a typed street's words and joined words, for the lookup alone. A record that says PONCE DE LEON is then handed over for PONCEDELEON, and street_matches() decides."""
    return frozenset(word[start:end] for word in street_spellings(" ".join(name_key(street).split()[:MOST_WORDS_JOINED_FROM + 1])) if word.isalpha() and len(word) <= MOST_JOINED_LETTERS and word not in HOME_UNIT_WORDS
            for start in range(len(word)) for end in range(start + 1, len(word) + 1))


def street_matches(stored_street_words: str, typed_words: tuple[str, ...]) -> bool:
    """True when every word of the stored street, office units, street types and directions aside, is among the words that were typed (working rules S5 and S15).

    The stored "PALM PKWY" leaves PALM, and the typed "palm pwwy" leaves PALM and PWWY, so
    they match: the mistyped street type does no harm, because nothing has to match it. The
    comparison runs one way only. A typed word the stored street does not have is allowed,
    and a stored word that was not typed is not, so one word of the stored street left out
    of what was typed is a miss. Since leg D4 a suite on the record is no longer such a
    word: the stored "PALM PKWY STE 200" leaves PALM too. An apartment, a unit or a lot
    still is: the stored "OCEAN DR APT 305" leaves OCEAN, APT and 305, and all three have
    to be typed. A stored street with no word left once the units, types and directions
    are gone ("N ST", or no street at all) matches nothing: it would otherwise match every
    street with that house number.

    Since decision d79 stored neighbors may also stand as one word among the typed ones, so
    RACE TRACK matches RACETRACK. The other way around is street_spellings()'s job.
    """
    stored = without_office_units(stored_street_words.split())

    def typed_from(at: int) -> bool:        # whether the stored street is among the typed words from this place on
        if at == len(stored):
            return True
        if (stored[at] in IGNORED_STREET_WORDS or stored[at] in typed_words) and typed_from(at + 1):
            return True
        return any(joined in typed_words and typed_from(end) for joined, end in joined_neighbors(stored, at))

    return any(word not in IGNORED_STREET_WORDS for word in stored) and typed_from(0)


def search_kind(business_name: str, street: str, is_specific: bool) -> str:
    """Which search a note gets, from what the extraction step returned: "name", "address" or "ask" (working rules S5 and S7).

      "name"     the note names a business. The name search runs, also when its street has a house number.
                 When it finds nobody, the caller goes on to that address (address_after_no_name).
      "address"  the note names no business, and its street begins with a house number and has
                 at least one word to compare after it.
      "ask"      the note names no business, and it has no street, a street with no house number,
                 or a house number with nothing after it but words the comparison leaves out: a
                 street type ("12 parkway"), a direction ("12 south", since rule S15 makes SOUTH
                 a direction) or an office unit ("12 ste 100").
                 "the pool guy off race track rd" stays here: a street alone matches thousands of
                 companies. So does "4th st south", whose first word is a street and not a house.
                 The question can still have companies under it: companies_that_go_by().
    The note itself is never read here, only the extracted fields (working rule W6).
    """
    if is_specific and business_name.strip():
        return "name"
    house_number, typed_words = street_parts(street)
    return "address" if house_number and typed_words else "ask"   # with no word to compare, a search would look nothing up, and a page could only say "none found" about nothing


LONG_ENOUGH_FOR_A_SLIP = 6    # letters and spaces: in a shorter name one other letter makes another name, such as ACE and ACT


def one_letter_apart(first: str, second: str) -> bool:
    """True when two names are equal, or differ by one letter that was added, left out or changed: REALY GOOD BEER and REALLY GOOD BEER."""
    if first == second:
        return True
    shorter, longer = sorted((first, second), key=len)
    if len(shorter) < LONG_ENOUGH_FOR_A_SLIP or len(longer) - len(shorter) > 1 or re.sub(r"\D", "", first) != re.sub(r"\D", "", second):   # another number is another store
        return False
    at = next((at for at, (a, b) in enumerate(zip(shorter, longer)) if a != b), len(shorter))   # where they first differ
    return shorter[at + (len(shorter) == len(longer)):] == longer[at + 1:]


def goes_by(typed_name: str, candidate: Candidate) -> bool:
    """True for an ACTIVE company whose registered name, or active trade name, is the typed name but for one letter, by one of their readings(). The legal ending and a THE in front are left out of both."""
    def without_the(name: str) -> str:
        return re.sub(r"^\s*the\s+", "", name, flags=re.IGNORECASE)
    names = [candidate.company.entity_name, *([candidate.trade_name.trade_name] if candidate.trade_name else [])]
    return candidate.company.status_code == "A" and any(
        one_letter_apart(without_suffixes(typed), without_suffixes(known)) for name in names for typed, known in readings(without_the(typed_name), without_the(name)))


def companies_that_go_by(backend: SearchBackend, business_name: str, city: str, street: str, zip_code: str = "") -> list[Candidate]:
    """For a note that search_kind() answers with "ask": the active companies that go by the very words the model read as a name, in rank order (decision d50).

    The model takes some real names for a description: of 2,952 names picked at random from
    the register on Dec 25, 2026, it did so with 55, such as "really good beer". The register
    can tell that a company has that name. It can't tell that the company is the one meant,
    because THE PAINTER is a registered name too. So a page shows these UNDER its question
    and never in place of it.

    With a street, or with no name in the reply, there is nobody to show: "the pool guy off
    race track rd" describes somebody. The note itself is never looked up (rule W6, question Q99).
    """
    name = business_name.strip()
    if street.strip() or not name or name.startswith("<") and name.endswith(">"):    # "<UNKNOWN>" is the model saying that it read none
        return []
    return [found for found in search_pool(backend, business_name, city, zip_code=zip_code) if goes_by(business_name, found)]


def listed_only(short: Shortlist) -> Shortlist:
    """The same list, with nothing counted beyond it. For the companies under a question: companies_that_go_by() leaves the inactive ones out, so a count of everyone with that name can't be made from them."""
    return replace(short, not_shown=(), tied_at_top=short.levels.count(short.top_level))


def names_an_address(street: str) -> bool:
    """True when a note's street is enough for a search by address: the rule search_kind() sends a note that names no business by."""
    return search_kind("", street, is_specific=False) == "address"


@dataclass(frozen=True)
class AddressMatches:
    """What a search by address found. Every company here was read from company_search, so each carries its source address and fetch time."""

    house_number: str                       # the house number that was looked up
    street_words: tuple[str, ...]           # the typed street's words that were compared
    active: tuple[Company, ...]             # the ACTIVE companies at the address, in document-number order. These are the ones a page lists
    inactive: tuple[Company, ...]           # the inactive ones. A page says how many there are and does not list them (working rule S6)
    no_status: tuple[Company, ...]          # companies with no status on record. Counted apart, because no status is not "inactive" (CLAUDE.md rule 3)
    too_many: bool                          # True when more companies matched than a page may list. The three tuples above are then empty

    # inactive and no_status hold the companies themselves and not only how many there are,
    # for the reason Shortlist.not_shown does: a count of companies the object does not carry
    # would be a statement with no source behind it.


class AddressBackend(Protocol):
    """Anything that can hand over the companies whose principal address has a given house number."""

    def at_house_number(self, house_number: str, typed_words: tuple[str, ...], limit: int, pieces: frozenset[str] = frozenset()) -> list[tuple[Company, str]]:
        """Up to `limit` (company, its stored street words), in any order.

        It must hand over EVERY company with that house number whose street could match the
        typed words, as they are or made of `pieces` (street_pieces), and it may hand over more: the caller decides, with street_matches().
        """
        ...


def address_search(backend: AddressBackend, street: str, city: str = "") -> AddressMatches:
    """The companies whose principal address is the typed one (working rules S5 and S6).

    The house number must be the same. The street matches by street_matches() above. When a
    city was given, the company's principal city must also agree with it, by city_matches(),
    the same comparison the name search uses. The matches are split by status and each part
    is in document-number order, a fixed order that claims nothing about which is likelier.

    TOO MANY. An address where more than MOST_AT_AN_ADDRESS companies match lists none of
    them. Such an address is an office tower, a mail drop or a registered agent's office,
    and a list of fifty companies in document-number order would not help anybody find one.
    The same answer is given when the database handed over ADDRESS_FETCH rows, because then
    there may be more that were never looked at, and no count could be trusted.
    """
    house_number, typed_words = street_parts(street)
    if house_number is None or not typed_words:                    # no house number, or no street word left to compare: nothing can match
        return AddressMatches(house_number or "", typed_words, (), (), (), too_many=False)
    spellings = street_spellings(street)
    rows = backend.at_house_number(house_number, spellings, ADDRESS_FETCH, street_pieces(street))
    matched = [company for company, stored in rows
               if street_matches(stored, spellings) and (not city.strip() or city_matches(city, company.principal_city))]
    if len(rows) >= ADDRESS_FETCH or len(matched) > MOST_AT_AN_ADDRESS:
        return AddressMatches(house_number, typed_words, (), (), (), too_many=True)
    matched.sort(key=lambda company: company.document_number)

    def with_status(wanted: str | None) -> tuple[Company, ...]:
        return tuple(company for company in matched if company.status_code == wanted)

    other = tuple(company for company in matched if company.status_code not in ("A", "I"))   # no status on record, or a code this module does not know
    return AddressMatches(house_number, typed_words, with_status("A"), with_status("I"), other, too_many=False)


def address_after_no_name(backend: AddressBackend, street: str, city: str = "") -> AddressMatches | None:
    """What the address search finds for a note whose NAME search found nobody, or None when the note gives no address to look for (question Q153).

    The extraction step can read a shopping center as the business, and a store can trade
    under a name no record holds. The note may still give the street address. The app, the
    terminal and the evaluation all ask here, so one note gets one answer. A page lists the
    active companies and says that the name found nobody. With no active company it says so
    in one sentence more, and lists and counts nobody: an address can be somebody's home.
    """
    return address_search(backend, street, city) if names_an_address(street) else None
