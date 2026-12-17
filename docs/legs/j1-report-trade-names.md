# Leg J1: a report shows the names its company is registered to trade under

A fictitious name is a name a business trades under that is not its registered name: a trade name, or a DBA ("doing business as"). Since leg F1 Datum holds the state's register of them, and since leg F2 the search reads it to find a company. Until this leg a report never showed them, and it listed "Fictitious names" under "Not checked".

On Dec 17, 2026 Andres asked for a report to show, near the top, "Also registered to trade under:" with each name linked to its official registration, and "No trade name registration lists this company as its owner." when there is none, with no conclusion drawn from either. He set one condition first: a registration is linked to a company only by an identifier the register itself records for its owner, such as the owner's document number, and never by name similarity.

- **The condition holds, so the link is built.** The register records each company owner's charter number, which for a Florida company is its document number (leg F1: 553,717 of 554,444 company owners give one). `company_trade_names` now says, per row, whether the registration names the company by that number. 6 of its 477,635 rows, on 3 companies, were linked by leg F1's name and zip code rule instead, and a report does not show them.
- **353,833 companies gain at least one trade name on their report, 477,150 names in all.** 20 links were sampled by hand, and all 20 hold (section 2, check 4).
- 🟡 **The sentence Andres gave for "none" would be false for 42,608 companies, so it is not said for them.** The register names them, by their number, on a registration that `company_trade_names` does not hold: one a person co-owns, one whose owners changed, one whose link is AMBIGUOUS, one with more owners than its line shows. For those, a report says neither line about trade names and keeps "Fictitious names" under "Not checked". This is question Q128's working rule, and it uses only words Andres approved.
- **Before the app runs this code, script 28 and a load of the trade names must run.** Without them every report fails, because the report reads a column and a table that Postgres does not have yet.

## 1. What I built

### The picture

```
stg_sunbiz__fic_owners ── company owners only: the charter number, never a name
        │
        ├──► int_fictitious_name_links ──► company_trade_names
        │                                    + linked_by_document_number   (new column)
        │                                         │
        └──► company_trade_names_not_shown ◄──────┘   (new mart: per company, a count, no registration number)
                         │
          snowflake/28_export_report_trade_names.sql ──► load_postgres.py --only-trade-names
                         │
                         ▼
      report_builder.py: which line to say
        names shown, none hidden      → "Also registered to trade under:" …   and "Fictitious names" comes off Not checked
        names shown, some hidden      → "Also registered to trade under:" …   and "Fictitious names" stays
        no names, some hidden         → no line about trade names             and "Fictitious names" stays
        no names, none hidden         → "No trade name registration lists this company as its owner."  (cites the register)
```

### The rule, exactly

- A report shows a trade name when its row of `company_trade_names` is `active`, has an expiration date and is `linked_by_document_number`. The second condition is the search's own: a name with no expiration date can't be shown to be in force.
- A row is `linked_by_document_number` when an owner block of the registration carries the company's document number and the owner's name agrees with the company's name. The name check is leg F1's rule (question Q74) and is stricter than Andres's condition.
- `company_trade_names_not_shown` counts, per company, the registrations that name it and that the report does not show. "Name it" means an owner block marked as a company whose charter number is the company's document number, on a registration that is active or whose status is not known because its owners changed, together with any active row of `company_trade_names`. A company with none has no row.
- The "none" sentence cites "Florida Division of Corporations fictitious name records" at the newest fetch time of the register's files. With no register loaded it is not said.
- The names are sorted by name, and each links to the state's search page (ruling R9) with its registration number beside it.

### Files

