"""extract_two.py: step 1 of the search for a note that names two businesses, the one that pays and the one at the job site.

Why it exists: "Bill to Quil Fern Company. Job site is Zentriq Plumbing at 5840 Fern Rd" names
two businesses, and the ordinary reading (extract.py) has room for one. It gave the job site
in every such note of a review on Dec 26, 2026, and said nothing of the business that pays, which
is the one a contractor wants checked before the job.

Plain code decides which notes come here: names_payer_and_site() asks for words of both
parts, such as "bill to" and "job site". Every other note is read as before, by the same
prompt. A note that comes here gets one call too, with a prompt and a reply of its own, so a
note is still used for one extraction call and then dropped (working rule W6).
"""

import re

from datum.extract import EFFORT, FLORIDA_ZIP, MAX_TOKENS, MODEL, extract_fields, reply_as_json, with_zip_and_unit

PAYER = re.compile(r"""\b(?:
    bill(?:ed|ing)?(?:\s+(?:to|goes\s+to|is\s+for)\b|\s*:) | invoice(?:d|s)?(?:\s+(?:to|goes\s+to)\b|\s*:) | send\s+(?:the\s+)?(?:bill|invoice)\s+to\b
    | (?:is|are|will\s+be|who(?:'s|\s+is)?)\s+paying\b | paid\s+by\b | pay(?:er|or|ing\s+(?:customer|client|party))(?:\s+is\b|\s*:) | pays\s+(?:for|the\s+bill|us|me)\b | will\s+pay\b
    | hired\s+(?:us|me|by)\b | (?:gc|general\s+contractor)(?:\s+is\b|\s*:) | factura(?:r|cion|ción)?(?:\s+a\b|\s*:) | cobrar(?:le)?\s+a\b | (?:nos\s+|me\s+)?paga\b | pagador\b
    | fact[uú]r[ae](?:le)?\s+a\b | c[oó]br[ae](?:le)?\s+a\b | pagar[aá]\b | va\s+a\s+pagar\b
    )""", re.IGNORECASE | re.VERBOSE)
SITE = re.compile(r"""\b(?:
    job\s?-?site | work\s?-?site | site\s+(?:is|address)\b | site\s*: | service\s+(?:at|address|location)\b | (?:job|work|project)\s+(?:is\s+)?at\b | (?:job|work|project)\s+(?:address|location)\b
    | (?:job|project)\s*: | lugar\s+de(?:l)?\s+trabajo | sitio\s+de(?:l)?\s+trabajo | direcci[oó]n\s+del?\s+trabajo | trabajo\s+(?:es\s+)?en\b | (?:la\s+)?obra\s*(?::|es\b|en\b|est[aá]\b)
    )""", re.IGNORECASE | re.VERBOSE)
BILL_SOMEBODY = re.compile(r"(?:[.;\n]\s*bill|(?:^|[.,;\n]\s*)please\s+bill|(?:^|[.;,\n]\s*)(?:please\s+)?invoice)\s+(?!to\b)\w", re.IGNORECASE)   # "Job site: 5840 Fern Rd. Bill Quil Fern Company". Never the first word of a note or one behind a comma, where Bill is more often a name: "Bill Reyes Roofing, job site in Ocala"
BILL_A_COMPANY = re.compile(r"^\s*bill\s(?!\s*to\b)[^.,;:\n]*(?:,\s*)?\b(?:p?l\.?l\.?c|inc|corp|corporation|company|co|ltd|l\.?p)\b\.?\s*[.;\n]\s*(?:the\s+)?[^\W\d][^:.;\n]*?(?:\s+(?:is|at)|\s*:)\s*(?=[^\W\d][\w'’&-]*\s+(?!fl\b|florida\b)[\w&])", re.IGNORECASE)
# As the first word of a note, Bill is a first name too. So there it needs a legal ending, a new sentence, and a place of two words or more: "Bill Quil Fern LLC. Job site: Pebble Cafe", and not "Bill Reyes Roofing LLC. Job site: 5840 Fern Rd" or "Job site: Ocala", which name one business.
WORK_AT = re.compile(r"""(?:^|[,;\n]|(?<!\b[a-z])\.|(?<=l\.l\.c)\.)\s*(?:
      (?:(?:roof|ac|a/c|hvac|water\s+heater|pipe|leak|window|door|floor|kitchen|bath(?:room)?|drywall|tile|fence|electrical|plumbing)\s+)?(?:repairs?|install(?:ation|ing)?|remodel(?:ing)?|renovations?|replacement|inspection)\s+at
    | (?:maintenance|delivery|cleaning|painting|roofing|plumbing|electrical|re-?roof)(?:\s+work)?\s+at
    | (?:reparaci[oó]n|instalaci[oó]n|remodelaci[oó]n|mantenimiento|limpieza|pintura|plomer[ií]a)(?:\s+del?\s+(?:la\s+)?[\w/-]+)?\s+en
    )\b""", re.IGNORECASE | re.VERBOSE)
# The kind of work and where it is, at the start of a sentence or behind a comma: "Roof repair at Pebble Cafe". Any other word before it makes it a name: "Bill to St. Augustine Roofing at 12 Oak Ave". So does an initial: "J.C. Roofing at".

