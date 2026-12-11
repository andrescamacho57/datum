# Leg G2: measure and fix the extraction step

Branches `leg/g2-extraction-1-eval` (the extraction eval and three open questions) and `leg/g2-extraction-report` (this report and the review log rows), a stack of two from `origin/main` at `1fa3fda` · run on Dec 11, 2026 · risk tier **Medium** for the eval and **Low** for this report · status: **the eval is built and run. Prompt v4 and the code fallback were written and measured, and they did not pass the gate, so `src/datum/extract.py` and `pipeline/seeds/extracted_inputs.csv` are unchanged and no pull request holds them.**

The extraction step is the one call to the Claude API (application programming interface, the paid service a program calls) in a Datum search. It reads the note a contractor typed and returns a business name, a city and a street, and the search then looks those up in the state's register. Leg G1, the synthetic evaluation of Dec 10, 2026, found that a third of the names the search lost were lost in this step. This leg built a way to measure the step itself, wrote a new prompt for it, and tested whether the new prompt may go into the app.

**The short version**

- **The gate failed, so the app's prompt did not change.** The gate was Andres's: no checked case gets worse, and the count of wrong matches on 1,000 held-out notes does not rise. A wrong match is a search that shows a company first that is not the expected one. Prompt v4 with the code fallback passed the first half and failed the second: 262 wrong matches against 249.
- **Prompt v4 does find more companies.** On the 1,000 held-out notes it put the right company first 604 times against 589, and showed it among the first five 752 times against 729. One checked case, `realy good beer`, went from being asked about to first.
- **It is wrong more often because it asks less often.** The app today asks for more details on 62 of the 1,000 notes, and the new setup asks on 12. Of the 62 notes that were turned away, 53 are now searched, and they came back first 18 times, wrong 26 times and with no company 9 times. As a share of the notes that were searched, wrong matches did not move: 26.5% before and 26.5% after.
- **Sonnet 5.5 with the same prompt beat both.** It put 629 of the 1,000 first with 228 wrong matches. It costs about 20 times as much per search, about a third of a cent, and takes about a second longer. I recommend trying it in a leg of its own (question Q94).
- **The extraction eval is the part that merges.** `evals/extract_eval.py` scores a file of extractions with plain code and no model. On prompt v3 it counts 74 of 800 name notes with no business name to search, 201 of 1,000 notes with a word in the name that was not typed, 78 notes with a typed word dropped, and 2 of 200 address notes with a street in the name.
- **Cost.** $6.07 in live calls: 4,571 Haiku calls for about $0.82 and 1,503 Sonnet calls for about $5.25, against limits of 6,000 calls, 1,600 calls and $12. No Snowflake credits.

---

## The brief

Andres gave the brief in chat on Dec 11, 2026, and no file under `docs/prompts/` holds it, so no separate brief pull request exists. This is the brief, word for word.

> Run unattended. Do not ask questions or wait for approval. This is leg G2: measure and fix the extraction step. This prompt is the brief; quote it in the leg report, and say in each description that no separate brief pull request exists because Andres gave the brief in chat on Dec 11, 2026.
>
> Read first: CLAUDE.md, REVIEW.md, docs/review_process.md, src/datum/extract.py, evals/synth_run.py, docs/legs/g1-synthetic-eval.md, and Q40 and Q55 in docs/open_questions.md. Use the local files evals/synth_cases.csv, synth_extracted.csv, synth_panel.csv and synth_panel_extracted.csv from leg G1. Start Postgres with `brew services start postgresql@17` if it does not answer. Never read .env; if a call fails with AuthenticationError, put `env -u ANTHROPIC_API_KEY` in front.
>
> STEP 1. THE EXTRACTION EVAL. Write evals/extract_eval.py. With plain code and no judge model, it scores a file of extractions against the notes and the answer key: the share with no business name though the note named one, the share whose business name holds a word that is neither in the note nor a documented expansion of an abbreviation in it, the share where a typed city or place was dropped, and the share where a street was put in the name. Print the baseline for prompt v3 on the 1,000 cases and on the 500 panel notes, and list the 10 most common failure patterns with three examples each.
>
> STEP 2. PROMPT V4. Tune on the 500 panel notes only. Never look at results on the 1,000 while tuning. Write at most three candidate prompts aimed at the failure patterns, including question Q55 (a place the model does not take for a city must be kept, as the city or in the name). Add one line that the model never returns a person's name as the business unless the note gives nothing else (Andres's answer to Q40, pending a lawyer). Pick the candidate with the best search top-1 on the panel that does not raise wrong_match.
>
> STEP 3. THE CODE FALLBACK. When extraction returns no business name and no street that begins with a house number, but the note holds words, the search uses the note's own words as the business name. Plain Python with tests (CLAUDE.md rule 1). Keep the "ask" answer only for a note with no usable words.
>
> STEP 4. THE MODEL TEST. Run the chosen prompt on all 1,500 notes with Haiku 5.5 and again with Sonnet 5.5 (claude-sonnet-5-5). Do not change the app's model. Report both, with cost per search and p95 time, and recommend one.
>
> STEP 5. FINAL SCORE. Score the 1,000 held-out cases and the five-tries panel with prompt v4 and the fallback, beside leg G1's numbers, per style. Andres approves re-extracting the 14 checked cases with prompt v4 into pipeline/seeds/extracted_inputs.csv. The gate: no checked case gets worse as rule S17 measures it, and wrong_match on the 1,000 does not rise. If the gate fails, do not change extract.py; open the eval pull request alone and report why.
>
> LIMITS. At most 6,000 live Haiku calls and 1,600 live Sonnet calls, and at most $12 in total. Stop at either limit.
>
> PULL REQUESTS, as a stack per docs/review_process.md: (1) the extraction eval and its offline tests; (2) prompt v4, the fallback, the re-extracted seeds and their tests; (3) the leg report docs/legs/g2-extraction.md with a "Not verified" list, and the review log rows. Name each tier from REVIEW.md, run pytest -q and ruff check src tests, run the reviewer subagent on Opus 5.5 at the depth each tier sets over the whole stack, fix every Important finding, and keep each description within 450 words. No quiz questions.
>
> ALSO, ONE SEPARATE DOCS PULL REQUEST:
> - In docs/open_questions.md, record Andres's answers of Dec 10 and 11, 2026. Q36: a released federal lien is not counted in the summary's flag count, and its card still shows as closed. Q37: twelve months are counted back from the day the report is built. Q38: possible matches stay hidden for launch. Q39: the five codes show as the state writes them. Q40: add the prompt line now, and ask the lawyer whether a person's name may ever be shown. Q41: St, St. and Saint count as one word in a city. Q43: /robots.txt is readable without the access code once hosted. Q44: holding the extracted fields in memory for an hour is within rule W6. Mark Q36, Q41 and Q43 as "answered, not yet built".
> - Add a new open question: when Datum launches publicly, which pages should search engines be allowed to list? Andres wants Datum to be findable at launch, and today every app page says noindex. Working rule: the app stays unlisted while it is private.
> - In docs/review_process.md, REVIEW.md where it says so, and docs/project_instructions.md: a review deck is built for High-tier pull requests only (Andres, Dec 11, 2026). Medium-tier ones get the description and the findings, with no deck.
>
> End with a short report: the links and tiers, the before-and-after score table, the Haiku and Sonnet comparison with your recommendation, the dollars spent, and anything you could not do.

The gate failed, so the brief's second pull request does not exist, and the stack is the first and the third. The separate docs pull request is on the branch `docs/answers-dec11`, and it is not part of this stack.

---

## Results

### The gate

