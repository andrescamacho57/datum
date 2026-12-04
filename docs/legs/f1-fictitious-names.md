# Leg F1: the fictitious-name register, raw to a mart

Branch `leg/f1-fictitious-names` (from `origin/main` at `419ca99`) · run on Dec 3 and 4, 2026 · risk tier **High** · status: **built, with every check passing, and reviewed in three rounds and a fix-only check that found no Important problem**

A fictitious name is a name a business trades under that is not its registered name. Most people call it a trade name or a DBA ("doing business as"). On Dec 2, 2026 Andres searched for `chic fil a durbin` and Datum offered the brand's head office, because the shop is run by a company whose registered name does not hold the brand (question Q66 in `docs/open_questions.md`). The state keeps a register that ties a trade name to its owners. This leg loads that register and builds one table, `company_trade_names`, that says which company is registered to trade under which name. The brief is `docs/prompts/fictitious_names.md`. Leg F2 makes the search read the table. Nothing a contractor sees changes in this leg.

**The short version**

- **The register is loaded, and every file's rows equal the lines counted on disk.** 2 snapshot files and 112 daily files, 2,001,336 lines in all, with a measured fetch time for each of the 114 files.
- **The file carries the owner's document number, and the link uses it.** 553,717 of the 554,444 company owners give one. A link is CONFIRMED when a company has that number and the owner's name agrees with that company's name. 503,825 company owners are CONFIRMED (90.9%), 43,214 are AMBIGUOUS and 6,075 are NO_MATCH. The other 1,330 are on registrations whose owners changed after the row we hold, and those registrations stop at staging.
- **477,635 rows reach the mart, one per company per registration: 472,531 registrations on 354,056 companies.** 477,157 rows are active and 478 were cancelled after the snapshot. Every one belongs to a registration whose owners are all companies.
- **359,303 owners are people, and none of them is past staging.** 267,760 registrations are owned only by people and have no row anywhere past staging. 1,260 registrations with a company owner are held at staging too, because their owners changed after the row we hold and the company may be the owner that left. 20,658 more registrations, which a company and a person own together, are left out of the mart whole, and so are 14 whose line shows fewer owners than the state counts. The mart reads no person's name.
- **The review found 9 Important problems in three rounds, and all 9 are fixed.** The worst was mine: an example registration number in four files belonged to a registration whose only owner is a person. The branch had not been pushed, so its commits were rewritten once and no commit holds the number. The one that changed the design most came in round 3: a rule that compared a trade name with a person co-owner's name let a name through in every round, so the mart now keeps a trade name only when every owner is a company. The review section, under section 4, has all 23 findings.
- **The register does hold what question Q66 asked for.** 130 registrations hold the brand of Q66 in their name, 108 of them reach the mart on 91 companies, and one of the 108 holds the brand followed by BARTRAM PARK, which is the street of the restaurant Andres meant. The register says that company is registered to trade under that name. It does not say the company runs the restaurant.
- 🔴 **Two readings of the brief are mine, and both link less.** A document number alone does not confirm a link: the owner's name must also agree (39,284 owners wait on this, question Q74). And ruling R2 is applied to a link by document number too (3,871 owners, question Q75).
- 🟡 **30 records of the snapshot are cut in pieces by a line break inside a field and go no further than raw** (21 registrations and 9 events, question Q76).
- The offline tests pass: **654**, of which 37 are new in this leg. dbt: 6 new models and 3 unit tests, and every test in the builds of checks 5 and 6 passes (33 of 33 and 60 of 60).
- **Credits used: about 0.77 🟡 of the 0.84 that legs F1 and F2 used together.** The 0.84 is measured.

**What is left for Andres**

1. Six open decisions, Q74 to Q79, each with a working rule that is followed until he answers. They are in section 6.
2. The one registration that holds the brand and BARTRAM PARK is his to check before it becomes a test case (rule S1 of the Florida brief: a case enters the test set only when Andres has checked it).

---

## 1. What I built

### The picture

```
state's file server (SFTP, public login)
   ficdata.zip, ficevt.zip, 112 daily files
        │  src/datum/sunbiz_fic.py: fetch, unpack, count line lengths, write a manifest row per file
        ▼
datum.raw.sunbiz_fic_filings   datum.raw.sunbiz_fic_events      (scripts 24 and 25)
        │                              │
        ▼                              ▼
stg_sunbiz__fic_filings        stg_sunbiz__fic_events           staging: people may be here
stg_sunbiz__fic_owners  ◄── owners marked P stop here
        │
        ▼
int_fictitious_name_status     one row per registration with a company owner: status today, dates
        │                      ◄── a registration whose owners changed later stops before this table
        │
        ▼
int_fictitious_name_links      company owners only → CONFIRMED / AMBIGUOUS / NO_MATCH   (no names)
        │   CONFIRMED only
        ▼
company_trade_names            mart: company, trade name, registration number, status, dates, citation, fetch time
                               ◄── only registrations whose owners are all companies
```

### Each piece in plain English

