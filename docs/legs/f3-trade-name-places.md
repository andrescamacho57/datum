# Leg F3: a trade name's place reaches the search

Four branches in one stack from `origin/main` at `a7389ee`: `leg/f3-trade-name-places-1-mart`, `leg/f3-trade-name-places-2-export-load`, `leg/f3-trade-name-places-3-search` and `leg/f3-trade-name-places-report` · run on Dec 13, 2026 · risk tiers **High, Medium, High and Low** · status: **built, loaded into the local Postgres and scored. The gate passed, all four parts. The note the leg exists for still does not work on a live page, because the extraction step returns no city for it, and that is open decision 4.**

A fictitious-name registration is the state's record of a name a business trades under that is not its registered name. This repo calls that name a trade name. A brand's shops are run by many companies, each registered to trade under the brand's name, so a search for a brand finds a long list of companies with nothing to tell them apart. Each registration names a county and gives a mailing address. This leg carries the county, the mailing city and the first five digits of the zip code from staging to the mart, to Postgres and to the search, and the search now uses the county and the city to put the right company first when a contractor names the place.

The leg was built from the brief `docs/prompts/trade_name_places.md` as it stands on the branch `docs/brief-trade-name-places`, which is pull request 43. Andres asked on Dec 13, 2026 for that brief to be brought up to date first, and the first check below says what changed in it.

**The short version**

- **The gate passed.** The gate is the rule a change must pass to ship, and for this leg it is Andres's gate of Dec 11 (decision d31) in four parts. No checked case got worse. On leg G3's 1,000 held-out notes the notes with a wrong company first went from 251 to 250 of 985 searched, and the notes with the right company in the first five went from 755 to 756. On this leg's own 200 held-out notes the first-five count rose from 80 to 100.
- **With the city given, the company of checked case 14 is first.** The search for the business "Chick-fil-A" with the city "Saint Johns" ranks 94 companies, and LUCKY LANE, INC. stood 31st among them. It now stands 1st, and its card says "that registration names ST. JOHNS as its county, which is the place you gave".
- **The live note still finds nothing, and this is the leg's main finding.** The note `chick fil a saint johns` came back from the extraction step as the business "Chick Fil A Saint Johns" with no city, twice. The rule reads the extracted city, so it cannot apply, and the search for that long name has 0 candidates. Of this leg's 400 model-written notes of a brand and a place, 155 came back with no city. That is open decision 4 (question Q108).
- **What the rule is worth where it can apply.** On the 200 held-out notes the right company was in the first five for 80 notes before and 100 after, and first for 42 before and 57 after. These notes were written by a model that was handed the registration's own county and city, so the count says what the rule can do when a contractor names that place, and not how often a contractor does.
- **The load left the running app alone.** A new way to run the loader replaced the two trade-name tables in one transaction and changed no other table. The app kept its process id, 25022, and answered before and after. A full reload would not have fitted: the database takes 6.5 GB, and the Mac had 5.8 GB free when the leg began and 5.9 GB just before the load.
- **Only the county, the city and the zip code travel.** The mart holds twelve columns and a test fails the build on a thirteenth. Its row count and a checksum of its nine old columns were equal before and after, so no registration came in or went out.
- **The review's first round** found 2 Important problems in the search layer and none in the other two. One is fixed: a place could decide which trade name a company carries even when that name lacks a typed word. One is closed with a reason and is open decision 2: the card's words, which are the brief's, call the registration's county "the place you gave" when the code has only compared two names. The second round found 3 more Important problems, all in words and none in code: a description that stretched Andres's answer to question Q88, an item missing from the list of what was not verified, and a question row whose working rule and recommendation had come apart. The third round and the fix-only check of each code pull request found nothing Important, so no pull request is stopped. The one pass over this report's branch found 2 Important problems in the rows of the review log, both sentences the report does not support, and both are corrected.
- **Cost.** 0.21 Snowflake credits of the 2 allowed, 415 live Haiku calls of the 2,500 allowed, and about $0.08 🟡 of the $3 allowed.

---

## Results

### The gate

"Before" is `main` at `a7389ee`. "After" is the search code of layer 3 at `9ab8b9d`, which is the code after the review's fix. Both were scored on the same Postgres tables, after the load, on Dec 13, 2026 in UTC. The extractions are saved ones: leg G3's for the 1,000 notes and the panel, and the seed's for the checked cases.

| Part of the gate | Before | After | Result |
|---|---|---|---|
| 1. No checked case gets worse, as rule S17 measures it (the 14 rows of `pipeline/seeds/test_set.csv`) | 12 first, 14 in the first five | 12 first, 14 in the first five. Every case stands where it stood, by rank and on the page | passed |
| 2. On leg G3's 1,000 held-out notes, the share of searched notes with a wrong company first does not rise | 251 of 985, which is 25.5% | 250 of 985, which is 25.4% | passed |
| 3. On the same notes, the count with the right company in the first five does not fall | 755 | 756 | passed |
| 4. On this leg's 200 held-out notes, the count with the right company in the first five rises | 80 | 100 | passed |

### The scores before and after

Top-1 means the expected company is first on the page. Recall at 5 means it is among the first five. wrong_match means the search showed a company first and it was not the expected one. "Asked" means the app would show no company and ask for more details. The p95 is the time that 95 of every 100 searches finish within, as `python -m evals.synth_run` prints it for the notes that ran a search.

| Set | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after | p95 before | p95 after |
|---|---|---|---|---|---|---|---|---|---|---|---|
| The 14 checked cases | 14 | 12 | 12 | 14 | 14 | 2 | 2 | 1 | 1 | not timed | not timed |
| Leg G3's 1,000 held-out notes | 1,000 | 619 | 620 | 755 | 756 | 251 | 250 | 15 | 15 | 654 and 587 ms | 632 ms |
| The five-tries panel, 500 notes | 500 | 308 | 308 | 367 | 367 | 114 | 114 | 7 | 7 | 460 and 691 ms | 422 ms |
| This leg's 200 held-out notes | 200 | 42 | 57 | 80 | 100 | 107 | 92 | 2 | 2 | 563 ms | 562 ms |
| This leg's 200 development notes | 200 | 39 | 52 | 74 | 88 | 95 | 82 | 1 | 1 | 643 ms | 616 ms |

The panel's question is how many of its 100 companies at least one of their five notes finds. It is 99 by the first five and 93 by first place, before and after.

The two "before" times of the 1,000 notes and of the panel are two runs of the same code, one before the load and one after it. They differ by more than the before and the after do, so the p95 says only that the search did not get slower in a way one run can see.

**Two scores of the "after", as the brief asks when a review fix changes the search.** The review's fix changed one line of the search after the held-out notes had been scored once. The fix was made for the reason the finding gives, and every set was scored again on the final code.

| Set | After, before the fix (`a5fc4ee`) | After, on the final code (`9ab8b9d`) |
|---|---|---|
| The 1,000 notes: top-1, recall at 5, wrong_match | 620, 756, 250 | 620, 756, 250 |
| The panel: top-1, recall at 5, wrong_match | 308, 367, 114 | 308, 367, 114 |
| The 200 held-out notes: top-1, recall at 5, wrong_match | 57, 100, 92 | 57, 100, 92 |
| The 200 development notes: top-1, recall at 5, wrong_match | 52, 88, 82 | 52, 88, 82 |

