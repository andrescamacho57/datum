# Leg G3: the extraction fix, and three answers built

Six branches in one stack from `origin/main` at `b4b289c`: `leg/g3-extraction-1-fallback`, `leg/g3-extraction-2-prompt`, `leg/g3-extraction-3-q36-open-flags`, `leg/g3-extraction-4-q41-city`, `leg/g3-extraction-5-q43-robots` and `leg/g3-extraction-report` · run on Dec 11 and 12, 2026 · risk tiers **Medium, High, High, High, Medium and Low** · status, brought up to date on Dec 12, 2026 after Andres's answers: **prompt v5 passed the new gate and ships on Haiku 5.5, through a call that also runs on Sonnet 5.5 and without the code fallback, which Andres left out for launch. The answers to questions Q36, Q41 and Q43 are built, and row Q103 is corrected as he answered. The fix-only check of that change stopped pull request 1 for one sentence in row Q99. Andres answered that stop the same day, the row now claims only what was measured, and no pull request of the stack is stopped.**

The extraction step is the one call to the Claude API (application programming interface, the paid service a program calls) in a Datum search. It reads the note a contractor typed and returns a business name, a city and a street, and the search then looks those up in the state's register. Leg G2 measured the step, wrote a prompt v4 for it and found that it failed its gate. This leg wrote a prompt v5, built the code fallback and a call that works on both models, drew a fresh set of 1,000 notes to judge them on, and built three answers Andres gave on Dec 10 and 11.

**The short version**

- **The gate passed, so the app's prompt changes.** The gate is Andres's, from Dec 11: no checked case gets worse, the share of searched notes where a wrong company comes first does not rise, and the count of notes with the right company in the first five rises. On 1,000 fresh held-out notes the first five rose from 709 to 752, the wrong-first share fell from 29.4% to 25.8%, and the checked cases went from 11 first and 13 in the first five to 12 and 14. These are the numbers without the code fallback, scored again on Dec 12.
- **The launch measures.** The app shows a shortlist of five, and decision d32 judges the launch on the first five and on the five-tries panel. On the fresh notes the right company is in the first five for 75.2% of notes, where it was 70.9%. On the panel, 99 of the 100 companies are found by at least one of five notes, where 98 were.
- **The fallback is left out for launch.** That is Andres's answer of Dec 12. `with_note_fallback()` stays in `src/datum/extract.py` with its tests, nothing calls it, and a test fails if the extraction step calls it again. Turning it on waits on his answer about rule W6 and on the lawyer's about a person's name (question Q99). It was worth 4 notes in 1,000 with prompt v5.
- **Pull request 1 was stopped for one sentence, and Andres answered it.** The fix-only check of that change found that row Q99 said both prompts pass the gate without the fallback. On his answer of Dec 12 the row claims the full gate for prompt v5 alone and says plainly that the 14 checked cases were never extracted with prompt v3 under the new call shape, so the full gate was not shown for pull request 1 by itself.
- **Haiku 5.5 stays, and without the fallback the tie is gone by two notes.** Sonnet has 765 notes in the first five against Haiku's 752, and each shows a wrong company first for 254 notes, of 987 and 985 searched. With the fallback that was 254 of 989 for each. No agent switched the model: Andres did not ask for it, and the lead is far inside the difference between two runs. It is his to decide (question Q100).
- **"A real city is never left inside the business name" is not reached.** Prompt v5 leaves it there for 9 of the 500 panel notes on Haiku, where prompt v4 left 16. A prompt gets close and code would have to finish it (question Q55).
- **Three answers are built.** Q36: a report's summary no longer counts a released federal lien, and says "No open flags found in the sources checked. 1 closed lien is shown below." when such liens are all it shows. Q41: St, St. and Saint are one word in a city. Q43: a hosted app answers `/robots.txt` without the access code.
- **Row Q103 is corrected, as Andres answered.** The shortened quote of Google's sentence is dropped, and the reading that a readable robots file can let an address be listed is marked not verified.
- **Cost.** $8.01 in live calls on Dec 11 and 12: 7,544 Haiku calls for $1.16 and 2,520 Sonnet calls for $6.85, against limits of 8,000 calls, 3,200 calls and $15. The re-score of Dec 12 made no call. No Snowflake credits.
- **Pull request 50 is no longer stopped.** Andres answered its stop on Dec 12, the fix is in, and its fix-only check found nothing Important. This stack does not depend on it and merges cleanly with it.

---

## After Andres's answers of Dec 12, 2026

Andres read the two stops and the leg's first decision on Dec 12, 2026, and answered in chat. This section holds what was done with his answers. Everything after it is the report as it stood before them, and a note marks each place where a table shows the fallback applied.

His message, word for word:

> Run unattended. Andres's answers of Dec 12, 2026, to the stops of leg G3:
> 1. Pull request 50: in docs/project_instructions.md, reword so the 90% first-place target is stated once, as the goal after launch, beside the launch bar.
> 2. Pull request 57: in row Q103, quote Google's sentence in full, or drop the quote, and mark the reading as not verified.
> 3. Pull request 53: leave the code fallback out for launch. Remove its use from the app's path, keep the new call shape, and record the fallback as an open question that waits on rule W6 and the lawyer. Re-score the 14 checked cases and the fresh 1,000 without the fallback and confirm the gate still passes. Rebase 54 and 58 on top and update their numbers.
> Run pytest -q, ruff check src tests and a fix-only check on each, push, and report the merge order and the final score table in under 150 words.

### What was done