| Piece | What it does |
|---|---|
| `src/datum/sunbiz_fic.py` | Opens one connection to the state's file server with the public login the state publishes. It fetches the two snapshot zips and unpacks them with the `unzip` program, then fetches every daily file dated on or after the snapshot, one after another with half a second between files. It writes one fetch-manifest row for every file that will be loaded (ruling R23, the rule that every downloaded file gets a row with its address, its fetch time in UTC, its size and its checksum). Then it counts line lengths: a daily file with any line of the wrong length is moved aside, and a snapshot may hold at most 1 wrong line in 1,000. It never prints what a line holds |
| `snowflake/24_fictitious_names_raw.sql` | Two stages and two raw tables, `datum.raw.sunbiz_fic_filings` and `datum.raw.sunbiz_fic_events`, each with the usual three columns (`line`, `source_file`, `loaded_at`), the two `COPY` statements, and three checks |
| `snowflake/25_fetch_manifest_sunbiz_fic.sql` | Loads the manifest again and checks that each of the 114 files has one row with a measured time |
| `stg_sunbiz__fic_filings` | One row per registration, cut by position. A registration sent twice keeps the row from the newer file. A line that is not 2,098 characters long is left out. A blank number or name becomes NULL, so that the `not_null` tests on them can fail |
| `stg_sunbiz__fic_owners` | One row per filled owner block (a line has room for ten). People are in this view, marked by `is_company = false`. It is the last layer where a person's row exists |
| `stg_sunbiz__fic_events` | One row per action on a registration: which registration, when, and one of seven codes. It cuts no name and no address out of the line |
| `int_fictitious_name_status` | One row per registration that has a company among its owners and whose owners have not changed since the row we hold (540,057 of the 809,077). A registration owned only by people has no row, and neither has one with an owner added, removed or changed in a later daily file. The status is the state's letter in words, or `cancelled` when a cancellation was filed after the row we hold. Impossible dates become unknown |
| `int_fictitious_name_links` | Reads only owners the state marks `C` (company). The seven columns are the ones every link model has. The rule is in section 3 |
| `company_trade_names` | The mart. One row per company per registration it owns on a CONFIRMED link, with the nine columns the brief lists. A registration is in it only when every one of its owners is a company and the state counts no owner beyond the ones its line shows |
| `tests/fixtures/sunbiz_fic/` | Two small files in the state's layout in which every name, number and address is invented, with a README. `tests/test_fixture_privacy.py` now knows the layout and fails on a real-shaped value |

### Changes to things that already existed

Section 3 of the Florida brief says to add and never to change. Each of these is an addition to an existing file, and I list them because a reviewer should see them.

| File | What was added | Why |
|---|---|---|
| `src/datum/manifest.py` | `sunbiz_fic` in `SOURCES` | A manifest row cannot be written for a source the list does not name |
| `pipeline/models/staging/_datum__models.yml` | `sunbiz_fic` in the accepted values of the manifest's source | The same list, on the dbt side |
| `pipeline/tests/assert_every_raw_file_has_a_fetch_manifest_row.sql` | The two new raw tables | So that a fictitious-name file loaded without a manifest row fails the build |
| `pipeline/tests/assert_source_coverage_dates_claim_no_more_than_the_data.sql` | One line that leaves the source `sunbiz_fic` out, by name | 🟡 This is a guardrail made narrower, and I say so. The test demands that every source in the manifest is a row of `source_coverage`, the mart behind a report's "checked" and "not checked" lists. A trade name is not a flag, the report does not show it, and adding a row would put a second "fictitious names" line on every report. Any other new source still fails the test |
| `pipeline/tests/assert_link_rows_are_consistent.sql`, `assert_no_confirmed_link_before_company_filed.sql` | The new link model, as a fifth branch | The same promises, checked on the new model |
| `pipeline/tests/assert_no_name_columns_past_staging.sql` | One exception, `COMPANY_TRADE_NAMES.TRADE_NAME`, with its reason, and three `depends_on` lines | The brief names the column. Every other column of the mart is still checked |
| `pipeline/seeds/search_page_sources.csv`, `_seeds.yml` | The row `sunbiz_fic` | The approved search page for a trade name's citation (ruling R9, applied by the brief) |
| `pipeline/dbt_project.yml` | Two variables: the snapshot date and the search page address | One place for each |
| `pipeline/models/staging/_sunbiz__sources.yml` | The two raw tables | dbt has to know them |
| `docs/access/sunbiz.md`, `docs/open_questions.md` | A new section; Q74 to Q79, and a note under Q66 | The brief asks for both |

Nothing existing was dropped or altered in Snowflake. The existing tests listed above are the only existing files this leg edits. New objects: 2 stages and 2 tables in `datum.raw`, 3 views in `DEV_STAGING`, 2 tables in `DEV_INTERMEDIATE`, 1 table in `DEV_MARTS`, and one more row in the seed table `DEV_REFERENCE.SEARCH_PAGE_SOURCES`.

## 2. Checks

### Check 1: files fetched, and the lines counted on disk

Four connections were made to the state's file server on Dec 3, 2026: two that only listed folders, one that fetched the 2 zips, the state's readme and the 112 daily files, and one that fetched the two daily files of 2026-10-02 for check 4, which were not loaded.

`python src/datum/sunbiz_fic.py inspect` (it reads the files on disk and makes no connection)

```
snapshot filings: FICFILE.TXT has 789954 lines, 789900 of them 2098 characters and 54 of another length
snapshot events: FICEVT.TXT has 1180318 lines, 1180290 of them 762 characters and 28 of another length
file date      filings   events
2026-10-03         192       46
2026-10-04         128       91
2026-10-05         439      179
   ... 50 more dates ...
2026-11-30         613      594
2026-12-01         570      706
2026-12-02         482      624
total            19178    11886
OK    112 daily files on 56 days, every line the documented length filings 2098, events 762
0 file(s) failed inspection
```

There is a daily file of each kind for every calendar day from 2026-10-03 to 2026-12-02 except five: Nov 25 to Nov 29, the days around Thanksgiving. 🟡 I can't tell a day with nothing filed from a day the state skipped. The file of Nov 30 is the largest of the period, which fits a catch-up.

### Check 2: rows loaded against each file's own count

A fixed-width file carries no total of its own, so its count is its number of lines, measured on disk in check 1.

