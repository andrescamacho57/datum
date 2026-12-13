# Brief for leg F3: a trade name's place reaches the search

Run unattended. Never ask a question or wait for approval. When something is unclear, take the reading that shows a contractor less and claims less, write the assumption in the leg report, and keep going.

This brief was written on Dec 10, 2026, against `main` at commit `e3e89fe`. It builds nothing by being merged. A later run builds leg F3 from it.

It was brought up to date on Dec 13, 2026, against `main` at commit `a7389ee`, on Andres's instruction of that day, because legs G1 to G3 had merged since it was written. Each change is marked "Dec 13, 2026" where it stands. These are the changes.

- Pull request 56, which was part of leg G3, already made St, St. and Saint one word in a city. Rule P5 now uses that pull request's function and adds no second one.
- The extraction step now runs prompt v5, and the 14 saved extractions of the checked cases were made with it (rule P9 and open decision 1).
- The gate is the gate Andres set on Dec 11, 2026 (decision d31 in `docs/decisions.json`), in the four parts he gave it for this leg on Dec 13 (section 6). The baseline numbers are leg G3's.
- The leg is scored on 400 new synthetic notes as well, half of them held out (section 6).
- When the gate fails, the search change opens as a draft pull request (section 6). The first version left the rule switched off inside an ordinary pull request.
- The load of layer 2 replaces the two trade-name tables only, because the app is running on the same Postgres database and the Mac has no room for a second copy of every table (section 4).
- The cost limits are Andres's of Dec 13: 2 Snowflake credits, 2,500 live Haiku calls and $3 (section 11).
- A pull request's title says what it did, as an outcome (section 4).

The three open decisions of section 8 are kept, each with the working rule it had.

## 1. Read these first

- `CLAUDE.md`, `REVIEW.md` and `docs/review_process.md`.
- All of section 3 of `docs/prompts/florida_master.md`. Its rules for git, code style, writing, safety, cost, when to stop, review before the pull request, the pull request description and the leg report all apply to this leg. Where this brief is stricter, this brief wins.
- Rules S1, S2, S4, S11, S12, S14 and S17 in section 7 of the same file.
- `docs/phase_b_rulings.md`, for rulings R9 and R23.
- In `docs/open_questions.md`: Q41, Q66, Q69, Q77, Q78, Q80 to Q84, Q88, Q89 and Q99.
- `docs/prompts/fictitious_names.md`, the brief of legs F1 and F2, and their reports, `docs/legs/f1-fictitious-names.md` and `docs/legs/f2-search-trade-names.md`.
- Added Dec 13, 2026: decisions d31 and d32 in `docs/decisions.json`, which are the gate and what the launch is judged on, and the reports of the two legs this leg's score leans on, `docs/legs/g1-synthetic-eval.md` and `docs/legs/g3-extraction.md`.
- The code this leg changes or leans on: `pipeline/models/staging/stg_sunbiz__fic_filings.sql`, `pipeline/models/marts/company_trade_names.sql`, `pipeline/models/marts/_trade_names.yml`, the tests under `pipeline/tests/` whose names hold `trade_name` or `registration`, `snowflake/26_export_trade_names.sql`, `src/datum/load_postgres.py`, `src/datum/search.py`, `src/datum/wording.py`, `src/datum/report_builder.py`, `src/datum/extract.py`, `evals/run.py`, `evals/synth_build.py` and `evals/synth_run.py`.

## 2. The problem and the goal

A fictitious-name registration is the state's record of a name a business trades under that is not its registered name. This brief calls that name a trade name. Since leg F2 the name search reads a company's active trade names, so a note that names a shop's sign can reach the company registered to trade under it.

That is not enough for a brand with many shops. Each shop's operator registers the brand's name, and so a search for the brand alone finds a long list of companies with nothing to tell them apart. Question Q88 holds the evidence, counted on the local Postgres copy on Dec 9, 2026:

- The search for "Chick-fil-A" alone has 94 candidates. The company behind the registration CHICK-FIL-A BARTRAM PARK, which is checked case 14 in `pipeline/seeds/test_set.csv`, stands 31st among them, and a page shows five.
- That registration names St. Johns as its county and 32259 as its zip code. A contractor who types the brand and "saint johns" has said which registration is meant, and the search cannot use it, because the registration's county, city and zip code stop in the staging model `stg_sunbiz__fic_filings`.

On Dec 9, 2026 Andres decided, as the answer to question Q88, that a registration's own county, city and zip code will reach the mart, Postgres and the search. Keeping the first five digits of the zip code is this brief's rule P2 and not part of his answer. The goal of leg F3 is that a place in a contractor's note can put the right registration's company first among a brand's many registrations, when the register holds that place.

### What the register holds, counted for this brief

These counts were made on Dec 10, 2026 from the copy of the quarterly snapshot of 2026-10-03 on Andres's Mac, over its 789,900 lines of the documented length. They count every registration in the file, including the ones that never leave staging, and they print no name. ✅ They were counted once for this brief. Count them again from staging before you rely on one.