Rule S17 of the Florida brief says a checked case is worse when its expected company drops by rank, drops on the page or leaves the first five, or when a note that should be asked about gets a company. The checked cases are the 14 rows of `pipeline/seeds/test_set.csv`, which Andres checked by hand.

| Half of the gate | Before (prompt v3, the app today) | After (prompt v4 and the fallback, on Haiku) | Result |
|---|---|---|---|
| No checked case gets worse | 11 of 14 first, 13 in the first five | 12 of 14 first, 14 in the first five. No case is worse, and case 7 moves up | passed |
| The count of wrong matches on the 1,000 held-out notes does not rise | 249 | 262 | **failed** |

A second extraction of the same 1,000 notes with each prompt gave 249 for prompt v3 again and 258 for prompt v4 with the fallback, so the rise is not an accident of one run.

### The scores before and after

Top-1 means the expected company is first on the page. Recall at 5 means it is among the first five. wrong_match means the search showed a company first and it was not the expected one. "Asked" means the app would show no company and ask for more details. "Before" is leg G1's table, which is prompt v3 on Haiku. "After" is prompt v4 on Haiku with the code fallback applied. The 1,000 notes were never looked at while the prompt was being chosen.

**The 1,000 held-out notes**

| Style | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 200 | 133 | 141 | 156 | 166 | 45 | 48 | 17 | 5 |
| b, brand plus city | 200 | 147 | 141 | 163 | 160 | 33 | 39 | 7 | 0 |
| c, address only | 200 | 90 | 91 | 136 | 138 | 65 | 66 | 0 | 0 |
| d, trade name | 200 | 111 | 121 | 144 | 158 | 65 | 72 | 21 | 4 |
| e, typos | 200 | 108 | 110 | 130 | 130 | 41 | 37 | 17 | 3 |
| **All 1,000** | 1,000 | **589 (58.9%)** | **604 (60.4%)** | **729 (72.9%)** | **752 (75.2%)** | **249 (24.9%)** | **262 (26.2%)** | **62** | **12** |
| The 14 checked cases | 14 | 11 | 12 | 13 | 14 | 2 | 2 | 2 | 1 |

**The five-tries panel** (100 companies, each with one note in each of the five styles)

| Style | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 100 | 74 | 80 | 80 | 89 | 17 | 17 | 6 | 0 |
| b, brand plus city | 100 | 64 | 67 | 71 | 73 | 20 | 20 | 6 | 0 |
| c, address only | 100 | 44 | 44 | 59 | 59 | 27 | 27 | 0 | 0 |
| d, trade name | 100 | 48 | 53 | 70 | 77 | 41 | 42 | 7 | 1 |
| e, typos | 100 | 56 | 58 | 63 | 65 | 17 | 17 | 8 | 0 |
| **All 500** | 500 | **286 (57.2%)** | **302 (60.4%)** | **343 (68.6%)** | **363 (72.6%)** | **122 (24.4%)** | **123 (24.6%)** | **27** | **1** |

| The panel's question: with five tries, how many of the 100 companies does at least one note find? | Before | After |
|---|---|---|
| By top-1 | 91 | 94 |
| By recall at 5 | 98 | 99 |
| Styles that put the company first, per company, on average | 2.86 of 5 | 3.02 of 5 |

The panel is what the prompt was chosen on, so its "after" column is the tuned score and the 1,000 is the honest one.

**What the prompt did and what the fallback did, on the 1,000**

| Setup | Top-1 | Recall at 5 | wrong_match | Asked |
|---|---|---|---|---|
| Prompt v3 (the app today) | 589 | 729 | 249 | 62 |
| Prompt v3 with the fallback | 596 | 736 | 253 | 47 |
| Prompt v4 | 594 | 741 | 257 | 30 |
| Prompt v4 with the fallback | 604 | 752 | 262 | 12 |

Neither part passes the gate alone. Each one turns asked notes into searched notes, and searched notes are sometimes wrong.

### Why wrong matches rose

A scratch script compared each of the 1,000 notes before and after.

| What happened to a note | Notes |
|---|---|
| Asked before, searched now and first | 18 |
| Asked before, searched now and wrong | 26 |
| Asked before, searched now, and no company came back | 9 |
| Asked before and still asked | 9 |
| Wrong before, first now | 19 |
| Wrong before, no company now | 3 |
| First before, no company now | 19 |
| First before, wrong now | 5 |
| First before, asked now | 3 |
| No company before, first now | 5 |
| No company before, wrong now | 4 |
| Unchanged, and searched both times | 880 |

Three things are in that table.

- **The notes the old prompt turned away are the hard ones.** 53 of the 62 are now searched, and the search is wrong on 26 of them and right on 18. That alone adds 26 wrong matches. The old prompt's refusals were often a refusal of a name that looks like a phrase or a place, and such names are also the ones many companies share.
- **The new prompt fixed 22 wrong matches and made 9 new ones** among the notes that were searched both times.
- **27 notes lost first place.** For 14 of them the extraction now leaves the company's own city inside the business name, and a business name with a city in it matches no registered name. That is a side effect of the line written for question Q55, which is described under "What the candidates showed" below.

As a share of the notes that were searched, wrong matches are level: 249 of 938 before is 26.5%, and 262 of 988 after is 26.5%.

### The extraction eval: the baseline for prompt v3

`evals/extract_eval.py` reads a note and what the extraction step returned for it, and accounts for every word: where each typed word went, and where each returned word came from. It needs no model, because the four things it counts are all about words.

| Measure | What it counts | The 1,000 | The panel's 500 |
|---|---|---|---|
| No business name | The note names a business, and the app would not search it by name. The total is the notes that name a business, which are 800 and 400 | 74 (9.2%) | 28 (7.0%) |
| of which the name came back empty | The other notes got a name and were marked as naming no specific business | 28 | 10 |
| A word not typed | The business name holds a word that is neither in the note nor an expansion the prompt documents | 201 (20.1%) | 101 (20.2%) |
| A typed word dropped | A word of the note reached none of the three fields | 78 (7.8%) | 36 (7.2%) |
| of which the company's city | The note held the company's principal city, and it reached no field | 1 | 1 |
| A street in the name | The note is an address and nothing else, and a business name came back. The total is the address notes, which are 200 and 100 | 2 (1.0%) | 2 (2.0%) |

By style, on the 1,000:

| Style | No business name | A word not typed | A typed word dropped | A street in the name |
|---|---|---|---|---|
| a, sloppy legal name | 22 of 200 | 52 | 18 | n/a |
| b, brand plus city | 9 of 200 | 11 | 9 | n/a |
| c, address only | n/a | 0 | 0 | 2 of 200 |
| d, trade name | 21 of 200 | 11 | 27 | n/a |
| e, typos | 22 of 200 | 127 | 24 | n/a |

Two things to know when reading these.

- **"A word not typed" is mostly spelling that was put right.** Prompt v3 tells the model to fix obvious misspellings, and the typo style is 200 notes with a misspelling in each. The patterns below split this measure by whether the new word is one the company's own name holds.
- **"A typed word dropped" is wider than the brief's "a typed city or place was dropped".** Code cannot tell a place from another word without a list of places, which the repo does not have. So the measure counts every typed word that reached no field, other than AND and THE, and gives the company's own city on a line of its own.

### The ten most common failure patterns of prompt v3

A note can show more than one pattern. The counts are for the panel's 500 notes and for the 1,000. The three examples of each pattern are from the panel, because the 1,000 were kept unseen until the prompt was chosen. An example that begins with a house number is left out, because an address can be somebody's home, and so is any company whose name may be a person's. Elsewhere this report quotes the checked cases of `pipeline/seeds/test_set.csv`, one of which is an address, and those are already in the repo.