| File | What changed |
|---|---|
| `pipeline/models/marts/company_trade_names.sql` | The thirteenth column, `linked_by_document_number` |
| `pipeline/models/marts/company_trade_names_not_shown.sql` | New mart |
| `pipeline/models/marts/_trade_names.yml`, `pipeline/tests/generic/at_least_one.sql` | Column tests, two unit tests, and a generic test that a count is 1 or more |
| `pipeline/tests/assert_trade_names_hold_only_the_approved_columns.sql` | Thirteen approved columns |
| `pipeline/models/marts/_exposures.yml` | The app reads the sixth mart |
| `snowflake/28_export_report_trade_names.sql` | New export script. Script 27 is left as a record and must not be run again |
| `src/datum/load_postgres.py` | The new column and table; `--only-trade-names` loads both trade-name tables; an index on `fetched_at` |
| `src/datum/report_builder.py`, `src/datum/models.py`, `src/datum/wording.py` | The rows, the three backend reads, the choice of line, the Markdown |
| `src/datum/web/templates/report.html`, `src/datum/web/static/datum.css` | The section under the summary |
| `src/datum/web/site_text.py` | A comment that said a report never lists trade names |
| `tests/` | The tests in section 2 |

## 2. Checks

### Check 1: the build in Snowflake

`cd pipeline && dbt build --select company_trade_names company_trade_names_not_shown`

```
    Passed unit_test DEV_marts_dbt_test__audit.trade_names_record_whether_the_register_names_the_company_by_its_number
    Passed unit_test DEV_marts_dbt_test__audit.trade_name_places_keep_the_county_and_show_a_florida_city_and_five_digit_zip
    Passed unit_test DEV_marts_dbt_test__audit.trade_names_reach_the_mart_only_when_every_owner_is_a_company
 Succeeded model DEV_marts.company_trade_names (table)
    Passed test  not_null_company_trade_names_linked_by_document_number
    Passed test  assert_no_registration_with_changed_owners_past_staging
    Passed test  assert_trade_names_hold_only_the_approved_columns
    Passed test  assert_every_trade_name_traces_to_a_confirmed_link
    Passed test  assert_no_name_columns_past_staging
    Passed unit_test DEV_marts_dbt_test__audit.trade_names_not_shown_count_what_names_a_company_and_is_not_on_its_report
    Passed test  assert_no_person_only_registration_past_staging
    Passed test  assert_trade_names_never_hold_a_person
 Succeeded model DEV_marts.company_trade_names_not_shown (table)
    Passed test  unique_company_trade_names_not_shown_document_number
    Passed test  at_least_one_company_trade_names_not_shown_registrations_not_shown
    Passed test  relationships_company_trade_names_not_shown_document_number__document_number__ref_company_search_
Finished 'build' successfully for target 'dev' [45.5s]
Summary: 30 total | 30 success
```

(Lines for the other 14 column tests, all passed, are left out.)

### Check 2: how many companies gain a trade name

Counted on the built tables, and again with the check at the end of script 28, which gave the same four numbers.

| Count | Number |
|---|---|
| Companies in `company_search` | 12,988,435 |
| Companies with at least one trade name a report shows | **353,833** |
| Trade names a report shows | 477,150 |
| Rows of `company_trade_names` linked by name and zip code, not shown | 6 |
| Companies with a registration naming them that a report does not show | 54,331 |
| … of which show no trade name at all | 42,608 |
| … of which show at least one | 11,723 |
| Registrations naming a company that a report does not show | 64,368 |
| Companies whose report says "No trade name registration lists this company as its owner." | 12,591,994 |

### Check 3: before the build, the size of the problem

Before any code, a query on the tables of `main` counted 42,605 companies named by their number on an active registration with nothing a report could show. After the build the mart gives 42,608. 🟡 The 3 more are most likely the 3 companies linked only by name and zip code, whose owners gave no number and so were not in the first count; this was not counted.

### Check 4: twenty links by hand

The sample is reproducible: the 20 rows of `company_trade_names` that a report shows, taken in the order of `hash(registration_number, document_number, 'j1-sample-dec17')`. For each, the registration's own owner block was read from `stg_sunbiz__fic_owners` beside the company's record in `company_search`.