| What was counted | Count | What it means for this leg |
|---|---|---|
| Registrations whose county field says MULTIPLE | 304,667 (38.6%) | The county can narrow nothing for these. The mailing city still can |
| Distinct values in the county field | 69: MULTIPLE, 67 county names and one stray value | The field is clean enough to compare whole |
| How St. Johns County is written | `ST. JOHNS`, with a period, on 7,234 registrations | A plain comparison with a typed "saint johns" fails, so rule P5 defines the comparison |
| The same city written three ways | SAINT JOHNS 871, ST JOHNS 475 and ST. JOHNS 243. SAINT AUGUSTINE 2,112, ST AUGUSTINE 2,011 and ST. AUGUSTINE 1,988 | The spelling of SAINT is not settled in the file either |
| Zip codes that are exactly five digits | 774,269 (98.0%). About 13,400 more begin with five digits, 493 are blank, and the rest are other shapes | Rule P2 keeps the first five digits or nothing |
| Registrations whose mailing address is in Florida | 746,053 (94.4%) | The city and the zip code belong to a mailing address, which can be in another state. Rule P3 |
| Registrations of the brand of case 14, by county | 124 in the snapshot, in 28 counties, with 13 that say MULTIPLE and exactly 1 in `ST. JOHNS` | The county alone would single out one registration of 124 |
| Registrations that hold the word DURBIN, by field | 34 in the trade name, 39 in a street line of the mailing address, and 0 in the county, the city or the zip code. None of the 124 registrations of the brand of case 14 holds it in any of these fields | The three values that travel never hold the word, so this leg cannot make it match (section 7) |

Two facts about these fields shape every rule below. The county is the county the registration names. The city and the zip code are those of the mailing address the registration gave, which is not always where a shop stands. No page may say more than that (`CLAUDE.md` rule 2).

## 3. The rules of this leg

These rules are binding. They are numbered P1 to P10, with P for place.

| Rule | What it says | Why |
|---|---|---|
| P1 | Three values travel past staging, and no others: the registration's county, the city of its mailing address and the first five digits of its zip code. In the mart `company_trade_names` they are the columns `registration_county`, `mailing_city` and `mailing_zip`. No street line (`address_1`, `address_2`), no state, no country, no owner's name and no owner's address is added to any intermediate model, mart, export file, Postgres table, page, fixture, report or commit message. | Andres's answer to Q88 names these three. A street line of a mailing address can be a person's home. |
| P2 | `registration_county` is the county as the file writes it, MULTIPLE included. `mailing_zip` is the first five characters of the zip code when those five are digits, and NULL otherwise. A blank is NULL, never an empty text. | The record is shown as it is written, and a zip code that cannot be read is said to be missing and is never filled in (`CLAUDE.md` rule 3). |
| P3 | `mailing_city` and `mailing_zip` are NULL when the registration's state is not `FL`. The state is read inside the mart model for this one test and is not a column of the mart. `registration_county` is kept whatever the state is. | A city of the same name in another state would agree with a Florida place by accident. This is the reading that shows less. Count how many rows it empties and say so in the leg report. |
| P4 | Only rows that are already in `company_trade_names` gain the three values. This leg adds no row to the mart and removes none. A registration that has a person among its owners, more owners than its line shows, or owners that changed after the row we hold stays where leg F1 left it (questions Q77, Q78 and Q89). | Q89 is with the lawyer. This leg is not a way around it. |
| P5 | The comparison of a place. Two texts are the same place when their place keys are equal. The place key of a text is `city_key()` of it (changed Dec 13, 2026). That function is in `src/datum/search.py` since pull request 56: it writes capitals, reads every character that is neither a letter nor a digit as a space, and writes `ST`, `ST.` and `SAINT` as the one word `SAINT`. Do not write a second function that folds those spellings. When the typed place is compared with a county, a last word `COUNTY` is first left off the typed side. An empty key agrees with nothing, and the county value `MULTIPLE` agrees with nothing, also when a contractor types the word. The comparison is of the whole key, and it is not the "begins with" test that `city_matches()` uses for a company's principal city. | Whole equality claims less than a prefix. Andres's answer to question Q41 made the three spellings one word where a company's principal city is compared. Using the same fold for a registration's county and mailing city is the working rule of open decision 3, and without it the note of section 6's first draft case cannot agree with `ST. JOHNS`. |
| P6 | The search rule. In step (2) of rule S2, the city step of the order, a company also agrees when all of these hold: the extraction step returned a city; the candidate carries a trade name; that trade name holds every typed word (`trade_every_word`); and the place key of the city is equal to the place key of that registration's `mailing_city` or of its `registration_county`. Add this as a new field on `Candidate`, called `trade_place_agrees`, and as a third term in `city_agrees_for_order()`. Change nothing else in `by_words_then_city()`. | This is Andres's proposal of Dec 9, 2026, corrected against the code in the four ways listed under the table. |
| P7 | The registration whose place is read is the one trade name the candidate carries, which is also the one the card shows. `best_trade_names()` chooses it in this order: a name that holds every typed word, then a name whose registration's place agrees with the city given, then the higher similarity, then the registration number. When no city was given, no place agrees, and the choice is exactly today's. | A company can hold several registrations of one brand, one for each shop. Without this, the card could show one registration while the order was moved by another, or the shop meant could lose to a shorter name of the same company. |
| P8 | The match level keeps its meaning (rule S4). `match_level()` is not changed, and it still reads `exact_name` and `city_match` and nothing else. `city_match` and `city_in_name` are computed as today. A place that agrees through a trade name moves a company in the order and never raises its level. | A level is a claim to the contractor about how sure Datum is. |
| P9 | The zip code is carried and is not compared, and no page shows it. The extraction step returns no zip code, its prompt is not changed, and no saved extraction is made again. The prompt is prompt v5 since leg G3 (Dec 13, 2026). | This is the working rule of open decision 1. Rule S2 already says the ranking compares no zip code because the extraction returns none. |
| P10 | What a card says. When `trade_place_agrees` is true, the shortlist card gains one line directly under the trade-name line of leg F2. The line is a statement of the registration's record, so it is built as a `Fact` with the registration's own source, citation and fetch time, as `report_builder.py` already does for the trade-name line, and never with the company's. Its words are in `src/datum/wording.py` and are given in section 5. It is left out wherever the trade-name line is left out today: the report's line about how its company was identified, and the terminal's question about a Possible match (question Q84). | A reason from another record under the company's source is what the first review round of leg F2 found in three places. |

