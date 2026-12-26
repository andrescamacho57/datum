# Datum

**Risk and verification for small trade contractors.** Before a plumber, electrician
or roofer takes a job from a commercial client, Datum answers two questions from
the public record: *Is this a real, active company?* and *What's on the record
against it?* Every fact on a report names the official page it can be checked on and
the number of the record to look up there.

**Status (Dec 10, 2026):** pre-launch. The whole path works on one laptop: a
contractor types a note the way they would text it (`ferguson ac boynton beach`),
the app finds the company among Florida's 12,988,435 registered companies, and it
shows a report in which every fact carries its source and the time it was fetched.
The app is private, behind an access code, and has been shown to no contractor yet.
The launch goes ahead without a paid legal review, and a
lawyer's review comes later (decision d33 in `docs/decisions.json`).

**Scope (version one):** Florida, commercial clients only. Businesses only: no
consumer data, and never an owner's personal credit. That keeps Datum outside the
FCRA (the Fair Credit Reporting Act).

---

## What works today

| Piece | Where it stands |
|---|---|
| Company register (Sunbiz, the Florida Division of Corporations) | Loaded: 12,988,435 companies, active and inactive |
| Trade names (the state calls them fictitious names) | Loaded and linked: 477,635 rows, one per company per registration. The name search reads them |
| Federal tax liens (Sunbiz) | Loaded, linked to companies, shown on a report |
| Contractor licenses (DBPR, the Department of Business and Professional Regulation) | Loaded and linked. An inactive license is shown. Discipline cases are loaded and hidden |
| Duval County recorded documents (liens, judgments, tax warrants) | Loaded and linked. Hidden until the Clerk answers on its terms of use |
| Search by name | Works, typos and trade names included. 95 of every 100 searches finish within 666 milliseconds |
| Search by address | Works for a note that gives only a street address, or whose business name finds nobody |
| Report and web app | Works on the laptop, sized for a phone. Not hosted yet |

**How good is the search?** It is scored against a test set of notes whose right
answer was checked by hand on the state's website. Today that set has 14 cases: the
right company comes first in 11, it is among the first five in 13, and 2 put a wrong
company first. The goal after launch is 50 cases with the right company first in 90%
of them, and the launch itself is judged on two other counts (decisions d32 and d36),
so this number is published as it is, not as it should be. `python -m evals.run --backend postgres` prints it.

---

## Architecture

```mermaid
graph LR
    S1[Sunbiz bulk files<br/>companies, trade names,<br/>federal tax liens] --> DL
    S2[DBPR files<br/>licenses, discipline] --> DL
    S3[Duval County Clerk<br/>recorded documents] --> DL
    DL[Download and check<br/>src/datum/<br/>count every file, write a<br/>manifest row with the fetch time] --> RAW
    RAW[(Snowflake RAW<br/>the files, loaded<br/>before any cleaning)] -->|dbt| STG[Staging<br/>typed, named columns]
    STG -->|dbt| INT[Intermediate<br/>links: CONFIRMED /<br/>AMBIGUOUS / NO_MATCH]
    INT -->|dbt| MART[Marts<br/>company_search, company_flags,<br/>company_trade_names, ...]
    MART -->|export + load_postgres.py| PG[(Postgres<br/>what the app reads)]
    PG --> APP[FastAPI web app<br/>search, shortlist, report]
    NOTE[A contractor's typed note] -->|a small model reads it, twice if needed:<br/>pull out name, street, city| APP
```

**Read it left to right.** The state and the county publish files. Python code
fetches most of them, checks each one (for example, that its row count equals the
count the source wrote on its last line) and records when it was fetched. A person
downloads the rest: the company register in October 2026, before that code existed,
and any newer DBPR file, because DBPR's server answers programs with a bot check.
Snowflake holds the files in the raw layer before
any cleaning. dbt then builds three layers on top: staging gives every field a name
and a type, intermediate decides which company a lien or a license belongs to, and
the marts are the finished tables. The marts are copied to
Postgres, and the web app reads only Postgres.

