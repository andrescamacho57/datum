# REVIEW.md: how a change gets reviewed in Datum

`CLAUDE.md` holds the rules. This file tells a reviewer, human or agent, what to look for and how to report it. It follows the layered approach in Anthropic's "How the Claude Code team does code review" (Oct 2026): ask what could go wrong with this change and which check should catch it, not whether a person read every line.

## What failure looks like in this repo

| Failure | In one word | Example |
|---|---|---|
| A report says something false about a company | it accuses | A lien linked to the wrong company; a released lien shown as open; wording that draws a conclusion |
| A person's data gets past staging | it leaks | A name column in an intermediate model; a person's name in a fixture, sample file or report |
| A load loses or doubles rows without saying so | it miscounts | Rows loaded differ from the source's own total; a file loaded twice |
| A check that cannot fail | it reassures | A filter in `WHERE` that removes the rows the test was meant to count |
| A fact with no source | it asserts | A flag row without `source_url` or `fetched_at` |
| A secret or personal detail lands in git | it exposes | A key, a password, a personal email or phone number. The repo is public |
| A change spends money by surprise | it bills | A new or resized warehouse, a removed resource monitor, a paid service |

## Risk tiers

The change sets the tier, not the author. A pull request takes the highest tier of any file it touches. When this table changes, the pull request that changes it lists, under "What a person should look at", every open pull request whose tier rises under the new table, and each of those gets the review its new tier calls for before it merges.

| Tier | Paths | AI review | What Andres does |
|---|---|---|---|
| **High** | `pipeline/macros/`, `pipeline/models/intermediate/`, `pipeline/models/marts/`, `pipeline/seeds/` (allowlists and maps), `pipeline/dbt_project.yml`, `src/datum/report.py`, `.claude/`, `.github/`, `CLAUDE.md`, `REVIEW.md`, `docs/prompts/`, `docs/review_process.md`, `docs/phase_b_rulings.md`, `docs/mvp_plan_nov8.md`, any other file that is a brief for an unattended agent wherever it is saved, anything that decides `is_shown` or the wording on a report | Deep: three reviewers in parallel, then a verifier | Reads the pull request's review deck, the code slides included, and gets all five questions of its multiple-choice quiz right before he merges (changed Dec 1, 2026; until then he read the report and the diff, explained the change back and answered three questions) |
| **Medium** | `src/datum/` (other files), `snowflake/`, `pipeline/models/staging/`, `pipeline/tests/`, app code | Standard: one reviewer, plus a security pass when `src/` changed | Reads the review deck and the review findings, skims the diff. There is no quiz (changed Dec 1, 2026; until then he read the leg report where he now reads the deck) |
| **Low** | `docs/` (except the paths named under High), the study guide `*.md` files at the root, `tests/` (tests and fixtures only), comments | Quick: one pass | Nothing. The pull request merges once its checks are green, with no deck or video |

A High pull request that changes only instructions (`docs/prompts/`, `docs/review_process.md`, `docs/phase_b_rulings.md`, `docs/mvp_plan_nov8.md`, `REVIEW.md`, `CLAUDE.md`, `.claude/`, `.github/`) has no links, data or tests for the usual three hunts to find. Its three reviewers hunt these instead of the three named in section 3 of `docs/prompts/florida_master.md`: a step an unattended agent cannot carry out without asking, or two rules that contradict each other; a guardrail made weaker without saying so (a stop condition, a privacy or cost limit, a review depth or a tier); and a stale fact, a wrong path or a file that does not exist.

### The review deck, the video and the five questions (changed Dec 1, 2026, and the blind reviewer on Dec 2)

From Nov 18 to Dec 1, 2026 a High-tier change asked Andres to explain it back and to answer three open questions. On Dec 1 he replaced both with a review deck and a multiple-choice quiz, and the same day he added a short narrated video beside the deck. A reviewer checks the quiz the same way it checks the rest of the `## Human review` section.