| # | Pattern | Panel | The 1,000 | Three examples from the panel: what was typed, and what came back |
|---|---|---|---|---|
| 1 | A typed word came back respelled, as a word the company's own name holds | 61 | 123 | `elite laudnry care` as "Elite Laundry Care" · `salt gobal venturse` as "Salt Global Ventures" · `royal phoneix consulting` as "Royal Phoenix Consulting" |
| 2 | A typed word, not a number or a single letter, reached no field | 26 | 69 | `bagel boss if miami beach` as "Bagel Boss" in Miami Beach, where the company is BAGEL BOSS IF MIAMI BEACH, LLC · `mecatos waterford orlando` as "Mecatos" in Orlando, where the company is MECATOS WATERFORD LLC · `cookie cutters kendall place` as "Cookie Cutters" |
| 3 | A name came back, and the step marked the note as naming no specific business | 18 | 46 | `all your computer services` · `hr syk` · `notary near me hillsborough county`, as "Notary" |
| 4 | A short form the prompt does not document came back expanded, to a word the company's name holds | 16 | 35 | `reliable svcs solution` as "Reliable Services Solution" · `shoreline dev consultants` as "Shoreline Development Consultants" · `lucky laguna svcs` as "Lucky Laguna Services" |
| 5 | A typed number or single letter reached no field | 11 | 10 | `port orange 1` as no business in the city Port Orange, where the company is PORT ORANGE 1 LLC · `maverick 75` as "Maverick" · `mecw 2` as "MECW" |
| 6 | The business name came back empty or as a placeholder | 10 | 28 | `si florida` · `screenit awesome` · `compact my dumpster`, which is a trade name |
| 7 | One typed word came back as two, or two as one | 10 | 15 | `venutre2 boca raton` as "Venture 2", where the company is VENTURE2 INC. · `latinexcursions sunny isles` as "Latin Excursions" · `dcache homesolution` as "Dcache Home Solution" |
| 8 | The note names a business, and a street came back | 9 | 40 | `prot orange 1` as "Prot Orange" with the street "1" · `maverik 75` as "Maverik" with the street "75" · `opus peace st pete` as "Opus" with the street "peace" |
| 9 | The company's principal city, which is no part of its name, came back inside the business name | 9 | 12 | `opchans plantation` as "Opchans Plantation" · `salt global gotha` as "Salt Global Gotha" · `simply good plantation` as "Simply Good Plantation" |
| 10 | A typed word came back respelled, as a word the company's name does not hold | 7 | 12 | `entreprenew west palm beach` as "Entrepreneur" · `consisnet miami` as "Consistent" · `opus paece st petersburg` as "Opus Pace" |

Pattern 1 is not a failure of the search: the model mended a slip and landed on the registered word. It is listed because the brief's second measure counts it, and because it is the other side of pattern 10. The same instruction, "fix obvious misspellings", mends 61 panel notes and breaks 7. On the 1,000 the ten most common differ by three: patterns 5, 9 and 10 fall out of the list, and three others enter it, which are a word of the company's own name returned as the city (20 notes), a word in the name that no typed word accounts for (16), and a short form expanded to a word the company's name does not hold (13). The full output of the command is in the local file `evals/synth_extract_eval.md`, which git ignores.

### What the candidates showed

Three candidate prompts were written before any of them was run on the panel, and each was then run on the panel's 500 notes once. None was changed after its panel run.

| | Candidate A | Candidate B | Candidate C |
|---|---|---|---|
| What it is | Prompt v3 with lines added: keep numbers and single letters, never split or join a word, mend only ordinary words, keep a place that is not a city in the name, the person's-name line, and a wider meaning of "names a business" | A rewrite that says to copy what was typed. Expansions only from a list of nine, spelling mended only for an ordinary word, and a city that begins a name stays in the name | Candidate B without the spelling exception: every word exactly as typed |
| Top-1 on the panel (before: 286) | **295** | 276 | 257 |
| Recall at 5 (before: 343) | 356 | 332 | 312 |
| wrong_match (before: 122) | 122 | 120 | 119 |
| Asked (before: 27) | 10 | 4 | 6 |
| No business name, by the extraction eval (before: 28) | 11 | 5 | 7 |
| A word not typed (before: 101) | 88 | 20 | 4 |
| The company's city left inside the name (before: 9) | 16 | 22 | 33 |

Candidate A was picked: it has the best top-1, and its wrong_match equals the baseline's. Three things were learned.

- **The cleaner the copy, the worse the search.** Candidates B and C did what the extraction eval measures best, with far fewer words changed, and the search found fewer companies. The search needs the model's mended spelling: a typed slip matches no registered word, and under prompt v3 the model mends about ten slips for every one it breaks (123 against 12 on the 1,000, and 61 against 7 on the panel).
- **Every candidate left more cities inside the name.** All three held a line for question Q55, that a place which is not a city stays in the business name, and Haiku then kept real cities there as well. This is the line's cost, and a later prompt needs wording for Q55 that does not have it.
- **Question Q55 was settled against the search before a prompt was written.** With the place kept in the business name, both checked notes typed as a brand and a place still put their company first. With the place returned as the city, `chick-fil-a bartram park` falls to 31st of 94 candidates. So all three candidates keep the place in the name, and none tried the city.

### The model test

The chosen prompt read all 1,500 notes once with each model, and the fallback was applied to both.

| | Haiku 5.5 (`claude-haiku-5-5`) | Sonnet 5.5 (`claude-sonnet-5-5`) |
|---|---|---|
| The 1,000: top-1 | 604 (60.4%) | **629 (62.9%)** |
| The 1,000: recall at 5 | 752 | **766** |
| The 1,000: wrong_match | 262 (26.2%) | **228 (22.8%)** |
| The 1,000: asked | 12 | 25 |
| The panel: top-1 | **302 (60.4%)** | 292 (58.4%) |
| The panel: recall at 5 | **363** | 349 |
| The panel: wrong_match | 123 | **118** |
| The panel: asked | 1 | 18 |
| All 1,500: top-1 | 906 (60.4%) | 921 (61.4%) |
| All 1,500: wrong_match | 385 (25.7%) | 346 (23.1%) |
| The panel's companies found by at least one of five notes, by top-1 | 94 of 100 | 93 of 100 |
| Typo notes first, of 200 in the 1,000 | **110** | 97 |
| Extraction eval on the 1,000: no business name, a word not typed, a typed word dropped | 41, 177, 66 | 40, 113, 28 |
| Tokens per call, on average: read and written | 1,209 and 107 | 1,111 and 127 |
| Cost of one search | $0.000174 | $0.003496 |
| Cost of all 1,500 calls | $0.26 | $5.24 |
| Time of one call: the middle call, and the 95th percentile (p95) | 0.79 s and 1.03 s | 1.85 s and 2.40 s |