The fix moved no count on any set. The gate's script shows one checked case, case 11, whose candidates stand in another order somewhere below the expected company, which is still first by rank and on the page.

### The baseline is not leg G3's number

Leg G3's report gives 752 notes in the first five and 254 of 985 with a wrong company first. `main` gives 755 and 251 on the same saved extractions. Leg G3 scored on its own branch before pull request 56, which changed how a city is compared, had merged. Leg G3's own code, run again on Dec 13 on the same tables, gave 616, 752 and 254 again, and 304, 361 and 115 for the panel, which is its report to the note. The gate's "before" is `main`'s.

### What the development notes show

The 200 development notes were looked at closely, and the held-out notes were not. Each line counts development notes, with the first score on layer 3's code.

| What the extraction step returned, and whether the expected registration's place is the place returned | Notes | In the first five before | In the first five after |
|---|---|---|---|
| A city, and it is the registration's mailing city, and the trade name holds every extracted word | 98 | 66 | 79 |
| A city, and it is the registration's county, and the trade name holds every extracted word | 3 | 2 | 3 |
| A city that agrees, and the extracted name holds a word the trade name does not | 12 | 2 | 2 |
| A city that is neither the county nor the mailing city | 4 | 0 | 0 |
| No city: the place stayed inside the business name | 83 | 4 | 4 |

- Of the 101 notes where the rule could apply, 15 gained the first five and 1 lost it. 18 stayed outside the first five, and 109 of the 200 development notes are for a brand with another registration in the same county or city, which the rule cannot tell apart.
- For all 83 notes with no city, the extracted name holds a word that the trade name does not, and for 79 of them the right company was not in the first five before or after.
- After the first score, one condition that no test could tell apart was removed, which changed no result. The review's fix came later and is described above. Nothing else in the search changed after a score was read.

---

## 1. What I built

### The picture

```
Sunbiz fictitious-name file (already in raw and staging since leg F1)
        |
stg_sunbiz__fic_filings      county, address_1, address_2, city, state, zip ...     (not edited)
        |
company_trade_names (mart)   + registration_county, mailing_city, mailing_zip       pull request 1
        |                      twelve columns, and a test that fails on a thirteenth
snowflake/27_export_trade_name_places.sql     unloads the twelve columns            pull request 2
        |
src/datum/load_postgres.py --only-trade-names   replaces two tables, one transaction pull request 2
        |
Postgres: company_trade_names, company_search_trade_names
        |
src/datum/search.py          the city step also counts the registration's place     pull request 3
        |                      and the card says so, with the registration's source
docs/legs/f3-trade-name-places.md and four rows of docs/review_log.csv              pull request 4
```

### The stack

| # | Branch | What it does | Tier, and the file that sets it | Review | Size against the branch below |
|---|---|---|---|---|---|
| 1 | `leg/f3-trade-name-places-1-mart` | The mart gains the three columns, with its tests | High, `pipeline/models/marts/company_trade_names.sql` | Deep: three reviewers, then a fourth | 4 files, 230 added and 4 removed |
| 2 | `leg/f3-trade-name-places-2-export-load` | Export script 27, the three columns in Postgres, and the load of the trade names alone | Medium, `src/datum/load_postgres.py` | Standard: one reviewer and a security pass | 3 files, 415 added and 32 removed |
| 3 | `leg/f3-trade-name-places-3-search` | The search reads the place, the card says so, and five rows of open questions | High, `src/datum/wording.py` | Deep, and a security pass | 9 files, 458 added and 21 removed |
| 4 | `leg/f3-trade-name-places-report` | This report and four rows of `docs/review_log.csv` | Low, `docs/legs/f3-trade-name-places.md` | Quick: one pass | 2 files |

Every pull request targets `main`, and they merge from the bottom up. None is over the hard stop of 1,000 changed lines or 20 files. The target of about 400 changed lines counts logic and leaves tests and documents out, and by that count layer 1 has 234 changed lines, layer 2 has 290 and layer 3 has 160.

### Pull request 1: the mart

`company_trade_names.sql` reads `county`, `city`, `state` and `zip` from the staging model in the step that already joined it, so no join, model or filter was added.

- `registration_county` is the county as the state's file writes it, the value MULTIPLE included (rule P2).
- `mailing_city` is the city of the mailing address, and NULL when the registration's state is not `FL` (rule P3). A city of the same name in another state would otherwise agree with a Florida place by accident.
- `mailing_zip` is the first five characters of the zip code when the state is `FL` and all five are digits, and NULL otherwise.
- The state is read for that one test and is not a column of the mart. No street line, no country and no owner's name is selected.

Three tests came with it. A generic test, which is one a `.yml` file can put on any column, fails on a zip code that is not NULL or exactly five digits. A second unit test lists by hand what eight invented registrations must give. A singular test reads Snowflake's catalogue and returns any column of the table that is not one of the twelve approved names, and also any approved name the table lacks, so it cannot pass by finding no table.

### Pull request 2: the export and the load

- `snowflake/27_export_trade_name_places.sql` is script 26 with twelve columns and a third check. It takes script 26's place for this table, and script 26 is left as it is, because a numbered script is a record of what was run.
- In `src/datum/load_postgres.py` the table `company_trade_names` gains the three columns, which may be NULL, and its CHECK now also refuses a zip code that is not exactly five digits.
- `python src/datum/load_postgres.py --only-trade-names` is new. It loads `company_trade_names` under a temporary name, compares its row count with the count Snowflake wrote down, builds the narrow search table from it, runs the same five-number check as a full load against the live `company_search`, builds the index, and swaps the two tables in one transaction. No other table is read from a file, written or dropped.
- The text of the five-number check is now built by one function, so the two loads cannot drift apart. That refactor is a commit of its own, with the tests passing unchanged.

### Pull request 3: the search

All of it is plain Python (`CLAUDE.md` rule 1). No model call was added and the extraction prompt was not touched.

- **The place key (rule P5).** `place_key()` is `city_key()`, the function pull request 56 added, so St, St. and Saint are one word. `trade_place_agreement()` says which of a registration's places is the place given: the county first, with a last word COUNTY left off what was typed, and then the mailing city. Two places agree when their keys are equal as a whole, never by their beginning. MULTIPLE agrees with nothing, and neither does a place that is not on record.
- **The order (rule P6).** `Candidate` gains `trade_place_agrees`. It is true when a city was given, the trade name the company carries holds every typed word, and that registration's county or mailing city is the place given. `city_agrees_for_order()` reads it as a third test beside the principal city and the city in the company's name. Nothing else in `by_words_then_city()` changed.
- **The trade name a company carries (rule P7).** `best_trade_names()` chooses, among names that hold every typed word, the one whose registration's place agrees before the one most like what was typed. With no city given the choice is what it was.
- **The match level (rule P8)** is not changed. A place on a registration moves a company and never raises its level.
- **The zip code (rule P9)** is carried on `TradeName` and compared by nothing. No page shows it.
- **The card (rule P10).** `trade_place_evidence()` gives the one line, and `report_builder.candidate_for_page()` builds it as a `Fact` with the registration's own source, citation and fetch time. The line is left out of the report's line about how its company was identified and of the terminal's question, as the trade-name line is.