- **The deck and the video.** Every High- or Medium-tier pull request gets a review deck and a short narrated video. A review deck is a set of slides about one pull request, and the video tells the story of the same change aloud. Both are built in a Datum chat, which is a chat in Andres's Datum project in Claude, by the `datum-review-deck` skill, as soon as Andres pastes Claude Code's output for the new pull request. Both answer four questions in plain words: what changed, why, what it affects, and how it helped, with numbers before and after. After those four answers the deck also shows what is not proven, the decisions that are Andres's, the changed code with links to the exact lines, and, at High tier only, the quiz. The agent that wrote the change builds neither of them and waits for neither. A Low-tier pull request merges once its checks are green, with no deck or video.
- **The five questions.** At High tier the `## Human review` section ends with a part headed `## Five questions`. It holds five multiple-choice questions, and each has four options, of which exactly one is right.
- **The wrong options.** Each wrong option is a real misunderstanding of this change: a finding a reviewer raised, an item that is not proven read as if it were proven, the behavior before the change, or a wrong reason that sounds plausible. No option gives itself away by its length or its wording. At least two of the five questions ask why the change was made the way it was.
- **Answerable from the section.** Each question can be answered from the Human review section alone. This is the rule of Nov 26, 2026, which was written for the three questions and now holds for the five.
- **The answer key.** The key sits under the questions in a collapsed block that starts `<details><summary>Answer key</summary>`, so it stays closed until Andres clicks it. It has one line per question: the right letter, why it is right, and the part of the section to reread. Section 6 of the leg report holds the same five questions and the same key.
- **Nothing outside the key gives an answer.** The parts of the section above the questions explain the ideas and do not repeat a question or an option word for word. Outside the collapsed key, nothing says which option is right: not those parts, not the "AI review" part of the template, not section 4 of the leg report and not `docs/review_log.csv`.
- **What the last review round checks.** All of the above that exists when the round runs. Each failure is an `Important` finding, because a quiz that can be passed without understanding the change is a check that cannot fail. The failures are: fewer or more than five questions or four options; a question with no right option or with two; a key that names the wrong letter, gives no reason or names no part to reread; a wrong option that is filler and not one of the four kinds; an option that stands out by its length or wording; an option longer than 25 words or a key line longer than 40; fewer than two questions that ask why; a question that needs any file other than the section; a question or an option repeated word for word in the parts above the questions; an answer given in the parts above the questions; and questions or a key in section 6 that differ from the pull request's. The check has three steps, which are in `docs/prompts/florida_master.md`, under "Human review section". A reviewer that is given only the section, with the key cut out and no diff, answers the five questions. It is the `blind-reviewer` subagent, whose definition in `.claude/agents/blind-reviewer.md` lists no tools, so it cannot open a file (changed Dec 2, 2026; until then it was a `reviewer` subagent that was told to open none). The harness still attaches a few texts to its prompt, and when one of them gives an answer away it reports a line that starts `LEAK:`, which is an `Important` finding too. The author compares its five letters with the key. Then the reviewer that checks the section is given the key, section 6 and those letters, and checks the rest. Five texts are written after the last round, so no reviewer sees them: the "AI review" part of the template, section 4 of the leg report, the row in `docs/review_log.csv`, any sentence added to the section after that round, and the messages of the commits made after it. The author searches them for an answer before the pull request opens.
- **What Andres does.** At High tier he reads the review deck and gets all five questions right before he merges. At Medium tier he reads the deck and the review findings and skims the diff, and there is no quiz. Low tier is unchanged: the pull request merges once its checks are green, with no deck or video.

### Why each path is in its tier

The tier answers one question: if this change is wrong, how far does the mistake travel before anyone notices?

- **High** means the mistake reaches a contractor, or it changes the rules that catch mistakes or the instructions an unattended agent builds from.
  - `intermediate/`, `marts/`, `macros/` and `seeds/` are where records get linked to a company and turned into flags. A mistake here is how Datum would accuse the wrong company, or reassure someone about the right one.
  - `report.py`, `is_shown` and the report wording decide what a contractor actually reads.
  - `dbt_project.yml` changes how every model is built, so one line can change all of them.
  - `.claude/`, `.github/`, `CLAUDE.md` and `REVIEW.md` are the guardrails. A mistake here weakens the checking of every later change.
  - `docs/prompts/`, `docs/review_process.md` and `docs/phase_b_rulings.md` are the instructions an unattended agent follows: what to build, which rulings bind it, when to stop, and how its own work is reviewed. They sit under `docs/`, and they are not documentation. A change to them changes what every later run does, so Andres reads it. A new brief belongs in `docs/prompts/`. A brief saved anywhere else is still High, and the reviewer reports where it was saved as a finding.
  - `docs/mvp_plan_nov8.md` is High as a whole. Section 2 of the brief tells every run to read it first, its spec A1–A12 and decisions d15–d21 say what to build, and the flags table in its section 4 is report wording that the brief copies word for word.
  - Other files under `docs/` also guide an agent: `docs/open_questions.md` (its working rules), `docs/access/` (the terms of use for each source) and `docs/legs/` (earlier leg reports, which later runs read). They stay Low for now, because most legs write to them and raising them would make every leg High. A leg's own review covers what it wrote to `docs/open_questions.md` and `docs/access/`. Reviewers skip the text of `docs/legs/` reports (see "Skip these"), and the last review round checks the `## Human review` section against the diff instead. A pull request that changes a working rule or a terms-of-use finding outside a leg says so under "What a person should look at".
