-- 28_export_report_trade_names.sql: copy the two marts a report's trade names read out of Snowflake, beside the four marts of script 23 (leg J1).

-- Why: leg J1 makes a report list the names its company is registered to trade under. The report shows a
-- trade name only when the registration names the company by its document number, so company_trade_names
-- gained a thirteenth column, linked_by_document_number. And the report must never say that no registration
-- lists a company when one does that it does not show, so a sixth mart, company_trade_names_not_shown,
-- counts those registrations per company. The app reads both from Postgres (decision d18), so both are exported.
--
-- THIS SCRIPT TAKES SCRIPT 27'S PLACE, from leg J1 on. Script 27 is left as it is, as every numbered script is,
-- and it must not be run for a load any more: it writes twelve columns, and the loader's header check now
-- expects thirteen, so a file unloaded by script 27 is refused before anything is loaded.
--
-- What leaves Snowflake:
--   company_trade_names            every row: one per company per registration, each on a CONFIRMED link. The
--                                  thirteen columns are written out below, and no others. No owner's name and no
--                                  street line is in the mart (leg F1's and leg F3's tests check it).
--   company_trade_names_not_shown  every row: one per company, its document number and a count. No registration
--                                  number and no name is in it (leg J1).
--   export_counts                  the small file of row counts, written again with SIX rows: the four tables of
--                                  script 23 and these two. The loader refuses to swap anything in unless every
--                                  table it loaded has the count written here.
--
-- Scripts 01 to 27 are left as they are. This script writes two folders of the stage script 23 made, and the
-- counts file again. It does not unload the other four marts: their files of the last run of script 23 stay
-- on disk, and the counts written here are counted from the marts NOW. So if one of those four has changed
-- size since its files were made, the loader stops and says which, and the fix is to run script 23 again and
-- then this script.
--
-- How to run it, from the VS Code terminal:
--   1. Unload to the stage:
--        cd ~/datum
--        snow sql -c datum -f snowflake/28_export_report_trade_names.sql
--   2. Download the three folders this script wrote. The folder data/ is ignored by git.
--        rm -rf data/export/company_trade_names data/export/company_trade_names_not_shown data/export/export_counts
--        snow stage copy @datum.dev_marts.export_stage/company_trade_names data/export/company_trade_names -c datum
--        snow stage copy @datum.dev_marts.export_stage/company_trade_names_not_shown data/export/company_trade_names_not_shown -c datum
--        snow stage copy @datum.dev_marts.export_stage/export_counts data/export/export_counts -c datum
--   3. Load into Postgres. When only the trade names have changed, load them alone. That replaces the two
--      trade-name tables and the narrow search table in one transaction and touches no other table:
--        python src/datum/load_postgres.py --only-trade-names
--      To load everything (after script 23 and its downloads as well):
--        python src/datum/load_postgres.py
-- A full refresh is script 23 first (it empties the stage), then this script.
-- Safe to rerun: each run first removes its own three folders from the stage.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

REMOVE @datum.dev_marts.export_stage/company_trade_names/;            -- this script's own folders of an earlier run, and nothing else on the stage
REMOVE @datum.dev_marts.export_stage/company_trade_names_not_shown/;
REMOVE @datum.dev_marts.export_stage/export_counts/;                  -- the counts file is written again below

