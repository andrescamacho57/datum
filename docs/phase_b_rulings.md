# Phase B rulings (decided Nov 18, 2026)

Andres delegated these calls on Nov 18: "make a recommendation for all of them using your best judgement and do it." They settle every open question in the three Phase A leg reports (`docs/legs/a1-federal-liens.md`, `a2-dbpr-licenses.md`, `a3-duval-recording-index.md`), and they refine decisions d19 and d21 in `docs/decisions.json`. Log them in the decision log at the next close-out.

Format: **decision · why · revisit**. Questions that stay open are in `docs/open_questions.md`.

The principle behind most of them: a wrong flag on a company is the expensive error, and a missing flag is the cheap one. When the data can't tell us, we don't show it.

## Evidence: which side of a Duval record is the debtor

Measured on Nov 18 from the 2,703 loaded files in `data/raw/duval/` (2025-01-01 to 2026-11-11). Counts are party rows. "Org-like" means the name contains a legal-entity or organisation word; it is a size estimate, not a classifier. Only institutions are named here.

| Type code | FRM side | TO side | Reading |
|---|---|---|---|
| `LN` lien | 82% org-like. Top: City of Jacksonville 27,573; IRS 3,558; Property Appraiser 973; Florida Department of Revenue 646 | 25% org-like: the businesses and people liened | FRM = lienholder, **TO = debtor** |
| `WRT` warrant | 100% Florida Department of Revenue | 73% org-like | A state tax warrant. **TO = taxpayer** |
| `JDG` judgment | 61% org-like. Top: State of Florida 4,596; debt buyers; City of Jacksonville 3,011 | 12% org-like; garnishees appear here | FRM = plaintiff or creditor, **TO = defendant** |
| `CCCJUDG` | 87% org-like: debt buyers and credit unions | 4% org-like | County civil judgments. Same sides as `JDG` |
| `JDGS` judgment/sentence | State of Florida on 41,693 of 41,745 rows | individuals | **Criminal. Excluded** |
| `RELEASE`, `SAT` | 83–87% org-like: the City, credit unions, IRS, mortgage registries | the party being released | FRM = the creditor letting go, TO = the debtor |
| `LP` lis pendens | lenders | defendants, including junior lienholders such as the City and the United States | TO side is noisy |
| `N/C` notice of commencement | owners and builders on both sides | | Not a risk record |

This is the opposite of the grantor/grantee guess most people start with, which is why it was measured and not assumed.

## Linking (every source)

| # | Decision | Why | Revisit |
|---|---|---|---|
| R1 | A link is **CONFIRMED** when the match key and the 5-digit ZIP code both agree. Without a ZIP code, it is CONFIRMED only when exactly one company **of any status** in Florida has that match key **and** the source name contains a legal-entity word (LLC, INC, CORP, CO, LTD, LP, LLP, PLLC, PA, PC and similar). Otherwise AMBIGUOUS or NO_MATCH. | Stripping "LLC" can make a person's name equal a company's. Counting only active companies hides a dissolved namesake and pins its old lien on the new one. | After the 20-link hand check |
| R2 | A record dated before the company's own filing date on Sunbiz is never CONFIRMED; it becomes AMBIGUOUS. | A company can't owe a lien from before it existed. This catches dissolved-then-reformed names. | When the corporate events file is loaded |
| R3 | Duval records have no address, so only the unique-name branch of R1 applies to them. | Nothing else to match on. | If the Clerk's layout turns out to carry an address |
| R4 | No person's name goes past staging. Link models carry the source record's identifier, the company's document number, the outcome and what it matched on. The source's raw name stays in staging. | Businesses only. A raw name without an entity word may be a person. | Never loosens without counsel |

## Federal tax liens

| # | Decision | Why | Revisit |
|---|---|---|---|
| R5 | Lien status comes from the filings file only. The status on debtor and secured-party rows is ignored. | All 20,486 filings say active, and 9 party rows disagree. One file has to be the authority. | If the state explains the party-row status |
| R6 | A lien is **open** if it is in the latest snapshot or a later daily filing, and no later `COR` (certificate of release) exists. A `COD` (certificate of discharge) does not close it; the flag shows "certificate of discharge recorded on <date>" as a fact. A lien closed because the latest snapshot leaves it out says so, with that snapshot's date, and a lien that a daily file brought on the snapshot's last covered day or later is not closed that way (question Q155, answered by Andres on Dec 24, 2026). | 🟡 A discharge normally frees one piece of property and leaves the lien on the rest. Showing the event states the record without drawing a conclusion. | Counsel confirms what `COD` means |
| R7 | The one active lien with a cancellation date, and the party rows with status `C`, produce no flag. | Unknown meaning. Don't show what we can't explain. | When the Division of Corporations answers |
| R8 | Load every daily lien file published since the 2026-10-03 snapshot before computing "open". | One day of dailies can't tell us what was released in the other weeks. | Becomes a scheduled pull after launch |
| R9 | Citation for a federal lien: the Sunbiz federal lien search page, the filing number, the source file name and the fetch time. | No per-record link has been found. The filing number lets anyone look it up. | When a per-record URL is found |

