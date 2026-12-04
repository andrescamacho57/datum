# Leg F2: the name search reads trade names

Branch `leg/f2-search-trade-names`, which sits on leg F1's branch (`leg/f1-fictitious-names`, pull request 38), itself from `origin/main` at `419ca99` · run on Dec 4, 2026 · risk tier **High** · status: **built, with every check passing, and reviewed in three rounds and a fix-only check. The review found 8 Important problems, all fixed, 17 smaller ones and 1 older one. Pull request 38, leg F1, merges first**

A trade name is a name a business trades under that is not its registered name. The state calls it a fictitious name. Leg F1 built the mart `company_trade_names`, which says which company is registered with the state to trade under which name. This leg copies that table to Postgres, the database the app reads, and makes the name search look among a company's active trade names as well as among registered names. The brief is `docs/prompts/fictitious_names.md`.

**The short version**

- **The gate passed, and nothing moved.** The gate is rule S17 of the Florida brief: no checked case may get worse, by rank or on the page, against `main`. All 13 checked cases stand exactly where they stood. The 16 draft cases, which are not part of the gate, also stand where they stood (counts only: 0 up, 0 down, 16 stayed).
- **`chic fil a durbin` still puts the brand's head office first, and now shows one operator.** The extraction step read the note as the brand alone, with no city, as it did on Dec 2. The page lists the brand's own company first, three more companies that have the brand in their registered name, and fifth a company that is registered to trade under exactly the brand's name. The company whose trade name holds the brand and BARTRAM PARK is not on the page, because the place never reached the search (question Q82).
- **With a city, the brand's operators in that city come first.** The live search for the brand and Jacksonville listed four companies whose principal city is Jacksonville or begins with it, each registered to trade under a name that holds the brand, above the brand's own company in Atlanta. Before this leg none of the four could be found by the brand at all.
- **My first version of the order was wrong, and the gate did not catch it.** It let a trade name count as much as a registered name. It passed the gate, and then the live search listed four operators above the brand's own company, the only Strong match on the page, and 6 of the 16 draft cases moved down. I replaced it before review. Section 3 and question Q80 tell it in full.
- **Postgres holds the mart, row for row.** 477,635 rows were exported and 477,635 are loaded. The narrow table the search reads holds the 477,156 active registrations that have an expiration date. The loader's own SQL and Python give the same simplified name for every one of them.
- **The name search is as fast as it was.** The p95, the time that 95 of every 100 searches beat, is 666 milliseconds on the same 210 searches as legs C2, D1 and D3, against a target of 1 second. `main` measured 768 the same way.
- The offline tests pass: **689**, of which 35 are new in this leg.
- **All 5 allowed live extraction calls were made**, the last one for `chic fil a durbin` again on the final code. Credits: about 0.07 🟡 of the 0.84 that legs F1 and F2 used together, which is under the 2 credits at which the brief says to stop.

**What is left for Andres**

1. Five open decisions, Q80 to Q84, each with a working rule that is followed until he answers. They are in section 6. Two of them are about sentences a contractor reads that Andres has not seen.
2. `chic fil a durbin` is still not a test case. Rule S1 says a case enters the test set only when Andres has checked its expected company, and leg F1's report says which registration to look at.
3. His local Postgres already holds the two new tables, because this leg loaded them. `main`'s code does not read them, so nothing changes for him until this pull request is merged.

---

## 1. What I built

### The picture

```
Snowflake: DEV_MARTS.COMPANY_TRADE_NAMES  (leg F1: 477,635 rows, every owner a company)
        │  snowflake/26_export_trade_names.sql: unload to the stage, and write the counts file again
        ▼
data/export/company_trade_names/*.csv.gz  +  data/export/export_counts/
        │  src/datum/load_postgres.py: load, count, build the narrow table, index, swap in one transaction
        ▼
Postgres: company_trade_names          the full rows (source address, fetch time, status, dates)
          company_search_trade_names   narrow: company, registration, simplified name, expiration date
        │                              with a trigram index on the simplified name
        ▼
src/datum/search.py   search_pool():  registered names near the typed name   (as before)
                                    + active trade names near the typed name  (new)
                      rank():         one list, rule S2's order with one step added
                      evidence():     one more line when the company has such a trade name
        ▼
the page: the card's line "registered with the state to trade under the name ...",
          with the registration's own source and fetch date
```

### Each piece in plain English

