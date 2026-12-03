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
| 5 | Human approval, scaled by risk | Three tiers by path in `REVIEW.md`. Low merges once its checks are green, with no deck or video. Medium and High each get a review deck to read and a short narrated video, and Andres merges when he is ready (changed Dec 2, 2026; for the one day before that High also had a five-question multiple-choice quiz, and until Dec 1 High got an explain-back and three open questions, and there were no decks or videos) | From Nov 18. Before that the tier was chosen per leg by feel. The deck and the video: from Dec 1. The quiz: from Dec 1 to Dec 2, when it was removed |
| 6 | Safe merge and gradual release | One leg per branch. Duval and discipline flags ship switched off (`show_duval`, `show_dbpr_discipline`). Every pull request says how to revert | Flags: in place. Revert notes: from Nov 18 |
| 7 | Fast detection and rollback | dbt tests on every build; the hand check of 20 links before anything is shown | In place. No users yet, so no incidents yet |

## What each pull request goes through

```
agent builds the leg -> done-when checks pass -> tier set from REVIEW.md
   -> fresh-context AI review at that depth (3 rounds at most, findings answered)
   -> when the last allowed round leaves fixes: one fresh reviewer reads only the diff of those fixes (the fix-only check)
   -> pull request opens with a Human review section, then the template filled in -> CI runs
   -> High and Medium: Andres pastes Claude Code's output into a Datum chat, which builds the review deck and a short narrated video
   -> Low: merge on green, no deck or video | Medium: read the deck + findings, skim | High: read the deck, the code slides included, merge when ready
   -> row added to docs/review_log.csv
```

The two steps before the last were changed on Dec 1, 2026. Until then there was no deck and no video, Medium read the leg report and the findings, and High explained the change back. On Dec 2, 2026 the High step changed again: for one day it had ended with a quiz, and now Andres reads the deck and merges when he is ready.

### The fix-only check (added Dec 2, 2026)

A review has three rounds at most, and round three usually finds something. Until Dec 2, 2026 the author then fixed those findings in a last commit that no reviewer read, and the pull request said so under "What is not proven". Pull requests 30, 32 and 33 all ended that way. On Dec 2 Andres added a check for that last commit.

- When the last allowed review round leaves fixes, one fresh reviewer reads only the diff of those fixes. The last allowed round is round three, and a review that Andres asks for after round three is treated the same way. The fixes are the commits made after that round, and the sentences of the Human review section that were changed after it, which no commit holds. The row for the pull request in `docs/review_log.csv` is among the commits when it was written after the round. The author then adds the check's own result to that row, and no reviewer reads that last edit.
- The reviewer may not raise new topics. It reports a problem only when a fix does not do what its finding asked, or when the lines a fix changed bring in a problem of their own. This is what keeps the check from becoming a fourth round.
- If it finds no Important problem, the pull request goes on as normal.
- If it finds an Important problem, the pull request stops for a rethink, and the finding goes to Andres as a decision. The author does not try another fix. The Human review section says in its first sentence that the pull request is stopped, and the finding is the first item under "The decisions that are yours".
- The check runs once. A Nit it reports may still be fixed, and the pull request then says that no reviewer read that last fix.
- The check is not a round. In `docs/review_log.csv` the `rounds` column does not count it, its findings are added to the row's counts, and the row's notes say what it read and what it found.
- The rule is in `REVIEW.md` under "Limits".

### The review deck and the video (added Dec 1, 2026, and the quiz removed Dec 2)

On Dec 1, 2026 Andres replaced "explain it back and answer three questions" with a review deck and, at High tier, a five-question multiple-choice quiz. The same day he added a short narrated video beside the deck. On Dec 2 he removed the quiz, and the explain-back with it, at every tier, so the deck and the video are what a review now gives him.

- Every High- or Medium-tier pull request gets a review deck and a short narrated video. A review deck is a set of slides about one pull request, and the video tells the story of the same change aloud.
- Both answer four questions in plain words: what changed, why, what it affects, and how it helped, with numbers before and after. After those four answers the deck also shows what is not proven, the decisions that are his, and the changed code with links to the exact lines.
- The deck answers "what it affects" on a map of Datum's five layers. These are the layers of the product, as the skill lists them, and not the seven layers of review in the table above: sources and loading, linking a record to a company, the flags and the tables the app reads, Postgres and the search, and the report and the web app.
- Both are built in a Datum chat, which is a chat in Andres's Datum project in Claude, by the `datum-review-deck` skill, as soon as Andres pastes Claude Code's output for the new pull request. The chat does not ask him first. The agent that wrote the change builds neither of them and waits for neither. The deck and the video take their numbers, rules and decisions from the Human review section, and so that section has to be right and complete before the pull request opens.
- At High tier Andres reads the deck, the code slides included, and merges when he is ready (changed Dec 2, 2026; for the one day before that he also had to get all five questions of a quiz right). At Medium tier he reads the deck and the review findings and skims the change. Low tier is unchanged: the pull request merges once its checks are green, with no deck or video.

### Open decisions, and nothing that tests him (changed Dec 2, 2026)

On Dec 2, 2026 Andres removed the quiz and the explain-back at every tier. His words in the instruction box are "Trust me with the merge." He reads the review deck and merges when he is ready.

