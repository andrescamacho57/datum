# Leg K1: a card and a report say which DBPR contractor license names a company

DBPR is the Florida Department of Business and Professional Regulation, which licenses contractors. Since Phase B Datum holds DBPR's construction licensee file and links each license to the company it names. Until this leg the only license a page ever showed was an inactive one, as a flag.

On Dec 17, 2026 Andres asked for one line on each shortlist card and report whose company links to a DBPR license already in the data, in plain words, for example "Licensed as: certified roofing contractor (DBPR license CCC1234567, current)", with a link to the official record; nothing when there is no license; and never an industry inferred from a name.

- **The line is built.** A card shows one license and "and N more"; a report lists every one, under its flags, with a caveat once; the terminal prints the card's line. 48,337 licenses that are current and active in the file of Nov 12, 2026 name 41,317 companies.
- **Three things differ from the example, and each is Andres's to change (questions Q141 and Q142).** The status says DBPR's two words, "current, active", and adds the expiration date. A license whose expiration date has passed on the day a page is built is not shown. The link is DBPR's license search page, because DBPR publishes no address for one license (ruling R27).
- **"Licensed as" says more than the file does.** In DBPR's file a person holds a contractor license and it names the business (ruling R11). The label is kept as Andres wrote it, and a card adds one sentence: "Each license here names this company and is held by a person." The label that fits the file word for word is "Named on a DBPR license" (Q142).
- **A license on probation or suspended is never shown**, with or without its status (ruling R12): 110 companies that have only such a license get no line (Q141).
- **Before the app runs this code, script 29 and a load of the licenses must run.** Without the table the app works and shows no line.
- **The lines run out unless a newer file is loaded.** The file dates 2,095 licenses 2027-08-31 and 46,238 licenses 2028-08-31.

## 1. What I built

### The picture

```
DBPR construction file (Nov 12, 2026)
        │  staging: stg_dbpr__licenses (names stay here)
        ▼
int_dbpr_license_links  ── CONFIRMED / AMBIGUOUS / NO_MATCH per license
        │  layer 1: keep CONFIRMED + current (C) + active (A)
        ▼
company_licenses (mart, 12 columns, no name)      48,337 rows
        │  layer 1: snowflake/29_export_licenses.sql
        ▼
data/export/company_licenses/*.csv.gz
        │  layer 2: python -m datum.load_postgres --only-licenses
        ▼
Postgres table company_licenses
        │  layer 3: PostgresReportBackend.licenses(document_number, on)
        ▼
card: "Licensed as: … and 2 more licenses"    report: every license + caveat    terminal: the card's line
```

### The rule, exactly

