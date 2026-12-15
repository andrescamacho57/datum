# How code review works in Datum (adopted Nov 18, 2026)

Source: Anthropic, "How the Claude Code team does code review" (Oct 15, 2026), https://claude.dev/blog/solving-code-review-at-anthropic/. Its core idea: "did a human read the code?" is a weak stand-in for "what could go wrong with this change, and which check, automated or human, is the right one to catch it?"

The goal here is the article's goal, scaled to one person: most pull requests merge with Andres as the only human in the loop, his attention goes to the High-tier changes, and reverts do not go up.

## The layers, and where Datum stands

| # | Layer | In Datum | State |
|---|---|---|---|
| 1 | Work is verified before a pull request exists | Each leg has done-when checks with pasted output. Stop hook runs `ruff` and `dbt parse`. The `reviewer` subagent reviews the diff in a fresh context | Checks: in place since Nov 6. Fresh-context review: required from Nov 18 (`docs/prompts/florida_master.md`, section 3) |
| 2 | AI review on every pull request | The author agent runs `reviewer` subagents on Opus at the depth the tier calls for, before opening the pull request | From Nov 18. A hosted reviewer on GitHub is a later step (see "Not yet") |
| 3 | Security review that can block | `/security-review` when `src/` changes | From Nov 18 |
| 4 | Automated checks on every pull request | `.github/workflows/ci.yml` runs on every pull request: lint, tests, the secrets-hook test and the Stop-hook test. There is no secret scan yet (see "Not yet"). The checks do not block a merge yet. A red check is a signal, and the merge button still works, because blocking waits on branch protection for `main` (see "Not yet") | Checks: from Nov 18. The Stop-hook test: from Nov 19. Blocking: not yet |
| 5 | Human approval, scaled by risk | Three tiers by path in `REVIEW.md`. Low merges once its checks are green. At Medium Andres reads the description and the review findings and skims the diff. At High he reads the description and the review findings, reads the diff, and merges when he is ready. No review deck is built at any tier (changed Dec 11, 2026; from Dec 1 until then High and Medium each got a deck to read. For one day until Dec 2 High also had a five-question multiple-choice quiz, and until Dec 1 High got an explain-back and three open questions, and there were no decks) | From Nov 18. Before that the tier was chosen per leg by feel. The deck: from Dec 1 to Dec 11, 2026, when it was stopped at every tier for now. The quiz: from Dec 1 to Dec 2, when it was removed. A short narrated video came with each deck from Dec 1 to Dec 9, 2026, when it was retired |
| 6 | Safe merge and gradual release | One pull request does one thing, inside a size budget, and a new source is built as a stack of pull requests, one layer each, which Andres merges from the bottom up (see "Size, stacks and the description"). Duval and discipline flags ship switched off (`show_duval`, `show_dbpr_discipline`). Every pull request says how to revert | Flags: in place. Revert notes: from Nov 18. The size budget and stacks: from the first leg after Dec 9, 2026. Until then one leg was one branch and one pull request |
| 7 | Fast detection and rollback | dbt tests on every build; the hand check of 20 links before anything is shown | In place. No users yet, so no incidents yet |

## What each pull request goes through

```
agent builds the leg as a stack of pull requests, each doing one thing inside the size budget
   -> done-when checks pass -> each pull request's tier set from REVIEW.md
   -> fresh-context AI review of every pull request in the stack, each at its own tier's depth (3 rounds at most, findings answered)
   -> a finding that changes a lower pull request: the ones above it are rebased, and the reviewer re-checks only what changed
   -> when the last allowed round leaves fixes: one fresh reviewer reads only the diff of those fixes (the fix-only check)
   -> the stack opens from the bottom up, each pull request with the description template filled in (450 words at most),
      under a title that says what it did (20 words at most),
      and the closing pull request on top holds the leg report and the rows for docs/review_log.csv -> CI runs
   -> Low: merge on green | Medium: read the description + findings, skim the diff | High: read the description + findings, read the diff, merge when ready
   -> no review deck is built, at any tier
   -> Andres merges the stack from the bottom up
```

