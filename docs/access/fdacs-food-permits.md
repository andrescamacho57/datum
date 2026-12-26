# FDACS food store permits

**What it is:** the Division of Food Safety of the Florida Department of Agriculture and Consumer Services (FDACS) permits and inspects food establishments, and it publishes them as a public map layer. The layer named "Food Entities - Retail" has one row per permit: the store's name, street address, city, ZIP code, county and map position. Most permits look like stores by their names (assumed). Others are vending machines, ice and water kiosks or warehouses, and the layer does not explain the codes that tell them apart.

**Jurisdiction:** Florida, all 67 counties.

**Record types:** food permits of retail stores. That is wider than it sounds. Supermarkets, pharmacies and gas stations are there, and so are bookstores with a café, home improvement stores and car parts stores, because they sell snacks and drinks. Most restaurants are not: the DBPR (Department of Business and Professional Regulation) licenses those (`docs/access/dbpr-hotels-restaurants.md`).

**Investigated:** 2026-12-24, 01:14 to 04:45 UTC (the evening of December 23 in Florida).

**Verdict:** **usable, with one flag.** The state publishes the layer openly, with its query function on. The service states no terms of use at all, and silence is not a yes. The flag goes to the lawyer's list, next to the same question about DBPR's files (Q2). One page of the department's main site still has to be read by a person (see "Terms, robots and rate limits").

## How to read the labels

- **Verified**: read in this run, with the URL and the UTC time.
- **Assumed**: not checked. Said so each time.

## Where it is

| What | URL | Read (UTC) |
|---|---|---|
| The service and its own description | <https://gis.fdacs.gov/mapping/rest/services/DFS/DFS_FOOD_SAFETY_FACILITIES_PUBLIC_VIEW/MapServer> | 2026-12-24T01:14:24Z, HTTP 200 |
| Layer 0, "Food Entities - Retail" | the same address with `/0` | 2026-12-24T01:14:27Z, HTTP 200 |
| Its item page (summary, access and license fields) | the same address with `/info/iteminfo?f=json` | 2026-12-24T01:15:14Z, HTTP 200 |
| The query address the program uses | layer 0 with `/query` | The program's own run ended at 2026-12-24T04:03:14Z, all HTTP 200. A trial had read the whole layer once before, up to 01:17:50Z |

The service is an ArcGIS map service, which is a common kind of map server that answers questions about its data in JSON (a text format programs read). The layer's stated capabilities are "Map,Query,Data", and it returns at most 2,000 rows per question.

## Terms, robots and rate limits

The service describes itself in these words:

> "Displaying all of the active food establishments that FDACS inspects."
> — the item page's summary, 2026-12-24T01:15:14Z

> "This map shows the permitted FDACS food establishments located in the State of Florida."
> — the last sentence of the service description, 2026-12-24T01:14:24Z

| Question | Answer |
|---|---|
| Any wording on automated access, bulk download or rate limits? | None. The fields made for it, `licenseInfo` and `accessInformation`, are empty, and so is `copyrightText` on the service and on the layer |
| Any wording on commercial use, resale or republishing? | None |
| Any disclaimer of accuracy? | None on the service |
| Robots file | <https://gis.fdacs.gov/robots.txt> answers HTTP 404 (2026-12-24T01:14:24Z, before the first question, and again at 01:49:55Z). There is no robots file, so nothing is disallowed. That is not a permission |
| Login, key or bot check | None |

**Reading:** unaddressed. The words "PUBLIC_VIEW" in the service's name and the open query capability say the state means it to be read, and Florida's public records law covers the record (chapter 119, quoted in `docs/access/dbpr-hotels-restaurants.md`). Neither says that a business may republish it. **Flagged, not decided.**

**What the program does because of it:** one question at a time, two seconds apart. A download is 25 questions in about one minute: one for the number of permits, 23 for the pages that hold them, and one that comes back empty. A download that holds another number of permits than the layer counts is refused. With a file of the last seven days on disk the program asks nothing. It says that a program is asking, it does not retry, it stops at the first refusal, and it refuses to be sent on to another site. The test visit (`src/datum/source_visit.py`) asks only the first question, the number of permits, once a run.

### Two other sites of the department that Datum's programs stay away from