`snow sql -c datum -f snowflake/24_fictitious_names_raw.sql`, CHECK 1

```
| KIND    | FILE_KIND | FILES | ROWS_LOADED | LINES_DOCUMENTED_LENGTH | LINES_ANOTHER_LENGTH | BLANK_LINES |
| filings | snapshot  | 1     | 789954      | 789900                  | 54                   | 0           |
| filings | daily     | 56    | 19178       | 19178                   | 0                    | 0           |
| events  | snapshot  | 1     | 1180318     | 1180290                 | 28                   | 0           |
| events  | daily     | 56    | 11886       | 11886                   | 0                    | 0           |
```

| File | Lines on disk | Rows in raw |
|---|---|---|
| `FICFILE.TXT` | 789,954 | 789,954 |
| 56 daily registration files | 19,178 | 19,178 |
| `FICEVT.TXT` | 1,180,318 | 1,180,318 |
| 56 daily event files | 11,886 | 11,886 |

The last column of that output was named `BLANK_LINES` when it ran. It counts lines that loaded as NULL, and the script now calls it `null_lines`, because an empty piece of a cut record loads as an empty line and is one of the lines of another length. CHECK 2 of the same script gave one row per date, and every one of the 56 dates has the rows that check 1 printed, 2 files and 0 lines of the wrong length (added up: 19,178 and 11,886).

### Check 3: every file has a manifest row with a measured fetch time

`snow sql -c datum -f snowflake/25_fetch_manifest_sunbiz_fic.sql`

```
| MANIFEST_FILES | FILES_IN_RAW | MANIFEST_FILES_NOT_IN_RAW | RAW_FILES_WITHOUT_MANIFEST_ROW | APPROXIMATE_FETCH_TIME |
| 114            | 114          | 0                         | 0                              | 0                      |
| FILES | FETCHED_AFTER_LOADED | OTHER_ADDRESS | FIRST_FETCH_UTC     | LAST_FETCH_UTC      |
| 114   | 0                    | 0             | 2026-12-03 20:41:49 | 2026-12-03 20:44:46 |
```

### Check 4: the edge between the snapshot and the first daily file

The snapshot zip was written on 2026-10-03, and the dailies loaded start that day. Two things had to be true for nothing to be missed or doubled.

- No registration of a loaded daily file is in the snapshot. Script 24, CHECK 3: `DAILY_REGISTRATIONS 19177, ALSO_IN_SNAPSHOT 0`.
- Everything in the last daily before the snapshot is in the snapshot. I fetched the two daily files of 2026-10-02 once, into a scratch folder, and compared them on disk: all 448 registrations of that day's file are in the snapshot, and none of the 28 registrations that day's events cancelled is. Those two files were not loaded and have no manifest row.

So the snapshot is the register as it stood at the end of 2026-10-02 ✅.

### Check 5: staging

`cd pipeline && dbt build --select stg_sunbiz__fic_filings stg_sunbiz__fic_owners stg_sunbiz__fic_events stg_datum__fetch_manifest`

```
 Succeeded model DEV_staging.stg_sunbiz__fic_filings (view)
 Succeeded model DEV_staging.stg_sunbiz__fic_events (view)
 Succeeded model DEV_staging.stg_datum__fetch_manifest (view)
 Succeeded model DEV_staging.stg_sunbiz__fic_owners (view)
    Passed test  not_null_stg_sunbiz__fic_filings_registration_number
    Passed test  unique_stg_sunbiz__fic_filings_registration_number
    Passed test  accepted_values_stg_sunbiz__fic_filings_status_code__A__C__E
    Passed test  accepted_values_stg_sunbiz__fic_owners_owner_name_format__C__P
    Passed test  accepted_values_stg_sunbiz__fic_events_action_code__REN__CAN__CHF__CHO__ADD__DEL__AME
    Passed test  assert_fic_owners_one_row_per_block
    Passed test  assert_every_raw_file_has_a_fetch_manifest_row
    Passed test  assert_source_coverage_dates_claim_no_more_than_the_data
    ... (21 more passing tests, left out here)
Finished 'build' successfully for target 'dev' [23.2s]
Summary: 33 total | 33 success
```

The three tests the brief names are in that list: `not_null` and `unique` on the registration number, and accepted values on the status.

| Count in staging | Number |
|---|---|
| Registrations (789,900 from the snapshot and 19,177 from daily files) | 809,077 |
| Registrations with status `A` | 809,077 |
| Owner rows | 913,747 |
| Owner rows the state marks `C`, a company | 554,444 |
| Owner rows the state marks `P`, a person | 359,303 |
| Owner rows with neither mark | 0 |
| Event rows (11,886 of them from daily files) | 1,192,176 |

### Check 6: the link model, and link counts by status

`cd pipeline && dbt build --select stg_sunbiz__fic_filings stg_sunbiz__fic_owners stg_sunbiz__fic_events int_fictitious_name_status int_fictitious_name_links company_trade_names` plus the test `assert_every_fictitious_name_file_reached_staging_whole` (the build after the fixes of review round 3, which also rebuilt the three staging views)