PROMPT = """A contractor's note names the business that pays for a job (payer) and the place of the job (job_site), in English or Spanish.
Return ONLY what the note says. Never invent a legal company name, and never move a word from one part to the other.
First write the note again in typed, word for word. Then fill payer, and then job_site, each with four fields:
1. street: the house number and the street of THAT part exactly as typed, without its suite or unit, without correcting the spelling, else empty. A PO box is no street.
2. city: the city of THAT part, with its full name (jax -> Jacksonville, ft lauderdale -> Fort Lauderdale), else empty.
   A city right behind a street, or behind the name of a part, belongs to that part ALONE: leave the other part's city empty.
   Only a city that is a sentence of its own, with nothing but a state or a ZIP code beside it, belongs to both parts.
   A city at the end of a name is the city, and no part of the name ("service at zentriq plumbing ocala" -> city Ocala, business_name Zentriq Plumbing).
3. zip_code: the five-digit ZIP code of THAT part, else empty. It goes where its city goes.
4. business_name: the name of the business of THAT part, with every word of it, and with common abbreviations expanded
   (AC -> Air Conditioning, mgmt -> Management). Fix obvious misspellings of ordinary words only.
   Leave out the words that only say which part it is: bill to, invoice, is paying, hired us, the GC is, job site, service at, factura a, paga, lugar de trabajo, obra.
   Never return a person's name, and never a description such as "the owner", "the tenant" or "a warehouse": leave business_name empty then.
   A payer with no name is an empty payer. A job site that is only an address has an empty business_name.
When one business is both, give its name in both parts.

Whole notes and their fields, as payer | job_site, each as street, city, zip_code, business_name:
"Bill to Quil Fern Company. Job site is Zentriq Plumbing at 5840 Fern Rd, Ocala FL." -> "", "", "", "Quil Fern Company" | "5840 Fern Rd", "Ocala", "", "Zentriq Plumbing"
"Zentriq Plumbing is the job site. Quil Fern Company is paying. Ocala FL 34470" -> "", "Ocala", "34470", "Quil Fern Company" | "", "Ocala", "34470", "Zentriq Plumbing"
"invoice: quil fern mgmt 12 oak ave suite 4 miami 33101, service at 77 palm ct tampa" -> "12 oak ave", "Miami", "33101", "Quil Fern Management" | "77 palm ct", "Tampa", "", ""
"Factura a Quil Fern Company. Lugar de trabajo: Zentriq Plumbing, 5840 Fern Rd, Ocala" -> "", "", "", "Quil Fern Company" | "5840 Fern Rd", "Ocala", "", "Zentriq Plumbing"
"Quil Fern hired us, the job is at 77 Palm Ct Tampa FL 33602" -> "", "", "", "Quil Fern" | "77 Palm Ct", "Tampa", "33602", ""
"job site 5840 fern rd ocala, dana reyes is paying" -> "", "", "", "" | "5840 fern rd", "Ocala", "", "" (no name)"""

FIELDS = ("street", "city", "zip_code", "business_name")
PARTS = ("payer", "job_site")
PART_SCHEMA = {"type": "object", "properties": {field: {"type": "string"} for field in FIELDS}, "required": list(FIELDS), "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {"typed": {"type": "string"}, **{part: PART_SCHEMA for part in PARTS}}, "required": ["typed", *PARTS], "additionalProperties": False}


def same_street(one: str, other: str) -> bool:
    """Whether two typed streets may be the same line, also when one is cut short or spelled another way."""
    first, second = (" ".join(re.findall("[0-9A-Z]+", street.upper())) for street in (one, other))
    return bool(first and second) and (first.startswith(second) or second.startswith(first) or first.endswith(second) or second.endswith(first) or first.split()[0] == second.split()[0])


def names_payer_and_site(note: str) -> bool:
    """Whether a note has words for the business that pays and words for the job site. Plain code (CLAUDE.md rule 1), so an ordinary search is read as it always was."""
    return bool((SITE.search(note) or WORK_AT.search(note)) and (PAYER.search(note) or BILL_SOMEBODY.search(note) or BILL_A_COMPANY.search(note)))


def read_parts(response) -> dict[str, dict]:
    """The two parts of the reply, checked as extract.read_reply() checks its one. The copy of the note ends here (working rule W6)."""
    reply = reply_as_json(response)
    if not isinstance(reply, dict) or set(reply) != {"typed", *PARTS}:
        raise ValueError("the model's reply does not hold exactly the two parts")
    if any(not isinstance(reply[part], dict) or set(reply[part]) != set(FIELDS) or any(type(value) is not str for value in reply[part].values()) for part in PARTS):
        raise ValueError("a part of the model's reply does not hold exactly its four texts")
    return {part: reply[part] for part in PARTS}


def extract_note(client, note: str) -> dict:
    """What the app reads from a note, with one call to Claude: the fields of extract.extract_fields(), or, for a note with a payer and a job site, those of both under "payer" and "job_site"."""
    if not names_payer_and_site(note):
        return extract_fields(client, note)
    parts = read_parts(client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, system=PROMPT,
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": note}],
    ))
    typed_codes = {found["code"] for found in FLORIDA_ZIP.finditer(note) if not found["label"]}
    both = {}
    for part, fields in parts.items():
        zip_code = fields["zip_code"].strip() if fields["zip_code"].strip() in typed_codes else ""   # only a code that stands in the note
        read = {**{field: fields[field] for field in ("street", "city", "business_name")}, "is_specific": bool(fields["business_name"].strip())}
        both[part] = with_zip_and_unit(note, read, zip_code)
    if same_street(*(both[part]["street"] for part in PARTS)):      # a landlord and a tenant: the unit is looked up behind the street, so code can't tell whose it is
        for part in PARTS:
            both[part]["unit"] = ""
    return both
