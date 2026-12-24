# DBPR alcoholic beverage licenses and tobacco permits

**What it is:** the Florida Department of Business and Professional Regulation (DBPR) licenses sellers, distributors and makers of alcohol and tobacco through its Division of Alcoholic Beverages and Tobacco (ABT). The division publishes free CSV (comma-separated values) files of its licensees on the same host as the construction files in `docs/access/dbpr.md`.

**Jurisdiction:** Florida, statewide.

**Record types:** alcoholic beverage licenses (retail, distributor, manufacturer), tobacco permits, revoked licenses, a daily activity file, brand registrations.

**Investigated:** 2026-12-18, about 03:54 to 04:15 UTC. Clock readings: `timeapi.io` returned 2026-12-18T03:55:57Z; DBPR's own pages stamped 22:56:05 to 22:57:20 EST on 12/17/2026, which is 03:56:05Z to 03:57:20Z on 2026-12-18. This run had no clock after 03:57:20Z, so later fetches are marked "after 03:57Z".

**Verdict:** not usable as of this run. The host that holds the files and their terms, `www2.myfloridalicense.com`, answered **HTTP 403 Forbidden to all five requests** this run made, including `robots.txt`. No file was opened, so the layout, the sizes and the terms for these files are not verified. See "Verdict" at the end for what would change this.

## How to read the labels

| Label | Meaning |
|---|---|
| **[verified]** | Fetched in this run from the stated URL at the stated UTC time |
| **[unsourced]** | Not fetched from the state by this run. Each one says where it came from: the earlier run recorded in `docs/access/dbpr.md`, a search engine's index of the state's page, or a third party |
| **[assumed]** | An inference of this run. Not observed anywhere |

A search engine's index is a copy of a page made on an unknown earlier date, and the search tool returns a summary of it, not the page. Wording taken from it is close to the state's but must not be treated as a verbatim quote of the live page.

## Access barriers met

| # | Request | Result | When (UTC) |
|---|---|---|---|
| 1 | `https://www2.myfloridalicense.com/alcoholic-beverages-and-tobacco/public-records/` | 403 Forbidden | 2026-12-18, about 03:55Z |
| 2 | `https://www2.myfloridalicense.com/robots.txt` | 403 Forbidden | about 03:55Z |
| 3 | `https://www2.myfloridalicense.com/public-records-read-medisclaimer/` | 403 Forbidden | about 03:55Z |
| 4 | `https://www2.myfloridalicense.com/alcoholic-beverages-and-tobacco/public-records-layout-information/` | 403 Forbidden | about 03:56Z |
| 5 | `https://www2.myfloridalicense.com/sto/file_download/extracts/bd400revok.csv` (picked as probably the smallest file) | 403 Forbidden | between 03:56Z and 03:57Z |
| 6 | `https://www.myfloridalicense.com/robots.txt` | 404 Not Found | about 03:55Z |
| 7 | Five pages on `www.myfloridalicense.com` (two search pages and three license detail pages) | 200, content returned | 03:56:05Z to 03:57:20Z |

All seven rows are **[verified]**.

