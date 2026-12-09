Run unattended. Never ask a question or wait for approval. When something is unclear, take the reading that shows a contractor less and claims less, write the assumption in the leg report, and keep going.

Read first: CLAUDE.md, REVIEW.md, docs/review_process.md, all of docs/prompts/florida_master.md (its section 3 rules for git, writing, safety, cost, when to stop, review before the pull request, the Human review section and the leg report all apply), docs/phase_b_rulings.md, docs/access/sunbiz.md, docs/open_questions.md (above all Q54 and Q66 to Q69), and the leg reports in docs/legs/ for B0, B1, C1, C2, D1 and D3.

First commit: save this whole prompt, word for word, as docs/prompts/fictitious_names.md. Set each leg's risk tier from REVIEW.md.

WHY. On Dec 2 Andres searched "chic fil a durbin" and Datum offered the brand's head office, because the shop is run by a company whose registered name does not hold the brand (Q66). The state's fictitious-name register ties a trade name to the company that operates under it. Two legs, stacked: leg/f1-fictitious-names from origin/main, then leg/f2-search-trade-names from leg/f1-fictitious-names. One pull request per leg, each targeting main. Never merge.

PRIVACY RULES (binding, and the most cautious reading wins).
- A fictitious name's owner can be a person. A person's name, and any record whose only owner is a person, never leaves raw and staging: no intermediate model, mart, Postgres table, page, test fixture, leg report, pull request or commit message holds one.
- A trade name is linked to a company only when its owner is a registered company, by the linking rules of rulings R1 to R4 and R29 to R30 (match key and ZIP code, CONFIRMED, AMBIGUOUS or NO_MATCH). Only CONFIRMED links reach the marts. If the file carries the owner's document number, use it and say so.
- Counts only, never names, when describing owners in any report.

LEG F1. THE DATA (raw to a mart).
- Recon: fetch the quarterly fictitious-name files (ficdata and ficevt) and the daily fictitious files since the last quarterly snapshot from the state's SFTP server with its published public login, one connection, sequential, a short pause between files. Inspect line lengths and the record layout before any load, and write the layout and counts into docs/access/sunbiz.md under a new section. Never point anything at dos.sunbiz.org, whose robots file disallows all agents.
- Downloader in src/datum/ with tests and a fixture whose names are invented, writing fetch-manifest rows as ruling R23 requires.
- The next numbered Snowflake scripts for stage, raw tables and COPY. dbt staging models with tests (not_null and unique on the registration number, accepted values on status).
- An intermediate link model from trade name to company, with the same columns as the other link models, and a mart company_trade_names: document_number, trade_name, registration_number, status (active, cancelled, expired), filed date, expiration date, source_url (cite the search page and the number, ruling R9), fetched_at, fetched_at_is_approximate. Only CONFIRMED links, only business owners.
- Tests: the privacy rule above as a singular test (no column named like a person's name outside staging, and no mart row whose owner is not a company), relationships to company_search, and that every row traces to a CONFIRMED link.
- Done when the leg report holds: files fetched and rows loaded against each file's own count, link counts by status, how many trade names reach the mart, how many owners were persons and were kept out (a count), and the credits used.

LEG F2. THE SEARCH READS TRADE NAMES.
- Export company_trade_names to Postgres with the existing loader pattern (new table, swap in one transaction, row counts equal), with a trigram index.
- The name search also looks for the typed name among a company's ACTIVE trade names. A company found through a trade name joins the candidates; the match level keeps its rules (rule S4), and the evidence list gains one line, kept in src/datum/wording.py, saying the company is registered to trade under that name, with its registration number and its link.
- Gate: use the gate of rule S17 in docs/prompts/florida_master.md against main as it is when this leg starts. No checked case in pipeline/seeds/test_set.csv may get worse by rank or on the page. Report the draft cases by count only. Try "chic fil a durbin" on the real app as one of at most 5 live extraction calls, and report what came first and why.
- Speed: name search p95 under 1 second on the same 200 random names plus every checked case, with the stop rule of leg D3.
- Add an open question for anything this leg could not decide, with your recommendation.

COST. Snowflake: about 0.3 to 1 credit for leg F1 (estimate); stop after the current leg if the two legs pass 2 credits, and stop before building if fewer than 2 credits are left this month under the resource monitor. At most 5 live extraction calls. No new paid service or account.

REVIEW AND HAND-OFF. Review each leg as section 3 of the brief says for its tier, add its row to docs/review_log.csv, open its pull request with a "## Human review" section first, and never merge. Final message, in full sentences: each pull request's number, link, tier and findings (Important first), what "chic fil a durbin" now returns, the credits used, and everything not verified, marked 🟡 or 🔴.
