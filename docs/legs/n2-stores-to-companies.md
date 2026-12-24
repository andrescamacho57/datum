# Leg N2: a search now finds the local store and names the company behind it, on a test copy

On Dec 23, 2026 Andres typed three searches on the live app and got no store, and a fourth, `cinemark 32259`, on Dec 24. Leg N1 brought in two public records that hold stores. This leg ties each store to its company, and the search and the pages use the result.

On a test database with 32 of the 67 counties in it, his four searches answer like this:

| What he typed | What the page shows |
|---|---|
| `trader joes 32259` | TRADER JOE'S EAST INC. first, "Trades as TRADER JOE'S #769", its Massachusetts principal address, and the nearest store: 11112 San Jose Blvd, Unit 14, Jacksonville. The other 26 locations stand in a closed fold |
| `barnes and noble` | BARNES & NOBLE BOOKSELLERS, INC. first, with its New York principal address and 42 Florida locations in a fold, and a line that says a city or a ZIP code would show the nearest one |
| `cinemark 32259` | CINEMARK USA, INC. first, with its Texas principal address and, under it, the theater at 435 Durbin Pavilion Dr, Saint Johns. No record of that shopping center has a ZIP code, so the page says "in or near ZIP code 32259" |
| `Claire Lane Center, 11112 San Jose Blvd #8, Jacksonville, FL 32223` | The bookstore in Unit 8 first, with its company linked, and then the other businesses at that address |

**Nothing of this is live.** No store shows until the stores table is loaded into the app's database, which waits for Andres. When part 7 merges, only a few sentences about a typed ZIP code change.

## 1. What I built

```mermaid
flowchart LR
  P["staging: food store permits"] --> LP["permit links<br/>ruling R32"]
  T["staging: tax accounts"] --> LT["tax account links<br/>rulings R31, R37"]
  C["Sunbiz companies<br/>and trade names"] --> LP
  C --> LT
  LT -->|"company at the same address"| LP
  LP --> M[("mart company_places<br/>rulings R33 to R36")]
  LT --> M
  M -->|"script 31, csv"| G[("app's Postgres")]
  G --> S["places.py"]
  S --> W["shortlist and address page"]
```

### The rules, exactly

The full text of the seven rulings is in `docs/phase_b_rulings.md`.

1. **R31, a tax account's company.** The owner's whole legal name has to fit, its legal ending included, and a second fact has to agree: the company's ZIP code or city (for a name without a legal ending the house number too, because a house number alone proves nothing), or that no other company ever had the name, or that the company and the mailing address are both outside Florida. Two companies that fit equally give AMBIGUOUS, and so does a name that could belong to either of two because the county may have cut it short.
2. **R32, a permit's company.** The permit list names no company, so three kinds of evidence are read: the sign is a legal name, a tax account at the same street address carries the store's name, or the holder's other permits agree on a company.
3. **R33, which names leave staging.** Only names that something proves to be a business's. People stay in staging. In a line that names several parties, each one has to prove that it is a business, the first one too. A party that doesn't is cut off, or it hides the line. One record vouches for another only when both hold the same words.
4. **R34, what a location cites.** A permit cites the state's page of that permit. A Jacksonville account cites the page of that account. The other 66 counties have no such page that is known, so an account there cites the state's page about the roll, with the county, the account number and the year.
5. **R35, a missing ZIP code** comes from another official record of the same address, and only when those records agree. When it comes from another business's record, a page uses it to find the store and doesn't print it.
6. **R36, a store with no ZIP code anywhere** borrows one from the nearest house number on its street, to measure a distance and for nothing else. No page prints it or says that the store is in it.
7. **R37, a company found through its tax mail.** An account whose name fits no company by R31 goes to an active company when its name begins with that company's brand and its tax bill is mailed to that company's head office. With two companies of the brand it stays open, and such a link settles no permit.
8. **A location never raises a match level** (rule S4). It can move a company up the list, and it can bring a company onto it, but Strong, Likely and Possible still speak of the company's own record.
9. **One card per company.** Its principal address comes first. With a place typed, the nearest location stands under it, and the others in a closed fold of 25 at most. With no place typed, all stand in the fold.
10. **The page of an address** lists the typed unit first, then the companies whose principal address it is, then the other businesses on record there, 50 at most.
11. **A location without a settled company** is shown apart, with its record, and never under a guessed company.
12. **A failed read of the stores costs the stores alone.** The page is then the same as with an empty stores table.
13. No page says that a store is open. It says "on record".
14. **"Nearest" is said only when it is certain.** A store placed by its ZIP code alone can be up to 10 miles from where it was put, because 99 of 100 permits stand within 8.2 miles of the middle of their ZIP code. When two stores could be equally near, the page says "in or near" instead. It is not said either while another store of the company is inside the typed ZIP code or city and the shown one is not.