## DBPR (Department of Business and Professional Regulation)

| # | Decision | Why | Revisit |
|---|---|---|---|
| R10 | Keep building on the DBPR files. Their terms are silent on automated download and reuse. | The state offers them "to the public through free download" under Chapter 119. | Counsel, before launch |
| R11 | A license reaches a company through the license's business name (`dba_name`), using R1. The report shows the license type, number, status and expiry, and never the license holder's name. | In Florida a person holds the license that qualifies the business. The business fact is "a license qualifies this company, and it is active or not". | After the hand check |
| R12 | Discipline is built and tested (discipline → license → company, no names), and **not displayed**: the flags mart marks it `is_shown = false` through a dbt variable `show_dbpr_discipline`, default false. | Every one of the 6,457 discipline rows is about an individual. That is near the FCRA (Fair Credit Reporting Act) line, which needs a lawyer. This is not a scope cut: the work ships, and the switch flips after review. | Counsel, before launch |
| R13 | `QB` business records link by R1 like any other name. When no license links to a company, the report says "No contractor license found under this name in DBPR's file", with the caveat that the file leaves out delinquent and involuntarily inactive licenses. That line is information, not a flag. | `QB` rows carry no number and mostly no status, and several hundred look like a person's name. | When we learn what `QB` records are for |
| R14 | The discipline files name the license kind in words; the license file uses codes. The map between them is a dbt seed, drafted from the distinct values. Kinds that don't map are listed in the leg report. | A seed is reviewable and tested. | When a new fiscal-year file appears |

## Duval County

| # | Decision | Why | Revisit |
|---|---|---|---|
| R15 | Repair the 13 rejected files **in a copy** and load them. Join each continuation line to its record with a space, drop the blank line in the links file, and require the repaired count to equal the `EOF` trailer. The file as sent stays in `rejected/`. | The cause is understood (a line break inside a legal description), the Clerk's counts are right, and 18,386 documents plus every orphan row come back. | If the Clerk re-issues the files |
| R16 | Past staging, only an **allowlist** of type codes exists. Flags: `LN` and `WRT`; `JDG` and `CCCJUDG` when no FRM party is "FLORIDA STATE OF". To decide open or closed: every code in the release and satisfaction families. Everything else stays in staging, including `JDGS`, `JDGR`, `DVJ`, `DVJMV`, `FJPD`, `RPOFJ`, `JVRL`, `WRTNF`, `LP`, `N/C`, marriage, death and military records. | An allowlist can't leak a type nobody thought of. The State of Florida as plaintiff is the mark of a criminal or fines matter. | After launch: `LP`, `N/C` and `WRTNF` are in the open-questions log |
| R17 | The company must be on the **TO** side to be flagged. | Measured above. | If the Clerk's layout says otherwise |
| R18 | A lien or judgment is **closed** when any document in the release or satisfaction families links to it, by instrument number, or by book and page when the link has no instrument number. A partial release (`PTL REL`) does not close it and shows as an event. | Closing on any release-family document errs toward not showing a lien that may be gone. 10,674 links carry only book and page. | When `CAN` and `WDL` are understood |
| R19 | Individuals' party rows stay in raw and staging and go no further. This follows the build brief, not the older wording of d21. | The business-share count needed every party in staging; nothing downstream needs people. | Never loosens without counsel |
| R20 | Duval flags are built and **not displayed**: dbt variable `show_duval`, default false. | The Clerk has not answered on terms of use. | When the Clerk answers |
| R21 | Citation for a Duval record: the Clerk's Official Records search page, the instrument number, and book and page. | No per-record link exists. | When one is found |
| R22 | A recording date before 1900 becomes NULL past staging. | 1775-01-01 is a placeholder. | Never |

## Housekeeping (rule 3 and repeatability)