- A pull request asks him a question only when it is a genuine open decision. That is a choice that is his to make and that no file already settles, such as whether a kind of record may be shown.
- Each open decision comes with the author's recommendation. It is an item under "The decisions that are yours" in the Human review section, and the author writes it into `docs/open_questions.md` with the recommendation as its working rule.
- If he does not answer one, the recommendation is followed, and the question stays in `docs/open_questions.md`, so he can still decide it later. One exception (added Dec 2, 2026, question Q65): when the fix-only check has stopped a pull request, the first decision under "The decisions that are yours" is never settled by its recommendation. The pull request waits for Andres's answer, and no agent applies a fix for that finding until he gives one. Nothing waits for his answer, with the exceptions the brief keeps under "When to stop": a leg that cannot go on without a credential, a login, a purchase or a product decision still stops, and anything about a source's terms of use or the FCRA (Fair Credit Reporting Act) is flagged and never decided by a recommendation.
- No pull request, leg report or deck asks him to prove that he understood the change. There are no questions with a right answer, no answer key and no request to explain the change back.
- Three things existed only for the quiz and were removed with it on Dec 2: the `## Five questions` part of a High-tier Human review section, the three-step check that the last review round ran on that part, and the `blind-reviewer` subagent, with its definition in `.claude/agents/` and its test in `tests/`.

### The Human review section (added Nov 23, 2026, rewritten Nov 24, one rule added Nov 26, the questions changed and one rule added Dec 1, two rules added and the questions removed Dec 2)

Every pull request body starts with a section called `## Human review`. It exists because a leg report is long on purpose, so that a later agent can see exactly what was done, and that length is too much for a person to review well. The section is the account for Andres. He reads it in under 5 minutes, and it tells him everything he needs without opening the leg report: enough to make his decisions and to merge when he is ready (changed Dec 2, 2026; for the one day before that it had to be enough to answer the five questions of a quiz, and until Dec 1, enough to explain the change back and answer three questions).

- It is written the way a colleague would explain the change out loud: full sentences, and never a bold label followed by clipped fragments. It is usually 300 to 600 words.
- Every term we coined, such as "the gate", "a leg" or "rule S15", gets its plain meaning in a few words the first time it appears (added Dec 1, 2026). A coined term is a name this project gave to one of its own things, and so Andres may not remember what it stands for. For example, the section writes "leg D4, the step of Phase D that built the address search" the first time, and "leg D4" after that.
- It says what the leg does and why, shows what was built in a small diagram, says what is proven and by which check, gives the number before and the number after where the change moved one (added Dec 2, 2026), lists every item that is not proven, lists his decisions as a numbered list with the facts each one needs and a recommendation for each (the recommendation was added Dec 2, 2026), and names at most three places to look in the code.
- The first version, on Nov 23, capped the section at 250 words. Three pull requests showed that the cap produced fragments such as "Your decisions. Dropping the old 588 MB index, and a host for 5.5 GB.", and so on Nov 24 the cap was raised and the style rule was added.
- The author writes it, and so the AI reviewer checks it against the diff in the last review round. A sentence the diff does not support is an `Important` finding, because a wrong summary is the one part of the pull request a person is sure to read. The plain meaning of a coined term is checked against the file that defines the term, and not against the diff (added Dec 2, 2026).
- It does not replace reading the changed code on a High-tier change, which Andres reads on the slides of the review deck (changed Dec 1, 2026; until then he read the diff). It tells him what the change does and which code to read closely.
- The section holds no quiz, no answer key and no request to explain the change back, at any tier (changed Dec 2, 2026). The only questions in it are the open decisions, as the part above says, and when none is open the section says so in one sentence.
- Section 6 of a leg report lists the same open decisions with the same recommendations, or says in one sentence that there are none (changed Dec 2, 2026). It holds no quiz questions.
- The last review round still checks the section against the diff at every tier. It no longer checks any questions (changed Dec 2, 2026).
- This is how the questions changed, kept here because the leg reports and pull requests before Dec 2 were written under these rules.
    - Until Dec 1, 2026 section 6 of a leg report held three open questions at every tier, and at High tier Andres answered them in his own words after he explained the change back. From leg C0 on, the author also wrote the answers in plain text under them. A pull request with no leg report ended with a `## Three questions` section, which held the questions and not their answers.
    - On Nov 26 one rule was added: each question had to be answerable from the Human review section alone, and the last round checked it. On Nov 25 Andres could answer only one of pull request 24's three questions from its section, because review rounds 2 and 3 had changed the address search after the section was written.
    - On Dec 1 the three questions became a quiz at High tier only: a part headed `## Five questions` with five multiple-choice questions, four options each, and a collapsed answer key, with the same questions and key in section 6. The last round checked them in three steps. A reviewer that was given only the section, with the key cut out, answered them, the author compared its letters with the key, and a second reviewer checked the form. On Dec 2 that first reviewer became the `blind-reviewer` subagent, whose definition listed no tools.
    - Later on Dec 2 Andres removed all of it.
- For a pull request with no leg report, the section draws its facts from the diff and the template.
- The full rules are in `docs/prompts/florida_master.md`, under "Human review section". The rule above about terms we coined is among them (changed Dec 2, 2026; on the evening of Dec 1 it was in this file only, because the brief did not hold it yet).

## What we measure

`docs/review_log.csv` has one row per pull request. The Datum Roadmap dashboard's Reviews tab reads it.

| Measure | Why |
|---|---|
| Human depth per pull request: `deck-read` at High tier, `deck-and-skim` at Medium and `checks-only` at Low (changed Dec 2, 2026; on Dec 1 the High name was `deck-and-quiz`, which no row ever held, and the rows filled in before Dec 1 say `explain-back`, `report-and-skim` or `checks-only`) | Is attention going where the risk is? |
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