### Files

| Layer | Branch | Files |
|---|---|---|
| 1. Tax account links | `leg/n2-stores-to-companies-1-tax-links` | `place_matching.sql`, `int_tax_account_links.sql`, ruling R31, question Q157, three pipeline tests |
| 2. Permit links | `leg/n2-stores-to-companies-2-permit-links` | `int_food_permit_links.sql`, the seed `florida_counties`, ruling R32, two new pipeline tests |
| 3. Word lists | `leg/n2-stores-to-companies-3-word-lists` | the seeds `store_words` and `given_names` |
| 4. The stores table | `leg/n2-stores-to-companies-4-places` | `company_places.sql`, rulings R33 to R35, question Q158, six new pipeline tests |
| 5. The load | `leg/n2-stores-to-companies-5-load` | `31_export_places.sql`, `load_postgres.py` |
| 6. The search | `leg/n2-stores-to-companies-6-search` | `places.py` |
| 7. The pages | `leg/n2-stores-to-companies-7-pages` | `app.py`, `wording.py`, `report_builder.py`, the templates, questions Q159 and Q160 |
| 8. The evaluation | `leg/n2-stores-to-companies-8-evaluation` | `evals/run.py`, `evals/synth_run.py` |
| 9. The street neighbor | `leg/n2-stores-to-companies-8b-near-zip` | `company_places.sql`, script 31, the loader, `places.py`, ruling R36 |
| 10. The tax mail | `leg/n2-stores-to-companies-8c-tax-mail` | `int_tax_account_links.sql`, `int_food_permit_links.sql`, ruling R37 |
| 11. This report | `leg/n2-stores-to-companies-9-report` | this file |

The stack stands on `main` of Dec 24, 2026, 2:45 PM Eastern. On GitHub each pull request also shows the parts below it that are not merged yet.

## 2. Checks

Snowflake was not in reach of this session. The SQL that dbt compiles was translated to DuckDB, a database that runs on one computer, and run there on the real files: 45,006 permits, the rolls of 32 counties and the company tables the app was loaded from.

### Check 1: the links

| Record | CONFIRMED | Of |
|---|---|---|
| Food store permits, without ice kiosks and vending machines | 24,536 | 41,625 |
| Business property tax accounts | 267,835 | 627,229 |
| Rows of `company_places` | 226,065 | 314,424 |

9,753 rows of `company_places` are AMBIGUOUS and 78,606 are NO_MATCH, and both kinds carry no company. The rows name 169,068 companies, 303,338 rows have a ZIP code, and 67,140 have a position on the map. Of the 11,086 rows without a ZIP code, 5,987 have a street neighbor to measure from (R36). R37 brought 2,158 of the accounts their company, and 1,675 of the rows. Many accounts never reach the table: owners who may be people, rented homes, and sites without a house number.

### Check 2: how many real stores this finds

Overture Maps, an open map of places, was used as a yardstick and nothing of it is stored. It lists 25,939 stores of large chains in the counties on disk. Datum knew the address of 7.5% of them before. Now 52.9% have a record, and 29.1% have one with the company named. The first share is of addresses where the company has its principal address, so the two can overlap: 34.7% have one or the other.

### Check 3: 400 real stores, typed as a name and a ZIP code

400 permits with a confirmed company were drawn at random. The company named by the link counts as the right one, so this measures the search and not the links.

| | Before | With the stores |
|---|---|---|
| Right company first | 271 | 392 |
| Right company among the first five | 360 | 400 |
| A store in the typed ZIP code shown | 0 | 400 |

### Check 4: the saved test notes

1,000 notes made up from the register, and 14 checked cases, with the same code and with and without the stores table:

| | Without | With |
|---|---|---|
| Checked cases right | 14 of 14 | 14 of 14 |
| Right company first | 655 | 655 |
| Right company among the first five | 783 | 785 |
| `wrong_match`: another company first | 219 | 240 |
| Companies found in five tries, of 100 | 99 | 99 |