```
    Passed unit_test DEV_intermediate_dbt_test__audit.fictitious_name_status_reads_only_later_events
    Passed unit_test DEV_intermediate_dbt_test__audit.fictitious_name_links_use_the_document_number_and_check_the_name
    Passed unit_test DEV_marts_dbt_test__audit.trade_names_reach_the_mart_only_when_every_owner_is_a_company
    Passed test  assert_fic_owners_one_row_per_block
    Passed test  assert_no_confirmed_link_before_company_filed
    Passed test  assert_link_rows_are_consistent
    Passed test  assert_trade_names_one_row_per_company_and_registration
    Passed test  assert_trade_names_cite_the_approved_search_page
    Passed test  assert_every_trade_name_traces_to_a_confirmed_link
    Passed test  assert_no_name_columns_past_staging
    Passed test  assert_no_person_only_registration_past_staging
    Passed test  assert_no_registration_with_changed_owners_past_staging
    Passed test  assert_every_fictitious_name_file_reached_staging_whole
    Passed test  assert_trade_names_never_hold_a_person
    ... (40 more passing tests, left out here: the column tests of the six models)
Finished 'build' successfully for target 'dev' [1m 12s]
Processed: 6 models | 51 tests | 3 unit tests
Summary: 60 total | 60 success
```

An earlier build of the seed with the mart, `dbt build --select search_page_sources company_trade_names`, loaded the seed's new row and passed the seed's 6 column tests and the three older citation tests that read it (`assert_shown_flags_cite_an_approved_search_page`, `assert_possible_matches_cite_an_approved_search_page` and `assert_company_search_cites_the_approved_search_page`).

The tests the brief names are all in that list: the privacy rule as single-file tests (`assert_no_name_columns_past_staging`, `assert_trade_names_never_hold_a_person`, `assert_no_person_only_registration_past_staging` and `assert_no_registration_with_changed_owners_past_staging`), `relationships` from the mart to `company_search` (among the column tests), and `assert_every_trade_name_traces_to_a_confirmed_link`.

**Link counts by status**, counted per company owner. Counts only.

| Status | Reason | Company owners |
|---|---|---|
| CONFIRMED | `document_number`: a company has the owner's number, and the names agree | 503,818 |
| CONFIRMED | `name_zip`: the owner gave no number, and the name and ZIP code rule of ruling R1 confirmed it | 7 |
| AMBIGUOUS | `owner_name_differs`: a company has the number, under another name | 39,284 |
| AMBIGUOUS | `before_company_filed`: the registration was filed before the company was (ruling R2) | 3,871 |
| AMBIGUOUS | `date_unknown`: the filed date or the company's date cannot be read | 45 |
| AMBIGUOUS | `zip_differs` and `several_companies_same_zip`: no number, and the name rule could not single out one company | 14 |
| AMBIGUOUS | `owner_name_cut_short`: no number, and a name of 54 characters or more, which may have been cut off by its 55-character field | 0 |
| NO_MATCH | `owner_number_not_in_register`: no company we hold has that number | 5,372 |
| NO_MATCH | `no_company_with_this_match_key`: no number, and no company with that name | 703 |
| | **Company owners in the link model** | **553,114** |
| No row | The registration's owners changed after the row we hold, so it stops at staging (1,260 registrations) | 1,330 |
| | **All company owners in staging** | **554,444** |

| Status | Company owners | Share of the 554,444 |
|---|---|---|
| CONFIRMED | 503,825 | 90.9% |
| AMBIGUOUS | 43,214 | 7.8% |
| NO_MATCH | 6,075 | 1.1% |
| Not read: the owners changed later | 1,330 | 0.2% |

Before review round 2 the 1,330 were in the link model: 1,179 of them as AMBIGUOUS with the reason `owners_changed_since`, and the rest under the reason they would have had anyway.

**What the unit tests prove.** A unit test runs a model's SQL on a few made-up rows written in the test file and compares the result with the rows we expect. Every name in them is invented.

- `fictitious_name_links_use_the_document_number_and_check_the_name`: nineteen owners, one per branch. A number with an agreeing name is CONFIRMED. A name that agrees only on the looser key (a leading THE, `&` and COMPANY) is CONFIRMED. A number under another name is AMBIGUOUS. A number no company has is NO_MATCH, even though a company with the owner's exact name sits at the same ZIP code. A registration older than the company and an unknown date are each AMBIGUOUS. A person gets no row at all, and neither do two owners of registrations the status model left out because their owners changed. An owner block with a number and no name is AMBIGUOUS. So is an owner named only `INC` whose number names a company with an empty key, and so are two owners with no number whose names may have been cut off: one of 55 characters, and one of 54, which is what a cut on a space leaves. An owner of 53 characters is still CONFIRMED by name and ZIP code, so the line sits exactly at 54.
- `fictitious_name_status_reads_only_later_events`: fifteen registrations. A cancellation in a daily file cancels a snapshot row. A cancellation published before a daily row does not. A registration with an owner changed, removed or added later, or with a later amendment, has no row, and an event of the same day as a daily row counts as later. An event inside the snapshot changes nothing. A renewal and a change of address change nothing. A cancellation whose date cannot be read still cancels. A registration owned only by a person has no row.
- `trade_names_reach_the_mart_only_when_every_owner_is_a_company`: eleven registrations, with the rows that must come out listed by hand. An AMBIGUOUS link gives no row. A registration with a person among its owners gives no row, whatever its trade name says, and neither does one with an owner block the state did not mark. A registration with more owners than its line shows gives no row: the more-than-ten mark, an owner count above the filled blocks, and a count that can't be read are one case each. Two companies that own one registration get a row each when both are CONFIRMED, and only the confirmed one when the other is not. No owner's name is among the inputs, because the model reads none.

### Check 7: what reaches the mart, and what was kept out

| | Number |
|---|---|
| Registrations with at least one CONFIRMED link | 493,204 |
| Left out: a person, or an owner the state did not mark, is among the owners | 20,658 |
| Left out: every owner shown is a company, and the state counts more owners than the line shows (12 with the more-than-ten mark and 2 without) | 14 |
| Left out: marked active with a cancellation date | 1 |
| **Registrations in the mart** | **472,531** |
| **Rows in the mart** (one per company per registration) | **477,635** |
| Companies in the mart | 354,056 |

