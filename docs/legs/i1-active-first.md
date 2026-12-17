# Leg I1: an active company before an inactive one of equal strength

One branch from `origin/main` at `813e134`: `fix/active-before-inactive` · run on Dec 17, 2026 · risk tier **High** (it changes `src/datum/search.py`, which decides which company a contractor sees first) · status: **built, scored, reviewed in two rounds, not merged**

Andres asked for this on Dec 17, 2026, in these words: "add a tie-breaker so that between candidates of equal or near-equal match strength, an active company ranks above an inactive one. Never let status outrank a clearly stronger name match." That answers question Q113 of `docs/open_questions.md`. There is no brief file. The name "I1" is this report's own: it is the first leg after H1.

A **shortlist** is the list of up to five companies a search shows. A **tie-breaker** is a rule that only decides between things the rules above it could not tell apart. **Active** means the state's register lists the company as active (status code `A`). A company with status code `I` is marked "Inactive with the state" on a shortlist (rule S10).

**The short version**

- **The rule is built and neither launch number fell.** On the 1,000 held-out notes the right company is in the first five for 764 notes, where it was 761, and first for 645, where it was 624. The five-tries panel still finds 99 of its 100 companies in the first five, and 96 by first place, where it was 94. The checked test set has all 14 first, where it had 12.
- **The threshold is 2 points of the 100-point similarity.** The rule, the table of every width tried and the reason are in section 3.
- **The two lookups Andres named are not fixed by a tie-breaker, and this is the leg's main finding.** Neither one is a tie.
  - *The roofing name in Duval County.* The register has five companies with exactly that name and all five are inactive. No active company has the name. The five active candidates have longer names, 8 or more points weaker. The shortlist is unchanged: five inactive companies, each marked so. Question Q125 asks whether that should change.
  - *The one-letter miss in Jacksonville.* The company meant is more than 30 points weaker than the names that hold the typed word. It moved from 57th to 54th of 147 and is still not shown. That is question Q114, which stays open.
- **The eval cannot count the harm this rule could do.** Every one of the 1,000 expected companies is active, so a rule that prefers active companies can only gain on them. What the numbers cannot show is a contractor whose client is the dissolved company. The rule is kept narrow for that reason, and section 4 says so first.
- **Cost.** No Snowflake credits, no model calls, $0.

---

## 1. What I built

### The picture

```
typed name + place
      │
      ▼
 retrieve  (Postgres: up to 200 companies and 200 trade-name rows)   unchanged
      │
      ▼
 sort by rule S2   (every word, place, own name, similarity, number)  unchanged
      │
      ▼
 active_before_inactive()        NEW, runs once, only for the app's order
      │   part 1: exact names of one group      → active ones first
      │   part 2: longer names, bands of 2 pts  → active ones first
      ▼
 first five on the page
```

### The rule, exactly

Two companies are in the same **group** when they agree on four things. Three are the first steps of rule S2: every typed word is in the name or not, the place agrees or not, and the company is there by its own name or through a trade name alone. The fourth is whether the company's principal city is the place given, which is what a match level reads. The review's first round added the fourth (see "The review"). Status decides only inside a group.

1. **The exact name.** A company has the exact name when its name is the typed name once legal endings (LLC, INC, CO and the like) are left out. Inside one group, an active company with the exact name moves up to stand before the inactive companies with the exact name, as long as only companies of its own group stand between them. Their similarity may differ by a few points, and that difference is only the ending. On its way up it can pass longer names of its group, which have a lower match level.
2. **A longer name.** The other companies of a group are cut into **bands** from the top. A band starts at the first company not yet in one, its leader, and takes the companies right after it for as long as each is in the leader's group, is not an exact name, and is at most **2 points** of similarity under the leader. Inside a band the active companies come first.

Inside a band the active companies keep the order they had among themselves, and so do the others. A company with no status on record is treated as not active and is never called inactive.

**What status can never do:** lift a company whose name lacks a typed word above one that has them all; lift a company elsewhere above one in the place given; lift a company found through a trade name alone above one found by its own name; lift a longer name above an exact name that stood above it; put a company above one with a higher match level; or carry a longer name past a name more than 2 points nearer than its band's leader. No company is ever dropped from the list.

### Files

