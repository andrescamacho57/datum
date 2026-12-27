# The business property tax roll

**What it is:** every Florida county taxes the equipment and furniture a business uses, which the law calls tangible personal property. To do that, the county's property appraiser keeps a list with one account per business per site: who owns the equipment, and at which street address it stands. The list is called the tax roll. The Florida Department of Revenue collects the rolls of all 67 counties and publishes them as files.

**Why Datum wants it:** it is the one public record that puts a company's legal name next to the street address of its store. Sunbiz, the state's company register, holds one principal address per company, and that is the head office.

**Two copies are used:**

1. **The state's copy**, all 67 counties: the "NAP" files (Name, Address, Personal property) of the Department of Revenue. It holds the final rolls of 2026.
2. **Jacksonville's own copy**, Duval County only: it gives the owner's full name, where the state's copy stops at 30 letters, and the store's name, which the state's copy does not have. The city posts a new file every month and calls it "UNCERTIFIED TAX ROLL DATA". The roll it certified is the one of October 13, 2026, on the same page. Datum takes the monthly file, because it is the newer one.

**Jurisdiction:** Florida.

**Investigated:** 2026-12-24, 00:54 to 04:45 UTC (the evening of December 23 in Florida). The county files kept arriving after that, one at a time, and the fetch manifest has the time of each.

**Verdict:** **usable, with two flags.** The state's page says there are no restrictions on use "unless specified here: Ch. 119", the public records law, and says nothing about a program that downloads. Jacksonville's download page states no terms, and the city's site policy claims copyright in "the Material on this website" (both are flag 1). And the roll lists people as well as companies, so what may leave staging needs a rule (flag 2, see "People on the roll").

## How to read the labels

- **Verified**: read in this run, with the URL and the UTC time.
- **Assumed**: not checked. Said so each time.

## Where the files are

| What | URL | Read (UTC) |
|---|---|---|
| The state's page about the files | <https://floridarevenue.com/property/Pages/DataPortal_RequestAssessmentRollGISData.aspx> | 2026-12-24T01:50:11Z, HTTP 200 |
| The folder of the 2026 final files, one zip per county, 67 zips, 53.6 MB | `https://floridarevenue.com/property/dataportal/Documents/PTO Data Portal/Tax Roll Data Files/NAP/2026F/` | 2026-12-24T00:55Z |
| The state's field guide (PDF, 283,728 bytes) | <https://floridarevenue.com/property/dataportal/Documents/PTO%20Data%20Portal/User%20Guides/2026%20Users%20guide%20and%20quick%20reference/2026_NAL_SDF_NAP_Users_Guide.pdf> | 2026-12-24T01:51:07Z, HTTP 200 |
| Jacksonville's download page | <https://www.jacksonville.gov/departments/property-appraiser/data-offerings> | 2026-12-24T01:50:11Z, HTTP 200 |
| Jacksonville's site policy | <https://www.jacksonville.gov/Departments/Property-Appraiser/Site-Policy> | 2026-12-24T01:50:14Z, HTTP 200 |

The address of Jacksonville's file changes every month, so the program reads the link from the download page and never guesses it.

## Terms, robots and rate limits

### The state's copy

> "The Department of Revenue publishes assessment rolls in compliance with chapter 119, Florida Statutes. The files publicly available through the Department and county property appraisers do not contain confidential records, such as social security numbers and the records of property owners exempt from public records disclosure under section 119.071, Florida Statutes ."

> "There are no restrictions on the use of tax rolls or public records unless specified here: Ch. 119, F.S. - Public Records"

> "Only the most current version of each roll type is posted on our website. Data from previous years or prior rolls from the current year are available by request."

— the state's page above, 2026-12-24T01:50:11Z

| Question | Answer |
|---|---|
| Any wording on automated access or bulk download? | None |
| Any wording on commercial use or republishing? | "There are no restrictions on the use of tax rolls or public records unless specified here: Ch. 119, F.S. - Public Records", quoted above. Commercial use is not named |
| Robots file | <https://floridarevenue.com/robots.txt>, 2026-12-24T01:49:50Z, HTTP 200. The group for every program (`User-agent: *`) disallows `/Forms_library/20*`, `/dor/*`, `*/Lists/*`, `*/disasterprep/*`, `*/salestaxholiday*`, `*/backtoschool/*`, `*/freedommonth/*`, `*/tooltime/*` and `*/huntingseason/*`. The folder above is in none of them |
| Rate limit | Not published, and real. The server answers HTTP 429 ("too many requests") with `Retry-After: 120`, a wait of two minutes. In the night of December 24, 2026, up to 06:46 UTC, it refused 13 of the 24 requests that the program made for a file, and from 06:06 to 06:41 UTC it served nothing. The program waits as long as the server says, and twice as long after each further refusal. The test visit (`src/datum/source_visit.py`) asks for the folder's list once a run and never for a file, and it does not try again |

