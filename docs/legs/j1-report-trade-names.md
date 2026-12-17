# Leg J1: a report shows the names its company is registered to trade under

A fictitious name is a name a business trades under that is not its registered name: a trade name, or a DBA ("doing business as"). Since leg F1 Datum holds the state's register of them, and since leg F2 the search reads it to find a company. Until this leg a report never showed them, and it listed "Fictitious names" under "Not checked".

On Dec 17, 2026 Andres asked for a report to show, near the top, "Also registered to trade under:" with each name linked to its official registration; "No trade name registration lists this company as its owner." when there is none; no conclusion drawn from either; and "Fictitious names" taken off "Not checked". He set one condition first: a registration is linked to a company only by an identifier the register itself records for its owner, such as the owner's document number, and never by name similarity.

- **The condition holds, so the names are shown.** The register records each company owner's charter number, which for a Florida company is its document number (leg F1: 553,717 of 554,444 company owners give one). `company_trade_names` now says, per row, whether the registration names the company by that number. 6 of its 477,635 rows were linked by leg F1's name and zip code rule instead, and a report does not show them.
- **353,815 companies gain at least one trade name on their report, 477,127 names in all**, counted for a report built on Dec 17, 2026. 20 links were sampled by hand, and all 20 hold (section 2, check 4).
- 🔴 **The "none" sentence and the removal of "Fictitious names" from "Not checked" are not built: both are blocked by question Q89, which is the lawyer's.** To say that no registration lists a company, Datum must know every registration that names it, and the registrations a person co-owns may not reach any mart under Q89's working rule. About 42,600 companies are named only on registrations of that kind or on others leg F1 held back, so the sentence would be false for them. This leg's first version built a mart that counted those registrations per company; review round 1 found that it crossed Q89, and the mart was removed from the branch and dropped from Snowflake. Question Q128 records the block.
- **Before the app runs this code, script 28 and a load of the trade names must run.** Without them every report fails, because the report reads a column Postgres does not have yet.

## 1. What I built

### The picture

```
int_fictitious_name_links ──► company_trade_names   (registrations owned only by companies, CONFIRMED links)
                                 + linked_by_document_number   (new column)
                                        │
       snowflake/28_export_report_trade_names.sql ──► load_postgres.py --only-trade-names
                                        │
                                        ▼
       report_builder.py: the rows that are active, not expired on the report's day, and linked by number
                                        │
                                        ▼
       report, under the summary:  "Also registered to trade under:"  NAME  (registration number · fetched …)
       with no such row:           nothing about trade names; "Fictitious names" stays under "Not checked"
```

### The rule, exactly

- A report shows a trade name when its row of `company_trade_names` is `active`, its expiration date is on or after the day the report is built, and it is `linked_by_document_number`. The date test is the search's own (`src/datum/search.py`): the state's letter can still say active after the date passes. A row with no expiration date fails it too.
- A row is `linked_by_document_number` when an owner block of the registration carries the company's document number. Leg F1's link also needs the owner's name to agree with the company's name (question Q74), which is stricter than Andres's condition.
- `company_trade_names` holds only registrations whose owners are all companies (leg F1, question Q77). That limit is unchanged.
- The names are sorted by name. Each links to the state's search page (ruling R9), with "Florida Division of Corporations fictitious name registration" and its number beside it, and the fetch date of its file.

### Files

| File | What changed |
|---|---|
| `pipeline/models/marts/company_trade_names.sql` | The thirteenth column, `linked_by_document_number` |
| `pipeline/models/marts/_trade_names.yml` | A `not_null` test on it and a unit test |
| `pipeline/tests/assert_trade_names_hold_only_the_approved_columns.sql` | Thirteen approved columns |
| `snowflake/28_export_report_trade_names.sql` | New export script with thirteen columns. Script 27 is left as a record and must not be run again |
| `src/datum/load_postgres.py` | The thirteenth column; a twelve-column file is refused |
| `src/datum/report_builder.py`, `src/datum/models.py`, `src/datum/wording.py` | The row type, the backend read, the report field, the Markdown, the label |
| `src/datum/web/templates/report.html`, `src/datum/web/static/datum.css` | The section under the summary |
| `src/datum/web/site_text.py` | A comment that said a report never lists trade names |
| `tests/` | The tests in check 5 |

