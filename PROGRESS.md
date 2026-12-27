# Datum — Progress Tracker

**Owner:** Andres Camacho
**Build started:** 2026-10-12
**Current milestone:** getting version 0.1.0 ready to launch, estimated for Dec 28, 2026; the steps are under "## Next"
**Status (Dec 26, 2026):** live as a public beta, with local stores in the search and a sentence on what a company is. The app runs on Railway, a hosting service, at datumriskservices.com, and the www and app addresses open it too. Anyone can open it, with a Beta tag on every page and limits on searches

Approved decisions live in `docs/decisions.json` and `docs/phase_b_rulings.md` (the Agenda
dashboard was retired on Nov 12). This file is the build log: what got done, what I learned, what's next.

---

## The rules for this project

- **Workflow first.** Plain code for predictable steps, a model call only for close
  name matches, an agent only for long-tail lookups behind human review.
- **Simplest correct solution.** Add complexity only for a problem we actually have.
- **Inspect before loading.** Look at every new file on the laptop before spending
  warehouse credits on it.
- **The launch is judged on today's numbers** (decisions d32 and d36): the right company
  among the first five, and companies found in five tries. The goal after launch is 90%
  first place on the 50-name test set. Every report line links to its official record.

---

## Done

### Day 0 — 2026-10-12: Decisions synced, Snowflake set up, first file staged