**Reading:** the page's own words put one condition on the use, chapter 119, the public records law. What that chapter means for a paid product is for a lawyer, and the page does not say whether a program may do the downloading. **Flagged, not decided** (question Q156). The other limit is speed: at one file every five minutes all 67 take six hours at best, each time new rolls are posted. Between 05:45 and 06:46 UTC on that night six files came, and at that pace all 67 would take about 14 hours.

### Jacksonville's copy

> "The Duval County Property Appraiser's Office provides a wide variety of information via the online Property Search for real property, Advanced Search, and Tangible Search."

> "Also available are the data set downloads: Real Estate, Tangible, GIS Data, Sales Data"

— the download page, 2026-12-24T01:50:11Z. It states no price and no terms.

> "The content of the Duval County Property Appraiser's Internet site is provided for information purposes only."

> "Copyright in the Material on this website is owned by the City of Jacksonville and the Duval County Property Appraiser's Office. You acknowledge and accept that your use of the Duval County Property Appraiser's Internet site indicates your acceptance of this disclaimer and the following Privacy Statement."

> "Public records are subject to the rules and requirements located in Chapter 119, Florida Statutes."

— the site policy, 2026-12-24T01:50:14Z

| Question | Answer |
|---|---|
| Any wording on automated access or bulk download? | None on either page |
| Any wording on commercial use or republishing? | The site policy claims copyright in "the Material on this website", quoted above, and says nothing else about reuse. Whether that reaches a public record offered as a download is a question for a lawyer |
| Robots file | <https://www.jacksonville.gov/robots.txt>, 2026-12-24T01:49:53Z, HTTP 200. It disallows `/specialpages/` and `/admin/` only |

**Reading:** nothing allows the reuse, and the copyright sentence may speak against it. **Flagged, not decided** (question Q156). If the answer is no, Duval falls back to the state's copy. That would cost the store names, the full owner names, and 358 of 30,546 accounts, which only Jacksonville's newer file holds.

### Every site the investigation asked for a tax roll

The robots file comes first, alone, and somebody reads it before anything else is asked for. The investigation did not always keep that order. All times are of 2026-12-24, UTC.

| Site | Its robots file | What was asked of it | Right order? |
|---|---|---|---|
| `floridarevenue.com`, the state | Read at 01:49:50. Nothing used here is disallowed | A page of the data portal at 00:54:58, then the list of the folder and the first files | **No** |
| `www.jacksonville.gov`, the city | Read at 01:49:53. Nothing used here is disallowed | The download page and the file, from about 00:55 | **No** |
| `paopropertysearch.coj.net`, Duval County's search page | Asked for at 04:44:12. There is none (HTTP 404) | One account's page, some hours earlier | **No** |
| `www.sjcpa.gov`, St. Johns County's property appraiser | Read at 00:54:39. Nothing is disallowed, and it asks for ten seconds between two requests | Two files of the county's own copy, before about 01:11. Their addresses, the time between them and the site's terms were not written down, so this copy may not be used until somebody reads the terms | Yes |
| `county-taxes.net`, where tax collectors publish bills | Fetched at 01:14:27 | One page at 01:14:32, in the same step, so nobody had read the file in between. The site answered with a bot check, and nothing of it is used | **No** |
| `duval.county-taxes.com`, the same for Duval County | Read at 01:14:30. It keeps out every program that it does not name | Nothing else | Yes |

No program of Datum's requests the last four sites.

### The public records law

> "all state, county, and municipal records are open for personal inspection and copying by any person"
> — section 119.01(1), Florida Statutes, read on 2026-12-18 and not again in this run. Its address is in `docs/access/dbpr-hotels-restaurants.md`

