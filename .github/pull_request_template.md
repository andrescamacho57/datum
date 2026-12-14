<!-- This template is the whole body of the pull request. The rules are in docs/review_process.md, under "Size, stacks and the description". Write full sentences. The body is at most 450 words by `wc -w`, not counting the attribution lines at the end. It holds no "what is proven" prose and no round-by-round review history: those go in the leg report and docs/review_log.csv. Delete every comment as you fill its part in. -->

<!-- The title, which is not part of this body: it says what the pull request did, as an outcome, in under 10 words where possible and never more than 20 (Andres's rule of Dec 12, 2026). Example: "Extraction prompt v5 ships: top-five 709 to 752". It is a headline, so it need not be a full sentence. Count its words with `wc -w` before the pull request opens and again after any change to it, and give the planned title to the last review round with this body. -->

<!-- First, with no heading: the risk tier (Low, Medium or High, from the table in REVIEW.md), the file that set it and the depth of the AI review that ran. Then this pull request's place in its stack and the branch of the one that merges before it, or that it stands alone on main. If the fix-only check stopped this pull request, say so in the first sentence of that line. Directly under that line, write one sentence for each of these that applies, and nothing when none does: a stop, a terms-of-use or FCRA flag, a privacy finding, and a commit that no reviewer read. If the pull request is over 1,000 changed lines or 20 files, say in one sentence why it cannot be split. -->

## Problem

<!-- What was wrong or missing, and for whom. -->

## What changed

<!-- What this pull request does, in plain words. Not a list of files. -->

## Impact

<!-- What is different once this merges, for a contractor, for the pipeline or for a later run. Where the change moved a number, give the number before and the number after. -->

## Testing the automated checks do not run

<!-- What you ran that the checks on GitHub do not, such as a dbt build against Snowflake, a row count or a live check, each with its result in a sentence. The pasted output goes in the leg report, or, for a pull request that belongs to no leg, in its first comment, headed "Checks and not verified". If you ran nothing more, say so in one sentence. End with one line that links to the "Not verified" list in the leg report, which holds every unproven or untested item. A pull request that belongs to no leg says instead, in one line, that the list is in its first comment. -->

## How to revert

<!-- The one step that undoes this, and anything it leaves behind in Snowflake or Postgres (tables, stages, loaded files). -->

## Decisions that are yours

<!-- Three at most, each a genuine open decision with your recommendation. Delete this heading when no decision is open. -->
