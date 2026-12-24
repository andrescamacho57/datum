# Leg N1: the way for store addresses into Datum is built, and nothing is loaded yet

On Dec 23, 2026 Andres searched the live app for the bookstore and the grocery store of one shopping center, by name, by ZIP code and by address. Datum found neither. Most of the reason is not the search. Sunbiz, the state's company register, holds one principal address per company, which for a chain is the head office in another state, and a trade-name registration holds no street at all. No table of Datum's held the store.

This leg brings in the public records that do hold stores. The next leg, N2, ties each store to its company and shows it. **Nothing a contractor sees changes with this leg.**

- **Food store permits.** The state's list of the food stores it permits: 45,006 permits. Most look like stores by their names, which is assumed. Others are vending machines, ice and water kiosks, warehouses and shared kitchens, and the state does not explain its type codes. Each permit has a street and a map position. The list names no company. It gives a number that all permits of one holder share.
- **The business property tax roll.** Every county keeps a list of the businesses that own equipment at an address. The state publishes all 67 counties, and Jacksonville publishes its own copy as well, with the owner's full name and the name on the store. This is the record that puts a company's legal name next to the street address of its store.
- **Both stores are there.** Each of the two has a permit and a tax account at its street address, and the tax account names a company that Sunbiz holds.

## 1. What I built

```mermaid
flowchart LR
  A["State map service<br/>food store permits"] -->|"10 of 22 fields"| F["fdacs.py"]
  B["Department of Revenue<br/>67 county files"] -->|"12 of 36 columns"| T["tax_roll.py"]
  C["Jacksonville's own file"] -->|"3 of 21 fields"| T
  F -->|"csv + manifest row"| R[("raw tables<br/>script 30")]
  T -->|"csv + manifest row"| R
  R --> S["staging: one row per permit,<br/>one row per account"]
```

### The rules, exactly

1. A program writes only the columns Datum keeps. The contact names of the permits are never asked for. The tax values and the exemption codes (which say "Blind" or "Widow") pass through the program's memory inside a zip and never reach the disk.
2. A file gets its real name only after it passed the check of its header, its rows and its keys, and the tax roll program refuses new content under a name that is on disk. A file with no row in the fetch manifest, the list of where and when every file was fetched, counts as not downloaded (ruling R23).
3. The state's server refuses a program that asks too often, and it publishes no limit. The program asks once every five minutes. After a refusal it waits as long as the server says, twice as long each further time. The sixth refusal in a row ends the run, and so does a wait of over two hours. Starting it again carries on where it left off. A county whose file is in another shape is reported and does not stop the others.
4. A county can send a second roll after its value adjustment board, which hears tax appeals, has met, and the state then replaces the county's zip. So the name of each file on disk holds the minute in which the state last changed its zip, and the program fetches a county again when that minute changes. A file whose name the program does not know could be a newer roll, so it is not passed over: it stops the command. On Jacksonville's page, which links to other kinds of files too, the program sees only the links that hold the words `DCPAO-TANGIBLE-PIPE-DELIMITED`. One of those without a date it can read stops the command, unless it is July's preliminary roll, and the page is also refused when its newest file is more than 75 days old.
5. With a file of the last seven days on disk, the program asks the food permits' service nothing. The number of rows must equal the count that the service gives before the first page.
6. Staging reads the newest download of each list, and the newest roll of each county, which is the file whose zip the state changed last. A store that closed is missing from the newer list, so the older one must not answer.
7. For Duval the owner's name and the store's name come from Jacksonville's file, where it has the account and is dated later than the state's roll. The street always comes from the state's copy, because Jacksonville's leaves out the street's type (BLVD).
8. `owner_name_may_be_cut` says that a name may have lost its end. In the state's files the longest names of each county are the marked ones, because a county that cuts names writes them into a column of fixed width. The longest is the length that 999 of 1,000 names of the county stay within, because nine of Broward's 90,031 names hold a damaged letter that counts as two or three. In Jacksonville's file, whose names go up to 70 letters, the names of exactly 50 are marked, because 70 names have that length against 38 of 49 letters and 16 of 51, and most of them end in the middle of a word. A test fails when longer names hide the cut names of a county.
9. A ZIP code that cannot be read is told from one that is missing (ruling R29). `00000` and `99999`, which some counties write, are missing.
10. People are on the tax roll. Their rows stay in raw and staging, as for every other source (rulings R4 and R19).