| Pull request | What changed on Dec 12 | Its fix-only check |
|---|---|---|
| 50, outside this stack | `docs/project_instructions.md` states the 90% first-place target once, as the goal after launch, beside the launch bar | 0 Important, 3 Nit, all in the description and fixed there. No longer stopped |
| 1 (#53) | `extract_fields()` is the call alone. `with_note_fallback()` stays with its tests and nothing calls it. The comments in four files read as on `main` again. Row Q99 is the open question | 1 Important and 2 Nit, which stopped it. Andres answered, the row was fixed, and the check of that fix found 0 Important and 3 Nit, all in the description and fixed there |
| 2 (#54) | Replayed on pull request 1. Two comments no longer say the fallback runs, and row Q100 holds the numbers without it. Leaving the fallback out changed no seed row | 0 Important and 3 Nit. One was in a comment of `src/datum/extract.py`, which said a held-back name always leads to a question when a reply with a street goes to the address search: fixed in a commit of its own. Two were in the description: decision 1 called Sonnet's lead "two notes" when it is two more notes searched, and one sentence said no seed row changed when it meant that leaving the fallback out changed none. Both are fixed there. No reviewer read these three fixes. |
| 3 and 4 (#55, #56) | Replayed only. `git range-diff` shows each commit's own change as it was reviewed, with other lines around it in two files | None: nothing of their own changed |
| 5 (#57) | Replayed, and row Q103 drops the shortened quote and marks its reading not verified, in two commits | 0 Important and 2 Nit. One was in row Q103: the new sentence gave the reviewer's reading of Google's pages the author's date. The reviewer read them on Dec 11 and the author on Dec 12, and the row says so now, in a commit of its own. The other was in the description, whose new first sentence had dropped the plain meaning of "leg" and the check its third line points to: fixed there. No reviewer read these two fixes. |
| 6 (#58) | Replayed, with this section, the top of the report and the six rows of the review log | 0 Important and 3 Nit, in the description and in rows 53 and 58 of the review log: commits no reviewer read were no longer named, the description had lost the branch that merges before it and three plain meanings, and one sentence about Sonnet 5.5 could be read as a tie. All are fixed, in the description and in the commit that records this result. No reviewer read those fixes. |

**Pull request 1 was stopped, and is not any more.** The fix-only check of the change read the two new commits and the new description. Its Important finding: row Q99 says of prompt v3 and prompt v5 that "Both pass the gate of decision d31 without it". The gate has three parts, and the first is the 14 checked cases. For prompt v5 all three were scored without the fallback, as the tables below show. For prompt v3 in the new call, which is what pull request 1 holds by itself, the 14 checked cases were never extracted, so only the two parts on the 1,000 notes were scored. The row claims more than was measured. By the rule of the fix-only check nobody fixed the row: it is decision 1 of the pull request's description, with my recommendation, which is to claim the full gate for prompt v5 alone. The check's two Nits: the description no longer named two earlier commits that no reviewer read, which is fixed in the description, and row Q99's rewrite dropped the working rule for a reply with a street, which is left for the same answer because it is in the same row. The code is not in any of the three.

By the stack's rule, every pull request above a stopped one stops with it. Andres's message asks by name for the work on pull requests 54, 57 and 58, so that work was done while pull request 1 was stopped, and each description above the first said in its first sentence that it sat on a stopped pull request.

**Andres's second answer of Dec 12.** His words: "On pull request 53's stop: fix row Q99 so it claims only what was measured. Say plainly that the 14 checked cases were never extracted with prompt v3 under the new call shape, and so the full gate was not shown for that setup. Run a fix-only check on that change, push, and report the final merge order in under 100 words. Do not stop again for a wording finding in a document; take the reading that claims less and note it." He also said to keep the measured scores. Row Q99 now says that prompt v5 passes all three parts of the gate without the fallback, that prompt v3 under the new call shape passed the two parts scored on the 1,000 notes, and that its 14 checked cases were never extracted, so the full gate was not shown for that setup. The working rule for a reply with a street is back in the row, marked as my recommendation. The fix-only check of that change found 0 Important and 3 Nit, all in the description: it held a history of the stop, it left the gate and prompt v3 without a plain meaning, and one decision had no reason. All three are fixed there, each by the reading that claims less. The five branches above were replayed once more, and their descriptions no longer say they sit on a stopped pull request.

### The gate, without the fallback

"Today" is prompt v3 through the call `main` has, on Haiku 5.5. "After" is prompt v5 through the new call on Haiku 5.5 with no fallback, which is what the stack now ships.

| Part of the gate | Today | After | Result |
|---|---|---|---|
| 1. No checked case gets worse (the 14 rows of `pipeline/seeds/test_set.csv`) | 11 first, 13 in the first five | 12 first, 14 in the first five. No case is worse, and case 7 moves from asked to first | passed |
| 2. The share of searched notes where a wrong company comes first does not rise (1,000 fresh held-out notes) | 278 of 945, which is 29.4% | 254 of 985, which is 25.8% | passed |
| 3. The count of notes with the right company in the first five rises (the same notes) | 709 | 752 | passed |

The second extraction of the same 1,000 notes passes as well: 29.6% against 26.4%, and 709 against 748. The seed did not change: its 14 rows are the model's own replies, and the fallback had changed none of them.

### The scores before and after, without the fallback

**The 1,000 fresh held-out notes**

| Style | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 200 | 141 | 158 | 160 | 174 | 40 | 28 | 13 | 7 |
| b, brand plus city | 200 | 130 | 146 | 153 | 168 | 48 | 47 | 12 | 0 |
| c, address only | 200 | 86 | 89 | 126 | 129 | 64 | 61 | 0 | 0 |
| d, trade name | 200 | 89 | 100 | 136 | 151 | 91 | 91 | 13 | 4 |
| e, typos | 200 | 124 | 123 | 134 | 130 | 35 | 27 | 17 | 4 |
| **All 1,000** | 1,000 | **570 (57.0%)** | **616 (61.6%)** | **709 (70.9%)** | **752 (75.2%)** | **278** | **254** | **55** | **15** |
| The 14 checked cases | 14 | 11 | 12 | 13 | 14 | 2 | 2 | 2 | 1 |

**The five-tries panel** (the prompt was chosen on these notes, so this is the tuned score)

| Style | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 100 | 74 | 80 | 80 | 89 | 17 | 17 | 6 | 1 |
| b, brand plus city | 100 | 64 | 76 | 71 | 82 | 20 | 17 | 6 | 0 |
| c, address only | 100 | 44 | 43 | 59 | 58 | 27 | 27 | 0 | 0 |
| d, trade name | 100 | 48 | 52 | 70 | 72 | 41 | 37 | 7 | 5 |
| e, typos | 100 | 56 | 53 | 63 | 60 | 17 | 17 | 8 | 1 |
| **All 500** | 500 | **286 (57.2%)** | **304 (60.8%)** | **343 (68.6%)** | **361 (72.2%)** | **122** | **115** | **27** | **7** |

| The panel's question: with five tries, how many of the 100 companies does at least one note find? | Before | After |
|---|---|---|
| By recall at 5, which is what the launch is judged on | 98 | 99 |
| By top-1 | 91 | 93 |
| Styles that put the company first, per company, on average | 2.86 of 5 | 3.04 of 5 |

### What each part did, with what ships marked

| Setup, on Haiku 5.5, on the fresh notes | Top-1 | Recall at 5 | wrong_match | Asked | Wrong-first share of searched notes |
|---|---|---|---|---|---|
| Today: prompt v3, the tool forced | 570 | 709 | 278 | 55 | 29.4% |
| Prompt v3 in the new call, which is pull request 1 alone | 587 | 727 | 266 | 65 | 28.4% |
| Prompt v3 in the new call, with the fallback (not built in) | 607 | 750 | 271 | 34 | 28.1% |
| **Prompt v5 in the new call, which is what ships** | **616** | **752** | **254** | **15** | **25.8%** |
| Prompt v5 in the new call, with the fallback (not built in) | 620 | 756 | 254 | 11 | 25.7% |

Leaving the fallback out costs 4 notes in the first five with prompt v5, and the app asks about 4 more notes. With prompt v3 alone it costs 23, which matters only if pull request 1 merges and pull request 2 does not.

### The two models, without the fallback

| | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| The gate, all three parts | passed | passed |
| The 14 checked cases | 12 first, 14 in the first five | 12 first, 14 in the first five, none worse (scored again on Dec 12 from the saved replies) |
| Fresh notes, first extraction: top-1 | 616 | 620 |
| Fresh notes, first extraction: recall at 5 | 752 | **765** |
| Fresh notes, first extraction: wrong first, of the notes searched | 254 of 985 (25.79%) | **254 of 987 (25.73%)** |
| Fresh notes, second extraction: top-1 and recall at 5 | 610 and 748 | **625 and 767** |
| Fresh notes, second extraction: wrong first, of the notes searched | 260 of 986 (26.4%) | **250 of 988 (25.3%)** |
| The panel: top-1 and recall at 5 | 304 and 361 | **316 and 373** |
| The panel: wrong first, of the notes searched | 115 of 493 (23.3%) | **110 of 494 (22.3%)** |
| The panel's companies found by at least one of five notes, by recall at 5 and by top-1 | 99 and 93 | 99 and 95 |

**Haiku 5.5 stays, and the reason has changed.** The leg kept Haiku because the two models tied on the wrong-first share, 254 of 989 each, and Andres's rule asks that Sonnet beat Haiku on both measures. Without the fallback each still shows a wrong company first for 254 notes, and Sonnet searched two more notes, so its share is the lower one by 0.06 of a point. Read to the letter, the rule's condition is now met in the first extraction too. The model was not switched: Andres's answers of Dec 12 do not ask for it, a count moves by about 6 between two runs, and the switch needs the 14 seed rows from Sonnet's own extraction, which is a High-tier change of its own. It is his to decide, and row Q100 holds these numbers.

### The checks of Dec 12

**No model was called.** Every score here comes from `python -m evals.synth_run` on the extractions the leg saved on Dec 11 and 12, which are the model's replies before the fallback was applied. The 14 checked cases and the gate were read by two scratch scripts, which stayed out of git.

The gate's parts 2 and 3, as the scratch script printed them from the saved results. It compares whole numbers, so no rounding decides it:

```
pr 53 alone (prompt v3, new call, no fallback): before: notes 1000, first 570, in the first five 709, wrong first 278, asked 55, searched 945, wrong-first share of searched 0.2942 (29.4%)
pr 53 alone (prompt v3, new call, no fallback): after:  notes 1000, first 587, in the first five 727, wrong first 266, asked 65, searched 935, wrong-first share of searched 0.2845 (28.4%)
pr 53 alone (prompt v3, new call, no fallback): part 2, the wrong-first share of searched notes does not rise: PASSED
pr 53 alone (prompt v3, new call, no fallback): part 3, more notes with the right company in the first five: PASSED (709 -> 727)
haiku (prompt v5, no fallback): after:  notes 1000, first 616, in the first five 752, wrong first 254, asked 15, searched 985, wrong-first share of searched 0.2579 (25.8%)
haiku (prompt v5, no fallback): part 2, the wrong-first share of searched notes does not rise: PASSED
haiku (prompt v5, no fallback): part 3, more notes with the right company in the first five: PASSED (709 -> 752)
sonnet (prompt v5, no fallback): after:  notes 1000, first 620, in the first five 765, wrong first 254, asked 13, searched 987, wrong-first share of searched 0.2573 (25.7%)
sonnet (prompt v5, no fallback): part 2, the wrong-first share of searched notes does not rise: PASSED
sonnet (prompt v5, no fallback): part 3, more notes with the right company in the first five: PASSED (709 -> 765)
haiku run 2: before: notes 1000, first 569, in the first five 709, wrong first 279, asked 59, searched 941, wrong-first share of searched 0.2965 (29.6%)
haiku run 2: after:  notes 1000, first 610, in the first five 748, wrong first 260, asked 14, searched 986, wrong-first share of searched 0.2637 (26.4%)
haiku run 2: part 2, the wrong-first share of searched notes does not rise: PASSED
haiku run 2: part 3, more notes with the right company in the first five: PASSED (709 -> 748)
sonnet run 2: after:  notes 1000, first 625, in the first five 767, wrong first 250, asked 12, searched 988, wrong-first share of searched 0.2530 (25.3%)
sonnet run 2: part 2, the wrong-first share of searched notes does not rise: PASSED
sonnet run 2: part 3, more notes with the right company in the first five: PASSED (709 -> 767)
panel today: notes 500, first 286, in the first five 343, wrong first 122, asked 27, searched 473; of 100 companies, found by at least one note: 98 by the first five, 91 by first place
panel v5_haiku: notes 500, first 304, in the first five 361, wrong first 115, asked 7, searched 493; of 100 companies, found by at least one note: 99 by the first five, 93 by first place
panel v5_sonnet: notes 500, first 316, in the first five 373, wrong first 110, asked 6, searched 494; of 100 companies, found by at least one note: 99 by the first five, 95 by first place
```

The "before" line of the first extraction is the same in each block and is shown once, and so is that of the second.

The gate's part 1. The same search ran on the same Postgres for the seed on `main` and for the model's saved replies to the 14 checked notes with prompt v5 on Haiku 5.5, with no fallback:

```
case | before | after | moved
   1 | name       1 of 1    top1 True  top5 True  | name       1 of 1    top1 True  top5 True  | stayed
   2 | name       1 of 1    top1 True  top5 True  | name       1 of 1    top1 True  top5 True  | stayed
   3 | name       2 of 10   top1 False top5 True  | name       2 of 10   top1 False top5 True  | stayed
   4 | name       1 of 14   top1 True  top5 True  | name       1 of 14   top1 True  top5 True  | stayed
   5 | name       1 of 1    top1 True  top5 True  | name       1 of 1    top1 True  top5 True  | stayed
   6 | name       1 of 27   top1 True  top5 True  | name       1 of 27   top1 True  top5 True  | stayed
   7 | ask        - of 0    top1 False top5 False | name       1 of 7    top1 True  top5 True  | up
   8 | name       2 of 6    top1 False top5 True  | name       2 of 6    top1 False top5 True  | stayed
   9 | name       1 of 29   top1 True  top5 True  | name       1 of 1    top1 True  top5 True  | stayed
  10 | ask        - of 0    top1 True  top5 True  | ask        - of 0    top1 True  top5 True  | stayed
  11 | name       1 of 385  top1 True  top5 True  | name       1 of 385  top1 True  top5 True  | stayed
  12 | name       1 of 385  top1 True  top5 True  | name       1 of 385  top1 True  top5 True  | stayed
  13 | address    1 of 1    top1 True  top5 True  | address    1 of 1    top1 True  top5 True  | stayed
  14 | name       1 of 1    top1 True  top5 True  | name       1 of 1    top1 True  top5 True  | stayed
before: ('ALL', 14, 11, 13, 2) after: ('ALL', 14, 12, 14, 2)
checked cases made worse (rule S17): []
seed rows: 14 | saved model replies: 14 | equal on every seed column, order aside: True
```

The last line compares the committed seed with those saved replies, so the seed is what the gate was run on. The repo's own command on the replayed branch of pull request 2 agrees:

```
$ python -m evals.run --backend postgres
group                    cases  top-1  recall@5  wrong_match
contractor_search            4      4         4            0
legal_name_variant           8      6         8            2
real_world_reference         2      2         2            0
ALL                         14     12        14            2
```

The extraction eval's counts in "What the extraction eval counts" below were always taken on the model's own replies, so they stand: on the fresh notes prompt v5 on Haiku returned no business name for 23 notes and left the company's own city in the name for 17, and the command printed the same on Dec 12.

The offline tests and the lint, at the top of each branch after the replay, with the main checkout's virtual environment:

```
docs/answers-dec11                   758 passed    ruff check src tests: All checks passed!
leg/g3-extraction-1-fallback         800 passed    All checks passed!
leg/g3-extraction-2-prompt           802 passed    All checks passed!
leg/g3-extraction-3-q36-open-flags   810 passed    All checks passed!
leg/g3-extraction-4-q41-city         860 passed    All checks passed!
leg/g3-extraction-5-q43-robots       896 passed    All checks passed!
leg/g3-extraction-report             896 passed    All checks passed!
```

Each count is 2 higher than in check 12 below, because the one test of "the call and then the fallback" became three cases of "the call alone". The size of each pull request against the branch below it, by the command of the size budget:

```
1-fallback:          4 files changed, 421 insertions(+), 93 deletions(-)     of which under src/: 142 and 77
2-prompt:            5 files changed, 165 insertions(+), 43 deletions(-)     of which under src/: 53 and 17
3-q36-open-flags:    8 files changed, 186 insertions(+), 15 deletions(-)     of which under src/: 45 and 6
4-q41-city:          5 files changed, 163 insertions(+), 17 deletions(-)     of which under src/: 46 and 10
5-q43-robots:        5 files changed, 49 insertions(+), 7 deletions(-)       of which under src/: 17 and 4
```

Pull request 1 now changes 4 files and not 8, because its comments in four files are gone.

---

## The brief

Andres gave the brief in chat on Dec 11, 2026, and no file under `docs/prompts/` holds it, so no separate brief pull request exists. This is the brief, word for word.

> Run unattended. Do not ask questions or wait for approval. This prompt is the brief for leg G3; quote it in the leg report. Never read .env; if an API call fails with AuthenticationError, put `env -u ANTHROPIC_API_KEY` in front. Start Postgres with `brew services start postgresql@17` if it does not answer.
>
> PART 1. FINISH PULL REQUEST 50 FIRST. Rebase its branch on origin/main and resolve the conflict in docs/review_log.csv by keeping every row from both sides. On the same branch, record Andres's decisions of Dec 11, 2026:
> - Review decks: no review deck is built for any pull request for now, at any tier. Decks may return later as study material for legs and architecture. Change REVIEW.md, docs/review_process.md and docs/project_instructions.md to say so.
> - Q36 wording: when a company's only flags are released liens, the summary reads "No open flags found in the sources checked. 1 closed lien is shown below." with the count and the plural made to fit.
> - The extraction gate from now on: no checked case gets worse as rule S17 measures it, the share of searched notes where a wrong company comes first does not rise, and the count of notes with the right company in the first five rises.
> - The launch bar: the Dec 15 launch is judged on the first-five count and the five-tries panel, because the app shows a shortlist of five. The target of 90% first place on the checked test set stays as the goal after launch.
> Run a fix-only check on what changed, push (a force-push of this branch is allowed after the rebase), and go on. Do not wait for the merge.
>
> PART 2. LEG G3, THE EXTRACTION FIX. Read docs/legs/g2-extraction.md, evals/extract_eval.py, evals/synth_run.py and src/datum/extract.py.
> a. A fresh held-out set. The first 1,000 have now been looked at twice, so draw 1,000 new companies with a new seed using evals/synth_build.py, and have Sonnet 5.5 subagents write their notes as in leg G1. Keep the files out of git. Score today's prompt v3 on it as the baseline.
> b. Prompt v5. Start from prompt v4. Rework the Q55 line so that a real city is never left inside the business name, while a place the model does not take for a city is still kept. Keep the line that a person's name is not returned as the business unless the note gives nothing else. Tune on the 500 panel notes only, with at most three candidates.
> c. The code fallback, in src/datum with tests: when extraction returns no business name and no street that begins with a house number, and the note holds usable words, the search uses the note's words as the business name.
> d. Sonnet 5.5 done properly. Give the extraction call a shape that works on claude-sonnet-5-5 as well as on Haiku 5.5, without a forced tool choice, and validate the reply in code. Extract the 14 checked cases and both synthetic sets with each model.
> e. Decide by the new gate, on the fresh held-out set. Ship prompt v5 with the fallback if it passes. Make Sonnet 5.5 the app's extraction model only if it passes the gate, beats Haiku on both first-five and the wrong-first share, and keeps the p95 of a whole search under 4 seconds. Otherwise keep Haiku. Re-extract pipeline/seeds/extracted_inputs.csv with whatever ships. If nothing passes, change no app code and report why.
>
> PART 3. BUILD THREE ANSWERS, each in its own small pull request with tests:
> - Q36: the summary counts open flags only, a released lien still shows on its card as closed, and the sentence above is used. Keep rule W4's banned words.
> - Q41: in the city comparison, ST, ST. and SAINT count as one word, and punctuation is ignored.
> - Q43: /robots.txt answers without the access code when the app is hosted, and still tells crawlers to stay out. Every other route stays behind the code.
>
> LIMITS. At most 8,000 live Haiku calls and 3,200 live Sonnet calls, and at most $15 in total. Stop at either limit. No Snowflake.
>
> PULL REQUESTS. Follow docs/review_process.md: one thing per pull request, the size budget, a stack for leg G3 (the fallback and call shape; the prompt and seeds; a closing pull request with docs/legs/g3-extraction.md, its "Not verified" list and the review log rows). Name each tier from REVIEW.md, run pytest -q and ruff check src tests, run the reviewer subagent on Opus 5.5 at the depth each tier sets, fix every Important finding, and keep each description within 450 words. No quiz questions and no decks.
>
> End with a short report: every link with its tier and merge order, the before-and-after table on the fresh held-out set and the panel, which model ships and why, the dollars spent, and anything you could not do.

Part 1 is pull request 50, on the branch `docs/answers-dec11`, and it is not part of this stack. Its second fix-only check found one Important problem, so it is stopped and waits for Andres's answer, and this stack is built on `main` and not on it. Parts 2 and 3 are this leg: six pull requests in one stack.

---

## Results

**Read this section with the one above it.** The tables here are as the leg measured them on Dec 11 and 12, with the code fallback applied wherever a row says "what ships" or "After". The fallback was left out on Dec 12, and the section "After Andres's answers of Dec 12, 2026" holds the same tables without it. "Today" and "before" are the same in both.

### The gate

The gate is Andres's, set on Dec 11, 2026, and decision d31 in pull request 50 records it. It has three parts. A searched note is one the app does not ask about. Rule S17 of the Florida brief says a checked case is worse when its expected company drops by rank, drops on the page or leaves the first five, or when a note that should be asked about gets a company. "Today" is prompt v3 through the call `main` has, on Haiku 5.5. "After" is prompt v5 through the new call with the code fallback, on Haiku 5.5, which is what the stack ships.

| Part of the gate | Today | After | Result |
|---|---|---|---|
| 1. No checked case gets worse (the 14 rows of `pipeline/seeds/test_set.csv`) | 11 first, 13 in the first five | 12 first, 14 in the first five. No case is worse, and case 7 moves from asked to first | passed |
| 2. The share of searched notes where a wrong company comes first does not rise (1,000 fresh held-out notes) | 278 of 945, which is 29.4% | 254 of 989, which is 25.7% | passed |
| 3. The count of notes with the right company in the first five rises (the same notes) | 709 | 756 | passed |

A second extraction of the same 1,000 notes with each setup passed again: 29.6% against 26.2%, and 709 against 753.

### The scores before and after

Top-1 means the expected company is first on the page. Recall at 5 means it is among the first five. wrong_match means the search showed a company first and it was not the expected one. "Asked" means the app shows no company and asks for more details.

**The 1,000 fresh held-out notes** (seed 20261211, none of them seen before the prompt was chosen)

| Style | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 200 | 141 | 161 | 160 | 177 | 40 | 28 | 13 | 4 |
| b, brand plus city | 200 | 130 | 146 | 153 | 168 | 48 | 47 | 12 | 0 |
| c, address only | 200 | 86 | 89 | 126 | 129 | 64 | 61 | 0 | 0 |
| d, trade name | 200 | 89 | 101 | 136 | 152 | 91 | 91 | 13 | 3 |
| e, typos | 200 | 124 | 123 | 134 | 130 | 35 | 27 | 17 | 4 |
| **All 1,000** | 1,000 | **570 (57.0%)** | **620 (62.0%)** | **709 (70.9%)** | **756 (75.6%)** | **278** | **254** | **55** | **11** |
| The 14 checked cases | 14 | 11 | 12 | 13 | 14 | 2 | 2 | 2 | 1 |

**The five-tries panel** (100 companies of leg G1, each with one note in each of the five styles; the prompt was chosen on these notes, so this is the tuned score)

| Style | Notes | Top-1 before | Top-1 after | Recall at 5 before | Recall at 5 after | wrong_match before | wrong_match after | Asked before | Asked after |
|---|---|---|---|---|---|---|---|---|---|
| a, sloppy legal name | 100 | 74 | 80 | 80 | 89 | 17 | 17 | 6 | 1 |
| b, brand plus city | 100 | 64 | 76 | 71 | 82 | 20 | 17 | 6 | 0 |
| c, address only | 100 | 44 | 43 | 59 | 58 | 27 | 27 | 0 | 0 |
| d, trade name | 100 | 48 | 53 | 70 | 73 | 41 | 37 | 7 | 4 |
| e, typos | 100 | 56 | 53 | 63 | 60 | 17 | 18 | 8 | 0 |
| **All 500** | 500 | **286 (57.2%)** | **305 (61.0%)** | **343 (68.6%)** | **362 (72.4%)** | **122** | **116** | **27** | **5** |

| The panel's question: with five tries, how many of the 100 companies does at least one note find? | Before | After |
|---|---|---|
| By recall at 5, which is what the launch is judged on | 98 | 99 |
| By top-1 | 91 | 93 |
| Styles that put the company first, per company, on average | 2.86 of 5 | 3.05 of 5 |

Two things in these tables go the other way. The typo style is a little lower on both sets, 134 to 130 in the first five on the fresh notes and 63 to 60 on the panel, because prompt v5 keeps prompt v4's line against changing a word that may be an invented spelling. And the address style moved by one note on the panel, which is the size of the difference between two runs.

### What each part did, on the fresh notes

| Setup, on Haiku 5.5 | Top-1 | Recall at 5 | wrong_match | Asked | Wrong-first share of searched notes |
|---|---|---|---|---|---|
| Today: prompt v3, the tool forced | 570 | 709 | 278 | 55 | 29.4% |
| Prompt v3 in the new call | 587 | 727 | 266 | 65 | 28.4% |
| Prompt v3 in the new call, with the fallback, which is pull request 1 alone | 607 | 750 | 271 | 34 | 28.1% |
| Prompt v5 in the new call, which is what ships since Dec 12 | 616 | 752 | 254 | 15 | 25.8% |
| Prompt v5 in the new call, with the fallback, which is what the leg first shipped | 620 | 756 | 254 | 11 | 25.7% |

- **The new call helps by itself.** The model now thinks before it answers, and with the same prompt it puts 17 more companies first.
- **The fallback matters with prompt v3 and hardly at all with prompt v5.** Prompt v3 leaves the name empty often, so the fallback puts 20 more companies first. Prompt v5 rarely does, so the fallback is used for 4 of the 1,000 notes, and all 4 find their company.
- **Prompt v5 passes the gate without the fallback.** That matters for decision 1 of pull request 1.

### What the extraction eval counts, on the fresh notes

`evals/extract_eval.py` counts words and uses no model. The first row is out of the 800 notes that name a business.

| Measure | Today | Prompt v5, Haiku | Prompt v5, Sonnet |
|---|---|---|---|
| No business name to search | 65 (8.1%) | 23 (2.9%) | 23 (2.9%) |
| A word in the name that was not typed | 216 | 141 | 158 |
| A typed word that reached no field | 79 | 24 | 14 |
| The company's own city left inside the business name | 18 | 17 | 12 |

The last row is the one the brief asked to bring to zero. Prompt v5 did not make it worse, as prompt v4 did in leg G2, and it did not bring it to zero.

### The model test

Prompt v5, the new call and the fallback, on each model. The brief's rule: Sonnet 5.5 becomes the app's model only if it passes the gate, beats Haiku on both the first-five count and the wrong-first share, and keeps the 95th percentile of a whole search under 4 seconds.

| | Haiku 5.5 (`claude-haiku-5-5`) | Sonnet 5.5 (`claude-sonnet-5-5`) |
|---|---|---|
| The gate, all three parts | passed | passed |
| The 14 checked cases | 12 first, 14 in the first five | 12 first, 14 in the first five |
| Fresh notes, first extraction: top-1 | 620 | 622 |
| Fresh notes, first extraction: recall at 5 | 756 | **767** |
| Fresh notes, first extraction: wrong first, of the notes searched | 254 of 989 (25.7%) | 254 of 989 (25.7%) |
| Fresh notes, second extraction: recall at 5 | 753 | **770** |
| Fresh notes, second extraction: wrong first, of the notes searched | 260 of 991 (26.2%) | **250 of 991 (25.2%)** |
| The panel: recall at 5 | 362 | **374** |
| The panel: wrong first, of the notes searched | 116 of 495 (23.4%) | **110 of 495 (22.2%)** |
| The panel's companies found by at least one of five notes, by recall at 5 and by top-1 | 99 and 93 | 99 and 95 |
| The company's city left inside the name, of the 500 panel notes | 9 | 3 |
| Tokens per call, on average: read and written | 1,153 and 143 | 1,153 and 41 |
| Cost of one search | $0.00019 | $0.0027 |
| Time of one call: the middle call, and the 95th percentile (p95) | 1.06 s and 2.03 s | 0.96 s and 1.64 s |
| Time of a whole search, the call and the search: p95 | 2.46 s | 2.40 s |

**Haiku 5.5 ships.** In the first extraction of the fresh notes, which is the one the leg decided on, Sonnet has 11 more notes in the first five and the same wrong-first share, 254 of 989. A tie is not "beats", and the rule's other branch is "otherwise keep Haiku". Sonnet passes the other two conditions.

**What the rest of the evidence says, and it is Andres's to weigh (question Q100).** In the second extraction Sonnet is ahead on both measures, and on the panel as well. Across the six comparisons it is ahead five times, level once and never behind. My recommendation is to switch in a small pull request of its own: one line, and the 14 seed rows from Sonnet's extraction of the checked cases.

**Cost line.** Haiku 5.5 is $0.10 for a million tokens read and $0.50 for a million written, and Sonnet 5.5 is $2 and $10 (Anthropic's pricing page, as leg G2 read it on Dec 11, 2026 🟡, not read again here). One search is one call. At 1,000 searches a month, a number chosen only to show the size 🔴, that is about $0.19 a month on Haiku and about $2.72 on Sonnet. Today's call costs about $0.15 for the same 1,000 searches.

### How much the numbers move between two runs

The extraction step does not give the same answer twice, so the 1,000 fresh notes were extracted a second time with each setup.

| | First extraction | Second extraction |
|---|---|---|
| Today: top-1, recall at 5, wrong_match, asked | 570, 709, 278, 55 | 569, 709, 279, 59 |
| Prompt v5 with the fallback, Haiku | 620, 756, 254, 11 | 615, 753, 260, 9 |
| Prompt v5 with the fallback, Sonnet | 622, 767, 254, 11 | 628, 770, 250, 9 |

A count moves by up to about 6 between two runs. The gate's differences, 47 more notes in the first five and 24 fewer wrong, are several times that and have the same sign in both runs. The two models differ by 0 wrong matches in the first run and by 10 in the second, which is why one run cannot settle the model.

---

## 1. What I built

### The picture

```
the register's raw files ──> evals/synth_build.py's draw(), seed 20261211, the first draw's companies left out
                                      |
                       1,000 fresh companies, 200 per style ──> 10 writers on Sonnet, 100 notes each
                                      |
        the fresh held-out set (evals/synth_g3_*.csv, ignored by git)          the panel's 500 notes of leg G1
                                      |                                                    |
     baseline: prompt v3, today's call, Haiku                        the call's shape, then three candidate prompts
                                      |                                                    |
                                      |                                    candidate C is picked ──> prompt v5
                                      |                                                    |
                                      +──────── prompt v5, new call, code fallback ────────+
                                                     Haiku 5.5 and Sonnet 5.5
                                                               |
                 the gate: 14 checked cases · share of searched notes wrong first · notes in the first five
                                                               |
                               PASSED on both models. Haiku 5.5 ships, by the brief's rule.
```

### The stack

| # | Branch | What it does | Tier |
|---|---|---|---|
| 1 | `leg/g3-extraction-1-fallback` | The call that forces no tool, the check of its reply, and the code fallback | Medium |
| 2 | `leg/g3-extraction-2-prompt` | Prompt v5 and the 14 seed rows extracted again | High |
| 3 | `leg/g3-extraction-3-q36-open-flags` | Q36: the summary counts open flags only | High |
| 4 | `leg/g3-extraction-4-q41-city` | Q41: ST, ST. and SAINT are one word in a city | High |
| 5 | `leg/g3-extraction-5-q43-robots` | Q43: a hosted app answers `/robots.txt` without the code | Medium |
| 6 | `leg/g3-extraction-report` | This report and the six rows of the review log | Low |

Each branch is built on the one below it, every pull request targets `main`, and Andres merges from the bottom up.

### Pull request 1: the call and the fallback

- **The call (`ask_model()` in `src/datum/extract.py`).** Until now the call offered the model a tool and forced it to use it, and Sonnet 5.5 answers a forced tool choice with an error. The new call offers no tool. It asks for structured output: the reply is held to a JSON schema, which is a description of the four fields and their kinds, and it comes back as one piece of JSON text.
- **The check (`read_reply()`).** The schema is the API's promise, and plain code checks it. A reply that stopped for any reason but a finished answer is refused, and so is one with no text, text that is not JSON, a missing or added field, or a value of the wrong kind. No error message holds the reply or the note (rule W6), and no error carries the JSON decoder's error along with it, because that error holds the reply's text.
- **The effort.** Both models now think before they answer. The setting for how much is `medium`, which is Haiku 5.5's own default written out. At `low`, Haiku left the business name empty for more panel notes: 268 first and 326 in the first five, against 292 and 351 at `medium`, and against 286 and 343 for today's call.
- **The fallback (`with_note_fallback()`).** Plain code after the model's reply.
    1. A business name came back: nothing changes.
    2. A street came back: nothing changes. With a house number the address search runs as before. Without one the model read a place, and the app asks, as rule S7 says of `4th st south`.
    3. Otherwise the note's words that the model did not put in the city become the business name.
    4. If none of those words is usable, the whole note becomes the business name. A usable word holds a letter and is not AND or THE.
    5. If the note itself has no usable word, nothing changes, and the app asks.
- **`extract_fields()`** was the call and then the fallback. Since Dec 12, 2026 it is the call alone, and nothing calls the fallback (Andres's answer, question Q99). It is what the web app, the terminal report and the command that writes the seed all call, so the three cannot differ.
- **Tests.** `tests/test_extract.py` gains tests of the request, of every fault `read_reply()` refuses, and of each rule of the fallback with what `search_kind()` then does. `tests/test_report_cli.py`'s guard, that no error is built from the note, now follows the note through every binding and into every function of the module that is handed it or its words.
- **Comments.** Eight comments in `src/datum` said the note is never stored or shown back, and each was changed to name the fallback as an exception. Since Dec 12, 2026 the ones in `models.py`, `report.py`, `web/app.py` and `wording.py` read as on `main` again, because the note's words reach no page.

### Pull request 2: prompt v5 and the seed

Prompt v5 is candidate C. Lines that are new, moved or reworded since leg G2's prompt v4 are marked with `+`, and every example in it is invented but one: the street example `8586 palm pwwy` is the note of checked case 13. It was already in prompt v3, which is on `main`, and in prompt v4.

```
  You extract search fields from a contractor's note about a commercial client in Florida.
  Return ONLY what the note says or clearly implies. Never invent a legal company name.
+ Work in this order, because each field is what the fields before it left over.
+ 1. street: the house number and the street exactly as typed (for example "8586 palm pwwy"), without correcting the spelling, else empty.
+ 2. city: ONLY if the note contains a city name or a common nickname for one (jax -> Jacksonville).
+    Take a place for a city only when you recognise it as a Florida city, town or community
+    that a mailing address would name, such as Ocala, Plantation, Gotha, Miami Beach or Key West,
+    and only when it was typed after the name ("zentriq plumbing ocala" -> city Ocala).
+    Never take a city from a word that begins the business name or sits inside it
+    ("ocala breeze roofing" -> city is empty). Otherwise empty.
+ 3. business_name: the name of the business, which is every other word that could be part of
+    the name, with common abbreviations expanded
     (AC -> Air Conditioning, HVAC stays HVAC, mgmt -> Management, grp -> Group, bros -> Brothers).
+    A city you put in city is never repeated in business_name ("zentriq plumbing ocala" ->
+    Zentriq Plumbing). A place you did not put in city, such as a neighborhood, a shopping
+    center or a county, stays in the business name where it was typed ("zentriq plumbing lake
+    nona" -> Zentriq Plumbing Lake Nona): never drop a typed place.
     Keep ordinary words: business names are often plain phrases (e.g. "best little bakery" ->
     Best Little Bakery). When unsure whether a word belongs to the name, keep it. Keep numbers
     and single letters too ("harbor 9" -> Harbor 9).
     Fix obvious misspellings of ordinary words, but never change a word that may be the business's
     own invented spelling, and never split one typed word into two or join two into one.
+    Leave out street names and filler words like "the guy" or "off".
     Never return a person's name as the business unless the note gives nothing else: for
     "dana reyes, she does drywall" return Drywall, and is_specific is false. A business that is
     named after a person ("reyes drywall") is a business name, and stays whole.
     For a note that is only an address, leave business_name empty.
  4. is_specific: true if the note names a specific business; false if it only describes one
     (e.g. "the pool guy") and more details are needed to identify it. A short, plain or odd name
     is still a name: when the words could be a business name, answer true.
```

- **What changed for question Q55.** Prompt v4 said that a place which is not a city stays in the name, and Haiku then kept real cities there too. Prompt v5 has the model decide the city first, with a test for what a city is, and only then write the name from what is left.
- **The seed.** `pipeline/seeds/extracted_inputs.csv` holds the 14 checked notes as prompt v5 read them on Haiku 5.5, with the fallback applied, which changed none of them. These are the very rows the gate was run on. They were written by the leg's scratch driver, which calls the module's own `ask_model()` and `with_note_fallback()`, and not by the command `python src/datum/extract.py`, because that command refuses a case that already has a row.
- **Tests.** `tests/test_extract.py` pins every sentence of the prompt that a rule or a checked case depends on, and the fingerprint of the whole text, so no edit of the prompt passes unseen. `tests/test_evals_run.py` holds all 14 seed rows, and a second test checks that each row carries the note of its own case, that no case has a second row, and which model read it.

### Pull request 3: question Q36

- A federal tax lien that is closed and has a certificate of release on file is still one of a report's flags, so its card is shown with "Status: closed".
- `Report.summary` no longer counts it, and `wording.summary_line()` takes the count of such liens as a third number.
- The test for one is `Flag.is_released_lien`: a closed federal lien whose status note begins "Certificate of release filed", the words the flags mart writes when a dated release was filed after the lien. A test reads the mart's macro, so the two cannot drift apart. A closed lien with no such note stays counted, which is the working rule of Q36's second point.
- When closed liens are all a report shows, the summary is Andres's sentence: "No open flags found in the sources checked. 1 closed lien is shown below.", or "2 closed liens are shown below."
- The line "No flags found in the sources checked." still appears only on a report with no flag at all, so rule W2 holds, and the tests check rule W4's banned words on the new sentences.

### Pull request 4: question Q41

- `city_matches()` in `src/datum/search.py` now agrees in either of two readings. The first is the old one: the record's city, in capitals, begins with what was typed. The second compares `city_key()` of both: capitals, every character that is neither a letter nor a digit read as a space, and ST and SAINT written as one word.
- Because the old reading still counts, nothing that agreed before stops agreeing. A letter with an accent stays a letter.
- The search by address filters by city with the same function. Rule S14's look for a city's words in a company's name reads ST and SAINT as one word too.

### Pull request 5: question Q43

- The app's gate has a small set of addresses that answer without the access code. It held `/healthz`. When the app is set to answer other machines, with `APP_ALLOW_OTHER_MACHINES=yes`, it now holds `/robots.txt` as well, for a plain GET only.
- The file still says `User-agent: *` and `Disallow: /`. On the Mac alone it stays behind the code.
- The tunnel guide and the comments now say what the setting opens, and that "hosted" is used loosely for it.

### Files

| File | Pull request | What changed |
|---|---|---|
| `src/datum/extract.py` | 1 and 2 | The call, the check of the reply, the fallback, and prompt v5 |
| `src/datum/report.py`, `src/datum/models.py`, `src/datum/web/app.py`, `src/datum/wording.py` | 1 | Comments only: where the note's words can now travel |
| `tests/test_extract.py`, `tests/test_report_cli.py` | 1 and 2 | Tests of the call, the reply, the fallback, the guard and the prompt |
| `pipeline/seeds/extracted_inputs.csv`, `tests/test_evals_run.py` | 2 | The 14 rows, and the tests that pin them |
| `src/datum/wording.py`, `src/datum/models.py` and five test files | 3 | The summary's count and Andres's sentence |
| `src/datum/search.py`, a comment in `src/datum/wording.py`, `tests/test_search.py`, `tests/test_web.py` | 4 | The city comparison |
| `src/datum/web/app.py`, `src/datum/web/serve.py`, `docs/hosting_cloudflare_tunnel.md`, `tests/test_web.py` | 5 | The open robots file |
| `docs/open_questions.md` | 1 to 5 | One row each: Q99 to Q103 |
| `docs/legs/g3-extraction.md`, `docs/review_log.csv` | 6 | This report and six rows |

The scratch driver, the gate scripts and every file of notes and extractions stayed out of git. The notes and extractions are in `evals/synth_g3_*.csv` and two folders `evals/synth_g3_*/` in the leg's worktree, which the ignore patterns of leg G1 cover.

---

## 2. Checks

These are the leg's checks as they ran on Dec 11 and 12, before Andres's answers. Where a check applied the fallback, its numbers are the earlier ones, and "The checks of Dec 12" near the top holds the scores without it.

`$MAIN` stands for the main checkout, `~/Work Streams/datum`, where the virtual environment and the raw files live. The commands ran from the leg's worktree, a second working copy of the repo. `$SCRATCH` is a folder outside the repo, which held the scratch driver, the gate scripts and their outputs.

### Check 1: Postgres and the key

```
$ /opt/homebrew/opt/postgresql@17/bin/pg_isready
/tmp:5432 - accepting connections
```

Postgres answered, so it was not restarted. Every live call ran with `env -u ANTHROPIC_API_KEY` in front, as the brief says, and none was refused. No secrets file was read.

### Check 2: the fresh draw

The scratch driver calls `draw()` of `evals/synth_build.py` with the seed 20261211 and no panel. The first try drew 4 companies of the first draw again and wrote nothing:

```
seed 20261211 rows 1000 groups {'main': 1000}
styles {'a': 200, 'b': 200, 'c': 200, 'd': 200, 'e': 200}
drawn again from the first draw: 4
with a flag: 100 share a name: 5
overlap with the first draw: nothing written
```

The second try gave a company of the first draw no group, so it could not be drawn:

```
seed 20261211 rows 1000 groups {'main': 1000}
styles {'a': 200, 'b': 200, 'c': 200, 'd': 200, 'e': 200}
drawn again from the first draw: 0
with a flag: 100 share a name: 5
wrote the key and 10 writers' files
```

Git ignores every file of it:

```
$ git check-ignore -v evals/synth_g3_companies.csv evals/synth_g3_writers/writer_01.csv evals/synth_g3_notes
.gitignore:49:evals/synth_*.csv	evals/synth_g3_companies.csv
.gitignore:51:evals/synth_*/	evals/synth_g3_writers/writer_01.csv
.gitignore:51:evals/synth_*/	evals/synth_g3_notes
```

### Check 3: the notes

Ten subagents on Sonnet each read one writers' file of 100 rows and wrote one file of 100 notes, with the brief leg G1's writers had, word for word. The first `assemble` refused three notes, and it names only their ids:

```
$ python -m evals.synth_build assemble --notes evals/synth_g3_notes --cases evals/synth_g3_cases.csv --panel evals/synth_g3_nopanel.csv --companies evals/synth_g3_companies.csv
NOT ASSEMBLED: 3 cases have no note, or one that is not 2 to 7 words, or the legal name copied: 21, 51, 883
```

Two were a one-word name with its legal ending kept, which is the legal name copied, and one was a single word. The two writers rewrote those three notes, and the second `assemble` took all 1,000:

```
wrote 1000 cases to evals/synth_g3_cases.csv and 0 to evals/synth_g3_nopanel.csv
1000 [('a', 200), ('b', 200), ('c', 200), ('d', 200), ('e', 200)]
words [(2, 274), (3, 309), (4, 227), (5, 138), (6, 47), (7, 5)]
```

### Check 4: the baseline, today's app on the fresh set

Prompt v3 through the call `main` has today, with the tool forced, on Haiku 5.5. `python -m evals.synth_run` then scored the file. The panel's part of this output is leg G1's file of extractions, which is prompt v3 through the same call.

```
| group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| a sloppy legal name | 200 | 141 (70.5%) | 160 (80.0%) | 40 (20.0%) | 13 (6.5%) | 18 | 1 | 17 | 1400 |
| b brand plus city | 200 | 130 (65.0%) | 153 (76.5%) | 48 (24.0%) | 12 (6.0%) | 177 | 9 | 15 | 1076 |
| c address only | 200 | 86 (43.0%) | 126 (63.0%) | 64 (32.0%) | 0 (0.0%) | 126 | 1 | 0 | 306 |
| d trade name | 200 | 89 (44.5%) | 136 (68.0%) | 91 (45.5%) | 13 (6.5%) | 22 | 2 | 13 | 907 |
| e typos | 200 | 124 (62.0%) | 134 (67.0%) | 35 (17.5%) | 17 (8.5%) | 12 | 2 | 20 | 1295 |
| ALL | 1000 | 570 (57.0%) | 709 (70.9%) | 278 (27.8%) | 55 (5.5%) | 355 | 15 | 65 | 844 |

Where the 430 cases whose company is not first on the page went wrong:
- 98: the expected company is on the page, below the first
- 65: the name search found candidates, and the expected company was not among them
- 65: the note named a business, and the extraction step returned no business name to search
- 51: the expected company is on the address list, below the first (the list is in document-number order)
- 50: the address search found no active company
- 47: the expected company was a candidate, ranked below the fifth
- 41: the name search found no candidate at all
- 11: the address search listed other companies and not the expected one
- 2: the note was an address, and the extraction step read a business name into it

The panel: 500 notes for 100 companies
| a sloppy legal name | 100 | 74 (74.0%) | 80 (80.0%) | 17 (17.0%) | 6 (6.0%) | 8 | 1 | 6 | 1120 |
| b brand plus city | 100 | 64 (64.0%) | 71 (71.0%) | 20 (20.0%) | 6 (6.0%) | 86 | 6 | 6 | 569 |
| c address only | 100 | 44 (44.0%) | 59 (59.0%) | 27 (27.0%) | 0 (0.0%) | 66 | 0 | 0 | 219 |
| d trade name | 100 | 48 (48.0%) | 70 (70.0%) | 41 (41.0%) | 7 (7.0%) | 11 | 0 | 8 | 543 |
| e typos | 100 | 56 (56.0%) | 63 (63.0%) | 17 (17.0%) | 8 (8.0%) | 15 | 1 | 8 | 297 |
| ALL | 500 | 286 (57.2%) | 343 (68.6%) | 122 (24.4%) | 27 (5.4%) | 186 | 8 | 28 | 474 |

Panel, by top-1: 91 of 100 companies were found by at least one of their 5 notes and 9 by none. A company was found by 2.86 of its 5 styles on average.
Panel, by recall at 5: 98 of 100 companies were found by at least one of their 5 notes and 2 by none. A company was found by 3.43 of its 5 styles on average.
```

The baseline on the fresh set is close to leg G1's on the first 1,000 (589 first, 729 in the first five, 249 wrong), a little lower on first place and on the first five, and higher on wrong matches, 278 against 249. The `p95 ms` column is the search's own time, and it is higher here than in leg G1 because other scoring runs used the same Postgres.

### Check 5: the call's shape, on the panel

Prompt v3 on Haiku 5.5, three ways. The lines are `evals/synth_run.py`'s line for all 500 notes, and the labels in front are mine.

```
today's call (leg G1's file)        | ALL | 500 | 286 (57.2%) | 343 (68.6%) | 122 (24.4%) | 27 (5.4%) | 186 | 8 | 28 | 484 |
new call, effort low                | ALL | 500 | 268 (53.6%) | 326 (65.2%) | 124 (24.8%) | 43 (8.6%) | 186 | 13 | 44 | 347 |
new call, effort medium             | ALL | 500 | 292 (58.4%) | 351 (70.2%) | 122 (24.4%) | 31 (6.2%) | 186 | 10 | 30 | 628 |
new call, medium, with the fallback | ALL | 500 | 304 (60.8%) | 364 (72.8%) | 126 (25.2%) | 13 (2.6%) | 186 | 10 | 12 | 478 |
```

At `low` the model returned an empty name for 128 notes, 100 of them address notes, where today's call returned 22 empty names and a placeholder for the rest. So the effort is `medium`.

### Check 6: the three candidates, on the panel

Each candidate read the 500 panel notes once through the new call on Haiku 5.5, and none failed a call:

```
synth_g3_panel_v5a_haiku.csv: 500 extracted, 0 failed attempts, left to do 0.
synth_g3_panel_v5b_haiku.csv: 500 extracted, 0 failed attempts, left to do 0.
synth_g3_panel_v5c_haiku.csv: 500 extracted, 0 failed attempts, left to do 0.

A                   | ALL | 500 | 282 (56.4%) | 341 (68.2%) | 122 (24.4%) | 10 (2.0%) | 186 | 39 | 11 | 453 |
A with the fallback | ALL | 500 | 285 (57.0%) | 344 (68.8%) | 123 (24.6%) | 5 (1.0%) | 186 | 39 | 6 | 404 |
B                   | ALL | 500 | 301 (60.2%) | 359 (71.8%) | 116 (23.2%) | 10 (2.0%) | 186 | 20 | 10 | 503 |
B with the fallback | ALL | 500 | 302 (60.4%) | 360 (72.0%) | 116 (23.2%) | 8 (1.6%) | 186 | 20 | 8 | 438 |
C                   | ALL | 500 | 304 (60.8%) | 361 (72.2%) | 115 (23.0%) | 7 (1.4%) | 186 | 14 | 8 | 375 |
C with the fallback | ALL | 500 | 305 (61.0%) | 362 (72.4%) | 116 (23.2%) | 5 (1.0%) | 186 | 14 | 6 | 501 |
```

`python -m evals.extract_eval` on the same files counted the notes where the company's own city came back inside the business name: 7 for prompt v3 in the new call, 30 for A, 15 for B and 9 for C.

Before the panel runs, each candidate read eight invented notes, such as `zentriq plumbing ocala` and `harbor 9 svcs coconut grove`, to see that it returned fields at all. After that, one example in B and C was changed from a city's nickname to a city's name. No candidate was changed after it read a panel note.

### Check 7: the gate, part 1: the 14 checked cases

The 14 checked notes were extracted once with prompt v5 on each model, the fallback was applied (it changed none), and a scratch script ran the same search on the same Postgres for the seed on `main` and for the new file. Haiku 5.5:

```
case | before: searched, rank of candidates, page | after: searched, rank of candidates, page | moved
   1 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   2 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   3 | name       2 of 10   page 2  top1 False | name       2 of 10   page 2  top1 False | stayed
   4 | name       1 of 14   page 1  top1 True  | name       1 of 14   page 1  top1 True  | stayed
   5 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
   6 | name       1 of 27   page 1  top1 True  | name       1 of 27   page 1  top1 True  | stayed
   7 | ask        - of 0    page -  top1 False | name       1 of 7    page 1  top1 True  | up
   8 | name       2 of 6    page 2  top1 False | name       2 of 6    page 2  top1 False | stayed
   9 | name       1 of 29   page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
  10 | ask        - of 0    page -  top1 True  | ask        - of 0    page -  top1 True  | stayed
  11 | name       1 of 385  page 1  top1 True  | name       1 of 385  page 1  top1 True  | stayed
  12 | name       1 of 385  page 1  top1 True  | name       1 of 385  page 1  top1 True  | stayed
  13 | address    1 of 1    page 1  top1 True  | address    1 of 1    page 1  top1 True  | stayed
  14 | name       1 of 1    page 1  top1 True  | name       1 of 1    page 1  top1 True  | stayed
before: ('ALL', 14, 11, 13, 2) after: ('ALL', 14, 12, 14, 2)
checked cases made worse (rule S17): []
```

Sonnet 5.5 printed the same 14 lines and the same last two. With the new seed in place, the repo's own command agrees:

```
$ python -m evals.run --backend postgres
group                    cases  top-1  recall@5  wrong_match
contractor_search            4      4         4            0
legal_name_variant           8      6         8            2
real_world_reference         2      2         2            0
ALL                         14     12        14            2
```

Five readings changed. Case 5 lost a city the note never held. Case 7, `realy good beer`, is now called a specific business and is first of 7. Case 9 keeps "Durbin Park" in the name. Case 10 comes back with no street, and it is still asked about. Case 13 comes back with an empty name where prompt v3 wrote a placeholder.

### Check 8: the gate, parts 2 and 3: the fresh notes

`python -m evals.synth_run` scored each file, and a scratch script read the saved results and applied the two parts. It compares whole numbers, so no rounding decides the gate. The last line of each block is the time of a whole search: the call's own time, from the driver, plus the search's time, from the score.

```
== the gate, run 1
haiku: before: notes 1000, first 570, in the first five 709, wrong first 278, asked 55, searched 945, wrong-first share of searched 0.2942 (29.4%)
haiku: after: notes 1000, first 620, in the first five 756, wrong first 254, asked 11, searched 989, wrong-first share of searched 0.2568 (25.7%)
haiku: part 2, the wrong-first share of searched notes does not rise: PASSED
haiku: part 3, more notes with the right company in the first five: PASSED (709 -> 756)
haiku: the call alone: p50 1.06 s, p95 2.03 s. A whole search (call + search): p50 1.21 s, p95 2.46 s, max 7.80 s
sonnet: after: notes 1000, first 622, in the first five 767, wrong first 254, asked 11, searched 989, wrong-first share of searched 0.2568 (25.7%)
sonnet: part 2, the wrong-first share of searched notes does not rise: PASSED
sonnet: part 3, more notes with the right company in the first five: PASSED (709 -> 767)
sonnet: the call alone: p50 0.96 s, p95 1.64 s. A whole search (call + search): p50 1.11 s, p95 2.40 s, max 14.34 s
pr1 alone: after: notes 1000, first 607, in the first five 750, wrong first 271, asked 34, searched 966, wrong-first share of searched 0.2805 (28.1%)
pr1 alone: part 2, the wrong-first share of searched notes does not rise: PASSED
pr1 alone: part 3, more notes with the right company in the first five: PASSED (709 -> 750)
pr1 alone: the call alone: p50 1.02 s, p95 1.97 s. A whole search (call + search): p50 1.16 s, p95 2.37 s, max 9.36 s
```

"pr1 alone" is prompt v3 in the new call with the fallback, which is what `main` holds if pull request 1 merges and pull request 2 does not. The "before" line is the same in every block, so it is shown once. For today's app the call's 95th percentile is 1.15 seconds and a whole search's is 1.47.

The full score of what ships, prompt v5 with the fallback on Haiku 5.5:

```
| group | cases | top-1 | recall at 5 | wrong_match | asked | city typed | city dropped | name dropped | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| a sloppy legal name | 200 | 161 (80.5%) | 177 (88.5%) | 28 (14.0%) | 4 (2.0%) | 18 | 3 | 8 | 2625 |
| b brand plus city | 200 | 146 (73.0%) | 168 (84.0%) | 47 (23.5%) | 0 (0.0%) | 177 | 11 | 1 | 802 |
| c address only | 200 | 89 (44.5%) | 129 (64.5%) | 61 (30.5%) | 0 (0.0%) | 126 | 3 | 0 | 250 |
| d trade name | 200 | 101 (50.5%) | 152 (76.0%) | 91 (45.5%) | 3 (1.5%) | 22 | 6 | 3 | 885 |
| e typos | 200 | 123 (61.5%) | 130 (65.0%) | 27 (13.5%) | 4 (2.0%) | 12 | 3 | 7 | 491 |
| ALL | 1000 | 620 (62.0%) | 756 (75.6%) | 254 (25.4%) | 11 (1.1%) | 355 | 26 | 19 | 793 |
| checked cases (pipeline/seeds/test_set.csv, 14) | 14 | 12 (85.7%) | 14 (100.0%) | 2 (14.3%) | 1 (7.1%) | - | - | - | - |

Where the 380 cases whose company is not first on the page went wrong:
- 95: the expected company is on the page, below the first
- 61: the name search found no candidate at all
- 51: the expected company is on the address list, below the first (the list is in document-number order)
- 50: the name search found candidates, and the expected company was not among them
- 50: the address search found no active company
- 44: the expected company was a candidate, ranked below the fifth
- 19: the note named a business, and the extraction step returned no business name to search
- 10: the address search listed other companies and not the expected one

The panel: 500 notes for 100 companies
| a sloppy legal name | 100 | 80 (80.0%) | 89 (89.0%) | 17 (17.0%) | 1 (1.0%) | 8 | 1 | 1 | 787 |
| b brand plus city | 100 | 76 (76.0%) | 82 (82.0%) | 17 (17.0%) | 0 (0.0%) | 86 | 7 | 0 | 414 |
| c address only | 100 | 43 (43.0%) | 58 (58.0%) | 27 (27.0%) | 0 (0.0%) | 66 | 1 | 0 | 249 |
| d trade name | 100 | 53 (53.0%) | 73 (73.0%) | 37 (37.0%) | 4 (4.0%) | 11 | 3 | 5 | 593 |
| e typos | 100 | 53 (53.0%) | 60 (60.0%) | 18 (18.0%) | 0 (0.0%) | 15 | 2 | 0 | 281 |
| ALL | 500 | 305 (61.0%) | 362 (72.4%) | 116 (23.2%) | 5 (1.0%) | 186 | 14 | 6 | 501 |

Panel, by top-1: 93 of 100 companies were found by at least one of their 5 notes and 7 by none. A company was found by 3.05 of its 5 styles on average.
Panel, by recall at 5: 99 of 100 companies were found by at least one of their 5 notes and 1 by none. A company was found by 3.62 of its 5 styles on average.
```

The same command for Sonnet 5.5 printed these lines for all notes:

```
fresh notes | ALL | 1000 | 622 (62.2%) | 767 (76.7%) | 254 (25.4%) | 11 (1.1%) | 355 | 19 | 21 | 1002 |
the panel   | ALL | 500 | 317 (63.4%) | 374 (74.8%) | 110 (22.0%) | 5 (1.0%) | 186 | 7 | 6 |
Panel, by top-1: 95 of 100 companies were found by at least one of their 5 notes and 5 by none.
Panel, by recall at 5: 99 of 100 companies were found by at least one of their 5 notes and 1 by none.
```

The panel's line for Sonnet is the sum of its five style lines, which the command printed.

### Check 9: the second extraction

```
today, run 2    | ALL | 1000 | 569 (56.9%) | 709 (70.9%) | 279 (27.9%) | 59 (5.9%) | 355 | 16 | 68 | 910 |
haiku, run 2    | ALL | 1000 | 615 (61.5%) | 753 (75.3%) | 260 (26.0%) | 9 (0.9%) | 355 | 31 | 17 | 489 |
sonnet, run 2   | ALL | 1000 | 628 (62.8%) | 770 (77.0%) | 250 (25.0%) | 9 (0.9%) | 355 | 20 | 19 | 900 |
== the gate, run 2
haiku run 2: before: notes 1000, first 569, in the first five 709, wrong first 279, asked 59, searched 941, wrong-first share of searched 0.2965 (29.6%)
haiku run 2: after: notes 1000, first 615, in the first five 753, wrong first 260, asked 9, searched 991, wrong-first share of searched 0.2624 (26.2%)
haiku run 2: part 2, the wrong-first share of searched notes does not rise: PASSED
haiku run 2: part 3, more notes with the right company in the first five: PASSED (709 -> 753)
sonnet run 2: after: notes 1000, first 628, in the first five 770, wrong first 250, asked 9, searched 991, wrong-first share of searched 0.2523 (25.2%)
sonnet run 2: part 2, the wrong-first share of searched notes does not rise: PASSED
sonnet run 2: part 3, more notes with the right company in the first five: PASSED (709 -> 770)
```

### Check 10: the live calls and what they cost

The driver's ledger holds one line for every attempt, with the tokens the API reported for it.

```
{('claude-haiku', 'ok'): 7544, ('claude-sonnet', 'ok'): 2520}
{'claude-haiku': 1.1575, 'claude-sonnet': 6.8516} total 8.0092
```

| What the calls were for | Haiku | Sonnet |
|---|---|---|
| Invented notes, to see that a call or a prompt returns fields at all | 30 | 6 |
| Today's prompt v3 through today's call, on the fresh notes, twice | 2,000 | |
| Prompt v3 through the new call: the panel at two efforts, and the fresh notes | 2,000 | |
| Three candidates on the panel's 500 notes | 1,500 | |
| Prompt v5 on the fresh notes, twice | 2,000 | 2,000 |
| Prompt v5 on the panel | (candidate C's run) | 500 |
| Prompt v5 on the 14 checked cases | 14 | 14 |
| **All** | **7,544** of 8,000 | **2,520** of 3,200 |

The total is $8.01 of the $15 the brief allows. No call failed, timed out or was retried, and every reply passed `read_reply()`.

```
cases_v3_old_haiku: calls 1000, tokens in/out 957/109, $ per call 0.000150, call p50 0.80 p95 1.15 max 1.78, stop {'tool_use': 1000}
cases_v3_new_haiku: calls 1000, tokens in/out 671/90, $ per call 0.000112, call p50 1.02 p95 1.97 max 5.52, stop {'end_turn': 1000}
cases_v5_haiku: calls 1000, tokens in/out 1153/143, $ per call 0.000187, call p50 1.06 p95 2.03 max 3.33, stop {'end_turn': 1000}
cases_v5_sonnet: calls 1000, tokens in/out 1153/41, $ per call 0.002716, call p50 0.96 p95 1.64 max 3.92, stop {'end_turn': 1000}
```

### Check 11: the three answers

**Q36.** A scratch script built the report of every company in the local Postgres that has a closed federal lien shown, with the branch's code, and printed counts only.

```
$ psql -d datum_dev -Atc "select status, (status_note like 'Certificate of release filed %'), (status_note is null), count(*) from company_flags where flag_type='federal_tax_lien' and is_shown group by 1,2,3 order by 1,2,3"
closed|t|f|84
open|f|f|2
open||t|9840

79 companies with a closed federal lien shown; 0 reports failed a check
  42  No open flags found in the sources checked. 1 closed lien is shown below.
  20  1 flag found in 3 sources checked.
   5  2 flags found in 3 sources checked.
   3  4 flags found in 3 sources checked.
   2  3 flags found in 3 sources checked.
   2  No open flags found in the sources checked. 2 closed liens are shown below.
   2  6 flags found in 3 sources checked.
   1  7 flags found in 3 sources checked.
   1  5 flags found in 3 sources checked.
   1  8 flags found in 3 sources checked.
```

The checks on each report: every flag has its card, each released lien's card says closed, the page does not hold the no-flags line, and the summary holds none of rule W4's banned words.

**Q41.** The checked cases, with and without the change, and the cities the change reaches. The fix-only check of pull request 4 read the saved output of all four runs. The first run was on the change's first branch, which stood on `main` and so on `main`'s seed. The other two are on the stack after its last rebase, on prompt v5's seed: one on the branch below the change and one on the change's branch. `diff` of their whole output, 27 lines each, printed nothing.

```
$ python -m evals.run --backend postgres      (main's seed, with and without the change: the same 27 lines)
ALL                         14     11        13            2
$ python -m evals.run --backend postgres      (on leg/g3-extraction-3-q36-open-flags, without the change)
ALL                         14     12        14            2
$ python -m evals.run --backend postgres      (on leg/g3-extraction-4-q41-city, with the change)
ALL                         14     12        14            2

$ psql -d datum_dev -Atc "select count(*) filter (where principal_city ~ '(^| )(ST|SAINT)( |\.|$)'), count(*) filter (where principal_city ~ '(^| )ST\.'), count(*) filter (where principal_city ~ '(^| )SAINT( |$)'), count(*) filter (where principal_city ~ '[^A-Z0-9 ]'), count(*) filter (where principal_city ~ '  '), count(*) from company_search"
470457|239446|103288|1643599|12723|12988435
```

The last number of the query is the companies in the search table, and the one before it is the companies whose city the state writes with two spaces.

**Q43.** The reviewer and the security pass each started the real server, uvicorn, with the app set to answer other machines, and sent it requests with no access code. Only a plain GET of `/robots.txt`, with or without a query string or a percent-encoded dot, and `/healthz`, answered. Every other method, a trailing slash, a doubled slash, another letter case, an encoded line break and the static files answered 401, with the `X-Robots-Tag` header.

### Check 12: the offline tests and the lint

Run at the top of each branch of the stack, with the main checkout's virtual environment:

```
leg/g3-extraction-1-fallback         798 passed    ruff check src tests: All checks passed!
leg/g3-extraction-2-prompt           800 passed    All checks passed!
leg/g3-extraction-3-q36-open-flags   808 passed    All checks passed!
leg/g3-extraction-4-q41-city         858 passed    All checks passed!
leg/g3-extraction-5-q43-robots       894 passed    All checks passed!
```

The suite had 758 tests on `main`. The size of each pull request, by the command of the size budget against the branch below it:

```
1-fallback:          8 files changed, 414 insertions(+), 99 deletions(-)     of which under src/: 153 and 83
2-prompt:            5 files changed, 161 insertions(+), 43 deletions(-)     of which under src/: 50 and 17
3-q36-open-flags:    8 files changed, 186 insertions(+), 15 deletions(-)     of which under src/: 45 and 6
4-q41-city:          5 files changed, 163 insertions(+), 17 deletions(-)     of which under src/: 46 and 10
5-q43-robots:        5 files changed, 49 insertions(+), 7 deletions(-)       of which under src/: 17 and 4
```

No test text added by any branch equals a note or a company's name in a git-ignored file: a scratch script compared every quoted text the branches add with 6,542 texts held in those files and found no match. A second scratch script took every quoted text the stack adds under `tests/` that has three letters in a row, 331 texts, wrote each in capitals and looked for a company in the local register with exactly that name:

```
quoted texts with three letters or more in a row, in capitals: 331
companies in company_search whose entity_name equals one of them: 0
```

That is a check of equal names only. A test note such as `zq florida` would not equal a company registered as ZQ FLORIDA LLC, and no check was made for that.

---

## 3. Decisions I made and why

1. **The stack stands on `main` and not on pull request 50.** Pull request 50 holds the gate (decision d31) and Andres's sentence for Q36, and its fix-only check stopped it. A stack built on its branch would carry its commits into `main` with the first merge. The cost is that this leg's files name things that only that branch holds: decisions d30 to d32 and questions Q91 to Q93, Q97 and Q98.
2. **The three answers are part of the leg's stack.** The brief is one prompt, and `docs/review_process.md` says that a leg which needs more than one pull request builds them as a stack, with the rows for `docs/review_log.csv` in the closing pull request. Three pull requests outside the stack would each have added a row at the end of that file, and each would have conflicted with the others.
3. **New question rows, and no edit of a row that pull request 50 edits.** Each pull request carries the row for the decisions it raises, as the rules ask: Q99 to Q103. They are placed between rows that pull request 50 does not touch, so the two merge cleanly in either order. The rows of Q36, Q41, Q43, Q94 and Q96 are left alone for that reason, and each new row says which older row it continues.
4. **The fresh draw leaves out the first draw's companies.** `draw()` with a new seed drew 4 companies of the first 1,100 again, because few companies have a flag and a trade name. A company of the first draw is given no group in the scratch driver, so it cannot be drawn, and it is still counted when the draw works out how many companies share a name.
5. **The call's shape was settled before the prompt, on the panel.** Structured output with the effort at `low` scored below today's call on Haiku, and at `medium` above it, so `medium` is the setting. That used 1,000 Haiku calls that the brief did not list.
6. **Three candidates on one axis: how the model is told to decide what a city is.** A is prompt v4 with the Q55 line rewritten as a rule. B adds a test for what counts as a city. C puts B's content in the order the fields are worked out. Each read the panel once, and none was changed after it read a panel note. One example, a city's nickname, was changed in B and C after they read eight invented notes and before the panel.
7. **The pick: the most panel notes with the right company in the first five, among the candidates whose wrong-first share did not rise.** That is the new gate's own order of importance. C had 362 in the first five and 23.4% wrong first, B had 360 and 23.6%, and A had 344 and 24.8%.
8. **Any street in the reply leaves the reply alone.** The brief's sentence is "no business name and no street that begins with a house number". Read word for word, a note the model reads as a street with no house number would be searched by name, and rule S7 and acceptance test A2 say such a note is asked about. The review of pull request 1 found this. The narrower rule costs nothing measured: of the 1,000 fresh notes it stops the fallback for 2 on Haiku, and neither of the two had found its company.
9. **Haiku stays, because the rule is "beats Haiku on both".** In the first extraction of the fresh set, the two models tie on the wrong-first share, so Sonnet does not beat Haiku on it. In the second extraction Sonnet is ahead on both measures, and on the panel as well. One run of two is not what "beats" asks for, and the rule's other branch is "otherwise keep Haiku". The evidence is decision 1 of pull request 2 and question Q100.
10. **The seed is the gate's own file.** The 14 rows in the seed are the extraction the gate was run on, so what is committed is what passed. Running the repo's command again would have made a second extraction that no gate had seen.
11. **The second extraction of the fresh set.** It cost about $3.10 and was inside the limits. Without it nobody could say whether a difference of a few notes between two setups is a difference or an accident.
12. **Q36: a federal lien that is closed and has a release on file leaves the count, and nothing else does.** That is the working rule of Q36's second point, on pull request 50's branch, as far as the app can see: the reason a lien was closed does not reach it, and the mart's note names a release. My first version left out every closed federal lien, and the review held it to the written rule. A closed record of another kind keeps counting, because Andres's sentence says "lien".
13. **Q41 keeps the old reading beside the new one.** The first version replaced it, and the review found that `st` then stopped matching STUART while the page still said the spelling did not begin with what was typed. With both readings nothing that agreed before stops agreeing.
14. **Q41 and Q36 are High tier.** `REVIEW.md` puts at High anything that decides the wording on a report. The summary's sentence does, and the city comparison decides the match level and the sentence beside the city on a saved report. The reviewer of Q41 raised the tier, and I took the stricter reading.
15. **Q43: "hosted" is `APP_ALLOW_OTHER_MACHINES=yes`.** It is the only switch the app has, and both a tunnel and a container need it.
16. **The prompt was not changed after it was measured.** The review of pull request 2 found two pairs of lines in prompt v5 that pull opposite ways. A prompt that is edited after its gate is a prompt no gate has seen, so the lines stay, and the finding is on the "Not verified" list.

---

## 4. What I couldn't verify

### Not verified

**The whole leg**

- 🔴 **Every score here is on notes a model wrote.** Real notes will score lower, and nobody knows how much of prompt v5's gain carries over to them.
- 🔴 **Nobody checked a single synthetic case.** The 14 checked cases are the only ones Andres confirmed, and they decide only the first part of the gate.
- 🔴 **The fresh set has no note that describes a business and names none, and no note that is a street with no house number.** Its five styles are a sloppy legal name, a brand and a city, an address with a house number, a trade name and typing slips. So the gate cannot see the harm the fallback could do to a description. Checked case 10, `the pool guy off race track rd`, is the only such note, and it stays a question only while the model returns a describing word for it.
- 🟡 **The extraction is not repeatable.** Each setup read the fresh set twice, and the two runs differ by a few notes. The 14 checked cases were read once with each model. A second extraction could read a case another way.
- 🟡 **The notes of the fresh set were written by ten subagents on "sonnet", the name the tool takes.** I did not confirm from a log that this was Sonnet 5.5. Three notes broke a rule of `assemble` (two copied the legal name, one had one word), and their writers rewrote those three.
- 🟡 **The cost is tokens times the list price, not a bill.** The token counts are the API's own, and the prices are those leg G2 read on Anthropic's pricing page on Dec 11, 2026: $0.10 and $0.50 for a million tokens read and written on Haiku 5.5, and $2 and $10 on Sonnet 5.5.
- 🟡 **The times are from one Mac with several runs at once.** Between 3 and 5 calls ran at a time for each file, and up to four files ran together, so the two models were not timed under the same load. The search's own time was measured while other scoring runs used the same Postgres, and it is higher than leg G1 measured.
- 🟡 **Nobody reviewed the scratch code.** The draw's driver, the extraction driver, the script that applies the fallback to a saved file, the two gate scripts, the script that wrote the seed, the script of check 11 that built the 79 reports for Q36, and the two scripts of check 12 that compare the stack's texts with the git-ignored files and with the register are outside the repo. The numbers of check 11 for Q36 (79 companies, 44 and 35) and both results of check 12's comparisons rest on those scripts alone. The fallback script calls the repo's own `with_note_fallback()`, and the scores come from `evals/synth_run.py` and `evals/run.py`, which were reviewed in legs G1 and C2.
- 🟡 **The invented names in the tests were compared with the register by equal names only** (check 12). A name that differs from a real company's by its ending, such as LLC, was not looked for.
- 🟡 **Nothing ran on Snowflake.** The Snowflake copy of the seed is stale until `dbt seed` is run.
- 🟡 **`README.md`, `PROGRESS.md` and the study notes still give the checked cases as 11 first and 13 in the first five.** They are 12 and 14 once pull request 2 merges.
- 🟡 **The reviewers ran on "opus", the name the tool takes.** I did not confirm from a log that this was Opus 5.5.
- 🟡 **The link to this list was added to the five descriptions after the last review of pull requests 2, 3 and 5.** It changed no other word.
- 🟡 **Commits and sentences no reviewer read.** In pull request 1, the last two commits, which answer its fix-only check's two Nits, and a few words cut from its description to make room for the sentence that says so. In pull request 3, the last commit, which answers one of its fix-only check's two Nits, and the word "dated" added to its description, which answers the other. In pull request 4, the last edit of its description, which answers its fix-only check's Nit and cuts a few words to make room. In pull request 5, the first sentence and decision 1 of its description, written after the check that stopped it. In this pull request, the last two commits, as section 4's review part says.
- 🟡 **Every branch above the first was rebased after its last review,** onto the fixes below it. No rebase had a conflict, the tests and the lint were run again at the top of each branch (check 12), and no reviewer compared the rebased diffs with the reviewed ones.
- 🟡 **This stack names things that only pull request 50 holds:** decisions d30 to d32, and questions Q91 to Q93, Q97 and Q98. Until that pull request merges, `main` can hold a reference to a row that is not there yet. The numbers Q99 to Q103 were chosen to leave Q97 and Q98 to it.
- 🟡 **No deck is built, and the rule for that is in pull request 50.** On `main` today `REVIEW.md` still gives a High- or Medium-tier pull request a deck. The brief of this leg says "no decks", and that is what was followed.
- **Working rules changed in this leg.** Q96's working rule, that the fallback is not built, is replaced by Andres's brief, and so is its recommendation to leave a note alone when the model returned a city and no business (Q99). Q95's working rule, a gate by count, is replaced by the gate of decision d31, which pull request 50 records. Q94's working rule, that the app stays on Haiku 5.5, stands (Q100). Rule W2's count, rule W8's "every address except `/healthz`", and the city comparison each change as Andres answered (Q101, Q103, Q102).
- **No open pull request's tier rises.** The tier table did not change.

**After Andres's answers of Dec 12, 2026**

- 🔴 **The full gate was never shown for prompt v3 under the new call shape, which is pull request 1 by itself.** It was extracted on the fresh notes and the panel and never on the 14 checked cases. Row Q99 claimed the gate for it, which stopped pull request 1 on Dec 12, and on Andres's answer the row now says what was not run. If pull request 1 merged and pull request 2 did not, the app would run a setup whose first gate part is unmeasured.
- 🟡 **The re-score used the extractions saved on Dec 11 and 12 and made no new call.** So "without the fallback" means the model's replies as they were saved before the leg's scratch script applied the fallback, and not a fresh run of the app's path as it now is. The two are the same code path: `extract_fields()` now returns what `ask_model()` returned then.
- 🟡 **The two scratch scripts of Dec 12 were reviewed by nobody**: one applies the gate to the saved results, and one compares the 14 checked cases and the seed.
- 🟡 **Sonnet's 14 checked cases were scored again by the scratch script only.** Its saved replies to the 14 notes are the same file with and without the fallback (`cmp` found no difference), and the script gave 11 first and 13 in the first five before, 12 and 14 after, and no case worse. The repo's own command was not run on them, because the seed holds Haiku's rows.
- 🟡 **The times of a call and of a whole search were not measured again.** The fallback is plain code after the call, so the call's time does not depend on it. The search's times printed on Dec 12 were taken with three scoring runs at once and are not used.
- 🟡 **Row Q103's new sentences about Google's page on blocking indexing are a paraphrase, and the page was not opened again on Dec 12.** They rest on what the first fix-only check of pull request 5 found on that page.
- 🟡 **The unused function stays in the app's module.** `with_note_fallback()` and `usable()` are in `src/datum/extract.py` and are called only by tests. Andres's answer says to remove the fallback's use, and deleting the function would be a second decision.
- 🟡 **Pull requests 3 and 4 were replayed and not reviewed again.** `git range-diff` shows no change in what their commits change. It shows other lines around them in `src/datum/wording.py` and `docs/open_questions.md`, where pull request 1's comments and rows Q99 and Q100 now read differently.
- 🟡 **Forced pushes.** After the replay, the branches `leg/g3-extraction-2-prompt`, `leg/g3-extraction-3-q36-open-flags`, `leg/g3-extraction-4-q41-city`, `leg/g3-extraction-5-q43-robots` and `leg/g3-extraction-report` were pushed with `git push --force-with-lease`, as the stack's rule allows. They were pushed that way a second time after Andres's second answer, when they were replayed on the fix of row Q99. `leg/g3-extraction-1-fallback` and `docs/answers-dec11` only gained commits and were pushed without force.
- 🟡 **Commits and sentences no reviewer read, added on Dec 12.** On pull request 1, the description as rewritten after the check of the row Q99 fix. On pull request 2, the commit "Comment: a held-back name leads to a question only when the reply has no street either" and the description's decision 1 and one sentence of "What changed". On pull requests 2 to 6, the first sentence of each description, put back after the stop was answered. On pull request 5, the commit "Open questions: Q103 keeps the reviewer's reading of Dec 11 apart from the author's of Dec 12" and the description's first paragraph. On pull request 6, the commit that records its own check's result, and the whole of this report's new section, because a reviewer of this pull request reads the review log and the description and skips the text under `docs/legs`. On pull request 50, the description as it reads after its three Nits were fixed.
- 🟡 **The items below this group were written before the answers.** Where one says the fallback is built and on, or names what it shows, read it as what the function would do if it were called. The item that says row Q103 stopped pull request 5 is answered: the quote is dropped and the reading is marked not verified. And where the report below says pull request 50 or pull request 5 is stopped, that was so before the answers.

**Pull request 1, the call and the fallback**

- 🔴 **After the fallback, the note's own words are the business name.** A page shows them, the app holds them in memory for up to an hour with the other extracted fields, and the terminal's report writes them into the file it saves. Rule W6 says the note is never stored or shown back. The brief asks for the fallback, so it is built, and this is decision 1 of the pull request and question Q99.
- 🔴 **An FCRA (Fair Credit Reporting Act) flag, for the lawyer and not decided here.** The fallback searches a person's name when a note is a person's name, alone or beside a city, and the model returned no business. With prompt v5, which pull request 2 brings, it undoes the prompt's person's-name line in that case (questions Q91 and Q99).
- 🔴 **A description that the model returns with no name and no street, with a city or without one, is searched like a name.** Code cannot tell `the tile guy ocala` from an odd business name beside a city. A test pins this so that a change to it is a decision.
- 🟡 **A note that is only a city is searched as a name.** When no word is left beside the city, the fallback's fourth step uses the whole note, so `ocala` is searched as a business called ocala where the app asked before. A test pins it.
- 🟡 **A city the model wrote another way than it was typed stays in the searched words.** `jax` stays in the name when the model returned Jacksonville as the city.
- 🟡 **The test that no error is built from the note reads the code's structure, and it has limits its own comment names:** a function declared with `*words` and called with the note, a call through another module, a name at module level, and anything built at run time. The extraction step uses none of these today.
- 🟡 **"Usable word" is my definition:** a word with a letter in it that is not AND or THE.
- 🟡 **Pull request 1 alone was not run on the 14 checked cases.** The gate judged it together with pull request 2.
- 🟡 **The call is slower, and no timeout shorter than the SDK's default of 10 minutes is set.** A slow call makes a search wait, and the app would show nothing until it ends.
- 🟡 **Anthropic's guidance suggests a server-side fallback model for a refused request on Sonnet 5.5.** It was not added, because the app stays on Haiku 5.5, which has none. A refusal ends as "the search is unavailable", like any other failure of the call.

**Pull request 2, prompt v5 and the seed**

- 🔴 **An FCRA flag, for the lawyer and not decided here.** The prompt holds Andres's line that a person's name is not returned as the business unless the note gives nothing else. Its exception, a business named after a person, and the fallback each let a person's name reach a page (question Q91).
- 🔴 **"A real city is never left inside the business name" is not reached.** On the panel, prompt v5 on Haiku left the company's own city inside the name for 9 of the 500 notes, where prompt v3 in the same call left it for 7 and leg G2 counted 16 for prompt v4. On the fresh set it left it for 17 of 1,000, where today's app leaves it for 18 (question Q55).
- 🟡 **One example in the prompt is the note of a checked case.** `8586 palm pwwy` is the note of checked case 13, and the first part of the gate is judged on the 14 checked cases, so the gate scores one case that the prompt shows the model as a worked example. The example was already in prompt v3 and in prompt v4, and case 13 was first before and after, so the gate's result does not rest on it. The quick pass of this pull request found it. It is a follow-up: an invented street in its place, measured again.
- 🟡 **Two pairs of lines in prompt v5 pull opposite ways,** as the review found: "never drop a typed place" against "leave out street names", and "when the words could be a business name, answer true" against the example of a description. The prompt was not changed after it was measured, so they stay.
- 🟡 **The person's-name line was tried on invented notes only.** No file marks which synthetic notes hold a person's name, so no count exists of how often prompt v5 returns one.
- 🟡 **The seed was written by the scratch driver and not by the repo's command,** as section 1 says.
- 🟡 **The module's comment cites decision d31 and this report,** and neither is on `main` until pull request 50 and the closing pull request merge.

**Pull request 3, question Q36**

- 🟡 **The reason a lien was closed does not reach the app.** The test for a released lien is a closed federal lien whose status note begins with the mart's words for a release, and the mart writes that note whenever a dated release was filed after the lien, whichever way the lien was closed. So the test is "closed, with a release on file" and not "closed by a release". A closed lien with no dated release stays counted. All 84 closed federal liens shown in the local Postgres on Dec 11, 2026 carry the note, so none is in that group today. How many of the 84 were closed another way and also have a release was not counted, because the reason is in Snowflake only.
- 🟡 **A closed record of another kind is still counted,** and no report shows one today.
- 🟡 **A report with an open flag and a closed lien says nothing about the closed card** (decision 2 of the pull request, and Q101).
- 🟡 **The Florida brief's wording of rule W2 and its flags table were not changed,** because a brief travels in a pull request of its own.
- 🟡 **The page was not looked at in a browser.** The live check built each report as Markdown.
- 🟡 **The row of Q36 is not edited here.** It is marked answered only on the branch of pull request 50.

**Pull request 4, question Q41**

- 🟡 **No checked case has a city with Saint in it,** so the checked cases show no harm and cannot show the benefit.
- 🟡 **The row of Q41, on the branch of pull request 50, says the leg that builds the answer needs a gate stated in its brief.** The brief states none for Q41. Rule S17's gate was run anyway: no checked case is worse.
- 🟡 **The two-space cities now agree,** which Andres's answer did not name (decision 1 of the pull request, and Q102).
- 🟡 **Two sentences on a page now stand beside a record spelled another way** (decision 2, and Q102).

**Pull request 5, question Q43**

- 🔴 **It was not tried through a real tunnel or host,** because the app is not hosted (question Q72).
- 🔴 **Row Q103 calls verified what its sources do not settle, and this is what stopped pull request 5.** Google's three pages were read on Dec 12, 2026. The status-code page says a page that answers 401 is not indexed. The block-indexing page says a page that a robots file blocks, "or the crawler can't access", can still appear in search results when other pages link to it. Row Q103 quotes that sentence without the clause in quotation marks, and says the 401 kept Datum's addresses out before. The fix-only check found it, and by the rule nobody fixed the row: it waits for Andres. What other search engines do was not read.
- 🟡 **Q103 names question Q92, which only pull request 50 holds.**
- 🟡 **The Florida brief still words rule W8 and its test as every address but `/healthz` needing the code.**
- 🟡 **A HEAD request for `/robots.txt` still answers 401.** It is tested, and it is a known limit.
- 🟡 **The row of Q43 is not edited here.** On the branch of pull request 50 it still says "not yet built".

### The review

Every reviewer was a `reviewer` subagent on Opus in a fresh context, and each security pass was a subagent that ran the `/security-review` skill on the pull request's diff. The whole stack was reviewed before any branch was pushed. No deck is built for any of the six, as the brief says.

**Pull request 1, the call and the fallback (Medium, Standard: one reviewer and a security pass)**

- **Round 1** found 6 Important and 3 Nit between the reviewer and the security pass, and all were answered.
    - The fallback turned a note the model read as a street with no house number, or as a description beside a street, into a name search, against rule S7 and acceptance test A2. Any street in the reply now leaves the reply alone.
    - After the fallback the note's own words reach a page, the app's memory and the terminal's saved report, against rule W6. The brief asks for the fallback, so this was not removed: it is decision 1 of the description and Q99, and five comments that said the note is never stored now name the exception.
    - The fallback searches a person's name, and Q96's working rule was replaced without a word. Flagged for the lawyer and written into Q99.
    - No cost line. The description now gives one.
    - A test note was a real company's name. Every test note is now invented, and a scratch check compares the branches' quoted texts with the git-ignored files.
    - The test that no error is built from the note looked at one function of three. It now looks at every function that is handed the note.
    - The Nits: an error still carried the JSON decoder's error and the reply with it; the request's token cap and effort were not asserted; a city's nickname stays in the searched words.
- **Round 2** (one reviewer, on the fixes and the description) found 4 Important and 3 Nit. A description that comes back with a city and no name is searched too, which the texts did not say: a test pins it and the texts say it. The guard followed only plain assignments. A sentence of the description said a note with a street is always asked about. And the tier line did not say that the lines in `src/datum/report.py` and `src/datum/wording.py` are comments only.
- **Round 3** found 2 Important and 3 Nit. The guard left out the API's reply, a value put into a list, and a caught error. The reply now counts, `read_reply()`'s messages are fixed text, and the guard's comment names what it still cannot see. And the description did not say that the whole note is used when no other word is usable, so a note that is only a city is searched as a name.
- **The fix-only check** found 0 Important and 2 Nit, so the pull request goes on. The test case for a caught error had its `raise` inside the handler, which another rule of the guard already finds, so it passed with the caught error not followed at all: a second case now uses the error after its block, and it fails when that rule is taken out. And row Q99 and a test comment filed the note that is only a city with the things no rule can see, where the fallback's fourth step decides it and Andres can reverse it. Both are fixed in two commits that no reviewer read.

**Pull request 2, prompt v5 and the seed (High, Deep: three reviewers and a fourth, and a security pass)**

- **Round 1** found 2 Important, 4 Nit and 2 Pre-existing.
    - Several rules of prompt v5 could be deleted or reversed with every test passing. The test now pins each sentence a search or a checked case depends on.
    - An FCRA flag: the person's-name line and its exceptions can still put a person's name on a page. Flagged, not decided.
    - Pre-existing: the seed test checked 8 of 14 names and never the notes. It now holds all 14 rows, and a second test checks each row's note.
    - Pre-existing here, and Important for pull request 1: the fallback and a street-only note, fixed there.
    - The Nits: three comments still named prompt v3 or prompt v2, the module's comment cited a decision and a report that are not on the branch, and it read as a promise about a person's name. One Nit was closed with a reason and not fixed: two pairs of lines in the prompt pull opposite ways, and the prompt was not changed after it was measured.
- **Round 2** (one reviewer, as the fourth reviewer of round 1 and for the three hunts on the fixes) confirmed round 1's findings and found 2 Important and 2 Nit. Three sentences of the prompt were still in no pinned rule, so the test now also holds the fingerprint of the whole text. And the description named only the fresh notes for a gate whose first part is judged on the checked cases.
- **Round 3** (one reviewer) found 1 Important: no test compared the app's model with the model named in the seed's rows, so the model could be switched with the seed left as it was. A test now pins both.
- **The fix-only check** read that one test and found nothing to fix.

**Pull request 3, question Q36 (High, Deep, and a security pass)**

- **Round 1.** Three reviewers found 1 Important and 1 Nit, and the fourth dropped the Important one: a report with an open flag and a closed lien says "1 flag found" above two cards, which is what Andres asked for and is decision 2. The fourth confirmed the Nit, a closed lien of another kind that no test tried, and found 2 Important and 1 Nit of its own: the decisions had no row in `docs/open_questions.md`, the description said the app cannot tell closed liens apart when a note partly can, and the tier line named `REVIEW.md` where it should name the changed file. So the round left 2 Important and 2 Nit. The security pass found nothing.
- **Round 2** (one reviewer, on the fixes and the description) found 1 Important and 2 Nit: the build left out every closed federal lien, where Q36's working rule on pull request 50's branch says only a released one. The test is now a closed federal lien whose note names a release.
- **Round 3** (one reviewer) found 2 Important and 2 Nit, none in what a report says: a comment and row Q101 said a lien closed another way has no release note, which the mart's code contradicts, and the test that reads the macro did not pin where the release's words sit in the note.
- **The fix-only check** found 0 Important and 2 Nit, so the pull request goes on. The test of the mart's words now fails when anything at all stands ahead of the release, and one sentence of the description gained the word "dated". No reviewer read that last commit.

**Pull request 4, question Q41 (first Medium and Standard, then High and Deep)**

- **Round 1** (one reviewer and a security pass, at Medium) found 4 Important and 2 Nit. The typed letters `st` stopped matching STUART while the page still said the spelling did not begin with them. Sentences about the city now stood beside records spelled another way with no test of what a page says. A letter with an accent cut a word in two. And the reviewer raised the tier: the comparison decides the match level and a sentence on a saved report. All were fixed or, for the wording, put to Andres as decision 2. The security pass found nothing.
- **Round 2** (two reviewers covering the three hunts, at High) found 0 Important and 3 Nit: no test had a digit in a city, reading ST as Saint in a company's name also reads a street's ST that way, and row Q102 left out the saved report. The first has a test, and the other two are pinned and written into Q102.
- **The checking reviewer**, who did the fourth reviewer's job and was the third to read this round, confirmed the three Nits and their fixes, and found 3 Important and 2 Nit in the description alone: it claimed three hunting reviewers where two ran, it gave the checked cases' score on `main`'s seed as this branch's, and it called 12,723 companies "cities". The Nits were a missing link to this report's list, which all five descriptions now have, and a recommendation with no reason.
- **Round 3** (one reviewer, on the description alone) found 1 Important, which it marked uncertain, and 2 Nit. The description said the checked cases printed the same lines with and without the change on both seeds, and on the stack only the totals had been compared. The two runs were made again on the rebased stack and their whole output is the same, as check 11 shows. The Nits: decision 1 said that without the two-space agreement the right company stays at Likely, when a search by address leaves such a company off its list, and the word "seed" was not explained. The description now says both, and row Q102 gained one sentence about the search by address.
- **The fix-only check** found 0 Important and 1 Nit, so the pull request goes on. It read the two runs' output and confirmed that the 27 lines are the same on each seed. The Nit: the Problem line still said the right company showed as Likely, which holds only for a company with the exact name, and after the shortening the description no longer named the level Strong. The line now says both, and the description says that no reviewer read that last edit.

**Pull request 5, question Q43 (Medium, Standard: one reviewer and a security pass)**

- **Round 1** found 2 Important, 2 Nit and 1 Pre-existing. The description said no page can be listed, and Google's documentation says a page that a robots file blocks can still be listed by its address. It also said every other address answers 401, and `/healthz` was already open. The security pass found nothing, after about 40 requests to the real server.
- **Round 2** found 1 Important and 2 Nit: row Q103 pointed at question Q92, which only pull request 50 holds.
- **Round 3** found 1 Important and 1 Nit: the description stated what a crawler did before the change as a fact, while the row called it the reviewer's reading. I read Google's three pages on Dec 12, 2026, and the row now quotes them.
- **The fix-only check found 1 Important, so pull request 5 is stopped.** In row Q103 I shortened Google's sentence about a blocked page and left out its clause "or the crawler can't access the page", which covers a page that answers 401 as well. With the clause, Google's pages say two things about a 401, and the row says the 401 kept Datum's addresses out and calls it verified. By the rule nobody fixed the row. It is decision 1 of the description, and the code is not part of the finding.

**Pull request 6, this report (Low, Quick: one pass)** found 4 Important and 3 Nit, all answered in a commit that no reviewer read.

- The description named the stopped pull request it sits on in its third sentence, and the rule asks for the first. It is now the first.
- The row of pull request 3 counted 8 Nits where this report's rounds added up to 7. The row was right: round 1 left 2 Nits, and this report now names both.
- The item "Nobody reviewed the scratch code" left out the script behind Q36's numbers and the comparison scripts of check 12, and the sentence that the tests' invented names match no company in the register had no output behind it. The item now lists them, and check 12 shows a comparison that was run after the pass, with its limit.
- Section 1 said every example in prompt v5 is invented, and its street example is the note of checked case 13. The sentence is corrected, and the caution is on the list and among the follow-ups.
- The Nits: the list of rounds with fewer reviewers than the tier names left out two rounds, the word "dated" added to pull request 3's description was read by no reviewer and nothing said so, and this pull request's description had a heading for decisions with none under it. Two numbers were also corrected: the baseline's wrong matches are higher than leg G1's and not lower, and candidate B's wrong-first share is 23.6%.

**After Andres's answers of Dec 12, 2026.** Each change got one fix-only check, by one `reviewer` subagent on Opus in a fresh context, as his message asks.

- **Pull request 50** (outside this stack): 0 Important and 3 Nit, all in the description, and fixed there.
- **Pull request 1:** 1 Important and 2 Nit, which stopped it. The Important finding is the sentence of row Q99 about the gate, as the section near the top says. Andres answered, and the row was fixed with the working rule the second Nit missed. The fix-only check of that fix found 0 Important and 3 Nit, all in the description and fixed there. No reviewer read the description after that.
- **Pull request 2:** 0 Important and 3 Nit. One was in a comment of `src/datum/extract.py`, which said a held-back name always leads to a question when a reply with a street goes to the address search: fixed in a commit of its own. Two were in the description: decision 1 called Sonnet's lead "two notes" when it is two more notes searched, and one sentence said no seed row changed when it meant that leaving the fallback out changed none. Both are fixed there. No reviewer read these three fixes.
- **Pull requests 3 and 4:** no check, because the replay changed nothing of their own.
- **Pull request 5:** 0 Important and 2 Nit. One was in row Q103: the new sentence gave the reviewer's reading of Google's pages the author's date. The reviewer read them on Dec 11 and the author on Dec 12, and the row says so now, in a commit of its own. The other was in the description, whose new first sentence had dropped the plain meaning of "leg" and the check its third line points to: fixed there. No reviewer read these two fixes.
- **Pull request 6:** 0 Important and 3 Nit, in the description and in rows 53 and 58 of the review log: commits no reviewer read were no longer named, the description had lost the branch that merges before it and three plain meanings, and one sentence about Sonnet 5.5 could be read as a tie. All are fixed, in the description and in the commit that records this result. No reviewer read those fixes.

**Where a round had fewer reviewers than its tier names.** Rounds 2 and 3 of pull request 2 and rounds 2 and 3 of pull request 3 each had one reviewer do the three hunts, because the new diff was one or two small commits. The Deep round of pull request 4 had two reviewers cover the three hunts and a third check them, and its round 3 had one reviewer, because only the description had changed.

---

## 5. Credits used

No Snowflake command ran in this leg, so it used 0 credits. The live calls cost about $8.01 🟡, as check 10 shows: tokens times the list price, not a bill. The ten note writers and the reviewers ran inside the Claude Code plan and were not billed by the call. The reviewers used up the plan's five-hour allowance once, on the night of Dec 11, and the review went on the next morning.

---

## 6. Open decisions for Andres

Each is in `docs/open_questions.md` with its working rule, and the first one or two of each pull request are in its description.

1. **The fallback (Q99, pull request 1).** Andres left the fallback out for launch on Dec 12, and nothing calls it. He answered the stop on row Q99 the same day, and the row claims only what was measured. Turning the fallback on waits on his answer about rule W6 and on the lawyer's.
2. **A person's name (Q91 and Q99, pull requests 1 and 2).** 🔴 For the lawyer, and not settled by any recommendation. The prompt's line and the fallback each let a person's name reach a page.
3. **Sonnet 5.5 (Q100, pull request 2).** Without the fallback Sonnet is ahead of Haiku on both measures in the first extraction too, by two notes searched. Haiku stays until Andres decides. I recommend switching in a pull request of its own.
4. **A city left inside the name (Q55, pull request 2).** A prompt does not reach "never". I recommend a step in plain code, in a later leg.
5. **A released lien beside an open flag (Q101, pull request 3).** The summary says "1 flag found" above two cards. I recommend adding Andres's second sentence there as well.
6. **The two-space cities and two sentences (Q102, pull request 4).** I recommend keeping both as built.
7. **A readable robots file (Q103, pull request 5).** Andres answered the stop on Dec 12: the shortened quote is dropped and the reading is marked not verified. On the question itself I recommend keeping his answer while the app is private, and deciding at launch with question Q92.
8. **Pull request 50.** Andres answered its stop on Dec 12 and the fix is in. One thing is left in its description: Q98's list still leaves out the row of Q72. It is not part of this leg.

---

## Follow-ups

- **The Florida brief is out of step in four places,** and a brief travels in a pull request of its own: rule W2's count (Q36), rule W8's "every address except `/healthz`" (Q43), the review deck (Q93, in pull request 50) and the 90% bar (Q98, in pull request 50).
- **`README.md`, `PROGRESS.md` and the study notes** still give the checked cases as 11 and 13. They change in the day's study-guide pull request once pull request 2 merges.
- **The Snowflake copy of the seed** needs `dbt seed --select extracted_inputs` from `pipeline/` after pull request 2 merges. It was not run, because the brief says no Snowflake.
- **A timeout for the extraction call.** The call's 95th percentile is about 2 seconds, and nothing stops a call that hangs for minutes. A timeout of a few seconds on the client, with the page's "the search is unavailable" answer, would bound it.
- **Notes that describe and do not name.** The synthetic sets have none, so neither the gate nor the fallback's harm to them can be measured. A sixth style, a description, would fill that.
- **The prompt's street example is the note of checked case 13.** An invented street should stand in its place, which is a prompt change and so needs the gate run again.
- **The typo style** is the one style prompt v5 did not help: 130 of 200 in the first five on the fresh notes, against 134.