| # | Decision | Why | Revisit |
|---|---|---|---|
| R23 | Every downloader writes a fetch manifest: file name, source URL, fetch time in UTC, size and checksum. It loads into one small raw table. For files already on disk, the file's modification time is used and marked approximate. | CLAUDE.md rule 3: every fact carries a source URL and a UTC fetch time. `loaded_at` is when Snowflake got it, not when we fetched it. | Never |
| R24 | Add `requirements.txt` with exact versions, including `paramiko` below 4. | The virtual environment broke when the folder moved, and nothing recorded what was in it. | When a package is added |
| R25 | The DBPR validator rejects a license file whose first row looks like a header. | It would load as one bad data row. | Never |
| R26 | The hardcoded snapshot date in staging gets replaced before the January 2027 snapshot. Target: Dec 15, 2026. **Done on Dec 24, 2026:** Datum stores each list under a name that starts with the day the state wrote it (`20270103_FLRF.TXT`), and `pipeline/macros/state_files.sql` reads the date from that name. | Five staging models repeat it: `stg_sunbiz__cor`, `stg_sunbiz__flr_filings`, `stg_sunbiz__flr_debtors`, `stg_sunbiz__flr_events` and `stg_sunbiz__flr_secured`. A sixth model depends on it: `int_federal_liens_status` closes a lien that is missing from the latest snapshot by comparing these dates, so that rule cannot fire while every snapshot carries the same one (added Nov 19, review round 1 of pull request 6). Until the date was fixed, a test failed the build if a second lien snapshot was loaded. The tests on the table `stg_datum__state_lists` replace it, and they cover the trade name and company lists too (`pipeline/macros/state_lists.sql`). | When the state changes how it names or packs its lists |

## Review round 1 of pull request 6 (decided by Andres, Nov 19, 2026)

The Deep review of pull request 6 (the flags mart) found two calls no ruling covered. Andres decided both on Nov 19, 2026.

| # | Decision | Why | Revisit |
|---|---|---|---|
| R27 | A DBPR flag cites DBPR's official "verify a license" search page, `https://www.myfloridalicense.com/portalsearches/VerifyLicensee`, the address DBPR itself gives (quoted in `docs/access/dbpr.md`). The citation always carries the license number, on a discipline flag as well as a license flag, so a reader can look the record up. The sources allowed to cite a search page are listed in the seed `search_page_sources`, and a test fails when a shown flag's source is not in it. | DBPR offers no stable link to a single record, and this matches R9 and R21. | If DBPR publishes per-record links |
| R28 | Un-hiding a flag takes two reviewed edits: the project variable, and the test. `assert_hidden_flags_stay_hidden` compares `is_shown` to the literal `false` for Duval and for DBPR discipline, not to the project variable. | A test that reads the same switch as the model agrees with whatever the switch says. | When counsel or the Clerk clears a source |

## Review of pull request 5 (decided by Andres, Nov 19, 2026)

Pull request 5 (the link models) merged before the review process existed, so it was reviewed after the fact. That review found two gaps in the linking rule, and the comment on pull request 5 titled "Sizing the two Important findings (Nov 19)" counted how many links each gap touches. Andres approved both fixes on Nov 19, 2026. Leg C0 (`docs/legs/c0-link-rules.md`) applies them to all four link models.

| # | Decision | Why | Revisit |
|---|---|---|---|
| R29 | A source row whose ZIP code is present but is not 5 digits never gets R1's unique-name branch. Its link is **AMBIGUOUS**, with its own reason code, `zip_unreadable`. Only a row whose ZIP code is empty can be CONFIRMED on a unique name. | A malformed ZIP code is information we can't read, and CLAUDE.md rule 3 says never to fill a gap with an inference. Before this ruling the macro treated a malformed ZIP code as if the row had none. | Never |
| R30 | Namesakes are counted on a looser key than the match key. The looser key is the match key with a leading THE removed, AND and & treated as the same, and all trailing legal suffixes removed. The matching itself still uses the match key. The macro counts namesakes in the same two places it did before: anywhere in Florida for a unique-name link, and at the same ZIP code for a name-and-ZIP link. A link that a near-namesake blocks is **AMBIGUOUS**, with the reason code `several_similar_names` or `several_similar_names_same_zip`. | A record filed against one name can't be pinned on one of two companies whose names differ only by a suffix or a leading THE. | If the hand checks show the looser key blocking links that are clearly right |

## Store records (leg N2, proposed by Claude under the plan Andres approved on Dec 23, 2026)

R1 confirms a record at the ZIP code of the company's principal address. A chain's store is almost never there, so R1 would leave most stores without a company. These rulings are for the tax roll and the food store permits only, and every other source keeps R1. They become rulings when Andres merges the pull request that carries them.

