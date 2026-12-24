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

The change sets the tier, not the author. A pull request takes the highest tier of any file it touches. When this table changes, the pull request that changes it lists, in its "Not verified" list, every open pull request whose tier rises under the new table (changed Dec 9, 2026; the description's "Risk and not tested" part, which held this for a few hours, was removed, and `docs/review_process.md` says where the list is), and each of those gets the review its new tier calls for before it merges.

| Tier | Paths | AI review | What Andres does |
|---|---|---|---|
| **High** | `pipeline/macros/`, `pipeline/models/intermediate/`, `pipeline/models/marts/`, `pipeline/seeds/` (allowlists and maps), `pipeline/dbt_project.yml`, `src/datum/report.py`, `.claude/`, `.github/`, `CLAUDE.md`, `REVIEW.md`, `docs/prompts/`, `docs/review_process.md`, `docs/phase_b_rulings.md`, `docs/mvp_plan_nov8.md`, any other file that is a brief for an unattended agent wherever it is saved, anything that decides `is_shown` or the wording on a report | Deep: three reviewers in parallel, then a verifier | Reads the pull request's description and the review findings, reads the diff, and merges when he is ready. No deck is built (changed Dec 11, 2026; from Dec 1 until then he read a review deck, the code slides included. For one day until Dec 2 he also had to get all five questions of a multiple-choice quiz right, and until Dec 1 he read the report and the diff, explained the change back and answered three questions) |
| **Medium** | `src/datum/` (other files), `snowflake/`, `pipeline/models/staging/`, `pipeline/tests/`, app code | Standard: one reviewer, plus a security pass when `src/` changed | Reads the pull request's description and the review findings, skims the diff. No deck is built (changed Dec 11, 2026; from Dec 1 until then he read a review deck where he now reads the description, and until Dec 1 he read the leg report) |
| **Low** | `docs/` (except the paths named under High), the study guide `*.md` files at the root, `tests/` (tests and fixtures only), comments | Quick: one pass | Nothing. The pull request merges once its checks are green |

A High pull request that changes only instructions (`docs/prompts/`, `docs/review_process.md`, `docs/phase_b_rulings.md`, `docs/mvp_plan_nov8.md`, `REVIEW.md`, `CLAUDE.md`, `.claude/`, `.github/`) has no links, data or tests for the usual three hunts to find. Its three reviewers hunt these instead of the three named in section 3 of `docs/prompts/florida_master.md`: a step an unattended agent cannot carry out without asking, or two rules that contradict each other; a guardrail made weaker without saying so (a stop condition, a privacy or cost limit, a review depth or a tier); and a stale fact, a wrong path or a file that does not exist.

### The review deck and open decisions (changed Dec 1, 2026, the questions removed on Dec 2, the video retired on Dec 9, and the deck stopped at every tier on Dec 11)

From Nov 18 to Dec 1, 2026 a High-tier change asked Andres to explain it back and to answer three open questions. On Dec 1 he replaced both with a review deck and a five-question multiple-choice quiz, and the same day he added a short narrated video beside the deck. On Dec 2 he removed the quiz, and the explain-back with it, at every tier. On Dec 9 he retired the video. On Dec 11 he stopped the deck: no review deck is built for any pull request for now, at any tier. At High tier he reads the description, the review findings and the diff and merges when he is ready, and nothing tests him first at any tier.

- **No deck, for now.** No review deck is built for any pull request, at any tier (changed Dec 11, 2026, by Andres). A review deck was a set of slides about one pull request, built in a chat in Andres's Datum project in Claude by the `datum-review-deck` skill. From Dec 1 to Dec 11, 2026 every High- or Medium-tier pull request got one, and earlier on Dec 11 he had first kept it for High tier only, a rule that never reached `main`. Decks may return later as study material for legs and architecture, and that would be a new decision of his: until he makes it, no agent, chat or skill builds a deck for a pull request, asks for one or waits for one. What a deck gave him now comes from the pull request itself: the description says what changed, why, what it affects and how it helped, with numbers before and after, the "Not verified" list says what is not proven, and the diff shows the changed code. Nobody makes a video of a pull request either (changed Dec 9, 2026; from Dec 1 until then a short narrated video was built beside each deck).
- **Open decisions.** A pull request asks Andres a question only when it is a genuine open decision, which is a choice that is his to make and that no file already settles (changed Dec 2, 2026). Each one comes with the author's recommendation, and the author writes it into `docs/open_questions.md` with the recommendation as its working rule. The pull request's description lists three at most, under "Decisions that are yours" (changed Dec 9, 2026; until then the `## Human review` section, which started every description, listed every one). If Andres does not answer it, the recommendation is followed, and the question stays in `docs/open_questions.md`, so he can still decide it later. One exception (added Dec 2, 2026, question Q65): when the fix-only check has stopped a pull request, the first decision under "Decisions that are yours" is never settled by its recommendation. The pull request waits for Andres's answer, and no agent applies a fix for that finding until he gives one. A recommendation never settles what a reviewer or an author is told to flag and not decide, which is anything that touches a source's terms of use or the FCRA (question 8 below).
- **Nothing that tests him.** No pull request or leg report asks Andres to prove that he understood the change (changed Dec 2, 2026). Until Dec 1 a leg report's section 6 held three open questions, which he answered after he explained the change back. From Dec 1 to Dec 2 a High-tier `## Human review` section, which is what started every description until Dec 9, 2026, ended with a part headed `## Five questions`, which held a multiple-choice quiz and a collapsed answer key, and the last review round checked that part in three steps, the first of which was a blind answer by a `blind-reviewer` subagent whose definition listed no tools. The questions, the key, that check and the subagent's definition were all removed on Dec 2.
- **What Andres does.** At High tier he reads the description and the review findings, reads the diff, and merges when he is ready (changed Dec 11, 2026; from Dec 1 until then he read a review deck, the code slides included, and the diff now stands where the code slides stood, which is the working rule of question Q97 in `docs/open_questions.md`). At Medium tier he reads the description and the review findings and skims the diff (changed Dec 11, 2026; from Dec 1 until then he read a deck). Low tier is unchanged: the pull request merges once its checks are green.

### Why each path is in its tier

The tier answers one question: if this change is wrong, how far does the mistake travel before anyone notices?

- **High** means the mistake reaches a contractor, or it changes the rules that catch mistakes or the instructions an unattended agent builds from.
  - `intermediate/`, `marts/`, `macros/` and `seeds/` are where records get linked to a company and turned into flags. A mistake here is how Datum would accuse the wrong company, or reassure someone about the right one.
  - `report.py`, `is_shown` and the report wording decide what a contractor actually reads.
  - `dbt_project.yml` changes how every model is built, so one line can change all of them.
  - `.claude/`, `.github/`, `CLAUDE.md` and `REVIEW.md` are the guardrails. A mistake here weakens the checking of every later change.
  - `docs/prompts/`, `docs/review_process.md` and `docs/phase_b_rulings.md` are the instructions an unattended agent follows: what to build, which rulings bind it, when to stop, and how its own work is reviewed. They sit under `docs/`, and they are not documentation. A change to them changes what every later run does, so Andres reads it. A new brief belongs in `docs/prompts/`. A brief saved anywhere else is still High, and the reviewer reports where it was saved as a finding.
  - `docs/mvp_plan_nov8.md` is High as a whole. Section 2 of the brief tells every run to read it first, its spec A1–A12 and decisions d15–d21 say what to build, and the flags table in its section 4 is report wording that the brief copies word for word.
  - Other files under `docs/` also guide an agent: `docs/open_questions.md` (its working rules), `docs/access/` (the terms of use for each source) and `docs/legs/` (earlier leg reports, which later runs read). They stay Low for now, because most legs write to them and raising them would make every leg High. A leg's own review covers what it wrote to `docs/open_questions.md` and `docs/access/`. Reviewers skip the text of `docs/legs/` reports (see "Skip these"), and the last review round checks the pull request's description against the diff instead. A pull request that changes a working rule outside a leg says so in its "Not verified" list, which for a pull request outside a leg is in its first comment. One that changes a terms-of-use finding outside a leg says so in its description, in one sentence under the line about the tier and the stack, because that is a terms-of-use flag.
- **Medium** means the mistake stays inside the pipeline, where a test or a later layer can still catch it before it is shown, or it is on the app's home page, which says nothing about any one company. Loaders, staging views and Snowflake scripts are here. They can still leak a secret or spend money, which is why Python changes get a security pass.
  - The app's home page took the place of the old static marketing page (decision d37 in `docs/decisions.json`), and so the rule for that page, which decision d34 had made for the folder `site/`, now covers the home page. Its own words are in `src/datum/web/site_text.py`, its search box and its disclaimer take theirs from `src/datum/wording.py`, and its layout is in `index.html`, `_form.html` and `base.html` under `src/datum/web/templates/`. A change to `wording.py` stays High, because that file also words the reports. The home page speaks to the public about Datum in general, and it says nothing about any one company, so a wrong sentence on it does not reach a contractor as a finding about a client, which is what High guards. It is Medium and not Low because a merge puts it in front of the public within minutes, and no test can tell whether a claim is true. A change is High, under the last item of the High row, when anything it adds or changes on the home page shows a sample report, quotes the wording of a flag or names a real company, the store of a gift card included. When a change touches the home page's words or any of its layout files, the reviewer checks every claim on the page against `docs/decisions.json`, the version-one scope and sources in `docs/PROJECT_CONTEXT.md`, and the rulings in `docs/phase_b_rulings.md`. The code counts too when it shows that the claim is true, and so does a working rule in `docs/open_questions.md` that was on `main` before the change. A comment, the old page and a mockup never do. The reviewer reports a claim that none of them supports as Important. The reviewer flags, without deciding, any wording near the FCRA (question 8 below) and any conclusion about a business (rule 2 of `CLAUDE.md`). A contact email address at datumriskservices.com on the page is not a privacy finding.
- **Low** means nothing a contractor sees and nothing that runs in the pipeline can change. Docs, tests and comments are here, apart from the docs named under High.

One high-tier line outweighs fifty low-tier lines because harm comes from the riskiest thing a change touches, not from how much it touches.

## How to review

1. Read the pull request's stated intent, which is its description, written to the template in `.github/pull_request_template.md`, and the leg report when its leg has one (changed Dec 9, 2026; until then the description started with a `## Human review` section). In a stack, which is a row of pull requests each built on the one below it, read the diff against the branch below, as `docs/review_process.md` describes. Judge the change against that intent: does it solve the problem, does it fit the system, does it break something that worked?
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
- **The fix-only check (added Dec 2, 2026).** When the last allowed review round leaves fixes, one fresh reviewer reads only the diff of those fixes. The last allowed round is round three, and a review that Andres asks for after round three is treated the same way. The fixes are the commits made after that round, and the sentences of the pull request's description that were changed after it, which no commit holds. The reviewer is one `reviewer` subagent with a fresh context. It is given the diff of those commits, each changed sentence of the description as it read before and as it reads now, and the findings they answer.
  - It may not raise new topics. It reports a problem only when a fix does not do what its finding asked, or when the lines a fix changed bring in a problem of their own. It may read other files to judge that, and it reports nothing about a line the fixes did not change.
  - If it finds no Important problem, the pull request goes on as normal.
  - If it finds an Important problem, the pull request stops for a rethink, and the finding goes to Andres as a decision. The author does not try another fix, because no reviewer would read it. The description says in its first sentence that the pull request is stopped, and the finding is the first item under "Decisions that are yours".
  - The check runs once. A Nit it reports may still be fixed, and the pull request then says that no reviewer read that last fix.
  - Until Dec 2 this rule read "If Important findings remain after round three, stop and say the approach needs rethinking." In practice the author fixed round three's findings in a last commit that no reviewer read, as pull requests 30, 32 and 33 did, and the fix-only check is the reader that commit did not have.
- Every Important finding is answered: fixed, or closed with a one-line reason.

## Skip these

`data/`, `target/`, `logs/`, the contents of `tests/fixtures/`, and the text of `docs/legs/` reports, with no exception (changed Dec 2, 2026; for the one day before that, section 6 of a High-tier leg report was an exception, because the author pasted it into a reviewer's prompt for the check of the quiz). Check that a fixture has no person's name in it; don't review its rows.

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
