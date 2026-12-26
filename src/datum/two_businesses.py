"""two_businesses.py: what to do with a note that names the business that pays and the job site (decision d62).

extract_two.py reads such a note in two parts. Plain code decides here whether they name two
businesses, which part a search is for when they don't, and what the page says it left out.
Nothing here sees the note itself, only the fields read from it (working rule W6).
"""


from datum import wording
from datum.models import Extracted, PayerAndSite
from datum.search import SUFFIX_PATTERN, name_key, search_kind, typed_words

ENDINGS = {"INCORPORATED": "INC", "CORPORATION": "CORP", "COMPANY": "CO", "LIMITED": "LTD"}


def name_and_ending(name: str) -> tuple[list[str], set[str]]:
    """The words of a name without THE and AND, and those of its legal ending in one spelling."""
    key = " ".join(ENDINGS.get(word, word) for word in name_key(name.replace(".", "")).replace("L L C", "LLC").split())      # P.A. is PA
    found = SUFFIX_PATTERN.search(key)
    return typed_words(key), set(found[0].split()) if found else set()


def one_business(name: str, other: str) -> bool:
    """Whether two names are one business written two ways: "Quil Fern LLC" and "The Quil Fern". Two different legal endings can be two companies, so those are not."""
    (words, ending), (other_words, other_ending) = name_and_ending(name), name_and_ending(other)
    return words == other_words and (ending <= other_ending or other_ending <= ending)


def names_two(parts: PayerAndSite) -> bool:
    """Whether each part has a name of its own. One business that is still taken for two gets the question for nothing, so the question doesn't say that they are two."""
    payer, site = parts.payer.business_name, parts.job_site.business_name
    return bool(name_key(payer) and name_key(site)) and not one_business(payer, site)


def the_one_named(parts: PayerAndSite) -> Extracted:
    """The part to search when there are not two to choose from: the one with a name, and the one with a street when both have the same name or none."""
    with_name = [part for part in (parts.job_site, parts.payer) if part.business_name] or [parts.job_site, parts.payer]
    return next((part for part in with_name if part.street), with_name[0])


def address_read(part: Extracted) -> str:
    return wording.words_read("", part.city, f"{part.street} {part.unit}".strip(), part.zip_code)


def other_part_text(parts: PayerAndSite, searched: Extracted) -> str:
    """What the page says of the part that the search is not about, or "" when that part has nothing of its own.

    It says which part was searched and what was read for the other. It doesn't say that the
    other place was left out: whether 12 Oak Ave, St Petersburg and 12 Oak Avenue, Saint
    Petersburg are one place is a judgment, and a wrong one would be a false sentence.
    """
    payer, site, said = parts.payer, parts.job_site, []
    ran = search_kind(searched.business_name, searched.street, searched.is_specific) != "ask"
    if searched is site:
        other = wording.PAYER_ADDRESS_READ.format(address=address_read(payer)) if payer.business_name and address_read(payer) else ""
        about = wording.JOB_SITE_SEARCHED
    else:
        other = wording.JOB_SITE_READ.format(address=address_read(site)) if address_read(site) else ""
        about = wording.PAYER_SEARCHED
    if name_key(address_read(payer)) == name_key(address_read(site)):
        other = ""
    if ran and (other or not payer.business_name):
        said.append(about)
    if not payer.business_name:             # a person, "the owner", or a name the model lost (1 of 120 readings). Never silently: the one that pays is the one to check
        said.append(wording.PAYER_NOT_READ)
    return " ".join([*said, other]).strip()