**Cost line.** Haiku 5.5 is $0.10 for a million tokens read and $0.50 for a million written, and Sonnet 5.5 is $2 and $10 (Anthropic's pricing page, read on Dec 11, 2026 ✅). One search is one call, so 1,000 searches cost about $0.17 on Haiku and about $3.50 on Sonnet.

**My recommendation is Sonnet 5.5, tried in a leg of its own, and Haiku 5.5 until that leg passes a gate.** Sonnet is the only setup measured here that both puts more companies first and shows fewer wrong ones than the app does today, on both groups of notes (the 1,000: 629 and 228 against 589 and 249; the panel: 292 and 118 against 286 and 122). The wrong match is the error Datum is built to avoid, and a third of a cent and one more second per search is a small price for 34 fewer of them in a thousand. Three things keep this from being a switch today, and they are question Q94.

- **The app's call does not run on Sonnet 5.5.** `extract_fields()` forces the model to call its tool, and Sonnet 5.5 rejects a forced tool choice. The test used another call: the tool offered with `strict` set, one sentence added to the prompt that names the tool, the effort set to low, and a larger limit on the reply. All 1,500 calls came back with the tool called.
- **The 14 checked cases were not extracted with Sonnet,** so the gate of rule S17 has not been run for it.
- **Sonnet is weaker on typing slips** (97 of 200 first against 110) and it asks more often. The prompt was tuned on Haiku's mistakes, and its line against changing an invented spelling holds Sonnet back from mending real slips.

### How much the numbers move between two runs

The extraction step does not give the same answer twice. To see how far a score can move for that reason alone, the 1,000 notes were extracted a second time with each prompt.

| | Run 1 | Run 2 |
|---|---|---|
| Prompt v3: notes read the same way in both runs | 880 of 1,000 | |
| Prompt v3: top-1, recall at 5, wrong_match, asked | 589, 729, 249, 62 | 582, 720, 249, 68 |
| Prompt v4: notes read the same way in both runs | 947 of 1,000 | |
| Prompt v4 with the fallback: top-1, recall at 5, wrong_match, asked | 604, 752, 262, 12 | 609, 755, 258, 13 |

So top-1 moves by about 5 to 7 between runs, and the differences this leg reports (15 more first, 13 more wrong) are larger than that and have the same sign in both runs. Prompt v4 is also steadier: it reads 947 notes the same way twice, where prompt v3 reads 880.

---

## 1. What I built

### The picture

```
evals/synth_cases.csv, synth_panel.csv        the notes of leg G1 (1,000 held out, 500 to tune on)
evals/synth_companies.csv                     the answer key
            |
            |   prompt v3 (saved by leg G1)   three candidate prompts, on the panel only (Haiku)
            |              |                              |
            |              +----------+-------------------+
            |                         |
            |          evals/extract_eval.py     counts words: no model, no database
            |          evals/synth_run.py        the search's own score, on Postgres
            |                         |
            |          candidate A is picked on the panel      (prompt v4)
            |                         |
            +--> prompt v4 on all 1,500 notes, on Haiku and on Sonnet, and the code fallback
                                      |
                       the gate: the 14 checked cases, and wrong_match on the 1,000
                                      |
                          FAILED: 262 wrong matches against 249
                                      |
              src/datum/extract.py and the seeds stay as they are. The eval merges.
```

### Pull request 1: the extraction eval (`leg/g2-extraction-1-eval`)

- **`evals/extract_eval.py`.** It joins three files by case id: the notes, what the extraction step returned for each, and the answer key. For each note it simplifies every text the way the search does, in capitals with punctuation read as a space, and then accounts for the words.
    - A returned word that was typed is fine.
    - A returned word that was not typed is explained by a typed word that reached no field, when one fits. The script tries, in this order: an expansion the prompt documents, a typed word that came back as two neighbors or two that came back as one, a respelling (one or two slips, in a word of four letters or more), and a short form (the same first letter, and its letters in order inside the longer word).
    - What is left on the returned side was invented, and what is left on the typed side was dropped.
- **The documented expansions come from the prompt's own text.** The script reads every `short -> Long` pair, such as `grp -> Group`, out of the prompt, so the eval and the prompt cannot drift apart. An example in a prompt is written in quotes, and the quote keeps it from being read as an expansion. A test pins the five pairs of prompt v3.
- **It prints** a table of the four measures by style, and the most common failure patterns with as many example notes as `--examples` asks for. With `--examples 0` it prints no note at all. The output is saved to `evals/synth_extract_eval.md`, which the ignore pattern `evals/synth_*.md` of leg G1 already covers.
- **`tests/test_extract_eval.py`** holds 26 offline tests on invented notes. They cover each pattern, the counting, the table, the command and its refusal of a notes file without its extraction.
- **`docs/open_questions.md`** gains questions Q94, Q95 and Q96, and the row of Q55 gains what this leg tried.

### What was written and is in no pull request

**Prompt v4** is candidate A. It is kept here so that a later leg can start from it. The lines that differ from prompt v3 are marked with `+`.

```
  You extract search fields from a contractor's note about a commercial client in Florida.
  Return ONLY what the note says or clearly implies. Never invent a legal company name.
  - business_name: the name of the business, with common abbreviations expanded
    (AC -> Air Conditioning, HVAC stays HVAC, mgmt -> Management, grp -> Group, bros -> Brothers).
    Keep every word that could be part of the name, even ordinary words: business names are
    often plain phrases (e.g. "best little bakery" -> Best Little Bakery). When unsure whether
+   a word belongs to the name, keep it. Keep numbers and single letters too ("harbor 9" -> Harbor 9).
+   Fix obvious misspellings of ordinary words, but never change a word that may be the business's
+   own invented spelling, and never split one typed word into two or join two into one.
    Leave out city names, street names, and filler words like "the guy" or "off".
+   A place that is not a city, such as a neighborhood, a shopping center or a county, stays in
+   the business name where it was typed: never drop a typed place.
+   Never return a person's name as the business unless the note gives nothing else: for
+   "dana reyes, she does drywall" return Drywall, and is_specific is false. A business that is
+   named after a person ("reyes drywall") is a business name, and stays whole.
+   For a note that is only an address, leave business_name empty.
  - city: ONLY if the note contains a city name or a common nickname for one (jax -> Jacksonville).
    Never take a city from a word inside the business name. Otherwise empty.
  - street: the house number and the street exactly as typed (for example "8586 palm pwwy"), without correcting the spelling, else empty.
  - is_specific: true if the note names a specific business; false if it only describes one
+   (e.g. "the pool guy") and more details are needed to identify it. A short, plain or odd name
+   is still a name: when the words could be a business name, answer true.
```

Every example in it is invented. Prompt v3's line read "When unsure whether a word belongs to the name, keep it. Fix obvious misspellings."

**The code fallback** was written as a scratch function and applied to saved extractions. It was never in `src/datum/extract.py`. This is what it does.

1. If a business name came back that holds a letter or a digit and is not a placeholder in angle brackets, nothing changes.
2. If the street that came back begins with a house number, nothing changes, and the app's choice between the address search and a question stays as it is.
3. Otherwise the words of the note that the reply did not put in the city or the street become the business name, and the note counts as naming a business. `si florida jacksonville`, read as no business in the city Jacksonville, is searched as "si florida" in Jacksonville.
4. If that leaves no usable word, the whole note becomes the business name. A usable word holds a letter and is not AND or THE. `port orange 1`, read as no business in the city Port Orange, is searched as "port orange 1".
5. If the note itself has no usable word, nothing changes, and the app asks.

It was used for 18 of the 1,000 notes and 9 of the 500 under prompt v4, and for 15 of the 1,000 under prompt v3. Question Q96 records two things about it that are not settled: a page would show the note's own words back, and it undoes the person's-name line in one case.

### Files

| File | What it is |
|---|---|
| `evals/extract_eval.py` | The extraction eval |
| `tests/test_extract_eval.py` | 26 offline tests |
| `docs/open_questions.md` | Questions Q94 to Q96, and the result in the row of Q55 |
| `docs/legs/g2-extraction.md`, `docs/review_log.csv` | This report and two rows, in the closing pull request |

The scratch driver, the scratch fallback, the gate script and every file of extractions stayed out of git. The extractions are in `evals/synth_g2_*.csv` in the leg's worktree, which the pattern `evals/synth_*.csv` ignores.

---

## 2. Checks

`$MAIN` stands for the main checkout, `~/Work Streams/datum`, where the virtual environment lives. The commands ran from the leg's worktree, a second working copy of the repo on its own branch. `$SCRATCH` is a folder outside the repo.

### Check 1: Postgres and the key

```
$ /opt/homebrew/opt/postgresql@17/bin/pg_isready
/tmp:5432 - accepting connections
```

Postgres answered, so it was not restarted. The first live call failed with `AuthenticationError`, and every later call ran with `env -u ANTHROPIC_API_KEY` in front, as the brief says. That refused call is the one failed attempt in the count of check 7.

### Check 2: the baseline of the extraction eval

```
$ python -m evals.extract_eval --cases evals/synth_cases.csv --extracted evals/synth_extracted.csv --examples 0
The prompt documents these expansions: AC -> AIR CONDITIONING, MGMT -> MANAGEMENT, GRP -> GROUP, BROS -> BROTHERS, JAX -> JACKSONVILLE.

1000 notes of synth_cases.csv, as synth_extracted.csv holds them

| group | notes | no business name (of the notes that name one) | of which the name came back empty | a word not typed | a typed word dropped | of which the company's city | a street in the name (of the address notes) |
|---|---|---|---|---|---|---|---|
| a sloppy legal name | 200 | 22 (11.0%) | 9 | 52 (26.0%) | 18 (9.0%) | 0 | n/a |
| b brand plus city | 200 | 9 (4.5%) | 4 | 11 (5.5%) | 9 (4.5%) | 1 | n/a |
| c address only | 200 | n/a | 0 | 0 (0.0%) | 0 (0.0%) | 0 | 2 (1.0%) |
| d trade name | 200 | 21 (10.5%) | 4 | 11 (5.5%) | 27 (13.5%) | 0 | n/a |
| e typos | 200 | 22 (11.0%) | 11 | 127 (63.5%) | 24 (12.0%) | 0 | n/a |
| ALL | 1000 | 74 (9.2%) | 28 | 201 (20.1%) | 78 (7.8%) | 1 | 2 (1.0%) |

The 10 most common failure patterns among 1000 notes (330 notes show at least one):
- 123: a typed word came back respelled, as a word the company's registered or trade name holds (`respelled_to_registered`)
- 69: another typed word reached no field (`word_dropped`)
- 46: the note names a business, a name came back, and the step marked it as naming no specific business (`not_specific`)
- 40: the note names a business, and a street came back (`street_for_a_name`)
- 35: a short form the prompt does not document came back expanded, to a word the company's names hold (`expanded_to_registered`)
- 28: the note names a business, and the business name came back empty or as a placeholder (`no_name`)
- 20: a word of the company's own name came back as the city, and that city is not its principal city (`name_word_as_city`)
- 16: the business name holds a word that no typed word accounts for (`invented_word`)
- 15: one typed word came back as two, or two came back as one (`split_or_joined`)
- 13: a short form the prompt does not document came back expanded, to a word the company's names do not hold (`expanded_to_other`)
```

The 74 notes with no business name, and the 28 among them with an empty name, are the numbers leg G1 counted another way, in `evals/synth_run.py`. The same command on the panel's two files, with `--examples 3`, printed the panel's line `| ALL | 500 | 28 (7.0%) | 10 | 101 (20.2%) | 36 (7.2%) | 1 | 2 (2.0%) |` and the patterns of the Results section with their examples.

### Check 3: the three candidates on the panel

Each candidate read the 500 panel notes through the app's own `extract_fields()`, with the module's prompt swapped for the candidate's by a scratch driver. The driver saves a row after each call, gives each call 30 seconds, and writes every attempt to a ledger. It then scored each file with `python -m evals.synth_run --cases evals/synth_panel.csv --extracted <the candidate's file> --panel /nonexistent`.

```
synth_g2_panel_v4a_haiku.csv: 500 extracted, 0 failed attempts
synth_g2_panel_v4b_haiku.csv: 500 extracted, 0 failed attempts
synth_g2_panel_v4c_haiku.csv: 500 extracted, 0 failed attempts

| group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |
A      | ALL | 500 | 295 (59.0%) | 356 (71.2%) | 122 (24.4%) | 10 (2.0%) | 186 | 18 | 11 | 709 |
B      | ALL | 500 | 276 (55.2%) | 332 (66.4%) | 120 (24.0%) | 4 (0.8%) | 186 | 15 | 5 | 671 |
C      | ALL | 500 | 257 (51.4%) | 312 (62.4%) | 119 (23.8%) | 6 (1.2%) | 186 | 14 | 7 | 640 |
A with the fallback | ALL | 500 | 302 (60.4%) | 363 (72.6%) | 123 (24.6%) | 1 (0.2%) | 186 | 18 | 2 | 582 |
B with the fallback | ALL | 500 | 277 (55.4%) | 333 (66.6%) | 120 (24.0%) | 3 (0.6%) | 186 | 15 | 4 | 661 |
C with the fallback | ALL | 500 | 259 (51.8%) | 314 (62.8%) | 120 (24.0%) | 2 (0.4%) | 186 | 14 | 3 | 576 |
prompt v3 with the fallback | ALL | 500 | 291 (58.2%) | 348 (69.6%) | 125 (25.0%) | 18 (3.6%) | 186 | 8 | 19 | 659 |
```

The labels in front of each line are mine. The order of the three candidates is the same with the fallback and without it.

Before the panel runs, each candidate read 18 invented notes, such as `harbor 9` and `zentriq plumbing svcs`, to see that it returned fields at all. After the first 14, one line was changed in all three, the person's-name line, which gained its example. No candidate was changed after it read a panel note.

### Check 4: the search probe for question Q55

A scratch script asked the search for each reading of the checked cases, before any prompt was written.

```
'Cinemark'                  city=''              candidates= 29 place=1
'Cinemark Durbin Park'      city=''              candidates=  1 place=1
'Cinemark'                  city='Durbin Park'   candidates= 29 place=1
'Chick-fil-A Bartram Park'  city=''              candidates=  1 place=1
'Chick-fil-A'               city='Bartram Park'  candidates= 94 place=31
'Chick-fil-A'               city=''              candidates= 94 place=31
'V Pizza Lake Buena Vista'  city=''              candidates=  9 place=1
'V Pizza'                   city='Lake Buena Vista' candidates=385 place=1
'V Pizza'                   city='Orlando'       candidates=385 place=1
'V Pizza Orlando'           city=''              candidates= 27 place=None
```

So a place kept in the name is safe for the checked cases, a place moved to the city is not, and a real city left in the name loses the company.

### Check 5: the gate on the checked cases

The 14 checked notes were extracted once with prompt v4 into a scratch file, the fallback was applied, and a scratch script ran the same search on the same Postgres for both files in one run. It prints each case's path, its expected company's place among the candidates and its place on the page.

```
case | before: searched, rank of candidates, page | after: searched, rank of candidates, page | moved
   1 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   2 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   3 | name       2 of 10   page 2  top1 False | name       2 of 10   page 2  top1 False | stayed
   4 | name       1 of 14   page 1  top1 True  | name       1 of 14   page 1  top1 True  | stayed
   5 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   6 | name       1 of 27   page 1  top1 True  | name       1 of 27   page 1  top1 True  | stayed
   7 | ask        - of 0    page -  top1 False | name       1 of 4    page 1  top1 True  | up
   8 | name       2 of 6    page 2  top1 False | name       2 of 6    page 2  top1 False | stayed
   9 | name       1 of 29   page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
  10 | ask        - of 0    page -  top1 True  | ask        - of 0    page -  top1 True  | stayed
  11 | name       1 of 385  page 1  top1 True  | name       1 of 385  page 1  top1 True  | stayed
  12 | name       1 of 385  page 1  top1 True  | name       1 of 9    page 1  top1 True  | stayed
  13 | address    1 of 1    page 1  top1 True  | address    1 of 1    page 1  top1 True  | stayed
  14 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
before: ('ALL', 14, 11, 13, 2) after: ('ALL', 14, 12, 14, 2)
checked cases made worse (rule S17): []
```

Five of the 14 readings changed. Case 5 lost a city the note never held. Case 9 kept "Durbin Park" in the name and case 12 kept "Lake Buena Vista" there. Case 13 came back with an empty name where prompt v3 wrote a placeholder. For case 7, `realy good beer`, the model returned no business name, and the fallback searched the note's words, which put the company first of 4. The seed file was not changed, because the gate's other half failed.

### Check 6: the final score

`python -m evals.synth_run --extracted <the file> --panel evals/synth_panel.csv --panel-extracted <the panel's file>` ran once for each setup. This is the run for prompt v4 with the fallback on Haiku.

```
| group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |
| a sloppy legal name | 200 | 141 (70.5%) | 166 (83.0%) | 48 (24.0%) | 5 (2.5%) | 13 | 1 | 9 | 1092 |
| b brand plus city | 200 | 141 (70.5%) | 160 (80.0%) | 39 (19.5%) | 0 (0.0%) | 181 | 21 | 2 | 374 |
| c address only | 200 | 91 (45.5%) | 138 (69.0%) | 66 (33.0%) | 0 (0.0%) | 122 | 9 | 0 | 159 |
| d trade name | 200 | 121 (60.5%) | 158 (79.0%) | 72 (36.0%) | 4 (2.0%) | 19 | 3 | 4 | 495 |
| e typos | 200 | 110 (55.0%) | 130 (65.0%) | 37 (18.5%) | 3 (1.5%) | 10 | 1 | 8 | 539 |
| ALL | 1000 | 604 (60.4%) | 752 (75.2%) | 262 (26.2%) | 12 (1.2%) | 345 | 35 | 23 | 532 |

Where the 396 cases whose company is not first on the page went wrong:
- 100: the expected company is on the page, below the first
- 73: the name search found no candidate at all
- 61: the expected company is on the address list, below the first (the list is in document-number order)
- 51: the name search found candidates, and the expected company was not among them
- 42: the address search found no active company
- 40: the expected company was a candidate, ranked below the fifth
- 23: the note named a business, and the extraction step returned no business name to search
- 4: the address search listed other companies and not the expected one
- 2: the note was an address, and the extraction step read a business name into it

The panel: 500 notes for 100 companies
| a sloppy legal name | 100 | 80 (80.0%) | 89 (89.0%) | 17 (17.0%) | 0 (0.0%) | 8 | 1 | 0 | 755 |
| b brand plus city | 100 | 67 (67.0%) | 73 (73.0%) | 20 (20.0%) | 0 (0.0%) | 86 | 12 | 0 | 302 |
| c address only | 100 | 44 (44.0%) | 59 (59.0%) | 27 (27.0%) | 0 (0.0%) | 66 | 1 | 0 | 150 |
| d trade name | 100 | 53 (53.0%) | 77 (77.0%) | 42 (42.0%) | 1 (1.0%) | 11 | 1 | 2 | 637 |
| e typos | 100 | 58 (58.0%) | 65 (65.0%) | 17 (17.0%) | 0 (0.0%) | 15 | 3 | 0 | 258 |
| ALL | 500 | 302 (60.4%) | 363 (72.6%) | 123 (24.6%) | 1 (0.2%) | 186 | 18 | 2 | 380 |

Panel, by top-1: 94 of 100 companies were found by at least one of their 5 notes and 6 by none. A company was found by 3.02 of its 5 styles on average.
Panel, by recall at 5: 99 of 100 companies were found by at least one of their 5 notes and 1 by none. A company was found by 3.63 of its 5 styles on average.
```

The "name dropped" column counts 23 notes where the table's "asked" column counts 12, because a name note that comes back as a street with a house number is searched by address and is not asked about. The other setups' lines for all 1,000 notes:

```
prompt v4, no fallback, Haiku     | ALL | 1000 | 594 (59.4%) | 741 (74.1%) | 257 (25.7%) | 30 (3.0%) | 345 | 35 | 41 | 541 |
prompt v3 with the fallback       | ALL | 1000 | 596 (59.6%) | 736 (73.6%) | 253 (25.3%) | 47 (4.7%) | 345 | 15 | 59 | 639 |
prompt v4 with the fallback, Sonnet | ALL | 1000 | 629 (62.9%) | 766 (76.6%) | 228 (22.8%) | 25 (2.5%) | 345 | 17 | 38 | 567 |
prompt v4, no fallback, Sonnet    | ALL | 1000 | 627 (62.7%) | 764 (76.4%) | 228 (22.8%) | 27 (2.7%) | 345 | 17 | 40 | 567 |
Sonnet, the panel, with the fallback | ALL | 500 | 292 (58.4%) | 349 (69.8%) | 118 (23.6%) | 18 (3.6%) | 186 | 7 | 19 | 423 |
prompt v3, second run             | ALL | 1000 | 582 (58.2%) | 720 (72.0%) | 249 (24.9%) | 68 (6.8%) | 345 | 16 | 82 | 733 |
prompt v4 with the fallback, second run | ALL | 1000 | 609 (60.9%) | 755 (75.5%) | 258 (25.8%) | 13 (1.3%) | 345 | 34 | 23 | 581 |
```

### Check 7: the live calls and what they cost

The driver's ledger holds one line for every attempt, with the tokens the API reported for it.

```
{('claude-haiku-5-5', 'AuthenticationError'): 1, ('claude-haiku-5-5', 'ok'): 4570, ('claude-sonnet-5-5', 'ok'): 1503}
{'claude-haiku-5-5': 0.8154, 'claude-sonnet-5-5': 5.2541} total 6.0695
```

| What the calls were for | Haiku | Sonnet |
|---|---|---|
| The refused call, and two to confirm the key works with the variable removed | 3 | |
| Invented notes, to see that a prompt returns fields at all | 54 | 3 |
| Three candidates on the panel's 500 notes | 1,500 | |
| Prompt v4 on the 1,000 | 1,000 | |
| Prompt v4 on the 14 checked cases | 14 | |
| The model test on all 1,500 notes | | 1,500 |
| A second run of the 1,000 with prompt v3 and with prompt v4 | 2,000 | |
| **All** | **4,571** of 6,000 | **1,503** of 1,600 |

No call timed out and none was retried. The model test's 1,500 Haiku calls are the candidate's panel run and the run on the 1,000, so they are not counted twice.

```
claude-haiku-5-5 calls 1500 input tokens 1813708 output tokens 160645 mean in/out 1209 107 cost $0.2617 per call $0.000174 p50 s 0.791 p95 s 1.026 max 2.168 {'tool_use': 1500}
claude-sonnet-5-5 calls 1500 input tokens 1666708 output tokens 191023 mean in/out 1111 127 cost $5.2436 per call $0.003496 p50 s 1.854 p95 s 2.398 max 7.383 {'tool_use': 1500}
```

### Check 8: the offline tests and the lint

```
$ pytest -q
758 passed in 5.63s
$ ruff check src tests
All checks passed!
```

The suite had 732 tests on `main`, and this leg added 26. The run shown is the one after the fixes of review round 1.

---

## 3. Decisions I made and why

1. **The stack is two pull requests, not three.** The brief's second pull request was prompt v4, the fallback, the seeds and their tests. The gate failed, and the brief says that then `extract.py` does not change and the eval pull request opens alone. I read "alone" as "without the second", and kept the closing pull request, because the review rules put the leg report and the review log rows there and the brief asks for the report.
2. **The fallback is in no branch.** It lives in `extract.py` or nowhere, and `extract.py` may not change. Its rules are written out in section 1, so a later leg can rebuild it in an hour. The tradeoff is that its tests were never written, which the brief asked for with the code.
3. **"A typed city or place was dropped" became "a typed word was dropped".** The reason is under the baseline table. The tradeoff is that the measure also counts a dropped number or a dropped word of the name, and the patterns keep those apart.
4. **The documented expansions are read from the prompt.** A table in the eval would have to be changed by hand with every prompt. The cost is a convention: an expansion is written bare and an example in quotes.
5. **A corrected spelling counts as "a word not typed".** That is the brief's wording. The patterns split it by whether the company's own name holds the new word, because the two halves pull opposite ways.
6. **Examples came from the panel only, and the 1,000 gave counts only, until the prompt was chosen.** The brief asks for the baseline on both and says never to look at results on the 1,000 while tuning. Reading example notes from the 1,000 and then writing prompts would have been tuning on them.
7. **Three candidates on one axis: how much the model may rewrite.** Candidate A patches prompt v3, candidate B allows less and candidate C allows nothing. I expected B to win and it lost, which is the leg's most useful finding about the search.
8. **No candidate tried "the place as the city" for question Q55.** Check 4 showed it loses checked case 14, so a candidate built on it could not pass the gate, and the brief allows three.
9. **The pick used the prompt alone, and the gate used the prompt with the fallback.** That is the order of the brief's steps. With the fallback candidate A's wrong_match on the panel is 123, one above the baseline, and without it 122.
10. **The person's-name line got an example.** On invented notes the bare line did not change what Haiku returned. With the example "dana reyes, she does drywall", all three candidates returned the trade and marked the note as not specific.
11. **Sonnet's call is not the app's call.** The app forces the tool, and Sonnet 5.5 rejects that. I used the nearest call that runs and said so, and did not change `extract.py` to make the two alike.
12. **Two extra runs of the 1,000 measured the noise.** They cost about $0.35 and were inside the limits. Without them nobody could say whether 13 more wrong matches is a difference or an accident.
13. **`realy good beer` is not in the seed.** The gate script read it from a scratch file. The seed changes only with the prompt.

---

## 4. What I couldn't verify

### Not verified

- 🔴 **Every score here is on notes a model wrote.** Leg G1 said so of its own scores, and it holds for these: real notes will score lower, and nobody knows whether prompt v4's gain would carry over to them.
- 🔴 **Nobody checked a single synthetic case.** The 14 checked cases are the only ones Andres confirmed.
- 🔴 **The fallback has no tests and was never in the app.** It ran as a scratch function over saved files. What a page would look like with it was not seen.
- 🔴 **The fallback can search a person's name that the model held back.** One panel note is a person's name and a city. The model returned no business for it, as the new line asks, and the fallback then searched the name. This is question Q96, and it touches question Q91, which is for the lawyer. The note and the name are in the local files only.
- 🔴 **The person's-name line was tried on four invented notes and on nothing else.** No count exists of how often prompt v4 returns a person's name, because no file marks which synthetic notes hold one.
- 🟡 **Prompt v4 was extracted once for the 14 checked cases.** The extraction is not repeatable, and a second extraction could read a case another way. Case 10, `the pool guy off race track rd`, is the one to watch: it stays a question only while the model returns a describing word for it.
- 🟡 **Sonnet was not run on the checked cases,** and its call differs from the app's in four settings: the tool is offered and not forced, the tool is strict, one sentence is added to the prompt, and the effort is low with a larger limit on the reply.
- 🟡 **The times are from one run on the Mac,** with four calls at a time on Haiku and six on Sonnet, so the two columns were not measured under the same load.
- 🟡 **The cost is tokens times the list price, not a bill.** The token counts are the API's own, and the prices were read on Anthropic's pricing page on Dec 11, 2026.
- 🟡 **The failure patterns are a set of rules I wrote,** and a note can be put in the wrong pattern. A respelling is a word of four letters or more with one or two slips, so a mended three-letter word, such as `adn` for "and", counts as a dropped word and an invented one. The tests pin what the rules do, not that the rules are the right ones.
- 🟡 **"The company's city left inside the name" also counts a note whose city came back in both fields.**
- 🟡 **Nobody reviewed the scratch code, and every number about prompt v4, the candidates, the fallback and Sonnet passed through some of it, as did the gate's verdict, the count of calls, the cost and the times.** The numbers for prompt v3 did not: the baseline of check 2 and every "before" column come from the files leg G1 saved and from reviewed programs. The reviewed programs behind the numbers are `evals/extract_eval.py`, from this leg, and `evals/synth_run.py`, `evals/run.py`, `evals/synth_build.py`, `src/datum/extract.py` and `src/datum/search.py`, from earlier legs. The scratch code was this. (1) The driver made every live call, the 14 checked cases included. For Haiku it swapped the prompt inside the app's own `extract_fields()`, and for Sonnet it made a call of its own. It saved a row for each call and kept the ledger, which is where the count of calls, the cost and the times come from. (2) The fallback function wrote the files that every "with the fallback" score was run on. (3) The gate script of check 5 gave each checked case's place before and after, and so the verdict that no checked case got worse. (4) The probe of check 4 gave the places of the checked cases under each reading of question Q55. (5) Short snippets that were run once and kept in no file gave the table of what happened to each note, the count of 14 notes that lost first place through a city in the name, the sums over the ledger, the count of notes read the same way in two runs, and the count of every pattern. The output of the gate script and of the probe is pasted in section 2, so those two verdicts can be read from it. How any of this code called the model or the search was read by nobody.
- 🟡 **Which example is a person's name was judged by eye.** The examples in this report name companies, and each was chosen because its name does not read as a person's.
- 🟡 **The questions Q94 to Q96 were numbered to leave Q91 to Q93 for the docs pull request `docs/answers-dec11`,** which is open at the same time. Neither branch holds the other's rows, so the check for a doubled number passes on each and proves nothing about both together.
- 🟡 **The reviewer ran on "opus", the name the tool takes.** I did not confirm from a log that this was Opus 5.5.
- 🟡 **The tier of the eval is the working rule of question Q90,** which Andres has not answered.
- 🟡 **The Snowflake copy of the seed was not touched,** and nothing in this leg ran against Snowflake.
- 🟡 **The eval would miscount two shapes of note, and the local files hold neither.** A typed word that appears twice in a note and comes back once counts as kept, and a documented expansion that comes back in the street field counts as a respelled street. The reviewer of round 1 found both and checked the files.
- 🟡 **Questions Q96 and Q55 point at things that arrive in other pull requests.** Q96 names question Q91, which the docs pull request adds, and Q55 names this report, which the closing pull request adds. Until all three merge, `main` can hold a reference to a row or a file that is not there yet.
- 🟡 **No reviewer read the last two commits of the closing pull request.** One writes the results of the eval's later review rounds, of its fix-only check and of the closing pull request's own pass into this report and the review log, with the fixes they asked for in this report. The other replaces the branch names in the review log with pull request numbers.
- 🟡 **No reviewer read the last edit of either description.** In the eval's description it is the sentence about question Q96, which the fix-only check asked to be made one sentence. In the closing pull request's description it is the four fixes its quick pass asked for.
- No `Important` finding was closed with a reason, no branch was force-pushed, no working rule was changed outside the leg, and the tier table did not change.

### The review

The eval is Medium tier under the working rule of question Q90, so each round was one `reviewer` subagent, on Opus, in a fresh context. `src/` did not change, so there was no security pass. This report's pull request is Low tier and got one quick pass. Under the rule of Dec 11, 2026, which the docs pull request records, neither gets a review deck: a deck is built for High-tier pull requests only.

| Round | Who read what | Important | Nit |
|---|---|---|---|
| 1 | One reviewer, on the eval, its tests and the three new rows of the open questions | 0 | 3 |
| 2 | One reviewer, on the fixes of round 1, the description and this report's "Not verified" list | 2 | 1 |
| 3 | One reviewer, on the fixes of round 2 | 1 | 1 |
| Fix-only check | One fresh reviewer, on the two texts that changed after round 3 | 0 | 2 |
| Closing pull request | One quick pass, on this report for three narrow things, the two review log rows and the description | 1 | 3 |

**Round 1** found no `Important` problem and three smaller ones, and all three were fixed.

- **The texts promised more than the code does.** The meaning of `city_dropped` said the city reached no field, and the code counts a city of two words with one word dropped. A placeholder name was "no name" only when the step also called the note not specific. The docstring said every dropped word counts, where AND and THE do not, and that the same two files always give the same numbers, where the prompt's text is a third input. The texts now say what the code does, and a placeholder is no name in every case. No count moved: the baseline of check 2 was run again after the fix and printed the same lines.
- **Seven branches were reached by no test.** The reviewer changed each line in a scratch copy and saw all 26 tests still pass. Each branch now has a case: a documented expansion in the city field, half of a documented expansion, the three-letter limit of a respelling, a city returned as the city when it is the company's principal city, the two patterns an address note never shows, one dropped word of a two-word city, and an address note in the measure of words not typed.
- **Two rows of the open questions point at things that are not on the branch,** question Q91 and this report. The rows now say which pull request brings each.
- **It also noted, as uncertain, that four example words in the tests and comments are in the ignored notes:** three ordinary words with a typing slip, and one made-up compound. None is a name or an address. I replaced all four with invented ones.

**Round 2** read the fixes of round 1 and checked the eval's description against the diff and this report. It found two `Important` problems and one smaller one. Neither `Important` finding was in the code.

- **The description flagged nothing about a person's name** (Important). Question Q96, which the eval's pull request adds, says the fallback can search a person's name that the model held back, and it waits on the lawyer's question Q91. A description says so in one sentence under its first line when a change touches the FCRA (Fair Credit Reporting Act), and this one did not. It does now.
- **The "Not verified" list left out two scratch scripts** (Important, and the reviewer marked it uncertain). The gate script of check 5 and the search probe of check 4 produced numbers that the rows of Q95 and Q55 state as fact, and nobody reviewed either script. The list now names all four scratch scripts and says that the output of those two is pasted in section 2.
- **A comment still called the eval's choice "the app's own choice"** (Nit). Round 1's fix made a placeholder name count as no name in every case, and the app itself would search a placeholder as a name when the step also calls the note specific. The docstring and the comment now say where the eval differs from the app, and a test pins what the app's own function answers. No file holds a placeholder marked specific, so no count moved.
- The reviewer changed ten lines of the eval in a scratch copy, one at a time, and each change made a test fail, so the tests added after round 1 can fail.

**Round 3** read the three fixes of round 2. It found one `Important` problem, which the reviewer marked uncertain, and one smaller one.

- **The new item of the "Not verified" list named four scratch scripts and left out a fifth** (Important, uncertain). The driver made every live call, and so every extraction that was scored passed through it, the 14 checked cases included. The item now covers all of the leg's scratch code and says which reviewed programs stand behind the numbers.
- **The description's new sentence used "this leg" and "the fallback" before saying what they are** (Nit). It now gives each its plain meaning there.
- It confirmed that the new test line can fail, and that the comment about the placeholder is true of the app.

**The fix-only check.** Round 3 was the last allowed round and it left fixes, so one fresh reviewer read only the two texts that changed after it: the item of the "Not verified" list and the description. It found no `Important` problem, so the pull request goes on as normal. It found two smaller ones, and both were fixed in an edit that no reviewer read. The fix-only check is not a round.

- **The rewritten item now claimed too much** (Nit). It said every number in this report passed through scratch code, and the numbers for prompt v3 did not. It also left three reviewed programs out of its list. The item now says which numbers passed through scratch code and names all six programs.
- **The description's flag about a person's name had grown to three sentences** (Nit), where the rules give each such flag one. It is one sentence again.

**The closing pull request's quick pass** read this report for three narrow things (an address or a person's name, a complete "Not verified" list, and nothing that tests Andres), the two review log rows and the description. It found one `Important` problem and three smaller ones, and all four were fixed.

