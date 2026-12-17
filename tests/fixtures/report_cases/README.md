# Real report cases

Rows of real companies that pin a behavior Andres checked by hand. Unlike `tests/fixtures/report/`, whose companies are invented, each case here is a real company that Andres named, so a test can say "this report shows this" about a record anyone can look up.

| File | Rows | Origin | Captured |
|---|---|---|---|
| `company_search.csv` | 1 | E.M.R.O. CORPORATION, INC., document number P94000000900, read from the local Postgres copy (`datum_dev`) with `select ... from company_search where document_number = 'P94000000900'`. The street line and the zip code are left empty | Dec 17, 2026, during the rebase of pull request 87 (leg J1) |
| `company_trade_names.csv` | 1 | Its one row in `company_trade_names`: SINSATIONS, fictitious name registration G19000058120, read from the same copy after script 28 and `load_postgres.py --only-trade-names`. The mailing zip code is left empty | Dec 17, 2026 |

## Why this case

Andres asked on Dec 17, 2026 that the report for E.M.R.O. CORPORATION, INC. show "Also registered to trade under: SINSATIONS", citing registration G19000058120, and that a search for "sinsations" in Jacksonville find the company. The tests in `tests/test_report_builder.py`, `tests/test_web.py` and `tests/test_search.py` that name P94000000900 build both from these rows.

## What was left out, and why

- **The street line and zip code of the company's principal address.** A small company's principal address is often somebody's home, and the repo is public. The city stays, because the search case needs it.
- **The registration's mailing zip code**, for the same reason. Its mailing city stays.
- **Every owner of the registration.** The mart holds none: `company_trade_names` keeps only registrations whose owners are all companies, and this one names the company by its own document number (`linked_by_document_number` is True).

Everything else is the row as Postgres held it. A company's name, document number, status and filing date, and a trade name with its registration number, are business records (CLAUDE.md rule 2).

To refresh: read the two rows again with the queries above, leave out the same values, and commit the refresh on its own (CLAUDE.md rule 5).