## 2. Checks

### Check 1: the build in Snowflake

`cd pipeline && dbt build --select company_trade_names`, after the review's fixes:

```
    Passed unit_test DEV_marts_dbt_test__audit.trade_name_places_keep_the_county_and_show_a_florida_city_and_five_digit_zip
    Passed unit_test DEV_marts_dbt_test__audit.trade_names_record_whether_the_register_names_the_company_by_its_number
    Passed unit_test DEV_marts_dbt_test__audit.trade_names_reach_the_mart_only_when_every_owner_is_a_company
 Succeeded model DEV_marts.company_trade_names (table)
    Passed test  not_null_company_trade_names_linked_by_document_number
    Passed test  assert_every_trade_name_traces_to_a_confirmed_link
    Passed test  assert_no_registration_with_changed_owners_past_staging
    Passed test  assert_trade_names_hold_only_the_approved_columns
    Passed test  assert_no_name_columns_past_staging
    Passed test  assert_no_person_only_registration_past_staging
    Passed test  assert_trade_names_never_hold_a_person
Finished 'build' successfully for target 'dev' [35.6s]
Summary: 23 total | 23 success
```

(The other 12 column tests, all passed, are left out.)

### Check 2: how many companies gain a trade name

Counted on the built table for a report built on Dec 17, 2026, and with the check at the end of script 28.

| Count | Number |
|---|---|
| Rows of `company_trade_names` | 477,635 |
| … linked by document number | 477,629 |
| … linked by name and zip code, never shown | 6 |
| Companies with at least one trade name a report shows | **353,815** |
| Trade names a report shows | 477,127 |
| Rows that say active, linked by number, whose expiration date had passed | 23 |
| Rows that say active, linked by number, with no expiration date | 1 |

### Check 3: the size of the blocked part

Before the block was found, a query on the tables of `main` counted 42,605 companies named by their document number on an active registration with nothing a report could show, and the first version's mart counted 42,608. Those counts read the registrations a person co-owns, and they are kept here only as aggregate numbers, as leg F1 kept its own. No table holds them now.

### Check 4: twenty links by hand

The sample is reproducible: the 20 rows of `company_trade_names` that are active, have an expiration date and are linked by number, in the order of `hash(registration_number, document_number, 'j1-sample-dec17')`. For each, the registration's own owner block was read from `stg_sunbiz__fic_owners` beside the company's record in `company_search`. It was drawn before the date test was added; every expiration date in it is Dec 31, 2026 or later, so all 20 are still shown.

| Check | Holds in |
|---|---|
| The owner block marked as a company carries the company's document number | 20 of 20 |
| The owner name on the registration agrees with the company's registered name, capitals, punctuation and legal endings aside | 20 of 20 |
| The registration is active and its expiration date is after Dec 17, 2026 | 20 of 20 |

16 of the 20 companies are active with the state and 4 are inactive. The report shows both facts and draws nothing from them. No registration number and no name of the sample is written here: a registration number leads to its owners on the state's search, `tests/test_sunbiz_fic.py` refuses any in the repo, and two of the 20 company names are built on a person's name. The sample was not checked against the state's website.

### Check 5: the offline tests, the lint and the browser

`pytest`: 977 passed. `ruff check .`: all checks passed.