Andres's proposal read: in the city step of the ranking, a company found through a trade name also agrees when the city the extraction returned equals that registration's city or county. The code corrects it in four ways, and rules P5 to P8 hold the corrections.

1. "Equals" cannot be a plain comparison. The file writes `ST. JOHNS` and a contractor writes "saint johns", so rule P5 defines what is compared.
2. "That registration" needs a rule, because a candidate carries one trade name and a company can hold many. Rule P7 gives it.
3. "Found through a trade name" is narrowed to a trade name that holds every typed word. The trade-name step also returns names that are only near the typed name, and a place on a registration of some other name says nothing about the name typed.
4. The city step already has two tests, `city_match` for the principal city and `city_in_name` for rule S14, and only the first is read by the match level. The new test is a third one beside them, so the levels cannot move.

## 4. The stack

Leg F3 adds no source, so it follows the size budget and is split where each part does one thing. It is a stack of four pull requests. Each branch starts from the one below it, the bottom one starts from `main`, and every pull request targets `main`. Measure each against the branch below it with the size budget's command. Push nothing and open nothing until the review of the whole stack is finished.

| # | Branch | What it holds | Risk tier, and the file that sets it | Review depth |
|---|---|---|---|---|
| 1 | `leg/f3-trade-name-places-1-mart` | The mart gains the three columns, with its `.yml` tests, its unit test rows and the new singular tests | High, set by `pipeline/models/marts/company_trade_names.sql` | Deep: three reviewers in parallel, then a verifier |
| 2 | `leg/f3-trade-name-places-2-export-load` | A new export script, `snowflake/27_export_trade_name_places.sql`, and the Postgres load carry the three columns | Medium, set by `src/datum/load_postgres.py` | Standard: one reviewer, plus `/security-review` because `src/` changed |
| 3 | `leg/f3-trade-name-places-3-search` | The search reads the place, the card says so, and the rows for the open decisions go into `docs/open_questions.md` | High, set by `src/datum/wording.py`, which holds wording a contractor reads | Deep, plus `/security-review` because `src/` changed |
| 4 | `leg/f3-trade-name-places-report` | The closing pull request: `docs/legs/f3-trade-name-places.md` and four rows for `docs/review_log.csv` | Low, set by `docs/legs/f3-trade-name-places.md` | Quick: one pass |

The three reviewers of layer 1 take the three hunts of section 3 of the Florida brief. The three reviewers of layer 3 take the hunts that the Florida brief gave the Phase D legs, because this layer changes a ranking and adds sentences: a ranking or matching change that makes a checked case worse, or that is tuned to a draft case; a sentence on a page that the record does not support, that draws a conclusion, that reassures, or that reveals something about a person; and a test that cannot fail. The leg report gives the output of each security review.

Set each tier again from the table in `REVIEW.md` when the diff is final, because the highest tier of any file a pull request touches wins. If a layer would pass the hard stop of 1,000 changed lines or 20 files, split it into two pull requests that each still do one thing.

Three rules were added on Dec 13, 2026, from Andres's instruction of that day.

- **Titles.** A pull request's title says what it did, as an outcome, in under 10 words where possible and never more than 20. His example is "Extraction prompt v5 ships: top-five 709 to 752". This is his rule of Dec 12, 2026, and it holds for every pull request of this leg.
- **Each description says which brief it was built from.** One sentence says that the leg was built from this brief as it stands on the branch `docs/brief-trade-name-places`, because that branch may not have merged when the stack opens.
- **The running app.** The Datum app and a Cloudflare Tunnel, which is the program that gives the app a public address, run from the main checkout against the local Postgres database. Do all work in new worktrees, which are second working copies of the repo, and never switch the main checkout's branch. Do not stop the tunnel. If the app has to restart, start it again with the command it was running under and give the new process id in the leg report.

### Layer 1. The mart

- In `company_trade_names.sql`, read `county`, `city`, `zip` and `state` from `stg_sunbiz__fic_filings` in the step that already joins that model (STEP 2, `registrations`), and select the three new columns as rules P2 and P3 define them. Do not add a join, a model or a filter. Do not edit `stg_sunbiz__fic_filings.sql`.
- Before the build, record the mart's row count and a checksum of its nine existing columns, with `hash_agg` over them. After the build, record both again.
- Add to `_trade_names.yml` a test that `mailing_zip` is NULL or exactly five digits. Add rows to the unit test `trade_names_reach_the_mart_only_when_every_owner_is_a_company`, or add a second unit test, so that these come out as listed by hand: a zip code of nine digits keeps its first five; a zip code that does not begin with five digits is NULL; a blank city is NULL; a registration with a state other than `FL` has a NULL city and zip code and keeps its county; and a registration with a person among its owners still has no row when it is given a county, a city and a zip code. Every place and name in a unit test is invented.
- Add the singular test `pipeline/tests/assert_trade_names_hold_only_the_approved_columns.sql`. It reads `information_schema.columns` and returns every column of `COMPANY_TRADE_NAMES` that is not one of the twelve approved names. This is the test of rule P1.
- A dbt unit test keeps the warehouse awake while it runs. Run each one when its model or its rows change, and not in a loop.