### Files

| File | What changed |
|---|---|
| `pipeline/models/marts/company_trade_names.sql`, `_trade_names.yml` | The three columns, their descriptions, the test on the zip code and the second unit test |
| `pipeline/tests/generic/five_digits_or_null.sql` | New generic test |
| `pipeline/tests/assert_trade_names_hold_only_the_approved_columns.sql` | New singular test of rule P1 |
| `snowflake/27_export_trade_name_places.sql` | New export script |
| `src/datum/load_postgres.py`, `tests/test_load_postgres.py` | The columns, the CHECK, the load of the trade names alone, and seven new tests |
| `src/datum/search.py`, `src/datum/wording.py`, `src/datum/report_builder.py` | The rule, the two sentences and the citation of the new line |
| `tests/test_search.py`, `test_wording.py`, `test_report_builder.py`, `test_web.py`, `test_report_cli.py` | The tests of rules P5 to P10 |
| `docs/open_questions.md` | Rows Q105 to Q109 |

Outside git, on the Mac: the 400 notes, their key and their extractions (`evals/synth_f3_*`), the score outputs (`evals/synth_f3_runs/`), and 11 new draft cases in `evals/draft_cases.csv` with their extractions.

---

## 2. Checks

`$MAIN` stands for the main checkout, `~/Work Streams/datum`, where the virtual environment, `data/` and the git-ignored evaluation files live. Every command ran from a worktree, a second working copy of the repo on its own branch. The main checkout's branch was never switched. `$G3` is the `evals/` folder of the worktree leg G3 ran in. All times are UTC on Dec 13, 2026.

### Check 1: the brief, brought up to date

Pull request 43 was rebased on `main` at `a7389ee`. The one conflict was in `docs/review_log.csv`, and every row of both sides was kept. The brief now says that pull request 56 already made St, St. and Saint one word, that the extraction step runs prompt v5, that the gate is decision d31's in four parts with `main`'s scores as the baseline, that the leg is also scored on 400 synthetic notes, that a failed gate leaves the search change as a draft, that the load replaces two tables only, and that the limits are 2 credits, 2,500 calls and $3. The three open decisions keep their working rules.

One fresh reviewer read only the diff of the update, as a fix-only check does, and found 1 Important and 3 Nit. The Important one: after a failed gate the closing pull request, which merges on green, would still have carried the search change. The brief now has the closing branch rebased onto layer 2 in that case. All four are fixed on the brief's branch, and no reviewer read those fixes.

### Check 2: the mart, before and after

Before the build:

```
ROW_COUNT 477635   NINE_COLUMN_CHECKSUM -626955697137152306   (HASH_AGG over the nine existing columns)
columns: DOCUMENT_NUMBER, TRADE_NAME, REGISTRATION_NUMBER, STATUS, FILED_DATE, EXPIRATION_DATE, SOURCE_URL, FETCHED_AT, FETCHED_AT_IS_APPROXIMATE
```

The proof that the column test can fail. With `cast(null as varchar) as address_1` added to the model's last select, a column that holds no record data:

```
$ dbt run --select company_trade_names
Summary: 1 total | 1 success
$ dbt test --select assert_trade_names_hold_only_the_approved_columns
    Failed test  assert_trade_names_hold_only_the_approved_columns
Test failed (1 failed row(s)): assert_trade_names_hold_only_the_approved_columns
```

The line was taken out and the real model built:

```
$ cd pipeline && dbt build --select company_trade_names
    Passed unit_test ...trade_names_reach_the_mart_only_when_every_owner_is_a_company
    Passed unit_test ...trade_name_places_keep_the_county_and_show_a_florida_city_and_five_digit_zip
 Succeeded model DEV_marts.company_trade_names (table)
    Passed test  five_digits_or_null_company_trade_names_mailing_zip
    Passed test  assert_trade_names_hold_only_the_approved_columns
    Passed test  assert_no_name_columns_past_staging
    Passed test  assert_no_person_only_registration_past_staging
    Passed test  assert_trade_names_never_hold_a_person
    Passed test  assert_no_registration_with_changed_owners_past_staging
    Passed test  assert_every_trade_name_traces_to_a_confirmed_link
    ... (11 more tests passed)
Processed: 1 model | 18 tests | 2 unit tests
Summary: 21 total | 21 success
```

After the build:

```
ROW_COUNT 477635   NINE_COLUMN_CHECKSUM -626955697137152306
COLUMN_COUNT 12: DOCUMENT_NUMBER, TRADE_NAME, REGISTRATION_NUMBER, STATUS, FILED_DATE, EXPIRATION_DATE, SOURCE_URL, FETCHED_AT, FETCHED_AT_IS_APPROXIMATE, REGISTRATION_COUNTY, MAILING_CITY, MAILING_ZIP
```

The count and the checksum are equal, so the same companies stand on the same registrations as before. The four tests of leg F1 and `assert_no_name_columns_past_staging` passed, and layer 1's diff does not touch them.

What the three columns hold:

| Count | Rows |
|---|---|
| All rows, of which active | 477,635, of which 477,157 |
| County is NULL | 0 |
| County says MULTIPLE | 186,927 |
| County names one county, among 68 values | 290,708 |
| City is NULL | 34,799 |
| Zip code is NULL | 35,737 |
| All three are NULL | 0 |
| Rows that rule P3 emptied: the state is not `FL` (34,771) or is blank (28) | 34,799 |
| Of those, rows that had a zip code beginning with five digits | 34,593 |
| Florida rows whose zip code does not begin with five digits | 731 |
| Florida rows whose longer zip code was cut to five digits | 7,039 |
| Florida rows with a blank zip code | 207 |

No row writes the state as `fl` in lower case. The county `ST. JOHNS` is on 4,132 rows and `ST. LUCIE` on 3,348, and they are the only two counties that begin with a form of Saint. 19,284 rows have a mailing city with the word FORT or FT, 1,490 of them with FT. 601 have MOUNT or MT, 48 of them with MT. Those two pairs are not folded (open decision 3).

The new unit test was shown to fail on five one-line faults in the model, each run once and the model restored after each: the city without the Florida test, the zip code without the five-digit test, MULTIPLE turned into NULL, the last WHERE replaced by `true` so that a registration with a person among its owners comes in, and a blank city filled from a street line. Only the unit test ran for these. The mart was not built from a faulted model: its last change in Snowflake's catalogue is the real build, and its count and checksum were read again afterwards and are the ones above.

The generic test on the zip code was not made to fail as a dbt test. Its query was run by hand on six typed-in values, `9999`, `99990`, an empty text, `999901234`, `AB999` and NULL, and it returned the four that break the rule.

### Check 3: the export

```
$ snow sql -c datum -f snowflake/27_export_trade_name_places.sql
 8 files export_stage/company_trade_names/company_trade_names_0_0_0.csv.gz ... _0_7_0.csv.gz
 1 file  export_stage/export_counts/export_counts.csv.gz
 STATUS all 477635 | active 477157 | cancelled 478
 ROWS_WITH_A_COUNTY 477635 | ROWS_WITH_A_CITY 442836 | ROWS_WITH_A_ZIP_CODE 441898
```