**Docs**
- Project docs synced to the Oct 11 decisions: no interview gate on code, v1 source
  order (Sunbiz + DBPR, then one county's liens), stack, 90% accuracy bar, outreach
  = free report + $50 gift card, no trade-first choice

**Snowflake**
- Resource monitor `datum_monthly`: 10 credits/month, notify at 80%, suspend at 100%
- Warehouse `datum_wh`: X-Small, 60-second auto-suspend, owned by SYSADMIN
- Database `datum`, schema `raw`, file format `fixed_width`, stage `sunbiz_stage`,
  table `sunbiz_cor_daily (line, source_file, loaded_at)`

**Data**
- Downloaded `doc/cor/20261009c.txt` from the state's SFTP server: 1.1 MB, 834 records
- Inspected before loading: `wc -l` (834), `head -c 300`, line lengths with `awk`,
  raw bytes with `od -c` → every record is **1440 bytes = 1436 content + 4 NUL padding**
- Spot-checked field positions on 5 records (document number, status, filing type,
  officer title) against the state's published layout
- Uploaded to the stage through Snowsight (the `snow` CLI wasn't installed yet)

**Decision:** one Snowflake stage per Sunbiz file type

**Concepts learned:** fixed-width files and record layouts, SSH trust-on-first-use,
bytes vs characters, NUL padding, why tools disagree about a file's length

### Day 1 — 2026-10-13: Raw table loaded, repo on GitHub

- `COPY INTO` raw: **834 rows, every line 1440 characters** (Snowflake kept the NUL
  padding that macOS `awk` hid)
- Found `~/.config` owned by `root` (from a 2024 `sudo` install) — the reason the
  GitHub CLI could never save a login. Fixed with `chown`; login now persists
- Repo pushed to GitHub (private): `andrescamacho57/datum`

**Concepts learned:** file ownership and permissions, reading `ls -l`, `sudo`/`chown`,
git remotes, COPY idempotency

### Day 2 — 2026-10-20/21: dbt end to end — first slice done

- dbt project in `pipeline/` (dbt 2.0.8, Fusion engine), `datum` profile with
  key-pair auth (same key as credit-stream)
- `stg_sunbiz__cor` (view): cuts each line into named columns by position
- `entity_lookup` (table): well-formed rows only, one row per company, `name_key`
- 3 tests: `not_null` + `unique` on document_number, `accepted_values` on status
- First build failed twice — both my file errors: Jinja braces inside a SQL comment,
  and dbt 2.0 requiring test settings under `arguments:`. Fixed; **5/5 passed**
- Known-answer test: **DINATALE VENTURES LLC (L26000514010)** returned from the mart

**Concepts learned:** sources vs refs, the DAG, materializations (view vs table),
Jinja renders before SQL runs, QUALIFY + ROW_NUMBER for dedupe, normalization and
regex, boolean flag columns, DEV vs PROD environments

### Day 3 — 2026-10-22: Full Florida register loaded and verified

- Installed the Snowflake CLI (`snow`) with pipx. First attempt failed: Homebrew had
  just installed Python 3.15, too new for `pydantic-core` (no prebuilt wheel, and its
  Rust build tool supports ≤3.13). Fixed with `--python python3.12`
- `snow` connection `datum` (key-pair, SYSADMIN, DATUM_WH): test **OK**
- Downloaded `doc/quarterly/cor/cordata.zip`: 1.7 GB → 10 files, **18.7 GB**,
  **12,987,601 records**
- Inspected before loading: quarterly lines are **1442 bytes** (1440 + CRLF), vs 1441
  in the daily file (1440 + LF). No code change needed (`length(line) >= 1436` holds)
- Suspected a duplicate (`cordata6` and `cordata8`: same size, same line count) —
  **disproved with `md5`**. In a fixed-width file, same line count ⇒ same size, so
  it was one coincidence, not two
- Created stage `sunbiz_cor_quarterly_stage`
- Snowflake SQL reorganized into numbered scripts in `snowflake/`; study guide created
- `PUT` all 10 files: 18.7 GB → **1.80 GB gzipped** (~10:1). `cordata6`/`cordata8`:
  same raw size, different compressed size — a second proof they differ
- `COPY` into new table `raw.sunbiz_cor_quarterly`: **12,987,601 rows**, every
  per-file count matched size ÷ 1442 exactly
- Line length **1440**, not the 1441 I predicted — Snowflake strips `\r\n` as one line
  ending. Prediction disproved by the data; docs corrected
- **Status: I = 9,168,902 (71%), A = 3,818,699 (29%).** The "active data" snapshot
  includes inactive companies — the dissolved-client signal is there

**Decision:** separate raw table for the quarterly snapshot (raw = one table per source
kind; staging combines them)

- Deleted the 18.7 GB of `.txt` files (zip kept). Snapshot date from `unzip -l`: **2026-10-07**
- dbt: staging combines daily + quarterly (`union all`) with `source_kind` and
  `published_on`; mart orders "newest" by `published_on`, then `loaded_at` (fixes the
  load-time ordering bug). New `not_null` test on `published_on`
- `dbt build`: **6/6 passed** in 44s; `entity_lookup` = **13.0M companies**, `unique` holds
- Known-answer checks by exact document number (not name):
  - L26000514010 DINATALE VENTURES LLC → A, daily, 2026-10-09 ✅
  - P98000033661 FERGUSON AIR CONDITIONING & REFRIGERATION, INC. → A, DOMP,
    Boynton Beach, filed 1998-04-13, quarterly, 2026-10-07 ✅ (matches search.sunbiz.org)
- Mart mix: daily A 834 · quarterly A 3,818,699 · quarterly I 9,168,902

**Decisions:** separate raw table per Sunbiz file kind; combine in staging; "newest" =
the state's publish date. Snapshot date hardcoded until the January 2027 snapshot.

**Concepts learned:** union all vs union, known-answer tests by identity (ID, not name),
APFS disk percentages, compression ratios, predictions checked against data

---

### Day 4 — 2026-10-24/25: What a daily file actually is

- Anti-join of the Oct 9 daily file against the Oct 7 snapshot (`07_explore_daily_vs_quarterly.sql`):
  **all 834 daily records are new companies** — none existed in the snapshot
- So the daily corporate file = new registrations. Updates to existing companies
  (dissolutions!) come through the separate **events** file or the next quarterly →
  without events, status can be up to ~3 months stale
- The Oct 9 file holds filings dated Oct 1–8: the state processes with a lag
- `file_date` includes 21 records dated 2027-01-01 → it's often an effective date, not
  the filing date
- Designed the search flow: LLM extracts fields → plain-code normalization → SQL
  fuzzy match (`EDITDISTANCE`, `JAROWINKLER_SIMILARITY`) → LLM judges only close
  calls → user confirms

- Test set v0: 10 cases in `pipeline/seeds/test_set.csv` (dbt seed → `DEV_EVALS.TEST_SET`),
  two groups: `legal_name_variant` (8) and `real_world_reference` (2)
- **Baseline search** (`09_score_baseline_search.sql`: normalize input like `name_key`,
  top-1 `JAROWINKLER_SIMILARITY` over all 13M names): **6/10 = 60%**
  (legal-name variants 6/8 = 75%, real-world references 0/2)
- Misses: `ferguson ac…` → FERGUSON MORTGAGE (abbreviation); `kromah properties` →
  KROM PROPERTIES (close competitor name); Cinemark → CINEMAR, INC. (storefront ≠ legal
  entity); `the pool guy off race track rd` → a Central Florida pool company at **91**,
  a confident wrong answer
- Correct matches scored 91–96 and a wrong one scored 91: **similarity is not confidence**.
  No threshold separates right from wrong; we need more signals (location, margin to
  the runner-up) and a user confirmation step

**Concepts learned:** anti-join (LEFT JOIN + IS NULL), full snapshot vs delta,
processing lag, normalize both sides with the same function, dbt seeds, baselines,
Jaro-Winkler (prefix-weighted), similarity ≠ confidence, small eval sets swing 10% per case

### Day 5 — 2026-10-26/27: Search v1 with LLM extraction

- Recall@5 on the baseline (`10_score_baseline_recall_at_5.sql`): **8/10** — a shortlist
  rescues Kromah (#2) and Cinemark (#2). Hughes' top-1 "win" was a 91/91 tie: luck
- Suffix stripping computed offline first (Python Jaro-Winkler reproduced Snowflake's
  scores exactly): flips no test case → **not built**
- `src/datum/extract.py`: Claude API (Haiku) call per input with a forced tool schema →
  `{business_name, city, street, is_specific}` → `pipeline/seeds/extracted_inputs.csv`
- New `.venv` on Python 3.12 + `anthropic` SDK; API key in `~/.zshrc`, never in the repo.
  The SDK rejected `temperature` → repeatability comes from freezing outputs in the CSV
- Prompt v1 broke "really good beer" (→ "Beer") and invented city "Surfside"; prompt v2
  fixed the name. Stopped tuning after 2 rounds (tuning on the test set inflates it)
- **Search v1** (`11_score_search_v1.sql`: extracted name → Jaro-Winkler → city tie-break
  → fixed sort; vague notes → NEEDS_MORE_INFO):

  | | top-1 | recall@5 |
  |---|---|---|
  | v0 baseline | 6/10 | 8/10 |
  | **v1 extraction** | **6/10** | **9/10** |

  Gains: Ferguson (#1, AC → Air Conditioning), pool guy (correctly asks for more).
  Losses: Hughes (#4, HUGHES FINANCIAL GROUP outranks — city only breaks exact ties),
  really good beer (model called it vague → NEEDS_MORE_INFO)

**Next single change:** don't let `is_specific` alone skip the search, and give a city
match more weight than a tie-break. Re-score.

**Concepts learned:** structured output via forced tool use, REST API from Python (SDK),
component-level evaluation, teaching to the test, freezing model outputs, deterministic
tie-breaking, virtual environments and activation

### Day 6 — 2026-10-28: Search v2 tested, v1 kept

- `12_score_search_v2.sql`: retrieve top-20 candidates once, re-rank cheaply; tested two
  changes separately against v1 as the control

  | | top-1 | recall@5 | gained | lost |
  |---|---|---|---|---|
  | v1 (control) | 6/10 | 9/10 | — | — |
  | v2a: vague note still searched if an exact registered name exists | 6/10 | 9/10 | really good beer | pool guy → **POOL LLC** (confident wrong) |
  | v2b: v2a + city ranks first | 5/10 | 9/10 | — | Surfside (invented city promoted SURFSIDE TRUST) |

- Hughes is **genuinely ambiguous**: HUGHES FINANCIAL GROUP and HUGHES FINANCIAL PARTNERS
  are both in Ponte Vedra Beach. The note can't tell them apart → a shortlist case
- The invented city "Surfside" was harmless while city only broke ties, harmful once city
  got weight: upstream errors change cost when downstream rules change
- **Decision: keep v1.** Errors aren't equal: an unnecessary "can you add the city?" costs
  seconds; a confident wrong company costs trust (and maybe money). v1 makes the cheap
  error, v2a the expensive one
- At 10 cases each rule change flips ~1 case each way → stop tuning; grow the test set

**Concepts learned:** retrieve-then-rerank, asymmetric error costs, inherent ambiguity,
component interactions, when an eval set is too small to decide

**First end-to-end report** (`src/datum/report.py`): note → Claude extraction → top 5 from
Snowflake (Python driver, same `datum` key-pair connection) → confidence LEVEL + evidence
(Strong / Likely / Possible, no percentages until calibrated) → pick → one-page report saved
to `data/reports/` (git-ignored)
- `ferguson ac boynton beach` → #1 [Likely] FERGUSON AIR CONDITIONING & REFRIGERATION, INC.,
  "name is similar (91/100); city matches; ACTIVE" → report P98000033661 ✅
- Seen: other FERGUSON names also score 90–91 (Jaro-Winkler rewards the shared start), so
  the evidence level, not the score, separated the right one
- Mart now carries street address + ZIP (dbt build 8/8: 2 models, 2 seeds, 4 tests)
- Manual testing found three flaws, all fixed in `report.py`:
  - **No exit:** a vague note asked "add more" forever → now Enter/"idk" stops, max 3
    asks, and it ends with "I won't guess"
  - **Wrong company as fact:** picking #1 on an all-"Possible" Cinemark list produced a
    clean report on CINEMA WORKS (inactive since 1980) → a Possible pick now needs a
    deliberate `y` (Enter = No)
  - **Lost context:** every report now records how the company was identified (note,
    level, evidence, chosen by the user)
- Also seen: the model returns different fields for the same note on different runs
  ('Pool' / '<UNKNOWN>' / ''); the decision field `is_specific` stayed stable
- Parking lot: search by street (the model reliably extracts "Race Track Rd")

### Day 7 — 2026-11-04 to 11-06: Lien recon, Duval bulk feed, Claude Code harness

**Duval (county liens)**
- Phoned the Clerk; told to email public.info@duvalclerk.com. Sent the Chapter 119 request Nov 4, 2:13 PM
- **Clerk replied in 51 minutes: the full bulk recording index (every public recorded document), free, over their secure FTP server.** Accepted Nov 5 and asked for the layout, update frequency, terms of use and account requirements
- New decision d21 replaces d17: Duval liens come from the bulk feed, not hand collection

**Federal tax liens (Sunbiz)**
- Pulled the four quarterly files (snapshot **2026-10-03**) and the 2026-11-04 dailies; saved the official layout
- Every line is exactly its documented length: filings 82, debtors 206, events 135, secured 206 (+CRLF in quarterly, LF in daily)
- **20,444 liens, all active:** the quarterly filings file drops released liens. Releases arrive as `COR` events in the daily events file
- **No document number, no FEIN, no dollar amount** anywhere → linking to companies must use name + ZIP5 (d19)
- Debtors are businesses: 22,171 of 22,173 corporate; ~6,400 LLCs (LLC liens do land here). 28 old liens have impossible expiry years (2510, 9211)
- Written up in `docs/access/sunbiz_flr.md`
- My `wc`/`awk` loops skipped the quarterly files: zsh globs are case-sensitive, and `*.txt` doesn't match `FLRF.TXT`

**Secrets and tooling**
- `ANTHROPIC_API_KEY` moved from `~/.zshrc` to `~/datum/.env` (gitignored); `extract.py` loads it with python-dotenv
- Installed the Claude Code CLI (native installer); ruff and pytest into `.venv`

**Claude Code harness (built by Claude Code, reviewed here)**
- `CLAUDE.md`: "Commands that prove work" section
- Secrets locked: deny rules in `.claude/settings.json` + a PreToolUse hook that blocks any shell command mentioning `.env`, `profiles.yml`, `.snowflake` or `.p8` (13 test cases)
- Stop hook: `ruff check src` + `dbt parse` before Claude may finish. Proved `dbt parse` never connects by running it against a fake account (`invalid.invalid`): it succeeded
- `ruff.toml` pins lint rules to E4/E7/E9/F: ruff 0.17's default grew to 407 rules, including import-order style
- Prompts now live in `docs/prompts/` (pasting long prompts into the terminal was unreliable)

**Decisions:** d15 (MVP scope, launch-ready Nov 13), d16, d18, d19, d20, d21 approved; d17 replaced by d21.
Use the Claude Code VS Code panel by default; the terminal only for CLI-only features.

**Concepts learned:** hooks (PreToolUse, Stop), deny rules, guardrail vs boundary, pin tool defaults,
proving a negative with a fake profile, snapshot vs event files, case-sensitive globs, secrets in `.env`

### Day 8 — 2026-11-11 to 11-18: Phase A built by an agent, reviewed, and ruled on

**How the work changed.** From Nov 11 the build split in two: Fable 5.2 builds Florida in Claude Code from
`docs/prompts/florida_master.md`, one branch and pull request per leg; I review each leg and own the decisions,
matching rules, privacy calls and hand checks. Georgia is on hold.

**Phase A (built Nov 12, 1:38–8:56 AM, unattended; about 0.31 credits)**
- **A1 federal tax liens:** script 13, 4 raw tables, 4 staging views. 20,444 filings, 22,173 debtors, 97,256 events,
  20,448 secured parties; every line its documented length; all 29 daily releases join to the snapshot
- **A2 DBPR licenses:** script 14, `dbpr.py` (download, then validate before loading), 2 raw tables, 2 staging views.
  263,337 license rows and 6,457 discipline rows. The real key is occupation code + license number
- **A3 Duval County:** script 15, `duval.py` (SFTP download, then check each file against its `EOF` count), 4 raw
  tables, 4 staging views. 2,703 of 2,716 files loaded (3.6M rows); 13 set aside because a line break inside a
  legal description split one record across lines
- 49 dbt models and tests ran: 0 failures, 5 warnings, each explained in the leg reports (`docs/legs/`)

**Review and rulings (Nov 12–18)**
- Leg A1 check 2: the snapshot filter sits in the `ON` clause, not `WHERE`, or the check could never fail
- Measured which side of a Duval record is the debtor instead of assuming it: **TO = debtor, FRM = creditor**,
  the opposite of the grantor/grantee guess. Evidence table in `docs/phase_b_rulings.md`
- 26 rulings (R1–R26) settle every open question from the three legs; 24 questions parked in
  `docs/open_questions.md` for counsel, the sources, or after launch
- Phase B brief rewritten as four stacked legs (B0 close gaps, B1 links, B2 flags, B3 hand-check samples)

**Things that broke, and why**
- Snowflake trial expired Nov 15. Added a card and upgraded the same account (pay only for use; no rebuild needed)
- Moved the repo to `~/Work Streams/datum`. The virtual environment stores its own absolute path, so `pytest` and
  `pip` pointed at a folder that no longer existed. Fix: a symbolic link `~/datum` → the new location
- The A2 branch carried an early copy of `docs/decisions.json`, which conflicted with the newer one on `main`.
  Fixed by merging `main` into the branch and keeping `main`'s copy
- The repo is now public (for interviews). Scanned every branch and the full history: no secrets, no keys

**Concepts learned:** LEFT JOIN filters in `ON` vs `WHERE`, a check that can't fail proves nothing, allowlist vs
blocklist, verify a convention with the data, control totals (`EOF` trailers), add/add merge conflicts, stacked
branches, virtual environments aren't relocatable, symbolic links, on-demand billing

### Day 9 — 2026-11-18 to 11-19: Phase B built, a review process set up, and the first Deep review

**The short version.** Phase B is on `main` except for its last leg. The build agent wrote four legs on
Nov 18, and three of them are merged: B0 closed the gaps left by Phase A, B1 linked each record to a company,
and B2 turned the confirmed links into flags. This was also the day the project got a written review
process, and pull request 6 was the first change to go through all of it.

**What merged, in order**
- **Nov 18, pull request 4 (leg B0):** the Duval files that needed a line-break repair, the daily lien files,
  the fetch manifest (the record of when each source file was downloaded), `requirements.txt`, and a DBPR
  header check.
- **Nov 18, pull request 5 (leg B1):** the four link models. Each link is CONFIRMED, AMBIGUOUS or NO_MATCH.
- **Nov 19, pull request 8 (the review system):** `REVIEW.md`, the risk tiers, the `reviewer` helper agent on
  Opus, the automated checks on GitHub, and `docs/review_log.csv`. I read `REVIEW.md` and pointed out that it
  did not say why each path is in its tier, and that section was added before I merged.
- **Nov 19, pull request 6 (leg B2):** the `company_flags` table that a report will read. The leg report
  counts 24,465 flags on 12,295 companies, and 9,972 of those flags may be shown.

**The Deep review of pull request 6**
- **Round 1.** Three reviewers on Opus read the change separately, and a fourth tried to disprove what they
  found. Two Important findings survived, along with three nits and one problem that was older than the change.
  - A federal lien closed only when its release had a readable date. A release whose date could not be read
    left the lien open, which means a contractor would have seen a lien that had been paid off.
  - The DBPR flags cited a search page that no ruling allowed.
- **Two rulings answered it.** R27 says a DBPR flag cites the address DBPR itself documents, always with the
  license number. R28 says un-hiding a flag takes two reviewed edits, the switch and the test.
- **The fix run.** The build agent fixed each finding in its own commit with a test that fails on the old
  code: 16 commits, about 0.29 Snowflake credits. All 95,488 certificates of release in today's data have a
  readable date, so the lien bug was real but had shown nothing wrong yet.
- **Round 2.** One reviewer read only the fixes and found no Important finding and three nits. I read the three
  files that hold the decisions, explained the lien rule back, and merged.

**Pull request 7 (leg B3) is reviewed and still open.** It holds the two scripts that draw the samples for my
hand checks. Its review found one Important finding: script 19 still sends the DBPR rows to the old search
address, because the branch was written before R27. It gets fixed before I do the hand check.

**Things that went wrong, and what they taught**
- The Claude Code panel went quiet in the middle of the fix run and I said "fixed". It was not finished: it
  was waiting on its own `reviewer` helper agent, and it added 5 more commits afterwards. A run is finished
  when its last message says it pushed, not when the panel stops moving.
- Claude (in the chat) pushed the first 11 commits early because of that. No harm was done, because the later
  commits sat on top of the same history, but the lesson is the same one.
- A helper agent uses the model named in its own file under `.claude/agents/`. If the file names no model,
  the helper uses whatever model the main session is on.

**Still open from the review of pull request 6**
- The test that keeps people's names out of the marts skips the whole `ENTITY_LOOKUP` table. It should skip
  only the two columns that hold registered business names.
- A lien closed by a release with an unreadable date needs its own sentence in the report. I approved this
  wording: "A certificate of release is on file. Its filing date could not be read from the state's file."
- Question Q25 in `docs/open_questions.md`: a garnishee (for example a bank ordered to hand over a debtor's
  money) sits on the same side of a Duval judgment as the debtor. It must be settled before Duval flags are shown.

**Concepts learned:** risk tiers set by the files a change touches, fresh-context review, the
builder-and-critic loop, deciding on whether a record exists and not on one of its values, a test that reads
the same switch as the code it tests, `is distinct from`, `count_if`, a full ordering for `row_number()`

---

### Day 10 — 2026-11-20 to 11-23: stricter link rules merged, Phase C started and stopped at a speed check

**The short version.** Three pull requests merged on Nov 20, the build agent ran Phase C overnight, and it
stopped where the brief told it to: the search works and misses its speed target. Most of these four days
went into understanding what was built and into making reviews something a person can actually do.

**What merged on Nov 20**
- **Pull request 13 (leg C0):** rulings R29 and R30 made the linking rule stricter. 625 links moved from
  CONFIRMED to AMBIGUOUS and none moved the other way.
- **Pull request 10:** the secrets guardrail, after a Deep review.
- **Pull request 14:** the full Phase C brief, in four legs, with ten working rules (W1 to W10).

**Phase C, run unattended on the night of Nov 20**
- **Leg C1 (pull request 15, merged Nov 24):** the four tables the app reads. Every check passed.
- **Leg C2 (pull request 16, open):** the Postgres copy and the search. The copy matches Snowflake row for
  row, and the search scored at least as well as Snowflake on the 10-case test set. Its speed missed: a p95
  of 1,229 milliseconds against a target of 1,000. The agent recorded the numbers and stopped.
- **Legs C3 and C4:** not started.

**What went wrong, and what changed because of it**
- Something checked out `main` in `~/datum` during the run, and four commits landed on local `main`. Nothing
  was pushed. The rule now: no git command that changes the checkout while an agent is working in a folder.
- I merged pull requests 13 and 10 before the explain-back the High tier asks for. I answered the three
  questions for 13 afterward and had one of them backwards (what R30 uses its looser key for).
- The leg reports were too long for me to review. Pull request 17 makes every pull request start with a
  Human review section of at most 250 words.
- On Nov 24, pull request 19 moved the briefs, the review process, the rulings and the plan, which an
  unattended agent builds from, to High tier.
- On Nov 24 I decided the study guide follows credit-stream again: `INTERVIEW_ANSWERS.md` is to become
  private, and the other files stay public. A separate change takes it out of git.
- The `datum-dev` API key was due to expire on Nov 26. I made a new one and put it in `.env`.

**Decisions**
- Keep the 1-second p95 target and try a narrow search table. Revisit if the narrow table also misses.
- Stay on API keys for local work. Revisit identity federation when the app is deployed.

**Concepts added to `CONCEPTS.md`:** where a session runs, API keys and rotation, environment variables,
fetch and pull, one folder one branch, percentiles, the complement rule, trigram indexes, OLAP and OLTP,
vertical partitioning, near-namesakes, the Human review section, where instructions live, risk tiers for agent instructions, and where context lives.

---

### Day 11 — 2026-11-24 to 12-10: the search, the report and the web app, then trade names

**The short version.** Phases C, D, E and F merged. A contractor's typed note now leads to a company and
to a report on a web page, on my Mac. The name search reads trade names, and the review process got
lighter twice. This entry was written on Dec 10 from the leg reports in `docs/legs/` and from
`docs/review_log.csv`, to catch the log up. Each leg's own report has the detail.

**What merged**
- **Nov 24, Phase C, legs C1 to C3 (pull requests 15, 16 and 21).** The four tables the app reads, the
  Postgres copy with its search, and the `Fact` type with the report. A `Fact` cannot be built without a
  source address and a fetch time in UTC (Coordinated Universal Time).
- **Nov 25, leg C4 (pull request 22).** The web app: FastAPI, private behind an access code, and sized for
  a phone. The typed note goes to the extraction step and nowhere else.
- **Nov 26, legs D1 and D2 (pull requests 25 and 26).** Leg D1 built the search by address and two test
  cases from the restaurant I tried on Nov 24. Leg D2 made a report open with a plain summary, and the
  shortlist marks an inactive company beside its name.
- **Dec 1, legs D3 and D4 (pull requests 29 and 30).** The name search finds the restaurant I tried on
  Nov 24 (`v pizza orlando`), and the search by address is finished: it no longer needs the suite number.
- **Dec 3, legs E1 and E2 (pull requests 36 and 37).** The app has its own design, taken from the public
  site, and it has a Dockerfile, which is the recipe for a container image. No image was built, and
  nothing is hosted.
- **Dec 9, legs F1 and F2 (pull requests 38 and 39).** The state's fictitious-name register is loaded and
  linked (477,635 rows in the mart `company_trade_names`), and the name search looks among a company's
  active trade names as well as registered names.
- **Dec 9, pull request 42.** Checked case 14, `chick-fil-a bartram park`, joined the test set.

**Where the numbers stand on Dec 10**
- The test set has 14 checked cases. The right company is first in 11 and among the first five in 13,
  and 2 put a wrong company first.
- The name search's p95, the time that 95 of every 100 searches beat, is 666 milliseconds against a
  target of 1 second.
- 689 offline tests pass.

**What changed in how the work is reviewed**
- Dec 1: every High- or Medium-tier pull request gets a review deck, which is a set of slides about that
  one pull request.
- Dec 2: no quiz and no explain-back at any tier. I read the deck and merge when I am ready. A fix made
  after the last review round is read by one fresh reviewer (the fix-only check).
- Dec 9: one pull request does one thing, a new source is built as a stack of small pull requests, every
  description follows one template, and the review video is retired.

**Decisions**
- No paid host for now (question Q72, answered Dec 3). A Cloudflare Tunnel serves the app from the Mac
  when I want it on my phone, and Railway Pro comes when a contractor needs the app while the Mac is
  asleep.
- A fictitious-name registration's own county, city and zip code will reach the search (question Q88,
  answered Dec 9). Pull request 43 holds the brief for that leg, F3.
- `INTERVIEW_ANSWERS.md` is removed from the repo's files, as decided on Nov 24, in the same pull
  request as this entry. New interview answers go only in the private Datum Study Guide. Earlier commits
  still hold the old file, because the history is not rewritten.

### Day 12 — 2026-12-15 to 12-16: the launch link check passed, and the app is live

- **Dec 15, the launch link check.** The check passed with 29 links right, none wrong and 1 unsure. It
  covered 15 federal tax liens and 15 DBPR (Department of Business and Professional Regulation) licenses,
  on 30 different companies, none of them among the 20 checked on Nov 19.
- **How it was done.** Claude drew the sample from the shown flags in `data/export/company_flags` with a
  fixed seed, and compared the state's raw lien debtor file and DBPR license file with the company
  register in `data/export/company_search`. No state website was used for the liens, because
  dos.sunbiz.org bars automated agents in its robots file. Andres accepted it as the launch check the
  same day.
- **The unsure link.** It is license CCC1326789, which is linked on its name alone, because DBPR's file
  and DBPR's own lookup page give no address for it. That page was read for this one license on Dec 15,
  and this entry does not record who read it.
- **Five lien links** agree on name and ZIP code while the lien gives a PO box or another street.
- **The file** is `evals/link_sample_30.csv` on Andres's Mac, and it is not in git.
- **Dec 16, the restart.** Pull requests 69 and 70 merged, and the app on the Mac was restarted on
  current `main` (commit `a8577fe`). It is live at app.datumriskservices.com, through a Cloudflare Tunnel
  from the Mac, behind Cloudflare Access and the access code.
- **Dec 16, every search failed until a second restart.** The restarts of Dec 15 and Dec 16 checked
  `/healthz` (200) and `/` (401) and never a search. Both answer without the extraction step, so nobody
  saw that every search answered "The search is unavailable right now". The log held two lines, both
  "the extraction step failed: AuthenticationError". The cause was the start, not the code: the terminal
  that started the app already held an `ANTHROPIC_API_KEY`, which the Claude API rejects, and the app used
  it in place of the key in the secrets file. The app was started again without that variable, and
  `scripts/smoke_search.sh` now checks `/healthz` and one extraction after every restart
  (`docs/hosting_cloudflare_tunnel.md`, step 6).
- **Dec 16, the test of 25 lookups.** Claude ran a test of 25 lookups in the live app on Dec 16, 2026. Of the 25,
  19 gave a sensible answer and six were dead ends, and the test put all six down to the reading of the note.
  The reading is the extraction step, the one call to the Claude API (application programming interface) in a
  search, which turns a note into a business name, a place and a street. A check outside the app the same day
  found that five of the six are the reading and that the sixth is the order of the candidates. This entry
  records no check of five reports, so that step stays on the Next list.
- **Dec 16, the launch estimate moved.** The launch estimate moved from Dec 17 to Dec 18, 2026. The scope did
  not change.
- **Dec 16, two answers.** Andres answered questions Q111 and Q112 in `docs/open_questions.md`: a script under
  `scripts/` that only checks or previews is Low tier, and the app's code stays as it is and the app is started
  with `env -u ANTHROPIC_API_KEY` from any shell that holds another key. Question Q113 is new: closed companies
  often stand above the active one on a shortlist, and nothing was changed.
- **Dec 16, the note-reading fix went live.** Andres approved pull request 74, the fix for how the app reads a
  note, and an agent merged it at his instruction on the evening of Dec 16, 2026, Eastern time. The app was
  then restarted on commit `fb2a02c`. The process it replaced had started at 14:26 Eastern that day, before
  pull request 72 merged at 14:46, so it had not loaded commit `72db718`, where the checkout stood. Nothing
  under `src/` differs between `a8577fe` and `72db718`, so the code it ran was that of `a8577fe`. The 958
  offline tests passed before the restart. After it `/healthz` answered 200, `/` answered 401, `scripts/smoke_search.sh` passed and the
  Cloudflare Tunnel's process was not touched. Andres accepted question Q115 as it stands for the launch and
  will decide it later. No lookup in the live app was repeated after the restart, so this entry does not say
  that the five dead ends now give an answer.
- **Added on Dec 23: both open checks passed late on Dec 16.** After this entry was written, Claude repeated
  the five dead-end lookups in the live app, and each one gave a list of companies. It also compared five
  reports with the state's raw files, and nothing disagreed.

### Day 13 — 2026-12-17: leg H1, the web app gets the approved home page and one look

- **What it is.** Andres approved a mockup of Datum's home page on Dec 17, 2026, in the look it calls
  "calm". Leg H1 builds that page into the web app at `/`, with the real search box in its hero, and
  gives the shortlist and the report the same look. The report is `docs/legs/h1-public-site.md`.
- **How it was built.** A stack of six pull requests: the mockup as a reference, the shared look, the
  home page, the scroll motion, the shortlist and report, and the leg report. Every page was drawn in
  Chrome at 390 and 1,280 pixels, in the light and the dark theme.
- **What did not change.** No sentence of a finding or a flag, no search or report code, the access
  lock, the policy header and `site/`. Nothing was deployed, and the app still runs commit `fb2a02c`.
- **What the review found.** Eleven Important problems in the five build pull requests, all fixed. Nine were
  sentences that said something the code or the mockup does not bear out: for one, a report shows a
  contractor license only when it is inactive. The other two were gaps in code and tests.
- **One thing to look at first.** One example name inside the mockup file is a real registered company's,
  and a second is a legal ending away from another's (question Q122). The file is committed as approved,
  and the recommendation is to swap the names.
- **Yours to decide.** The About Datum paragraph and "free while Datum is in development" are drafts
  (questions Q118 and Q119), and three more questions are open (Q117, Q120 and Q121).
- **Not built.** The terms of use and the privacy policy. The footer names neither.

### Day 13, later — 2026-12-17: leg I1, an active company stands before an inactive one of equal strength

- **What it is.** Andres answered question Q113: between candidates that match a typed name equally or
  nearly equally, the active company comes first, and status never outranks a clearly stronger name
  match. The rule is `active_before_inactive()` in `src/datum/search.py`, and "nearly equally" is 2 points
  of the 100-point similarity. The report is `docs/legs/i1-active-first.md`.
- **The numbers.** On the 1,000 held-out notes the right company is in the first five for 764, from 761,
  and first for 645, from 624. The panel still finds 99 of 100 companies. All 14 checked cases are first,
  from 12.
- **What it did not fix.** The two lookups Andres named. One has five inactive companies with the exact
  name and no active one (question Q125), and the other is a one-letter miss, which is not a tie (Q114).
- **What the numbers cannot show.** Every expected company in the notes is active, so they cannot count a
  dissolved client moved down by an active namesake.

### Day 13, later — 2026-12-17: leg J1, a report shows the names its company trades under

- **What it is.** Near the top of a report, "Also registered to trade under:" lists the active trade
  names whose registration names the company by its own document number, each linked to the state's
  search with its registration number. The report is `docs/legs/j1-report-trade-names.md`.
- **The numbers.** 353,815 companies gain at least one trade name, 477,127 names in all. 20 links were
  sampled by hand and all 20 hold.
- **What it does not do yet.** The sentence for a company with none, and taking "Fictitious names" off
  "Not checked", wait for the lawyer's answer to question Q89 (question Q128).
- **Before the app runs it.** Script 28 and a load of the trade names, or every report fails. Both ran
  on Dec 17, 2026, after the rebase on pull request 86: 477,635 rows, as Snowflake counts them.

### Day 14 — 2026-12-18: trade names near the top, a license line, and an outage the health check missed

- **The short version.** Sixteen pull requests merged, numbers 97 to 112. A search by a company's trade name
  finds the company more often. A shortlist card and a report now say which contractor license names a
  company, and both show its street address. Each pull request's description has the detail.
- **Trade names (pull request 99).** The search first sorts the companies it finds into groups, by whether a
  name holds every typed word and whether the city matches. A company registered to trade under the typed
  name, or under a name within 2 of 100 similarity points of it, now stands near the top of its group. The
  right company is among the first five for 783 of the 1,000 test notes, up from 764, and it is first for 654,
  up from 645. Two other measures held. In a separate test, 99 of 100 companies are still found within five
  tries, and the right company is still first in all 14 cases checked by hand.
- **The license line (leg K1, pull requests 101 to 104).** Under the words "Licensed as", a card shows one
  current, active contractor license that names the company, and a report lists every one. The licenses come
  from DBPR (the Department of Business and Professional Regulation), and 41,313 companies gain the line. The
  leg report is `docs/legs/k1-licensed-as.md`.
- **The card and the head of a report (pull requests 98, 100, 106, 109, 111 and 112).** Both show the matched
  trade name in a small label under the company's name, and both show a street address that opens in Google
  Maps. On a card, the source line of a trade name now links to the registration's own page on the state's
  site, and the reasons for the match are folded closed. An address line with a care-of mark such as C/O, or
  with no digit, is not shown in those two places. A line that passes can still hold a name, and the report's
  record row and an address-search card still print the line whole.
- **The home page (pull request 105).** The three cards under "What Datum checks" carry line icons in place of
  letters. The license card's old sentence said that a report does not list an active license, which leg K1
  had just made false, and so the sentence was rewritten.
- **The license flag (pull request 107).** The rule behind the inactive-license flag read only one of DBPR's
  two status fields, and so a license on probation or suspended could come out as plain "inactive". The rule
  now reads both. No report changed, because all 24 flagged licenses have "current" in the other field.
- **The outage.** Visitors reached the Mac through a Cloudflare Tunnel, a connection the Mac opened outward.
  After pull request 107 merged, the app was restarted with a command that left out one setting,
  `APP_ALLOW_OTHER_MACHINES=yes`. The health check, which asks whether the app answers, and the smoke check,
  which also tries the step that reads a note, both passed, because both ask from the Mac itself. Every
  visitor who came through the tunnel got a 403, which is the answer for "not allowed". Andres found it by
  opening the site, and a restart with the setting fixed it the same afternoon. Pull request 108 recorded it
  and put an automatic check of the restart command on the Next list.
- **What the outage taught.** A health check has to ask the way a visitor does. A plain request from the Mac
  was let in while everyone else was shut out. A request that carries a visitor's address, as the tunnel's
  requests did, shows the fault even when it is sent from the Mac.
- **A source that refused (pull request 97).** The state's download host now answers programs with a bot
  check. Nothing was built to get around it, and so the restaurant and alcohol licenses were not added. Andres
  will download DBPR's files by hand (question Q138).
- **An idea parked (pull request 110).** Question Q149 holds the idea of using a Google Maps listing as a hint
  that a company is the right one. Andres decided to look at it again after the launch.
- **The rehearsal for Railway.** Railway is the hosting service that decision d37 chose to run the app in
  place of the Mac. A full load of the app's six tables into Postgres on the Mac took about 12 minutes, and
  every row count matched Snowflake's.
- **Late on Dec 17, after that day's entries.** Pull requests 91 to 96 merged. Four of them, 92 to 95,
  prepared the public beta of decision d37: a Beta tag on every page, limits on searches, draft terms and
  privacy pages, and a guide for deploying on Railway.
- **Answers.** Andres's answers to questions Q79, Q138 to Q145 and Q147 are in `docs/open_questions.md`. One
  part of Q147 stays open, which is whether a plain link to Google Maps is within Google's terms.

### Day 14, later — 2026-12-19: the app's data loads on Railway

- **What it is.** Andres began the guide, `docs/deploy_railway.md`, late on Dec 18, with a hard spending limit
  first and then a Postgres database. Railway had put the database in Amsterdam, and it was moved to the
  eastern United States while it was still empty, because moving it after the load would be slow.
- **The first load stopped with "No space left on device".** The disk was fine. Postgres had split one large
  check among helper processes, which pass data to each other through a small area of shared memory. The check
  asked for 134 MB of it, and [Railway gives 64 MB](https://docs.railway.com/databases/postgresql) unless a
  setting is changed.
- **The fix.** Two settings now tell Postgres to use no helpers: `max_parallel_workers_per_gather = 0` for
  queries and `max_parallel_maintenance_workers = 0` for building indexes
  ([Postgres manual](https://www.postgresql.org/docs/current/runtime-config-resource.html)). Railway also has
  a variable that raises the 64 MB, and it was left alone, because Railway warned that a database whose
  variables are changed by hand loses its support.
- **The tradeoff.** A very large query or an index build now runs in one process, and so it takes longer.
- **The result.** The second load finished that evening, and every count matched Snowflake's, 12,988,435
  companies included. The database's public address was then removed, and so the database can no longer be
  reached from the internet.
- **What it taught.** Read the whole error. It said "no space", and it also said which space had run out: a
  "shared memory segment".
- **What comes next for matching.** That evening Andres chose two next steps. The search will first learn to
  forgive a one-letter typo (question Q114). After that, a model call that picks among the closest companies
  will be tested, which the approved scope already allows for close name matches.

### Day 15 — 2026-12-23: the app moves from the Mac to Railway, and the first survey comes in

- **The short version.** The app at app.datumriskservices.com now runs on Railway and not on Andres's Mac, and
  anyone can open it without an access code. That is the public beta of decision d37. The first contractor
  survey came in the same day.
- **The first run, about 1:26 AM Eastern.** Railway keeps a change "staged" until someone presses Deploy, and
  these changes had never been deployed. Once Deploy was pressed, the app was built and then stopped itself,
  because it had no access code and nothing told it to be public. Rule W8 asks for that: a forgotten setting
  has to lock the app and not open it. With its settings in place the app answered the health check, opened
  with no sign-in box, and put the right company first in both test searches. This was on a test address from
  Railway, which was removed after the checks.
- **The certificate.** Andres then pointed app.datumriskservices.com at Railway, and browsers showed a
  certificate error until the afternoon, because Railway's first try to get the certificate had failed. The
  DNS records were right. The likely cause, which nobody has proved, is that the try ran before the DNS change
  had spread. Andres approved one retry, which got the certificate within a minute at about 2:55 PM, and the
  same checks passed on the real address.
- **The old road is closed.** Andres approved step 8 of `docs/deploy_railway.md`, and it was finished by about
  4:00 PM. The Cloudflare Access lock, which was the sign-in page in front of the app, was deleted. The tunnel
  and the Mac's own copy of the app were stopped, and the tunnel was then deleted in Cloudflare. The site
  still opened, and a search and a report still worked, and so the Mac can be switched off without closing the
  app.
- **What this changes.** A merge is now a release. Railway deploys every merge to `main` once GitHub's checks
  pass. It did so by itself for pull requests 114, 115, 116, 118 and 119, each within two minutes of the
  merge. It uses the settings it has stored, and so nobody types a restart command that could leave one out.
  Each deploy also starts both search limits again from zero, because the app counts them in memory
  (`src/datum/web/limits.py`).
- **The main address.** In the evening Andres approved the last move too. Pull request 120 was merged first, so
  that search engines may list the app's home, terms and privacy pages, and never a search or a report. At
  7:25 PM datumriskservices.com was pointed at Railway. It was offline for about five minutes, until Railway had
  its certificate, and since then it opens the app. The older static page, which was kept under `site/`, was then
  taken out of the repo. www.datumriskservices.com had no DNS record, and so it showed an error. Andres approved
  adding one, and since about 8:20 PM it opens the app too. Andres also approved deleting the static page's
  project at Cloudflare, which was done at 8:37 PM and cannot be undone. That project held three versions of the
  page. Each was compared with this repo first, and all three are in its history, byte for byte.
- **Ten timed searches.** Step 6 of the guide asks for them. The notes came from the checked test set, and all ten
  put the right company first, in 1.3 to 4.7 seconds with the model call included. The guide says to give the
  database more memory when a search takes over a second. A note that never reaches the database took about 3
  seconds too, and so most of the wait seems to be the model reading the note. The memory was left as it is for
  now, and having the app log the time of each part is on the Next list.
- **What is left of the move.** Step 11 checks the cost after a day. Step 10 ended with `REVIEW.md`, whose rule for
  the old page now covers the app's home page. The guide still read as a plan that nobody had run, and pull
  request 176 corrected it on Dec 24.
- **The first survey.** A contractor answered all six questions of the 3-minute survey, and the $10 gift card
  promised for it went out the same afternoon. The answers stay out of this file, because the repo is public.
  No contractor has agreed to a research call yet.
- **The first misses in the live beta.** Andres tried the app that afternoon, and three searches fell short. A
  store typed by its shopping center's name and street address was not found. The records Datum holds do not have
  that address, and so a search by address would not have found it either. A name typed with "and" was missed
  where the company is registered with "&". The right name did find the company, and the card showed only its
  headquarters. The fix for "and" was built that evening, as pull request 127.
- **The gift cards.** Andres decided that both cards are from Home Depot, the $10 one for the survey and the $50
  one for a call. The survey card is also no longer limited to the first 50 answers (decision d38). Pull request
  121 changed the app's page, the outreach scripts and the tests that evening.
- **Which model builds.** Andres decided that Opus 5.6 builds Datum in place of Fable 5.2. The rule behind it is
  always to use the best model, and to let benchmarks decide when that is not clear. Pull requests 122 and 126
  wrote the rule and a dated history of each choice into `docs/model_policy.md`. Pull request 123 took the
  model's name out of the Florida brief. Pull request 124 put the model and its effort level, which is how much
  it thinks before it answers, into `.claude/settings.json`. So a new Claude Code session that starts in the
  repo's top folder uses them, in the terminal and in the VS Code panel.
- **The documents.** Pull request 113 shortened the project instructions, and pull request 114 brought older
  documents in step with the launch rule (decisions d32 and d36). Pull requests 115 and 116 did the same for
  the Florida brief, the file Claude Code builds from, and for the MVP plan, the plan for the first version,
  and Andres merged both that afternoon. Pull request 118 took out the tracking of plan usage, which is how
  much of the weekly Claude plan is used, and pull request 119 brought it back a few minutes later, when
  Andres decided to keep it.
- **The study notes.** `CONCEPTS.md` gains two sections, one on the basic website words and one on what HTML,
  CSS and JavaScript each do.
- **The Next list.** The launch estimate is now Dec 25, 2026, and four steps were added. The automatic check
  of the Mac's restart command moves to "Later", because the Mac no longer serves the app.

### Day 15, later — 2026-12-24, just after midnight: a typed "and" finds "&", and three answers on the search

- **Two merges.** Andres said yes to pull requests 127 and 128, and Railway had each one live within two minutes
  of its merge. The name typed with "and" on Dec 23, a bookstore chain's with an extra s, was then searched again
  in the live app, and it listed five companies of the chain. The other two searches that fell short need the
  addresses of stores first (question Q154), and so repeating them comes after that step.
- **Pull request 127.** A name typed with "and" now also finds a company registered with "&", and the other way
  round. The launch numbers did not move: the right company is among the first five for 783 of the 1,000 test
  notes, and 99 of 100 companies are found in five tries. Names with either of the two are slower. On the test
  machine, 95 of 100 such searches finish within 1.4 seconds, where it was 0.7.
- **Pull request 128.** The rule in `REVIEW.md` that has a reviewer check every claim on the public page still
  pointed at the old static page. It now covers the app's home page.
- **Three answers from Andres.** "And" and "&" will count as the same word when companies are put in order
  (question Q152). When a name finds nobody, the app will search the address that was typed (question Q153).
  Among names that fit, a company with exactly the typed ZIP code will come first (question Q105). None of the
  three is in the app yet. The pull requests that build them will also mark the questions as answered.
- **The study notes.** `CONCEPTS.md` gains five sections, on two spellings of one name, what a saved test set
  cannot show, mutation testing, slowly changing dimensions, and `robots.txt` against `noindex`. It also corrects
  a sentence that said hooks always run. `UNIX_COMMANDS.md` gains the flags that choose a model for one session.

### Day 16 — 2026-12-24: stores get a company, reports get five corrections, and Claude starts to merge

- **The short version.** Three rules made the search better in the morning. In the evening five false or
  misleading report lines were corrected. In between, Andres started a one-week trial in which Claude merges
  finished work by itself.
- **The search, in the morning (pull requests 138 to 141).** A company with exactly the typed ZIP code now stands
  first among names that fit. "And" and "&" count as one word. When a name finds nobody, the search goes on to
  the typed address. For 1,558 searches of a brand with a ZIP code, a company that registered the brand there
  came first 1,512 times, up from 129. Those searches were made from the same records the rule reads, so they
  don't show how a contractor types.
- **JOES and JOE'S (pull request 171, decision d41).** They count as one word. Of 1,860 names from the register
  that hold such a word, the right company came first for 1,781, up from 1,433.
- **A search stops after 20 seconds (pull request 159).** Postgres then stops the question it is on, and the page
  says so.
- **The stores (pull requests 131 to 136, 148 to 156, 169 and 170).** The state's company records hold a head
  office and not the places where a company does business. Two public records do: the list of food store permits
  and the business property tax roll. Legs N1 and N2, two stages of the build, download both, tie each store to
  its company, and show it. On a test copy, 400 stores typed as a name and a ZIP code put the right company first
  392 times, up from 271.
- **The nightly refresh (decision d39).** Andres approved one program that will refresh every source each night.
  Its first step merged that morning: each state list is stored under its own date, and a lien that the newest
  list leaves out is closed (pull requests 142 to 147).
- **DBPR's files.** DBPR is the state office that licenses contractors, and its server refuses programs, so
  Andres downloads its files by hand (question Q138). The unused download command is gone (pull request 160). A
  file saved in one folder on the Mac is now checked, dated and uploaded by itself (pull requests 161 and 167).
- **The state's file server.** A small program on Railway asks each publisher for its newest file names (pull
  requests 164 and 168). Three publishers answered it. The server that holds the company, lien and trade name
  lists let it in and then hung up.
- **How changes go live (decision d40).** Until Dec 31, 9 PM Eastern, Claude merges a finished change when five
  conditions hold (`REVIEW.md`). Andres is asked first about six kinds of decisions. After every release GitHub
  runs 23 checks on the live site and opens an issue when one fails (pull requests 162 and 163). Three short
  pages, `docs/PRODUCT.md`, `docs/DESIGN.md` and `docs/SECURITY.md`, say what Datum is for, how it looks and what
  it guards against (pull request 165).
- **Smaller changes that day.** The header and the landscape fill the window (pull request 130). A closed lien
  leaves the count of flags and is named beside it (pull requests 157 and 158). 2,573 names show their real
  apostrophe (pull request 174). A report lists the company's stores (pull request 177).
- **What a day on Railway costs.** The first full day used $0.31, about $9 a month, and the plan's $20 covers it.
  The model that reads the notes cost $0.11 for the first 514 searches, about $0.0002 each. Pull request 176 made
  `docs/deploy_railway.md` say what was really done.
- **The bug hunt (decision d43).** Reports were worked out again from the state's own files, and five kinds of
  line misled. For example, 245 liens past their expiration date still counted as open, and some licenses stood
  on the wrong company. Andres said yes to all five corrections (pull requests 179, 181 and 182). A sixth fault
  needed no answer: from 7 PM on, a report carried tomorrow's date (pull request 178).
- **The pages, at night.** A search that fits one company shows that one alone (decision d42). The Back button
  returns to the list (d44). A card shows its source and one short reason (d45). A report opens with four facts
  (d46). A card says when the typed street may be another one (d47), and has a button that opens the report
  (d48).
- **What it taught.** The first correction of the deploy guide missed two settings of the live app. A guide has
  to be compared with the settings page itself.

### Day 17 — 2026-12-25: the stores go live, and a misspelled name finds its company

- **The short version.** Local stores are in the live search since about 2:30 PM Eastern. By the evening the
  right company stood first for 943 of 1,000 test notes that give a name and a place, up from 853.
- **The load.** Andres loaded the finished tables from the Mac into the live database in about 45 minutes. The
  table of stores holds 500,535 records, and 371,754 of them name a company. A store on two lists has two
  records, so this is not a count of stores. The corrections of decision d43 that needed new data went live with
  it. Repeated on the live site that day, the searches that had fallen short on Dec 23 put the right company
  first.
- **Who checks the links.** Andres no longer checks links by hand (question Q157). ChatGPT got 30 links between a
  store and its company, with 9 wrong ones mixed in. It called all 9 wrong. Of the 30 it called 23 right. For the
  other 7 the official records support the link, but for 3 of them nothing on the web confirms the company at
  that address. Thirty links say little about a rare mistake.
- **A release was taken back.** At 3:05 AM three sentences about what a page leaves out went live (pull request
  192, decision d49). The live check then failed on the search "realy good beer", and pull request 194 took them
  back nine minutes later. The cause was older: the model that reads a note took that name for a description in
  about half of the tries. The sentences came back the same night (pull request 195).
- **The lasting fix (pull request 197, decision d50).** When a note is read as a description and still holds a
  name, the page keeps its question and lists the companies that go by that name.
- **Trade names that run out on Dec 31 (pull request 202, decision d51).** 60,084 of them would have left the
  search on Jan 1, renewed ones included, because Datum learns of a renewal only from the state's January list.
  They stay, with a note that gives the date.
- **The new last step of the search (pull requests 205 to 208, decision d53).** Andres's goal is the right
  company in first place for 90% of reasonable searches. The search now looks for similar names in the typed
  place, and adds up how well name and place agree. On two sets of 1,000 test notes the right company came first
  943 and 937 times, up from 853 and 850. An earlier version had been scored on both sets, so they are no longer
  new to it. An invented name with a city lists somebody more often than before, 15 of 20 tries, up from 10.
- **Stores near the typed ZIP code (pull request 210, decision d54).** When nobody in the typed place has a name
  like the typed one, the search also looks in the ZIP codes within 25 miles. For 164 misspelled chains without a
  store in the typed ZIP code, the right or a local company came first 82 times, up from 67. The two sets of
  1,000 notes gave the same scores as before.
- **How fast it is (pull requests 209, 211 and 212).** A search's answer now says how long the model and the
  database each took. Andres's goal was an average under 2 seconds, and it was reached that night. On the live
  site 18 searches took 1.4 seconds on average, and 6 had taken 3.2 before. The database's slow questions are
  asked side by side, and the model thinks less while its instructions are longer. On 4,000 test notes the right
  company came first 3,642 times, and it was 3,607 before.
- **Smaller changes.** A typed suite puts the store in that unit first (pull request 201). The search box says
  that a city or a ZIP code helps (pull request 196). The guide for loading the live database matches the load of
  that day (pull request 203).
- **The review rule (pull request 204, decision d52).** Review rounds alone no longer bring a change to Andres.
  After three rounds the author steps back, tries once more in another way, or drops the change.
- **The study notes.** `CONCEPTS.md` gains a section on ETL, ELT and reverse ETL, because Andres asked why the
  load into the app's database isn't plain ETL.

### Day 18 — 2026-12-26: a card says what a company is, and asks when it can't know which store is meant

- **The short version.** A card and a report now say in one sentence what a company is. A search understands a
  road typed behind a name, and Datum asks when a note names two businesses or a ZIP code holds several stores of
  a chain.
- **What a company is (pull requests 219, 223, 229 and 230, decision d60).** For example: "This company trades as
  Sinsations. The county tax record lists it as a bar or nightclub." The words come from the county's code for
  the kind of business, from contractor licenses or from the brand's other stores, and no model writes them.
  About 124,000 active companies get a sentence. ChatGPT found 83 of 90 new companies on the web, and the
  sentence fit 78 of them. Andres loaded the new stores table from the Mac that afternoon.
- **The terms (pull request 225, decision d61).** A line under every Search button says that whoever searches
  agrees to the terms. No lawyer has read it yet (question Q132).
- **The right store on the page (pull request 218, decision d56).** Of 500 chain stores typed as brand and
  address, 130 cards named another store under "Trades as". Now none does, and the report begins with the store
  that was typed.
- **A wrong ZIP code (pull request 221, decision d58).** The report now warns about it, as the list did: in 397
  of 400 searches with a wrong ZIP code, and in none of 400 with the right one. A warning for a wrong suite was
  built two ways and dropped, because each doubted some right suites.
- **Two businesses in one note (pull request 224, decision d62).** When a note names a company to bill and
  another one at the job site, the page asks which one to check. In three readings of 40 invented notes the model
  had every field right 118 of 120 times.
- **Three rules for stores (pull requests 226 to 228).** A road typed behind a name picks the store on it
  (decision d63), and so the right company comes first for 60 of 70 such notes, up from 37. When several stores
  in the typed ZIP code fit, the card asks which one is meant (d64). Of companies that share one registration of
  a trade name, the one with the nearest shop leads (d65). The full test ran on Andres's Mac with all the stores
  loaded, and none of its 4,927 saved searches got worse. Outside the road notes, the right company came first
  for 4,274 of 4,703.
- **A microphone came and went (pull requests 217, 220 and 222).** It went live at midday. On Andres's iPhone it
  heard almost nothing, and Apple's browser engine has an open fault that fits. It was taken off the same
  afternoon (decision d59). The idea of a small chat is kept as question Q168.
- **The rules.** Claude keeps merging finished changes, with no end date (pull request 214, decision d55).
  Scheduled tasks run at medium effort (pull request 213). The food department's disclaimer page waits for the
  lawyer (pull request 215).
- **What it taught.** The full test showed that the first form of the nearest-shop rule made 6 searches worse and
  1 better, and so it never went live. On the next form the reviews found a fault of another kind. A review reads
  the code, and the full test replays thousands of saved searches. Each finds faults that the other can miss.
- **The study notes.** `CONCEPTS.md` gains three sections, on how the search got faster, on effort against
  instructions, and on a ranking step with fitted weights.

---

## Next

Dates are targets, not deadlines. When work slips, the dates move and the scope stays. The launch
estimate is Dec 28, 2026. It was Dec 25 until Andres asked for local stores in the search first.

1. Correct the home page claims listed in pull request 130.
2. Compare five reports with their official pages by hand.
3. Read the five test visits, then stop them (docs/refresh_railway.md).
4. Speed up chains with many registrations, such as Publix.
5. Load the state's January lien and trade name lists (decision d51).
6. Say on the card why a lien closed when its release has no date.
7. Give the nightly refresh its own tables and its own login.
8. Build the program that refreshes every source (decision d39).
9. Publish the finished tables from Railway, in one swap.
10. Switch on the nightly refresh and its alarm, after a second yes.
11. Show a closed company as closed within days (the events file).
12. Check one-word names with a typo and no place typed (question Q114).
13. Test a model call that picks among the closest companies.
14. Rank a trade name above an exact name, with a card sentence.
15. Settle Q161 and Q162, on when one company is shown alone.
16. Copy seven DBPR license type names into the seed by hand.
17. Answer question Q125 on a shortlist of inactive exact names.
18. Say in the app design brief that a shortlist has a rule group.
19. Say in both app briefs and the MVP plan which pages may be listed.
20. Read dotted legal endings such as P.A. and L.L.P. in a name search.
21. Load a newer DBPR construction file before Aug 31, 2027.
22. Tag version 0.1.0; refresh README.md and docs/PROJECT_CONTEXT.md.
23. Check the 11 new draft cases and grow the test set toward 50.
24. Keep customer outreach running beside the build.
25. Decide whether a report or address card may print a care-of name.
26. Revisit question Q145 with the lawyer review.
27. Keep the secrets hook on in sessions started in a subfolder.
28. Google Maps listing as a confirmation hint (after launch).

Later: a lawyer's review of the questions under "Needs a lawyer before launch", which is no longer a launch
step because on Dec 10, 2026 Andres decided the MVP needs no paid legal review; and an automatic check of
the Mac's restart command, its tunnel setting included, if the Mac serves the app again.

---

## Parking Lot (deliberately not doing yet)

- **Hook test gap:** `tests/hooks/test_offline_checks.sh` runs without `ruff.toml`, so nothing proves
  unsorted imports pass. Fix: link `ruff.toml` into the temp project, add an unsorted-imports case
- **Harness extras deferred:** skills (teach-mode, new-snowflake-script, close-out), CLAUDE.local.md,
  pre-push hook protecting `main`
- `FLRreadme.txt` (2013) on the Sunbiz server: not pulled yet
- **Automate the loads in Python.** The downloaders exist (`src/datum/sunbiz_fic.py`, `dbpr.py`,
  `duval.py`). Running them on a schedule and loading without a person does not
- **REST API ingestion where a source actually offers one:** CourtListener (federal
  bankruptcy, v1.1), Trellis (courts, v1.1, paid). Interview feedback asked for API
  ingestion; don't force it where bulk files are the better path
- PROD environment (when the app is hosted)

---

## Open Questions

The open questions live in `docs/open_questions.md`, numbered, each with the working rule that is
followed until it is answered. The list below is from October and early November 2026. It is kept as
it was written, and nobody has checked on Dec 10 which of its questions the later legs answered.

- Does a federal lien `COD` (certificate of discharge) clear the lien, or release specific property only?
- Exact per-record Sunbiz URL for a federal lien (for report citations)
- Duval bulk feed: layout, update frequency, terms of use (asked Nov 5)

- **Events file recon** (`doc/cor/events/yyyymmddce.txt`): needed to catch dissolutions
  between quarterly snapshots. Before launch.

- What does the date at positions 473–480 mean? (Some values are future dates —
  likely an effective date, not the filing date)
- ~~Does the quarterly snapshot include inactive companies?~~ **Yes:** 9.17M inactive vs
  3.82M active (2026-10-22)
- How does each report line link to the official record? (Sunbiz detail URLs need a
  GUID that isn't in the bulk file)
- Snowflake trial ends ~Nov 15 — upgrade decision
- The website shows statuses beyond A/I (`NAME HS`, `CROSS RF`, `INACT`, `InActive`).
  What do they mean, and where do they live in the bulk files?
- City casing is inconsistent (`Boynton Beach` vs `PALM BEACH GARDENS`) — normalize
  before matching on address