A pull request that belongs to no leg, such as a change to a document, goes through the same steps as a stack of one, and it carries its own row for `docs/review_log.csv`.

This flow has changed six times. Until Dec 1, 2026 there was no deck, Medium read the leg report and the findings, and High explained the change back. On Dec 2, 2026 the High step changed: for one day it had ended with a quiz, and now Andres reads the deck and merges when he is ready. On Dec 9, 2026 the stack, the size budget and the description template came in, the short narrated video that had been built beside each deck since Dec 1 was retired, and the row for `docs/review_log.csv` moved to the closing pull request. Later the same day the template lost its "Risk and not tested" part, and what it held moved to the "Not verified" list. On Dec 11, 2026 the deck was stopped at every tier for now, and a High- or Medium-tier pull request is read from its description, the review findings and the diff. On Dec 12, 2026 Andres set the rule for a pull request's title, which rule 6 below holds.

### Size, stacks and the description (decided Dec 9, 2026)

Pull request 38, which was leg F1, added 3,726 lines in 41 files, and its description ran to 2,409 words. That was too much for one person to review well. On Dec 9, 2026 Andres decided the nine rules below, and `docs/decisions.json` holds the decision as d28. In these rules a stack is a row of pull requests in which each one is built on the branch of the one below it, and a layer is one step in the path a source takes from a download to a mart.

**1. The size budget.**

- One pull request does one thing.
- The target is about 400 changed lines of logic. A changed line is a line added or a line removed. Logic is the part of a change that runs or decides something, which is Python under `src/`, SQL, dbt models and macros, page templates, shell scripts and hooks. Tests, `.yml` files and documents do not count toward the target.
- The hard stop is 1,000 changed lines or 20 files in total, whichever a pull request reaches first. Every file counts toward the stop, tests, `.yml` files and documents included, except fixture data, which is everything under `tests/fixtures/`, and leg reports, which are the files under `docs/legs/`.
- The author measures a pull request against the branch below it, or against `origin/main` when nothing is below it, with `git diff --shortstat <the branch below>...HEAD -- . ':(exclude)tests/fixtures' ':(exclude)docs/legs'`. The command prints the files changed, the lines added and the lines removed, and the two line counts are added together.
- A pull request over the hard stop is split before it opens. When it cannot be split, its description says why in one sentence, right after the line about the tier and the stack. The target is not a stop: a pull request between the target and the hard stop opens as it is.
- The last review round is given the command's output. A pull request over the hard stop whose description gives no reason, or a reason that does not hold, is an `Important` finding.

**2. One layer per pull request for a new source.**

- A new source is built as a stack of five pull requests, in this order from the bottom: the download, the raw load, the staging models, the link models and the mart. The download is the Python that fetches the source's files. The raw load is the Snowflake script that loads them into a raw table. The link models are the intermediate models that tie a record to a company.
- Tests and `.yml` files travel with the model or the code they cover, in the same pull request.
- A source that has no use for a layer skips it, and a layer that would pass the hard stop is split into more than one pull request, each of which still does one thing.
- Each branch starts from the branch below it, and the bottom one starts from `main`. The branches are named for the leg and the layer, such as `leg/g1-county-liens-1-download` and `leg/g1-county-liens-2-raw`.
- Every pull request in the stack targets `main`, as stacked legs have done since Phase B, and Andres merges them from the bottom up. A pull request aimed at the branch below it would be merged into that branch, and its change would reach `main` only if someone remembered to aim it at `main` again. The cost is that until the lower pull requests are merged, GitHub's "Files changed" tab for an upper one also shows the layers below it.
- A leg that does not add a source follows rule 1 the same way. When it needs more than one pull request, they form a stack, split where each part does one thing.