- **The main site, `www.fdacs.gov`.** Its robots file (<https://www.fdacs.gov/robots.txt>, 2026-12-24T02:04:10Z) lets in a list of named search engines and tells every other program to stay out (`User-agent: *`, `Disallow: /`). It has a page titled "Internet Disclaimer", <https://www.fdacs.gov/Privacy-Policy/Internet-Disclaimer>, that this run did not read for that reason. **Nobody has read it yet.** It is the one place where the department may say something about reuse, and so it is left for the lawyer who answers question Q156. One slip is on record here: the privacy policy page and one address that does not exist were requested in the same step as the robots file, before anyone had read it. The privacy policy says nothing about reuse. No program of Datum's requests that site again.
- **The permit search page, `foodpermit.fdacs.gov`.** It closed the connection on a program (2026-12-24), so nothing of Datum's requests it.

## What Datum takes, and what it never asks for

The layer has 22 fields. Every question for permits names the ones the program wants, so the others never leave the state's server.

**One slip is on record.** Before this table existed, one question of the investigation (2026-12-24T01:14:53Z) asked for `OWNER_CONTACT_NAME` along with the address of nine stores of one chain, to see what the field holds. The answer named two people. It sat in one scratch file of the investigation, which was deleted the same day, and it is in no table. The trial also asked for `FE_DESCRIPTION`. The program has never asked for either.

| Field | Taken? | Why |
|---|---|---|
| `FOOD_ENTITY_NUM` | Yes | The permit number, 5 to 7 digits. The key |
| `FE_TYPE` | Yes | The permit's type code. It tells a store from a vending machine |
| `FOOD_ENTITY_NAME` | Yes | The store's name, often with its store number |
| `ADDRESS_LINE_1`, `CITY`, `ZIP`, `COUNTY` | Yes | Where the store is |
| the map position | Yes | Which store is nearest to a ZIP code |
| `OWNERS_PK` | Yes | The state's own number for the permit's owner. It groups the stores of one owner and names nobody |
| `FE_CONTACT_NAME`, `FE_CONTACT_EMAILL`, `FE_CONTACT_PHONE` | **Never** | A person at the store |
| `OWNER_CONTACT_NAME`, `OWNER_CONTACT_EMAIL`, `OWNER_CONTACT_PHONE` | **Never** | A person at the owner |
| `FE_DESCRIPTION` | **Never** | It says LOW, MEDIUM or HIGH RISK. That is how risky the kind of food is, for planning inspections. In a risk report it would read as a verdict on the business |
| `OBJECTID` | Only to page through | The layer's own row number. It is not kept |
| the other 5 | No | Not needed |

**Consumer data boundary:** nothing here concerns anyone's credit. A store name can hold a person's name ("JOHN'S PRODUCE"). Rulings R4 and R19 say how far a person's name may go, and a store name with one in it is no exception.

## Counts (verified on the program's copy, 2026-12-24T04:03:14Z)

| What | Count |
|---|---|
| Permits | 45,006, every number distinct. The layer's own count is the same (2026-12-24T04:40:42Z) |
| Type codes (`FE_TYPE`) | 70 |
| Permits that are vending machines (type 515) or ice and water kiosks (type 510) | 3,381 |
| Counties | 67. 21 rows have no county |
| Rows with no ZIP code, street, city or map position | 0 |
| Rows with a position outside Florida | 12 |
| Owners (`OWNERS_PK`) | 23,107 |

The state gives no list of what the type codes mean. 515 and 510 were read off the names: 792 of the 2,833 rows of type 515 are called "VW PUBLIX", which is the water machine outside the supermarket. The other 68 codes are not understood, and not all of their 41,625 permits are stores. 129 of them have WAREHOUSE, STORAGE, VENDING, COMMISSARY or DISTRIBUTION in the name, and one address in Orlando holds 84 permits, most of them of two types, which looks like a kitchen that small food makers share (assumed). Which types may be shown as a store is for the leg that shows them.

## A stable public address for one permit

**Yes, verified for one permit** (2026-12-24T04:44:29Z). The query address with a permit number returns a page a person can read:

`https://gis.fdacs.gov/mapping/rest/services/DFS/DFS_FOOD_SAFETY_FACILITIES_PUBLIC_VIEW/MapServer/0/query?where=FOOD_ENTITY_NUM%3D%2775022%27&outFields=FOOD_ENTITY_NUM%2CFOOD_ENTITY_NAME%2CADDRESS_LINE_1%2CCITY%2CZIP%2CCOUNTY&returnGeometry=false&f=html`

It names the six fields to show, so it does not show the contacts or the risk word. It is a plain page with the state's own field names, and not a pretty one.

## Limits that a page has to say or respect

- **The permit names no legal owner.** It gives the sign's name and an owner number. Which company is behind it has to come from another record (`docs/access/tax-roll.md`).
- **A permit can outlive a store.** Party City still holds a permit at 11112 San Jose Blvd, Unit 12, where Five Below is on record too. So a page says "on record" with the date, and never "open".
- **No date on a row.** The layer gives no issue date and no date of last change. The only date Datum has is the day it read the layer.

## Open questions

1. What does the department's "Internet Disclaimer" page say? It is left for the lawyer, with question Q156.
2. Is silence enough to show these rows in a paid product? For the lawyer's list.
3. What do the 70 type codes mean? A question for the Division of Food Safety.
4. How often does the state refresh the layer? Not stated. Two copies a week apart would show it.