The files were inspected before any load, by a short script that printed counts only:

```
rows 477635   cells per row {12}   header: the twelve names, in order
empty fields: county 0, city 34799, zip 35737
fields that are a quoted empty text: 0
counts file: company_search 12988435, company_flags 9950, company_possible_matches 0, source_coverage 5, company_trade_names 477635
```

A NULL leaves Snowflake as nothing at all, and no field is a quoted empty text, so every missing value arrives in Postgres as NULL.

### Check 4: the load, and the running app

Before the load, every table's row count and its object id, which is Postgres's own number for a table and changes when a table is replaced:

```
company_search 12988435 (17096)   company_search_names 12988435 (17130)   company_search_addresses 12988435 (17140)
company_flags 9950 (17103)   company_possible_matches 0 (17109)   source_coverage 5 (17115)
company_trade_names 477635 (17122)   company_search_trade_names 477156 (17146)
uvicorn: process 25022, started Sat Dec 12 18:11:31 2026.   app answers 401 in 0.04 s   (401 is its answer to a request without the access code)
free disk 5.9Gi
```

The load, at 14:20:53:

```
$ python src/datum/load_postgres.py --only-trade-names
table                       Snowflake exported   Postgres loaded
company_trade_names                    477,635           477,635
company_search_trade_names: 477,156 rows built from company_trade_names' 477,156 active registrations with an expiration date; 0 only in company_search_trade_names, 0 only in company_trade_names, 0 with no company in company_search
index company_search_trade_names_name_key_trgm: built in 2.4 seconds
database total: 6529 MB
```

After it, at 14:21:28:

```
company_search 12988435 (17096)   company_search_names 12988435 (17130)   company_search_addresses 12988435 (17140)
company_flags 9950 (17103)   company_possible_matches 0 (17109)   source_coverage 5 (17115)
company_trade_names 477635 (17177)   company_search_trade_names 477156 (17185)
uvicorn: process 25022, started Sat Dec 12 18:11:31 2026.   app answers 401 in 0.02 s
```

The six other tables have the row counts and the object ids they had. The two trade-name tables are new. The app was not restarted. The free disk was read twice that day with `df -h /System/Volumes/Data`: 5.8Gi at 14:00, which is the number the brief gives, and the 5.9Gi above just before the load.

Postgres against the mart:

```
rows with a county 477635 | with a city 442836 | with a zip code 441898 | county MULTIPLE 186927 | empty texts 0
company_trade_names_check: CHECK (status in ('active', 'cancelled', 'expired') AND (mailing_zip IS NULL OR mailing_zip ~ '^[0-9]{5}$'))
```

Four inserts, each rolled back, with the zip codes `3225`, `32259-1234`, an empty text and `ABCDE`, were each refused with `violates check constraint "company_trade_names_check"`.

The app runs the main checkout's code, which is at commit `5a4239b` and asks the table for nine columns by name. Its own two queries were run against the new tables from that code, read only:

```
main checkout at 5a4239b | its trade-name columns: 9
the running app's trade-name query returned 108 registrations, and its name search ranked 94 candidates
```

94 is what question Q88 counted on Dec 9.

### Check 5: the load changed no search result

The gate's scratch script runs every checked case and every draft case through one copy of the search code and saves each case's place by rank and on the page, and the candidates in order. It ran with `main`'s code before the load (14:08) and after it (14:22), and `python -m evals.synth_run` scored the 1,000 notes and the panel at the same two moments.

```
before: 9 columns | after: 12 columns
14 checked cases: every one stayed. before: 12 first, 14 in the first five, 2 wrong first. after: the same
checked cases made worse (rule S17): []
draft cases in both runs: 16: moved up 0, moved down 0, stayed 16
cases whose companies or places differ between the two runs: none
| ALL | 1000 | 619 (61.9%) | 755 (75.5%) | 251 (25.1%) | 15 (1.5%) |      before the load, and the same line after it
| ALL | 500 | 308 (61.6%) | 367 (73.4%) | 114 (22.8%) | 7 (1.4%) |        the panel, before and after
result rows 1500 1500 identical apart from the timing column: True
```

### Check 6: the 400 synthetic notes

**The draw**, from the mart's rows in Postgres, with the seed 20261213:

```
active registrations that have not expired: 477133; trade names shared by at least five of them: 1073, which hold 13388 registrations; trade names with more than 200: 2
trade names with at least one registration that can be drawn: 1014; registrations left out, by reason: no county and no Florida mailing city 507, its company is not active 1216, expires before Dec 31, 2027 1859, more than one company on the registration 903, its company was drawn by leg G1 or G3 21
seed 20261213: drew 400 cases, dev 200, held 200; distinct companies 398; distinct trade names 400
dev:  county named 135, county MULTIPLE 65, mailing city on record 181, another registration of the brand in the same county or city 109, median registrations of the brand 7
held: county named 140, county MULTIPLE 60, mailing city on record 185, another registration of the brand in the same county or city 117, median registrations of the brand 7
```

One registration was drawn for a trade name, so no brand is on both sides of the split. The first 200 in the draw's own order are the development notes and the next 200 are held out.

**The notes.** Four subagents on Sonnet wrote them, 100 each, 50 from each side of the split. Each was given one file with the trade name, the registration's county, left blank when it says MULTIPLE, and its mailing city, and was told to write what a trade contractor would type on a phone, in 2 to 7 words: the brand and one place. Each made exactly two tool calls, one read and one write. The script that joins the notes to the key refuses a note that is not 2 to 7 words or that is the trade name alone, and it refused none.

```
wrote 200 cases to synth_f3_dev_cases.csv; words [(2, 19), (3, 62), (4, 65), (5, 46), (6, 8)]; the note holds every word of the county for 69, of the mailing city for 129, and the word county for 41
wrote 200 cases to synth_f3_held_cases.csv; words [(2, 20), (3, 54), (4, 67), (5, 51), (6, 7), (7, 1)]; the note holds every word of the county for 60, of the mailing city for 141, and the word county for 30
```

**The extraction.** A scratch driver called `extract_fields()` of `src/datum/extract.py`, the app's own call, on `main`'s code, one note at a time with a 30-second limit and a row saved after each call. Every call ran with `env -u ANTHROPIC_API_KEY` in front, and no secrets file was read.

```
{('claude-haiku-5-5', 'ok'): 400}  tokens in/out 461613 59860  call p50 1.51 s, p95 2.45 s
dev  rows 200 ids 200 twice [] | a city returned: 117 | no business name: 0 | not specific: 1
held rows 200 ids 200 twice [] | a city returned: 128 | no business name: 1 | not specific: 2
```

Git ignores every one of these files.

### Check 7: the gate

Part 1, the checked cases and the draft cases, with `main`'s code and with layer 3's final code on the same tables on the same UTC date:

