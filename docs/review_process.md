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
| 5 | Human approval, scaled by risk | Three tiers by path in `REVIEW.md`. Low merges once its checks are green, with no deck or video. Medium gets a review deck to read and a short narrated video. High gets a review deck, a short narrated video and a five-question multiple-choice quiz (changed Dec 1, 2026; until then High got an explain-back and three open questions, and there were no decks or videos) | From Nov 18. Before that the tier was chosen per leg by feel. The deck, the video and the quiz: from Dec 1 |
| 6 | Safe merge and gradual release | One leg per branch. Duval and discipline flags ship switched off (`show_duval`, `show_dbpr_discipline`). Every pull request says how to revert | Flags: in place. Revert notes: from Nov 18 |
| 7 | Fast detection and rollback | dbt tests on every build; the hand check of 20 links before anything is shown | In place. No users yet, so no incidents yet |

## What each pull request goes through

```
agent builds the leg -> done-when checks pass -> tier set from REVIEW.md
   -> fresh-context AI review at that depth (3 rounds at most, findings answered)
   -> when the last allowed round leaves fixes: one fresh reviewer reads only the diff of those fixes (the fix-only check)
   -> pull request opens with a Human review section, then the template filled in -> CI runs
   -> High and Medium: Andres pastes Claude Code's output into a Datum chat, which builds the review deck and a short narrated video
   -> Low: merge on green, no deck or video | Medium: read the deck + findings, skim | High: read the deck, get all five quiz questions right
   -> row added to docs/review_log.csv
```

The two steps before the last were changed on Dec 1, 2026. Until then there was no deck and no video, Medium read the leg report and the findings, and High explained the change back.

### The fix-only check (added Dec 2, 2026)

A review has three rounds at most, and round three usually finds something. Until Dec 2, 2026 the author then fixed those findings in a last commit that no reviewer read, and the pull request said so under "What is not proven". Pull requests 30, 32 and 33 all ended that way. On Dec 2 Andres added a check for that last commit.

- When the last allowed review round leaves fixes, one fresh reviewer reads only the diff of those fixes. The last allowed round is round three, and a review that Andres asks for after round three is treated the same way. The fixes are the commits made after that round, and the sentences of the Human review section that were changed after it, which no commit holds. The row for the pull request in `docs/review_log.csv` is among the commits when it was written after the round. The author then adds the check's own result to that row, and no reviewer reads that last edit, which is why the row stays among the texts the author searches for an answer to the quiz.
- The reviewer may not raise new topics. It reports a problem only when a fix does not do what its finding asked, or when the lines a fix changed bring in a problem of their own. This is what keeps the check from becoming a fourth round.
- If it finds no Important problem, the pull request goes on as normal.
- If it finds an Important problem, the pull request stops for a rethink, and the finding goes to Andres as a decision. The author does not try another fix. The Human review section says in its first sentence that the pull request is stopped, and the finding is the first item under "The decisions that are yours".
- The check runs once. A Nit it reports may still be fixed, and the pull request then says that no reviewer read that last fix.
- The check is not a round. In `docs/review_log.csv` the `rounds` column does not count it, its findings are added to the row's counts, and the row's notes say what it read and what it found.
- The rule is in `REVIEW.md` under "Limits".

### The review deck and the video (added Dec 1, 2026)

On Dec 1, 2026 Andres replaced "explain it back and answer three questions" with a review deck and, at High tier, a five-question multiple-choice quiz. The same day he added a short narrated video beside the deck.

- Every High- or Medium-tier pull request gets a review deck and a short narrated video. A review deck is a set of slides about one pull request, and the video tells the story of the same change aloud.
- Both answer four questions in plain words: what changed, why, what it affects, and how it helped, with numbers before and after. After those four answers the deck also shows what is not proven, the decisions that are his, the changed code with links to the exact lines, and, at High tier only, the quiz.
- The deck answers "what it affects" on a map of Datum's five layers. These are the layers of the product, as the skill lists them, and not the seven layers of review in the table above: sources and loading, linking a record to a company, the flags and the tables the app reads, Postgres and the search, and the report and the web app.
- Both are built in a Datum chat, which is a chat in Andres's Datum project in Claude, by the `datum-review-deck` skill, as soon as Andres pastes Claude Code's output for the new pull request. The chat does not ask him first. The agent that wrote the change builds neither of them and waits for neither. The deck and the video take their numbers, rules and decisions from the Human review section, and at High tier the deck takes its quiz questions from there too, and so that section has to be right and complete before the pull request opens.
- At High tier Andres reads the deck, the code slides included, and gets all five questions right before he merges. At Medium tier he reads the deck and the review findings and skims the change, and there is no quiz. Low tier is unchanged: the pull request merges once its checks are green, with no deck or video.

### The Human review section (added Nov 23, 2026, rewritten Nov 24, one rule added Nov 26, the questions changed and one rule added Dec 1, the blind reviewer changed and two rules added Dec 2)

Every pull request body starts with a section called `## Human review`. It exists because a leg report is long on purpose, so that a later agent can see exactly what was done, and that length is too much for a person to review well. The section is the account for Andres. He reads it in under 5 minutes, and it tells him everything he needs without opening the leg report: enough to answer the five questions and make his decisions (changed Dec 1, 2026; until then, enough to explain the change back and answer the three questions).