### Layer 2. The export and the load

- Scripts 01 to 26 stay as they are. Write `snowflake/27_export_trade_name_places.sql` in the style of script 26. It unloads `company_trade_names` with its twelve columns into the same folder of the stage and writes the counts file again with its five rows. Its header says that it takes script 26's place for this table from this leg on, and that files unloaded by script 26 are refused by the loader, whose header check expects twelve columns.
- In `load_postgres.py`, the table `company_trade_names` gains three columns that may be NULL: `registration_county`, `mailing_city` and `mailing_zip`. Add a check to the table that `mailing_zip` is NULL or five digits. The narrow table `company_search_trade_names` is not changed. The full load still swaps every table in one transaction and still refuses to swap unless every row count equals the count Snowflake wrote down.
- Added Dec 13, 2026: the loader gains a second way to run, `python src/datum/load_postgres.py --only-trade-names`, and this leg loads with it.
    - Why it is needed. A full load writes a second copy of every table before it swaps. On Dec 13, 2026 the database took 6.5 GB and the Mac had 5.8 GB free, so a full load would fill the disk under the running app. The trade-name table and its narrow table take about 160 MB together.
    - What it does. It reads the counts file and checks the header of the trade-name files as a full load does. It loads `company_trade_names` under its temporary name and refuses to go on unless its row count equals the count Snowflake wrote down. It builds `company_search_trade_names` from those rows and runs the same five-number check, reading `company_search` as it stands in the database where a full load reads its new copy. It builds the index, and it swaps the two tables in one transaction. No other table is read from a file, written or dropped.
    - The running app sees the old two tables until the moment it sees both new ones, and its queries name their columns, so three more columns change nothing for it. After the load, show that the app still answers, without stopping it.
- Tests, all offline: the loader's column list for this table is exactly the twelve names; an empty field in the export file is loaded as NULL and not as an empty text; a zip code that is not five digits is refused; and the statements of the trade-names-only load name no table but the two it replaces and `company_search`, which it only reads.
- Before the load of this layer, run the gate's script (section 6) with `main`'s code on Postgres as it then is, and keep its output as the baseline. The loader drops the old tables when it swaps the new ones in, so this cannot be done afterwards. After the load, run `main`'s code again and compare the two outputs: every checked case, and every draft case that is already on the Mac with a saved extraction, must have the same companies in the same places, because `main`'s query names its columns. The same holds for the scores of leg G3's 1,000 notes and of the panel (section 6), which must come out the same before and after the load. The new draft cases and the new synthetic notes of section 6 do not exist yet and are not part of this comparison. A difference means the reload changed the data, and that is a failed check.

### Layer 3. The search

- `TradeName` gains three fields that may be `None`, and `TRADE_NAME_COLUMNS` gains the three columns. `TRADE_NAMES_SQL` changes only through that list: its `WHERE`, its `ORDER BY` and its limit of 200 stay as they are.
- Build rules P5 to P8 and P10. Put the place key in one function in `search.py`, used for both sides of every comparison.
- Tests in `tests/test_search.py`, `tests/test_wording.py` and the report builder's tests, each failing on the old behavior or on a one-line fault:
    - a company whose carried trade name holds every typed word and whose registration's county agrees stands above a company of the same group that agrees with no place, and the same for the mailing city;
    - `Saint Johns`, `St Johns`, `St. Johns` and `St Johns County` all agree with the county `ST. JOHNS`, and `Saint Johns` agrees with each of the three spellings of the city;
    - `MULTIPLE` agrees with nothing, also when the city given is the word "Multiple", and a NULL county or city agrees with nothing;
    - a place on a registration whose trade name lacks a typed word does not count;
    - with no city given, the order and the trade name each candidate carries are exactly what they are on `main`;
    - a company with two registrations of the typed name carries the one whose place agrees, and the card's two lines name that same registration;
    - every match level on the existing fixtures comes out as before, and a candidate with `trade_place_agrees` true and `city_match` false is never Strong on that account;
    - the new line appears on a card only when the rule applies, it carries the registration's source and fetch time, and it is absent from the report's identification line and the terminal's question.
- Show that each new test can fail, the way leg F2 did after its first review round: put a one-line fault into a scratch copy of the code for each rule, run the tests, and list the faults and the tests that caught them in the leg report.
- Run the gate, the speed check and the live calls of section 6.

### Layer 4. The closing pull request

It holds the leg report and one row for each of the four pull requests in `docs/review_log.csv`, written with the branch name in the `pr` column and replaced by the numbers in one last commit once the stack is open, as section 3 of the Florida brief says.

## 5. Privacy, and how a test proves it

Two things must be proven, each by a test that can fail.

**Only the county, the city and the zip code travel.**

- The singular test of layer 1 fails when `company_trade_names` holds any column outside the twelve approved names. Prove that it can fail with a column that holds no record data: add `cast(null as varchar) as address_1` to the model's last select, build it, and show the test failing. A real street line is never selected for this proof, because rule P1 and the first stop of section 10 hold for the proof too. Then take the line out, build the real model again, show the test passing, and show a query of `information_schema.columns` that lists the twelve columns and no other. Do all of this before the "after" checksum of layer 1 is taken. Paste the runs in the leg report.
- The existing test `assert_no_name_columns_past_staging` still passes, and this leg's diff does not touch it. None of the three new column names holds `NAME` or `OWNER`.
- The loader's test of layer 2 fails when the Postgres table or the export's header holds a thirteenth column.
- No fixture, unit test row, test, docstring or report holds a real street line or a real person's name. Places in tests are invented or are whole counties and cities.