- **Medium** means the mistake stays inside the pipeline, where a test or a later layer can still catch it before it is shown. Loaders, staging views and Snowflake scripts are here. They can still leak a secret or spend money, which is why Python changes get a security pass.
- **Low** means nothing a contractor sees and nothing that runs in the pipeline can change. Docs, tests and comments are here, apart from the docs named under High.

One high-tier line outweighs fifty low-tier lines because harm comes from the riskiest thing a change touches, not from how much it touches.

## How to review

1. Read the pull request's stated intent and its leg report, or, for a pull request with no leg report, its Human review section and the template. Judge the change against that intent: does it solve the problem, does it fit the system, does it break something that worked?
2. Read the diff against the whole repo, not on its own. For a bug fix, look for the root cause.
3. Report findings. Every finding has:
   - **Evidence:** a file and a line, with the line quoted. Never a guess from a file or column name.
   - **A tag:** `Important` (would cause one of the failures above), `Nit` (worth fixing, never blocks), or `Pre-existing` (the problem was there before this change).
   - **The check that would catch it:** the test or count that fails when this is wrong.
4. Start the summary with a count: `3 findings: 1 Important, 2 Nit.` When there is nothing to fix, say exactly `0 findings: nothing to fix.`

## Limits

- At most 3 nits per review.
- No style opinions the rules do not cover. No praise. No restating the diff.
- Never repeat a finding already posted. When one bug has several instances, report the class once and list every instance.
- **Three rounds at most.** After the first round, review only the new diff.
- **The fix-only check (added Dec 2, 2026).** When the last allowed review round leaves fixes, one fresh reviewer reads only the diff of those fixes. The last allowed round is round three, and a review that Andres asks for after round three is treated the same way. The fixes are the commits made after that round, and the sentences of the Human review section that were changed after it, which no commit holds. The reviewer is one `reviewer` subagent with a fresh context. It is given the diff of those commits, each changed sentence of the section as it read before and as it reads now, and the findings they answer.
  - It may not raise new topics. It reports a problem only when a fix does not do what its finding asked, or when the lines a fix changed bring in a problem of their own. It may read other files to judge that, and it reports nothing about a line the fixes did not change.
  - If it finds no Important problem, the pull request goes on as normal.
  - If it finds an Important problem, the pull request stops for a rethink, and the finding goes to Andres as a decision. The author does not try another fix, because no reviewer would read it. The Human review section says in its first sentence that the pull request is stopped, and the finding is the first item under "The decisions that are yours".
  - The check runs once. A Nit it reports may still be fixed, and the pull request then says that no reviewer read that last fix.
  - Until Dec 2 this rule read "If Important findings remain after round three, stop and say the approach needs rethinking." In practice the author fixed round three's findings in a last commit that no reviewer read, as pull requests 30, 32 and 33 did, and the fix-only check is the reader that commit did not have.
- Every Important finding is answered: fixed, or closed with a one-line reason.

## Skip these

`data/`, `target/`, `logs/`, the contents of `tests/fixtures/`, and the text of `docs/legs/` reports. The one exception is section 6 of a High-tier leg report, which the author pastes into the reviewer's prompt for the check of the five questions (changed Dec 1, 2026). Check that a fixture has no person's name in it; don't review its rows.

## Questions every review answers

1. For each new test: what input would make it fail? If none, it is a finding.
2. Do loaded row counts equal the source's own totals, and is the command shown?
3. Does any model past staging carry a name column or a person's name?
4. Does every flag row trace to a CONFIRMED link, and carry `source_url`, `fetched_at` and a record identifier?
5. Do Duval rows past staging stay inside the type allowlist?
6. Does the diff add a secret, an email address, a phone number or a street address of a person?
7. Does any Snowflake statement alter or drop an existing object, or use a warehouse other than `datum_wh`?
8. Does anything touch a source's terms of use or the FCRA (Fair Credit Reporting Act)? Flag it. Don't decide it.

## The security pass

Run `/security-review` when `src/` changes. In the downloaders, look for: certificate checks switched off, a server key accepted without pinning, a secret printed or logged, a shell command built from input, and a file written outside `data/`.