| File | What changed |
|---|---|
| `src/datum/search.py` | `ACTIVE_FIRST_WITHIN`, `active_before_inactive()`, `exact_names_active_first()`, `near_names_active_first()`, `is_not_active()`; `rank()` calls the rule once after its sort, only when the order is rule S2's; three docstrings say status is now read |
| `tests/test_search.py` | Eight new tests and one changed assertion (two twins that differ only by status: the active one is now first) |
| `docs/open_questions.md` | Q113 answered, a note on Q114, new row Q125 |
| `docs/legs/i1-active-first.md` | This report |
| `docs/review_log.csv` | This pull request's row |

Code and tests: 2 files, 395 lines added, 9 removed.

---

## 2. Checks

"Before" is `origin/main` at `813e134`. "After" is this branch's final search code, after the review's fixes. Both ran on Dec 17, 2026 against the same local Postgres tables, with the saved readings of leg G3's prompt (version 6), so no model was called and the only thing that differs is the order.

### Check 1: the launch numbers and the checked set

Command, once for each side: `python -m evals.synth_run --cases … --extracted … --panel … --panel-extracted … --companies … --scores … --results …`

| Set | Measure | Before | After | Result |
|---|---|---|---|---|
| 1,000 held-out notes | right company in the first five (**launch number**) | 761 | 764 | did not fall |
| 1,000 held-out notes | right company first | 624 | 645 | |
| 1,000 held-out notes | a wrong company first (`wrong_match`), of 986 searched | 250 | 229 | |
| 1,000 held-out notes | asked for more details | 14 | 14 | |
| Five-tries panel, 100 companies | found in the first five by at least one of five notes (**launch number**) | 99 | 99 | did not fall |
| Five-tries panel, 100 companies | found first by at least one note | 94 | 96 | |
| Five-tries panel, 500 notes | in the first five / first | 365 / 307 | 366 / 318 | |
| Checked test set, 14 cases | first / in the first five / wrong first | 12 / 14 / 2 | 14 / 14 / 0 | |

The lines the command printed:

```
before | ALL | 1000 | 624 (62.4%) | 761 (76.1%) | 250 (25.0%) | 14 (1.4%) |
before | checked cases (pipeline/seeds/test_set.csv, 14) | 14 | 12 (85.7%) | 14 (100.0%) | 2 (14.3%) | 1 (7.1%) |
before | ALL | 500 | 307 (61.4%) | 365 (73.0%) | 115 (23.0%) | 6 (1.2%) |
before Panel, by recall at 5: 99 of 100 companies were found by at least one of their 5 notes and 1 by none.
after  | ALL | 1000 | 645 (64.5%) | 764 (76.4%) | 229 (22.9%) | 14 (1.4%) |
after  | checked cases (pipeline/seeds/test_set.csv, 14) | 14 | 14 (100.0%) | 14 (100.0%) | 0 (0.0%) | 1 (7.1%) |
after  | ALL | 500 | 318 (63.6%) | 366 (73.2%) | 104 (20.8%) | 6 (1.2%) |
after  Panel, by recall at 5: 99 of 100 companies were found by at least one of their 5 notes and 1 by none.
```

**Scored twice.** The "after" was scored once before the review and once on the final code, because the review's fix changed the rule. Every count in both tables was the same both times.

The "before" numbers equal the ones pull request 74 reported for `main`. Checked cases 3 and 8 each moved from second to first. A scratch script compared every note's rank before and after at every width: no note's expected company moved down.

### Check 2: every width, scored

A scratch script kept each note's pool of candidates and re-ordered it with each width. "Cross" rows are a variant that was **not built**, in which status may also lift a longer name above an exact one.

| Width (points) | 1,000 notes: first | in five | wrong first | Panel: companies in five / first | Checked: first of 14 |
|---|---|---|---|---|---|
| rule off | 624 | 761 | 250 | 99 / 94 | 12 |
| 0 | 639 | 763 | 235 | 99 / 96 | 12 |
| 1 | 642 | 764 | 232 | 99 / 96 | 13 |
| **2 (built)** | **645** | **764** | **229** | **99 / 96** | **14** |
| 3 | 646 | 764 | 228 | 99 / 96 | 14 |
| 4 to 6 | 647 | 764 | 227 | 99 / 96 | 14 |
| 8 and 10 | 647 | 765 | 227 | 99 / 96 | 14 |
| cross, 2 | 645 | 764 | 229 | 99 / 96 | 14 |
| cross, 5 | 652 | 764 | 222 | 99 / 96 | 14 |
| cross, 8 | 655 | 766 | 219 | 99 / 96 | 14 |
| cross, 11 | 655 | 767 | 219 | 99 / 96 | 14 |

