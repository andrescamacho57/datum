# Leg G1: a large synthetic evaluation of the search

Branches `leg/g1-synthetic-eval-1-key` (the answer key), `leg/g1-synthetic-eval-2-score` (the scoring) and `leg/g1-synthetic-eval-report` (this report and the review log rows), a stack of three from `origin/main` at `5175fe9` · run on the night of Dec 10, 2026 · risk tier **Medium** for the two scripts and **Low** for this report · status: **built, run and scored. No search, extraction, report or app code changed, and nothing was added to `pipeline/seeds/test_set.csv`.**

An evaluation is a fixed set of questions with known answers. Datum's has 14 cases that Andres checked by hand, which is too few to say how often the search finds a company. A synthetic evaluation gets its answers another way: each case starts from a company drawn at random from the state's register, so the company's document number is the answer, and a model then writes the note a contractor might type for it. This leg built one with 1,000 such cases and a second group of 500, and scored the search as it is on `main` today.

**The short version**

- **On 1,000 model-written notes the search put the right company first 589 times (58.9%) and showed it among the first five 729 times (72.9%).** It showed another company first 249 times (24.9%) and asked for more details 62 times (6.2%).
- **These scores are a ceiling, not an estimate.** A model wrote the notes, and a model's notes are tidier than a contractor's: they are spelled the way the style asked, they hold no half-remembered name, and they were written by someone looking at the register. Real notes will score lower.
- **The 14 checked cases are kept apart, on their own line: 11 first, 13 in the first five.** They are still the only cases that decide anything (rule S1 of the Florida brief, which says a case counts only when Andres has checked it).
- **The three most common reasons a company was not first** are that another company stood above it (134 cases), that the note was an address and an address is shared (110), and that the name search never had the company among its candidates (93). A fourth is close behind and is the cheapest to look at: the extraction step returned no business to search for 74 notes that named one.
- **Given five tries, the search finds almost every company.** In the panel, 100 companies each got five notes in five styles. For 91 of them at least one note put the company first, and for 98 at least one note showed it in the first five.
- **The extraction step is where a third of the lost names go.** It marked 74 of 800 name notes as naming no business, and for 44 more it returned a word the contractor never typed, by expanding an abbreviation or "correcting" a spelling that was right. Of those 44, 35 missed.
- **Cost.** About $0.62 🟡 in live Haiku calls (1,554 attempts at the plan's figure of $0.0004 a call), under the $0.70 Andres approved. No Snowflake credits.

---

## Results

### The scores

Top-1 means the expected company is first on the page. Recall at 5 means it is among the first five. wrong_match means the search showed a company first and it was not the expected one. Rule S17 of the Florida brief lists the ways a case can get worse and does not define wrong_match, so this is the definition `evals/run.py` has used since leg C2, unchanged. "Asked" means the app would show no company and ask for more details. "City typed" counts the notes that hold every word of the company's principal city, and "city dropped" counts those among them for which the extraction step returned no city. "Name dropped" counts the notes written from a name that the app would not search by name. The p95 is the time that 95 of every 100 searches take at most, over the cases that ran a search.

| Group | Cases | Top-1 | Recall at 5 | wrong_match | Asked | City typed | City dropped | Name dropped | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 200 | 133 (66.5%) | 156 (78.0%) | 45 (22.5%) | 17 (8.5%) | 13 | 0 | 22 | 1,880 |
| b, brand plus city | 200 | 147 (73.5%) | 163 (81.5%) | 33 (16.5%) | 7 (3.5%) | 181 | 8 | 9 | 1,261 |
| c, address only | 200 | 90 (45.0%) | 136 (68.0%) | 65 (32.5%) | 0 (0.0%) | 122 | 4 | 0 | 213 |
| d, trade name | 200 | 111 (55.5%) | 144 (72.0%) | 65 (32.5%) | 21 (10.5%) | 19 | 2 | 21 | 1,142 |
| e, typos | 200 | 108 (54.0%) | 130 (65.0%) | 41 (20.5%) | 17 (8.5%) | 10 | 1 | 22 | 992 |
| **All 1,000** | 1,000 | **589 (58.9%)** | **729 (72.9%)** | **249 (24.9%)** | **62 (6.2%)** | 345 | 15 (1.5%) | 74 (7.4%) | 966 |
| The 994 with `same_name_count` 0 | 994 | 586 (59.0%) | 725 (72.9%) | 247 (24.8%) | 62 (6.2%) | 342 | 15 | 74 | 942 |
| **The 14 checked cases** (`pipeline/seeds/test_set.csv`) | 14 | 11 (78.6%) | 13 (92.9%) | 2 (14.3%) | 2 (14.3%) | n/a | n/a | n/a | n/a |

Four things to know when reading it.

- **Taking out the ambiguous cases changes nothing.** Only 6 companies share their name with another active company, so the line for the other 994 is within 0.1 points of the line for all 1,000, and no style moves by more than 0.5 points. The per-style lines for the 994 are in check 5 of section 2.
- **The address style's top-1 and wrong_match are harder on the search than a page is.** An address page lists every active company at the address in document-number order and claims no first. Of the 200 address notes, the expected company was somewhere on the list for 150. For 56 notes the list held one company, and it was the right one 55 times.
- **The trade-name style is also ambiguous in a way `same_name_count` does not see.** For 28 of the 200 trade names, another company trades under the same name (19) or is registered under it (11). A note of the kind "the brand's name" cannot say which operator is meant. Those 28 scored 3 first and 13 in the first five, and the other 172 scored 108 first (62.8%) and 131 in the first five (76.2%).
- **The speed was measured once, and the name search was slower here than in earlier legs.** Over the 938 cases that ran a search the p95 was 966 milliseconds, the middle search took 122, and 42 searches took over a second. Over the 728 name searches alone the p95 was 1,261 milliseconds, which is above the 1-second target. Leg F2 measured 666 on its own 210 searches, most of which are whole company names. These notes are shorter and made of commoner words, which is what costs the index most, so the two numbers are not the same measurement, and one run cannot say whether anything got slower.

### Why a company was not first

`evals/synth_run.py` gives every case that was not first one cause, the step where it went wrong. The second column counts only the cases where the company was not in the first five either.

| Where it went wrong | Not first (411) | Not in the first five (271) |
|---|---|---|
| The company is on the page, below the first | 93 | 0 |
| The note named a business, and the extraction step returned no business to search | 74 | 73 |
| The company is on the address list, below the first | 60 | 14 |
| The name search found no candidate at all | 47 | 47 |
| The name search found candidates, and the company was not among them | 46 | 46 |
| The address search found no active company | 44 | 44 |
| The company was a candidate, ranked below the fifth | 41 | 41 |
| The address search listed other companies only | 4 | 4 |
| The note was an address, and the extraction step read a business name into it | 2 | 2 |

**The three most common causes, with the steps grouped by what would have to change.**

1. **Another company stood above the right one: 134 cases** (93 on the page and 41 below the fifth). In 117 of them the first company's registered name holds every word that was typed, so by the search's own order it has as good a claim. 59 of the 134 are trade-name notes. Since leg F2 a company that holds the typed words in its registered name stands above one that holds them only in a trade name, by design, and 51 of those 59 lost to exactly that.
2. **The note was an address, and an address is shared: 110 cases.** 60 companies were on the list and not first. 44 searches listed nobody: 36 of them because more than 50 companies are at the address, which the app answers with "too many to list", and the others because a word of the stored street was not typed or the city did not match. 4 listed other companies, and 2 notes were read as a name.
3. **The name search never had the company among its candidates: 93 cases** (47 with no candidate and 46 with other candidates). In 83 of them the name the extraction step returned holds a word that the registered name does not, and 42 are typo notes. A typo that changes a word leaves the search's word comparison with nothing close enough. In 11 the city stayed inside the business name.

**The fourth cause is the extraction step itself: 74 cases.** For 46 notes it returned a business name and marked the note as naming no specific business, and for 28 it returned no name. 62 were asked for more details and 12 were searched by address. The notes it turned away are often names that look like a place or a phrase: a name made of a city and a number, or of a first name and a street word. By recall at 5 this is the single largest cause (73 of 271).

**One more pattern cuts across these.** For 44 of the 726 name notes that reached the name search, the extraction step returned a word that was never typed and that the name does not hold: it expanded an abbreviation the wrong way or replaced an unusual spelling with a common word. 35 of those 44 were not first (80%), against 192 of the other 682 (28%). The prompt tells it to expand abbreviations and to fix obvious misspellings, and an invented brand name looks like a misspelling.

### The 20 worst misses

The worst kind of miss is a confident wrong answer for a company the search never looked at. These are the 20 cases, among the 994 unambiguous ones, where another company was shown first and the right one was not among the candidates at all, ordered by how many candidates the search did rank. The names in three rows are withheld because a company in the row is named after a person or a family, and the repo is public. No address note is among the 20. The full list, with every name, is in the local file `evals/synth_results.csv`.

| # | Style | What was typed | What the extraction step returned | What Datum ranked first | The right answer | Candidates ranked |
|---|---|---|---|---|---|---|
| 1 | a | `a&b 1950` | name "A&B", street "1950" | A & B, INC. | A&B 1950 LLC | 391 |
| 2 | d | `soma air` | name "Soma Air Conditioning" | SOLYMAR AIR CONDITIONING LLC | SOMA INTERNATIONAL ENTERPRISES, INC. | 387 |
| 3 | e | `cevrona miami` | name "Chevron", city "Miami" | CHEVRON 369 INC | CERVONA LLC | 382 |
| 4 | b | `d&r cleaning brandon` | name "D&R Cleaning", city "Brandon" | D.R. CLEANING SERVICES, LLC | D&R UNITED CLEANING SERVICES CORP. | 275 |
| 5 | a | `tropical prop key west` | name "Tropical Property Management", city "Key West" | TROPICAL PROPERTY MANAGEMENT, INC. | TROPICAL PROPERTIES KEY WEST, LLC | 273 |
| 6 | b | `truth be told archer` | name "Archer", no city | ARCHER, INC. | FLORIDA'S TRUTH BE TOLD INCORPORATED | 246 |
| 7 | a | `jjg healthcare svcs` | name "JJG Healthcare Services" | JSJ HEALTHCARE SERVICES, LLC | JJG HEALTHCARE SOLUTIONS LLC | 232 |
| 8 | d | `7 eleven store 37235 b` | name "7 Eleven", street "37235 b" | 7-ELEVEN INC | DAYTONA INVESTMENTS IX LLC | 230 |
| 9 | b | withheld: a surname, a profession and a city | the profession spelled out in full, city "Miami" | another firm of the same profession | withheld: a company named after a person | 223 |
| 10 | b | `storge a3g sarasota` | name "Storage A3G", city "Sarasota" | STORAGE AMERICA, LLC | STORGE A3G LLC | 218 |
| 11 | b | `peace of mind gibsonton` | name "Peace of Mind", city "Gibsonton" | PEACE OF MIND, INC. | withheld: the same three words, then a family's name | 218 |
| 12 | b | `fyerfly orlando` | name "Firefly", city "Orlando" | FIREFLY USA, INC | FYERFLY PRODUCTION SERVICES, INC | 215 |
| 13 | b | `biyuflorida tampa` | name "Biyu Florida", city "Tampa" | FLORIDA BIOFUELS, LLC | BIYUFLORIDA LLC | 215 |
| 14 | a | withheld: a surname, a letter and "svcs" | the letter expanded to "Air Conditioning" | a company with that surname and "Air Conditioning Services" | withheld: a company named after a person | 213 |
| 15 | a | `a p t p` | name "A P T P" | A P T CORP. | APTP, INC. | 212 |
| 16 | a | `classact miami beach` | name "Class Act", city "Miami Beach" | CLASS ACT FILM PRODUCTIONS, INC. | CLASSACT LLC | 211 |
| 17 | e | `meje invesments` | name "Meje Investments" | EJE INVESTMENTS LLC | M.E.J.E. INVESTMENTS LLC | 203 |
| 18 | a | `tpg parmers bev` | name "TPG Partners", city "Beverly Hills" | TPG PARTNERS LP | TPG PARMERS BEVERAGE, LLC | 202 |
| 19 | b | `fraternal order police tallahassee` | name "Fraternal Order Police", city "Tallahassee" | FRATERNAL ORDER OF POLICE FDLE LODGE 186, INC. | FLORIDA STATE LODGE FRATERNAL ORDER OF POLICE MEMORIAL FOUNDATION, INC. | 200 |
| 20 | b | `rj trading miami` | name "RJ Trading", city "Miami" | RJ TRADING CORPORATION | RJ WORLD TRADING LLC | 200 |

What the list shows, case by case:

- **The extraction step rewrote a word that was typed right** in rows 2, 3, 5, 9, 10, 12, 14 and 18. `cevrona` became Chevron, `storge` became Storage, `fyerfly` became Firefly, `bev` became Beverly Hills, and `prop` became Property Management where the name says Properties.
- **A name written as one word was split, or a split name was joined,** in rows 13, 15, 16 and 17. The search compares whole words, so `Class Act` does not hold the word CLASSACT.
- **A word of the name was taken as something else** in rows 1, 6 and 8: a number as a street, a place as the whole name, a store number as a street.
- **The typed words fit a longer name in another order or with a word between** in rows 4, 7, 11, 19 and 20. `rj trading` is not close enough to RJ WORLD TRADING for the first step to bring it back, and 200 other names were.

### The five-tries panel

The panel asks a different question: when a contractor can try again in another way, how often does at least one try work? It is 100 companies that qualify for all five styles, each with one note per style, written by five different writers.

| | By top-1 | By recall at 5 |
|---|---|---|
| Companies found by at least one of their five notes | 91 of 100 | 98 of 100 |
| Companies found by none | 9 | 2 |
| Styles that worked per company, on average | 2.86 of 5 | 3.43 of 5 |
| The style that worked most often | a, the sloppy legal name (74 companies) | a, the sloppy legal name (80) |
| The style that worked least often | c, the address only (44) | c, the address only (59) |
| Companies found by each style: a, b, c, d, e | 74, 64, 44, 48, 56 | 80, 71, 59, 70, 63 |

The panel's 500 notes scored 286 first (57.2%) and 343 in the first five (68.6%), which is close to the 1,000. Its companies all own a trade name and have a Florida street address, so they are not a random sample of the register.

**The nine companies no style put first.** The address notes are not shown, because a principal address can be someone's home, and two companies are not named, because their names may be a person's. Two of them, FATE'S MANGA LLC and SI FLORIDA LLC, were not in the first five for any note either.

| Company | a, sloppy | b, brand plus city | d, trade name | e, typos | What happened |
|---|---|---|---|---|---|
| PORT ORANGE 1 LLC | `port orange 1` | `port orange titusville` | `del taco` | `prot orange 1` | The extraction step read the name as the city Port Orange and returned no business |
| withheld: what may be a surname, and a place | withheld | withheld | withheld: it reads as an address | withheld | The name is a word and a place |
| FATE'S MANGA LLC | `fates manga` | `fates manga jacksonville` | `mimis manga` | `fates mnaga` | The search simplifies FATE'S to the two words FATE and S, and `fates` is neither. No candidate came back |
| AR REPAIR AND MAINTENANCE CONTRUCTION, LLC | `ar repair & maint const` | `ar repair miami` | `ar construction and remodeling` | `ar repiar and maintenance construction` | The registered name itself is misspelled (CONTRUCTION), so a note that spells it right does not hold that word |
| NIC - WINTER PARK, PLLC | `nic winter park` | `nic winter park` | `nuvia dental implant center` | `nic wintr park` | The extraction step returned the name "Nic" and the city Winter Park, and marked the note as naming no business |
| SI FLORIDA LLC | `si florida` | `si florida jacksonville` | `joes tailor` | `si flordia` | The extraction step returned no business name for any of the three |
| SATSHRI LLC | `sat shri` | `satshri summerfield` | `little orange groceries` | `satshir summerfield` | One word typed as two, and a city left inside the name |
| CH5-EAGLE RIDGE, LLC | `ch5 eagle ridge` | `eagle ridge naples` | `eagle ridge golf club` | `ch5 eagel ridge` | Other companies hold the same words |
| withheld: what may be a given name, and "Enterprises" | withheld | withheld | withheld: it may be a given name | withheld | Other companies hold the same words |

The last column is my reading of each company's five lines in `evals/synth_results.csv`, and nobody has checked it.

---

## 1. What I built

### The picture

```
data/raw/sunbiz (cordata.zip, daily files, fictitious names)      Postgres: company_flags
            |                                                              |
            +------------------ evals/synth_build.py draw <----------------+
                                        |
                     evals/synth_companies.csv   (the answer key: 1,500 rows, 1,100 companies)
                                        |
                 15 writers on Sonnet, 100 rows each (register fields and a style, nothing else)
                                        |
                          evals/synth_build.py assemble   (refuses a note that breaks a rule)
                                        |
                 evals/synth_cases.csv (1,000)      evals/synth_panel.csv (500)
                                        |
                 src/datum/extract.py, the app's own extraction call (Haiku, 1,500 notes)
                                        |
              evals/synth_extracted.csv              evals/synth_panel_extracted.csv
                                        |
          evals/synth_run.py  ->  evals.run.run_cases()  ->  the search the web app calls, on Postgres
                                        |
                 evals/synth_scores.md (the tables)      evals/synth_results.csv (one line per case)
```

Every `evals/synth_*.csv` and `evals/synth_*.md` file is ignored by git and stays on the Mac. They hold real company names and principal addresses that nobody has checked.

### Each piece in plain English

**The answer key (`evals/synth_build.py draw`).** It reads the raw Sunbiz files under `data/raw/sunbiz` and no Snowflake. The repo has no Python parser for these files, because staging cuts them in SQL, and so the script carries the field positions of the four staging models, and a test reads those models' text and fails when a position differs. It keeps only an active company filed before Jan 1, 2026, and draws 200 for each of five styles:

| Style | What the note is | Which companies qualify |
|---|---|---|
| a | A sloppy legal name: the suffix dropped, abbreviations, lower case | Any company |
| b | A brand plus a city | A company whose principal city is known and in Florida |
| c | An address only | A company in Florida whose principal address begins with a house number and has a street word to compare, by the search's own `street_parts()` |
| d | A trade name | A company that owns an active fictitious-name registration, all of whose owners are companies |
| e | Typos: one or two wrong, missing or swapped letters | A company whose name has five letters or more |

- **The draw is fixed by a seed and by nothing else.** SHA-256, a function that turns a text into a long number, is given the seed (42) and the document number, and each style reads its own ten digits of the result as the company's draw key. A style takes the companies with the smallest keys among those that qualify. The same files and the same seed always give the same companies, whatever order the files are read in.
- **At least 100 companies have a flag.** In each style the first 20 places go to companies that have a federal tax lien or a DBPR (Department of Business and Professional Regulation) license flag in the Postgres table `company_flags`. That gave exactly 100 of the 1,000.
- **`same_name_count`** is how many other active companies share the company's name once it is simplified and its legal suffix is removed, which is the search's own exact-name comparison. A case whose count is above 0 is ambiguous by construction, because a note that drops the suffix cannot tell the two apart. Only 6 of the 1,000 are.
- **A trade name is taken only from a registration that is the company's own.** The registration must be active with no cancellation date, run to Dec 31, 2027 or later, have only company owners, name the company by its document number, and give an owner's name that agrees with the company's legal name. A registration owned only by a person is never read past the function that checks this.
- **The panel** is a second group of 100 companies, drawn the same way, that qualify for all five styles. Each gets five notes, one per style, which is 500 notes.

**The notes.** Fifteen subagents on Sonnet wrote them, 100 each, each in a fresh context. Ten wrote the 1,000 cases, 20 of every style each. Five wrote the panel, arranged so that no writer wrote two notes for the same company. A writer was given one file that held a style and a company's register fields (its legal name, the first line of its principal address, its city and its state, and its trade name only for a trade-name note) and was told to write what a trade contractor would type on a phone, in 2 to 7 words, never the legal name copied exactly. It was given no document number and saw none of Datum's code or results. Sonnet wrote them because the extraction step is Haiku, and a note should not be written by the model that reads it. `evals/synth_build.py assemble` then joined the notes to the key. It refuses a note that is not 2 to 7 words or that is the legal name copied, and it refused none of the 1,500.

**The extraction.** Each note went through `extract_fields()` in `src/datum/extract.py`, the call the app makes, on `claude-haiku-5-5`, and the result was saved.

**The scoring (`evals/synth_run.py`).** It sends each case where the web app would send its note, with `run_cases()` from `evals/run.py`: the name search, the search by address, or no search at all when the app would ask for more details. Top-1, recall at 5 and wrong_match are that module's own, so a synthetic case is scored exactly as a checked case is. It calls no model. It adds the ask rate, how often the extraction step dropped a city or a business name, the p95 search time and a cause for every case that was not first.

### Files

| File | What it is |
|---|---|
| `evals/synth_build.py` | Draws the answer key from the raw files, writes one file per note writer, and joins the notes to the key |
| `evals/synth_run.py` | Scores a file of cases and prints and saves the tables |
| `tests/test_synth_build.py`, `tests/test_synth_run.py` | 37 offline tests, which read the invented fixtures and open no database or connection |
| `tests/fixtures/sunbiz_cor/` | Two small files of invented companies in the corporate layout, with a README |
| `tests/test_fixture_privacy.py` | Learns the corporate layout, with six cases that prove the new check can fail |
| `.gitignore` | Three patterns: `evals/synth_*.csv`, `evals/synth_*.md`, and `evals/synth_*/` for the folders the writers' files and notes are in by default |
| `docs/open_questions.md` | Question Q90 |

---

## 2. Checks

Each check is a command and what it printed. `$MAIN` stands for the main checkout, `~/Work Streams/datum`, where `data/` and the virtual environment live. The commands ran from the leg's worktree, a second working copy of the repo on its own branch.

### Check 1: the draw

```
$ python -m evals.synth_build draw --raw-dir "$MAIN/data/raw/sunbiz" --batches <a scratch folder>
5474 companies have a flag in Postgres, and 338746 own a registration that may be drawn
drew 1000 cases and 500 panel cases: 100 of the 1000 have a flag, and 6 share their name with another active company
wrote .../evals/synth_companies.csv and 15 writers' files in <the scratch folder>
143.37s user 5.52s system 163% cpu 1:31.05 total
```

The two paths are shortened here. The draw took a minute and a half.

### Check 2: the key agrees with Postgres

A scratch script compared the key with the Postgres copy of the register, which was loaded from Snowflake's marts and not from the raw files, so the two took different roads to the same companies.

```
rows 1500 main 1000 panel companies 100 distinct companies 1100
per style Counter({'a': 200, 'b': 200, 'c': 200, 'd': 200, 'e': 200}) flag per style Counter({'a': 20, 'b': 20, 'c': 20, 'd': 20, 'e': 20})
writers [('1', 100), ('2', 100), ('3', 100), ('4', 100), ('5', 100), ('6', 100), ('7', 100), ('8', 100), ('9', 100), ('10', 100), ('11', 100), ('12', 100), ('13', 100), ('14', 100), ('15', 100)]
panel: max notes per (writer, company) 1
in company_search 1100 of 1100
active 1100 same name 1100 same address 1100 same city 1100 filed before 2026 1100
style d rows 300 pairs in company_trade_names active 298 main 198 panel 100
expiration range in mart (datetime.date(2027, 12, 31), datetime.date(2031, 12, 31))
main with a flag row in company_flags 100 key says 100
```

A second scratch query counted each drawn company's namesakes in Postgres, with the search's own suffix pattern, and printed `companies 1100 agree 1100 differ []`.

Two of the 200 trade names in the 1,000 are not in Datum's mart `company_trade_names`. The raw register ties them to their company by number and by name, and the mart's link rule kept them out. One of the two was a miss and the other was found by another road.

### Check 3: the notes

```
$ python -m evals.synth_build assemble --notes <the scratch folder of notes>
wrote 1000 cases to .../evals/synth_cases.csv and 500 to .../evals/synth_panel.csv
```

Over the 1,000 notes, 260 have two words, 326 three, 249 four, 141 five, 22 six and 2 seven.

Each of the 15 writers made exactly two tool calls, one read and one write, by the count the harness reports for a subagent.

### Check 4: the extraction

- Postgres answered before the step (`pg_isready`: accepting connections), so it was not restarted.
- The first call failed with `AuthenticationError`, and the command was run again with `env -u ANTHROPIC_API_KEY` in front, as the brief said to.
- The first full run stalled after about 45 calls on each of its two files, with no network traffic for 50 seconds. I stopped both. The file of the 1,000 lost its unsaved rows, which was about 50 paid calls 🟡. A scratch driver then called the same `extract_fields()` one case at a time, with a 30-second limit on each call, a row saved after each, and a hard cap on attempts. It needed no retry.

```
evals/synth_panel_extracted.csv 500 rows 500 ids twice: [] models: {'claude-haiku-5-5'}
1001 rows 1000 ids; twice: ['742']
the two rows agree: True
finished: 458 extracted in 458 attempts        (the panel)
finished: 514 extracted in 256 attempts        (the 1,000, from the front)
finished: 514 extracted in 259 attempts        (the 1,000, from the back: the two runs shared the 514 cases that were left)
```

The attempts add up to about 1,554, against the limit of 1,700 that Andres set for this leg: 1 with the refused key, 2 to try the command, about 93 in the stalled run (43 counted and about 50 estimated 🟡), 485 by the driver before I split the rest in two, 458 for the panel, and 256 and 259 for the two halves. Case 742 was extracted by both halves at the moment they met, and its two rows are the same.

### Check 5: the scoring

```
$ python -m evals.synth_run          (5 minutes 48 seconds, no API call)

The 994 cases whose company shares its name with no other active company (same_name_count is 0)
| group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |
| a sloppy legal name | 197 | 132 (67.0%) | 154 (78.2%) | 43 (21.8%) | 17 (8.6%) | 12 | 0 | 22 | 1880 |
| b brand plus city | 198 | 145 (73.2%) | 161 (81.3%) | 33 (16.7%) | 7 (3.5%) | 179 | 8 | 9 | 1035 |
| c address only | 199 | 90 (45.2%) | 136 (68.3%) | 65 (32.7%) | 0 (0.0%) | 122 | 4 | 0 | 224 |
| d trade name | 200 | 111 (55.5%) | 144 (72.0%) | 65 (32.5%) | 21 (10.5%) | 19 | 2 | 21 | 1142 |
| e typos | 200 | 108 (54.0%) | 130 (65.0%) | 41 (20.5%) | 17 (8.5%) | 10 | 1 | 22 | 992 |
| ALL | 994 | 586 (59.0%) | 725 (72.9%) | 247 (24.8%) | 62 (6.2%) | 342 | 15 | 74 | 942 |

The panel: 500 notes for 100 companies
| a sloppy legal name | 100 | 74 (74.0%) | 80 (80.0%) | 17 (17.0%) | 6 (6.0%) | 8 | 1 | 6 | 701 |
| b brand plus city | 100 | 64 (64.0%) | 71 (71.0%) | 20 (20.0%) | 6 (6.0%) | 86 | 6 | 6 | 368 |
| c address only | 100 | 44 (44.0%) | 59 (59.0%) | 27 (27.0%) | 0 (0.0%) | 66 | 0 | 0 | 191 |
| d trade name | 100 | 48 (48.0%) | 70 (70.0%) | 41 (41.0%) | 7 (7.0%) | 11 | 0 | 8 | 482 |
| e typos | 100 | 56 (56.0%) | 63 (63.0%) | 17 (17.0%) | 8 (8.0%) | 15 | 1 | 8 | 274 |
| ALL | 500 | 286 (57.2%) | 343 (68.6%) | 122 (24.4%) | 27 (5.4%) | 186 | 8 | 28 | 402 |
```

The table for all 1,000, the causes and the panel's figures are under "Results" above, as the command printed them.

After the review's fixes the same command ran a second time, into scratch files, and a short script compared the two runs:

```
rows 1500 1500 identical apart from the timing column: True
tables identical apart from the p95 column: True
| ALL | 1000 | 589 (58.9%) | 729 (72.9%) | 249 (24.9%) | 62 (6.2%) | 345 | 15 | 74 | 1029 |
```

So no count moved, and the p95 of the second run was 1,029 milliseconds where the first was 966, which shows how much one run's timing can be trusted. The checked cases' line matches `python -m evals.run --backend postgres`, which printed 14 cases, 11 first, 13 in the first five and 2 wrong matches.

### Check 6: the offline tests and the lint

```
$ pytest -q
732 passed in 6.52s
$ ruff check src tests
All checks passed!
```

The suite had 689 tests on `main`. This leg added 43: 37 in the two new files and 6 cases of the fixture privacy test. 11 of the 43 were added to answer the review.

---

## 3. Decisions I made and why

1. **The positions come from the staging models.** The brief said to use the repo's own parsers. For these files the repo's parser is SQL, so the script copies the positions and a test ties each one to the model's text. The module does reuse the repo's Python where it exists: the list of daily files, the snapshot's member names and the fictitious-name file kinds.
2. **A trade name must run to Dec 31, 2027.** The search leaves a registration out on the day it expires, and most expire on a Dec 31. A key built today from names that expire this month would score lower in January for a reason that has nothing to do with the search. The cost is that the trade-name cases lean toward registrations renewed or filed in the last four years.
3. **Styles b and c need a principal city in Florida.** A contractor's note names the job's city, and a company whose principal address is in another state has none to name. 953 of the 1,000 are in Florida. The brief also allowed a company "whose name holds a place" with no known city, and none was drawn that way, because that needs a list of place names the repo does not have.
4. **"Normalized name" is the search's own exact-name comparison,** the simplified name with trailing legal suffixes removed. That is the comparison under which a note that drops the suffix cannot tell two companies apart.
5. **One draw key per style, from a hash,** and not a random number generator read in file order. The draw then does not change when the state reorders a file.
6. **A miss is "not first on the page"** in the causes table, because that is what top-1 counts, and the table gives the count by recall at 5 beside it, because for an address page "first" means little.
7. **The public report withholds addresses and names of people.** The brief asked for the worst misses with what was typed. A company's registered name is a public business record, and the brief's rules for a public repo allow naming a company and never a person or a street address, so three names and every address note are described and not quoted.
8. **Three pull requests, where the leg's instructions asked for one.** The two scripts with their tests were one pull request of 991 changed lines when the review began. The tests the review asked for would have taken it past the hard stop of 1,000, and the repo's rule for that is to split. So the answer key is one pull request (669 changed lines), the scoring is a second on top of it (411), and this report with the review log rows is the closing one. Nothing was pushed before the split.
9. **The panel is defined by the leg's three conditions,** a trade name, a house number and a known city, and not by the typo style's own condition of a name of five letters or more. One of the 100 panel companies has a four-letter name, and its typo note was written with the city added. The review found my docstrings saying "all five styles", and I corrected the words and kept the panel, because the corrected words are what the leg asked for and the 500 notes were already scored.

---

## 4. What I couldn't verify

### Not verified

- 🔴 **The scores are a ceiling.** The notes were written by a model that was looking at the register. Nobody knows how far below them real notes score.
- 🔴 **Nobody checked a single case.** The answer of each case is the company it was drawn from, which is right by construction for the note's writer and not always for a reader: a note that is only a brand's name fits every company that trades under it. 28 of the 200 trade names are shared that way.
- 🔴 **The last column of the table of nine panel companies, and the grouping of the 20 worst misses, are my reading** of the results file.
- 🟡 **The cost is a count and not a bill.** About 1,554 attempts at the plan's figure of $0.0004 a call. 93 of them are the stalled run's, and about 50 of those 93 are an estimate from that run's network traffic, because its rows were never saved.
- 🟡 **The writers ran on "sonnet" and the reviewer on "opus",** the names the tools take. I did not confirm from a log that these were Sonnet 5.5 and Opus 5.5.
- 🟡 **The speed was measured once,** on the Mac, in one run, with nothing done to warm or empty the database's cache first. The name search's p95 of 1,261 milliseconds is above the 1-second target, and this leg did not find out why.
- 🟡 **No company without a known principal city was drawn for style b** (decision 3), and no trade name that expires before Dec 31, 2027 was drawn (decision 2).
- 🟡 **Names are withheld in three rows of the 20 worst misses and in two rows of the panel table,** with one more trade-name note, and so is every address note. They are in the local files. Whether a name is a person's was judged by eye, by me and by one reviewer, and a company named after its owner can look like any other.
- 🟡 **One panel company has a four-letter name,** which the typo style would not have drawn (decision 9).
- 🟡 **The reviewer did more than its definition allows.** The `reviewer` subagent's definition lists reading files and three git commands. In round 1 it also copied the code to a scratch folder outside the repo and ran the tests there with single lines changed, to prove which tests cannot fail. Its findings were right and the worktree was not changed (`git status` was clean afterwards), but it means the definition's tool list is not what limits it.
- 🟡 **The tier is my reading.** `REVIEW.md` does not name `evals/`, and question Q90 asks.
- 🟡 **`wrong_match` overstates for address notes** and for shared trade names, as the Results section says.
- 🟡 **Reverting the first pull request un-ignores the local files.** The three ignore patterns arrive with it, so a revert takes them away while the files are still on the Mac. Its description says to delete or move the files first. On this Mac I also added the same three patterns to `.git/info/exclude`, a local ignore file that git never commits, so that the files copied into the main checkout were ignored before the pull request merged. Nobody else's copy of the repo has that.
- 🟡 **The extraction is not repeatable.** Haiku's answer to the same note can differ between calls. The saved files are what was scored, and a rerun of the scoring gives the same numbers, but a rerun of the extraction would not. The same key can be drawn again only from the same raw files and the same list of flagged companies in Postgres, which changes when liens or licenses are loaded.
- 🟡 **No reviewer read the last two commits of the closing pull request.** One writes the results of the fix-only check and of that pull request's own review into this report and the review log, with the fixes that review asked for. The other replaces the branch names in the review log with pull request numbers.
- No `Important` finding was closed with a reason, no branch was force-pushed, no working rule was changed outside the leg, and the tier table did not change.

### The review

The two scripts are Medium tier under the working rule of question Q90, so each round was one `reviewer` subagent per pull request, on Opus, in a fresh context. `src/` did not change, so there was no security pass. This report's pull request is Low tier and got one quick pass.

| Round | Who read what | Important | Nit |
|---|---|---|---|
| 1 | One reviewer, on the two scripts as one pull request of 991 lines | 5 | 3 |
| 2 | Two reviewers, one for each pull request after the split, on the fixes and the descriptions | 4 | 5 |
| 3 | Two reviewers, on the fixes of round 2 and the descriptions | 0 | 2 |
| Fix-only check | One fresh reviewer, on the sentences of the first description that changed after round 3 | 0 | 0 |
| Closing pull request | One quick pass | 1 | 1 |

Every `Important` finding was fixed. None was closed with a reason.

**Round 1** found these.

- **The writers' files were covered by no ignore rule** (Important). The patterns ended in `.csv` and `.md`, and a pattern with one star does not reach into a folder, so a folder of writers' files inside the repo would have been published by `git add .`. In this run the files were in a scratch folder outside the repo, so nothing was exposed. The two folders now have defaults that a third pattern ignores, and the test checks them.
- **The panel's rule and its docstrings disagreed** (Important). The words said "all five styles" and the code asks for the three conditions the leg gave. I corrected the words and kept the code, for the reason in decision 9, and a test pins the rule.
- **A second writer's address notes would have been counted as dropped names** (Important). The scoring knew an address note by the letter `c`. The address styles are now a named set, with a test on a file whose styles are not this leg's.
- **Six of the ten causes and the per-case line had no test** (Important), and the reviewer showed it by swapping causes without a test failing. Each cause now has a case, and one line is checked field by field.
- **Five branches of the answer-key script were reached by no test** (Important): the flagged place passed on to the next style, three guards on a registration's owners, the cancellation date, the owner's name cut short, and the error for a case with two notes. Each has a test now.
- Three smaller ones: two checks of the new privacy function had no case that breaks them, no test pinned the p95, and this report gave the estimate inside the cost two ways. All three are fixed.

**Round 2** read the fixes and the descriptions of the two pull requests the split made.

- **A description said the draw repeats "from the same files"** (Important). It also depends on the list of flagged companies in Postgres. The description and the comment on the seed now say so.
- **"How to revert" called the local files ignored** (Important), when reverting the first pull request removes the patterns that ignore them. It now says to move the files first.
- **A description and a docstring said the script writes to two folders** (Important). It writes to one and reads from the other.
- **The open question was numbered Q89, and `main` already has a Q89** (Important). It is Q90.
- Five smaller ones, all fixed: the docstrings left out the street word the panel needs; "stack" and "the closing one" had no plain meaning in a description; the link to the "Not verified" list did not show the file's path; the p95 was described as a time searches "beat" where the code says "at or below"; and the per-case line was never compared with its columns.
- **One uncertain note was right.** A comment in the scoring script gave, as an example, a name taken from the ignored data. I replaced it with an invented one inside the commit that introduced it, so the name is in no commit, and then searched every commit of both code branches for 5,074 names, addresses, numbers and notes from the ignored files. None was found.

**Round 3** found nothing in the scoring pull request. In the answer-key pull request it found two smaller points, both in the "How to revert" part its own round 2 fix had written: the pattern `evals/synth_*` also matches the two scripts, and reverting it alone after the second pull request merged would break that one. Both are fixed in the description.

**The fix-only check.** Round 3 was the last allowed round and it left fixes, so one fresh reviewer read only the sentences of the first description that changed after it. It found nothing to fix, so the pull request goes on as normal. The fix-only check is not a round.

**The closing pull request's quick pass** read the three review log rows, the description, and three narrow things in this report: whether it holds an address or a person's name, whether the "Not verified" list is complete, and whether it holds a quiz. It found one `Important` problem and one smaller one.

- **A commit that no reviewer reads was not named** (Important). The results of the last two reviews are written into this report and the log after those reviews, so nobody reads that commit, and the description named only the commit with the pull request numbers. The description, the "Not verified" list and the log row now name both.
- **The count of withheld names was too low** (Nit). Three rows of the 20 worst misses withhold names, and one of them withholds two. The report now counts rows.
- **It was unsure about two names in the panel table,** which could be read as a surname and as a given name. Neither is plainly a person, and I withheld both and their notes anyway, because the repo is public and leaving a name out costs the report nothing.
- It found no street address, no house number with a street and no zip code in the report or the rows.

**What the review did not cover.** The closing pull request's one pass does not review a leg report's text beyond those three things. No reviewer read the last two commits of the closing pull request. One writes the results of the fix-only check and of that pull request's own review into this report and the review log, with the fixes that review asked for. The other replaces the branch names in the review log with pull request numbers.

---

## 5. Credits used

No Snowflake command ran in this leg, so it used 0 credits. The live Haiku calls cost about $0.62 🟡, as section 4 says. The 15 note writers and the reviewers ran inside the Claude Code plan and were not billed by the call.

---

## 6. Open decisions for Andres

1. **Which risk tier is a script under `evals/`?** The tier table in `REVIEW.md` sets a tier by path and does not name the folder. Low would give such a change one quick review pass and no deck. Medium gives it one standard pass and a deck. I recommend Medium and followed it: an evaluation script writes files of unchecked company names and addresses beside a public repo, and its numbers are what later legs are judged by. This is question Q90 in `docs/open_questions.md`.

---

## Follow-ups

- **Andres wants a second writer.** He wants ChatGPT or Codex to write its own notes for the same companies, in the styles it thinks business owners would use to search, and to score them with the same scripts, to see whether the score depends on who wrote the notes.
- **The company list a second writer needs is `evals/synth_companies.csv`.** It is on the Mac only. It has one row per case, with the case's id, the company's legal name, its principal address, city and state, and its trade name where the case is a trade-name case. The second writer should be given those columns and not `document_number`. It writes a file with the columns `case_id` and `note`.
- **Three steps turn its notes into a score, and the third is the one command that scores a notes file.**
    1. `python -m evals.synth_build assemble --notes <folder of its notes> --cases evals/synth_codex_cases.csv --panel evals/synth_codex_panel.csv` joins the notes to the key. The folder is best named `evals/synth_<something>/`, which git ignores. The step enforces this leg's two rules, 2 to 7 words and never the legal name copied, so a writer that types a full legal name on purpose needs that check loosened first. It also writes this leg's style letter into each case. A writer that wants its own styles replaces that column afterwards, and names its address style `address`, because the scoring cannot tell an address from a name by looking and counts a note of any other style as naming a business.
    2. `python src/datum/extract.py --test-set evals/synth_codex_cases.csv --output evals/synth_codex_extracted.csv --cases <the ids>` reads each note with the app's extraction call. This is the paid step: about $0.60 for 1,500 notes, and it needs Andres's approval for that many live calls. The same for the panel file.
    3. `python -m evals.synth_run --cases evals/synth_codex_cases.csv --extracted evals/synth_codex_extracted.csv --panel evals/synth_codex_panel.csv --panel-extracted evals/synth_codex_panel_extracted.csv --scores evals/synth_codex_scores.md --results evals/synth_codex_results.csv` prints the same tables for the new notes. It calls no model.
- **Files named `evals/synth_<anything>.csv` or `.md` are ignored by git,** so the names above are safe to use.
- **The extraction step is the first thing to look at.** Two rules of its prompt cost the most here: "fix obvious misspellings" and the judgment of whether a note names a specific business. A change to the prompt is a change to app code and needs the checked cases' gate, so it belongs to a leg of its own.