**`wrong_match` rises by 21, and that is a cost.** 20 of the 21 are notes that hold an address alone. Before, 49 of those found no active company, and the page said so. Now 28 do, because the others list a business that is on record at the address and is not the company the note was made from. Whether that business is wrong for a contractor can't be told from these notes.

### Check 5: unit tests and planted faults

The fourteen unit tests of the three models pass. So do six of the eight new pipeline tests, among them the one that knows every county's name. The seventh, which looks for lost records, fails here for the one reason it should, that 35 counties are missing. The eighth, which checks the list of columns, can't run in DuckDB.

Then the code was broken on purpose, one small change at a time, to see whether a test notices:

| Part | Faults planted | Not noticed |
|---|---|---|
| The links (R31, R32) | 24 | none, after new tests |
| The name rule (R33), as it stands now | 230 | 1, which changes nothing |
| The street neighbor and the tax mail (R36, R37) | 53 | 7: five words in the list of countries, a line without a street name, and one that changes nothing |
| The search | 228 | 30, mostly ties, exact boundaries, second guards and how many rows are read |
| The pages | 28 | none, after new tests |

### Check 6: the offline tests

On each of the ten layers below this one, `ruff check` passed and `pytest` passed. On layer 10:

```
ruff check src tests scripts evals     All checks passed!
pytest -q                              1978 passed
```

### Check 7: the pages in a browser

The new parts were opened at 240, 390 and 1,280 pixels, and the page of `cinemark 32259` at the first two. On a phone the theater stands on the first screen, without scrolling. Nothing runs over the side, and every new link is at least 44 pixels tall. One older link inside the closed list of reasons, the one to a trade name's registration, is 19 pixels tall.

## 3. Decisions I made and why

- **A second fact, and not the ZIP code alone.** Ruling R1 asks for the company's own ZIP code, and a chain's store is almost never there.
- **An allowlist for names.** A list of what may leave staging can't leak a kind of name that nobody thought of. The price is that some real stores are not shown.
- **One row per record, and one site on the page.** A supermarket has a permit and an account. The page shows one address and cites both.
- **`places.py` beside the search, and not inside it.** The order of `search.py` holds for every company that no location supports.
- **No model call.** Every step is a rule that a test can assert (rule 1 of `CLAUDE.md`).
- **Locations are not on the report yet** (question Q159). The card is where a contractor chooses, and a report changes what Datum says about a company.
- **The word lists have a pull request of their own.** They are 1,398 lines to read as words.

## 4. What I couldn't verify

### Not verified

- **The last fixes of the name rule (R33) and of the tax mail (R37) were read by no reviewer.** Both had their three reviews, which is the most that `REVIEW.md` allows. The fixes close one Important finding and six nits, each with a test.
- All branches were rebuilt and force-pushed on Dec 24, 2026, after their reviews, because corrections went in below other parts and the stack moved onto the newest `main`. All their offline tests ran again.
- **No person has checked a link** (question Q157). The links are not to be shown before Andres has checked 20 of them.
- That TRADER JOE'S EAST INC., BARNES & NOBLE BOOKSELLERS, INC. and CINEMARK USA, INC. are the companies Andres means was not confirmed by him (rule S1).
- About 1 in 20 of the links by tax mail may go to a sister company at the same address. Of 80 read at random, 76 were plainly one business.
- A food store whose permit names no company can stand on a page twice: on its company's card, and below under "no company named". That is about 250 stores in the 32 counties. A fix was tried and taken out again, because it hid other stores.
- When the time limit of a search stops the reading of the stores, the page is the one without stores and doesn't say so.
- **Nothing of this leg has run in Snowflake.** The models, their tests and script 31 ran nowhere but in DuckDB, through a translation, and script 31 did not run at all. The tests that compare a table's keys with another table's, and the test of the column list, ran nowhere.
- 35 of the 67 counties were not in the measurements, because the download reached this machine's time limit. More accounts may change every count here.
- The full load into Railway's Postgres was not tried. The free space there was not read. An estimate puts the database between 15 and 17.5 GB with the stores, and the volume was planned at 16.
- `given_names` and `store_words` were drafted by Claude and not taken from a published list. A person's name that holds a store word can still get through on a store's sign. So can one that only a space or a hyphen without spaces joins to a business's name with a store number behind it, one whose surname is a store word such as BUTCHER, or one who trades under the bare name. The other way round, real firms are left out, such as a heating company without a known company behind it whose line reads X HEATING & AIR INC, because the word list holds words of shops.
- Many franchise stores name no company, and they are listed apart.
- A number typed as words, as in "seven eleven", does not find the store.
- The time of a search on the live server. On the test machine, busy with other work, 95 of 100 searches of the saved notes finished within 0.48 seconds with the stores and 0.48 without them.
- 30 of the 228 faults planted in the search went unnoticed (check 5). They are mostly ties and exact boundaries.
- Four Important findings of the review were closed with a reason, in whole or in part. The list below marks them.
- The terminal command and the report list no locations (question Q159).
- Terms of use, flagged and not decided: question Q156 covers the records this leg shows.
- A privacy point, not a finding: a business can be on record at its owner's home (question Q158).
- The cost in section 5 is an estimate.

