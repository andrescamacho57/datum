---
name: verify
description: Check a finished Datum change the way a contractor would use it, and keep the proof. Use before opening a pull request, before saying that something works, and after a merge.
---

# Verify a change to Datum

Tests show that the code does what its author thought of. This shows what a contractor gets. The person to imagine stands in a truck with a phone, types what they remember of a client's name, and decides in a minute whether to take the job.

Do the parts that fit the change, and put the proof on the pull request under "Proof that it works".

## A page changed

1. Run `python scripts/preview_pages.py --label <name>`. It needs no key and no database, and takes about 45 seconds.
2. Open the pictures of the pages you changed under `data/screens/e1/<name>/`, on the phone width first, in the light and in the dark theme. Look at them. A list of files is not proof.
3. Ask: is the answer visible without scrolling? Does a sentence say something about a company that its record doesn't say? Does every fact have its link?
4. Compare with the same pages from `main`, and say what moved.

## The search changed

1. Type at least ten notes that the tests don't hold: real names from the register, some with a slip, some with a city, a ZIP code, "and" for "&", or a missing apostrophe. Names a test already holds only show what we knew.
2. Before the merge, use an app on this machine with a copy of the register (below). Compare each answer with the one from `main`, and look at every name whose place got worse, not only at the average.
3. After the merge, type two or three of them on https://datumriskservices.com. It allows 20 searches in 10 minutes, and the live check after a release uses its own allowance.

A copy of the register: `data/export/` is on Andres's Mac and in no cloud machine (486 MB zipped, git-ignored). With it in place, start a private Postgres, set `DATUM_PG_DSN`, and run `python -m datum.load_postgres` (about 16 minutes, 13 GB). To type notes without paying for the model, replace `datum.extract.extract_fields` with a function that returns the note as the business name, and post to `/search` with FastAPI's `TestClient`. That doesn't show how the model reads a note, nor the live speed: slow names take two to three times longer on the live site.

Without that copy, say on the pull request that the change was tried on the fixtures only.

## The pipeline changed

Compare the count of rows with the source's own total, open three records on the official site, and read the finished report of one company that has the new record and one that doesn't.

## A document, a rule or a script changed

Follow it as someone who has only that text. Run every command in it.

## After the merge

1. Every release starts the live check. Read it with `gh api "repos/andrescamacho57/datum/actions/runs?event=deployment_status&per_page=5"`. Wait for the run whose `head_sha` is your merge commit and whose conclusion is `success`, about three minutes after the merge. When a later merge replaced yours, read the run of that later merge. Then read the open issues, because the run itself stays green when a check fails.
2. When it opened an issue about this release, revert first and look for the cause second (`REVIEW.md`, "After a merge").
3. Did a person find something by typing it? Add it to `scripts/live_searches.csv` with the fix.

## After a day of site changes

`REVIEW.md` says what a site change is. When two or more merged on one day (Eastern time), whoever merges the last one tests them together, once its live check has passed and opened no issue. If another is about to merge that day, leave the test to that one. The rule starts with December 31, 2026. Before you merge a site change, look whether the last earlier day with two or more site changes has its "Joint test:" comment. If not, include that day's changes in a test after your merge, even if yours is the only change of its day.

1. List what merged: `gh api "repos/andrescamacho57/datum/pulls?state=closed&sort=updated&direction=desc&per_page=50" --jq '.[] | select(.merged_at) | [.merged_at, .number, .title] | @tsv'`. The times are UTC.
2. On the live site, at a phone's width, type five to ten notes that each pass through two or more of the changes. For at least two of them, go on from the list to the report and back.
3. Ask: do two parts of a page contradict each other? Is something said twice? Did one change hide or move what another one added?
4. Write a comment that starts with "Joint test:" on the day's last pull request with a site change, also when you catch up on an earlier day. It names the pull requests, what you typed and what you found, and it names no person and no company outside the repo's own test cases. Put one line in the day's message to Andres.
5. Fix a fault in a pull request of its own, reviewed like any other. When the site says something false about a company, that fix comes before other work.

## The proof

One line or one picture: what you typed or opened, what you expected, and what you saw. Say what you did not try. Name no person, and name a company only when it is one of the repo's own test cases, because the repo is public.