| Piece | What it does |
|---|---|
| `snowflake/26_export_trade_names.sql` | Unloads the mart to the stage that script 23 made, in a folder of its own, and writes the small file of row counts again with five rows, one per table. It leaves the other four tables' files alone, so a change to the trade names does not unload 13 million company rows again |
| `src/datum/load_postgres.py` | Takes a fifth table. It loads `company_trade_names`, refuses to go on unless the rows equal the count Snowflake wrote, and builds `company_search_trade_names` from the active registrations that have an expiration date. It checks that narrow table against the full one, builds a trigram index (an index that finds text by its three-letter pieces, which is what makes a search for a misspelt name fast), and swaps every table in one transaction, as before |
| `src/datum/search.py`, the retrieve step | `PostgresBackend.by_trade_name()` asks the narrow table for the active trade names near the typed name, with the same word-similarity test and the same order as the query for registered names. A registration whose expiration date has passed is left out on the day of the search |
| `src/datum/search.py`, the rank step | A company found through a trade name joins the pool. A company found both ways is in it once. Each candidate carries at most one trade name, the one that fits the typed name best, and remembers whether the question about registered names brought it back. The order is rule S2 with one step added, described in section 3 |
| `src/datum/search.py`, the level | Unchanged. `match_level()` reads the company's own name and city and no trade name (rule S4) |
| `src/datum/wording.py` | Three new sentences for a card, and one citation. Every sentence a contractor can be shown lives in this file |
| `src/datum/report_builder.py`, `_candidate.html` | The trade-name line is a fact of another record than the company's, so it is built with the registration's own source address and fetch time, and the card shows them beside the line (CLAUDE.md rule 3) |
| `src/datum/report.py`, the terminal | The terminal's list prints the same line with the registration's source and fetch date beside it. A report's line about how its company was identified, and the terminal's question about a Possible match, stand under the company's source, so they do not state the trade-name line at all |
| `evals/run.py` | The two older retrieve steps that the evaluation keeps for comparison read no trade names, so they still measure what leg C2 measured |
| `pipeline/models/marts/_exposures.yml` | The exposure, dbt's note of what reads a mart, now names `company_trade_names` |

The new sentences, and the one citation:

| Constant | Text | Where it is said |
|---|---|---|
| `EVIDENCE_TRADE_NAME` | registered with the state to trade under the name {trade_name} (fictitious name registration {registration_number}, which can be looked up at {source_url}) | On the card of a company the search found an active trade name for, with the source below |
| `TRADE_NAME_CITATION` | Florida Division of Corporations fictitious name registration {registration_number} | The source of that line |
| `EVIDENCE_NAME_NOT_FOUND` | not found by its registered name (similarity {similarity}/100) | In the place of "name is similar", for a company that only the trade-name step brought back and whose registered name lacks a typed word |
| `POSSIBLE_CAUTION_NOT_BY_NAME` | This is only a POSSIBLE match: the search did not find this company by its registered name, and nothing confirms it is the company you mean. | In the place of the usual caution of a Possible match, for the same company, on its card and at the top of its report |

The first sentence says what the register says and nothing more. It does not say the company uses the name, or that a shop with that name on its sign is run by the company. The last two came from the first review round: every other company on a list was found by its registered name, and a company that only a trade name brought back was not, so calling its name similar was false. The second round reworded both. The reason had said "similar to what you typed", and the number compares the registered name with the business name read from the note, which the page shows nearby. The caution had said "nothing else confirms", which on a report pointed at a reason the page never states. The second round also found that a company whose registered name holds every typed word could get the two sentences, when the registered-name step left it out because its limit of 200 companies was full. Such a company now gets the usual sentences. 🟡 Andres has not seen either sentence (question Q83).

## 2. Checks

### Check 1: the gate of rule S17

Rule S17 says a checked case is worse when its expected company drops by rank, drops on the page, or leaves the first five, or when a note that should be asked about gets a company. A step is kept only when no checked case is worse than on `main`. `main` was at `419ca99` when this leg started, and it still is.

One scratch script, which is not committed, ran every checked case and every draft case through two copies of the code against the same Postgres: `main` as it is, and this branch. The page column is the place among the five companies a page shows.

```
case  input                          rank main  rank leg page main  page leg pool main  pool leg  verdict
   1  ferguson ac boynton beach              1         1         1         1         1         1  stayed
   2  dinatale ventures                      1         1         1         1         1         1  stayed
   3  hughes financial ponte vedra           2         2         2         2        10        10  stayed
   4  automotive assurance grp               1         1         1         1        12        14  stayed
   5  surfside luxery homes                  1         1         1         1         1         1  stayed
   6  sadler holdings inc jax                1         1         1         1        27        27  stayed
   7  realy good beer                        -         -         -         -         0         0  stayed
   8  kromah properties                      2         2         2         2         6         6  stayed
   9  cinemark durbin park                   1         1         1         1        28        29  stayed
  10  the pool guy off race track rd      asks      asks         -         -         0         0  stayed
  11  v pizza orlando                        1         1         1         1       200       385  stayed
  12  v pizza lake buena vista               1         1         1         1       200       385  stayed
  13  8586 palm pwwy                         1         1         1         1         1         1  stayed
checked cases, main: 13 cases, top-1 10, in the top 5 12, wrong_match 2
checked cases, leg: 13 cases, top-1 10, in the top 5 12, wrong_match 2
checked cases made worse: none
```