| Status | Rows | Registrations | Companies |
|---|---|---|---|
| active | 477,157 | 472,057 | 353,837 |
| cancelled (a cancellation filed after the snapshot) | 478 | 474 | 398 |
| expired | 0 | 0 | 0 |

Every one of the 477,635 rows has a source address and a fetch time, and none of the fetch times is an estimate. All rows have a filed date, 1 has no readable expiration date, and on 23 active rows the expiration date has already passed.

**People who were kept out.** Counts only.

| | Number |
|---|---|
| Owners the state marks as a person | 359,303 |
| Registrations whose only owners are people, with no row in any table past staging | 267,760 |
| Registrations with a company owner whose owners changed after the row we hold, with no row in any table past staging | 1,260 |
| Registrations owned by a company and a person together | 23,749 |
| Of those, with a CONFIRMED company owner, and left out of the mart all the same | 20,658 |
| Registrations in the mart that have a person, or an unmarked owner, among their owners | 0 |

**Whose trade names they are.** 281,847 of the companies are active with the state and hold 391,181 of the rows. 72,209 are inactive and hold 86,454 rows, of which 86,395 are active registrations: the register lists an active trade name for a company the state marks inactive. 288,009 companies have one trade name, 63,182 have two to five, 2,792 have six to fifty, and 73 have more than fifty (the largest has 870).

### Check 8: each new test fails on the input it was written for

For each new single-file test I ran its own SQL with one bad row added to the mart inside the query. Nothing was written to a table. The first six rows are the run after review round 1, and the last five are the run after round 3, when three of the tests had been rewritten.

| Bad row added | Test | What it reported |
|---|---|---|
| A registration whose only owners are people, hung on a company | `assert_trade_names_never_hold_a_person` | Rule 1 and rule 2, one row each |
| The same row | `assert_no_person_only_registration_past_staging` | One row, naming the mart |
| An AMBIGUOUS link | `assert_every_trade_name_traces_to_a_confirmed_link` | "no CONFIRMED link behind this trade name" |
| The same AMBIGUOUS link | `assert_trade_names_never_hold_a_person` | Rule 1 |
| A row that cites another address | `assert_trade_names_cite_the_approved_search_page` | One row |
| The same row twice | `assert_trade_names_one_row_per_company_and_registration` | One row |
| The mart as it would be without its step 3: every CONFIRMED registration | `assert_trade_names_never_hold_a_person` | Rule 3 (an owner not marked as a company) on 20,658 registrations, and rule 4 (more owners than the line shows) on 15: exactly the ones the mart leaves out, one of which breaks both rules |
| The status model as it was before round 2: every registration with a company owner | `assert_no_registration_with_changed_owners_past_staging` | One row, naming the status model, for 1,260 registrations |
| One snapshot file taken out of raw inside the query | `assert_every_fictitious_name_file_reached_staging_whole` | Problem 1, one file |
| The two snapshot files treated as daily files | `assert_every_fictitious_name_file_reached_staging_whole` | Problem 2, two files with 82 lines of another length, which are the 54 and 28 pieces of check 1 |

In rounds 1 and 2 the privacy test also had a rule that compared words of a person co-owner's name with the trade name. Round 3 replaced that rule, in the mart and in the test, with the owner marks alone, so those cases are gone. `assert_no_name_columns_past_staging` failed for real during the build, on a yes-or-no column I had called `owners_changed_since`, because it refuses any column past staging with OWNER in its name. I renamed the column `roster_changed_since` and left that test as strict as it was. Review round 2 then took the column out altogether, with the registrations it marked.

### Check 9: what the register says about question Q66

Counts, and one description. No owner is named.

| | Number |
|---|---|
| Registrations whose name holds the brand of question Q66 | 130 |
| Their owners: companies CONFIRMED by document number | 109 |
| Their owners: people | 15 |
| Their owners: companies whose link is AMBIGUOUS (name differs 4, older than the company 2) | 6 |
| Their owners: a company whose number we don't hold | 1 |
| Rows in the mart, all active, on 91 companies (one of the 109 has a person among its owners and is left out) | 108 |
| Of those, the name also holds DURBIN | 0 |
| Of those, the name also holds BARTRAM | 1 |

The one row holds the brand followed by BARTRAM PARK. It was filed on 2026-08-31, expires on 2031-12-31, and its owner is an active Florida corporation formed in 2015, CONFIRMED by document number.

### Check 10: the offline tests

```
$ pytest
654 passed in 6.07s
$ ruff check src tests
All checks passed!
```

`origin/main` has 617 tests. The 37 new ones are 26 in `tests/test_sunbiz_fic.py` and 11 new cases in `tests/test_fixture_privacy.py`.

## 3. Decisions I made and why

**The linking rule.** The brief says a trade name is linked "by the linking rules of rulings R1 to R4 and R29 to R30", and "if the file carries the owner's document number, use it and say so". The file carries it for 99.9% of company owners. This is what I built, in the order the model applies it.

| Step | Question | Outcome |
|---|---|---|
| 0 | Does the state mark the owner `C`, a company? | No → the owner is never read. No row |
| 0b | Was an owner of the registration added, removed or changed after the row we hold? | Yes → the registration stops at staging. No row for any of its owners (1,330 company owners) |
| 1 | Did the owner give a document number? | No → the name and ZIP code rule of rulings R1, R2, R29 and R30, through the same macro the other four link models call (727 owners) |
| 2 | Does a company we hold have that document number? | No → **NO_MATCH**. The name is not tried: the record named its company by number, and a namesake found by name would be some other company |
| 3 | Does the owner's name agree with that company's name on the looser key of ruling R30? | No → **AMBIGUOUS** (`owner_name_differs`) |
| 4 | Ruling R2: was the registration filed before the company, or is a date unknown? | Yes → **AMBIGUOUS** |
| 5 | None of the above | **CONFIRMED**, `matched_on = document_number` |