| Test | Fails when |
|---|---|
| `test_a_report_lists_its_companys_trade_names_in_order_each_citing_its_registration` | the names lose their order, their registration or "about", move below the records in the Markdown, or reach another company's report |
| `test_a_trade_name_whose_expiration_date_has_passed_on_the_report_day_is_not_shown` | the date test is dropped, or compares with another day than the report's |
| `test_a_report_says_no_sentence_of_its_own_without_trade_names_and_keeps_the_fictitious_names_unchecked` | a sentence about trade names is said without names, or "Fictitious names" comes off "Not checked" |
| `test_the_postgres_backend_reads_only_the_trade_names_a_report_may_show_and_sends_its_values_as_values` | one of the three conditions is dropped, or a value is pasted into the SQL |
| `test_a_report_shows_its_companys_trade_names_under_the_summary_each_linked_to_the_states_search` | the section loses its class, its link or its number, moves below the records, or lets markup through |
| loader tests | a twelve-column file of script 27 is accepted, or the column may be empty |
| dbt unit test `trade_names_record_whether_the_register_names_the_company_by_its_number` | a name-and-zip link is called a number link, or a company in two blocks gets two rows |

A scratch script rendered a report with two trade names in Chrome: each name's link is 46 pixels tall at 390 and 1280 pixels wide, and 72 when a long name wraps on a phone.

A live check on Dec 17, 2026, on the preview (port 8010, which ran the branch stacked on this one), after script 28 and the load:

```
report /company/P94000000900   Also registered to trade under: SINSATIONS ↗
                               Florida Division of Corporations fictitious name registration G19000058120 · fetched 2026-12-03
search "sinsations jacksonville", in the order shown:
  1 CLUB SINSATIONS, INC.          (Inactive with the state)
  2 MHHS-SINSATIONS, LLC
  3 SOUL SNATCHIN SINSATIONS LLC   (Inactive with the state)
  4 E.M.R.O. CORPORATION, INC.     Likely, through SINSATIONS, registration G19000058120
  5 SINSATIONS INC                 (Inactive with the state)
```

## 3. Decisions I made and why

- **The blocked part is not built (Q128).** CLAUDE.md says that a rule that blocks the task is said and not routed around. Q89's working rule is flagged for the lawyer, and the sentence can't be made true without crossing it.
- **A new column, not a filter, for the 6 name-and-zip links.** Filtering them out of `company_trade_names` would also have changed the search, which was not asked for.
- **The date test uses the report's day.** The search compares with today's date in Postgres; a report compares with its own build date, which is today in the app and a fixed day in the tests.
- **Script 28 was not run during the leg.** It would replace the files on the stage that `main`'s loader reads in their twelve-column shape. Only its check query was run. It ran on Dec 17, 2026, after pull request 86 merged and this branch was rebased on it, at Andres's instruction, followed by `load_postgres.py --only-trade-names`: 477,635 rows in Snowflake and in Postgres, 6 of them linked by name and zip code. `main`'s code reads named columns of the table, so the thirteenth column changes nothing for the app that runs `main`.

## 4. What I couldn't verify

### Not verified

- An FCRA (Fair Credit Reporting Act) flag: two parts of Andres's request, the "none" sentence and taking "Fictitious names" off "Not checked", wait for the lawyer's answer to question Q89, and this leg does not decide it (Q128).
- A privacy finding: review round 1 found that the first version's mart `company_trade_names_not_shown` read registrations a person co-owns into a mart, against Q89's working rule. It was removed from the branch and dropped from Snowflake; the drop was run and its output read, and no test in the repo can show it.
- 🟡 The credits in section 5 are an estimate, not a measured figure.
- Script 28's unload and the load into Postgres ran on Dec 17, 2026, after the review rounds, so no reviewer of the leg saw their output. The report for E.M.R.O. CORPORATION, INC. (P94000000900), built from Postgres through `PostgresReportBackend`, lists SINSATIONS with fictitious name registration G19000058120, and the search for "sinsations" in "jacksonville" lists the company as Likely through that name; three tests pin both from the rows in `tests/fixtures/report_cases/`.
- `scripts/preview_pages.py` has no page state with trade names, so its measurements do not cover the section; only the scratch check above did.
- The 20 sampled links were checked against the register's files, not against the state's website.
- A registration renewed since the snapshot keeps its old expiration date (question Q78), so a renewed name can be left out after its old date passes.
- Not seen on an iPhone or in Safari.
- A forced push: `leg/j1-report-trade-names` was rebased on `main` after pull request 86 merged and pushed with `git push --force-with-lease` on Dec 17, 2026, replacing the head reviewed in round 1 (e297ee6).
- Q128 is blocked, not answered, and this pull request leaves two of Andres's requests undone because of it.
- Pull request 86 merged first, on Dec 17, 2026. The rebase met conflicts in `src/datum/models.py`, `src/datum/report_builder.py`, `src/datum/wording.py`, `tests/test_models.py` and `tests/test_web.py`, and kept both sides: the folded-line fields and "(coming soon)" of 86 beside the trade names of this leg. The commit that put `tests/test_models.py` back as on `main` became empty and was dropped. The full suite passed after the rebase.