**3. A brief travels alone.** A brief is a file of instructions that an unattended agent builds from. A new or changed file under `docs/prompts/` gets a pull request of its own, on a branch from `main`, which holds nothing else except its own row for `docs/review_log.csv` and any rows it adds to `docs/open_questions.md`. It is High tier, as the table in `REVIEW.md` says.

**4. The closing pull request.** The leg report, `docs/legs/<leg-name>.md`, and the stack's rows for `docs/review_log.csv` go in a closing pull request of their own, which sits on top of the stack. It holds one row for each pull request in the stack, its own included, the update to the "## Next" list in `PROGRESS.md` that rule 6 of `CLAUDE.md` asks for, and nothing else. A pull request has no number until it opens, so each row is written with the branch name in its `pr` column, and once the stack is open one last commit on the closing branch replaces each name with its number. No reviewer reads that commit, and the closing pull request's description says so. Its paths make it Low tier. A row that an open decision adds to `docs/open_questions.md` travels with the pull request that raises the decision, and not with the closing one.

**5. The AI reviewer reads the whole stack before Andres reads the bottom of it.**

- The author builds every pull request of the stack, the closing one included, and the AI review of each is finished before any of them opens. Each is reviewed against the branch below it, at the depth its own tier calls for. A finding that arrives late then cannot reach back into a pull request that has already been merged.
- When a finding changes a lower pull request, the fix is made on that pull request's branch, and each branch above it is rebased onto the new one, in order. To rebase a branch is to replay its commits on top of a changed starting point.
- The reviewer then re-checks only what changed. The fix itself is read in the lower pull request's next round. When that pull request has already had its three rounds, the fix is read by its fix-only check, and when that check has already run, the pull request stops as a fix-only stop does. In each rebased pull request the reviewer reads only the lines that now differ from what was reviewed. The `reviewer` subagent may not run `git range-diff`, the command that shows those lines, so the author runs it and pastes its output into the reviewer's prompt. A rebase that changed nothing in a pull request's own diff leaves nothing to re-check there, and the re-check is not one of that pull request's three rounds.
- No branch of a stack is pushed until the review of the whole stack is finished, and so these rebases rewrite only commits that exist nowhere else. If a lower pull request has to change after the stack is pushed, the branches above it are rebased and pushed with `git push --force-with-lease`. That push is the one exception to the brief's rule against a forced push. It covers the leg's own branches, never `main`, and the "Not verified" list of the leg report names each branch pushed that way (changed Dec 9, 2026, when the "Risk and not tested" part of the description was removed). The author adds that to the leg report in one more commit on the closing branch, which changes nothing else. No reviewer reads that commit, and the closing pull request's description says so. The rebase of a stack, before the push or after it, is the one exception to the brief's rule against rewriting history.
- When the fix-only check stops a pull request of a stack, the ones above it stop as well, and no more work is done on them. The closing pull request is the exception: it still gets the leg report, which says what stopped, and the review log rows, which hold the check's result. The whole stack is still pushed and opened, so that Andres can see it, and each description above the stopped one says in its first sentence that it sits on a stopped pull request and must not merge before that one is settled.

**6. One description template.**