**Three readings that lower the CONFIRMED count on purpose.** The brief says: when unclear, take the reading that shows a contractor less and claims less, write it down, and keep going.

| # | Reading | Why | What it costs, in counts |
|---|---|---|---|
| A1 🔴 | A document number alone does not confirm a link. The owner's name must agree too | Two fields of the state's own record then say the same thing. A mistyped number would hang a trade name on the wrong company, and a contractor typing that name would be shown it | 39,284 company owners (7.1%). For 1,004 the 55-character field cut the name short, for 2,034 one name begins the other, and 14,463 are within two characters. Question Q74 |
| A2 🟡 | Ruling R2 is applied to a link by document number as well | The brief lists R2 among the rules that bind this link | 3,871 owners. A registration can be older than its owner when the name passed from somebody else. Question Q75 |
| A3 | A registration whose owners changed after the row we hold goes no further than staging | The owner list is known to be out of date. The company on it may be the owner that was removed, and the owners left may all be people (review round 2) | 1,666 registrations, 1,260 of them with a company owner, and 1,330 company owners, 1,179 of whom would otherwise be CONFIRMED. Question Q78 |

**Other decisions**

| Decision | Why | Tradeoff |
|---|---|---|
| Raw holds every line the state sent, and staging keeps only lines of the documented length | Raw is the file as sent, so rows loaded equal the file's own line count exactly | 21 registrations and 9 events stop at raw. Question Q76 |
| The downloader allows a snapshot 1 wrong line in 1,000, and a daily file none | The snapshot's damage is known and small (1 line in 14,600), and a changed layout would break far more. A daily file is small enough to look at | A daily file with one cut record is set aside whole until somebody looks |
| An owner the state marks `P` is a person, whatever the name looks like | The state's mark decides. 233 such owners in the snapshot have a name with a legal-entity word | Those 233 are not linked |
| A registration owned by a company and a person is left out of the mart whole. So is one with more owners than its line shows | The brief keeps out a person's name. The first versions kept such a registration for its company unless the trade name held the person's name, judged by shared words, and each of the three review rounds found a name the rule let through. No rule on words was tight, and the brief says the most cautious reading wins. The mart now reads no person's name | 20,658 registrations with a confirmed company owner (4.2%), and 14 more. Question Q77 asks whether they should come back |
| The status model holds only registrations with a company owner | The brief says a registration whose only owner is a person never leaves raw and staging, and its number alone leads to that person. Review round 1 found the first version holding all 809,077 | The model is not a full list of registrations: 540,057 rows |
| A name link made on a name of 54 characters or more is not CONFIRMED | The owner field is 55 characters wide, so the name may be only the start of a longer one (review round 1). A cut that falls on a space leaves 54 characters once the name is trimmed (review round 2) | 0 links lowered today. 23 of the 727 owners with no number have such a name (5 of 54 characters and 18 of 55), and none of them was confirmed by name |
| The status repeats the state's letter, and only a later CAN event changes it. A passed expiration date does not make a registration expired | CLAUDE.md rule 3: never fill a gap with an inference | 23 rows in the mart are "active" with an expiration date in the past. The column `expiration_date` is there for the reader, and leg F2 decides what the search does with it |
| An active registration with a cancellation date is left out | The same caution as ruling R7 for the one active lien with a cancellation date | 5 registrations in all, 2 of them with a company owner, and 1 with a CONFIRMED link |
| The events view parses no name and no address | Nothing needs them, and the owner in an event can be a person | Owner events cannot be replayed without changing that view |
| The citation is the state's search landing page, `https://dos.fl.gov/sunbiz/search/`, with the registration number | The page that searches by registration number is on `dos.sunbiz.org`, whose robots file disallows every agent, and the brief says to point nothing at it | A reader has one more click to make. Question Q79, flagged and not decided |
| The snapshot's date is one project variable, `sunbiz_fic_snapshot_date` | Ruling R26 already asks for the hardcoded snapshot dates in five other staging models to go. This one is in one place | It still has to be changed by hand for the next snapshot |
| `matched_on` gains a third value, `document_number`, on this model only | It says truthfully how the link was made | The four older link models share one list of two values, and this model has its own list of three |
| The fetch time of a snapshot file is the moment its zip finished downloading | The zip is what was fetched, and the manifest row names the unpacked file, which is what raw names | One time for both, measured |
| The branch's commits were rewritten once, before anything was pushed | Review round 1 found a real registration number, of a registration whose only owner is a person, in four files of six commits. The brief's privacy rules say no commit may hold such a record, and they bind. Its writing rules say never to rewrite commit history. I set the second aside for this branch's own unpushed commits, because the other choice was to publish the number in the branch's history for good | A rule of the brief was set aside, and I say so here and in the Human review section. Nothing on `main` and nothing pushed was rewritten |
| `sunbiz_fic.py` reuses the connection of `sunbiz_flr.py` | The public login and the pinned server key stay in one place | The new module imports the older one |

## 4. What I couldn't verify, and open questions for Andres

### What I couldn't verify

