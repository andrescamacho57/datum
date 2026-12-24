# Leg M1: a state list gets its date from its file's name, and the newest list decides

A leg is one step of the build, delivered as a small stack of pull requests. This one is step 1 of the plan that Andres approved on Dec 24, 2026, to refresh every source on a schedule ([Refresh plan for every Datum source](https://claude.ai/artifact/8bqT15e9nimyk3DGCCKFNT), decision d39).

The state publishes two kinds of file. A full list comes about every three months and holds everything that is active. A daily file holds what was filed since. Until this leg Datum had loaded one full list of each kind, in October 2026, and the code relied on that in four ways: the date of the list was typed into the models, a second list would have been stored under the name of the first, nothing said what a second list replaces, and nothing checked that a list arrived whole.

- **A list is now stored under a name that starts with its date**, such as `20270103_FLRF.TXT`, and one macro reads the date from that name (ruling R26). A macro is a named piece of SQL that several models share.
- **The newest list decides.** A federal lien that the newest list leaves out is closed, and its card says which list. A trade name that the newest list leaves out is no longer shown. A contractor license is read from DBPR's newest file only (DBPR is the Department of Business and Professional Regulation, which licenses contractors).
- **A list that arrives broken stops the build**, and the tables of the last good build stay. The checks look for a list that is cut short, loaded twice, missing a file, or stored under a name with no date or an impossible one.
- **Nothing about a company changes on a report today.** One word leaves the sentence at the bottom of each lien card, and one sentence about where a date comes from is new (check 1). The other changes start to work on the day a second list is loaded.
- **Pull request 145, the licenses, the fourth of the six, is stopped.** The last check found one untrue sentence in its description, and Andres decides what happens (section 6). The code is not in question. Pull requests 5 and 6 sit on it and wait too.
- **No January 2027 list may be loaded before all five code pull requests are merged.** The first pull request takes away the test that stopped the build at a second lien list, and the rules that make two lists right for the liens, the trade names and the licenses come in the next three.

## 1. What I built

### The picture

```mermaid
flowchart TB
    A["State server and DBPR<br/>the same file names every time"] -->|"download, and the date goes in front of the name"| B["File on disk<br/>20270103_FLRF.TXT"]
    B -->|"PUT and COPY: a name that is new loads once"| C["Raw tables<br/>keep every list ever loaded"]
    C -->|"one row per file: date, loads, lines"| T{{"stg_datum__state_lists<br/>its tests stop the build when a list is broken"}}
    T -->|"every list model waits for the tests"| D["Staging<br/>kind: daily or full list, and the date"]
    C -->|"state_file_kind and state_file_date read the name"| D
    D --> E["Liens<br/>left out of the newest list: closed, and the card names the list"]
    D --> F["Trade names<br/>left out of the newest list: no row"]
    D --> G["DBPR licenses<br/>only the newest file is read"]
```

### The rule, exactly

1. A file name that starts with eight digits and a small letter is a daily file, as the state names it (`20261104flrf.txt.gz`). Every other name is a full list.
2. A full list's date is the eight digits in front of its name. It is the day the state wrote the files inside its zip, and the earliest of those days when they differ. DBPR dates its files nowhere, so the date in front of a DBPR name is the day of the download.
3. The lists loaded before this leg have no date in their names. The macro holds their dates, and they are the only dates written in the code: 2026-10-03 for the lien and trade name lists, 2026-10-07 for the company list and 2026-11-12 for DBPR's files.
4. Any other name gives no date, and a test stops the build.
5. A list covers the days up to its newest record, and not up to its own date. The list dated Oct 3, 2026 holds liens filed through Oct 1.
6. A federal lien is closed when the newest list leaves it out. A certificate of release now comes first as the reason. A lien that came in a daily file is closed this way only when the state published it before the last day the list covers, because a list can be cut before the last liens arrive (question Q155).
7. A release counts when its daily file is of the last covered day or later. When the list that still shows the lien as active holds the release itself, nobody can explain the two, and the lien is not shown, as before.
8. The card of a lien closed by a list says "Not on the state's list of active federal liens of" and the list's date. Its fetch time is the later of the two files the fact rests on.
9. The companies on a lien are read from the newest file that names it, so a company the state has taken off a lien is no longer linked to it.
10. A trade name has a row only when the newest list holds it or a daily file sent it after the last day the list covers. An owner change or a cancellation counts by the same day.
11. A license is read from DBPR's newest license file, whole. Discipline is read from the newest file of each fiscal year.
12. A list stops the build when it has fewer than 80% of the lines of the list before it (90% for the liens), when its date is later than the day we fetched it or more than 180 days earlier, and when no fetch day is known.
13. More than 1% of the liens, or of the trade names, missing from a new list with no reason on record stops the tables a report is made from.

### Files

| Layer | Branch | What it holds |
|---|---|---|
| 1. The date | `leg/m1-dated-files-1-list-dates` | `pipeline/macros/state_files.sql` and `state_lists.sql`, the table `stg_datum__state_lists` and its tests, the seven Sunbiz staging models, a test of the checks themselves, ruling R26 |
| 2. The liens | `leg/m1-dated-files-2-liens` | `int_federal_liens_status.sql`, `int_federal_lien_links.sql`, `macros/flag_rules.sql`, the sentence in `source_coverage.sql`, the test on missing liens, unit tests, ruling R6, questions Q36, Q101 and Q155 |
| 3. The trade names | `leg/m1-dated-files-3-trade-names` | `int_fictitious_name_status.sql`, the tests on changed owners and on missing names, unit tests |
| 4. The licenses | `leg/m1-dated-files-4-dbpr` | the two DBPR staging models, DBPR's names in the macro and in the table of the lists, the test on each kind of license, unit tests |
| 5. The downloads | `leg/m1-dated-files-5-downloads` | `src/datum/sunbiz_fic.py`, `evals/synth_build.py`, their tests, scripts 04, 13, 14, 17 and 24, `docs/access/sunbiz.md` |
| 6. This report | `leg/m1-dated-files-report` | this file, six rows of `docs/review_log.csv`, the Next list |

## 2. Checks

The whole stack was built on the real data four times on Dec 24, 2026, each time in separate test tables whose schemas start with `M1_`. Nothing was written to the tables in use, and the test tables were dropped. The numbers below are from the fourth run, on the final code, unless a check names another run.

**Check 1. Today's files give today's facts.** ✅ `dbt build` ended with exit code 0.

```
353 total | 350 success | 3 warn | 0 error        (32 models, 286 tests, 6 seeds, 29 unit tests)
```

The three warnings were there before this leg. Every table was then compared with the one in use, by the number of rows and by a fingerprint of all values (`HASH_AGG`). 33 of 37 tables are identical. The other four:

| Table | Difference |
|---|---|
| `company_flags` (24,213 rows) | 9,926 lien rows, in one sentence only: "federal lien files published through 2026-11-16" became "federal lien files through 2026-11-16" |
| `company_possible_matches` (9,649 rows) | the same sentence on 9,168 lien rows |
| two tables of test cases in `evals` | the tables in use hold an older load of the seed files, 10 rows and not 14 |

One sentence of `source_coverage` changed as well: "The last day covered by the federal lien files loaded" replaces "The date of the newest daily federal lien file loaded".

**Check 2. A rehearsal of January.** ✅ Pretend newer lists were made out of the real ones, with some records left out or changed on purpose, and loaded into a copy of raw. The build ended with exit code 0 and the same totals as in check 1.

| What the pretend lists left out or changed | What the build made of it |
|---|---|
| 56 federal liens | closed, and 35 cards went from open to closed |
| 99 trade names | gone |
| 310 trade names cancelled since October | gone from the list, and not shown |
| trade names hidden because of an owner change that the new list holds | 612 are back |
| 42 licenses | gone |
| 20 licenses turned inactive | 20 new flags |

All 56 liens came from the October list. No lien from a daily file was close enough to the pretend list's last day to test the rule of question Q155, so only unit tests cover it.

**Check 3. A broken list stops the build.** ✅ Each fault was planted in a copy of the pretend lists.

| Fault | The test that failed | What dbt skipped |
|---|---|---|
| half of the debtors' lines are gone (run 3) | `sunbiz_flr_debtors_lists_are_whole` | every lien model and `company_flags` |
| the events file did not arrive (run 3) | `sunbiz_flr_events_has_the_lists_of_sunbiz_flr_filings` | every lien model and `company_flags` |
| 1 lien in 20 is gone from all files (run 3) | `assert_few_liens_leave_the_list_without_a_reason` | `company_flags`. The table `int_federal_liens_status` was built |
| 1 trade name in 20 is gone (run 4) | `assert_few_trade_names_leave_the_list_without_a_reason` | `int_fictitious_name_status`, `int_fictitious_name_links` and `company_trade_names` |

In run 2 the second fault failed its test and stopped nothing, and that led to the table `stg_datum__state_lists` (section 3).

**Check 4. The edge between a list and the daily files.** ✅ None of the 19,177 registrations in the daily files is on the October trade name list. The daily lien files hold 178 releases: 171 are of liens on the October list, 5 of liens in an earlier daily file, and 2 of older liens that had left the list before. None is of a lien numbered in 2026 that we never saw.

**Check 5. Loading twice.** ✅ In run 1 the load statements of the scripts were run twice on test tables, first with 14 files and 35 rows, then with 28 files and 73 rows. The second time, each file was reported as skipped and no row was added. The changed download program was also run on the real files on Andres's Mac, reading only. It gave 2026-10-03 as the date of the list and found its two files, `FICFILE.TXT` and `FICEVT.TXT`.

**Check 6. The rules break when they are broken.** ✅ On invented data, outside Snowflake (DuckDB, a small database that runs on one computer), the rules were changed on purpose one at a time, and a unit test or the test of the checks noticed each change: 43 of 43 for the checks on lists, 38 of 38 for the liens, 20 of 20 for the trade names. 21 kinds of broken list were planted as well, seven of them in license files, and each was named by the test that should name it. No broken license file was tried in a real build.

**Check 7. The automated checks.** `ruff` passed, `pytest` passed (1,223 tests), and `dbt parse` passed.

## 3. Decisions I made and why

- **The date goes in front of the name, and not into a folder of the stage.** Scripts 13 and 14 had planned a dated folder. Snowflake's `METADATA$FILENAME` then holds the folder as well, and both the staging models and the fetch manifest go by the bare name, so a folder would have broken both. The cost is that a file on disk no longer has the state's own name, and the manifest row keeps the state's address for it.
- **The name, and not the newest date inside the file.** A record can carry a wrong date. The company list written on Oct 7, 2026 holds a company dated Dec 18, 2026.
- **The earliest day of a list's files.** A later day would claim filings that the list may not hold.
- **The last covered day counts as half covered.** A lien or a release that a daily file sent on that day or later is news. A trade name counts from the day after, because the October list held its last day whole. A lien could stay open one list too long because of it, and no open lien is closed by mistake.
- **An unknown name stops the build and is never guessed.** A guess would close liens or keep them open, and nothing on a page would look wrong. For DBPR a file with an unknown name even goes on top of the newest one, so that a test sees it.
- **One table for all the checks on lists.** The first design tested the raw tables, and some tests compared two of them. On the real data a failed test that read two raw tables did not stop the liens from being built (dbt 2.0.12), although [dbt's documentation](https://docs.getdbt.com/reference/commands/build?version=2) says that a model which needs everything the test reads is skipped. So every check now reads one table that all list models wait for. The cost is that one broken list also holds back the sources that are fine, until it is repaired.
- **80% and 90%, and not something tighter.** 125,950 of the 789,900 names on the October trade name list (16%) run out on Dec 31, 2026, so the January list will really be much shorter. The two 1% tests count only the records that should still be there, and so they can be tighter.
- **The program refuses two zips that are more than a week apart.** The state may replace one zip before the other. Datum would then store the old file under the new date.

## 4. What I couldn't verify

### Not verified

**The January lists**
- 🔴 How the January 2027 lists will look. The rules rest on one list of each kind. That all files of a list are written within a week, and that a list stops a day or two before its date, was seen once, in October 2026.
- 🔴 That a list repeats a daily owner event under the same number. If it does not, the test on changed owners stops the build on the first such list, and somebody looks.
- 🔴 The two limits of 1% are guesses until a second list has arrived. A trade name that was renewed counts as one that ran out, because the renewal gives no new date, and so the test on missing names can miss some.
- 🟡 Question Q155 narrows ruling R6, and it is a working rule until Andres decides it. The rehearsal held no lien that tests it.
- 🟡 A closed lien that the state dropped from its list still counts in the summary line of a report (question Q101, point 2). Until now every closed lien had a release.
- An owner event that a line break cuts in two inside a list would stop a right build. 30 records of October's trade name files were cut that way (question Q76), and a cut registration is left out of the search.
- A release filed after a list's newest lien, but held in that list's own events file, hides the lien's card, and a later file that repeats the same release does not bring it back. October's lists hold no such release.
- The caveat says that a release after the "through" date is not reflected. When a list's events reach a day further than its liens, one can be.

**What the checks do not see**
- A failed check on missing liens stops the flags and the possible matches, and not the table `int_federal_liens_status`, which the check reads. That table can then hold wrong closings until the next good build. A full build then skips the flags, but a build of the flags alone (`dbt build --select company_flags`) does not run that check and would use the wrong closings. So nobody should build the flags alone until the list is repaired.
- Other, older tests that read two tables may not hold models back either. The publishing step of the refresh plan (step 6) must ask for a dbt run with no failure at all.
- Two lists loaded before one build are compared only as the newest and the one before it. Run a build after each list.
- A discipline file that is short is not noticed. No page shows discipline yet (ruling R12). Its "through" date is one date for all fiscal years, also when one year was not downloaded again, and the license date is limited by the newest fetch of any DBPR file.
- A kind of license with 50 lines or fewer can disappear without a message. Two of the 29 kinds are that small.
- The "through" date of the liens does not move on a day whose events file is empty, so it can be a day too early and never too late.
- When the state changes only one debtor of a lien in a daily file, the other debtors come from that file too, or not at all. No such file has been seen.
- The exact fetch time of a list that closes a lien is marked as an estimate when the lien's own file is one.

**The downloads**
- The four lien files, the ten company files and DBPR's files still have to be renamed by hand, and nothing writes their row in the fetch manifest under a dated name. Without the row a test stops the build. The notes in scripts 04, 13 and 14 say so, and steps 2 and 5 of the refresh plan build it.
- A new zip of exactly the same size as the old one is taken for the old one and skipped, as before this leg.
- When the state has replaced only one of the two trade name zips, the download stops, and the daily files of that day wait too. The next day's run picks both up.
- A zip whose member is named `ficfile.txt` in small letters would replace `FICFILE.TXT` on a Mac disk, which does not tell the two apart. The security pass named it and did not count it as a finding.
- `evals/synth_build.py` starts the daily trade name files at the list's own date, and the model starts on the day after the list's newest registration, which can be earlier. It also lets an old daily company file win over a newer list, as it did before this leg. Only the invented test notes are drawn from it.

**Captured data and the live site**
- `tests/fixtures/report/` and the tests of the app still hold the old sentences ("published through" and "the newest daily federal lien file"). They are captures of November 2026, and a fixture is refreshed in a commit of its own.
- The live site reads Postgres, and nothing was exported or loaded there. The changed sentences reach it with the next export.

**The review itself**
- An Important finding is open: the description of pull request 4 is not true for a disciplinary file with no recorded fetch time (section 6). The same limit holds for the sentence "Without the row a test stops the build" above.
- No reviewer read the sentences that say pull request 4 is stopped, nor the sentences that were shortened in its description to make room for them.
- No reviewer read the commit that replaces the branch names in `docs/review_log.csv` with the numbers of the pull requests.

### The review

The AI review ran in three rounds on each pull request. For the High ones, three reviewers read the code in parallel, each with one hunt: a wrong link or status, a person's data past staging, and a test that cannot fail. One reviewer read pull request 5, and a security pass read its Python code. A problem that two reviewers found counts twice.

| Pull request | Round 1 | Round 2 | Round 3 | Last check, on the final text |
|---|---|---|---|---|
| 1. The date | 5 Important, 2 Nit | 1 Nit | 3 Nit | 1 Important, 2 Nit |
| 2. The liens | 4 Important, 7 Nit, 3 Pre-existing | 5 Important, 8 Nit | 3 Important, 6 Nit | 1 Important, 3 Nit |
| 3. The trade names | 2 Important, 4 Nit | 1 Important, 5 Nit | 4 Nit | 1 Important, 3 Nit |
| 4. The licenses | 1 Important, 5 Nit | 4 Nit | 4 Nit | 4 Important, 2 Nit |
| 5. The downloads | 1 Important, 3 Nit, 2 Pre-existing | 3 Nit | 3 Nit, and 0 from the security pass | 1 Important, 1 Nit |
| 6. This report | not written yet | not written yet | not written yet | 1 Important, 3 Nit |

The Nits of round 1 for pull requests 3 and 4 were counted again from the reviewers' notes and can be off by one or two.

What the rounds changed most:
- **Round 1:** the test on whole lists held nothing back, a list was compared by its date and not by the last day it covers, and nobody checked why a lien, a trade name or a kind of license was missing.
- **Round 2:** a release that the new list itself holds had closed a lien the list shows as active, and a trade name of an older list survived when two lists are dated a few days apart.
- **Round 3:** three reviewers found the same problem, and so did the run on the real data: one test still looked for the old words of the lien card.

Findings closed with a reason, and not with a change, are in the list above: the renewed trade names in the 1% test, the two cases about a list whose events reach past its liens, the small letters in a zip, the two about the discipline files, and the first day of the daily files in `evals/synth_build.py`.

The last check was made by fresh reviewers, one for each High pull request and one for the last two. They compared every finding of round 3 with the code and found each one fixed or closed as stated. All nine of their Important findings were about sentences in the descriptions and in this report, and none was about the code. The three that mattered most: a description said that a trade name stays in the search after its time ran out, which the search prevents by itself. Another left out that a failed check on missing liens holds back a full build only. A third said that a short disciplinary file stops the build. Every sentence was corrected, and four comments and rulings with them.

The fix-only check, which reads only the fixes made after round 3, found no problem in pull requests 3 and 5 and only Nits in 2 and 6. In pull request 4 it found 1 Important and 1 Nit, and that stops the pull request. Its description says that a DBPR file with no recorded fetch time stops the build. That is true for a license file. A disciplinary file is not in the table of the lists, so a test fails and the tables are already built. By rule Q65 nothing was changed after this finding, and Andres decides.

Three Nits of that check were left as they are. A unit test of the liens says "Two snapshots" and holds a third one, of Jan 1. The header of the test on kinds of license does not say where in the test an exception goes: after the macro's call, and not in the query above it. The number of Nits for pull request 2 looked too low, because the reviewer had put several small ones under one.

## 5. Credits used

About 1.5 Snowflake credits for the four proofs (0.30, 0.44, 0.41 and 0.28, the last one not final because Snowflake reports with a delay). The month stands at 2.33 of the 10 credits that the cap allows.

## 6. Open decisions for Andres

**What stopped pull request 4:** may its description be corrected? It would then say that a disciplinary file with no recorded fetch time makes a test fail while the tables are built. I recommend that, and no change to the code, because no page shows those records. The other way is to put the disciplinary files into the table of the lists, which needs code, a build on the real data and a new review.

1. Q155: is a lien from a daily file closed when the next list leaves it out, even when the state published it in the last days before that list? I recommend no: it stays open until the list after, because the October list held no lien filed later than Oct 1 although it is dated Oct 3.
2. Q101, point 2: does a lien that the state has dropped from its list still count in the summary line of a report? I recommend that it leaves the count, as a released lien does, and that this is built before the January list is loaded.
3. The new sentence on a card: "Not on the state's list of active federal liens of 2027-01-03." I recommend it as it stands, because it says what the record shows and does not say why.

## Follow-ups

- Steps 2 and 5 of the refresh plan write a fetch-manifest row for each file with a dated name, and put the date in front of the lien, company and DBPR files.
- Load the January trade name list as soon as the state publishes it: 60,084 of the 477,133 trade names a search can use run out on Dec 31, 2026. The search checks that date, so they leave it on Jan 1 by themselves, and the ones their owners renewed are missing until the new list is loaded.
- A daily file that is empty still counts as received. The daily lien event file of Oct 29, 2026 holds nothing, so a program that asks only the tables would call it missing.
- The limit of 10% that the refresh plan set for "this source changed too much" would stop on the January trade name list, which will be about 16% shorter. Step 5 needs a limit for each source.
- `SNOWFLAKE_REFERENCE.md` says that COPY loads a file again after 64 days. That needs a check against Snowflake's documentation.