```
before: main a7389ee at 2026-12-13T14:57:47+00:00, 12 columns | after: layer 3 9ab8b9d at 2026-12-13T14:57:35+00:00, 12 columns
case | before: searched, rank of candidates, page | after: searched, rank of candidates, page | moved
   1 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   2 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   3 | name       2 of 10   page 2  top1 False | name       2 of 10   page 2  top1 False | stayed
   4 | name       1 of 14   page 1  top1 True  | name       1 of 14   page 1  top1 True  | stayed
   5 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   6 | name       1 of 27   page 1  top1 True  | name       1 of 27   page 1  top1 True  | stayed
   7 | name       1 of 7    page 1  top1 True  | name       1 of 7    page 1  top1 True  | stayed
   8 | name       2 of 6    page 2  top1 False | name       2 of 6    page 2  top1 False | stayed
   9 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
  10 | ask        - of 0    page -  top1 True  | ask        - of 0    page -  top1 True  | stayed
  11 | name       1 of 385  page 1  top1 True  | name       1 of 385  page 1  top1 True  | stayed
  12 | name       1 of 385  page 1  top1 True  | name       1 of 385  page 1  top1 True  | stayed
  13 | address    1 of 1    page 1  top1 True  | address    1 of 1    page 1  top1 True  | stayed
  14 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
before: 14 cases, 12 first, 14 in the first five, 2 wrong first
after: 14 cases, 12 first, 14 in the first five, 2 wrong first
checked cases made worse (rule S17): []
draft cases in both runs: 27: moved up 1, moved down 0, stayed 26
```

Parts 2 to 4 are the table under "Results". The lines `python -m evals.synth_run` printed for all notes of each set:

```
                                | group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |
the 1,000 notes, main           | ALL | 1000 | 619 (61.9%) | 755 (75.5%) | 251 (25.1%) | 15 (1.5%) | 355 | 26 | 23 | 587 |
the 1,000 notes, layer 3        | ALL | 1000 | 620 (62.0%) | 756 (75.6%) | 250 (25.0%) | 15 (1.5%) | 355 | 26 | 23 | 632 |
the panel, main                 | ALL | 500 | 308 (61.6%) | 367 (73.4%) | 114 (22.8%) | 7 (1.4%) | 186 | 14 | 8 | 691 |
the panel, layer 3              | ALL | 500 | 308 (61.6%) | 367 (73.4%) | 114 (22.8%) | 7 (1.4%) | 186 | 14 | 8 | 422 |
the 200 held-out notes, main    | ALL | 200 | 42 (21.0%) | 80 (40.0%) | 107 (53.5%) | 2 (1.0%) | 97 | 19 | 2 | 563 |
the 200 held-out notes, layer 3 | ALL | 200 | 57 (28.5%) | 100 (50.0%) | 92 (46.0%) | 2 (1.0%) | 97 | 19 | 2 | 562 |
the 200 development notes, main | ALL | 200 | 39 (19.5%) | 74 (37.0%) | 95 (47.5%) | 1 (0.5%) | 85 | 17 | 1 | 643 |
the 200 development notes, layer 3 | ALL | 200 | 52 (26.0%) | 88 (44.0%) | 82 (41.0%) | 1 (0.5%) | 85 | 17 | 1 | 616 |
Panel, by top-1: 93 of 100 companies were found by at least one of their 5 notes and 7 by none.          (main and layer 3)
Panel, by recall at 5: 99 of 100 companies were found by at least one of their 5 notes and 1 by none.    (main and layer 3)

Layer 3's lines are of the final code. Its results before the review's fix and after it, compared row by row:
run3_layer3_a5fc4ee_results.csv vs run4_layer3_9ab8b9d_results.csv rows 1500 1500 identical apart from timing: True | rows that differ: 0
dev_after_a5fc4ee_results.csv vs dev_after_9ab8b9d_results.csv rows 200 200 identical apart from timing: True | rows that differ: 0
held_after_a5fc4ee_results.csv vs held_after_9ab8b9d_results.csv rows 200 200 identical apart from timing: True | rows that differ: 0
```

### Check 8: where the company of checked case 14 stands

With no call, on the real data, for the business "Chick-fil-A":

```
main's code:    no city -> 94 candidates, the company of case 14 stands 31st.   city "Saint Johns" -> 31st
layer 3's code: no city -> 94 candidates, first CHICK-FIL-A, INC., the company of case 14 stands 31st
layer 3's code: city "Saint Johns"     -> 94 candidates, first LUCKY LANE, INC., levels on the page Possible, Likely, Possible, Possible, Possible
                its place line: that registration names ST. JOHNS as its county, which is the place you gave
layer 3's code: city "St Johns County" -> the same
```

The company is first with the city and its level is still Possible, because a level reads the company's own name and principal city (rule P8). The page then says once, under the list, that the list is in search order.

### Check 9: the live calls

Four notes went through the app's own path with layer 3's code: one extraction call each, and then the search the app would run. Nothing was saved. They were not made through the running app, which serves older code.

| Note | What the extraction step returned | What the search found |
|---|---|---|
| `chick fil a saint johns` | business "Chick Fil A Saint Johns", no city | 0 candidates |
| `chick fil a st johns county` | business "Chick Fil A St Johns County", no city | 0 candidates |
| `chick-fil-a 32259` | business "Chick-fil-A", no city | 94 candidates, CHICK-FIL-A, INC. first, the company of case 14 31st |
| `chic fil a durbin` | business "Chick-fil-A", city "Durbin" | 94 candidates, CHICK-FIL-A, INC. first, the company of case 14 31st |

- The first note is the case the leg exists for, and the rule did not apply to it, because no city came back. Its saved draft extraction, a second call on the same note, read "Chick-fil-A Saint Johns", also with no city.
- This leg does not make `chic fil a durbin` work, as the brief says. "Durbin" is an area and not a county, a city or a zip code, and none of the three values that travel holds the word. The extraction step returned it as the city this time, it agreed with no place, and the brand's head office came first.

### Check 10: the draft cases

Eleven draft cases were written to the git-ignored `evals/draft_cases.csv` with ids 117 to 127 and extracted once each: the three the brief names, four of a brand and a county, and four of a brand and a mailing city. 342 trade names have at least ten active registrations. 1,105 registrations are the only one of their brand in their county, and 734 are the only one of their brand in their mailing city with a county that says MULTIPLE. Seven of the eight brands drawn also have a county that two or more of their registrations name, and such a county was not used for a case.

For 8 of the 11 notes the extraction step returned no city, and for 3 it did. Of the 27 draft cases now on the Mac, 1 moved up, none moved down and 26 stayed between `main`'s code and layer 3's. No draft case decided anything (rule S1).

### Check 11: the speed

```
$ python -m evals.run --backend postgres --latency 200          (212 searches: 12 test inputs and 200 random company names, the same 200 in every run)
main's code, 15:05:    p50 146 ms   p95 838 ms   slowest 11634 ms   searches over 1 second: 9 of 212
layer 3's code, 15:04: p50 148 ms   p95 915 ms   slowest 9483 ms    searches over 1 second: 10 of 212
layer 3's code, 15:07: p50 131 ms   p95 718 ms   slowest 5924 ms    searches over 1 second: 6 of 212
fingerprint of the random names: 29e32d4a94b0a803614ddf7256322a37
```

The name search's p95 is under 1 second in each run, which is the brief's check. The slowest searches take several seconds with `main`'s code and with layer 3's alike, and one run cannot say more than that. The p95 that `python -m evals.synth_run` prints for the 1,000 notes is in the table under "Results": 654 and 587 milliseconds in two runs of `main`'s code and 632 with layer 3's.