The script's "rule off" and "2" rows equal the official command's before and after, which is the check that the script scores as the command does.

### Check 3: the two lookups, on the local copy of the register

| Lookup | Pool | Before | After |
|---|---|---|---|
| The roofing name, Duval County | 27 candidates, 5 active | First five: five inactive companies with the exact name. First active company 7th | The same first five. First active company 6th |
| One word with a letter missing, Jacksonville (Q114) | 147 candidates, 34 active | The company meant 57th | 54th. The first five are four active companies and one inactive |

🟡 These figures were printed by a scratch script that calls the search function on the local Postgres copy. Its output is not pasted, because it lists real companies by name, and the script is not in the repo. They were read again on the final code, after the review's fix, and were the same.

### Check 4: the offline tests and the lint

```
971 passed in 11.25s
All checks passed!
```

`main` has 963 tests. The eight new ones cover: active before inactive at equal and near-equal strength, by the similarity the order uses; seven ways status must not outrank a stronger match; a band is measured from its leader, so status cannot climb band to band; a company with no status is not moved up; status never puts a lower match level above a higher one, with a check over 200 small invented pools that every move the rule makes is of an active company, inside one group, and never past a higher level; an active exact name passes longer names only to stand before an inactive exact name, and the two older orders are untouched; the shape of the roofing lookup; the shape of the one-letter-miss lookup. The last two use invented names, because rule 4 of CLAUDE.md keeps the network and the register out of tests.

### Check 5: the security pass

Run on the first commit before the review. 0 High, 0 Medium, 2 Low, both answered in the second commit: the function's docstring now says it expects a sorted list and runs once, and the test companies' cities no longer mirror real rows. The pass also ran 4,000 random pools through the rule and found no company dropped or doubled, and timed the whole ranking of the largest pool the search allows (400 candidates) at about 8.5 ms 🟡. A reviewer later timed the rule alone at about 0.4 ms of that 🟡. Neither figure was re-measured by me.

---

## 3. Decisions I made and why

1. **2 points.** It is the narrowest width at which both checked cases that stood second came first. Names in one group that differ by one short word or one letter stand 1 or 2 points apart, so 2 is "the same strength" by the scorer's own measure. Wider bands gain one to two notes of 1,000 first and at most one in the first five, which is too little to tell from chance on one run, and each point wider lets status carry a company past a name that is measurably nearer. Andres's instruction puts that risk first.
2. **An exact name is never passed by a longer name.** This is why the roofing lookup did not change. The "cross" rows show what giving it up would buy (up to 655 first), and the eval cannot show what it would cost, because none of its expected companies is inactive. It is question Q125, with the working rule to keep the line.
3. **Exact names of one group count as equal whatever their similarity.** CO scores 96 and COMPANY 93 against the same typed name. The difference is the legal ending, which a contractor rarely types, so it is not a "clearly stronger" match.
4. **A band is measured from its leader, not from its neighbor.** Measured neighbor to neighbor, a chain of names each 2 points under the last would be one band 20 points deep, and status would cross all of it.
5. **A missing status is not active.** The rule never calls it inactive (rule 3 of CLAUDE.md: no gap filled with an inference); it only does not promote it.
6. **Status never crosses a match level.** A city inside a company's name counts as the place for the order and not for the level. Without the fourth part of the group, an active company elsewhere could stand above an inactive one in the city given, a Likely above a Strong. The review found this and it is fixed.
7. **An active exact name moves up, and the inactive one is not moved down.** To put an active exact name before an inactive one, one of them must pass the longer names between them. Moving the inactive one down would put a dissolved client with the exact name under companies with other names. So the active one moves up, past longer names by more than 2 points. So the order of two companies can depend on the status of a third, and a test pins it.
8. **Only the app's order is touched.** The two older orders the eval script can still ask for (`v1` and `s2-city-first`) stay as they were measured.
9. **Rule S2's sentence in `docs/prompts/florida_master.md` is not edited.** A brief is a record of what was asked then. Q113's row records that Andres overruled it for ties.

---

## 4. What I couldn't verify

### Not verified