### Findings closed without a change

- **Four store words that are also surnames or nicknames stay strong** (part of an Important finding: GRILL, PIZZA, MART and TEA). Marking them as possible names would hide many restaurants and shops.
- **A sign of one general word can take its company from the tax account at the same address.** Eight signs in the real files did. They are gas brands and one shop called MARKETPLACE, and none looks wrong.
- **The same store can be listed twice** (Important) when its two records name different towns and one has no ZIP code. That happened for 8 pairs when it was counted, in 313,796 records.
- **A line such as SMITH J & ACME LLC is shown only when it is a registered name.** A chain whose name is one word and one letter loses the few accounts whose owner line holds two names and that have no settled company.
- **BEVERAGE stays a strong store word** (part of an Important finding). It is a rare surname, and 357 names in the real files hold it.
- **A store that an address page only counts can still be named through its other record,** when that one has no settled company. The two records may be of two businesses, and Datum does not guess.
- **The count of what an address page leaves out cites one company record,** as the older count of principal addresses does.
- **Every clear legal word ends a business's name inside a line,** so ACME CORPORATION OF AMERICA reads ACME CORPORATION when no company of the register has the whole name. A few names lose their second half that way, and what stands there can be a person.
- **LOT and a number is not read as a home.** Seven such places are shown, and each has a company.
- **The page's older sentence that points to "each address below"** can stand above a company with no principal address. It was there before this leg.

### The review

The rules of review changed on Dec 24, 2026, while this stack was open. The first rounds had three reviewers for parts 1 to 4 and 7, one of them for the tests, and one reviewer and a security pass for 5, 6 and 8. The reviewers read several parts at once, so each finding is counted at the part whose files it is about. Important means that merging it would do harm, and a Nit is worth fixing and harmless.

**Round 1**, on Dec 24, 2026, read the whole stack. All its findings were fixed or closed before round 2. The list was not kept, so its counts are not given here.

**Round 2** read the fixes, and **round 3** read the fixes of round 2. The security pass found nothing Important in either.

| Part | Round 2 | Round 3 | Among them |
|---|---|---|---|
| 1. Tax account links | 5 Important | 1 Important | A name that a county may have cut short went to one of two companies that it could belong to |
| 2. Permit links | 1 Important, 2 Nit | 4 Important, 1 Nit | 1000 E SOUTH ST and 1000 W SOUTH ST were one address, and a permit with an unclear company still voted for its holder's other permits |
| 3. Word lists | 2 Important, 1 Nit | 1 Important, 1 Nit | PETRO, HEMP and VINEYARD are surnames too |
| 4. The stores table | 11 Important, 6 Nit | 6 Important, 2 Nit | JANE DOE & ACME LLC was shown whole, and so was a contact typed into an address. APT REAR and TRLR LOT 5 were not read as homes |
| 5. The load | nothing | nothing | |
| 6. The search | 9 Important, 1 Nit | 3 Important, 1 Nit | A typed street stayed in memory. `200 SR13` found nobody, and a plaza's name behind a highway hid the store's street |
| 7. The pages | 15 Important, 6 Nit | 10 Important, 7 Nit | A store was called the nearest while another one could be as near, and a count named no source |
| 8. The evaluation | nothing | nothing | |

They also found 9 problems that were older than the fixes. Every Important finding was fixed, with a test wherever a test can show it, or is listed above with the reason. The rest were fixed or are listed there too.