### Files

| Layer | Branch | Files |
|---|---|---|
| 1. Terms of use | `leg/n1-store-records-1-access` | `docs/access/fdacs-food-permits.md`, `docs/access/tax-roll.md`, question Q156 added and Q154 answered in `docs/open_questions.md` |
| 2. Download, permits | `leg/n1-store-records-2-permits` | `src/datum/http_fetch.py`, `src/datum/fdacs.py`, one source name in `manifest.py` and in the two dbt tests that list the sources, tests and fixtures |
| 3. Download, tax roll | `leg/n1-store-records-3-tax-roll` | `src/datum/tax_roll.py`, two source names in the same three places, tests and fixtures |
| 4. Raw load | `leg/n1-store-records-4-raw` | `snowflake/30_store_records_raw.sql`, and a test that compares its columns with the two programs |
| 5. Staging | `leg/n1-store-records-5-staging` | three models under `pipeline/models/staging/`, their tests, three new tests and one longer one under `pipeline/tests/` |
| 6. This report | `leg/n1-store-records-6-report` | this file, six rows of `docs/review_log.csv`, `PROGRESS.md` |

## 2. Checks

### Check 1: what is on disk

`python src/datum/fdacs.py validate` and `python src/datum/tax_roll.py validate`, on Dec 24, 2026 at 09:01 UTC:

```
OK    fdacs_food_permits_2026-12-24.csv: 45006 permits
OK    NAP11F202601_20261008T172737Z.csv: 11875 accounts
OK    NAP12F202602VAB_20261102T143558Z.csv: 718 accounts
OK    NAP13F202601_20261008T172801Z.csv: 14256 accounts
OK    NAP14F202601_20261014T175834Z.csv: 1287 accounts
OK    NAP15F202601_20261016T200858Z.csv: 47095 accounts
OK    NAP16F202601_20261023T220758Z.csv: 90032 accounts
OK    NAP17F202601_20261016T200913Z.csv: 406 accounts
OK    NAP18F202601_20261008T172824Z.csv: 24837 accounts
OK    NAP19F202601_20260922T161708Z.csv: 7222 accounts
OK    NAP20F202601_20261006T213752Z.csv: 5652 accounts
OK    NAP23F202601_20261019T155752Z.csv: 115287 accounts
OK    NAP26F202601_20260928T175042Z.csv: 30448 accounts
OK    NAP37F202601_20260930T142557Z.csv: 8478 accounts
OK    NAP39F202601_20261008T172944Z.csv: 42903 accounts
OK    NAP46F202601_20261012T144520Z.csv: 80264 accounts
OK    NAP47F202601_20261009T175533Z.csv: 12966 accounts
OK    NAP58F202601_20260929T170931Z.csv: 62940 accounts
OK    NAP65F202601_20261007T140008Z.csv: 13710 accounts
OK    dcpao_tangible_2026-12-01.csv: 30546 accounts
18 of 67 counties of the 2026F roll and 1 of Jacksonville's own files are here and healthy
```

The download of the other counties was running when this was written. The second command ends with 1 until all 67 are there.

Two comparisons back these files up. Jacksonville's file was fetched twice, and both times it held the same 30,546 accounts. And before the trial's whole zips were deleted, the corrected program read the zips of nine counties and of Jacksonville once more, and it wrote the same ten files that are on disk.

### Check 2: the staging models on the real files

Snowflake was not in reach of this session, so the SQL that dbt compiles was translated to DuckDB, a database that runs on one computer, and run on the files above:

```
stg_fdacs__food_permits        45006 rows
stg_tax_roll__duval_names      30546 rows
stg_tax_roll__accounts        570376 rows
```

Every key is unique and never NULL, and so are the other columns that have those tests. 12 map positions outside Florida became NULL. 30,188 of Duval's 30,448 accounts have a row in Jacksonville's file, and 21 of those rows name no owner. 121 of Duval's names stay marked as maybe cut. In the other 17 counties 76,217 of 539,928 accounts are marked.

A site's ZIP code is missing in some counties far more often than in others: 1,163 of 1,287 in Bradford, 6,117 of 7,222 in Citrus, 9,941 of 11,875 in Alachua, 9,793 of 13,710 in St. Johns, 439 of 718 in Baker, 5,322 of 12,966 in Leon. Leg N2 has to compare an address by county, street number and street, and find those ZIP codes another way.

### Check 3: the unit tests, and 47 planted faults

The five unit tests passed the same way. Then the three models were broken on purpose, one small change at a time: an older file allowed to answer, a line break left in a street, a position with one wrong half kept, the state's names used in place of Jacksonville's, a cut limit one letter off, Jacksonville's names given to other counties, `00000` kept as a ZIP code, and 40 more. A unit test failed on each of the 47.

`assert_tax_roll_covers_every_county` fails on 18 counties, which is what it is for. `assert_tax_roll_marks_every_cut_name` finds nothing on the real files today. When it was first run on Broward's, it found that nine longer names had taken the mark from 6,721 names of exactly 30 letters, and the model was changed. Then longer names were planted in one county at a time, about two for every 1,000 names it has, and never fewer than two. The test named that county and its limit in each of 18 counties, and with that limit written into the model it passed again.

### Check 4: the first check of script 30, on the real files

The query of CHECK 1 was run in DuckDB on the 20 files above. No row is misread, which means that no name or street starts with a quote mark, no owner number of a permit is anything but a number, and no ZIP code is longer than ten letters. With the quote marks ignored, as a wrong file format would do, 16 of the 20 files show between 2 and 19,110 misread rows, so the check can fail. This does not show that Snowflake reads the quote marks right, because Python had split the rows before DuckDB saw them.

### Check 5: the offline tests

```
ruff check src tests        All checks passed!
pytest -q                   1553 passed
dbt parse                   Finished 'parse' successfully
```

## 3. Decisions I made and why

- **Two legs.** In one stack the records would wait for the rule that links them, which is the hard part. This leg only loads, so it can be merged and run alone.
- **Both copies of Duval's roll.** Jacksonville's gives full owner names and store names, and it is eleven months newer. The state's has the whole street. In 98 of 30,188 accounts the two name the owner differently. At least two of these are one company spelled in two ways, so the 98 are not all new owners.
- **A row with too many fields is left out.** Six rows of Jacksonville's file hold a separator inside a field, and nothing in the row says which field. The state's copy still has all six accounts.
- **The cut is measured and not fixed.** In 16 of the 18 counties 999 of 1,000 names stay within 30 letters, in Alachua within 28 and in Miami-Dade within 48. A fixed 30 would have trusted Alachua's cut names.
- **A ZIP code that is not five digits gives no five digits.** Cutting `332114` to five would put a store in another town.
- **One script for three kinds of file.** The same two programs write them, and a load without its manifest rows breaks rule 3 of `CLAUDE.md`.

## 4. What I couldn't verify

### Not verified

