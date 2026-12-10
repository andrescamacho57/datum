# Georgia master brief (ON HOLD as of Nov 11, 2026)

Don't run this yet. Florida goes first. Before using it, update section 3 with what the Florida legs taught us (read `docs/legs/`).

Kickoff line when it's time: `Read docs/prompts/georgia_master.md. Run the recon phase only.`

## 1. Goal

Find out whether Datum's Florida pipeline can be repeated for Georgia, and at what cost, before building anything. Approved scope says Florida only until 10 paying users, so this is a feasibility test of the method and of the model, not a product launch.

## 2. Keep it separate

- Work in its own folder and its own Snowflake schemas (`raw_ga`, staging and marts prefixed `ga_`). Never touch Florida tables, models, seeds or scripts.
- Same stack and rules as `docs/prompts/florida_master.md` section 3: comment every line, secrets off limits, businesses only, warehouse `datum_wh` only, stop conditions, review before the pull request, and the leg report format.
- Pull requests follow section 3 of that brief as well (changed Dec 9, 2026; until then the rule was a branch and a pull request per leg). These are its rules in short, and that brief has them in full.
    - One pull request does one thing. The target is about 400 changed lines of logic, and the hard stop is 1,000 changed lines or 20 files in total, not counting fixture data and leg reports. Over the stop, split the pull request before you open it, or say in one sentence in its description why it cannot be split.
    - A new source is built as a stack of pull requests, one layer each, which Andres merges from the bottom up: the download, the raw load, the staging models, the link models and the mart. A stack is a row of pull requests in which each branch starts from the branch below it. Tests and `.yml` files travel with the model they cover.
    - A new or changed file under `docs/prompts/` gets a pull request of its own, and the leg report and the rows for `docs/review_log.csv` go in a closing pull request of their own, on top of the stack.
    - The AI review of the whole stack is finished before any of its pull requests opens.
    - The body of every pull request is `.github/pull_request_template.md`, filled in, at most 450 words by `wc -w`, not counting the attribution lines. Its parts, in order, are a line about the tier and the stack, "Problem", "What changed", "Impact", "Testing the automated checks do not run", "How to revert" and "Decisions that are yours" (three at most, and only when there is one). It has no "Risk and not tested" part (changed later on Dec 9, 2026). Every unproven or untested item goes in the "Not verified" list of the leg report, and the description links to that list in one line. A stop, a terms-of-use or FCRA (Fair Credit Reporting Act) flag, a privacy finding and a commit that no reviewer read each get one sentence directly under the line about the tier and the stack.
    - The recon phase below writes documents only, so it is one pull request. It carries the recon summary and its own row for `docs/review_log.csv`, because there is no stack for a closing pull request to close.

## 3. Recon phase (the only phase defined so far)

For each source, find the official bulk channel and write `docs/access/ga-<source>.md` with: where the data is, format and layout, update cadence, cost, terms of use and robots rules, and whether it carries a company identifier, address and amounts.

Sources to check, in order:
1. Georgia Secretary of State, Corporations Division: business entity records
2. Georgia state contractor licensing board: license and discipline records
3. Federal tax liens and county liens: who records them in Georgia and whether any index is available in bulk
4. One pilot county's recorded-document index

Rules for recon:
- Read public pages only. No logins, no purchases, no automated downloading of record pages.
- If a source charges for bulk data, report the price and stop; don't buy.
- Label every claim verified (with the link) or assumed.

Done when: one summary, `docs/legs/ga-recon.md`, compares each Georgia source to its Florida equivalent (available in bulk? free? identifiers? effort to load?) and recommends go, wait or skip for each.

## 4. Later phases

Not written. Andres decides after reading the recon summary.