**The descriptions and this report** were read at the end of round 3, together with the quick pass of part 9. That gave 13 Important problems and 4 Nits, all of them in sentences, and all corrected: 4 Important in part 7, 2 in part 2, 1 each in parts 4 and 6, and 5 in this report and part 9. Among them: the description of part 7 said that nothing changes on the live site, while a few sentences about ZIP codes do, and it called a page about the whole roll a record.

**The last check**, of the fixes only, found 1 Important problem and 3 Nits. The reviewer also went through the findings of round 3 and confirmed the other fixes.

| Part | Found | What happened |
|---|---|---|
| 4. The stores table | 1 Important: a line such as MARIA DOE & ACME & SONS LLC is shown whole, with the person in it. The rule takes SONS for the whole second party, as in MARIA DOE & SONS INC. The fix of round 3 brought four of the seven examples in | The pull request was stopped, and the finding went to Andres. On Dec 24, 2026 he said yes to correcting it. An ending such as & SONS now comes off before the rule looks for a second party |
| 4. The stores table | 1 Nit: `ATT:` with no space behind it doesn't cut a contact off an address line. 1 Nit: the title promised more than the privacy flag under it | The contact is cut off now, and so is one right behind `C/O`. The title was corrected |
| 6. The search | 1 Nit: when two towns have the same house number and street, and the other town's street name goes on with the typed word, the store is not found | The records in the typed town and within 25 miles are now compared first |

To see how much the stop touches, the rule was run over the 250,697 different names that the test build shows. 84 of them have such a form, and each reads as the name of one firm, so this search found no person beside a second party. It looked at this one form only.

**After the correction**, the stores table was built again from the same files, and none of its 313,752 rows changed. The rule now rejects the owner's line of 8 of those names, all of them firms with a company, and the table shows the company's own name from Sunbiz, which reads the same. The 400 real stores of check 3 gave the same result, and so did the notes of check 4. 23 more test lines and one more search test came in, and 31 more faults were planted: the tests noticed all 19 in the name rule and 11 of the 12 in the search. The twelfth is the exact boundary of 25 miles.

**The second last check**, by a fresh reviewer who read only this correction, found 1 Important problem, 3 Nits and 2 problems that were older than the correction. The seven examples of the first stop are hidden now.

| Part | Found | What happened |
|---|---|---|
| 4. The stores table | 1 Important: a person written as a surname with initials is still shown beside a second party when a comma stands between them, as in QUILLBY, J & ACME & SONS INC, or when the second party has an & of its own, as in J QUILLBY & FERN HEATING & AIR INC. MARIA DOE & JOE'S BAR & GRILL LLC is shown too. The first version of the rule showed all of these as well | The pull request was stopped again, and the finding went to Andres. He chose to turn the rule round, as the end of this section tells |
| 4. The stores table | 2 Pre-existing: brackets, OR and a colon are not read as a sign of a second party, as in MARIA DOE (ACME LLC), and ATT followed by a semicolon or a space does not cut a contact off a street line. 1 Nit: the title spoke of the app's table, which part 5 loads | With a legal word in the line, the turned rule reads every sign as the end of a party. ATT with a semicolon or a space is still open, and no street line of the 32 counties holds it. The title was corrected |

A trial outside the repo measured a correction on the 250,697 different names of the test build. It hid each of the reviewer's examples, and 22 rows would change. All 22 are real firms: 19 would show the registered name of their company, and 3 have no company and would leave the table. No line with a person beside a second party was among them, but the trial could only list what its own rule sees.

**Andres's first answer to this stop rested on a wrong sentence.** On Dec 24, 2026 he was told that none of the 250,697 names shows a person beside a business, and he chose to leave the rule as it is and to note the gap. A reviewer who read the draft of that note found that the searches behind the sentence were too narrow. Claude then read every name that holds a legal word, names two parties and is not the registered name of any company: 2,828 names, counted without their store numbers. One of them does show a person's full name, with a company in brackets behind it, on a food store permit. The given name is not in the seed `given_names`, and the trial's correction would have missed it too. The question went back to Andres the same day, and the note was withdrawn.

**His answer was to turn the rule round.** The old rule asked whether the other party looks like a person. The new one asks each party to prove that it is a business. While it was built, five more store signs turned up with a person beside the store. They hold no legal word, so the first reading had missed them: a store number with a full name behind it, or a note in brackets about a new owner. None of the six is shown now.

