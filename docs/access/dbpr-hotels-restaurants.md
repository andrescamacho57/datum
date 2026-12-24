# DBPR Division of Hotels and Restaurants: license extract files

**What it is:** the Division of Hotels and Restaurants of the Florida Department of Business and Professional Regulation (DBPR) licenses public food service establishments (restaurants, caterers, mobile food vendors) and public lodging establishments (hotels, motels, vacation rentals). It publishes free CSV files of licensed establishments and of inspection results on two download pages of the host `www2.myfloridalicense.com`.

**Jurisdiction:** Florida, statewide.

**Record types:** public food service licenses, public lodging licenses, inspection results.

**Investigated:** 2026-12-18, about 03:54–04:00 UTC (the evening of 2026-12-17 in Florida). The clock readings behind each time are in "How this run was timed" at the end.

**Verdict:** **not usable yet. Nothing was found that forbids the download, but this run could not open the download pages, the files, the layout page, the ReadMe or the robots file of `www2.myfloridalicense.com`: every request to that host came back HTTP 403.** The questions that gate the build (terms, file layout, who the licensee is) are therefore not answered for these files. Do not build on this report. When this verdict was written it asked for one more run from the Mac. The section \"Check from the Mac on Dec 18, 2026\" below is that run's first request, and it was refused: no program of Datum's requests that host while question Q138 is open.

## How to read the labels

- **Verified**: fetched in this run, with the URL and the UTC time.
- **Verified earlier**: fetched by the run that wrote `docs/access/dbpr.md` on 2026-11-12, not fetched again here.
- **Search index**: shown in a web search engine's result list or summary for a page of the state's site. The page itself was not fetched. Treat as a lead, not a fact.
- **Assumed**: not checked at all. Said so each time.

## Summary