- **The block is on the whole `www2` host for this run's client**, not on one folder: a page, the robots file, a layout page and a file in `/sto/` were all refused. The `www` host answered normally in the same two minutes, so the network path was working.
- **This run did not try to get around the block.** No change of User-Agent (the name a program sends to identify itself), no proxy, no archive copy of the files. A request to the Internet Archive's copy of the download page was refused by this run's own fetch tool before it left, so nothing was read from there either.
- **This run's client was a hosted fetch tool with its own network address and its own User-Agent, not the Mac and not `src/datum/dbpr.py`.** The 403 may apply only to data-centre addresses or to that tool. This run could not test from the Mac. **[assumed]**
- **A third party saw the same thing three weeks ago.** A public monitoring issue dated 2026-11-28 lists "HTTP 403 from `https://www2.myfloridalicense.com/sto/file_download/extracts/bd400lic.csv`" and, in the same alert, "HTTP 403 from `https://www2.myfloridalicense.com/sto/file_download/extracts//CONSTRUCTIONLICENSE_1.csv`", compared with a good run on 2026-11-27 (a public issue on GitHub, fetched after 03:56Z; its address is not kept here because it carries a person's user name). **[verified]** that the issue says this; **[unsourced]** that the state returned it. That monitor runs on GitHub's servers, also data-centre addresses.
- **The second URL in that alert is the construction file Datum downloaded on 2026-11-12.** Datum has no scheduled refresh: `src/datum/dbpr.py` was run by hand, and its download command was removed on 2026-12-24. Whether that file can still be fetched was not known to this run; the check from the Mac below asked for it once.
- No CAPTCHA (a "prove you are human" test), no login and no rate-limit message was met on either host. **[verified]** for the pages in row 7; nothing can be said for `www2` because no page body came back.

## Where the files are

Download page: <https://www2.myfloridalicense.com/alcoholic-beverages-and-tobacco/public-records/> (403 this run).

Nothing in this table is verified. File URLs come from a search engine's index of the folder `https://www2.myfloridalicense.com/sto/file_download/extracts/` and from two third parties. File descriptions come from the search tool's summary of the download page.

| File, as the state's page is reported to name it | URL | Scope | Source of the URL |
|---|---|---|---|
| Alcoholic Beverages and Tobacco Licensees: "Active, inactive, escrow, temporary, and delinquent licensees (null & void records are not included in this download)" | `https://www2.myfloridalicense.com/sto/file_download/extracts/bd400lic.csv` | Statewide, all series. That this URL is this file is **[assumed]** from the file name | Search index; third-party monitor above; third-party listing below |
| Retail Alcoholic Beverage Licenses: "Active, escrow, temporary and delinquent licenses" | `…/extracts/bd4006lic.csv` | Statewide, one profession (4006) | Search index, which gives this title for this URL |
| Alcoholic Beverage Distributors, Importers, Exporters, and Manufacturers Licenses: "Active, escrow, temporary and delinquent licenses (null & void, revoked and transferred records are not included in this download)" | `…/extracts/bd4005lic.csv` | Statewide, one profession (4005) | Search index, which gives this title for this URL |
| Retail Tobacco Product Dealer Permits: "Active, escrow, temporary and delinquent permits (null & void, revoked and transferred records are not included in this download)" | `…/extracts/bdTOBlic.csv` | Statewide. That this URL is this file is **[assumed]** from the file name | Search index |
| Alcoholic Beverages and Tobacco Licensees (Revoked) | `…/extracts/bd400revok.csv` | Statewide | Search index, which gives this title for this URL |
| Alcoholic Beverages and Tobacco Daily Activity: "Daily license processing activity" | `…/extracts/daily.csv` | Statewide, one day's changes | Third-party listing only (a public listing on a data marketplace, fetched after 03:56Z; its address is not kept here because it carries a user name) |
| A second, stand-alone tobacco permit file ("active and delinquent permits") | Could not determine | | |
| Cigarette & Tobacco Distributors, Importers, Exporters, and Manufacturers Licenses: "Active, temporary and delinquent licenses" | Could not determine | | |
| Alcoholic Beverage Brands ("active and delinquent registrations") and Alcoholic Beverage Brand Registrants ("active registrants") | Could not determine | Product registrations, not licenses. Out of scope for a "Licensed as" line | |

All **[unsourced]** unless marked **[assumed]**.

- **Per district or per series?** Every file name seen is statewide: one file for all series (`bd400`) and one per profession (`bd4005`, `bd4006`, `bdTOB`). No per-district file name was seen anywhere. Could not determine whether the download page also offers per-district files. **[unsourced]**
- **Sizes:** could not determine. No file was opened.
- **Header row, delimiter, quoting:** not verified. The state's ReadMe is reported to say the files are "formatted as ASCII text, quote/comma delimited" (see "Terms"). The third-party listing says of `daily.csv`: "Quote/comma delimited CSV, **no header row**, 17 columns in DBPR's published layout order." The construction file on the same host has no header row (`docs/access/dbpr.md`). So "no header, every field quoted, comma-delimited" is likely, and is **[assumed]** for the ABT license files until one is opened.
- **Where the state documents the layout:** <https://www2.myfloridalicense.com/alcoholic-beverages-and-tobacco/public-records-layout-information/> ("Public Records Layout Information", 403 this run) and a general PDF, <https://www2.myfloridalicense.com/sto/documents/readme.pdf> (not requested). **[unsourced]**, from the search index.

### Discipline and administrative-case files

- The download page lists the revoked-licensee file above. **[unsourced]**
- "Administrative Case Actions", by year and month back to 2011, are reported to sit on a **different page**: <https://www2.myfloridalicense.com/alcoholic-beverages-and-tobacco/daily-license-status-reporting-data/>. That page is also reported to say "These extract files are updated every morning." Their format, URLs and columns: could not determine. Because they are on another page, they are outside this report's one source. **[unsourced]**

## Terms, robots and rate limits

### ReadMe/Disclaimer

<https://www2.myfloridalicense.com/public-records-read-medisclaimer/> returned 403 this run, so **the current text was not read**. Two copies exist:

1. **The earlier run** fetched it on 2026-11-12T06:47Z and quoted three passages in `docs/access/dbpr.md`. **[unsourced]** in this run.
2. **A mirror**: a University of Florida GeoPlan metadata page that reproduces DBPR's disclaimer inside a data set dated 2017-03-01 (<https://www.fla-etat.org/est/metadata/gc_hoa.htm>, fetched 2026-12-18 after 03:57Z). **[verified]** that the mirror says this; **[unsourced]** that the state's page says it today. Its text matches the three passages of the earlier run word for word, except the last link.

The mirror's copy, in order:

> "Under Chapter 119, Florida Statutes, the Department of Business and Professional Regulation (DBPR) is required to make available for inspection and copying any public record regardless of physical format, which is not otherwise exempted from public access by general law. To fulfill this obligation, the DBPR provides copies of electronic records to the public through free download. DBPR is only required to provide data in the format in which it is maintained and, as a result, does not provide paper copies of this information. In addition, the DBPR is not required to reformat its records to meet a requestor's particular needs."

> "Section 119.01(2)(b), F.S., requires only that the agency provide electronic data in some common format such as, but not limited to, the American Standard Code for Information Interchange (ASCII) text format. As, the download files provided by DBPR are formatted as ASCII text, quote/comma delimited."

> "DBPR does not offer technical support during or after the download process. If you require assistance, please refer to your computer manuals or contact your Corporate Help Desk or Internet Service Provider."

> "The department is not responsible for damages sustained to existing user data, software and/or hardware from data obtained through the download process."

> "Although data is refreshed weekly, system maintenance may delay the updating of files. To determine the timeliness of the data, please refer to the date posted. For up-to-the-minute license verification, please call our Customer Contact Center at 850.487.1395 or access the DBPR's license search feature at https://www.myfloridalicense.com/wl11.asp."

The fetch tool returned the mirror in pieces of under 120 characters each, which were joined here in order. A word could differ at a join.

The ABT download page is reported to say "Prior to downloading any files from this site, please review our ReadMe/Disclaimer." **[unsourced]**, search index.

### What the terms allow or forbid

| Question | Answer | Basis |
|---|---|---|
| Automated download | **Silent.** No clause allows or forbids it | Earlier run's reading of the ReadMe and of <https://www2.myfloridalicense.com/disclaimer/>; the mirror copy read in this run. **[unsourced]** for today's text |
| Redistribution | **Silent** | Same |
| Commercial use | **Silent** | Same |
| A separate terms-of-use page for these files | None found. The `www` pages link a Privacy Statement at <https://www2.myfloridalicense.com/privacy-policy/> (not readable this run, on the blocked host) | **[verified]** that the link exists (03:56:05Z); content not read |

Reading: the written terms are silent, as they were for the construction files. But **a 403 is the server refusing the client that asked**, and that weighs more than silent terms. Automated access is **unaddressed in writing and refused in practice to this run's client**. Flag for Andres, and for legal review before this data appears in a paid product.

### The public-records statute the state cites

The ReadMe cites "Chapter 119, Florida Statutes" and, in the mirror, section 119.01(2)(b). From the 2026 Florida Statutes, section 119.01 (<https://www.leg.state.fl.us/Statutes/index.cfm?App_mode=Display_Statute&URL=0100-0199/0119/Sections/0119.01.html>, fetched 2026-12-18 after 03:57Z) **[verified]**:

> "(1) It is the policy of this state that all state, county, and municipal records are open for personal inspection and copying by any person. Providing access to public records is a duty of each agency."

> "(2)(a) Automation of public records must not erode the right of access to those records."

> "(2)(e) Providing access to public records by remote electronic means is an additional method of access that agencies should strive to provide to the extent feasible. If an agency provides access to public records by remote electronic means, such access should be provided in the most cost-effective and efficient manner available to the agency providing the information."

> "(2)(f) Each agency that maintains a public record in an electronic record-keeping system shall provide to any person, pursuant to this chapter, a copy of any public record in that system which is not exempted by law from public disclosure."

The statute's first sentence and paragraphs (2)(e) and (2)(f) were returned in pieces and joined here in order. Section 119.01(2)(b) itself was not fetched. The statute gives a right to a copy of the record. It does not say an agency must serve any program at any rate, so it does not settle the 403.

### robots.txt

A robots file is a site's public note to automated clients about which paths they should not request.

| Host | What is on it | Result this run | What it says |
|---|---|---|---|
| `www2.myfloridalicense.com` | The download page, the ReadMe, the layout page, the files in `/sto/file_download/extracts/` | **403 Forbidden**, 2026-12-18 about 03:55Z **[verified]** | Not read this run. The earlier run (2026-11-12T06:47Z) recorded that it disallows only `/wp-admin/`, `/wp-includes/`, `/wp-content/`, `/xmlrpc.php` and `/author/*`, with no `Crawl-delay`, so `/sto/` was **not** disallowed then. **[unsourced]** in this run |
| `www.myfloridalicense.com` | The license search and the license detail pages | **404 Not Found**, 2026-12-18 about 03:55Z **[verified]** | There is no robots file. Nothing is disallowed, including `/LicenseDetail.asp` and `/portalsearches/` |

The robots standard, RFC 9309 section 2.3.1.3, says that when a robots file is unavailable, with status codes 400 to 499 given as the example, a crawler may access any resource on the server (<https://www.rfc-editor.org/rfc/rfc9309.html>, fetched after 03:57Z; paraphrased, because the fetch tool would not return the full sentence). **[verified]** as a paraphrase. For `www` that reading is straightforward. For `www2` it is not a licence to proceed: there the 403 is on every path, so it is a block, not a missing file.

### Rate limits

No published rate limit was found. **[unsourced]** (earlier run). This run made five requests to `www2` and six to `www`, each once, with no retry of a file.

## Update cadence

The sources disagree, and none was read from the state this run. All **[unsourced]**.

| Source | Says |
|---|---|
| ReadMe (earlier run and mirror) | "data is refreshed weekly" |
| ABT "Daily License Status & Reporting Data" page, search index | "These extract files are updated every morning." |
| ABT download page, search tool's summary | Files marked "Updated Daily"; one file "updated every two hours between 8am and 6pm" (which file: could not determine) |
| Third-party listing | `daily.csv` holds actions dated the prior business day, roughly 270 to 320 rows a day |

Whether the page shows a date per file: could not determine. The construction page's "Date" column was blank on 2026-11-12.

## What is excluded

**[unsourced]**, search tool's summary of the download page:

- All-licensee file: null and void records are left out.
- Retail beverage, distributor and retail tobacco files: null and void, revoked and transferred records are left out.
- Revoked licenses are in their own file.

So "not found in the file" does not mean "never licensed", as with the construction file.

**[verified]** on the detail pages (03:57Z): a license can be `Null and Void` (expired 03/31/2020) or `Closed` (expired 09/30/2024) and still have a public detail page. Whether `Closed` records are in any file: could not determine.

Primary status codes, **[unsourced]** (search summary of the layout page): `10` application in process, `12` expired application, `20` current, `42` current suspended, `60` null and void ("can be reinstated"), `61` to `64` revocations.

## Layout: license files

**Not verified. No file was opened.** The column names below are the ones the search tool reported from the state's layout page. The search tool said the page shows them in two columns, so **their order in the file is not known**.

| State's column name, as reported | About | Notes |
|---|---|---|
| Board | The division | **[unsourced]** |
| Profession | `4005` alcoholic beverage manufacturers and distributors, `4006` retail alcoholic beverages, `4012` retail tobacco permits | **[unsourced]** |
| Series/Rank | The kind of license, for example `2APS`, `2COP`, `4COP` | **[unsourced]** for the file; **[verified]** as "Rank" on the detail pages |
| Class modifier | | **[unsourced]**, named only in the third-party listing for `daily.csv` |
| Business or DBA Name | The trade name of the premises ("doing business as") | **[unsourced]** for the file; **[verified]** as "DBA Name" on the detail pages |
| Owner/Primary Name | The licensee. A company, or a person when the license is held by an individual | **[unsourced]** for the file; **[verified]** as "Name (Primary Name)" on the detail pages |
| Mailing address fields | Could be a person's home address when the licensee is a person | **[unsourced]** |
| Location Street Address, and the rest of the location address | The licensed premises. A business place | **[unsourced]** for the file; **[verified]** as "License Location" on the detail pages |
| County | | **[unsourced]** for the license files; "county name" is in the third-party listing for `daily.csv`; **[verified]** on the detail pages |
| License Number | | **[unsourced]** for the file; **[verified]** on the detail pages as `BEV` plus 7 digits |
| License Primary Status Code | Numeric, see the codes above | **[unsourced]** |
| Expiration date, original licensure date | | Could not determine for the file; **[verified]** as "Expires" and "Licensure Date" on the detail pages |

Third-party description of `daily.csv` (17 columns; partial order as that listing gives it): profession, county name, license number, series, class modifier, DBA, owner, location address, activity date, activity code, activity description. **[unsourced]**

### Person or business

| Field | Person or business |
|---|---|
| Business or DBA Name | Business (the premises' trade name) |
| License number, profession, series, status, dates | The license. Neither |
| Location address, county | Business premises. Could be a home for a home-based permit holder: not measured |
| Owner/Primary Name | **Either.** The licensee is a company or an individual |
| Mailing address | Follows the licensee: a person's mailing address when the licensee is a person |

- On the three detail pages read, all three licensees were entities, two corporations and one joint venture (their names were removed before this report was committed). **[verified]**. Three records are not a sample.
- **The share of licenses held by an individual: not measured. No file could be opened.**
- Whether the file has a field that says "individual" or "organization": could not determine. If it has none, dropping person-held licenses would have to rest on the name's shape, which the construction report found unreliable (`docs/access/dbpr.md`, the `QB` caution).
- **No Sunbiz document number appears on a detail page** (three pages, **[verified]**). Whether the file carries one: could not determine. A link to a company would then be by licensee name and address.
- No personal credit data appears anywhere in this source. The personal data is the name and mailing address of an individual licensee, which the brief already says to drop.

## One license's own record

A stable public page for one license exists. **[verified]**, three pages, 2026-12-18T03:57:19Z to 03:57:20Z.

| | |
|---|---|
| Old form | `https://www.myfloridalicense.com/LicenseDetail.asp?SID=&id=<32 hex characters>` |
| New form | `https://www.myfloridalicense.com/portalsearches/VerifyLicensee/LicenseDetail?ID=<32 hex characters>` |
| Method | GET, a plain link. No login, no session, no CAPTCHA seen |
| The identifier | 32 hexadecimal characters. **It is not the license number** and nothing on the page shows how it is made |
| Robots | The `www` host has no robots file (404), so the page is not disallowed |
| Terms | None read that cover the page. The page's footer has no clause on linking or automated access |

- **A link a person taps is an ordinary link to a public page**, and nothing read forbids it.
- **The catch is getting the identifier.** Whether the CSV files carry it: could not determine, and the documented column names reported above do not include it, so probably not. **[assumed]** Without it, the only way to learn a license's identifier is to run the state's search for that license, which is an automated request against the search form, one per license. That is a separate source needing its own run. It was not tested here.
- Whether any URL opens a license by its number: could not determine. None was seen, and none was probed.
- Fallback that needs no request from Datum: link to the state's search page, <https://www.myfloridalicense.com/portalsearches/VerifyLicensee?Mode=0> (fetched 03:57:03Z, **[verified]**; offers "Search by Name", "Search by License Number", "Search by City or County", "Search by License Type"), and print the license number beside it.

In the three license numbers seen, the two digits after `BEV` vary with the county: `65` St. Johns, `16` Broward, `23` Dade. That they are a county code is **[assumed]**.

## API

No official API was found. **[unsourced]**: nothing on the pages read mentions one, and the `www2` pages that might were not readable. The search form's request shape was not investigated, because it is a second source.

## Example URLs

Three license pages were fetched at 2026-12-18T03:57:19Z to 03:57:20Z, two as `LicenseDetail.asp?SID=&id=<32 hex characters>` and one as `portalsearches/VerifyLicensee/LicenseDetail?ID=<32 hex characters>`. Each returned a record: a retail beverage license with a rank such as `2APS` or `4COP`, a license number of `BEV` and seven digits, a status (Current, Closed, or Null and Void) and an expiration date. **[verified]**

The three businesses, their license numbers and their page identifiers were removed from this report before it was committed. The repo is public, and naming a real business beside its license status here serves no purpose.

No example URL of a file can be given as working: the one file URL tried returned 403.

## Raw response excerpt

Removed before this report was committed. The excerpt was the fetch tool's text rendering of one real business's license page, with its name, addresses, license number and status. The fields that page shows are listed above. No raw excerpt of a CSV file can be shown: none was opened.

## Check from the Mac on Dec 18, 2026: the host challenges every program

Added by the run that asked for this report, after the investigation above. The investigation's fetch tool runs in a data centre, so its HTTP 403 did not say whether the host refuses every program or only that tool. Three requests from Andres's Mac with plain `curl` (its own name as the client, no browser name, no cookie) show that the refusal is not limited to that tool:

| Time (UTC) | Request | Answer |
|---|---|---|
| 2026-12-18T04:04:16Z | `GET https://www2.myfloridalicense.com/robots.txt` | HTTP 403, an HTML page titled "Just a moment..." that loads a script from `challenges.cloudflare.com` |
| 2026-12-18T04:04:34Z | `HEAD https://www2.myfloridalicense.com/sto/file_download/extracts//CONSTRUCTIONLICENSE_1.csv` | HTTP 403, with the headers `server: cloudflare` and `cf-mitigated: challenge` |
| a few seconds later | `HEAD https://www2.myfloridalicense.com/robots.txt` | HTTP 403, with the same two headers |

✅ Verified: on those three requests the host `www2.myfloridalicense.com` answered with a Cloudflare managed challenge, which is a bot check: a page that makes the visitor's browser run a script before the real page is sent. It answered that way for the robots file and for a file in the download folder `/sto/`, to a program that named itself honestly from a home connection, not only to a data-centre tool. 🔴 Assumed, not tested: that every program is treated the same way. Only `curl` was tried. On 2026-11-12 the same host answered `src/datum/dbpr.py` with the files (`docs/access/dbpr.md`).

What follows from it:

- **No program of Datum's should request these files today.** Passing a bot check with a program, by sending a browser's name, running the script or going through another network, is getting around an access control. Datum does not do that (CLAUDE.md rule 2), and no request was made beyond the three above.
- **Whether a person still gets the files was not tried.** A bot check is built to let a person's browser through, so the download page is probably still open to a person. 🔴 Assumed: nobody opened it in a browser, and whether the page and its ReadMe read as they did on 2026-11-12 was not checked.
- **The terms, the layout and who the licensee is stay unverified**, as the verdict above says. Nothing here could be built on.
- **The construction files Datum already shows are behind the same check.** The second request above is for the file that `src/datum/dbpr.py` downloaded on 2026-11-12. 🔴 Assumed, not tested: that `src/datum/dbpr.py` is refused as `curl` was. It was not run. It names itself honestly as a program, as `curl` does, so the same answer is expected. The copy in `data/raw/dbpr/` was fetched on 2026-11-12.

The decision this leaves is question Q138 in `docs/open_questions.md`.

## Open questions

1. **Can Datum still fetch the construction files?** A third party's monitor got 403 on `CONSTRUCTIONLICENSE_1.csv` on 2026-11-28. Datum has no scheduled run to look at: the files were fetched by hand on 2026-11-12. The check from the Mac above asked for that file once with plain `curl` and was challenged. If it is refused too, that is a finding for the existing construction pipeline, not only for this step.
2. **Is the 403 aimed at data-centre addresses, at certain User-Agents, or at every program?** Could not determine. One ordinary request from the Mac with Datum's existing, honest User-Agent would show which. **Answered on Dec 18, 2026 by the check from the Mac, in the section of that name above: plain `curl` from the Mac was challenged too. It was made with `curl`'s own name, not with Datum's. Do not make it again.** If that request is refused, stop: sending a browser's User-Agent or going through a proxy to get past it would be bypassing a block, and is a decision for Andres and counsel, not a code change.
3. **What do the ReadMe and the ABT download page say today?** Not read. The quotes above are from 2026-11-12 and from a 2017 mirror.
4. **The real layout:** column order, header row, row counts, sizes, and whether one row is one license. Needs one file opened once. `bd400revok.csv` is likely the smallest.
5. **Is there a field that tells a company from an individual licensee, and a Sunbiz document number?** Needs the layout page or a file.
6. **Which files are on the page today**, and is any per-district? Needs the download page.
7. **Can a detail page's 32-character identifier be had without a search request per license?** Not found. If not, the "Licensed as" link should go to the state's search page with the license number printed.
8. **The cadence conflict** (weekly in the ReadMe, every morning on the ABT page) needs the pages or two downloads a day apart.
9. A public records request under Chapter 119 to DBPR is the route that does not depend on the web host. Cost and turnaround: not investigated.

## Verdict

**Not usable as of 2026-12-18.** The files are almost certainly still published for free download under Chapter 119, and the written terms, as last read on 2026-11-12, are silent on automated download, redistribution and commercial use. But the host that serves the files, their terms and its own robots file refused all five of this run's requests with 403 Forbidden, a third party recorded the same refusal on 2026-11-28, and so nothing about these files was verified here: not their layout, not their size, not whether a record can be told to belong to a company or a person, and not today's terms. The brief's condition for building is "published for public download and the terms allow our use". This run can confirm neither from the state's own pages today, so the step should stop here. (That plain request from the Mac was then made, with `curl`, and it was challenged: see the check from the Mac above. No further request is made while question Q138 is open.) The verdict as first written went on: it becomes **usable with limits** if one plain request from Datum's own identified client is answered normally, the ReadMe and the ABT page are then read and still silent, and one file is opened to confirm the layout and the person-or-company question. The limits would be: silent terms (for Andres and counsel), null and void records left out, an individual licensee possible in the owner field, and no direct link to one license's page without a search request per license.