The pool column shows the step at work: for a common name the search now ranks up to 385 candidates where it ranked 200, because the trade names bring up to 200 more.

The draft cases are Andres's 16 unchecked notes, which git ignores. They are given by count only.

```
draft cases, counts only:
group                        cases   up  down  stayed
address_only                     5    0     0       5
brand_and_city                   6    0     0       6
name_and_street                  5    0     0       5
ALL                             16    0     0      16
draft cases, main: 16 cases, top-1 8, in the top 5 12, wrong_match 7
draft cases, leg: 16 cases, top-1 8, in the top 5 12, wrong_match 7
```

**The first version of the order, which I replaced.** With the higher of the registered name's and the trade name's similarity counting for every company, the same script gave the same 13 lines for the checked cases, so that version passed the gate too. The draft cases showed what the gate could not:

```
draft cases, counts only:
group                        cases   up  down  stayed
address_only                     5    0     0       5
brand_and_city                   6    0     1       5
name_and_street                  5    0     5       0
ALL                             16    0     6      10
draft cases, main: 16 cases, top-1 8, in the top 5 12, wrong_match 7
draft cases, leg: 16 cases, top-1 7, in the top 5 10, wrong_match 8
```

I looked at why, by flags and scores and without reading a name. In each of the six, companies that are registered to trade under exactly the typed name had come to stand above the expected company, whose own registered name holds the typed words. Section 3 says what I changed and why the change does not depend on those cases.

### Check 2: the export

`snow sql -c datum -f snowflake/26_export_trade_names.sql`

```
| rows_unloaded | input_bytes | output_bytes |
| 477635        | 73010322    | 12407563     |      the mart, in 8 files
| 5             | 150         | 140          |      the counts file, one row per table

| STATUS    | ROWS_IN_MART |
| all       | 477635       |
| active    | 477157       |
| cancelled | 478          |
```

The counts file, as downloaded:

```
"TABLE_NAME","ROW_COUNT"
"company_search",12988435
"company_flags",9950
"company_possible_matches",0
"source_coverage",5
"company_trade_names",477635
```

### Check 3: the load into Postgres

`python src/datum/load_postgres.py` (13 minutes, almost all of it the company table and its indexes)

```
company_search_names: 12,988,435 rows built from company_search's 12,988,435; 0 only in company_search_names, 0 only in company_search
company_search_addresses: 12,988,435 rows built from company_search's 12,988,435; 0 only in company_search_addresses, 0 only in company_search
company_search_trade_names: 477,156 rows built from company_trade_names' 477,156 active registrations with an expiration date; 0 only in company_search_trade_names, 0 only in company_trade_names, 0 with no company in company_search
index company_search_trade_names_name_key_trgm: built in 1.9 seconds
table company_trade_names                              67 MB
table company_search_trade_names                       38 MB
index company_trade_names_pkey                         30 MB
index company_search_trade_names_name_key_trgm         23 MB
database total: 6520 MB
```

The loader swaps nothing in unless every table's rows equal the count in the file above, and it swapped. Counted again in Postgres afterwards:

| Table | Rows Snowflake exported | Rows in Postgres |
|---|---|---|
| `company_search` | 12,988,435 | 12,988,435 |
| `company_flags` | 9,950 | 9,950 |
| `company_possible_matches` | 0 | 0 |
| `source_coverage` | 5 | 5 |
| `company_trade_names` | 477,635 | 477,635 |
| `company_search_trade_names` (built from the 477,157 active rows, less the 1 with no expiration date) | | 477,156 |

The first real run of the loader failed, after about ten minutes, on a mistake of mine in the new fill statement: an `order by` that asked for a text order on a column number. Postgres refused it, nothing had been swapped, and the live tables were untouched. The statement now names the column, and I ran it and the check for real against the tables that run had left before I ran the whole loader again. The mart also changed three times while leg F1's review was running, so the loader ran four times in all, and the numbers here are the last run's.

Postgres uses the new index for the new query. `explain analyze` on the narrow table's part of it, with an invented name:

```
Limit  (actual rows=200 loops=1)
  ->  Bitmap Heap Scan on company_search_trade_names  (actual rows=200 loops=1)
        Filter: (('SUNNY SUBS'::text <% name_key) AND (expiration_date >= CURRENT_DATE))
        ->  Bitmap Index Scan on company_search_trade_names_name_key_trgm  (actual rows=280 loops=1)
Execution Time: 4.413 ms
```

### Check 4: the loader's SQL and Python agree on the simplified name

The narrow table stores each trade name simplified by a SQL expression in the loader. The rank step simplifies the same name with Python's `name_key()`. If the two disagreed, the pool would be filled by one rule and ranked by another, and no offline test would notice, because no test runs SQL. A scratch script read all 477,156 rows and compared them:

```
trade names compared: 477156 | same key in Python and in the loader's SQL: 477156 | different: 0
```

### Check 5: the live searches

I started the real app from this branch with a throwaway access code and with the shell's own `ANTHROPIC_API_KEY` unset for that one command, so that the app loaded its own key (leg D3's report explains why). Each search is one live extraction call. All five the brief allows were made: four while building, and one at the end on the final code. No checked case and no draft case was extracted again, and nothing was saved to a seed.

Four companies have the brand in their registered name, as question Q66 on `main` already counts. Every company on a page is given here by what it is, and none is named.

**Call 1, on the first version of the order: `chic fil a durbin`.** The extraction read it as the business name "Chick-fil-A", with no city. The page listed four companies that are each registered to trade under exactly the brand's name, all Possible, with registered names 47, 44, 41 and 35 of 100 similar to what was typed. The brand's own company, the only Strong match, was fifth. This is what made me replace the order.

**Call 2, on the order as built: `chic fil a durbin`.** The same reading. The page, top to bottom:

| Place | Level | Company | Why it is there |
|---|---|---|---|
| 1 | Strong | The brand's own company, in Atlanta | Its registered name is the typed name. It also has a trade-name line of its own |
| 2 | Possible | A company with the brand and one more word in its registered name, in Atlanta | Its name holds the typed words (90 of 100 similar) |
| 3 | Possible | Another company with the brand in its registered name, in Atlanta | The same (66) |
| 4 | Possible | An inactive company with the brand in its registered name, in another state | The same (60) |
| 5 | Possible | A company in another state whose registered name is nothing like the brand (47) | It is registered to trade under exactly the brand's name. The card says so, with the registration number and the state's search page |

After the first review round the fifth card reads differently, and the order is the same. Its first reason is now "not found by its registered name (similarity 47/100)", as the second round worded it, and its caution is the one for a company that only a trade name brought back. I checked that by running the same search with the extraction's own answer, with no new call to the API, and call 5 below shows it on the real app.

So what comes first is the brand's head office, as on Dec 2, and for the same reason: the note reached the search as the brand alone, and that company's registered name is the brand. What is new is the fifth card. The company that is registered to trade under the brand followed by BARTRAM PARK is not on the page. Its trade name is one of 108 in the mart that hold the brand, on 91 companies, and with no place and no city nothing sets it apart from the others.

**Call 3: the brand followed by `bartram park`.** The extraction read it as the brand alone again, with no city and no street, and the page was the same five. The place is in a trade name, and it never reached the search. Question Q55 already asks about a place the extraction drops, and question Q82 asks whether a place in a trade name should count.

**Call 4: the brand followed by `jacksonville`.** The extraction read it as the brand and the city Jacksonville. The page said that 5 companies on the list match at the level Likely, and listed:

| Place | Level | Company | Why it is there |
|---|---|---|---|
| 1 to 4 | Likely | Four companies whose principal city is Jacksonville, or begins with it, and whose registered names are 57, 62, 43 and 39 of 100 similar to the brand | Each is registered to trade under a name that holds the brand and a place in or near Jacksonville, and the city agrees. Each card shows the trade name, the registration number and the fetch date |
| 5 | Likely | The brand's own company, in Atlanta | Its registered name is the typed name, and its city is not the one given |

After the review each of the four cards begins "not found by its registered name (similarity N/100)", then gives the trade-name line with its own source, checked the same way with no new call.

Before this leg none of the first four could be reached by the brand's name. This is the case the leg was built for: a contractor who types a brand and the city of the client gets the companies that are registered to trade under the brand there. The level of each is Likely because its principal city agrees, which is rule S4 as it was, and the trade name moved no level.

**Call 5, at the end, on the final code (commit `2eb222d`): `chic fil a durbin` again.** The extraction read it as the brand alone, with no city, as before. The page is the page of call 2, in the same order: the brand's own company first and Strong, then three Possible companies with the brand in their registered name (90, 66 and 60), then the company in another state that is registered to trade under exactly the brand's name. The fifth card carries the caution "This is only a POSSIBLE match: the search did not find this company by its registered name, and nothing confirms it is the company you mean.", then "not found by its registered name (similarity 47/100)", then the trade-name line with the registration's own source and its fetch date of 2026-12-03, and the company's own source below with its own date. The first card also shows a trade-name line, because the brand's own company holds a registration too. The three cards between them carry the usual caution.