- **The description said the report quotes no note that begins with a house number** (Important), and the report quotes one checked case that is an address, in the text of the prompt. It is no privacy problem, because that case is in `pipeline/seeds/test_set.csv` and in `src/datum/extract.py` already. The sentence claimed more than is true. The description and this report now say that the rule covers the notes a model wrote, and that the checked cases are quoted.
- **The description named one of the two things the last commit writes** (Nit). It now names both, as this list does.
- **Three terms had no plain meaning in the description** (Nit): the gate, prompt v4 and the code fallback. Each has one now.
- **It was unsure whether one quoted note holds a first name** (Nit, uncertain). The note was a company's three-letter name and a city, and the report wrote the name with a capital, which reads as a given name. Another example stands in its place.
- It found every 🔴 and 🟡 item inside the "Not verified" list, no quiz and no question with a right answer, and both review log rows with the header's 16 columns.

**What the review did not cover.** The closing pull request's one pass does not review this report's text beyond those three things. No reviewer read the last two commits of the closing pull request, which this list names above. The fixes that the quick pass asked for are in those unread commits and in the description, and so nobody read them either.

---

## 5. Credits used

No Snowflake command ran in this leg, so it used 0 credits. The live calls cost $6.07: about $0.82 for 4,570 Haiku calls and $5.25 for 1,503 Sonnet calls, at the list prices, against the $12 Andres approved. The reviewers ran inside the Claude Code plan and were not billed by the call.