- The file `.github/pull_request_template.md` is the whole body of every pull request. It replaces both the `## Human review` section and the template that used to be filled in under it, and the leg report is no longer pasted into the body.
- The title says what the pull request did, as an outcome, in under 10 words where possible and never more than 20 (added Dec 12, 2026, by Andres). His example is "Extraction prompt v5 ships: top-five 709 to 752". The title is not part of the body, so the cap of 450 words does not count it, and the bullets below are about the body. A title is a headline: as his example shows, it need not be a full sentence, it may use a colon, and it does not stop to give a term its plain meaning. The description under it still does all three. The author counts the title's words with `wc -w`, as for the description, before the pull request opens and again after any change to it. The author also writes the planned title above the description in the text the last review round is given, and that round checks it as it checks a sentence of the description: against the diff, and against the rule for a pull request's public text, which names no person, gives no street address or secret, and names a company only when it is one of the repo's own test cases. A pull request is given its title only when it opens, which is after the review, so a title that was changed after that round was read by no reviewer, and the "Not verified" list of rule 7 says so. The rule holds from Dec 12, 2026, and the titles of earlier pull requests stay as they are.
- It has these parts, in this order:
    1. A line about the tier and the stack, with no heading. It gives the risk tier, the file that set it and the depth of the AI review that ran, and then either the pull request's place in its stack and the branch of the one that merges before it, or that it stands alone on `main`. Directly under that line the description says four things, in one sentence each, when they apply: a stop from the brief's "When to stop"; a flag about a source's terms of use or the FCRA (Fair Credit Reporting Act), which includes a terms-of-use finding changed outside a leg; a privacy finding, which is a person's name or other personal detail found past staging or in a committed file; and a commit that no reviewer read. When none applies, nothing is written there. Two other sentences have their own rules and are not among the four: a pull request that the fix-only check stopped says so in the first sentence of the line itself, and a pull request over the hard stop gives its reason right after the line.
    2. "Problem": what was wrong or missing, and for whom.
    3. "What changed": what the pull request does, in plain words.
    4. "Impact": what is different once it merges, for a contractor, for the pipeline or for a later run. Where the change moved a number, this part gives the number before and the number after.
    5. "Testing the automated checks do not run": what the author ran that the checks on GitHub do not, such as a dbt build against Snowflake, a row count or a live check, each with its result in a sentence. The pasted output goes in the leg report. The part ends with one line that links to the "Not verified" list (see rule 7).
    6. "How to revert": the one step that undoes the change, and anything that step leaves behind.
    7. "Decisions that are yours": three at most, and the heading appears only when there is at least one. Each comes with the author's recommendation.
- The description has no "Risk and not tested" part (changed later on Dec 9, 2026). The first template of that day had one, between "Testing the automated checks do not run" and "How to revert", which held three items at most. Andres removed it the same day, and its three-item limit went with it. Every unproven or untested item now goes to the "Not verified" list of rule 7, and only the four sentences of part 1 stay in the description.
- The cap is 450 words, counted by `wc -w` over the whole body, with its headings and any code block included and the attribution lines left out. The attribution lines are the lines at the very end that say a tool wrote the text. The author saves the body to a file, runs `wc -w` on it and brings it under the cap before the pull request opens.
- The cap is a limit on what goes in, and not on how it is said. The description is still written in full sentences, the way a colleague would explain the change out loud, and a detail is moved to the leg report before a sentence is cut down to a fragment. A cap of 250 words on Nov 23, 2026 produced fragments such as "Your decisions. Dropping the old 588 MB index, and a host for 5.5 GB.", and this cap must not do that again.
- Every term we coined, such as "the gate", "a leg" or "rule S15", still gets its plain meaning in a few words the first time it appears, and that meaning is checked against the file that defines the term.
- The author writes the description, and so the last review round checks it against the diff, at every tier. A sentence the diff does not support is an `Important` finding, because the description is the one part of the pull request a person is sure to read.

**7. What the description leaves out.**

