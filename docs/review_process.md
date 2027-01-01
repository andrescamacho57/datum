# How a change travels in Datum

`REVIEW.md` says who merges, what goes to Andres and what a reviewer looks for. This page holds the practical limits: size, stacks, titles and descriptions. It was cut from 6,186 words on Dec 24, 2026, and Git keeps the older rules and their reasons. Briefs under `docs/prompts/` that were written before that date still speak of risk tiers, of three reviewers, of a fix-only check and of a row in the review log for each pull request. Where any other file and these two pages differ on how a change is reviewed or merged, these two pages win. What a brief says about privacy, cost and when to stop still holds. The one exception is a stop because of review rounds or a fix-only check: there `REVIEW.md` decides, and that stop alone doesn't send the change to Andres.

## The steps

1. Write down what "done" means, and check whether the change is on the owner's list. If it is, ask first.
2. Build it with its tests. Run the tests of what you change as you go, and `bash scripts/check.sh` once at the end.
3. Use the changed part the way a contractor would (`.claude/skills/verify/SKILL.md`).
4. Give the diff, the title and the description to one fresh reviewer, at the depth that `REVIEW.md` calls for. Fix what it finds.
5. Open the pull request. Merge it when the five conditions hold.
6. Read the result of the live check. If it failed, revert first.
7. After a day with two or more site changes, test them together (`REVIEW.md`, "After a merge").

## Size

- One pull request does one thing.
- Aim for about 400 changed lines of logic, which is code that runs or decides something: Python under `src/`, SQL, dbt models and macros, page templates, scripts and hooks.
- Stop at 1,000 changed lines or 20 files. Everything counts except `tests/fixtures/` and `docs/legs/`. Measure with `git diff --shortstat <the branch below>...HEAD -- . ':(exclude)tests/fixtures' ':(exclude)docs/legs'`.
- When a larger one cannot be split, its description says why in one sentence.

## Stacks

A stack is a row of pull requests in which each one is built on the branch of the one below it.

- A new source is a stack, one layer each, from the bottom: the download, the raw load, the staging models, the link models, the mart. Tests travel with what they test.
- Every pull request of a stack targets `main`, and they merge from the bottom up. When a lower one changes, rebase the ones above it, push them with `git push --force-with-lease`, and have only the changed lines read again. Never force a push to `main`.
- A leg (one planned piece of work, built as one stack) ends with a closing pull request that holds its report, `docs/legs/<leg-name>.md`, and nothing else. The report's section 4 is headed "Not verified".
- When a pull request stops, the ones above it stop too. When it is dropped, close the ones that need it and rebase the others.
- A brief, which is a file under `docs/prompts/` that an agent builds from without supervision, travels alone.

## The title

It says what the change did, as an outcome, in under 10 words where possible and never more than 20: "Extraction prompt v5 ships: top-five 709 to 752".

## The description

The body is `.github/pull_request_template.md`, filled in, in full sentences and at most 450 words (`wc -w`, without the attribution lines).

- Explain a term we coined, such as "the gate" or "leg D4", the first time it appears.
- It says only what the diff or a check supports. The reviewer checks that, and a false sentence is fixed before the merge.
- It holds no history of the review. One line of the first comment, or of the leg report, says how many rounds the review took and how many Important findings and nits it had. The study-guide pull request copies that line into the review log.
- Name no person, street address or secret, and name a company only when it is one of the repo's own test cases. The repo is public.
- Commands with their output, and everything that is not verified, go in the leg report. Without a leg they go in the first comment, headed "Checks and not verified".

## Questions for Andres

- Ask only what is on the owner's list, once, with a recommendation. Wait for the answer, and go on with what doesn't depend on it.
- For any other open question, follow your recommendation and keep it in `docs/open_questions.md`, where Andres can still change it.
- Nothing asks Andres to prove that they understood a change: no quiz and no explain-back. No review decks or videos, unless they ask for one to study.

## What we measure

The day's study-guide pull request adds one row to `docs/review_log.csv` for each pull request that merged that day. Three columns changed their meaning on Dec 24, 2026. `risk_tier` holds `Owner` when the change was on the owner's list, `Careful` or `Everyday`. `tier_set_by` holds the item of the list, or the file that made the change careful. `human_depth` holds `none` when Claude merged it, and `answered` when Andres did or answered a question about it. Older rows keep their words.

Every Thursday the scorecard compares the week with the one before: changes that went live without Andres, review rounds per change, bugs Andres found first, changes taken back, hours lost to the usage limit, and conversations with contractors.

## When something slips through

Ask what the reviewer did not have in front of it. Then add the test, the live search in `scripts/live_searches.csv` or the question in `REVIEW.md` that would have caught it.