| Check | Holds in |
|---|---|
| The owner block marked as a company carries the company's document number | 20 of 20 |
| The owner name on the registration agrees with the company's registered name, capitals, punctuation and legal endings aside | 20 of 20 |
| The registration is active and has an expiration date | 20 of 20 |

16 of the 20 companies are active with the state and 4 are inactive. The report shows both facts and draws nothing from them. No registration number and no name of the sample is written here: a registration number leads to its owners on the state's search, `tests/test_sunbiz_fic.py` refuses any in the repo, and two of the 20 company names are built on a person's name. The sample was not checked against the state's website.

### Check 5: the offline tests and the lint

`pytest`: 978 passed. `ruff check .`: all checks passed.

The new tests and what makes each fail:

| Test | Fails when |
|---|---|
| `test_a_report_lists_its_companys_trade_names_in_order_each_citing_its_registration_and_checks_the_fictitious_names` | the names lose their order, their registration or "about", or "Fictitious names" stays when all are shown |
| `test_a_report_says_no_registration_lists_the_company_only_when_the_register_names_it_on_none` | the sentence loses its source or its words |
| `test_a_registration_the_report_does_not_show_keeps_the_fictitious_names_unchecked_and_stops_the_none_line` | the sentence is said for a company with a registration not shown, or with no register to cite |
| `test_the_postgres_backend_reads_only_the_trade_names_a_report_may_show_and_sends_the_number_as_a_value` | one of the three conditions is dropped, or the number is pasted into the SQL |
| `test_a_report_cannot_show_trade_names_and_say_that_no_registration_lists_its_company` | the model's validator is dropped |
| `test_a_report_shows_its_companys_trade_names_under_the_summary_each_linked_to_the_states_search` | the section moves below the records, loses its link, lets markup through, or shows both lines |
| the loader tests | a twelve-column file of script 27 is accepted, or the second table's count is not checked, or the swap leaves a table out |
| the two dbt unit tests | a name-and-zip link is called a number link, or a case is counted wrongly |

## 3. Decisions I made and why

- **Neither line for a company with a registration not shown (Q128).** Andres's "none" sentence would be false for 42,608 companies. I did not write a new sentence for them, because report wording is his to approve, and the "Not checked" line he asked to remove is true for exactly these companies.
- **A count, not a list, in the new mart.** A registration a person co-owns or whose owners changed must not have its number past staging (leg F1). A count per company keeps that.
- **A new column, not a filter, for the 6 name-and-zip links.** Filtering them out of `company_trade_names` would also have changed the search, which was not asked for.
- **The guard on the word "owner" exempts one sentence.** `tests/test_report_cli.py` refused every sentence with the word, so that nothing asks for an owner's name (rule W6). Andres's sentence uses it of the company. The test now exempts that one constant by name and types its words out, so any other sentence with the word still fails.
- **Script 28 was not run.** It would replace the files on the stage that `main`'s loader reads in their twelve-column shape. Only its check query was run.

## 4. What I couldn't verify

### Not verified

- Script 28's unload and the load into Postgres were not run, so the section was never seen in the running app. Until they run, every report on this code fails.
- 🟡 The tap height of a trade name's link (`padding-block: 0.6rem` around one line) was not measured in a browser; `scripts/preview_pages.py` has no page state with trade names.
- The 20 sampled links were checked against the register's files, not against the state's website.
- 🔴 The newest fetch time of the register stands for the whole register in the "none" sentence's source. A registration filed after the newest daily file is not in it, which the sentence's fetch date says and does not spell out.
- Not seen on an iPhone or in Safari.
- Q128 is a working rule, not an answer.

## 5. Credits used

🟡 Not measured per query. Four Snowflake queries of under a minute each and one dbt build of 45.5 seconds on the X-Small warehouse: about 0.1 credits, which is about $0.30 at $3 a credit. No monthly cost is added.

## 6. Open decisions for Andres

1. Q128: should the 42,608 companies whose register names them on a registration not shown get a sentence of their own? My recommendation is no: the report says nothing false today, and "Fictitious names" stays under "Not checked" for them.