| | Before | After |
|---|---|---|
| Rows of `company_places`, on that day's build | 313,752 | 312,928 |
| Rows with a company | 224,021 | 224,021 |
| Right company first, 400 real stores | 392 | 392 |

1,092 rows left the table and 268 came in, none of them with a company. The rows that came in are lines such as ACME RENTALS (a second name), which now show their first party. 650 rows show another form of their name, and Claude read all 485 of those names. One of them, a doctor's practice, still came out as the doctor's name alone, and the rule was corrected for it. Then a script compared every shown name with the US Census lists of given names and surnames, which the rule never sees. Of 249,763 names, 925 hold a pair that could be a person's name and are not on the state's register. Claude read them all, and none names a person beside a business. A rare name that is on neither list would not be among them.

**The third last check**, by another fresh reviewer who read only the turned rule, found 2 Important problems and 3 Nits. The examples of the first two stops are hidden now.

| Part | Found | What happened |
|---|---|---|
| 4. The stores table | 1 Important: on a line without a legal word, only what stands behind the first party has to prove itself. A person in front of a store, as in MARIA DOE - CORNER MARKET, is shown | Andres chose the same day to have the rule corrected until a reviewer finds it clean. Every part of a line has to prove itself now, the first one too |
| 4. The stores table | 1 Important: a second party that begins with a legal word is not seen as one, and so MARIA DOE & LIMITED BRANDS LLC shows MARIA DOE & LIMITED | The same correction closed it |
| 4. The stores table | 2 Nit: more signs than & are left open without a legal word, and ruling R33 says that a registered name is always shown as it is written, which holds only with a legal word in it. 1 Nit: the description said that every test passes in DuckDB | All three were corrected |

**The three reviews of the corrected rule**, each by a fresh reviewer:

| Review | Found | Among them |
|---|---|---|
| First | 4 Important, 2 Nit | More signs between a person and a store, such as a stop, a lone # or a store number |
| Second | 2 Important, 3 Nit | A store's one-word sign proved the name of a person who has the same word as a surname, with an initial |
| Third | 1 Important, 3 Nit | A letter that was lost in the file was read as an apostrophe. In the 32 counties one name has that form, and it is a shop |

All were closed with a test, and nobody has read the fixes of the third one.

**The two rules of Dec 24 (parts 9 and 10)** were read by three fresh reviewers too:

| Review | R36, the street neighbor | R37, the tax mail | Among them |
|---|---|---|---|
| First | 2 Nit | 2 Important, 1 Nit | Another suite of the same office tower counted as the head office, and a better fitting company elsewhere was not seen |
| Second | nothing | 3 Important, 2 Nit | A second company of the brand was missed when Florida stood behind its legal ending |
| Third | not read again | 1 Important, 3 Nit | The Important one was in a small addition that kept a store from being listed twice. It hid other stores, and it was taken out again |

One nit of the third review is closed without a change: a competing company that writes & for AND, or leaves an apostrophe out, is not seen. That concerns at most 18 of the 2,158 links, and all 18 read right.

**The security pass** read every change under `src/`, `snowflake/`, `scripts/` and `evals/` of the finished stack and found nothing. It also gave the pages made-up records with hostile text, and every page escaped them.

## 5. Credits used

None yet. 🟡 Building the three models and one unload are estimated at a few minutes of the X-Small warehouse, under $1. With leg N1's load, the stores are estimated at about $4 once and under $1 a month.

## 6. Open decisions for Andres

Rulings R31 and R37 (parts 1 and 10), R32 (part 2), R33 to R35 (part 4) and R36 (part 9) become rulings when he merges those parts. I recommend them as written. The questions are these:

1. **Q157: check 20 links by hand before the stores go live.** I recommend yes, and I draw the sample from the full load.
2. **Q158: is the rule for names careful enough?** I recommend to keep it, and to read a sample again when all counties are loaded.
3. **Q159: should a report list the locations too?** I recommend yes, after the launch.
4. **Q160: may the page of an address list the businesses on record there?** I recommend yes, as built.

## Follow-ups

- Load all 67 counties, build the models in Snowflake, and measure every count here again.
- Draw the 20 links for the hand check.
- Read the free space of Railway's volume before the load.
- Repeat the searches of Dec 23, 2026 on the live app after the load.