### Check 6: the speed of the name search

The target is a p95 under 1 second, with the stop rule of leg D3: if two different approaches both miss it, record the numbers and stop. As in legs C2, D1 and D3, the number for the report is the first run after Postgres is restarted. The 210 searches are the same ones: the 10 checked cases that are searched by name, and 200 company names drawn at random, with the same fingerprint, the short code for the whole list of names.

```
brew services restart postgresql@17
python -m evals.run --backend postgres --latency 200

latency over 210 searches (10 test inputs + 200 random company names, pool of 200):
  p50 135 ms   p95 666 ms   slowest 4617 ms
  searches over 1 second: 6 of 210
  fingerprint of the random names: 29e32d4a94b0a803614ddf7256322a37
```

| Run, each the first after a restart | p50 | p95 | Slowest | Over 1 second |
|---|---|---|---|---|
| This branch as built | 135 ms | 666 ms | 4,617 ms | 6 of 210 |
| This branch, the first version of the order (the SQL is the same) | 153 ms | 769 ms | 4,779 ms | 7 of 210 |
| `main` at `419ca99` | 156 ms | 768 ms | 5,188 ms | 6 of 210 |

The first approach met the target, so there was no second. The three runs differ by more than the change does: the second query adds a few milliseconds, as check 3 shows, and the spread between two runs of the same code is about 100. 🟡 I did not repeat any run to measure that spread properly.

### Check 7: the offline tests

```
$ pytest
689 passed in 4.92s
$ ruff check src tests evals
All checks passed!
```

Leg F1's branch has 654 tests. The 35 new ones are 24 in `tests/test_search.py`, 7 in `tests/test_load_postgres.py`, and 1 each in `tests/test_report_builder.py`, `tests/test_web.py`, `tests/test_evals_run.py` and `tests/test_report_cli.py`. One existing test had a pinned value changed: it spells out rule S2's sort key, which now has six parts where it had four. No test reads Postgres or the network.

**Each new test fails when the code it guards is broken.** After the first review round, which found five tests that could not fail, I ran 13 mutations, each a one-line fault put into a scratch copy of the code, and ran the tests on it. All 13 were caught: the fourth part of the order reading the wrong similarity, the third part reading the wrong flag, the trade-alone rule forgetting a company only the trade step found, the choice of a trade name ignoring whether it holds every word, each of two conditions of the loader's check deleted, the card showing the company's fetch date beside the registration, the trade line given to every caller, a trade-only company called similar, the terminal printing no source beside the line, the card always showing the usual caution, and two faults in how a near trade name is handled. The second review round then found one more fault that no order test caught, the trade-alone rule forgetting a company that both steps found. I added an order test for it and a test for the company that the registered-name step leaves out at its limit, and ran three more mutations, which the two new tests catch. The third round found that the second of those tests could not tell the rule from three look-alikes (a substring check, a prefix check and a similarity cut-off), and that two ways a company can stand lower had no order test. I widened the test, added two order tests, and ran seven more mutations: the three look-alikes, the rule removed, a cut-off one point lower, the order taking the higher of the two similarities, and the fourth part of the order reading the registered name. All seven are caught. That is 23 mutations in all.

## 3. Decisions I made and why

**The order.** Rule S2 orders the candidates by three things: a company whose name holds every typed word comes first, then a company in the city given, then the higher similarity. A company found through a trade name needs a place in that order, and the brief does not say where. This is what is built:

| Step | What comes first | New in this leg? |
|---|---|---|
| 1 | A company whose registered name holds every typed word, or one of whose active trade names does | The trade name is new |
| 2 | A company whose principal city agrees with the city given, or whose name holds that city's words | No |
| 3 | A company the search has by its own registered name, before one it has through a trade name alone. That is a company whose own name does not hold every typed word, and whose trade name does or which only the trade-name step brought back | New |
| 4 | The higher similarity: of the trade name for a company that is there through a trade name alone, and of the registered name for every other | The trade name is new |
| 5 | The higher similarity of the registered name | New. It only matters among companies that are there through the same trade name |
| 6 | The lower document number, so that a rerun cannot flip two equal candidates | No |

For a company with no trade name, steps 3 and 5 change nothing, so two such companies stand in the order they had. A company's place can still change in two ways, and the first review round made me say so. With a city given, companies in that city that trade under the typed name now stand above a company elsewhere, because the city comes first. And a company the search already found, whose own name lacks a typed word, moves up when its trade name holds them all. No checked case and no draft case is in either situation, which is why none moved.