1. 🔴 **No link was checked by eye against the state's search.** The counts say the rule ran. They do not say a CONFIRMED link is right. The hand check is Andres's, as it was for the 20 links of leg B3.
2. 🔴 **Whether the name check of reading A1 is the right rule.** It is my reading of the brief, and 39,284 owners wait on it.
3. 🟡 **What `REN` means.** The state's readme does not list the code. I read it as a renewal from the wording beside it in the file, "Add Renewal".
4. 🟡 **Whether a registration that was renewed since the snapshot shows its old expiration date.** I assume so, because a daily registrations file holds new registrations only, and 5,686 daily events are renewals. I did not compare one registration's dates before and after.
5. 🟡 **The five days with no daily file**, Nov 25 to Nov 29. A quiet holiday or a skipped day, I can't tell.
6. 🟡 **A trade name owned only by a company can still hold a person's name**, and the file has no mark to count such names by.
7. 🟡 **Why 5,372 owners in the link model give a number no company in our register has.** Some are free text, some are companies of another state, and some are companies formed after our company files were published on 2026-10-07. I did not count which.
8. 🟡 **The page on `dos.sunbiz.org` that searches by registration number was never opened**, so only its address is known, read off the state's own page.
9. 🟡 **One registration number that was in the repo before this leg has an owner I could not check, and it is still in the history of `main`.** `docs/access/sunbiz.md` has held two real registration numbers since a commit of Oct 13, 2026. One belongs to a registration owned by a company (its owner block is marked `C`). The other was a paging example and is not in the files we hold, so its owner is unknown. Review round 2 replaced that one with the invented number `G00000000000` in the two lines that held it, so the file on this branch no longer shows it. The older commits on `main` still do, and rewriting the history of `main` is not something this leg may do. A new test, `test_no_file_of_the_repo_holds_a_real_shaped_registration_number`, allows the company's number and the invented one, and fails on any other in any file git lists.
10. 🟡 **The terms question is unchanged.** The files come through the bulk channel under the one statement "for informational purposes". Whether that limits resale is still for a lawyer (`docs/access/sunbiz.md`).
11. 🟡 **How many of the 20,658 left-out trade names hold a person's name was never measured.** They are the registrations that a company and a person own together and whose company owner is CONFIRMED. The last rule on words judged 347 of them to hold the person's name, and three review rounds showed that rule missed some.
12. 🟡 **One new test was not shown to fail.** `assert_fic_owners_one_row_per_block` returns an owner block that appears twice. I ran the other seven new single-file tests with bad rows (check 8), and not this one.
13. 🟡 **Four commits were read by no reviewer.** They came after the fix-only check: the two fixes of its own findings (two invented numbers in a test, and one comment), one sentence of question Q66, and this report with the review log.

### Questions added to `docs/open_questions.md`

Q74 to Q79, and a note under Q66 saying what the register holds. They are listed in section 6.

### The review

**Tier High**, set by `REVIEW.md`: the change adds models under `pipeline/models/intermediate/` and `pipeline/models/marts/`, adds a seed row, edits `pipeline/dbt_project.yml` and saves a brief under `docs/prompts/`. The depth was Deep. Each round ran three `reviewer` subagents in parallel, one hunting a wrong link or status, one a person's data past staging, and one a test that cannot fail, and a fourth checked every finding against the code. Three rounds ran, which is the limit, and round 3 left fixes, so one fresh reviewer then read only those fixes.

After the checks, the review holds **9 Important findings, 9 Nits and 5 Pre-existing ones**. Every Important finding is fixed. None is left open.

**Round 1** read the whole change. The fourth agent confirmed 8 of 11 findings.

| # | Grade | Finding | Answer |
|---|---|---|---|
| 1 | Important | A real registration number, of a registration whose only owner is a person, was written as an example in three SQL comments and in the access notes | Fixed. The branch had not been pushed, so its commits were rewritten once with the invented number `G00000000000` in its place, and no commit holds the real one. A new test fails on any real-shaped number |
| 2 | Important | The mart left out a trade name only when it held EVERY word of a person co-owner's name, so a middle initial hid the name | Fixed in round 1 with a rule of two words, and replaced altogether in round 3 (finding 15) |
| 3 | Important | The status model held all 809,077 registrations, 267,760 of them owned only by people | Fixed. It holds only registrations with a company owner, and a new test checks every table past staging |
| 4 | Important | A blank number or name came out of staging as empty text, so the `not_null` tests on them could never fail | Fixed. A blank becomes NULL |
| 5 | Nit | A name link could be CONFIRMED on a name that fills its 55-character field and may be cut off | Fixed: such a link is AMBIGUOUS |
| 6 | Nit | Two empty name keys counted as two names that agree | Fixed: an empty key agrees with nothing |
| 7 | Nit | The test that nothing points at the site whose robots file disallows agents looked only at the addresses the module builds | Fixed: it reads every text in the module's source |
| 8 | Nit | One fixture-privacy case could pass on either half of its check | Fixed: one case for each half |

Three findings were not confirmed. One said a cancellation should be decided by the event and not by its date, and I applied it anyway. One asked for a different rule for "later", and I kept the rule and say why in the model. One repeated finding 2.

**Round 2** read the fixes of round 1. The fourth agent confirmed all 6 findings.

| # | Grade | Finding | Answer |
|---|---|---|---|
| 9 | Important | The cut-off check of finding 5 missed a name cut where the 55th character is a space: staging trims it to 54 | Fixed: the check starts at 54, with a unit case at 54 and, since round 3, one at 53 |
| 10 | Important | The new registration-number test read ten folders and eight kinds of file, and missed the study guides at the root, the hidden folders and numbers of ten digits | Fixed: it reads every file git lists, and a second test plants numbers and checks that they are found |
| 11 | Important | A registration stayed in the status and link models after an owner was added, removed or changed in a later daily file, though the company on the row we hold may be the owner that left | Fixed: such a registration stops at staging (1,260 registrations), and a new test checks it from staging |
| 12 | Nit | The same test passed when it read no file at all | Fixed: it checks that the list reaches the root and that at least 200 files were read |
| 13 | Nit | No unit case decided on the rule for JR and initials in a person's name | Fixed in round 2, and the rule itself was replaced in round 3 (finding 15) |
| 14 | Pre-existing | The access notes on `main` hold a real registration number whose owner nobody checked, as a paging example | The two lines now carry the invented number. The history of `main` still holds it (item 9 above) |