- It holds no prose about what is proven and no history of the review, round by round. Both go in the leg report, and the counts of the review go in the pull request's row in `docs/review_log.csv`.
- Every unproven or untested item goes in a list headed "Not verified" in section 4 of the leg report, and the description links to that list in one line, at the end of "Testing the automated checks do not run". The list also holds what the first Dec 9 template required in the description and part 1 no longer names: an `Important` finding that was closed with a reason and not fixed; a forced push; a working rule changed outside a leg; and the open pull requests whose tier rises when the tier table in `REVIEW.md` changes. A terms-of-use finding changed outside a leg is not in that group: it is a terms-of-use flag, and it keeps its sentence in the description. It repeats the sentences of part 1 as well, so that it is complete in one place. The last review round is given the list and checks that none of these is missing. One thing is lost: an `Important` finding closed with a reason after that round is read by no reviewer, because the fix-only check reads commits and the description and not the list, and the list says so beside the item. Because the leg report is in the closing pull request, the link points at the report on the closing pull request's branch, and it gives the file's path, where the list will be found on `main` after the merge.
- A decision beyond the three under "Decisions that are yours" stays in `docs/open_questions.md`, with its recommendation as its working rule, and in section 6 of the leg report.
- A pull request that belongs to no leg has no leg report. Its checks, which are each command and its pasted output, and its "Not verified" list go in the first comment on the pull request, headed "Checks and not verified". The last review round is given that text where a leg's review is given the leg report, and the description says in one line, where a leg's description links to the list, that the comment is below. The history of its review goes in the notes of its row in `docs/review_log.csv`.

**8. The review video is retired.** When this rule was written a pull request still got a review deck. Since Dec 11, 2026 none does, as the part below describes. Nothing is narrated or recorded for a pull request any more, and no chat, skill or agent is asked to make a video of one or to link one.

**9. When the rules start.** They start with the next leg. Pull requests 38 and 39, which were legs F1 and F2, are not cut again into smaller ones. The pull request that recorded these rules changed two briefs together with other files, because Andres asked for the decision to arrive as one change. The briefs of finished legs, `docs/prompts/app_design.md` and `docs/prompts/fictitious_names.md`, are word-for-word copies of prompts that have already run, and so they keep their old wording about one pull request per leg and a Human review section. A new brief follows the rules above.

### The fix-only check (added Dec 2, 2026)

A review has three rounds at most, and round three usually finds something. Until Dec 2, 2026 the author then fixed those findings in a last commit that no reviewer read, and the pull request said so under "What is not proven", a heading of the section that descriptions had then. Pull requests 30, 32 and 33 all ended that way. On Dec 2 Andres added a check for that last commit.

- When the last allowed review round leaves fixes, one fresh reviewer reads only the diff of those fixes. The last allowed round is round three, and a review that Andres asks for after round three is treated the same way. The fixes are the commits made after that round, and the sentences of the pull request's description that were changed after it, which no commit holds. The row for the pull request in `docs/review_log.csv` is among the commits when it was written after the round. In a stack that row is in the closing pull request. The author then adds the check's own result to that row, and no reviewer reads that last edit.
- The reviewer may not raise new topics. It reports a problem only when a fix does not do what its finding asked, or when the lines a fix changed bring in a problem of their own. This is what keeps the check from becoming a fourth round.
- If it finds no Important problem, the pull request goes on as normal.
- If it finds an Important problem, the pull request stops for a rethink, and the finding goes to Andres as a decision. The author does not try another fix. The description says in its first sentence that the pull request is stopped, and the finding is the first item under "Decisions that are yours".
- The check runs once. A Nit it reports may still be fixed, and the pull request then says that no reviewer read that last fix.
- The check is not a round. In `docs/review_log.csv` the `rounds` column does not count it, its findings are added to the row's counts, and the row's notes say what it read and what it found.
- The rule is in `REVIEW.md` under "Limits".

### The review deck (added Dec 1, 2026, the quiz removed Dec 2, the video retired Dec 9, and the deck stopped at every tier Dec 11)

On Dec 1, 2026 Andres replaced "explain it back and answer three questions" with a review deck and, at High tier, a five-question multiple-choice quiz. The same day he added a short narrated video beside the deck. On Dec 2 he removed the quiz, and the explain-back with it, at every tier. On Dec 9 he retired the video. On Dec 11 he stopped the deck as well: no review deck is built for any pull request for now, at any tier.