**How I got there, which matters for trusting it.** My first version had no step 3 and took the higher of the two similarities in step 4 for every company. I chose it before measuring anything, it passed the gate, and I then saw two things. On the live page a brand's four operators stood above the brand's own company. And 6 of 16 draft cases had moved down. Both have one cause that has nothing to do with any case: a trade name has no legal ending, so a trade name that is exactly the typed name measures 100, and a registered name that is exactly the typed name measures less, because the comparison reads its ending as well. A brand with a hundred operators then puts a hundred companies above its own. I tried one narrower repair first, which counted an exactly matching registered name as 100. It broke five existing tests, because it changed the order `main` gives to companies that have nothing to do with trade names, so I dropped it. The rule as built has one reason, and it is a reason about records and not about cases: a company's own name is its own record, and a trade name is another record, which says only that the company is registered to trade under it. 🟡 I did read the draft counts before I chose it, and a reviewer should weigh that. Question Q80 puts the choice to Andres.

**Other decisions**

| Decision | Why | Tradeoff |
|---|---|---|
| A new export script, and script 23 untouched | Adding the table to script 23 would unload 13 million company rows again each time a trade name changes | Two scripts, and an order to remember: script 23 empties the whole stage, so on a full refresh it runs first |
| The whole mart is exported, the 478 cancelled rows included | The rows in Postgres then equal the rows in the mart, and the check needs no condition to explain | Postgres holds 478 rows the search never reads |
| A narrow table for the search, as the name and address searches have | The index is built on a small table, and the full row is fetched by its key only for the candidates kept | One more table to keep in step, which the loader checks before the swap |
| "Active" also means the expiration date has not passed, on the day of the search | A page must not say a company "is registered" under a name whose registration ran out. The state's letter can still say active | 23 rows today, and 60,084 on Jan 1, 2027 until the next snapshot is loaded. Question Q81 |
| The level reads no trade name | The brief says the match level keeps its rules (rule S4): a level is about the company's own record | A company found through a trade name is Possible unless its city agrees, beside a line that says it trades under a name like the typed one. Question Q83 |
| A company that only a trade name brought back is not said to have a similar name, in its first reason or in its caution | The search did not find it by its registered name, which can be nothing like what was typed (review round 1) | Two new sentences that Andres has not seen. Question Q83 |
| A company whose registered name holds every typed word is never given those two sentences | The registered-name step can leave such a company out at its limit of 200, and "not found by its registered name" beside a name that holds every typed word is true and misleading (review round 2) | It gets the usual reason and caution. Its place in the order does not change |
| The trade-name line is stated only where its own source is shown: the card and the terminal's list | It is a fact of another record, fetched on another day (CLAUDE.md rule 3). Review round 1 found it standing under the company's source on a report and in the terminal | A report on a company picked through a trade name says it was not found by its registered name, and does not say how it was found. Question Q84 |
| One trade name on a card, the one that fits best | A company can have hundreds, and a card is a few lines | The others are not shown |
| The trade-name line has its own source and fetch date on the card | It is a fact of another record than the company's (CLAUDE.md rule 3) | A card can show two sources |
| Rule S14, a place in a company's name, still reads the registered name only | The brief did not ask for more, and the place does not reach the search today anyway | Question Q82 |
| The report page of a company is unchanged | The brief asks for the search and its evidence list. A report's "checked" and "not checked" lists come from another mart, which leg F1 left alone | A report does not mention trade names |
| The evaluation's two older retrieve steps read no trade names | They are kept to compare against, and they would have picked the new step up by accident | None |
| The invented operator in the tests sits in a town that has nothing to do with the real case | A first draft of the tests used the town of the real operator of question Q66, which was closer to the real case than a public test should be | None |

## 4. What I couldn't verify, and open questions for Andres

### What I couldn't verify