**Round 3** read the fixes of round 2. The fourth agent confirmed all 7 findings, and graded three of them Pre-existing because the lines they are about were written before round 1.

| # | Grade | Finding | Answer |
|---|---|---|---|
| 15 | Important | The mart's word rule still let a person's name through: a first initial with the family name, a first name with the family name's initial, or a family name with JR when the owner record has no JR | Fixed by dropping the rule on words. The mart leaves out every registration with an owner the state does not mark as a company (20,658 with a confirmed company owner), and reads no person's name. Question Q77 asks whether they should come back |
| 16 | Important | The registration-number search refused a number followed by a digit, and skipped any file with a zero byte | Fixed: the pattern asks nothing of the text around the number, and every file is read |
| 17 | Pre-existing | An amendment event (AME) was not counted as a possible change of owners | Fixed: it is counted, with a unit case. No daily file holds one |
| 18 | Pre-existing | For a registration sent in two daily files, an owner event between the two would be taken as already applied | Answered with a count and a guard: no such event exists (0), and the test now fails on any owner event in a daily file, whatever its date |
| 19 | Nit | One condition of the mart's word rule decided no unit case | Gone with the rule (finding 15) |
| 20 | Nit | The cut-off rule had no unit case just under 54 characters | Fixed: an owner of 53 characters must be CONFIRMED |
| 21 | Pre-existing | An owner event that never reaches staging holds nothing back: a daily file set aside after its manifest row was written, or a daily line of the wrong length | Fixed with a new test: a manifest row with no rows in raw, or a daily line of another length, stops the build |

**The fix-only check** read the six commits made after round 3. It found no Important problem, so the pull request is not stopped. It found two small things, and both are fixed in two commits that no reviewer has read. Two more commits came after it and were read by nobody: one sentence of question Q66 that now says what its number counts, and this report with the review log.

| # | Grade | Finding | Answer |
|---|---|---|---|
| 22 | Nit | A test comment said the state never issued the two numbers the test plants, and the state's files show numbers of that shape | Fixed: the planted numbers end in a running number of zeros, and neither is in any file we hold |
| 23 | Pre-existing | One test's comment still described the old word rule | Fixed: the comment describes the rule as it is |

The fourth agent of round 3 also read the Human review section against the branch. It found 13 sentences to change, and all 13 are changed. The ones that mattered most: the section said every company owner gives a document number, when 727 give none. It left ruling R2 out of what makes a link CONFIRMED. It said every new test had been shown to fail, when one of the eight was not tried. It did not say that rewriting the branch's commits set aside a rule of the brief. And it left out the 14 registrations kept out for owners the line does not show. Nobody has read the section since those changes.

## 5. Credits used

| | Credits |
|---|---|
| The resource monitor `DATUM_MONTHLY` before the first load, on Dec 3, 2026 | 2.98 of 10 used |
| The same monitor after the last build and count of this leg, on Dec 4, 2026 | 3.82 of 10 used |
| **Legs F1 and F2 together, measured** | **0.84** |
| The warehouse's own metering for the two days (0.230 on Dec 3 and 0.606 on Dec 4) | 0.836 |
| Of that, leg F2's four runs of its export script 🟡 (estimated from their run times, and not measured apart) | about 0.07 |
| **Leg F1** 🟡 | **about 0.77** |

The brief expected 0.3 to 1 credit for this leg. Three review rounds each rebuilt the six models and ran the three unit tests, which is where most of it went: a unit test keeps the warehouse awake while it runs. The stop line of the brief is 2 credits for the two legs, and 6.18 credits are left this month.

## 6. Open decisions for Andres

Each has a working rule, which is my recommendation, and it is followed until he answers.

1. **Should a document number alone confirm a link, or must the owner's name agree too (Q74)?** Today the name must agree, and 39,284 owners are held back. Dropping the check would add them and would trust the number alone. My recommendation is to keep the check until about 20 of the 39,284 are checked by hand, and then to accept first the names that the 55-character field cut short.
2. **Should ruling R2 hold for a link by document number (Q75)?** Today it does, and 3,871 owners are held back because the registration is older than the company. My recommendation is to keep it, because the brief names R2 and it links less, and to look at ten of the 3,871 by hand.
3. **Should the 30 cut records be mended in a copy (Q76)?** Today they stop at raw. My recommendation is to leave them out and count them: 21 of 809,077 registrations.
4. **Should the registrations that a company and a person own together come back for their company, and should a company's trade name that holds some person's name be kept out (Q77)?** Today the first are left out of the mart whole (20,658 registrations with a confirmed company owner), because three review rounds showed that no rule on words can tell reliably whether a trade name holds the co-owner's name. A trade name that only companies own and that holds some person's name cannot be told apart, and it stays. My recommendation is to keep both as built until Andres decides: the mart then reads no person's name, at a cost of 4.2% of the confirmed registrations.
5. **Should owner events be replayed (Q78)?** Today a registration whose owners changed since the row we hold stops at staging (1,666 registrations, 1,260 of them with a company owner). My recommendation is no replay: the January 2027 snapshot brings the owners as they then stand.
6. **May a page link to the state's search on `dos.sunbiz.org` (Q79)?** This one is flagged and not decided, because it is about a source's terms. Today nothing in the repo points at that site, and the citation is the state's search landing page.
