# Datum — Engineering Rules

One page each, to read before you decide something in that field: what Datum is for
(`docs/PRODUCT.md`), how it looks and speaks (`docs/DESIGN.md`), what it guards
against (`docs/SECURITY.md`). The long version is `docs/PROJECT_CONTEXT.md`. Rules
only here. If one of those pages disagrees with this file, `REVIEW.md` or an approved
decision, that page is wrong.
If a rule blocks the task, say so and stop. Don't route around one.

No output ever contains quiz questions, explain-backs or interview talking points
unless Andres asks for them in that session.

## 1. Code retrieves; the model adjudicates

Deterministic work is plain Python: URL construction, parsing, normalization,
fuzzy candidate scoring, dates, addresses. Anything a test can assert.

Model calls are for genuine ambiguity only, usually whether two candidates are
the same legal entity after the scorer fails to separate them. Say in the commit
what ambiguity it resolves that a rule cannot.

## 2. Business and public records only

Registries, court judgments, liens, UCC filings. Never personal credit on an
owner or guarantor — that's FCRA and we have no permissible purpose. Crossing
that line needs legal review first, not a code change.

Public ≠ scrapeable. Check terms of use before writing a retriever, quote the
clause in `docs/access/<source>.md`, respect robots.txt and rate limits.

Surface what the record says, never a conclusion about the business.

## 3. Every fact carries a source URL and a UTC fetch timestamp

Schema-level, not convention: a fact type constructible without both is a bug in
the type. The URL points at the specific record. Derived values carry their
inputs' provenance. No score without the underlying facts shown.

Resolution returns `CONFIRMED` / `AMBIGUOUS` / `NO_MATCH`. Never collapse it to a
boolean, never fill a gap with an inference. Track `wrong_match`.

## 4. Fixtures only. No network in tests.

The suite runs offline, no credentials. Parsers test against real responses
committed under `tests/fixtures/`, each recording its origin and capture date.
Refresh fixtures in their own commit. Don't mock what you can fixture.

## 5. One concern per commit, with its test

No refactor mixed with a behavior change, no fixture refresh mixed with a parser
fix. New logic arrives with its test. Find something unrelated mid-task — note
it, finish the current concern first.

## 6. Shared lists change once a day

`PROGRESS.md`, its `## Next` list and `docs/review_log.csv` change only in the
day's study-guide pull request. Every other pull request leaves them alone,
because stacks built at the same time collide there. In the Next list the most
urgent step stays first, each in one plain sentence under 70 characters, not
counting its number. The "Later:" line has no limit.

## 7. Check your own work before you call it done

While you work, run the tests for what you changed. Run `bash scripts/check.sh`
once at the end, and don't re-run what already passed. Then follow the verify
skill: use the changed part the way a contractor would, on a phone-sized page,
and put the proof on the pull request. After a merge, read the result of the
live check.

## 8. Who merges

Claude does, under the five conditions in `REVIEW.md`. Ask Andres before you
build anything on the owner's list, with your recommendation. Never merge around
a red check.

## Working with Andres

Andres gives goals and judges results, and reads code better than they write it.
Write in full sentences, lead with the answer, explain a technical term the first
time and recommend one option. When a task has no "done when", write one and
start. Offer the bigger version of an ask when there is one.

## Commands that prove work

Run these and show the output before claiming something works.

- Activate env: `source .venv/bin/activate`
- dbt, from `pipeline/`: `cd pipeline && dbt build --select <model>`
- Snowflake script: `snow sql -c datum -f snowflake/NN_name.sql`
- Every offline check at once: `bash scripts/check.sh`. One test file: `pytest tests/test_x.py`
- The live site: `python scripts/live_check.py` (GitHub runs it after every release)
- Secrets live in `.env`, `~/.dbt/profiles.yml`, `~/.snowflake/` and `*.p8` files. Never read them.
- Review and merging: `REVIEW.md`. Sizes, stacks and descriptions: `docs/review_process.md`.