The files exist and are offered for free download (search index, and verified earlier for DBPR's other files on the same host). This run could not confirm one thing about them directly, because the host that carries them refused every request from this run's fetch tool with HTTP 403, including the request for `robots.txt`. The run stopped there: it did not retry with another client, and an attempt to read an archived copy of the page was refused by the session's permission system and was not pursued another way.

What this run did verify is on the second host, `www.myfloridalicense.com`: a stable public page for one establishment's license exists there, that host has no robots file (HTTP 404), and the "Terms of Use" its search pages point to contain no clause on automated access.

## Where the files are

| Page | URL | This run |
|---|---|---|
| Food service download page, titled "RESTAURANTS/FOOD SERVICE PUBLIC RECORDS" | <https://www2.myfloridalicense.com/hotels-restaurants/public-records/> (short form `https://www2.myfloridalicense.com/?p=11628`) | HTTP 403 at about 2026-12-18T03:54Z. Title and URL are from the search index |
| Lodging download page, titled "LODGING – PUBLIC RECORDS" | <https://www2.myfloridalicense.com/hotels-restaurants/lodging-public-records/> (short form `?p=11609`) | Not requested, because the host was already refusing. Search index |
| "Public Records Layout Information" | `https://www2.myfloridalicense.com/?p=16125` | Not requested. Search index |
| ReadMe/Disclaimer | <https://www2.myfloridalicense.com/public-records-read-medisclaimer/> | HTTP 403 at about 2026-12-18T03:54Z. Verified earlier (2026-11-12T06:47Z) |
| "Public Records Disclaimer" | `https://www2.myfloridalicense.com/?p=15875` | Not requested. Search index. Probably the same ReadMe page (assumed) |
| ReadMe as a PDF | `https://www2.myfloridalicense.com/sto/documents/readme.pdf` | Not requested. Search index |
| Reports and statistics (older inspection data) | <https://www2.myfloridalicense.com/hotels-restaurants/reports-statistics/> | Not requested. Linked from the Terms of Use page on the `www` host (verified link, 2026-12-18T03:57Z) |
| All of DBPR's download pages | <https://www2.myfloridalicense.com/instant-public-records/> | Not requested. Linked from the `www` host's search page (verified link) |

So there are **two download pages, one for food service and one for lodging**, not one.

**Each file's exact URL, size, header row, delimiter and quoting: could not determine.** No file was requested, because the page that lists them could not be opened and this run did not request file addresses it could not read from the state's own page.

What the search index says about the files (a search engine's summary of the state's pages, not the state's words fetched by this run):

- The files are CSV.
- Lodging: inspection results, active lodging establishments "by licensing district", and new and change-of-owner lodging licenses issued.
- Food service: inspection results, active public food service establishments, and food service workers trained in Florida.
- The layout of each file is described on the download pages or on the layout page above.

**Statewide or per district:** search index only. The lodging licensee files are described as "by licensing district". The division has seven districts (assumed, from general knowledge). Whether the food service licensee files are also split by district, and whether any statewide file exists, could not be determined.

**File names (assumed, from memory of how these files were named in past years, and not confirmed by any page or search in this run):** licensee files named like `hrfood1.csv` to `hrfood7.csv` and `hrlodge1.csv` to `hrlodge7.csv` under `/sto/file_download/extracts/`, and inspection files named like `1fdinspi.csv` to `7fdinspi.csv`. A search for these exact names found nothing. Do not request these addresses blind. Read the real links from the download page.

## Terms, robots and rate limits

### The ReadMe/Disclaimer of the download files

**This run could not fetch it (HTTP 403).** The quotes below are the ones the earlier run recorded in `docs/access/dbpr.md` from <https://www2.myfloridalicense.com/public-records-read-medisclaimer/> at 2026-11-12T06:47Z. They are 35 days old, and **whether the Hotels and Restaurants download pages link to this same page is assumed, not verified.**

> "Under Chapter 119, Florida Statutes, the Department of Business and Professional Regulation (DBPR) is required to make available for inspection and copying any public record regardless of physical format, which is not otherwise exempted from public access by general law. To fulfill this obligation, the DBPR provides copies of electronic records to the public through free download."

> "Although data is refreshed weekly, system maintenance may delay the updating of files. To determine the timeliness of the data, please refer to the date posted. For up-to-the-minute license verification, please call our Customer Contact Center at 850.487.1395 or access the DBPR's license search feature at https://www.myfloridalicense.com/portalsearches/VerifyLicensee."

> "DBPR does not offer technical support during or after the download process."

— recorded in `docs/access/dbpr.md`, retrieved 2026-11-12T06:47Z, not refetched

As recorded on 2026-11-12, that page has **no clause on automated download, redistribution or commercial use, allowing or forbidding.** The terms were silent then. This run cannot say they are still silent, and cannot say whether the Hotels and Restaurants pages carry any extra wording of their own.

### The Terms of Use of the license and inspection search (verified)

The search pages and the license pages on `www.myfloridalicense.com` carry this line:

> "By using this search, you are agreeing to our Terms of Use"
> — <https://www.myfloridalicense.com/portalsearches/VerifyLicensee?Mode=0&BoardType=H>, retrieved 2026-12-18T03:57Z, and <https://www.myfloridalicense.com/inspectionDates.asp?id=<license ID>>, retrieved 2026-12-18T03:58:39Z

The page it links to, headed "TERMS OF USE":

> "Each inspection report is a "snapshot" of conditions present at the time of the inspection."

> "On any given day, an establishment may have fewer or more violations than noted in their most recent inspection."

> "Because conditions can change rapidly, establishments are not graded or rated."

> "Detailed information is only available on this site for inspections conducted after October 1, 2003."

> "Prior data is available at the DBPR download page."

> "Copyright ©2025 Department of Business and Professional Regulation - State of Florida."

— <https://www.myfloridalicense.com/portalsearches/InspTermsOfUse>, retrieved 2026-12-18T03:57Z

Checked on that page, by asking for each kind of wording in turn:

| Question | Answer |
|---|---|
| Any wording on automated access, robots, scripts, scraping, bulk or rate limits? | None. The only match was "download page", in the sentence quoted above |
| Any wording on commercial use, resale, redistribution or republishing? | None. Only the copyright line quoted above |
| Any "agree", "prohibited", "may not", "shall not" on the Terms page itself? | None |
| Any disclaimer of accuracy, warranty or liability? | None |
| Any statute cited? | "Section 455.275(1), Florida Statutes" and "Chapter 455, F.S.", about email addresses as public records. Chapter 119 is not mentioned |

**Limit on these quotes.** This run's fetch tool returns a page through a summarising model that will not quote more than about 125 characters at a time. Every quote above is a whole sentence as returned, but the page's full text (8 paragraphs) was **not** captured. A person should read the page once before anyone relies on "no clause".

**Reading.** The Terms of Use are an explanation of what an inspection report means. They do not address automated access, in either direction. They also cover the search and inspection pages, not the download files. So for the download files: **unaddressed as of 2026-11-12, unverified today.** For the license pages on the `www` host: **unaddressed.** Neither is "clearly permitted", so both stay flagged for the owner's and counsel's decision, the same as in `docs/access/dbpr.md`.

One caution for a report shown to a contractor: the state itself says inspections are a "snapshot" and that establishments "are not graded or rated". Datum's rule to surface what the record says and never a conclusion fits that.

### The public records statute

Chapter 119, Florida Statutes, is the statute the ReadMe cites (verified earlier). Fragments fetched from the Legislature's site, "The 2026 Florida Statutes":

> "all state, county, and municipal records are open for personal inspection and copying by any person"
> — section 119.01(1), <http://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0100-0199/0119/Sections/0119.01.html>, retrieved 2026-12-18T03:56Z

> "Every person who has custody of a public record shall permit the record to be inspected and copied" … "by any person desiring to do so" … "at any reasonable time, under reasonable conditions, and under supervision by the custodian of the public records."
> — section 119.07(1)(a), in three consecutive fragments (punctuation between fragments not captured), <http://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0100-0199/0119/Sections/0119.07.html>, retrieved 2026-12-18T03:59Z

The statute gives a right to inspect and copy. It says nothing about how a website may be accessed by a program, so it does not settle the automated-access question.

### robots.txt

| Host | What is on it | Result | Fetched (UTC) |
|---|---|---|---|
| `www2.myfloridalicense.com` | Download pages, the CSV files under `/sto/` | **HTTP 403, twice. The robots file could not be read** | about 2026-12-18T03:54Z and 03:56Z |
| `www.myfloridalicense.com` | License search and license pages | **HTTP 404, twice. There is no robots file on this host** | about 2026-12-18T03:54Z and 04:00Z |

- **`www2`:** verified earlier only. On 2026-11-12T06:47Z the file disallowed `/wp-admin/`, `/wp-includes/`, `/wp-content/`, `/xmlrpc.php` and `/author/*`, with no `Crawl-delay`, so the download folder `/sto/` was not disallowed then. **Not confirmed today.** The exact lines are not quoted here because the earlier report recorded the list of paths, not the raw lines.
- **`www`:** with no robots file, nothing on the host is disallowed by robots, which covers the license pages `inspectionDates.asp` and `inspectionDetail.asp` and the search pages under `/portalsearches/`. An absent file is not a permission. It means only that the host states no robots rule.

### Rate limits, CAPTCHA, login, blocked requests

| What | Where | Observed or claimed |
|---|---|---|
| **HTTP 403 on every request** (4 requests, 3 paths: the food service download page once, the ReadMe once, and `robots.txt` twice) | `www2.myfloridalicense.com` | Observed. The response body was not returned, so the reason is unknown |
| HTTP 500, twice, on one `LicenseDetail.asp?id=<identifier>` address of `www.myfloridalicense.com` (the identifier was removed before this report was committed), an address a search engine lists | `www.myfloridalicense.com` | Observed at about 03:58Z and 03:59Z. Cause unknown |
| CAPTCHA | `www` search page and license pages | None seen |
| Login | `www` search page and license pages | None needed. A "My account" link leads to a separate signed-in area that this run did not open |
| Published rate limit | Either host | None seen. The earlier report found none on `www2` |

**What the 403 means is not known.** Two readings, which this run cannot tell apart:

1. The host refuses this run's fetch tool only (its network address or its client name). The earlier run reached the same host from the Mac on 2026-11-12.
2. The host has started refusing automated clients in general since 2026-11-12.

The difference decides the build. If the project's own client, the one that names itself and gives a contact address, is also refused from the Mac, that is the state closing the door to programs, and the right response is to record it and stop, not to change the client's name to look like a browser.

**What this run did not do.** It did not retry `www2` with another client. It tried once to open an archived copy of the food service page at the Internet Archive. The session's permission system refused that request as a way around the block, the request was never sent, and no other copy or cache was tried.

## Update cadence

- **Download files:** "refreshed weekly" in the ReadMe (verified earlier, for DBPR's download files in general). The search index says the same of the Hotels and Restaurants files: current-data files are updated weekly "unless otherwise noted". The date posted beside each file could not be read.
- **License pages on the `www` host:** live. Both example pages showed inspections dated in 2026, the latest on 2026-12-01 (verified).

## What is excluded

**Could not determine for the files.** The construction file's download page states its exclusions in a sentence under "Licensee Files". The matching sentence for these files is on the pages this run could not open.

Two things point the same way, neither of them proof:

- The search index calls the lodging file "active lodging establishments" and the food file "active public food service establishments", and names the layout "Hotels and Restaurants Active Licensure Base".
- The live license page of one real establishment shows **Primary Status: Delinquent** (verified, first example below). If the file holds active licenses only, a business like that one is on the live page and missing from the file.

So, as with the construction file, "not found in the file" would not mean "never licensed". This must be confirmed from the page's own sentence.

## Layout: licensee files

**Could not determine. No file was opened, and the state's layout page was not fetched.** The column names, their order, the header row, the delimiter, the quoting and the row counts are all unknown to this run. No counts or proportions were measured.

### The fields that identify the licensee

| Field | In the files? | On the live license page? (verified, two pages, 2026-12-18T03:58:39Z) |
|---|---|---|
| Business name | Could not determine | Yes. One line, labelled "Name" on one page and "Licensee Name" on the other as the tool returned them. Both values are establishment names |
| "Doing business as" name | Could not determine | No separate field |
| Owner's name | Could not determine | Not shown |
| License number | Could not determine | Yes. Three letters and seven digits, for example `SEA0000000` |
| License type | Could not determine | Not as its own field |
| Rank | Could not determine | Yes: "Seating" |
| Status | Could not determine | Yes, two fields: Primary Status ("Current", "Delinquent") and Secondary Status ("Active") |
| Expiration date | Could not determine | Yes, `MM/DD/YYYY` |
| Location address | Could not determine | Yes: street, city, state, ZIP |
| Mailing address | Could not determine | Not shown |
| County | Could not determine | Not shown |
| DBPR's internal license ID (the number in the page's address) | Could not determine. The inspection files may carry it (assumed, from memory) | It is the `id` in the address, not printed on the page |

### Which fields are about a person and which about a business

**Could not determine from the files.** What can be said:

- **Verified, two pages only:** the live license page shows the establishment's name and the establishment's street address. Both are business facts. It shows no owner.
- **Assumed:** these licenses are issued for an establishment, but the license holder (the owner or operator) can be a company or an individual. Whether the files carry the holder's name in its own column, apart from the establishment's name, is exactly what the layout page would answer.
- **Assumed:** if there is a mailing address column, then for a license held by an individual it may be a home address. Vacation rental licenses in the lodging files are the likeliest place for individual holders and home addresses.

The rule "drop any record whose licensee is a person" cannot be designed until the columns are known. An establishment name alone does not say who holds the license: a restaurant with a trade name can be held by a company or by one person.

**Consumer data boundary:** nothing seen here concerns anyone's personal credit. The personal data risk is the one above: individual license holders and their mailing addresses.

## A stable public address for one license's own record

**Yes, verified.** Each establishment's license has a page on `www.myfloridalicense.com` that opens from a plain address in a browser. No session, no login, no CAPTCHA, no hidden form state.

| | Pattern |
|---|---|
| License page with its list of inspections | `https://www.myfloridalicense.com/inspectionDates.asp?id=<license ID>` |
| Same page, second spelling of the parameter | `https://www.myfloridalicense.com/inspectionDates.asp?licid=<license ID>` |
| One inspection visit | `https://www.myfloridalicense.com/inspectionDetail.asp?InspVisitID=<visit ID>&id=<license ID>` (seen as links on the page, not opened) |

Three limits:

1. **The number in the address is DBPR's internal license ID, not the printed license number.** The page at `id=<license ID>` is license `SEA0000000`. A link can only be built for a record whose internal ID we hold. Whether the license files carry that ID could not be determined. If they do not, there is no way to build this address from the license number, and the honest fallback is the search page below with the license number printed beside it.
2. **Robots:** the host has no robots file (HTTP 404), so the page is not disallowed. A link that a person taps makes no automated request from Datum in any case.
3. **Stability over years is assumed.** The same pattern appears on 14 addresses in one search engine result list and worked for both tried here. How long an ID lives, for example after a change of owner, was not tested. One indexed page showed "Ownership Changed" as a status (search index).

The search page a person can use instead:

- `https://www.myfloridalicense.com/portalsearches/VerifyLicensee?Mode=0&BoardType=H`, labelled "View Food & Lodging Inspections" (verified, 2026-12-18T03:57Z). It offers "Search by Name" and "Search by License Number".
- `https://www.myfloridalicense.com/wl11.asp?mode=0&SID=&brd=H`, the older search page (verified, 2026-12-18T03:56:34Z by the page's own clock). It also offers search by city or county and by license type.

A second kind of page, `LicenseDetail.asp`, is DBPR's general license page. The one address tried returned HTTP 500 twice, so its shape is not documented here.

## API

None found. No official API is mentioned on any page fetched. The search page on the `www` host showed no form markup and no script addresses in what the tool returned, so how its search sends a request was not determined, and no unofficial endpoint was looked for.

## Scrape-only access

Not investigated beyond the license page pattern above, and not recommended. The state publishes these records as download files. If the files can be fetched, there is no reason to read the search pages by program. Running a search was not tried: the search pages say that using the search is agreeing to the Terms of Use.

## Example URLs

Two license pages were fetched at 2026-12-18T03:58:39Z (the pages' own clock), one with `?id=<license ID>` and one with `?licid=<license ID>`. Both returned a record for a restaurant, with a license number of three letters and seven digits, the rank Seating, an expiration date, a primary and a secondary status and a location address. One showed the primary status Current and the other Delinquent. Both addresses came from a search engine's results, not from running the state's search.

The two businesses, their license numbers and their internal license IDs were removed from this report before it was committed. The repo is public, and naming a real business beside its license status here serves no purpose: the pattern above is what a builder needs.

No example can be given for a download file. None was reachable.

## Raw response excerpt

Removed before this report was committed. The excerpt was the fetch tool's markdown rendering of one real restaurant's license page, with its name, license number, address, status and two inspection results. It was not raw HTML: that run had no tool that returns bytes. The fields the page shows are listed under "A stable public address for one license". A real HTML excerpt, with the element names a parser would use, has to come from a run that can save bytes.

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

Everything the builder asked about the files is still open. In the order that unblocks the most:

1. **Does the host refuse the project's own client from the Mac?** One request for `https://www2.myfloridalicense.com/robots.txt` with the identified client answers it. If that is refused too, stop and record it. **Answered on Dec 18, 2026 by the check from the Mac, in the section of that name above: plain `curl` from the Mac was challenged too. Do not make this request again.**
2. **The robots file of `www2` today.** Quote its lines raw this time, with the fetch time.
3. **The two download pages and the layout page:** each file's exact address, the date posted, the sentence on which statuses are left out, and the state's column names in order.
4. **The ReadMe/Disclaimer today,** and whether the Hotels and Restaurants pages link to it or carry wording of their own. Is it still silent on automated download, redistribution and commercial use?
5. **The files themselves, each downloaded once:** size, header row, delimiter, quoting, line endings, encoding, row counts, the key, duplicates.
6. **Who the licensee is:** is there a column for the license holder apart from the establishment's name, and how many holders are individuals? This decides whether "businesses only" can be applied at all.
7. **Is DBPR's internal license ID in the license files?** Without it there is no direct link to one license's page.
8. **A person should read the Terms of Use page in full** (<https://www.myfloridalicense.com/portalsearches/InspTermsOfUse>), because this run could only quote it in short pieces.
9. **How a restaurant's license links to a Sunbiz company.** Unknown until the columns are known. Most likely by name and address, which is a match to be scored, not a join (assumed).
10. **Is silence in the terms enough for showing this data in a paid product?** The same question `docs/access/dbpr.md` leaves with Andres and counsel.

The alcoholic beverages and tobacco files are a different source, on a page of their own (`https://www2.myfloridalicense.com/?p=11489`, search index). They need their own run and are not covered here.

## How this run was timed

This run had no clock of its own. Times come from three readings:

| Reading | Value (UTC) | From |
|---|---|---|
| First | 2026-12-18T03:55:57 | <https://timeapi.io/api/Time/current/zone?timeZone=UTC> |
| On the license pages | 2026-12-18T03:58:39 | the pages' own line "10:58:39 PM 12/17/2026", Eastern time |
| Last | 2026-12-18T03:59:51 | the same time service |

The first four requests (the three `www2` paths and the `www` robots file) were sent before the first reading and are given as "about 03:54Z". Requests made between two readings are given to the minute.

## Verdict

**Not usable yet.** The reason is missing evidence and not a prohibition. The host that carries the Hotels and Restaurants files answered HTTP 403 to every request this run made, its robots file included, so this run verified none of the things the build depends on: the files' addresses and layout, the terms that cover them, the statuses they leave out, and above all whether a record's licensee is a company or a person. What was verified is encouraging but is not about the files: on 2026-11-12 the same host's ReadMe offered DBPR's files for "free download" under Chapter 119 with no clause on automated or commercial use and its robots file did not disallow the download folder; today the `www` host has no robots file, its Terms of Use hold no clause on automated access, and one license's own page opens from a plain, stable address keyed by DBPR's internal license ID. This verdict first asked for a rerun from the Mac. The check from the Mac above was the start of that rerun and was refused, so no rerun is made by a program while question Q138 is open. If that client is refused as well, the source is closed to programs and the step stops there. If it is served, the likely outcome is "usable with limits", the limits being silent terms, active licenses only, and license holders who are individuals.