-- ---------------------------------------------------------------------------
-- The unloads. Each column list is written out, so each file's header is exactly the list the loader checks.
-- ---------------------------------------------------------------------------
COPY INTO @datum.dev_marts.export_stage/company_trade_names/company_trade_names   -- the path inside the stage and the start of each file name
FROM (
  SELECT document_number,                                  -- the company's Sunbiz document number
         trade_name,                                       -- the fictitious name, as registered
         registration_number,                              -- the registration's own number
         status,                                           -- active, cancelled or expired
         filed_date,                                       -- the date the registration was filed
         expiration_date,                                  -- the date the registration expires
         source_url,                                       -- the state's search page
         TO_CHAR(fetched_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS fetched_at,   -- UTC, written with its Z. The T and the Z are literal characters, so they sit in double quotes
         fetched_at_is_approximate,                        -- TRUE when the fetch time is an estimate
         registration_county,                              -- leg F3: the county the registration names, as the state's file writes it
         mailing_city,                                     -- leg F3: the city of the mailing address the registration gave, or NULL
         mailing_zip,                                      -- leg F3: the first five digits of that address's zip code, or NULL
         linked_by_document_number                         -- leg J1: TRUE when the registration names the company by its document number
  FROM datum.dev_marts.company_trade_names
)
HEADER = TRUE                                              -- first line of each file = the column names
MAX_FILE_SIZE = 268435456;                                 -- about 256 MB per file before compression

COPY INTO @datum.dev_marts.export_stage/company_trade_names_not_shown/company_trade_names_not_shown
FROM (
  SELECT document_number,                                  -- the company's Sunbiz document number
         registrations_not_shown                           -- how many registrations that name it a report does not show, 1 or more
  FROM datum.dev_marts.company_trade_names_not_shown
)
HEADER = TRUE
MAX_FILE_SIZE = 268435456;

-- ---------------------------------------------------------------------------
-- The counts, with six rows. The first four are script 23's, with the same WHERE clauses.
-- ---------------------------------------------------------------------------
COPY INTO @datum.dev_marts.export_stage/export_counts/export_counts.csv.gz   -- with SINGLE = TRUE this text is the whole file name
FROM (
  SELECT 'company_search' AS table_name, COUNT(*) AS row_count FROM datum.dev_marts.company_search
  UNION ALL
  SELECT 'company_flags', COUNT(*) FROM datum.dev_marts.company_flags WHERE is_shown
  UNION ALL
  SELECT 'company_possible_matches', COUNT(*) FROM datum.dev_marts.company_possible_matches WHERE is_shown
  UNION ALL
  SELECT 'source_coverage', COUNT(*) FROM datum.dev_marts.source_coverage
  UNION ALL
  SELECT 'company_trade_names', COUNT(*) FROM datum.dev_marts.company_trade_names
  UNION ALL
  SELECT 'company_trade_names_not_shown', COUNT(*) FROM datum.dev_marts.company_trade_names_not_shown
)
HEADER = TRUE
SINGLE = TRUE;                                             -- six rows: one file

-- ---------------------------------------------------------------------------
-- CHECK 1: what this script put on the stage. Expect one or more files in each of the first two folders and
-- one export_counts file.
-- ---------------------------------------------------------------------------
LIST @datum.dev_marts.export_stage/company_trade_names/;
LIST @datum.dev_marts.export_stage/company_trade_names_not_shown/;
LIST @datum.dev_marts.export_stage/export_counts/;

-- ---------------------------------------------------------------------------
-- CHECK 2: what a report will show. Compare with the counts in Postgres after the load. Expected on
-- 2026-12-17: 477,150 trade names a report shows, on 353,833 companies; 6 rows linked by name and zip code;
-- 54,331 companies with a registration not shown.
-- ---------------------------------------------------------------------------
SELECT COUNT_IF(status = 'active' AND expiration_date IS NOT NULL AND linked_by_document_number)   AS names_a_report_shows,
       COUNT(DISTINCT IFF(status = 'active' AND expiration_date IS NOT NULL AND linked_by_document_number, document_number, NULL)) AS companies_with_a_name_shown,
       COUNT_IF(NOT linked_by_document_number)                                                     AS rows_linked_by_name_and_zip,
       (SELECT COUNT(*) FROM datum.dev_marts.company_trade_names_not_shown)                        AS companies_with_a_registration_not_shown
FROM datum.dev_marts.company_trade_names;


-- Syntax: COUNT_IF(condition) counts the rows where the condition is TRUE. IFF(condition, a, b) is Snowflake's
-- one-line IF: a when the condition holds, else b, and COUNT(DISTINCT ...) does not count a NULL, so it counts
-- the companies that have at least one name shown. REMOVE, COPY INTO @stage and SINGLE = TRUE are as in script 27.

-- Concept: an additive export, as in script 27. A new table means its files and one more row in the counts file,
-- and the loader's rule stays the same: it loads nothing unless every table's rows equal the count Snowflake wrote.

-- Design decision: a new script, and script 27 untouched, because a numbered script is a record of what was run
-- and is never edited. The two trade-name tables are unloaded together because a report reads both, and the
-- loader swaps them in together, so a report never reads names from one export and the count from another.