1. 🔴 **Whether the order as built is the one Andres wants.** It is my choice between two, made after I had seen the first one fail on a live page and on the draft counts. The gate cannot tell the two apart, because no checked case is a brand with operators. Question Q80.
2. 🔴 **Which company runs the restaurant of `chic fil a durbin`.** The register says which company is registered to trade under a name. It does not say who runs a shop. The case is still Andres's to check before it becomes a test case (rule S1).
3. 🟡 **No checked case exercises a trade name at all.** The 13 cases stand where they stood because none of their expected companies is found through a trade name. The step is proven by offline tests on invented companies and by five live searches, and not by the evaluation.
4. 🟡 **The trade-name query is not run by any test.** It runs only against Postgres. One test pins its text word for word, check 3 shows it using the index, and check 5 shows it answering. Its filters for active and for the expiration date were not tried with a row that should be left out, because the loaded data holds no such row in the narrow table apart from the 23 expired ones, which I did not look up one by one.
5. 🟡 **What happens on Jan 1, 2027**, when 60,084 registrations pass their expiration date. Whether the state treats them as expired that day, and whether a renewed one shows its new date in the next snapshot, was not checked. Question Q81.
6. 🟡 **The spread between two speed runs** was not measured, so "as fast as it was" rests on three single runs that differ by about 100 milliseconds.
7. 🟡 **Leg F2's share of the credits** is an estimate from run times.
8. 🟡 **The page was read as text, not looked at.** I checked what the five pages say, by stripping the HTML. I did not open them in a browser, so how the second source reads on a card, and on a phone, is not checked.
9. 🟡 **The terms question is unchanged.** The trade names come from the same bulk files as leg F1, under the statement "for informational purposes". Whether that limits resale is still a lawyer's question, and nothing here decides it. Nothing in this leg touches the FCRA (Fair Credit Reporting Act).

### Questions added to `docs/open_questions.md`

Q80 to Q84. They are listed in section 6.

### The review

The tier is High, so each round was three reviewers reading in parallel (the order and the search, what a contractor reads, and the tests) and a fourth that verified every finding. Each round after the first read only the fixes of the round before.

| Round | What it read | Findings raised | Confirmed | Important | Smaller (Nit) | Older than the round (Pre-existing) |
|---|---|---|---|---|---|---|
| 1 | The whole leg, 7 commits | 15 | 14 | 8 | 6 | 0 |
| 2 | Round 1's fixes, 5 commits | 7, two of them the same point | 6 | 0 | 6 | 0 |
| 3 | Round 2's fixes, 5 commits | 7, two pairs of them the same point | 5 | 0 | 4 | 1, from round 1 of this pull request |
| Fix-only check | Round 3's fixes, 3 commits | 1 | not verified by a second reviewer | 0 | 1 | 0 |
| **All** | | | **25 and the fix-only check's 1** | **8** | **17** | **1** |

**Round 1** found 8 Important problems, and all are fixed.

- The trade-name line stood under the wrong source: on a report's line about how its company was identified, in the saved report, and in the terminal. It is a fact of another record, fetched on another day. It is now given only where the registration's own source and date stand beside it (commit `055effc`).
- A company that only a trade name brought back was still said to have a similar name, in its first reason and in its caution. Both now say the search did not find it by its registered name (`055effc`).
- A company that only the trade-name step returned, through a trade name that is near and lacks a typed word, had no test, and four one-line faults in how it is handled passed the whole suite. Looking at it showed that it was ordered by its own name, which has nothing to do with why it is there. It now stands after the companies found by their own names, within the same step, and tests pin it (`373da22`).
- Five more tests could not fail on the fault they guard: the fourth part of the order, a test of the third part that looked in one direction only, the choice of one trade name per company, two conditions of the loader's check, and the fetch date shown beside the registration on a card. Each has a case that fails now (`c1f2d17`, `055effc`).

Round 1's 6 smaller findings were these. The comments and question Q80 said that the companies the search already found keep their order, which holds only for two companies with no trade name, and the claim was narrowed (`373da22`, `7cfa4aa`). Question Q83 spoke of the card only, and the same pairing stood on a report and in the terminal (`7cfa4aa`). Question Q81 miscounted the trade names that can be searched (`7cfa4aa`). Four texts described the search as it was before the leg (`195b391`). The rule that simplifies a name was written once in SQL and once in Python with nothing tying them, and it is now one constant with a test that the loader's statement holds it (`c1f2d17`). The last was answered with a reason and no change: swapping two pairs of keys in the loader's result passed every test, and the loader's own check compares the numbers behind those keys and stops when they differ, so the keys cannot be swapped on a run that passes. One more finding was rejected by the verifier: listing fictitious names among the sources not checked follows rule W5 as written.

**Round 2** found no Important problem and 6 smaller ones, and all are fixed.

- The reason said "similar to what you typed", and the number compares the registered name with the business name read from the note. It now reads "not found by its registered name (similarity N/100)" (`f21f117`).
- The caution said "nothing else confirms", which on a report pointed at a reason the page never states. It now reads "nothing confirms" (`f21f117`).
- A company whose registered name holds every typed word could get those two sentences, when the registered-name step left it out. It now gets the usual ones (`6047bef`).
- No order test depended on one half of the rule that says a company is there through a trade name alone. One does now (`3aaa216`).
- The list of ways a company can stand lower was incomplete, and one phrase read like a field that means something else (`52605a4`, `5ffb7f4`).