---

## 6. Open decisions for Andres

1. **What should the gate compare when a change makes the app ask less often? (Q95)** Today the gate counts wrong matches, and prompt v4 failed it with 13 more, while putting 15 more companies first and asking about 50 fewer notes. Measured as a share of the notes searched, nothing moved. The other choice is a gate on that share, under which prompt v4 would be in the app. I recommend keeping the count. Datum's rule is to ask and not guess, and the notes the old prompt turned away are the ones the search gets wrong more often than right.
2. **Should the extraction step be tried on Sonnet 5.5? (Q94)** It is the only setup that beat the app on both first places and wrong matches, at about a third of a cent a search and about a second more. I recommend a leg of its own, which changes the call, extracts the 14 checked cases with Sonnet and runs the gate.
3. **Should the app search a note's own words when the model returns no business? (Q96)** It is not built. A page would then show the note's words back, which rule W6 forbids for the note itself, and it can search a person's name the model held back. I recommend that it waits for the lawyer's answer to question Q91.
4. **The prompt line of question Q40 is not in the app.** Andres said to add it now, and the prompt that holds it failed the gate. The docs pull request records this in the row of Q40, with the working rule that no agent adds the line without a gate, and my recommendation of a small leg that adds that one line alone.

---

## Follow-ups

- **A prompt that mends spelling and still keeps a place.** Candidate A's Q55 line doubled the notes with a city left in the name. A next version should say what a city is before it says what stays, and be tried on the panel again.
- **The search could try both readings.** Every hard case in this leg is one where two readings of a note are both reasonable: with the place and without, mended and as typed. A search that tried the second reading when the first finds nothing would not need the model to guess. That is a change to the search and not to the extraction, so it was outside this leg.
- **The second writer.** Leg G1's follow-up, notes written by another model for the same companies, can be scored on extraction as well: `python -m evals.extract_eval --cases <its cases> --extracted <its extraction>`.