1. A row of the mart needs a CONFIRMED link between a license and a company, a record that is a contractor license (not a QB business record, a financial officer's or an education record), and the statuses current (C) and active (A) in DBPR's file.
2. The status words are written only for such a record. A record that got past the filter by a fault would carry no status: the build fails on it, Postgres refuses it and a page does not print it.
3. A page built on a day shows a license only when its expiration date is that day or later. A license with no date is not shown.
4. The kind is DBPR's own name for the license type from the seed `dbpr_license_type_map`, in lower case. A type code the seed has no words for is said as the code ("DBPR license type RA"). Nothing is read from the company's name.
5. A card that can be picked shows the first license by its number and "and N more license(s)". The companies named under a shortlist get no line and no read.
6. A report lists every license under its flags and above its records, with one caveat under the list.
7. A company with no license to show gets no line and no sentence about licenses, on every page.
8. When the license table is missing, the app shows no line. When a read of it fails during a search, the cards are shown without the line.

### Files

| Layer | Pull request branch | Files |
|---|---|---|
| 1. The mart | `leg/k1-licensed-as-1-mart` | `pipeline/models/marts/company_licenses.sql`, `_licenses.yml`, `_exposures.yml`, seven tests under `pipeline/tests/`, one line in `assert_no_name_columns_past_staging.sql`, `snowflake/29_export_licenses.sql`, question Q141 |
| 2. The load | `leg/k1-licensed-as-2-load` | `src/datum/load_postgres.py`, `tests/test_load_postgres.py` |
| 3. The app | `leg/k1-licensed-as-3-app` | `src/datum/wording.py`, `models.py`, `report_builder.py`, `report.py`, `web/app.py`, two templates, `datum.css`, five test files, question Q142 |
| 4. This report | `leg/k1-licensed-as-4-report` | this file, four rows of `docs/review_log.csv`, the Next list |

## 2. Checks

### Check 1: the build in Snowflake

`dbt build --select company_licenses`, from `pipeline/`, on Dec 18, 2026, on the last commit of layer 1:

```
Finished 'build' successfully for target 'dev' [15.4s]
Processed: 1 model | 21 tests | 1 unit test
Summary: 23 total | 23 success
```

The 21 tests are 13 column tests, the 7 single-file tests of this leg and the scan for name columns past staging.

### Check 2: what the mart holds

```
| LICENSES | COMPANIES | STATUSES | STATUS          | FILES |
| 48337    | 41317     | 1        | current, active | 1     |
```

Of the 48,499 contractor licenses on a CONFIRMED link, 48,337 are current and active, 24 current and inactive, 84 on probation, 52 suspended and 2 have no second status (question Q141). 358 rows carry one of seven license codes the seed has no words for.

### Check 3: the unit test notices a doubled row

In a scratch copy of `pipeline/`, with `distinct` taken out of the mart, only the unit test was run: it failed ("5 row(s) differ"). The copy was never built.

### Check 4: the export and the load

Script 29 ran after the last change to the mart's logic. It unloaded 48,337 rows and wrote the counts file with six rows. Then, from the layer 3 branch:

```
python -m datum.load_postgres --only-licenses        (with PYTHONPATH=src)
table company_licenses                                 12 MB
index company_licenses_pkey                          2608 kB
database total: 6545 MB
```

and from Postgres: 48,337 rows, 41,317 companies, one status, no row without a status. A full load was not run: the disk holds one copy of the 6.5 GB database and not two.

### Check 5: what the date rule hides

```
expiration date    licenses
2028-08-31         46,238
2027-08-31          2,095
2026-08-31              4
```

Four licenses are past their date on Dec 18, 2026, so 41,313 companies show a line and four do not. No license lacks a date.

### Check 6: real reports from Postgres

Rendered through `create_app` and `PostgresReportBackend` from `datum_dev`, on the layer 3 branch:

| Company picked | What the report shows |
|---|---|
| One named by three licenses | Three lines under "Contractor licenses", each with DBPR's search page and "fetched about 2026-11-12", and the caveat once |
| One whose only license is dated 2026-08-31 | No heading, no line, no sentence about licenses |
| One with a flag and a license | The headings in order: Flags, Contractor licenses, The records behind this summary |
| E.M.R.O. CORPORATION, INC. (P94000000900), the repo's test case | No heading and no line: no license names it |

### Check 7: the offline tests and the lint

`pytest`: 1,077 passed on the layer 3 branch (1,053 on layer 2, which has no app code). `ruff check .`: all checks passed.

### Check 8: planted faults

Every fault was planted in a scratch copy, on a baseline that passed first and passed again at the end.

| Who | Layer | Planted | Caught | What happened to the rest |
|---|---|---|---|---|
| Reviewer, round 1 | 2 | 43 | 38 | Four tests added; they catch the other five |
| Reviewer, round 2 | 2 | 8 | 8 | |
| Reviewer, round 1 | 3 | 81 | 64 | Tests added for the terminal, the order of the list, the fetch time's zone, the card's markup and the stylesheet; a few were equivalent and are listed in the review |
| Author, after round 1 | 3 | 15 | 15 | |
| Reviewer, round 2 | 3 | 19 | 6 | Seven became findings and got tests; six were judged too weak to need one |
| Author, after round 2 | 3 | 13 | 13 | |
| Reviewer, round 3 | 3 | 25 | 19 | Four became two findings and got three assertions; two were not real faults |
| Reviewer, fix-only check | 3 | 3 | 3 | |
| Author, after round 3 | 3 | 3 | 3 | |

## 3. Decisions I made and why

- **The status words come from the record and not from a constant.** The first version wrote 'current, active' on every row. A reviewer of the loader pointed out that the locks after the mart then could not trip: a record let through by a broken filter would carry the same words. Now such a record has no status, and the build, the load and the page each refuse it.
- **A license past its date is hidden.** The file is a snapshot. "Current, active" is what it said on Nov 12, 2026, and a page built after the license's own date would go on saying it. The cost: a license renewed since the file loses its line until a newer file is loaded. A trade name already works this way.
- **The licenses stand under their own heading, after the flags.** Under the summary, "No flags found" followed by a license read as reassurance to one reviewer. Under the flags with no heading, a current license read as part of the last flag to another. A heading of their own answers both where there is a flag. Where there is none, the licenses still follow the summary (Q142).
- **A failed license read does not fail a search.** A missing line is never a finding, so the cards are shown without it and the kind of error is logged. The terminal has no such guard.
- **One sentence on the card.** The label says more than the file, so the card says the rest: each license there names the company and is held by a person.
- **No industry is inferred.** The kind is DBPR's own name for the license type or, without one, the type code.

## 4. What I couldn't verify

### Not verified

- A privacy point, not a finding: a contractor license is held by a person. No name of a holder or of a business on a license passes staging, the mart's columns are fixed by a test, and the page says a person holds the license without naming anyone. The license number is shown, as rulings R11 and R27 allow and as the inactive-license flag already does.
- No reviewer read the last fix of layer 3: one sentence of its description, reworded after the fix-only check's Nit ("Nothing is read from a company's name" became "The kind is never guessed from a company's name").
- No reviewer read the last two commits of the closing pull request: the fixes for its one review pass, with the fix-only results written into the review log's rows, and the commit that puts the pull request numbers into those rows.
- No reviewer saw the output of the last build, the last export or the load: they ran after the review rounds, and their output is in section 2.
- That the locks after the mart hold was not shown by a run. No faulted model was ever built (a build would write the fault into the shared mart), so "a row with no status is refused" rests on reading the SQL, the table definition and the loader's tests.
- A full load into Postgres with six tables was not run, for want of disk. Only `--only-licenses` ran against a real database.
- The pages were not seen in a browser, on an iPhone or in Safari. `scripts/preview_pages.py` has no state with a license, so the 44-pixel height of the new link is held by a stylesheet test and was not measured.
- DBPR's search page was not opened to check that a license number finds its record: the terms of that page are not a question this leg decides, and ruling R27 already names it as the citation.
- The seven license codes without words were not looked up: DBPR's page of codes is on a host that refused programs on Dec 18, 2026 (question Q138 of pull request 97).
- A license renewed, suspended or ended since Nov 12, 2026 is not known to Datum. The caveat says so on a report; a card does not.
- 🟡 The credits in section 5 are an estimate.
- Layer 3 conflicts with two open pull requests, checked with `git merge-tree` on Dec 18, 2026: with pull request 98 in `src/datum/models.py` and `_candidate.html`, and with pull request 100 in `tests/test_report_builder.py` and `tests/test_web.py`. Whichever merges second needs a rebase that keeps both sides.
- The test file `assert_company_licenses_read_each_license_from_one_file.sql` now checks that a license number stands once in staging, which is stricter than its name. It was not renamed.

### The review

Layer 1, the mart (High, three rounds and the fix-only check): 1 Important, 11 Nit, 1 Pre-existing.

| Round | Found | What was done |
|---|---|---|
| 1, three hunts | 1 Important: every test passed on an empty or shrunken mart. 5 Nit: the mart reads every DBPR file in staging, so a second snapshot could make it disagree with the flag; a current license can carry a past date; the name scan was not tied to the mart; some column tests could not fail; nothing pinned the DISTINCT. 1 Pre-existing, uncertain: after a re-fetch under the same name, the manifest's fetch time could be later than the fetch that produced the rows | Three tests added (no license missing, not empty, one file per license), a unit-test row, the tie to the name scan. The status words now come from the record. The past date is answered in layer 3. The Pre-existing is a follow-up |
| 2, three hunts and the description | 5 Nit: the description said main's loader refuses a six-row counts file; two headers and a comment said more than is so; the one-file test missed a snapshot under the same file name; the new unit-test row might not be able to fail | Sentences corrected; the test counts rows; the unit test was run without DISTINCT and failed (check 3) |
| 3, the fixes and the description | 1 Nit: the test's name and one sentence of the description still said "one file" | The description says "once in staging". The file was not renamed |
| Fix-only check: three changed sentences of the description | 0 findings | |

Layer 2, the load (Medium, three rounds and the fix-only check): 1 Important, 6 Nit, 1 Pre-existing.

| Round | Found | What was done |
|---|---|---|
| 1, one reviewer and a security pass | 1 Important, marked uncertain: the table's CHECK was called a second lock against a license on probation, and could not be one while the mart wrote a constant. 2 Nit: five planted faults no test caught; the module's list of steps left the license check out. 1 Pre-existing: the same test gaps in the older load paths | The mart writes no status for such a record, so NOT NULL is the lock, and the comment says so. Four tests and the docstring. The Pre-existing is a follow-up |
| 2, the fixes, the description and security | 3 Nit, all in the description: the CHECK cannot refuse a record given the right words; the old loader ignored a sixth table and did not refuse it; the quoted command | Sentences corrected. One stale comment fixed |
| 3, the fix and the description | 1 Nit: "loads in one transaction" where only the swap is one | Sentence corrected |
| Fix-only check: two changed sentences of the description | 0 findings | |

Layer 3, the app (High, three rounds and the fix-only check): 11 Important, 19 Nit, 0 Pre-existing.

| Round | Found | What was done |
|---|---|---|
| 1, three hunts and a security pass | 6 Important: a page said "current, active" after the license's own date; "Licensed as" says the company holds the license and the card had no caveat; the terminal never checked a company under the list, rendered only two licenses, and nothing pinned where the report's block stood or the day the terminal used. 8 Nit: a failed license read failed the whole search; the caveat did not describe its list; a license right under "No flags found"; the sort key, the fetch time's zone, the card's markup and the stylesheet untested; assertions that add nothing | The date rule; the card's sentence (the label itself is Q142); the block moved under the flags; a guard around the read; a new caveat; the reviewers' tests adopted. The assertions that add nothing were left |
| 2, three hunts, the description and security | 5 Important: under the flags with no heading, a current license read as part of the last flag; a traceback could carry the error's words into the log unseen by the test; a read moved after the database closed, the flags section left open, and the card's sentence on a company with no license each passed every test. 7 Nit: the card's sentence claimed every contractor license names a business; the caveat's plural and its tense on a saved report; three inexact sentences in Q142 and the description; the day handed to each read; a search failure taken for a license failure; the caveat's count on the page | The heading "Contractor licenses"; both notes reworded; Q142 corrected; a test for each fault, each then shown to catch it |
| 3, three hunts, the description and security | 3 Nit: the description gave the leg report's path with no link; nothing kept the heading off a report with no license, or on a saved report with no flag | The link; three assertions |
| Fix-only check: the commit of three assertions and six changed sentences of the description | 1 Nit: "Nothing is read from a company's name" says more than is so, because a license reaches a company through the business name on it. The reviewer ran each assertion against its fault: each failed, and each fault passed the tests as they were before | The sentence now says the kind is never guessed from a name. No reviewer read that last fix |

Layer 4, this report (Low, one pass): 3 Important, 1 Nit.

| Pass | Found | What was done |
|---|---|---|
| One reviewer on the report, the rows, the Next list and the description | 3 Important: the report quoted the card sentence that round two had replaced; neither the report nor the rows recorded a fix-only check; the description and this list did not say that no reviewer reads the closing pull request's last commits. 1 Nit: the closing row's notes were not quoted, so the row read as 27 fields, and its removed lines said 0 | The sentence; the fix-only check run on layers 1 to 3 and written into the tables and rows; the two sentences; the row. No reviewer read these fixes |

## 5. Credits used

🟡 Not measured per query. About six dbt builds of 12 to 16 seconds, three short test runs, two unloads and about ten counts, all on the X-Small warehouse at 1 credit an hour while it runs: about 0.25 credits, about $0.75 at $3 a credit. No monthly cost is added. No Claude API call was made by the code of this leg.

## 6. Open decisions for Andres

1. Q142: keep the label "Licensed as" with the sentence on the card, or say "Named on a DBPR license"? I recommend the label as you wrote it, with the sentence.
2. Q142: hide a license once its expiration date has passed? I recommend yes, and a newer file before Aug 31, 2027.
3. Q141: leave a license on probation or suspended out whole? I recommend yes.
4. Q142: on a report with no flag, leave the licenses after the summary, or move them among the records? I recommend leaving them.
5. Q141: have a person copy the seven missing license type names from DBPR's page into the seed? I recommend yes.

## Follow-ups

- Before weekly DBPR loads start, make the mart and the inactive-license flag take each license from its newest file. The one-file test stops the build until then.
- Load a newer construction file before Aug 31, 2027, or 2,095 lines go the next day.
- The manifest's fetch time after a re-fetch under the same file name (layer 1, Pre-existing).
- The older load paths have the same test gaps the licenses' path had (layer 2, Pre-existing).
- Give `scripts/preview_pages.py` a state with a license, so its tap check measures the link.
- Rename `assert_company_licenses_read_each_license_from_one_file.sql` to say "once in staging".
- A guard in the terminal like the web app's, if the terminal is kept.