### Check 12: each new test can fail

A scratch script planted one-line faults in a scratch copy of the code, one at a time, and ran the tests of the search, the wording, the report builder, the web page, the terminal and the loader. It planted 32 faults and every one was caught by at least one test.

| Rule | The fault | A test that caught it |
|---|---|---|
| P5 | A county agrees by its beginning and not as a whole | `test_a_place_agrees_as_a_whole_and_never_by_its_beginning` |
| P5 | A mailing city agrees by its beginning | the same |
| P5 | A last word COUNTY is not left off what was typed | `test_every_spelling_of_saint_and_a_last_word_county_agree_with_the_county_as_the_state_writes_it` |
| P5 | COUNTY is left off for the comparison with a city too | `test_saint_johns_agrees_with_each_way_the_state_writes_the_city` |
| P5 | The county MULTIPLE can agree, and a mailing city written MULTIPLE can agree | `test_multiple_and_a_place_that_is_not_on_record_agree_with_nothing` |
| P5 | The place key does not fold ST and SAINT | the two tests of the spellings, and two card tests |
| P6 | A place counts on a trade name that lacks a typed word | `test_a_place_on_a_registration_whose_trade_name_lacks_a_typed_word_does_not_count` |
| P6 | The city step does not read the new test | `test_a_registrations_county_or_mailing_city_puts_its_company_above_the_ones_that_agree_with_no_place`, and the card's test on the web page |
| P7 | The place also chooses among names that lack a typed word | `test_among_names_that_lack_a_typed_word_the_place_does_not_choose_the_one_a_company_carries` |
| P7 | The trade name carried is chosen without the place | `test_a_company_with_two_registrations_carries_the_one_whose_place_agrees_and_its_card_names_that_one` |
| P8 | A registration's place raises a level to Strong, or to Likely | `test_a_place_on_a_trade_names_registration_never_raises_a_match_level` |
| P9 | The zip code is compared | `test_a_trade_name_row_carries_the_three_place_columns_and_no_other` |
| P10 | The place line is given whenever a registration has a county; always the city's sentence; given without the trade-name line asked for | `test_the_line_about_a_registrations_place_is_given_only_when_the_rule_applied_and_only_with_the_trade_name_line` and the card tests |
| P10 | The place line is cited to the company's record | `test_the_line_about_a_registrations_place_is_a_fact_with_the_registrations_own_source_and_fetch_time` |
| P10 | Either sentence reworded to claim a location | `test_the_two_sentences_about_a_registrations_place_say_what_the_record_gives_and_claim_no_location` |
| P1 | The search asks the table for a street line; the Postgres table gains a thirteenth column | the row test of the search, and three loader tests |
| P2 | The zip pattern lets nine digits through; no check on the zip code; a place column declared not null | `test_postgres_itself_refuses_a_zip_code_that_is_not_five_digits`, `test_the_three_place_columns_may_be_empty_and_an_empty_field_arrives_as_null` |
| load | The copy reads an empty field as an empty text | the same test of the three columns |
| load | The new load checks against a copy of the companies that is not there; also builds a third table; swaps outside a transaction | `test_a_load_of_the_trade_names_alone_replaces_two_tables_in_one_transaction_and_touches_no_other` |
| load | The new load skips the row-count comparison, or swaps a narrow table that failed its check | `test_a_load_of_the_trade_names_alone_stops_before_the_swap_when_anything_is_wrong` |
| load | The new load does not check the file's header | `test_a_load_of_the_trade_names_alone_refuses_a_nine_column_file_of_script_26_before_the_database_is_touched` |

Two more faults came from the review of layer 2 and are caught since its fixes: the flag's choice between the two loads turned around, and the fourth number left out of the new load's condition.

### Check 13: the counts behind row Q106

The first review round asked how often a mailing city has the name of a county. One query on the Postgres copy of the mart, which printed five numbers and no name:

```
county values other than MULTIPLE: 68
county values that are also the mailing city of some registration: 30
rows whose mailing city is one of those names: 10782
of those, rows whose registration names a county of another name: 1813, which happens for 17 names
```

### Check 14: the offline tests and the lint

```
leg/f3-trade-name-places-1-mart at dc8514a:        896 passed | All checks passed!
leg/f3-trade-name-places-2-export-load at a8643cf: 903 passed | All checks passed!
leg/f3-trade-name-places-3-search at 91ca975:      928 passed | All checks passed!
```

`main` has 896 tests. Layer 1 adds none in Python, layer 2 adds 7 and layer 3 adds 25.

---

## 3. Decisions I made and why

1. **The load replaces two tables and not eight.** The brief's first version said the load still swaps every table. A full load writes a second copy of every table first, and 6.5 GB did not fit in 5.8 GB of free disk with the app running on the same database. The cost is a second way to run the loader, with tests of its own. The full load is unchanged apart from the three columns.
2. **The baseline is `main`'s score and not leg G3's report.** The two differ by three notes, and check 1 of "Results" shows why. Using leg G3's numbers would have counted pull request 56's gain as this leg's.
3. **The place key is `city_key()` and no new function folds Saint.** Pull request 56 had built the fold after the brief was written. One function means the principal city and a registration's place cannot drift apart.
4. **A second field says whether the county or the city agreed.** The brief asked for `trade_place_agrees`. The card needs to know which of the two sentences to show, and working that out again in the page code would have compared places in two files. `trade_place_by_county` carries it.
5. **A trade name qualifies for the synthetic notes when at least five registrations hold exactly that simplified name.** Andres's words are "shared by at least five registrations". A looser reading, a name that begins with the brand, would have needed a list of brands.
6. **The writers were handed the registration's own county and mailing city.** That is what makes the notes the kind this leg is aimed at, and it is also why their score is a ceiling. A note that names the company's principal city, or a neighborhood, is not in the set.
7. **The split is by the draw's order, with one registration for a trade name.** No brand is on both sides, so nothing learned from a development note is about a held-out brand.
8. **The review's fix was made after the held-out score had been read, and both scores are reported.** The fix follows the finding's reason, which is rule P6's own: a place on a name that lacks a typed word says nothing about the name typed. It was not chosen by looking at any note.
9. **The card's words were not changed against the review.** They are the brief's and the working rule of an open decision that Andres asked to be kept as written. The finding and a sentence that claims less are in row Q106.
10. **Layer 2's branch was rebuilt before the push** so that the refactor of the check's text is a commit of its own, as the reviewer asked. The files at its tip were the same before and after the rebuild.
11. **Faults were planted in a scratch copy for the Python tests, and in the worktree for the dbt unit test.** A dbt unit test needs the project around it. A reviewer saw one of those edits in passing, and check 2 shows the mart was not built from it. A scratch copy of the dbt project would have been cleaner.

---

## 4. What I couldn't verify

### Not verified

**The whole leg**