**Round 3** found no Important problem, 4 smaller ones and 1 older one, which went back to round 1 of this same pull request.

- The new test of round 2 could not tell the rule from a substring check, a prefix check or a similarity cut-off. It has a second case now (`8af9c8f`).
- The list of ways a company can stand lower, which round 2's fix called complete, missed two more. It now gives the four that are known, says that the sort key is the rule, and two order tests show the two new ones (`8af9c8f`, `cdb6f62`, `2eb222d`).
- Two docstrings were made false by round 2's fix, and three comments had been stale since round 1, which is the older finding (`cdb6f62`).
- **Not fixed, because it cannot be without rewriting history:** commit `f21f117` wrote two comments in `src/datum/wording.py` one commit ahead of the code they describe, which arrives in `6047bef`. At the branch's head they are true. Reverting `6047bef` alone would leave them false.

Round 3 left fixes, so one fresh reviewer read only those fixes, which is the fix-only check of `docs/review_process.md`. It found no Important problem, so the pull request does not stop. It found one smaller thing: three lines gave two causes for which the registered-name step can leave out a company whose name holds every typed word, and there is a third, a THE or an AND in the note that the name lacks. The lines now name the cause they share, the word-similarity cut-off (commit `7b4bd70`).

**What no reviewer read.** The commit that answers the fix-only check's finding, which changes two comments and two sentences of questions Q80 and Q83. The commit that adds this report and the review log. And the Human review section of the pull request as it stands: round 3's verifier read it and asked for eight corrections, which are made, and nobody has read it since.

**Two things about the commits themselves.** Commit `8af9c8f` holds two test changes, the wider test and the two order tests, under a message that names only the order tests, because the step that stages one change at a time failed on the first and the second commit took both. And the first version of the order, the one I replaced before review, is not in the history as a commit of its own: section 3 tells it.

## 5. Credits used

| | Credits |
|---|---|
| Legs F1 and F2 together, measured on the resource monitor `DATUM_MONTHLY` (2.98 before leg F1, 3.82 after the last export of this leg). The warehouse's own metering gave the same 0.84 when I read it again at the end of the review, and that reading itself costs about 0.02 🟡 | 0.84 |
| **Leg F2** 🟡: four runs of the export script, each a few seconds of the X-Small warehouse and the minute it stays awake afterwards | **about 0.07** |

The search, the gate, the speed runs and the load all run on the Mac's own Postgres and cost nothing. The five live extraction calls are five short requests to the Claude API on Andres's own key. The brief's stop line is 2 credits for the two legs.

## 6. Open decisions for Andres

Each has a working rule, which is my recommendation, and it is followed until he answers.

1. **Where does a company stand when it owes its place to a trade name (Q80)?** Today it comes after the companies that are there by their own registered name, within the same step, and the city still comes before both. A company can stand lower than before. Q80 lists the four ways that are known, and the review found my list short twice, so I no longer call it complete. The two main ones are what the leg is for: a company with no name that holds every typed word stands below every company with a trade name that holds them all, and with a city given a company in that city that is there through a trade name stands above a company elsewhere. The other choice is to let a trade name count as much as a registered name, which put a brand's operators above the brand's own company on a live page. My recommendation is the order as built, because a company's own name is its own record, and two companies with no trade name stand in the order they had.
2. **Should the search read a trade name whose expiration date has passed (Q81)?** Today it does not, which leaves out 23 rows now and 60,084 on Jan 1, 2027 until the next snapshot is loaded. The other choice is to keep reading them and to say on the page that the date has passed. My recommendation is to leave them out, because it claims less, and to load the January snapshot as soon as the state publishes it.
3. **Should a place inside a trade name count the way a place in a registered name does (Q82)?** Today it does not: rule S14 reads the registered name only. The place does not reach the search anyway, because the extraction drops it. My recommendation is to keep the rule as it is until he decides it together with question Q55, in a leg whose checked cases include a brand and a place.
4. **What should a page say about a Possible company that only a trade name brought back, and whose registered name lacks a typed word (Q83)?** Today its caution says the search did not find it by its registered name and nothing confirms it, and its first reason gives the similarity of its registered name without calling it similar. The usual sentences call the name similar, which is false for such a company. My recommendation is the two sentences as built, because they say what happened and claim nothing about the trade name. They are his to approve or to reword.
5. **Should a report, and the terminal's question, say that their company was found through a trade name (Q84)?** Today they do not, because both state their reasons under the company's source, and the trade-name line belongs to another record. The other choice needs a second sourced fact on a report's identification line. My recommendation is to leave it out until he decides, together with what the report's "Not checked" list should say about fictitious names.