What a business FILES with the county (its yearly return, with its equipment and costs) is confidential under section 193.074, Florida Statutes (<https://m.flsenate.gov/Statutes/193.074>). The roll the county makes from the returns is the public part, and it is the only part here.

## What Datum takes, and what it never keeps

The state's file has 36 columns. The program reads the zip in memory and writes 12 of them, so the others are never on disk and never reach Snowflake.

| Column | Kept? | What it is |
|---|---|---|
| `CO_NO`, `ACCT_ID` | Yes | County number and account number. Together they are the key |
| `ASMNT_YR` | Yes | The roll's year. "The roll is based on the property appraiser's assessment as of January 1 of the assessment year." |
| `NAICS_CD` | Yes | The kind of business, a standard six-digit code |
| `OWN_NAM` | Yes | The owner's name. The guide allows 50 letters. Of the ten files opened, eight stop at 30, Alachua's stops at 28 and Miami-Dade's goes to 50. So a name can have lost its end |
| `OWN_ADDR`, `OWN_CITY`, `OWN_STATE`, `OWN_ZIPCD` | Yes, to compare only | Where the tax bill is mailed. It helps to tell one company from another. No street or town of it is ever shown. Its ZIP code is, in one case: when the bill goes to the site itself and the site's own ZIP code is missing (ruling R35) |
| `PHY_ADDR`, `PHY_CITY`, `PHY_ZIPCD` | Yes | Where the equipment is: the store |
| `EXMPT` | **Never** | Exemption codes. The list includes "Blind", "Total and Permanent Disability", "Widows and Widowers" and "Disabled Veterans", which are facts about a person |
| the values, the penalty rate and the exemption amount (9 columns) | **Never** | What the equipment is worth and what is owed |
| `FIDU_*` (6 columns) | **Never** | Who pays the bill for the owner |
| the other 8 | No | Not needed |

From Jacksonville's file (21 fields, no header row) the program writes three: the account number, the owner's name and the store's name ("doing business as").

**One slip is on record.** Before the program existed, the investigation kept ten whole zips on its own machine, the state's of nine counties and Jacksonville's, with the tax values and the exemption codes in them. It also kept St. Johns County's own copy of the roll, which adds nothing to the state's and is not used. They were deleted on 2026-12-24 at 05:34 UTC. Just before that, the program read the ten zips once more and wrote the same files that are on disk now. Two working files made from the zips were overlooked at that moment: one held all 21 fields of Jacksonville's file, and one held a column of tax values. Both were deleted at 06:09 UTC, and by 06:15 UTC so was every other working file and table of the trial that held a name or a value from the rolls. What is left are the files the program wrote and a test database made from them, which hold the kept columns only.

**Consumer data boundary:** nobody's credit is in these files. The tax values and the penalty rate come closest to a fact about money, and they are never kept.

## People on the roll

The roll is about equipment, not about companies, so people are on it: a barber who works under their own name, a doctor, the owner of a furnished rental home. In seven counties, roughly half of the accounts have no legal word (LLC, INC, CORP ...) in the owner's name.

Raw and staging hold every row, the same as for other sources (ruling R19). No person's name goes further, and that never loosens without a lawyer (rulings R4 and R19). Whether a business's name may, and what proves that it is one, is for the rulings that come with the link models, in `docs/phase_b_rulings.md`. Until those exist, nothing from the roll goes past staging.

## Counts (verified on the first ten files)

A ZIP code counts as missing when it is empty, all zeros or `99999`. Some counties write zeros where they have no address. 22 more ZIP codes cannot be read, most of them because digits are missing, and the table does not count those.

| County | Accounts, all distinct | No ZIP code for the site | No street number |
|---|---|---|---|
| Miami-Dade | 115,287 | 8,985 | 8,986 |
| Lee | 80,264 | 41 | 0 |
| Orange | 62,940 | 10,197 | 9,723 |
| Hillsborough | 42,903 | 2,251 | 513 |
| Duval | 30,448 | 29 | 2,300 |
| St. Johns | 13,710 | 9,793 | 1,383 |
| Leon | 12,966 | 5,322 | 1,484 |
| Alachua | 11,875 | 9,941 | 2,659 |
| Hernando | 8,478 | 591 | 634 |
| Clay | 5,652 | 1,040 | 1,275 |

Jacksonville's file of December 1, 2026: 30,718 rows and 30,546 accounts. 115 accounts have more than one row, one per site, always with the same owner and store name. 9,705 rows give a store's name. One of the rows is broken over three lines by a line break inside a field. Six more rows hold one separator too many, and they are left out. In these six a person can see that it stands in the mailing address, but a row does not say so itself, and a program that guessed could give a store another owner. The state's copy still holds those six accounts.

The two published copies of Duval's roll do not hold the same accounts: 30,194 are in both, 254 only in the state's, and 358 only in Jacksonville's. The state's copy describes January 1, 2026, and Jacksonville's file is dated eleven months later.

## A stable public address for one account

| County | Address |
|---|---|
| Duval | `https://paopropertysearch.coj.net/Tangible/Detail.aspx?TPP=<account number>`, a page for that account (verified for one account). The site has no robots file, so nothing is disallowed. The site's search page says that its data "should not be used for any official business" (read by a person on Dec 23, 2026, question Q154). No program of Datum's requests this site: a person opens the page from a link |
| the other 66 | None found that works for every county. A citation gives the state's page above, the county and the account number, the way ruling R9 does for a federal lien |

## The kind of business, and what a page may say from it

Since the draft of December 26, 2026, a card and a report can say in one sentence what a company is, read from `NAICS_CD` (`src/datum/descriptions.py`). NAICS is the standard list of kinds of business. A code can be wrong, because the county or the business's own return chose it, so four things stand between the code and the page:

1. **Everyday words that are never narrower than the code's official title** (`src/datum/business_kinds.csv`, 323 codes). A code that says little has no words, and neither has one about mental health or addiction.
2. **The name must not disagree.** `src/datum/business_words.csv` holds words that state a trade, such as ROOFING, and the codes that say the same. Every word that states a trade has to agree with the code, and the next trade in the official list is already another one: a plumbing company that the county lists as a painter gets no sentence.
3. **A name that says nothing** gets a sentence only for a business that customers walk into: vehicle dealers, health and child care, lodging, food and drink, and auto repair. Among the other kinds, such as contractors and shops, 9 of 37 did not fit in the checks below. The code also has to be one that counties rarely get wrong. `names_checked` and `names_that_fit` in `business_kinds.csv` count, for each code, the names that state a trade and those with at least one word that fits (from the 461,474 accounts with a code, December 26, 2026). At least 60 names and 94 in 100 are asked for. The sentence then only says how the county lists the company. One exception: ten records or more of one company with the same code are believed in every kind that counties rarely get wrong. 56 companies are in it, such as a chain of grocery stores.
4. **Two thirds of all the company's records have to agree.** One that says something else, or too little, counts against the sentence. After a search for one of its trade names, only the records under that name count.

**How often it is right.** ChatGPT (Plus, effort High, with web search, in temporary chats) was given names and addresses and asked what each business is, without seeing Datum's words. The rules were changed after each of the first six checks, and every check used new companies.

| Check | Companies | Found on the web | Fit | Did not fit |
|---|---|---|---|---|
| Third | 100 | 95 | 89 | 6 |
| Fourth | 100 | 96 | 89 | 7 |
| Fifth | 100 | 91 | 83 | 8 |
| Sixth, only names that say nothing, in the walk-in kinds | 60 | 53 | 50 | 3 |
| Seventh, the rules that went live | 90 | 83 | 78 | 5 |

What the fourth and the fifth say together, by what a sentence rests on: where the name says the same as the code it fit 92 of 97, from the other stores of a brand 30 of 30, and from the code alone 50 of 60. That last number is why rule 3 now asks for a walk-in kind. The sixth check tried this rule on companies that no check had seen before, and 50 of 53 fit (94 in 100). So of the sentences that are left, about 95 in 100 fit. The rest is mostly the county's own record saying something else than the web does, and every sentence names that record.

The seventh check, of December 26, 2026, was the first of the rules as they went live, on 90 new companies. 78 of the 83 it found fit (94 in 100). One of the other five was plainly another business: a liquor store that the county lists as a bar. The other four were near: a seller of flooring listed as a flooring contractor, a pet supply wholesaler as a store, a workshop school as a trade school, and an importer of cabinets as a maker. Four coffee and juice bars that Datum calls restaurants were counted as fitting. Without them it would be 74 of 83.

Not checked this way: sentences from a contractor license, because the license itself states the trade.

**A contractor license** speaks only when every name of the company that states a trade states the license's, and every tax record it has says that trade or too little to disagree, because a license says what a company may do and not what it does. **A brand** speaks for a company that is registered to trade under it, when the words behind the brand say which store it is, or when the brand states its own trade.

**How many companies get a sentence.** 120,972 active companies from their own records or contractor licenses. In two sets of random registered companies that is about 3 to 8 in 100, and among companies with a store on record 26 in 100. A company without one gets no line at all (decision d60).

## Limits that a page has to say or respect

- **It is a picture of January 1.** A store that opened later in the year is missing, and one that closed is still there. So a page says "on record" with the year, and never "open".
- **Some counties write the store's name where the owner belongs.** St. Johns does it often. Then the record says which store is there and not which company runs it.
- **ZIP codes are missing in some counties**, so an address is compared by county, street number and street.

## Open questions

1. May the two copies be fetched by a program, and used and shown in a paid product? For the lawyer's list (question Q156).
2. Do the other 57 files look like the ten opened so far? The program checks each file, refuses one in another shape, says so, and goes on with the next county.
3. Does the state post the next file in July (preliminary) or only in October? The page says preliminary files go up on July 1.
