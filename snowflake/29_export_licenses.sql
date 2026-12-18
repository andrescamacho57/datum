-- 29_export_licenses.sql: copy the mart company_licenses out of Snowflake, beside the five marts of scripts 23 and 28 (leg K1).

-- Why: leg K1 makes a shortlist card and a report say which kind of DBPR contractor license names a company. The app
-- reads Postgres and never Snowflake (decision d18), so the mart has to travel the way the other five do.
--
-- What leaves Snowflake:
--   company_licenses   every row: one per company per license, each on a CONFIRMED link to a contractor license that
--                      is current and active in DBPR's file. The twelve columns are written out below, and no others.
--                      No name of a person or of a business and no address is in the mart (its tests check it).
--   export_counts      the small file of row counts, written again with SIX rows: the five tables of scripts 23 and 28
--                      and this one. The loader refuses to swap anything in unless every table it loaded has the
--                      count written here.
--
-- Scripts 01 to 28 are left as they are. This script writes one folder of the stage script 23 made, and the counts
-- file again. It does not unload the other five marts: their files of the last run of scripts 23 and 28 stay on disk,
-- and the counts written here are counted from the marts NOW. So if one of those five has changed size since its
-- files were made, the loader stops and says which, and the fix is to run script 23, then 28, then this script.
--
-- How to run it, from the VS Code terminal:
--   1. Unload to the stage:
--        cd ~/datum
--        snow sql -c datum -f snowflake/29_export_licenses.sql
--   2. Download the two folders this script wrote. The folder data/ is ignored by git.
--        rm -rf data/export/company_licenses data/export/export_counts
--        snow stage copy @datum.dev_marts.export_stage/company_licenses data/export/company_licenses -c datum
--        snow stage copy @datum.dev_marts.export_stage/export_counts data/export/export_counts -c datum
--   3. Load into Postgres. The next pull request of this stack teaches the loader this table and gives it a way to
--      load the licenses alone. Until that one is merged the loader does not know the table and reads neither folder.
-- A full refresh is script 23 first (it empties the stage), then script 28, then this script.
-- Safe to rerun: each run first removes its own two folders from the stage.
--
-- Cost: one unload of about 48,000 short rows and six counts on the X-Small warehouse, a few seconds of the
-- 1 credit an hour that warehouse costs while it runs.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

REMOVE @datum.dev_marts.export_stage/company_licenses/;    -- this script's own folders of an earlier run, and nothing else on the stage
REMOVE @datum.dev_marts.export_stage/export_counts/;       -- the counts file is written again below

-- ---------------------------------------------------------------------------
-- The unload. The column list is written out, so the file's header is exactly the list the loader checks.
-- ---------------------------------------------------------------------------
COPY INTO @datum.dev_marts.export_stage/company_licenses/company_licenses   -- the path inside the stage and the start of each file name
FROM (
  SELECT document_number,                                  -- the company's Sunbiz document number
         license_number,                                   -- the number as printed on the license, which DBPR's search takes
         occupation_code,                                  -- DBPR's code for the kind of license
         license_type,                                     -- the kind in DBPR's words, or NULL for a code the seed has no words for
         license_status,                                   -- 'current, active': the one status the mart holds
         expiration_date,                                  -- the day the license expires, as the file gives it
         source,                                           -- 'dbpr'
         source_url,                                       -- DBPR's own "verify a license" search page
         citation,                                         -- 'Florida DBPR license ' and the number
         source_file,                                      -- the file of DBPR's the license came from
         TO_CHAR(fetched_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS fetched_at,   -- UTC, written with its Z. The T and the Z are literal characters, so they sit in double quotes
         fetched_at_is_approximate                         -- TRUE when the fetch time is an estimate
  FROM datum.dev_marts.company_licenses
)
HEADER = TRUE                                              -- first line of each file = the column names
MAX_FILE_SIZE = 268435456;                                 -- about 256 MB per file before compression

-- ---------------------------------------------------------------------------
-- The counts, with six rows. The first five are script 28's, with the same WHERE clauses.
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
  SELECT 'company_licenses', COUNT(*) FROM datum.dev_marts.company_licenses
)
HEADER = TRUE
SINGLE = TRUE;                                             -- six rows: one file

-- ---------------------------------------------------------------------------
-- CHECK 1: what this script put on the stage. Expect one or more company_licenses files and one export_counts file.
-- ---------------------------------------------------------------------------
LIST @datum.dev_marts.export_stage/company_licenses/;
LIST @datum.dev_marts.export_stage/export_counts/;

-- ---------------------------------------------------------------------------
-- CHECK 2: the rows, the companies and the licenses with no kind in words. Compare the total with the count the
-- loader prints for Postgres.
-- ---------------------------------------------------------------------------
SELECT COUNT(*)                          AS rows_in_mart,
       COUNT(DISTINCT document_number)   AS companies,
       COUNT_IF(license_type IS NULL)    AS rows_with_no_kind_in_words
FROM datum.dev_marts.company_licenses;

-- Syntax: REMOVE, COPY INTO @stage, HEADER, SINGLE and COUNT_IF are as in scripts 27 and 28.

-- Concept: an additive export, as in script 28. A new table means a new folder on the stage and one more row in the
-- counts file. The loader's rule stays the same: it loads nothing whose header is not the list it expects, and
-- nothing whose rows differ from Snowflake's count.

-- Design decision: a script of its own and not one more COPY in script 28, because a numbered script is a record of
-- what was run and is never edited. The cost is that a full refresh is now three scripts, and the header says so.