**Only registrations that already leave staging under leg F1's rules are touched.**

- The mart's row count and the checksum of its nine existing columns are equal before and after layer 1. Equal checksums mean that the same companies stand on the same registrations as before, so no registration owned only by a person, and none with a person among its owners, can have come in.
- The four tests of leg F1 pass unchanged, and layer 1's diff does not edit them: `assert_no_person_only_registration_past_staging`, `assert_trade_names_never_hold_a_person`, `assert_no_registration_with_changed_owners_past_staging` and `assert_every_trade_name_traces_to_a_confirmed_link`. Give the reviewer the output of `git diff --stat` for layer 1 so that it can see they were not touched.
- The new unit test row of layer 1 gives a registration with a person among its owners a county, a city and a zip code, and expects no row.

If either proof fails, that is a privacy finding. Stop the leg as section 7 says.

### What the card says

Keep these two sentences in `src/datum/wording.py`, each with a comment that says what was compared. They are the working rule of open decision 2.

- When the county agrees: `that registration names {county} as its county, which is the place you gave`
- When only the mailing city agrees: `that registration gives a mailing address in {city}, which is the place you gave`

When both agree, the card shows the county's line alone. The county and the city are shown as the record writes them. The line about the company's principal city (`EVIDENCE_CITY_MATCHES` or `EVIDENCE_OTHER_CITY`) is still given beside it and is not reworded. Neither sentence says that a shop stands in that place or that the company runs one there, and no other sentence of this leg may say so.

## 6. The gate, the draft cases and the live calls

**The gate** (changed Dec 13, 2026). It is the gate Andres set on Dec 11, 2026 for a change to the extraction step (decision d31), in the four parts he gave it for this leg on Dec 13. The search change of layer 3 passes only when all four hold.

1. No checked case in `pipeline/seeds/test_set.csv` gets worse, measured the way rule S17 of the Florida brief measures it. A checked case is worse when its expected company drops by rank, drops on the page or leaves the first five, or when a case whose expected answer is `NEEDS_MORE_INFO` gets a company.
2. On leg G3's 1,000 fresh held-out notes, the share of searched notes with a wrong company first does not rise. A searched note is one the app does not ask about.
3. On the same 1,000 notes, the count of notes with the right company in the first five does not fall.
4. On the 200 held-out notes of this leg (see "The synthetic notes" below), the count of notes with the right company in the first five rises.

Two more things are scored before and after and reported, and they are not parts of the gate: the five-tries panel of leg G1, which is 100 companies with five notes each, and the p95 search time, which is the time that 95 of 100 searches finish within.

The baseline numbers are leg G3's, for prompt v5 on Haiku 5.5 with no code fallback. Leg G3 scored them on its own branch, before pull request 56 changed how a city is compared, so `main` scores a little higher on the same saved extractions. The first run of this leg, on Dec 13, 2026, measured the second column, and leg G3's own code, run the same day, gave the first column again. The "before" of the gate is the second column. Score it again before the load, and if a count differs from it, say so and find out why before going on.

| What is scored | Leg G3's report | `main` at `a7389ee`, which is the "before" |
|---|---|---|
| The 14 checked cases | 12 first and 14 in the first five | the same |
| The 1,000 fresh held-out notes: the right company in the first five | 752 | 755 |
| The same notes: a wrong company first, of the notes searched | 254 of 985, which is 25.8% | 251 of 985, which is 25.5% |
| The panel's 500 notes: the right company in the first five | 361 | 367 |
| The panel's 100 companies found by at least one of their five notes | 99 by the first five and 93 by first place | the same |

The saved extractions these scores read are leg G3's and are on the Mac, outside git, in the folder `evals/` of the worktree leg G3 ran in, which on Dec 13, 2026 is `.claude/worktrees/g3-extraction` under the main checkout. The 1,000 notes are `synth_g3_cases.csv`, and their extraction with prompt v5 on Haiku 5.5 and no fallback is `synth_g3_cases_v5_haiku.csv`. The panel's notes are `evals/synth_panel.csv` in the main checkout, and their extraction is `synth_g3_panel_v5_haiku.csv`. The answer key for both is `synth_g3_key_all.csv`. Give `python -m evals.synth_run` all five with `--cases`, `--extracted`, `--panel`, `--panel-extracted` and `--companies`: run with no flags it scores leg G1's notes with prompt v3, which is another measurement. The first run must print 755 and 251 of 985 for the 1,000 notes, as the table above says, before any other number of it is used. Make no new call for them. If they cannot be found, that is a failed check, because extracting 1,500 notes again would give other numbers than the baseline.

