"""two_businesses.py: what to do with a note that names the business that pays and the job site (decision d59).

extract_two.py reads such a note in two parts. Plain code decides here whether they name two
businesses, which part a search is for when they don't, and what the page says it left out.
Nothing here sees the note itself, only the fields read from it (working rule W6).
"""


from datum import wording
from datum.models import Extracted, PayerAndSite
from datum.places import on_typed_street
from datum.search import SUFFIX_PATTERN, name_key, search_kind, typed_words

ENDINGS = {"INCORPORATED": "INC", "CORPORATION": "CORP", "COMPANY": "CO"}


def name_and_ending(name: str) -> tuple[list[str], str]:
    """The words of a name without THE and AND, and its legal ending in one spelling ("" when it has none)."""
    key = name_key(name)
    found = SUFFIX_PATTERN.search(key)
    ending = " ".join(ENDINGS.get(word, word) for word in found[0].replace("L L C", "LLC").split()) if found else ""
    return typed_words(key), ending


def one_business(name: str, other: str) -> bool:
    """Whether two names are one business written two ways: "Quil Fern LLC" and "The Quil Fern". Two different legal endings can be two companies, so those are not."""
    (words, ending), (other_words, other_ending) = name_and_ending(name), name_and_ending(other)
    return words == other_words and (ending == other_ending or not (ending and other_ending))


def names_two(parts: PayerAndSite) -> bool:
    payer, site = parts.payer.business_name, parts.job_site.business_name
    return bool(name_key(payer) and name_key(site)) and not one_business(payer, site)


def the_one_named(parts: PayerAndSite) -> Extracted:
    """The part to search when there are not two to choose from: the one with a name, and the one with a street when both have the same name or none."""
    with_name = [part for part in (parts.job_site, parts.payer) if part.business_name] or [parts.job_site, parts.payer]
    return next((part for part in with_name if part.street), with_name[0])


def address_read(part: Extracted) -> str:
    return wording.words_read("", part.city, f"{part.street} {part.unit}".strip(), part.zip_code)


def address_not_searched(other: Extracted, searched: Extracted) -> str:
    """What the address of one part has that the searched part has not. "" when they are the same place, so that no page calls a place left out that was compared."""
    if other.street and not (on_typed_street([searched.street.upper()], other.street) or name_key(other.street) == name_key(searched.street)):
        return address_read(other)
    differs = {field: value for field in ("unit", "city", "zip_code") if name_key(value := getattr(other, field)) != name_key(getattr(searched, field))}
    return wording.words_read("", differs.get("city", ""), differs.get("unit", ""), differs.get("zip_code", ""))


def left_out_text(parts: PayerAndSite, searched: Extracted) -> str:
    """What the page says of the part that this search is not about, or "" when nothing was left out."""
    said = []
    if not parts.payer.business_name:       # a person, "the owner", or a name the model lost (1 of 120 readings). Never silently: the one that pays is the one to check
        if searched is parts.job_site and search_kind(searched.business_name, searched.street, searched.is_specific) != "ask":
            said.append(wording.JOB_SITE_SEARCHED)
        said.append(wording.PAYER_NOT_READ)
    elif searched is parts.job_site and (address := address_not_searched(parts.payer, searched)):
        said.append(wording.PAYER_ADDRESS_LEFT_OUT.format(address=address))
    if searched is parts.payer and (address := address_not_searched(parts.job_site, searched)):
        said.append(wording.JOB_SITE_LEFT_OUT.format(address=address))
    return " ".join(said)