- 🔴 **Every score but the checked cases' is on notes a model wrote.** Real notes will score lower. The 400 notes of this leg were written by a model that was handed the very county and city the search compares, so their count is what the rule can do at best.
- 🔴 **Nobody checked a single synthetic case or draft case.** Each expected company is what the register says. The 14 checked cases are the only ones Andres confirmed.
- 🔴 **The note the leg exists for does not work on a live page.** `chick fil a saint johns` returns no city from the extraction step, so the rule does not apply (check 9, question Q108). What a contractor sees for that note is unchanged by this leg.
- 🟡 **The extraction is not repeatable.** Each of the 400 notes and of the 11 draft notes was extracted once. A second call can read a note another way.
- 🟡 **The notes were written by four subagents on "sonnet", the name the tool takes.** I did not confirm from a log that this was Sonnet 5.5.
- 🟡 **The cost is tokens times the list price, not a bill.** The token counts are the API's own, and the prices are those leg G2 read on Anthropic's pricing page on Dec 11, 2026: $0.10 and $0.50 for a million tokens read and written on Haiku 5.5.
- 🟡 **The p95 times are single runs on a Mac that was doing other work,** and two runs of the same code differ by more than the before and the after.
- 🟡 **Nobody reviewed the scratch code:** the gate's two scripts, the draw, the script that joins the notes, the extraction driver, the script of checks 8 and 9, the fault scripts and the short queries behind the counts. None is committed.
- 🟡 **The running app was not restarted and was not searched through its own page.** It needs an access code that this run did not read. What was shown is that its process is the same, that it answers, and that its own code's two queries run against the new tables.
- 🟡 **The running app serves the main checkout at `5a4239b`, which is 150 commits behind `main`.** It does not have prompt v5 or anything else merged since leg F2. This leg did not change that, because it was told not to switch the main checkout's branch.
- 🟡 **The free disk space is two readings of `df`,** 5.8Gi when the leg began and 5.9Gi just before the load.
- 🟡 **The Snowflake credits are the resource monitor's reading,** 0.00 before the first build, 0.18 after the builds and the export, and 0.21 at the end of the leg. The monitor's month began on Dec 12.
- **Registrations expire on December 31.** 60,084 searchable trade names leave the search when 2026 ends (question Q81), and the scores here will move then for a reason that is not the search.

**Pull request 1, the mart**

- 🟡 **Nothing tests that a blank county or city becomes NULL in staging.** The review marked it Pre-existing: staging has no unit test, and the new unit test feeds a NULL. The mart's real rows show no empty text, counted in Postgres.
- 🟡 **Rule P3 reads the state as exactly `FL`.** No row writes it in another case today, and no test pins what would happen if one did.
- 🟡 **The generic test on the zip code was never seen to fail as a dbt test.** Its query returned the four bad values of six typed in by hand (check 2). Rule P2 itself was seen to fail in the unit test.
- The faults of check 2 were planted in the worktree's model and not in a scratch copy.
- No reviewer read the last fix to this pull request's description, which puts the words "from `pipeline/`" back into the revert step.

**Pull request 2, the export and the load**

- 🟡 **The zip code's CHECK was run in Postgres by hand and not by a test.** The offline test takes the pattern out of the CHECK and runs it in Python.
- 🟡 **A full load was not run with the twelve columns,** because it does not fit on the disk. Its code path differs from before only through the column list and the CHECK, which the tests cover.
- **Reverting leaves three columns in Postgres** until the next full load.
- **The description's list of what stops the new load is not complete.** It leaves out a missing or incomplete counts file, which stops the load too. The fix-only check found it, and it was left so that no unreviewed sentence was added.

**Pull request 3, the search**

- **An Important finding was closed with a reason and not fixed:** the card's words "which is the place you gave" say more than the comparison of two names when a town has the name of a county it does not lie in. The words are the brief's. Row Q106 holds the finding, the counts and a sentence that claims less. A later round read the row.
- 🟡 **The example behind that finding, the town of Hernando in Citrus County, is the reviewer's own knowledge** and was not checked in the repo.
- 🟡 **Question Q109 was not counted on real data.** The review showed it with invented companies.
- 🟡 **The trade-name step still keeps the 200 nearest registrations.** Two trade names have more than 200 active registrations, and for them the registration meant may not be among the 200, so its place is never read.
- 🟡 **How often a contractor names a registration's county or mailing city is not known.** Nothing here measures it.
- **The review's fix changed the search after the held-out notes had been scored once.** Both scores are in "Results".
- **The description says tests caught 32 planted faults.** 32 were planted and every one was caught, as check 12 says. The fix-only check found the dropped word, and it was left so that no unreviewed sentence was added.

**Pull request 4, this report**

- The rows of `docs/review_log.csv` are written with branch names, and one last commit replaces each with its number once the stack is open. No reviewer reads that commit.
- The results of the last review round were written into this report and into the rows of the review log after that round, in a commit no reviewer read.

### The review

Every review ran on Opus 5.5 with the `reviewer` subagent, in a fresh context, against the branch below.

**The brief (pull request 43, outside the stack).** High. Its three rounds and its fix-only check ran on Dec 10. The update of Dec 13 was read by one fresh reviewer, on the diff of the update alone: 1 Important and 3 Nit, all fixed, as check 1 says. A fix-only check that finds an Important problem stops a pull request. This one was not stopped, on Andres's instruction of Dec 13 not to stop for a wording finding in a document and to take the reading that claims less. No reviewer read the fixes.

**Pull request 1, the mart.** High, Deep.

- Round 1, three reviewers in parallel. The hunt for a wrong value beside a company found nothing. The hunt for a person's data past staging and the hunt for a test that cannot fail each found the same Nit: no input row of the new unit test gave the registration's street lines a value, so a change that filled a blank city from a street line would have passed. Fixed: two rows now hold a text in those fields that is not an address, and the test failed on exactly that change.
- One Pre-existing finding, not fixed: nothing tests that a blank county or city becomes NULL in staging. It is in the list above.
- Totals of round 1: 0 Important, 1 Nit, 1 Pre-existing.
- Round 2, one reviewer on the fix, the description, the planned title and this report: 2 Important and 1 Nit, all in words and all fixed. The description said Andres decided that the county and the mailing address should reach the search, where his answer to question Q88 names the county, the city and the zip code, which is the line this pull request holds. This report's list left out that the generic test on the zip code was never seen to fail. And the description gave "leg F3" no plain meaning.
- Round 3, one reviewer on the changed sentences: 0 Important and 2 Nit, both fixed. This report gave a reason for not making the generic test fail that was not true, because the test could have been pointed at the staging view for one run, so the reason is gone and the item stays in the list above. And two sentences of the description had lost their reasons when words were cut.
- The fix-only check, one fresh reviewer on the sentences changed after round 3: 0 Important and 1 Nit. The revert step had lost the words "from `pipeline/`", without which its command fails. They are back, and no reviewer read that last fix, which the description says.
- Totals: 2 Important, 5 Nit and 1 Pre-existing in three rounds and the check.

**Pull request 2, the export and the load.** Medium, Standard.