**Where a model is used, and where it is not.** A small model reads the
typed note and pulls out the business name, the street and the city. When plain code
sees that a typed word went missing, or that nothing was found to search, the model
reads the note a second time, more carefully. Everything after that is plain code that
a test can check: the search, the order of the
results, the links between records, and every sentence on a report. No model writes
a fact, and the note itself is never logged or stored.

**Two databases, on purpose.** Snowflake is built for scanning millions of rows to
build tables. Postgres is built for finding one row fast. Builds run in Snowflake,
lookups run in Postgres (`docs/adr/0001-serving-layer.md`).

---

## The rules the code is held to

These are short because the full text is in `CLAUDE.md`.

- **Every fact carries a source address and a fetch time.** The `Fact` type in
  `src/datum/models.py` raises an error when either is missing, so a report cannot
  state something it cannot cite.
- **A link is CONFIRMED, AMBIGUOUS or NO_MATCH, never yes or no.** Only a CONFIRMED
  link reaches a report. When Datum cannot tell, it says so.
- **People stay out.** A person's name does not get past the staging layer. One
  test fails when a name column appears past staging, and another checks the
  saved test files for people's names.
- **The report says what the record says.** It draws no conclusion about the business.
- **Tests run offline.** They read real responses saved under `tests/fixtures/`, with
  no network and no credentials.

---

## Tool choices and tradeoffs

**Bulk files over scraping.** The state publishes the whole register as files for
this kind of use. Scraping its search website would be slower, fragile, and closer
to its limits on automated access. Each source's terms are quoted in `docs/access/`
before a downloader is written.

**Snowflake.** Storage and compute are billed apart, so keeping the data costs
almost nothing and compute is paid only while a query runs. The warehouse is the
smallest size, turns itself off after 60 idle seconds, and a resource monitor
suspends it at 10 credits a month.

**For the state's files, raw is one text column per line.** They are fixed-width, which means
each field sits at fixed character positions with no separators. Loading the whole
line untouched makes raw an exact record of what the state sent, and all parsing
happens in dbt, where it is in git and has tests. A parsing mistake is fixed by
editing a model, not by loading the file again. The DBPR and Duval files have
separators, so their raw tables have one text column per field.

**dbt (the Fusion engine).** SQL in files, built in dependency order, with tests.
Staging models are views and marts are tables.

**Postgres with a trigram index for search.** A trigram index finds text by its
three-letter pieces, which is what makes a misspelt name fast to find.

**Key-pair login** for dbt and the `snow` command-line tool. No password is in any
file, and the private key lives outside the repo.

---

## Testing and review

- **689 offline tests** (`pytest`), which run on every pull request together with a
  lint check and two tests of the agent guardrails (`.github/workflows/ci.yml`).
- **dbt tests** on the models, among them one that keeps hidden flags hidden and one
  that keeps people's names out of the marts.
- **The search evaluation** described above. Since late November a change to the
  search is kept only when no checked case gets worse than before it.
- **Every change goes through a pull request.** An AI reviewer with a
  fresh context reads it. Since Dec 24, 2026, on a one-week trial, the AI agent merges
  a change that passes five conditions, and Andres is asked first about six kinds of
  decisions. `REVIEW.md` has both lists and `docs/review_process.md` has the steps.
- **A check of the live site** after every release. GitHub types searches with known
  answers into it and opens an issue when one is wrong (`scripts/live_check.py`).

Most of the code is written by an AI coding agent (Claude Code) from the written
briefs in `docs/prompts/`, and reviewed by a second agent. Until Dec 24, 2026 Andres
reviewed the riskier changes too. The reports
of each build step are in `docs/legs/`.

---

## Running it

The data is not in the repo, and a full build needs a Snowflake account, the
downloaded source files and a local Postgres. The tests need none of these.