- It is written the way a colleague would explain the change out loud: full sentences, and never a bold label followed by clipped fragments. It is usually 300 to 600 words.
- Every term we coined, such as "the gate", "a leg" or "rule S15", gets its plain meaning in a few words the first time it appears (added Dec 1, 2026). A coined term is a name this project gave to one of its own things, and so Andres may not remember what it stands for. For example, the section writes "leg D4, the step of Phase D that built the address search" the first time, and "leg D4" after that.
- It says what the leg does and why, shows what was built in a small diagram, says what is proven and by which check, gives the number before and the number after where the change moved one (added Dec 2, 2026), lists every item that is not proven, lists his decisions as a numbered list with the facts each one needs, and names at most three places to look in the code.
- The first version, on Nov 23, capped the section at 250 words. Three pull requests showed that the cap produced fragments such as "Your decisions. Dropping the old 588 MB index, and a host for 5.5 GB.", and so on Nov 24 the cap was raised and the style rule was added.
- The author writes it, and so the AI reviewer checks it against the diff in the last review round. A sentence the diff does not support is an `Important` finding, because a wrong summary is the one part of the pull request a person is sure to read. The plain meaning of a coined term is checked against the file that defines the term, and not against the diff (added Dec 2, 2026).
- It does not replace reading the changed code on a High-tier change, which Andres reads on the slides of the review deck (changed Dec 1, 2026; until then he read the diff). It tells him what the change does and which code to read closely.
- At High tier the section ends with a part headed `## Five questions` (changed Dec 1, 2026). It holds five multiple-choice questions, each with four options, of which exactly one is right. Until Dec 1 the rule was three open questions, which Andres answered in his own words after he explained the change back. The 5 minutes above are for the parts before the questions.
- The wrong options are real misunderstandings and never filler (changed Dec 1, 2026). Each is one of four kinds: a finding a reviewer raised, an item that is not proven read as if it were proven, the behavior before the change, or a wrong reason that sounds plausible. No option gives itself away by its length or its wording, and at least two of the five questions ask why the change was made the way it was.
- Each of the five questions must be answerable from the section alone (added Nov 26, 2026 for the three questions; changed Dec 1, 2026 to the five). On Nov 25 Andres could answer only one of pull request 24's three questions from its section, because review rounds 2 and 3 had changed the address search after the section was written. A question that needs any other file to answer is an `Important` finding, and the fix is to add the missing idea to the parts of the section above the questions, not to make the question easier.
- The answer key goes under the questions in a collapsed block that starts `<details><summary>Answer key</summary>`, which GitHub shows closed until it is clicked (changed Dec 1, 2026). It has one line per question: the right letter, why it is right, and the part of the section to reread. Section 6 of the leg report holds the same five questions and the same key. Until Dec 1 the rule asked section 6 for three questions only. From leg C0 on, the author also wrote the answers in plain text under them, and the leg report is pasted into the pull request, so only the reviewer's answers were kept out. From Dec 1 nothing outside the collapsed block says which option is right, and so Andres can answer before he opens it.
- The last review round checks all of the above (changed Dec 1, 2026; from Nov 26 it checked only that the three questions could be answered from the section). It goes in three steps. First a reviewer that is given only the parts above the questions and the questions, with the key cut out and no diff, answers each one. It is the `blind-reviewer` subagent, whose definition in `.claude/agents/blind-reviewer.md` lists no tools (changed Dec 2, 2026; until then it was a `reviewer` subagent that kept its tools and was told to open no file). The author still reads from the harness that it made no tool call. Then the author compares its five letters with the key. Last, the reviewer that checks the section (at High tier, the fourth agent) is given the key, section 6 and those letters, and it checks the key, the form of the quiz, that the parts above the questions do not repeat a question or an option word for word, and that those parts do not give an answer. Each failure is an `Important` finding. The author then searches the texts that are written after the last round (the "AI review" part of the template, section 4 of the leg report, the row in the review log, any sentence added to the section after that round, and the messages of the commits made after it) for an answer, before the pull request opens.
- At Medium and Low tier there is no quiz, so the section has no `## Five questions` part and section 6 of the leg report says so in one sentence (changed Dec 1, 2026; until then section 6 held three questions at every tier, with their answers under them from leg C0 on, and from Nov 26 the last round checked at every tier that they could be answered from the section). That check now runs at High tier only. At every tier the last round still checks the section against the diff.
- For a pull request with no leg report, the section draws its facts from the diff and the template. Its `## Five questions` part and answer key are then the only copy, because there is no section 6 to hold a second one (changed Dec 1, 2026; until then such a pull request ended with a `## Three questions` section, which held the questions and not their answers).
- The full rules are in `docs/prompts/florida_master.md`, under "Human review section". The rule above about terms we coined is among them (changed Dec 2, 2026; on the evening of Dec 1 it was in this file only, because the brief did not hold it yet).

## What we measure

`docs/review_log.csv` has one row per pull request. The Datum Roadmap dashboard's Reviews tab reads it.

| Measure | Why |
|---|---|
| Human depth per pull request (`deck-and-quiz`, `deck-and-skim` or `checks-only`, changed Dec 1, 2026; the earlier rows that are filled in say `explain-back`, `report-and-skim` or `checks-only`) | Is attention going where the risk is? |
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