- Round 1, one reviewer: 0 Important and 3 Nit, all fixed. The failure test of the new load lacked the case that only the fourth number of the check can stop. Nothing tested the line that chooses between the two loads, and turning it around would run the full load the flag exists to avoid. And one commit mixed a refactor with the new way to run, against `CLAUDE.md` rule 5, so the branch was rebuilt with the refactor as a commit of its own.
- The security pass read the same diff: 0 findings. The function that puts a table's name into the check's text is called twice, both times with the module's own text. The flag is a boolean. Script 27 grants nothing, alters nothing and exports the twelve columns.
- Round 2, one reviewer on the rebuilt branch, the new tests, the description, the planned title and this report: 0 Important and 3 Nit, all in the description and all fixed. It said the new load touches no other table, where it reads `company_search` for its check. It left "brief", "draft cases" and the tables' "identities" without a plain meaning. And it gave the free disk as 5.8 GB where check 4 prints 5.9Gi. The reviewer confirmed that the rebuild changed nothing in the branch's own diff, and that the two new tests fail on the two faults.
- Round 3, one reviewer on the changed sentences: 0 Important and 2 Nit, both fixed. The description's shortened list of what stops the new load pointed at the company check alone, and this report's list still called the free disk one reading.
- The fix-only check, one fresh reviewer on the sentences changed after round 3: 0 Important and 1 Nit, left as it is. The description's list of what stops the new load leaves out a missing or incomplete counts file. Rewording it once more would have added a sentence no reviewer read, so it is in the list above.
- Totals: 0 Important and 9 Nit in three rounds and the check, with 0 findings from the security pass.

**Pull request 3, the search.** High, Deep, with the hunts the Florida brief gave the Phase D legs.

- Round 1, three reviewers in parallel and a security pass: 2 Important and 2 Nit.
- Important, fixed. The choice of the trade name a company carries put the place before the similarity for every name, also for one that lacks a typed word. Rule P6 gives such a name's place no weight in the order, so a company found through near names could carry its less similar one and stand below a company it stood above. The place now counts in the choice only for a name that holds every typed word, and a test holds the reviewer's case.
- Important, closed with a reason and not fixed. The card's words "which is the place you gave" say that the registration's county is the place the contractor meant, where the code has compared two names. A town can have the name of a county it does not lie in. The words are the brief's and the working rule of open decision 2, which Andres asked to be kept as written, so they stand, and row Q106 holds the finding, the counts and a sentence that claims less.
- Nit, uncertain, not changed: when a company's principal city already agrees, rule P7 can make it carry a less similar name and stand lower. It follows from the brief's rule and is question Q109.
- Nit, fixed: the card's test on the web page passed with the rule switched off, because the company that agreed was also first by its registered name. The registration now belongs to the company that is second without the place.
- The security pass: 0 findings. Every typed value still travels as a parameter, the page escapes the county and the city, and nothing typed is logged or stored.
- Round 2, one reviewer on the fixes, the description, the planned title and this report: 1 Important and 2 Nit, all fixed. Important: row Q106's working rule, the two sentences as written, and its recommendation, a county sentence that claims less, had come apart, and the rules tell a later run to follow a recommendation Andres has not answered. The row now says the sentences change only on his answer. Nit: the description left "leg F3", "leg G3" and "held-out" without a plain meaning, and the counts in row Q106 were in no check, which check 13 now holds. The reviewer confirmed the ranking fix, that the web test's order check can now fail, and that closing the wording finding with a reason is allowed and is named in the list above.
- Round 3, one reviewer on the commit that changed row Q106 and on the changed sentences: 0 Important and 1 Nit, fixed. The description's first decision had lost its reason when words were cut. The reviewer confirmed that the row can no longer be read as leave to reword the card's sentences without Andres's answer.
- The fix-only check, one fresh reviewer on the sentences changed after round 3: 0 Important and 1 Nit, left as it is. The description says tests caught 32 planted faults, where 32 were planted and every one was caught. It is in the list above.
- Totals: 3 Important and 6 Nit in three rounds and the check, with 0 findings from the security pass. Two of the three Important findings are fixed and one is closed with a reason.

**Pull request 4, this report.** Low, Quick.

- One pass read this report's branch, its rows and its description: 2 Important and 1 Nit, all fixed. The row of pull request 2 said the new load touches no other table, the very sentence the review of that pull request had corrected. This pull request's row said all 14 checks have pasted output, where 10 have. And the description did not say what the title's numbers count. No reviewer read those fixes, or the results that this section and the rows now hold for the last round and the checks.

**The separate pull request for the title rule (59, outside the stack).** High. Three rounds and a fix-only check: 7 Important and 12 Nit, all fixed, and the check found 0 Important. Its history is in its own row of `docs/review_log.csv`.

---

## 5. Credits used

| What | Used | Limit |
|---|---|---|
| Snowflake credits, by the resource monitor `DATUM_MONTHLY`: 0.00 before the first build and 0.21 at the end of the leg | 0.21 | 2 |
| Live Haiku calls: 400 synthetic notes, 11 draft cases and 4 through the app's path | 415 | 2,500 |
| API spend 🟡: the 400 calls are 461,613 tokens read and 59,860 written, which is $0.076 at the list price, and the other 15 are under a cent | about $0.08 | $3 |

The Snowflake credits went to two builds of the mart, script 27, seven runs of a unit test, and the counts. The four note writers and the reviewers ran inside the Claude Code plan and were not billed by the call.

---

## 6. Open decisions for Andres

Each is in `docs/open_questions.md` with its working rule.

1. **Should the extraction step also return a zip code (Q105)?** Not in this leg. The zip code is in Postgres and waits. I recommend a leg of its own, because a new prompt has to pass the gate by itself.
2. **Are the two card sentences the right words (Q106)?** They stand as the brief wrote them, and they change only on Andres's answer: no later run rewords them on the strength of a recommendation. The review found that "which is the place you gave" claims more than the code compares when a town has a county's name. I recommend "that registration names {county} as its county, which is the same name as the place you gave" for the county, and the mailing city's sentence as it is.
3. **Should ST and SAINT be one word for a registration's place (Q107)?** Yes is the working rule, with the fold question Q41 already uses. I recommend keeping it, and leaving FORT and FT, and MOUNT and MT, for later.
4. **What should happen when the extraction step leaves the place inside the business name (Q108)?** Nothing more is built. This is most of what the leg's notes still miss, and it is why the note the leg exists for finds nothing. I recommend a leg that makes the search look for a registration's county or city among the last words of the typed name, in plain code, with its own gate.
5. **Which trade name should a company carry when its principal city already agrees (Q109)?** Rule P7 as written. I recommend leaving it until a real search shows it.
6. **The Florida brief does not hold the title rule (Q104).** That question travels with the separate pull request that records the rule.

---

## Follow-ups

- **Pull request 59 and this stack's closing pull request both add rows at the end of `docs/review_log.csv`.** Whichever merges second shows a conflict in that one file, and the fix is to keep both sides, row 59 first. A test merge showed it. The other pull requests merge cleanly with one another.
- **The running app is 150 commits behind `main`.** If the Dec 15 launch is meant to show prompt v5, the main checkout has to be brought up to date and the app restarted, which this leg was told not to do.
- **A full load needs about 6.5 GB of free disk.** The next snapshot of the company register will need one.
- **Script 26 must not be run for a load any more.** Its file is refused, and its header does not say so, because a numbered script is not edited.
- **The 11 new draft cases** wait for Andres's check in `evals/draft_cases.csv`.
- **`README.md`, `PROGRESS.md` and the study notes** do not know leg F3 yet.
