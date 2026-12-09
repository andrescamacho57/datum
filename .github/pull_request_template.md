<!-- This template is the whole body of the pull request. The rules are in docs/review_process.md, under "Size, stacks and the description". Write full sentences. The body is at most 450 words by `wc -w`, not counting the attribution lines at the end. It holds no "what is proven" prose and no round-by-round review history: those go in the leg report and docs/review_log.csv. Delete every comment as you fill its part in. -->

<!-- First, with no heading: the risk tier (Low, Medium or High, from the table in REVIEW.md) and the file that set it. Then this pull request's place in its stack and which pull request merges before it, or that it stands alone on main. If it is over 1,000 changed lines or 20 files, say in one sentence why it cannot be split. -->

## Problem

<!-- What was wrong or missing, and for whom. -->

## What changed

<!-- What this pull request does, in plain words. Not a list of files. -->

## Impact

<!-- What is different once this merges, for a contractor, for the pipeline or for a later run. Where the change moved a number, give the number before and the number after. -->

## Testing the automated checks do not run

<!-- What you ran that the checks on GitHub do not, such as a dbt build against Snowflake, a row count or a live check, each with its result in a sentence. The pasted output goes in the leg report. If you ran nothing more, say so in one sentence. -->

## Risk and not tested

<!-- Three items at most, chosen because they could change the decision to merge. End with a link to the "Not verified" list in the leg report, which holds every other unproven item. If nothing is unproven, say so in one sentence. -->

## How to revert

<!-- The one step that undoes this, and anything it leaves behind in Snowflake or Postgres (tables, stages, loaded files). -->

## Decisions that are yours

<!-- Three at most, each a genuine open decision with your recommendation. Delete this heading when no decision is open. -->