- All six branches were rebuilt and force-pushed on Dec 24, 2026, after their reviews. The correction of pull request 3 had to go in below the three above it, and pull requests 137 to 147 had changed `main`. Apart from that correction, the changes of pull requests 1 to 5 are the same lines as before. In this one, the Next list and the review log were put together with the new entries of `main`, and no reviewer read that.
- On Jacksonville's page the program knows a tangible property file by a part of its name. A newer file under a wholly new kind of name goes unnoticed until the newest known file is 75 days old, and until then the command ends with 0.
- Only one roll of Jacksonville's that was certified again has been seen, the one of 2025, and it is passed over because its year is over. That the city would name a corrected roll of the current year in the same way is assumed, and so is that such a roll is as new as its date says. If it had the same date as a monthly file, the one that stands later on the page would be taken.
- No reviewer read the time that was corrected in the description of pull request 1 after the last check. The reviewer of the correction read the descriptions of 3 to 6 as they now stand, but not what they said before they were shortened.
- No reviewer read the fixes of the three Nits that this reviewer found (the second last check, below).
- No reviewer reads two changes of this closing pull request: the fixes for the findings of its own review, and its last commit, which puts the pull request numbers into the review log.
- **Nothing of this leg has run in Snowflake.** Script 30, the three models and their tests ran nowhere but in DuckDB, through a translation, and of script 30 only the query of its first check did. `sqlglot`, a program that reads SQL, reads all 16 statements of script 30 as Snowflake's language, but it also accepts a misspelt option. The full dbt build with the new sources ran nowhere.
- 49 of the 67 county files were not on disk when this was written, and no run of `tax_roll.py state` has reached its last county. The program refuses a file in another shape. It accepts a county with 50 accounts or more. That the smallest counties have that many is assumed from the size of their zips.
- The program knows the rolls of 2026 only. The state puts another year's into a folder of its own, and nothing says when that appears. Then one line of `tax_roll.py` has to change.
- The test of the cut names is silent in a county that cuts below 25 letters, and in one with fewer than ten names at its limit. It is silent, too, when longer names have exactly one letter more than the limit. Then the names at the limit keep their mark, and only those that a space made one letter shorter lose it.
- That a county's second roll holds all its accounts, and not only the changed ones, is assumed. The one second roll seen, Baker's, holds 718.
- No zip that the state replaced has been fetched for real. That path is tested with made files only.
- The corrected `fdacs.py` has not run against the service. The file of food permits comes from the program as it was before the review. A small script asked the service for its count afterwards and got the same 45,006. With a file of the last seven days on disk the program asks nothing, so it was not run again.
- No scheduler has run the two programs, and nothing stops a second run beside the first.
- The state's server publishes no limit. In the night of Dec 24, 2026, up to 06:46 UTC, it refused 13 of 24 requests for a file, so the download may take much longer than six hours.
- The times of nine county files in the manifest are approximate, and marked so. These files were first fetched by a trial and were written again from its zips by the program that is merged here.
- Terms of use, flagged and not decided (question Q156). The food permits' service states none. The state's page about the tax roll says that there are no restrictions "unless specified here: Ch. 119", the public records law, and does not mention programs. Jacksonville's download page states none, and the city's site policy claims copyright in "the Material on this website".
- A page of the food permits' department, titled "Internet Disclaimer", was not read, because the site's robots file keeps programs out. A person has to open it once.
- What 68 of the 70 type codes of the permits mean. Only vending machines and kiosks were read off the names. Which types may be shown as a store is for leg N2.
- The links that open one permit and one tax account were opened for one permit and one account. For the other 66 counties no such page was found.
- Jacksonville calls its monthly file "UNCERTIFIED TAX ROLL DATA". The roll it certified is of Oct 13, 2026.
- The slips of the investigation, all recorded in the access notes:
  - Two pages of the food department's main site were requested before its robots file was read, and that file keeps programs out.
  - The robots files of the two sites the tax roll comes from were read after the first download. They allow it.
  - A page of Duval's property search was opened before its robots file was asked for. The site has none. A page of a site where tax collectors publish bills was requested in the same step as its robots file. That site answered with a bot check, and nothing of it is used.
  - St. Johns County's own copy of the roll was fetched without writing down the files' addresses and the site's terms. It is deleted and not used.
  - One question asked for the contact name at nine stores of one chain. The answer was deleted, and no program asks for that field.
  - Ten whole zips, with the tax values and the exemption codes in them, stayed on the investigation's machine until 05:34 UTC on Dec 24, 2026, two working files made from them until 06:09 UTC, and the trial's other files with names or values from the rolls until 06:15 UTC.