### The review

Round 1: three `reviewer` subagents, one hunt each, and a security pass, on the first version.

| Hunt | Found | What was done |
|---|---|---|
| A wrong link or a sentence the data does not support | 4 Important: a name whose expiration date had passed was shown; and three ways the "none" sentence could still be false (ended registrations, links made without a number, blocks without a company mark) | The date test was added. The "none" sentence was taken out, which answers the other three |
| A person's data past staging | 1 Important: the count mart read the registrations a person co-owns into a mart, against Q89's working rule; 1 Nit: no test pinned that mart's columns | The mart was removed and dropped from Snowflake; Q128 records the block |
| A test that cannot fail | 1 Important: the mart's unit test could not fail without one join condition; 3 Nit: the register lookup untested, a line that could not fail, the section's class untested | The mart and the lookup are gone; the line now reads a backend that holds the names; the class is asserted |
| Security pass | 0 findings. A note that the Markdown report does not escape text is about code this leg did not change | Recorded under follow-ups |
| Verifier, after the fixes | Every round-1 fix confirmed in the code. 2 Important: the "Not verified" list left out the FCRA flag, the privacy finding and the 🟡 credit estimate; 1 Nit: a test comment still described the removed mart | All three fixed in sentences and a comment. No reviewer read that last commit, or the commit that adds this row |

Round 2, on Dec 17, 2026, read the rebase on pull request 86 and the new commits, together with the pull request stacked on this one: three `reviewer` subagents, one hunt each, and a security pass.

| Hunt | Found on this pull request | What was done |
|---|---|---|
| A wrong link or a sentence the data does not support | 0 findings: the five conflicts keep both sides | Nothing to fix |
| A person's data past staging | 0 findings | Nothing to fix |
| A test that cannot fail | 1 Important: the E.M.R.O. test's comment claimed the document-number rule, which only the query applies, and the query's test passed with "not linked_by_document_number" (pre-existing) | The query is pinned word for word, and the comment claims only what the test checks |
| Security pass | 0 findings | Nothing to fix |
| Verifier, after the fixes | Every round-2 fix confirmed. 2 Important: the "Not verified" list left out the forced push, and the description cited a live check this report did not hold; 1 Nit: terms without their meaning | All fixed, in this report and the description. No reviewer read those fixes |

## 5. Credits used

🟡 Not measured per query. About eight Snowflake queries of under a minute each, two dbt builds of 45.5 and 35.6 seconds and one drop, on the X-Small warehouse: about 0.15 credits, about $0.45 at $3 a credit. No monthly cost is added.

## 6. Open decisions for Andres

1. Q128, which waits on Q89: once the lawyer answers, should a count per company that names no person be built, so that a report can say "No trade name registration lists this company as its owner." where it is true and drop "Fictitious names" from "Not checked"? My recommendation is yes, if the lawyer allows it.

## Follow-ups

- `render_markdown` does not escape Markdown in a fact's text, for company names, flags and now trade names. Its output goes to the terminal and to `data/reports/`, never to a web page.
- Give `scripts/preview_pages.py` a report state with trade names, so its tap check measures them.
