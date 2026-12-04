-- 26_export_trade_names.sql: copy the mart company_trade_names out of Snowflake, beside the four marts of script 23 (leg F2).

-- Why: leg F1 built company_trade_names, the names a company is registered with the state to trade under.
-- Leg F2 makes the name search read them, and the search reads Postgres (decision d18: lookups read
-- Postgres, builds run in Snowflake). So this mart leaves the warehouse the way the other four did.
--
-- What leaves Snowflake:
--   company_trade_names   every row: one per company per registration. Each row stands on a CONFIRMED
--                         link to a company. No owner's name is in the mart, and no registration owned
--                         only by people, so none can be in the file (leg F1's tests check the mart).
--   export_counts         the small file of row counts, written again with FIVE rows: the four tables of
--                         script 23 and this one. The loader reads it and refuses to swap anything in
--                         unless every table it loaded has the count written here.
--
-- Scripts 01 to 25 are left as they are. This script adds one folder to the stage script 23 made and
-- writes the counts file again. It does not unload the other four marts: their files of the last run of
-- script 23 stay on disk, and the counts written here are counted from the marts NOW. So if one of those
-- four marts has changed size since its files were made, the loader stops and says which, and the fix is
-- to run script 23 again and then this script.
--
-- How to run it, from the VS Code terminal:
--   1. Unload to the stage:
--        cd ~/datum
--        snow sql -c datum -f snowflake/26_export_trade_names.sql
--   2. Download the two folders this script wrote. The folder data/ is ignored by git.
--        rm -rf data/export/company_trade_names data/export/export_counts
--        snow stage copy @datum.dev_marts.export_stage/company_trade_names data/export/company_trade_names -c datum
--        snow stage copy @datum.dev_marts.export_stage/export_counts data/export/export_counts -c datum
--   3. Load everything into Postgres:
--        python src/datum/load_postgres.py
-- A full refresh of all five tables is script 23 first (it empties the stage), then this script.
-- Safe to rerun: each run first removes its own two folders from the stage.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

REMOVE @datum.dev_marts.export_stage/company_trade_names/; -- delete this table's files of an earlier run, and nothing else on the stage
REMOVE @datum.dev_marts.export_stage/export_counts/;       -- the counts file is written again below

-- ---------------------------------------------------------------------------
-- The unload. The column list is written out, so the file's header is exactly the list the loader checks.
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
         fetched_at_is_approximate                         -- TRUE when the fetch time is an estimate
  FROM datum.dev_marts.company_trade_names
)
HEADER = TRUE                                              -- first line of each file = the column names
MAX_FILE_SIZE = 268435456;                                 -- about 256 MB per file before compression

-- ---------------------------------------------------------------------------
-- The counts, with five rows. The first four are script 23's, with the same WHERE clauses.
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
)
HEADER = TRUE
SINGLE = TRUE;                                             -- five rows: one file

-- ---------------------------------------------------------------------------
-- CHECK 1: what this script put on the stage. Expect one or more company_trade_names files and one
-- export_counts file.
-- ---------------------------------------------------------------------------
LIST @datum.dev_marts.export_stage/company_trade_names/;
LIST @datum.dev_marts.export_stage/export_counts/;

-- ---------------------------------------------------------------------------
-- CHECK 2: the rows in the mart, by status. Compare the total with the count the loader prints for
-- Postgres. Expected on 2026-12-04: 477,635 rows, 477,157 of them active and 478 cancelled.
-- ---------------------------------------------------------------------------
SELECT COALESCE(status, 'all') AS status,                  -- ROLLUP adds one row with a NULL status that holds the total
       COUNT(*)                AS rows_in_mart
FROM datum.dev_marts.company_trade_names
GROUP BY ROLLUP (status)
ORDER BY rows_in_mart DESC;


-- Syntax: REMOVE @stage/path/ deletes the staged files under that path and leaves the rest of the stage alone. COPY INTO @stage/path FROM (SELECT ...) is the unload form of COPY, the same statement that loads files, pointed the other way. GROUP BY ROLLUP (status) gives one row per status and one more row for all of them together, whose status is NULL, and COALESCE names that row 'all'.

-- Concept: an additive export. The first export (script 23) wrote four tables and a file of their counts. Adding a fifth table means writing its files and writing the counts again, and the loader's rule stays the same: it loads nothing unless every table's rows equal the count Snowflake wrote down. The counts file is what ties a set of files on disk to one state of the warehouse.

-- Design decision: a new script, and script 23 untouched. The other choice was to add a fifth COPY to script 23, which would unload 13 million company rows again every time a trade name changes. The cost of two scripts is an order to remember: script 23 empties the whole stage, so on a full refresh it runs first. The whole mart is exported, the 478 cancelled names included, so that the rows in Postgres equal the rows in the mart and the check needs no WHERE clause to explain. The search reads only the active ones, and that filter is in the loader and in the query, where a test pins it.