- No review deck is built for any pull request, at any tier (changed Dec 11, 2026, by Andres). A review deck was a set of slides about one pull request. From Dec 1 to Dec 11, 2026 every High- or Medium-tier pull request got one, built in a Datum chat, which is a chat in Andres's Datum project in Claude, by the `datum-review-deck` skill. Earlier on Dec 11 he had first kept the deck for High tier only, and that rule never reached `main`.
- Decks may return later as study material for legs and architecture. That would be a new decision of Andres's. Until he makes it, no agent, chat or skill builds a deck for a pull request, asks for one, links one or waits for one, and a stack gets none for any of its pull requests.
- What the deck gave him now comes from the pull request itself. The deck answered four questions in plain words: what changed, why, what it affects, and how it helped, with numbers before and after. The description answers them, in its "Problem", "What changed" and "Impact" parts. The deck also showed what is not proven, the decisions that are his, and the changed code. Those are the "Not verified" list, the description's "Decisions that are yours" part and the diff.
- The description and, for what it leaves out, the leg report have to be right and complete before the pull request opens, at every tier, because they are now all that Andres reads before the diff.
- At High tier Andres reads the description and the review findings, reads the diff, and merges when he is ready (changed Dec 11, 2026; from Dec 1 until then he read the deck, the code slides included, and for the one day before Dec 2 he also had to get all five questions of a quiz right). Reading the diff where the code slides stood is the working rule of question Q97 in `docs/open_questions.md`, because his decision says only that no deck is built. At Medium tier he reads the description and the review findings and skims the change (changed Dec 11, 2026; from Dec 1 until then he read a deck). Low tier is unchanged: the pull request merges once its checks are green.

### Open decisions, and nothing that tests him (changed Dec 2, 2026)

On Dec 2, 2026 Andres removed the quiz and the explain-back at every tier. His words in the instruction box are "Trust me with the merge." He reads what the pull request's tier gives him, which at High tier is the description, the review findings and the diff, and merges when he is ready.

- A pull request asks him a question only when it is a genuine open decision. That is a choice that is his to make and that no file already settles, such as whether a kind of record may be shown.
- Each open decision comes with the author's recommendation, and the author writes it into `docs/open_questions.md` with the recommendation as its working rule. The description lists three at most under "Decisions that are yours", which are the ones that bear most on the merge (changed Dec 9, 2026; until then the Human review section listed every one). The rest are in `docs/open_questions.md` and in section 6 of the leg report.
- If he does not answer one, the recommendation is followed, and the question stays in `docs/open_questions.md`, so he can still decide it later. One exception (added Dec 2, 2026, question Q65): when the fix-only check has stopped a pull request, the first decision under "Decisions that are yours" is never settled by its recommendation. The pull request waits for Andres's answer, and no agent applies a fix for that finding until he gives one. Nothing waits for his answer, with the exceptions the brief keeps under "When to stop": a leg that cannot go on without a credential, a login, a purchase or a product decision still stops, and anything about a source's terms of use or the FCRA (Fair Credit Reporting Act) is flagged and never decided by a recommendation.
- No pull request or leg report asks him to prove that he understood the change. There are no questions with a right answer, no answer key and no request to explain the change back.
- Three things existed only for the quiz and were removed with it on Dec 2: the `## Five questions` part of a High-tier Human review section (the section that started every description until Dec 9, 2026), the three-step check that the last review round ran on that part, and the `blind-reviewer` subagent, with its definition in `.claude/agents/` and its test in `tests/`.

### The Human review section (Nov 23 to Dec 9, 2026, kept as history)

None of this part is a rule any more. It is kept because the pull requests up to number 39 were written under it.