- The baseline is `main` as it is when the leg starts. Write that commit's hash in the leg report. On Dec 13, 2026 `main` holds 14 checked cases. If it holds more when the leg starts, score them all and say how many there were.
- Measure it with one scratch script, which is not committed, as leg F2 did in its check 1. The script runs every checked case and every draft case through one copy of the code against Postgres and writes each case's candidates in order. Report each checked case's place by rank and on the page, before and after. Report the draft cases by count only: moved up, moved down and stayed.
- Run it three times. The first run is `main`'s code before layer 2 loads anything, and its saved output is the baseline, as rule S17 asked of leg D4 for a table that a rebuild drops. The second is `main`'s code after the load, where nothing may differ from the baseline. The third is layer 3's code on the same tables, compared with the baseline. Two runs of the same code on the same tables on the same day cannot differ, so the baseline has to be taken before the load.
- The first two runs hold the checked cases and the draft cases that are already on the Mac. The new draft cases of this section are drawn after the load, because they need the county and the city in Postgres. Once they are saved, run `main`'s code on them as well, on the loaded tables: the second run has shown that the load changed nothing, so this is their "before", and the third run is their "after". The 400 synthetic notes are drawn after the load too, and they get their "before" and their "after" the same way (added Dec 13, 2026).
- The scores of the 1,000 notes and of the panel come from `python -m evals.synth_run`, which scores with the search code of the worktree it is run from. Run it at the same three moments: `main`'s code before the load, `main`'s code after it, and layer 3's code (added Dec 13, 2026).
- The search leaves out a registration whose expiration date has passed on the day of the search, in UTC. Write the UTC date of every run in the leg report. All runs that are compared must be on one UTC date, and if two are not, run the earlier one again where that is still possible and otherwise say which comparison crosses a date.
- If the gate fails (changed Dec 13, 2026, on Andres's instruction), open only the pull requests that are safe alone, which are the mart and the load, with the closing pull request. Leave the search change as a draft pull request, which is one GitHub marks as not ready to merge, and explain why in the leg report, with the result first. Before anything is pushed, rebase the closing branch onto layer 2's branch, `leg/f3-trade-name-places-2-export-load`, so that the closing pull request holds the leg report and the rows and none of layer 3's code. A closing pull request is Low tier and merges once its checks are green, so left on top of layer 3 it would carry the failed search change into `main`. Do not invent another order to make the gate pass. The stack keeps its four pull requests and the closing one its four rows, and the draft's description says in its first sentence that the gate failed and which part.
- The draft cases are never part of the gate, and the search is never changed to make one pass (rule S1). Leg F2 showed that the gate can pass while the draft counts and a live page show a fault. If draft cases move down, say so first in the leg report and say why.
- Speed. The name search's p95 stays under 1 second on the 200 random names plus every checked case (`python -m evals.run --backend postgres --latency 200`). If it is at or over 1 second in two runs, that is a failed check under "When to stop". Report the p95 that `python -m evals.synth_run` prints for the 1,000 notes as well, before and after (added Dec 13, 2026). That one is reported and is not a check, because leg G1 measured it above 1 second for the name searches on `main`.

**The synthetic notes** (added Dec 13, 2026, on Andres's instruction). Write 400 new notes of the kind this leg is aimed at: a brand and a place, for a company whose active trade name is shared by at least five registrations.

- Draw them after the load, from the mart's rows in Postgres, with a fixed seed. A trade name qualifies when at least five active registrations that have not expired hold exactly that name once it is simplified. A registration of such a name can be drawn when it runs to Dec 31, 2027 or later, as leg G1 required, and when it has a place to type: a county other than MULTIPLE, or a mailing city. Draw no company that leg G1 or leg G3 drew, and at most one registration for a trade name, so that no brand is on both sides of the split below.
- Sonnet 5.5 subagents write the notes, 100 each, each in a fresh context, as in leg G1. A writer is given the trade name and the registration's county and mailing city and nothing else: no document number, none of Datum's code and no result. It writes what a trade contractor would type on a phone, in 2 to 7 words: the brand and one place. Sonnet writes them because the extraction step is Haiku, and a note should not be written by the model that reads it.
- Split them by the draw's own order into 200 to develop on and 200 that are held out. Never tune on a held-out set. Develop the rule on the 200 development notes and on tests. The score of `main`'s code on the 200 held-out notes says nothing about layer 3, so it may be taken at any time after the load. The score of layer 3's code on them is taken once the code and its tests are finished, before the review, and nothing in the search is then changed because of what a held-out note showed. If a review finding changes the search after that, make the fix for the reason the finding gives, score the final tip on every set again, and report both scores, the one before the fix and the one after. The gate is decided on the final tip. Leg G3's 1,000 notes are held out in the same way.
- Extract each note once with `extract_fields()` of `src/datum/extract.py`, through a driver that saves a row after each call, as legs G1 and G3 did. That is 400 live calls.
- Keep every file out of git. The patterns `evals/synth_*.csv`, `evals/synth_*.md` and `evals/synth_*/` in `.gitignore` already cover a file named for this leg, such as `evals/synth_f3_cases.csv`. Quote no note and name no drawn company in a committed file. Report counts.
- These scores are a ceiling and not an estimate, as leg G1's report says: a model wrote the notes while looking at the register. Here the writer was also handed the very place the search compares, so the count on these notes says what the rule can do when the contractor names the registration's own county or mailing city, and not how often a contractor does.
- Registrations expire on December 31, and 60,084 searchable trade names leave the search when 2026 ends (question Q81). If the leg runs after that day, say so in the leg report and change nothing for it.

**Draft cases for Andres to check.** Write them into the git-ignored `evals/draft_cases.csv` with the next free ids, an empty `verified_on` and the same columns as the test set, and save their extractions to `evals/draft_extracted.csv` with `extract.py`, one live call each and never twice. Never quote a draft case in a committed file. The three named here are the exception, because they are written in this brief and use the company of checked case 14.

- `chick fil a saint johns`, expecting LUCKY LANE, INC. (P15000053384). This is the case the leg exists for.
- `chick fil a st johns county`, expecting the same company.
- `chick-fil-a 32259`, expecting the same company. Under rule P9 the zip code is not compared, so this case is expected to stay low, and it is there to show what open decision 1 would change.
- Four cases of a brand and a county, where the brand has at least ten active registrations in the mart and exactly one of them names that county.
- Four cases of a brand and a city, where exactly one of the brand's active registrations gives a mailing address in that city and its county says MULTIPLE.

Draw the last eight from the mart's rows in Postgres. Use only trade names that could not be a person's name, and skip one when unsure. That is 11 draft cases, each with one expected company. A brand and a county that two or more of the brand's registrations name has no single expected company, so it is not a case: count how many of the eight brands have such a county and give the count in the leg report. Each expected company is what the register says, and Andres checks it before the case becomes a checked case.

**Live extraction calls.** Three kinds are planned, and the limit on all live calls of the leg is in section 11 (changed Dec 13, 2026; the first version planned 16 calls and no synthetic notes): one for each of the 400 synthetic notes, one for each of the 11 draft cases, and at most 5 through the app's own path. Make those five with layer 3's code from the leg's worktree, and never through the running app, which serves the main checkout's code. Use them on `chick fil a saint johns`, `chick fil a st johns county`, `chick-fil-a 32259` and `chic fil a durbin`, with one to spare. For each, report what the extraction step returned as the city and which company came first. Do not change the extraction prompt, and never extract a checked case again. If the key in the shell is refused, by the app or by `extract.py`, run that one command once more with the variable unset for it, so that the program reads its key from its own settings file. A refused call wrote no row, so running it again is not a second extraction. If that fails too, report the calls as not made, leave the cases without a saved extraction out of the scratch script's draft counts, and say how many there were.

## 7. What this leg will not do

- It does not make the note `chic fil a durbin` reach the company of case 14. "Durbin" is the name of an area and not of a city, a county or a zip code, and none of the three values that travel holds the word (the last row of the table in section 2). The register does hold the word elsewhere, in 34 trade names and 39 street lines, none of them the brand's, and a street line does not travel (rule P1). Andres's answer to Q88 says that no field in the register holds "Durbin". The count above corrects that to the three fields this leg carries and to the brand's own registrations, and the conclusion is the same. What a page shows for this note depends on how the extraction step reads it: question Q88 counted 0 candidates when "Durbin" stays in the business name, and leg F2's last live call, where the step dropped the word, showed the brand's head office first. Reaching a shop by an area name needs a record of places (question Q69). Say in the leg report and in the description of layer 3 that this leg does not make the note work and why, and report what the live call returned without claiming more.
- It does not compare a zip code, and it does not change the extraction prompt or any saved extraction (rule P9, open decision 1).
- It does not change what a match level means, the comparison of a company's principal city, or the order among companies that carry no trade name.
- It does not widen the trade-name step. That step still keeps the 200 nearest registrations, so for a brand with more than 200 active registrations that hold the typed words, the registration meant may not be among them, and its place is then never read. Count how many trade names have more than 200 such registrations and say so in the leg report. Do not change the query to fix it.
- It does not bring back a registration that has a person among its owners (questions Q77 and Q89), and it does not replay owner events (question Q78).
- It does not make a place inside a trade name's own words count (question Q82).
- It does not say where a shop is. A mailing address is not a shop's address.

## 8. Open decisions for Andres

There are three. Each has a recommendation, which is the working rule the build follows unless Andres answers otherwise. The build writes each into `docs/open_questions.md` as the next free question numbers, in the pull request of layer 3, and lists them under "Decisions that are yours" in that pull request's description.

1. **Should the extraction step also return a zip code?** Today it returns a business name, a city, a street and whether the note is specific. Returning a zip code means a new version of the extraction prompt. Since leg G3 the prompt is prompt v5 and the 14 saved extractions of the checked cases were made with it, so a new prompt would have to pass the gate of decision d31 on its own, with those 14 extracted again (brought up to date Dec 13, 2026; the first version said the 14 were made with earlier prompts). **Recommendation, and the working rule: not in this leg.** The zip code reaches Postgres and waits there, and no page shows it. If Andres says yes, it is a leg of its own, with its own gate, that changes the prompt, decides what happens to the saved extractions, and adds the zip code to rule P6.
2. **Are the two card sentences of section 5 the right words?** They are new sentences that a contractor reads. They say what the registration's record gives and that it is the place typed, and nothing about where a shop is. **Recommendation, and the working rule: the two sentences as written.** The other choice is no line at all, which would leave a company moved up a list with no reason shown for it.
3. **Should SAINT and ST count as the same word when a place is compared (rule P5)?** The register writes the county `ST. JOHNS`, and it writes the city of that name three ways. Andres's answer to question Q41, which pull request 56 built, already makes them one word where a company's principal city is compared and where a city is looked for in a company's name. What is still open is whether the same holds for a registration's county and mailing city (brought up to date Dec 13, 2026). **Recommendation, and the working rule: yes, for the comparison of rule P6 only.** The comparison of a company's principal city is left as it is. No other pair of words is folded: FORT and FT, and MOUNT and MT, are counted in the leg report and left for a later decision.

## 9. Done when

A layer is done when every line under it is shown in the leg report with its command and its pasted output.

**Layer 1.**
- `cd pipeline && dbt build --select company_trade_names` passes, with every test of the model.
- The row count and the nine-column checksum are equal before and after.
- The singular test of rule P1 failed on the build with the extra empty column, and it passes on the real model, which was built again afterwards and holds the twelve columns and no other.
- The report gives the counts of rows with a NULL county, city and zip code, of rows whose county is MULTIPLE, and of rows that rule P3 emptied.

**Layer 2.**
- `snow sql -c datum -f snowflake/27_export_trade_name_places.sql` ran, and the rows exported equal the rows in the mart.
- `python src/datum/load_postgres.py --only-trade-names` loaded `company_trade_names` with the count Snowflake wrote down, and the other tables are the ones that were there before, shown by their row counts before and after (changed Dec 13, 2026).
- The running app answered after the load, and its process id is the one it had before, or the new one is given.
- In Postgres, the count of rows with a county, with a city and with a zip code equals the same three counts in the mart.
- The gate's script, run with `main`'s search code before the load and again after it, gives the same companies in the same places for every checked case and for every draft case that was already on the Mac, and `python -m evals.synth_run` gives the same counts for the 1,000 notes and the panel.

**Layer 3.**
- The gate's four parts are shown, each with its number before and after and whether it passed, with the table of the checked cases, the panel and the 200 development notes beside them (changed Dec 13, 2026). When a part failed, the pull request of layer 3 is a draft.
- The report gives the place of LUCKY LANE, INC. in the search for the business "Chick-fil-A" on the real data, once with the city "Saint Johns" and once with no city, where question Q88 counted it 31st of 94. This is a draft case, so it is reported and is never a check that must pass (rule S1). If the company is not first with the city, say so first in the leg report, say why with numbers, and change nothing in the search for it.
- The draft cases are reported by count, and the name search's p95 is under 1 second.
- The list of one-line faults and the tests that caught them is shown.
- The live calls are reported, `chic fil a durbin` among them.

**Layer 4, and the whole leg.**
- `pytest -q` passes offline and `ruff check src tests` reports no problem, on every branch of the stack.
- Every pull request was reviewed at its tier's depth before any branch was pushed, and every `Important` finding is fixed or answered.
- Every description is the template filled in, at most 450 words by `wc -w`.
- The leg report holds its six sections, with the "Not verified" list and the credits used.

## 10. When to stop

The rules under "When to stop" in section 3 of the Florida brief apply. These are added for this leg.

- A person's name, a street line or any column beyond the twelve is found past staging, in an export file, in Postgres or in a committed file. The one exception is the empty column of section 5's proof, which holds no record data and is gone before the layer is done. Stop the leg, remove it before anything is pushed, and write the privacy finding's sentence in the description.
- The mart's row count or checksum differs after layer 1. Stop the leg. Do not explain the difference away.
- The gate fails after layer 3. Follow section 6: layers 1 and 2 still open, and the search change opens as a draft.
- A cost limit of section 11 is reached.
- Anything touches a source's terms of use or the FCRA (Fair Credit Reporting Act). Flag it and do not decide it. The fictitious-name files are the same bulk files that `docs/access/sunbiz.md` covers, and this leg fetches nothing new. Do not fetch any file.

A stopped leg still writes its report and still opens the pull requests that are finished, as section 3 of the Florida brief says for a stopped stack.

## 11. Cost

Snowflake bills in credits, and the only warehouse is `datum_wh`, an X-Small warehouse that uses 1 credit for an hour of running and suspends after 60 seconds. The resource monitor `DATUM_MONTHLY` caps a month at 10 credits.

| Step | What legs F1 and F2 measured | Estimate for leg F3 |
|---|---|---|
| The mart: one model rebuilt, with its tests and unit tests, perhaps four times across the review rounds | Legs F1 and F2 together used 0.84 credits, measured on the monitor. About 0.77 🟡 of it was leg F1, which rebuilt six models and ran three unit tests in each of three review rounds | 0.1 to 0.3 credits 🟡 |
| The export: one run of script 27, perhaps four times | Leg F2's four runs of script 26 used about 0.07 credits 🟡, which is about 0.02 a run | about 0.07 credits 🟡 |
| The counts and the checksums | A reading of the metering view cost about 0.02 🟡 | under 0.05 credits 🟡 |
| The whole leg | | 0.2 to 0.4 credits 🟡 |

- The limits of the whole leg are Andres's of Dec 13, 2026: at most 2 Snowflake credits, 2,500 live Haiku calls and $3 of API spend. Stop at any of the three. The first version of this brief stopped at 1 credit and 16 calls.
- Stop before building if fewer than 2 credits are left this month under the resource monitor, which is the leg's own limit (changed Dec 13, 2026, with the limit; it was 1.5). Read the monitor before the first build and after the last, and give both readings in the leg report.
- The Postgres load, the gate, the speed check and the tests run on the Mac and cost nothing.
- Live extraction calls: about 416 are planned, on Haiku 5.5. Leg G3 paid $1.16 for 7,544 Haiku calls, which is about $0.00015 a call, so 416 calls are about 6 cents 🟡. The Sonnet 5.5 subagents that write the notes run inside the Claude Code session and are not API spend.
- No new paid service, no new account, and no new or resized warehouse.

## 12. Hand-off

Never merge. The final message is under 200 words (changed Dec 13, 2026, on Andres's instruction) and gives: each pull request's link with its tier and its place in the merge order; the table of the scores before and after; whether the gate passed; the costs, which are the credits used, the live calls made and the dollars spent; and the state of the running app. Everything else the first version asked for here is in the leg report: the findings, where the company of case 14 stands for the brand with "Saint Johns" and with no city, what `chic fil a durbin` returns, the three open decisions with their working rules, and everything not verified, marked 🟡 or 🔴.