- A privacy point, not a finding: the tax roll holds people's names and mailing addresses, some of them home addresses, and a small store's permit can carry its owner's name. They reach the disk (a folder git ignores), raw and staging, and no model past staging reads these tables yet. The fixtures hold names of businesses only. The one real street among their mailing addresses is that of a company's own store, and a test refuses any owner or street that is not on its list.
- What Duval's tables leave out: 358 accounts that only Jacksonville's newer file has, and the second and later addresses of 112 accounts with several sites, 169 addresses in all.
- The cost in section 5 and in script 30 is an estimate.
- That the two stores belong to the two companies this work expects was not confirmed by Andres (rule S1). No link is made in this leg.

### The review

REVIEW.md puts pull requests 2 to 5 at Medium tier (one reviewer each, and a security pass where `src/` changes) and 1 and 6 at Low (one quick pass). In the tables below, Important means that merging it would do harm, and a Nit is worth fixing and harmless.

**Round 1**, on Dec 24, 2026: the five reviewers found 30 Important problems and 14 Nits. The security pass found 2 Important ones, and a reviewer had found one of those too. None of them saw another's findings.

| Layer | Found | What changed |
|---|---|---|
| 1. Terms of use | 7 Important, 3 Nit. Among them: the note called all 45,006 permits stores; the slip with the contact field was on no record; the order in which the robots files were read was not told; `00000` was counted as a ZIP code | Both notes corrected, the slips written down, and Q156 now names three records and not two |
| 2. Food permits | 5 Important, 3 Nit. Among them: the description named a check against the service's own count that the program did not make; two dbt tests would have refused the new source and stopped a full build; an address could be sent on to another site | The program asks for the count first and compares. It refuses another site and reads at most once in seven days. A test ties the program's list of sources to dbt's |
| 3. Tax roll | 7 Important, 3 Nit, and the security pass found 2 Important, one of them the same as the reviewer's. Among them: the name of a county's second roll was refused, and that stopped every county after it; a zip the state replaces was never fetched again; files in UTF-8 were read as an older encoding, which damaged 11 names; a real mailing street stood in a fixture; the link on Jacksonville's page was not checked for its site | Each has a fix and a test. The nine files on disk were written again |
| 4. Raw load | 4 Important, 3 Nit. Among them: nothing compared the columns the programs write with the ones the COPY takes, although a comment said that the load by position was safe | An offline test compares them |
| 5. Staging | 7 Important, 2 Nit. Among them: an unreadable ZIP code looked like a missing one, which ruling R29 forbids; a line break stayed in 107 streets; a file loaded twice would have dropped every one of Jacksonville's names; empty tables passed every test | Each has a fix and a unit test. The rule for cut names became simpler, and 23 more faults were planted |

**Round 2**, the same day, read the fixes: 17 Important problems and 15 Nits. Most of the Important ones were sentences that claimed more than the diff or the evidence supports, and four were in the code. The security pass found no Important problem, 2 Nits and 3 problems that were older than the fixes.

| Layer | Found | What changed |
|---|---|---|
| 1. Terms of use | 5 Important, 3 Nit | The notes no longer call 41,625 permits stores, because 68 type codes are not understood. They quote the city's copyright sentence and the condition in the state's sentence, and they put every robots file that was read too late on record |
| 2. Food permits | 3 Important, 3 Nit | The description no longer says that the corrected program asked the live service for its count, because a small script did. A file dated ahead and an answer over 100 MB are refused. A test ties the second dbt list of sources to the program's |
| 3. Tax roll | 4 Important, 3 Nit | The name of a file says when the state last changed its zip, so a replaced zip is no longer refused for having an old name. No message holds a part of a row, and a refused file leaves nothing behind. `validate` needs all 67 counties and Jacksonville's file |
| 4. Raw load | 2 Important, 3 Nit | CHECK 1 counts misread rows, and the offline test also covers the manifest's load |
| 5. Staging | 3 Important, 3 Nit | The newest roll is the one whose zip changed last, `99999` counts as missing, only names of exactly 50 letters are marked in Jacksonville's file, and a new test finds a limit that one longer name would hide. 12 more faults were planted |