- From Nov 23 to Dec 9, 2026 every pull request body started with a section called `## Human review`. After it came the old template, filled in, and after that the whole leg report.
- The section was the account for Andres, to be read in under 5 minutes. It said what the leg did and why, showed what was built in a small diagram, said what was proven and what was not, listed every one of his decisions, and named at most three places to look in the code.
- Its first version capped it at 250 words. On Nov 24 the cap was raised, to a usual 300 to 600 words and at most 800, and the rule about full sentences was added.
- It grew with each leg, because every unproven item and every decision had to be in it, and the description of pull request 38 reached 2,409 words, with its leg report in two comments because the body would otherwise have passed GitHub's limit. On Dec 9, 2026 Andres replaced all three with the description template of rule 6 above.
- This is how the questions changed, kept here because the leg reports and pull requests before Dec 2 were written under these rules.
    - Until Dec 1, 2026 section 6 of a leg report held three open questions at every tier, and at High tier Andres answered them in his own words after he explained the change back. From leg C0 on, the author also wrote the answers in plain text under them. A pull request with no leg report ended with a `## Three questions` section, which held the questions and not their answers.
    - On Nov 26 one rule was added: each question had to be answerable from the Human review section alone, and the last round checked it. On Nov 25 Andres could answer only one of pull request 24's three questions from its section, because review rounds 2 and 3 had changed the address search after the section was written.
    - On Dec 1 the three questions became a quiz at High tier only: a part headed `## Five questions` with five multiple-choice questions, four options each, and a collapsed answer key, with the same questions and key in section 6. The last round checked them in three steps. A reviewer that was given only the section, with the key cut out, answered them, the author compared its letters with the key, and a second reviewer checked the form. On Dec 2 that first reviewer became the `blind-reviewer` subagent, whose definition listed no tools.
    - Later on Dec 2 Andres removed all of it.
- The rules an author follows today are in `docs/prompts/florida_master.md`, under "Pull request description".

## What we measure

`docs/review_log.csv` has one row per pull request. The Datum Roadmap dashboard's Reviews tab reads it.

| Measure | Why |
|---|---|
| Human depth per pull request: `description-and-diff` at High tier, `description-and-skim` at Medium and `checks-only` at Low (the High and Medium names changed Dec 11, 2026, when the deck was stopped at every tier. From Dec 2 until then the High name was `deck-read`, and a row that already holds it keeps it. From Dec 1 until Dec 11 the Medium name was `deck-and-skim`, which no row ever held. On Dec 1 the High name was `deck-and-quiz`, which no row ever held, and the rows filled in before Dec 1 say `explain-back`, `report-and-skim` or `checks-only`) | Is attention going where the risk is? |
| Hours a pull request waits on a person | The cost of review in calendar time |
| Share of pull requests with an AI review, and with at least one Important finding | Is the reviewer finding real things? |
| Rounds to pass | A reviewer that never converges is noise |
| Reverts and wrong flags found after merge | The guardrail. If these rise, human time was not saved, only moved |

## When a review misses something

Ask what the reviewer did not have in front of it, then put the fix where it will be read next time: a question in `REVIEW.md`, a rule in `CLAUDE.md`, a dbt test, or a lint rule. A miss that reached `main` also gets a row in `evals/review_misses.csv` (the change, the bug, the file and line), so a future reviewer can be scored against real misses.

## Not yet

- **A hosted AI reviewer on GitHub.** The Claude Code GitHub Action can review every pull request on GitHub itself. It needs a token stored as a repo secret. Worth adding once pull requests come from more than one place.
- **A secret scan on every pull request.** A gitleaks step was built on Nov 19 and left out after three review rounds, because a commit made on purpose to hide a secret could still get past it (a link that swallows the list of files, or a file that starts like a PDF). It caught accidental secrets. GitHub's own secret scanning with push protection is the next thing to try: it is a repo setting and a commit cannot switch it off. 🟡 It is free on a public repo as far as I know, which was not checked on Nov 19.
- **Branch protection on `main`** (require the `checks` job to pass before merging). Free on a public repo. A GitHub setting, not a file.
- **A merge queue.** Not needed while one leg merges at a time.
- **Circuit breakers** that tighten review when reverts rise. Needs users and incidents first.