```bash
# 1. The tests. No network, no credentials.
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest

# 2. Snowflake objects: run the scripts in snowflake/ in number order, for example
snow sql -c datum -f snowflake/01_cost_guardrails.sql

# 3. Build and test the dbt models
cd pipeline && dbt build

# 4. Copy the marts to Postgres (after the export scripts, snowflake/23, 28, 29 and 31)
createdb datum_dev && psql datum_dev -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
python src/datum/load_postgres.py

# 5. Score the search, then start the app on this machine only
python -m evals.run --backend postgres
PYTHONPATH=src APP_ACCESS_CODE=<a throwaway code> uvicorn datum.web.app:app --host 127.0.0.1
```

Credentials live in `.env`, `~/.snowflake/` and `~/.dbt/profiles.yml`. None of them
is in the repo, and a hook keeps coding agents from reading them.

---

## Repository layout

```
datum/
├── README.md                 this file
├── CLAUDE.md, REVIEW.md      the engineering rules, and how a change is reviewed
├── PROGRESS.md               build log
├── CONCEPTS.md               glossary of what was learned along the way
├── SNOWFLAKE_REFERENCE.md, DBT_REFERENCE.md, UNIX_COMMANDS.md
├── snowflake/                Snowflake SQL, numbered in run order (01 to 26)
├── pipeline/                 the dbt project
│   ├── models/staging/       one view per source file
│   ├── models/intermediate/  links between records and companies
│   ├── models/marts/         the tables the app reads
│   ├── seeds/                the search test set, allowlists and maps
│   └── tests/
├── src/datum/                Python: downloaders, the Postgres loader, the search,
│   │                         the report, and every sentence a report can say (wording.py)
│   └── web/                  the FastAPI app, its templates and styles
├── evals/run.py              scores the search against the test set
├── tests/                    offline tests and their fixtures
├── docs/
│   ├── PROJECT_CONTEXT.md    the mission and the user
│   ├── access/               how each source is reached, and its terms of use
│   ├── prompts/              the briefs an unattended coding agent builds from
│   ├── legs/                 the report of each build step
│   ├── open_questions.md     decisions not yet made, the lawyer's among them
│   └── review_log.csv        one row per pull request
├── .claude/, .github/        agent guardrails and the checks GitHub runs
├── Dockerfile                the recipe for the web app's container image (not built yet)
└── data/                     downloaded files. Ignored by git, never committed
```

---

## Roadmap

Done: the company register, the test harness, federal tax liens, contractor
licenses, Duval County recordings, the links and flags, the Postgres search, the
report, the web app, search by address, and trade names.

Next, in order:

1. **The test set grows to 50 checked cases**, with the right company
   first in 90%. This is the goal after launch.
2. **A lawyer's review** of the questions in `docs/open_questions.md`, the draft
   terms and privacy pages included, which comes after the launch (decision d33).
3. **Hosting.** Until a contractor needs it, the app is served from the laptop
   (`docs/hosting_cloudflare_tunnel.md`, `docs/hosting_options.md`).
4. **Version 1.1:** county courts, UCC (Uniform Commercial Code) filings and federal
   bankruptcy.

---

## Known limitations

- **Pre-launch.** There are no users yet, paying or not.
- **The right company is not first in 3 of the 14 checked cases.** See "How good is the search?" above.
- **County records cover one county and are hidden.** Duval County's liens and
  judgments are linked and not shown, and so are license discipline cases.
- **Loads are run by hand.** Each source is downloaded and loaded on request, so the
  data is as fresh as the last load. A report says the date each source runs through.
- **A company's fetch time is an estimate** for the corporate register, and the
  tables say so.
- **"Not found" is not "does not exist."** DBPR leaves some licenses out of its
  files, and a business can trade under a name it never registered.
- **Not legal advice and not credit advice.** A report is sourced facts, framed as
  analysis. The contractor decides.