| # | Decision | Why | Revisit |
|---|---|---|---|
| R31 | A tax account belongs to a company when the owner's **whole legal name** fits, with its legal ending, and **a second fact agrees**. The second fact is one of three: the company's principal ZIP code or city is also the account's (site or mail); no other company, active or not, ever had the name; or both the company and the mailing address are outside Florida. The exceptions: a name **without a legal ending** needs five letters, an active company, and the house number with the ZIP code or city of the same address. A name the state **cut short** needs 20 letters, and "both outside Florida" does not count for it. What a county typed **behind the name** is taken off only when no company has the name as written, and when words were taken off, not only a number, the address must agree. An active company comes before an inactive namesake. Two companies that fit equally are **AMBIGUOUS**, and so are the one with the name as written, elsewhere, and a longer one at the address that the name may be cut from. A name that ends in two spaced letters, as in DOE L C, needs an agreeing address, because the letters can be initials. R2 applies on top. | ACME LLC and ACME INC are two companies. R1 can ignore the ending because the ZIP code settles it, and here the ZIP code can't. A house number alone proves nothing, because many towns have a 10 MAIN ST. | If the hand check finds wrong companies, or shows the second fact blocking links that are clearly right |
| R32 | A food store permit belongs to the company that its evidence names. Two kinds of evidence are the permit's own: the sign is a company's legal name (R31), or a tax account carries the store's name and has a company by R31. That account must be in the same county, at the same house number and street, and in the same town: one ZIP code or town name has to agree, unless neither can be compared. When the permit's own evidence names several companies, one stands out if the sign is its legal name **and** a tax account there is its own. When R31 finds companies of the sign's whole legal name and can't choose, or finds several of its name in town, no other company can be the answer. A sign with a store number is left to the other evidence, because a chain's other permits know its company better. The third is the holder's **other** permits, when at least two of them, or one with the same sign, have a company and 80 of 100 agree. They can only choose among the companies that the permit's own evidence names, and they name one themselves when it names none. Anything else that disagrees is **AMBIGUOUS**. Ice kiosks and vending machines are left out. | The permit list names no company, only the sign, the address and a number that the permits of one holder share. | As R31 |
| R33 | A store or other site is shown only under a name that **something proves is a business's**. With a confirmed company, the site shows the sign's name when that passes, or else the company's own name from Sunbiz, and never the owner's line of the roll. A **clear legal word** (LLC, INC and the like) vouches for the name in front of it, and what stands behind it is cut off, because it can be a person. Only a store number, or OF with one or two words, stays. A line with DBA, C/O, TRUSTEE or a similar word is never shown, and neither is one where a possible person stands before a second party, as in JANE DOE & ACME LLC, or where a clear legal word stands in the middle and the rule can't tell the business's part, as in ACME LLC JANE DOE PA. No store word, store number or trade name outweighs that. Without a legal word, a permit's sign needs a store word (seed `store_words`) or to be a single word. A number, three permits with the same sign, an active trade name, CO or PA at the end, or a store word that is also a surname count too, but only when the name **can't be a person's**: one with a common given name (seed `given_names`) and no possessive S. One word beside initials, as in J QUILLBY, can be a person's too, unless an active trade name or three permits carry it. An owner on the roll needs a store number, an active trade name or a permit's sign that passed, and the same check. Every other name stays in staging. A contact typed into the address (in brackets, or behind ATTN, C/O or %) is cut off. Rented homes (industry 53111), households (814) and sites in an apartment or a trailer stay out as well. | R4 and R19 stop a person's name at staging, and the roll lists thousands of people. A list of what is allowed can't leak a kind of name nobody thought of (R16). A business's own name can still hold its owner's, as in JOHN DOE PLUMBING LLC, and that is the business's registered name. | If a check of the shown names finds a person |
| R34 | A food store permit cites the state's page of that one permit, and a Duval tax account cites Jacksonville's page of that one account. An account of the other 66 counties cites the state's page about the roll, with the county, the account number and the year. A page says "on record", and never that a store is open. | CLAUDE.md rule 3 wants the address of the record itself, and those are the only two found (`docs/access/`). The rest matches R9 and R21. | When a county's page per account is found |
| R35 | A site without a ZIP code gets the ZIP code of **another official record of the same address**: its own mailing address, its company's principal address, or the other records there when all of them agree, in that order. The same address means the same house number, street name, direction and type in the same county, and not another town where both name one. A mailing or principal address whose town can't be compared counts only when its ZIP code is on another record of that county. A map position comes from a permit the same way. The columns `zip_from` and `position_from` say where each was read. | Some counties leave most ZIP codes out (71 of 100 in St. Johns), and a store without one can't be found near a typed ZIP code. This reads another record, and guesses nothing. | If a check finds a wrong ZIP code |