- **Whether a contractor is ever hurt by it.** All 1,000 expected companies, and all 100 of the panel, are active. The eval therefore leans toward this rule by construction and cannot count a dissolved client pushed down by an active namesake. An inactive company with the exact name can now stand under an active one with the same exact name; it is never removed and stays marked.
- **The two lookups are not fixed** in the way the request hoped. See Q125 and Q114.
- **Not seen in the running app.** The live app on port 8000 was not restarted, by instruction, and the local preview runs the design stack's branch, not this one. The order was read from the search function on the local Postgres copy.
- **One run, saved readings.** Each side was scored once on the saved version-6 readings. A live reading of a note can differ from the saved one.
- **Differences of one to three notes** between widths were not tested for chance.
- **Speed in the app** was not timed by me.
- **An active exact name can be left under an inactive one** when a company of another group stands between them. The rule then does nothing, which is the safe side, and no count of how often this happens was taken.
- **The sentences corrected after round 2** were read by no reviewer. "The review" below lists them.
- **The register's status is as of its snapshot.** A company that went inactive after it is still treated as active (already listed as "not checked" on every report).
- **This pull request will conflict with the design stack's closing pull request (84)** in two files: both add rows at the end of `docs/review_log.csv`, and both change the same lines of the Next list in `PROGRESS.md`. Whichever merges second needs both sets of rows kept, and the Next list without the step for a merge that is done.

### The review

Deep, as REVIEW.md asks of the High tier: three `reviewer` subagents in parallel, each with one hunt, and a fourth that checks the findings. Here the fourth ran as round 2: it verified each round-1 finding against the fixed code, planted faults in a scratch copy, and read the fixes.

| Round | Who | Important | Nit |
|---|---|---|---|
| Security pass (before the review) | one subagent, on the first commit | 0 High, 0 Medium | 2 Low |
| 1 | hunt 1: a wrong order | 2 | 1 |
| 1 | hunt 2: a person's data, public text | 2 | 2 |
| 1 | hunt 3: a test that cannot fail, an unsupported claim | 2 | 3 |
| 2 | one reviewer, verifying round 1 and reading the fixes | 1 | 3 |

**Round 1, Important, and what was done.**

1. *Status could put a lower match level above a higher one.* A city inside a company's name counts as the place for the order, and a match level reads the principal city alone. An active company elsewhere could stand above an inactive one in the city given: a Likely above a Strong. **Fixed in code:** the group now includes the principal city, and a test checks 200 invented pools for it.
2. *An active exact name passed longer names, so the order of two companies depended on a third's status, and the docstrings denied it.* **Kept on purpose, and said plainly** (decision 7). The walk up now stops at the first company of another group. Round 2 judged the kept behavior not Important, because every company passed has a lower match level.
3. *Test comments quoted the two real lookups,* which let a reader map the invented fixture names back to real companies. **Fixed:** the comments no longer quote them and the fixture names were changed.
4. *The first commit still held real cities and a surname* that the second had removed. **Fixed:** the branch was rebuilt before anything was pushed, and no commit holds them.
5. *The description claimed limits the code does not have.* **Reworded.**
6. *No test pinned the group in the exact-name part.* **Tests added.** Round 2 planted the fault and the tests failed, as they should.

**Round 2** confirmed fixes 1, 3, 4 and 6 and found 1 Important: the reworded description still left out that status decides only among companies that agree on every earlier step of the order. **Reworded again.** Its 3 Nits were three docstring sentences that said slightly more than the code does, and one sentence of the description; all corrected.

**Not read by any reviewer:** the sentences corrected after round 2 (three docstring sentences, one test comment, the description, and the first commit's message), and the last commit, which writes this pull request's number into `docs/review_log.csv`. No behavior changed after round 2: the tests that passed before those edits pass after them.

One finding was outside this change (pre-existing): the commits on this branch, like most on `main`, carry a personal email address as author.

---

## 5. Credits used

None. No Snowflake query, no dbt run, no model call. The scores used saved readings and the local Postgres copy.

---

## 6. Open decisions for Andres

1. **Q125: when every exact name is inactive, should an active longer name stand first?** Recommendation: no. Keep the line, and add a sentence under such a shortlist saying the state's register lists no active company with this exact name.
2. **Q114: the one-letter miss.** Still open, with its own recommendation: measure a one-letter tolerance on the typo notes first.
3. **Merge order.** This pull request and the design stack's closing one both append to `docs/review_log.csv`.

## Follow-ups

- Add inactive expected companies to the synthetic notes, so the eval can count a dissolved client moved down.
- The sentence for a shortlist with no active exact name (decision 1), as its own High-tier pull request, because it changes what a page says.