**Round 3**, the last one, read the fixes of round 2: 8 Important problems and 14 Nits. The security pass found no Important problem, 3 Nits and 1 problem that was older than the fixes. Two of the Important ones were in the code. The others were sentences and records.

| Layer | Found | What changed |
|---|---|---|
| 1. Terms of use | 2 Important, 3 Nit | Two working files made from the deleted zips were still on the machine. They are deleted, and the note gives the times. It now lists all six sites the investigation asked for a tax roll, with the order in which each robots file was read |
| 2. Food permits | 1 Important, 3 Nit | The description no longer says that the state permits every store that sells food. An answer that breaks off is refused, and so are pages that never end |
| 3. Tax roll | 2 Important, 3 Nit | A newer roll under a name the program does not know was passed over, and the command ended with 0. Now it stops the command, Jacksonville's page is refused when its newest file is more than 75 days old, and Jacksonville's names count only while its file is newer than the state's roll. Waits have a limit of two hours. Zips packed in an unexpected way and files whose lines run together are refused |
| 4. Raw load | 1 Important, 2 Nit | The description says what CHECK 1 on DuckDB does not show |
| 5. Staging | 2 Important, 3 Nit | The test of the cut names was in no model's build, and what it told the reader to do could not have cleared it. It now reads the model itself. On its first run it found Broward's 6,721 cut names without a mark, and the model's rule was changed. 4 more faults were planted |

**The last check**, of the fixes only, found 1 Important problem and 2 Nits, and nothing in layers 2, 4 and 5. It also went through every finding of round 3 and found that each fix does what was asked, apart from that one sentence.

| Layer | Found | What happened |
|---|---|---|
| 3. Tax roll | 1 Important: the description says that a roll with an unknown name stops both commands, and on Jacksonville's page a file under a wholly new kind of name does not. 1 Nit: the skip of a roll that was certified again covers the current year too | The pull request was stopped, and the finding went to Andres. On Dec 24, 2026 he said yes to correcting it. The description and the module now say what goes unnoticed on that page and for how long. The skip covers earlier years only, with a test |
| 3. Tax roll, the second last check, a fresh reviewer who read only this correction | 0 Important, 3 Nit, 1 Pre-existing. The corrected sentence left out the preliminary roll of July, which has no date and stops nothing; two open cases of the new skip and the shortened descriptions were not under "Not verified". The commit message of pull request 3 and the row of round 3 above still say that such a file stops the command | The Nits are fixed. The commit message and the row stay as they were, and this table corrects them |
| 1. Terms of use | 1 Nit: the description's time for the last deleted file was six minutes early | Corrected, and no reviewer read that |

**This closing pull request** had one quick pass: 2 Important problems and 3 Nits, all fixed. The title and this report's heading said that the records are ready to load, while 49 counties were missing. Rule 4 said more about Jacksonville's page than the code does. The Nits were rule 2, which holds for the tax roll program only, two items missing under "Not verified", and a count of the security pass.

## 5. Credits used

None yet. 🟡 The first load is estimated at under $2: a few minutes of the X-Small warehouse and about 60 MB of storage. No monthly cost is added until a schedule exists.

## 6. Open decisions for Andres

1. Q156: may the three records be used while a lawyer has not answered? I recommend to keep building under the same working rule as DBPR's files (R10). That recommendation does not settle the question, because a source's terms are flagged here and never decided.

## Follow-ups

- Run script 30 on the Mac when all 67 counties are on disk, then `dbt build` for the three staging models.
- Measure the cut names, the missing ZIP codes and the second rolls again on all 67 counties.
- Leg N2: tie each store to its company, and show it.
