-- 31_export_places.sql: copy the mart company_places out of Snowflake, beside the six marts of scripts 23, 28 and 29 (leg N2).

-- Why: leg N2 makes the search find a chain's local store. The app reads Postgres and never Snowflake (decision d18), so
-- the mart of store sites has to travel the way the other six do.
--
-- What leaves Snowflake:
--   company_places     every row: one per food store permit or business property tax account that lists a business at an
--                      address. The twenty-five columns are written out below, and no others. Every name in it is a
--                      business's (ruling R33). second_source_file stays behind, because no page reads it.
--   export_counts      the small file of row counts, written again with SEVEN rows: the six tables of script 29 and this one.
--
-- Scripts 01 to 30 are left as they are. The counts are counted from the marts NOW. So if one of the other six has changed
-- since its files were made, a full load stops and says which, and the fix is to run 23, 28 and 29 again before this one.
--
-- How to run it, from the VS Code terminal, after `dbt build` has made the mart:
--   1. Unload to the stage:
--        cd ~/datum
--        snow sql -c datum -f snowflake/31_export_places.sql
--   2. Download the two folders this script wrote. The folder data/ is ignored by git.
--        rm -rf data/export/company_places data/export/export_counts
--        snow stage copy @datum.dev_marts.export_stage/company_places data/export/company_places -c datum
--        snow stage copy @datum.dev_marts.export_stage/export_counts data/export/export_counts -c datum
--   3. Load into Postgres, this table alone:
--        python src/datum/load_postgres.py --only-places
-- A full refresh is script 23 first (it empties the stage), then 28, 29 and this script.
-- Safe to rerun: each run first removes its own two folders from the stage.
--
-- Cost: one unload of up to a million rows and seven counts on the X-Small warehouse, under a minute of the 1 credit an
-- hour that warehouse costs while it runs.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

REMOVE @datum.dev_marts.export_stage/company_places/;      -- this script's own folders of an earlier run, and nothing else on the stage
REMOVE @datum.dev_marts.export_stage/export_counts/;       -- the counts file is written again below

-- ---------------------------------------------------------------------------
-- The unload. The column list is written out, so the file's header is exactly the list the loader checks.
-- ---------------------------------------------------------------------------
COPY INTO @datum.dev_marts.export_stage/company_places/company_places   -- the path inside the stage and the start of each file name
FROM (
  SELECT place_id,                                         -- the source and the record's own number
         source,                                           -- 'fdacs' or 'tax_roll'
         source_record_id,                                 -- the permit number, or the county's number and the account number
         place_name,                                       -- the name of a business (ruling R33)
         name_key,                                         -- its words, for the search
         street,                                           -- the street line without its unit
         unit,                                             -- the unit, or NULL
         house_number,                                     -- the number the street line begins with
         city,
         zip5,                                             -- five digits, or NULL
         zip_from,                                         -- 'record', or which other official record gave it (ruling R35)
         near_zip5,                                        -- without a ZIP code: that of the nearest house number on the street, for distances only (ruling R36)
         county,
         latitude,
         longitude,
         position_from,                                    -- 'record' or 'same_address' (ruling R35)
         document_number,                                  -- the company, on a CONFIRMED link only
         link_status,                                      -- CONFIRMED, AMBIGUOUS or NO_MATCH
         source_url,                                       -- the page of the record, or of the roll (ruling R34)
         citation,
         source_file,
         TO_CHAR(fetched_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS fetched_at,   -- UTC, written with its Z. The T and the Z are literal characters, so they sit in double quotes
         fetched_at_is_approximate,
         industry_code,                                    -- the county's code for the kind of business, or NULL. Descriptions are read from it
         matched_on                                        -- how the record was tied to its company, or NULL without one. No page reads it yet: don't load a list with brand_tax_office before one explains it (ruling R41)
  FROM datum.dev_marts.company_places
)
HEADER = TRUE                                              -- first line of each file = the column names
MAX_FILE_SIZE = 268435456;                                 -- about 256 MB per file before compression

-- ---------------------------------------------------------------------------
-- The counts, with seven rows. The first six are script 29's, with the same WHERE clauses.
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
  UNION ALL
  SELECT 'company_places', COUNT(*) FROM datum.dev_marts.company_places
)
HEADER = TRUE
SINGLE = TRUE;                                             -- seven rows: one file

-- ---------------------------------------------------------------------------
-- CHECK 1: what this script put on the stage. Expect one or more company_places files and one export_counts file.
-- ---------------------------------------------------------------------------
LIST @datum.dev_marts.export_stage/company_places/;
LIST @datum.dev_marts.export_stage/export_counts/;

-- ---------------------------------------------------------------------------
-- CHECK 2: the rows, and how many have a company. Compare the total with the count the loader prints for Postgres.
-- ---------------------------------------------------------------------------
SELECT source,
       COUNT(*)                          AS rows_in_mart,
       COUNT(document_number)            AS rows_with_a_company,
       COUNT(DISTINCT document_number)   AS companies,
       COUNT_IF(zip5 IS NULL)            AS rows_without_a_zip_code
FROM datum.dev_marts.company_places
GROUP BY source
ORDER BY source;
