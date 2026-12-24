-- 30_store_records_raw.sql: raw landing area for the two records that hold store addresses, and their load (leg N1).

-- Why: Sunbiz holds one principal address per company, so a chain's stores are in none of the tables so far. Two
-- public records hold them, in three kinds of file:
--   food permits        fdacs_food_permits_<date>.csv       the state's permitted food stores, one row per permit
--   tax roll, state     NAP<county>F<year><nn>_<time>.csv   business property tax accounts, one file per county, 67 counties.
--                                                           NAP12F202602VAB_20261102T143558Z.csv is county 12's second roll,
--                                                           from the zip that the state changed on November 2
--   tax roll, Duval     dcpao_tangible_<date>.csv           Jacksonville's own copy, for the owner's full name and the store's
-- Where they come from, their terms and the columns Datum never keeps: docs/access/fdacs-food-permits.md and tax-roll.md.
--
-- The tax roll also lists people, such as a sole owner or a landlord with furnished homes. So the two tax roll tables
-- hold people's names, as the raw tables of DBPR and Duval do. Nothing past staging may (rulings R4 and R19).
--
-- This script is safe to rerun, and it is meant to be run TWICE (the pattern of scripts 13 to 24):
--   1. Download. Each program checks a file before it gives it its real name, so a file that is there is healthy.
--        cd ~/datum
--        source .venv/bin/activate
--        python src/datum/fdacs.py download
--        python src/datum/tax_roll.py duval
--        python src/datum/tax_roll.py state
--        python src/datum/tax_roll.py validate
--      `state` takes six hours or more the first time, and when it stops early you start it again. Go on when `validate`
--      says that all 67 counties and Jacksonville's file are here and healthy.
--   2. Run this script once, to create the format, stages and tables. The COPYs find no files.
--        snow sql -c datum -f snowflake/30_store_records_raw.sql
--   3. Upload. A file that is already staged is skipped, except the manifest, which keeps one name while it grows.
--        snow sql -c datum -q "PUT file://$PWD/data/raw/fdacs/fdacs_food_permits_*.csv @datum.raw.fdacs_food_permits_stage AUTO_COMPRESS=TRUE"
--        snow sql -c datum -q "PUT file://$PWD/data/raw/tax_roll/NAP*.csv @datum.raw.tax_roll_state_stage AUTO_COMPRESS=TRUE"
--        snow sql -c datum -q "PUT file://$PWD/data/raw/tax_roll/dcpao_tangible_*.csv @datum.raw.tax_roll_duval_stage AUTO_COMPRESS=TRUE"
--        snow sql -c datum -q "PUT file://$PWD/data/raw/fetch_manifest.csv @datum.raw.fetch_manifest_stage AUTO_COMPRESS=TRUE OVERWRITE=TRUE"
--   4. Run this script again, to load, and read the CHECKs at the bottom.
-- A later month is the same four steps. COPY remembers which files it loaded, and staging reads only the newest file.
--
-- Cost, estimated and not measured: a few minutes of the X-Small warehouse, at 1 credit an hour, and about 60 MB of storage.

USE ROLE SYSADMIN;
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

-- Not the format of script 18: that one reads a backslash as an escape, and store names and streets can hold one.
CREATE FILE FORMAT IF NOT EXISTS datum.raw.store_records_csv
  TYPE = CSV
  FIELD_OPTIONALLY_ENCLOSED_BY = '"'                       -- Python's csv module quotes a field only when it holds a comma or a quote
  SKIP_HEADER = 1
  ESCAPE_UNENCLOSED_FIELD = NONE
  ENCODING = 'UTF8';

CREATE STAGE IF NOT EXISTS datum.raw.fdacs_food_permits_stage FILE_FORMAT = datum.raw.store_records_csv;
CREATE STAGE IF NOT EXISTS datum.raw.tax_roll_state_stage     FILE_FORMAT = datum.raw.store_records_csv;
CREATE STAGE IF NOT EXISTS datum.raw.tax_roll_duval_stage     FILE_FORMAT = datum.raw.store_records_csv;

-- ---------------------------------------------------------------------------
-- Raw tables: one text column per field, under the source's own names, in file order.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS datum.raw.fdacs_food_permits (  -- one row per permitted food store in one download
  food_entity_num  VARCHAR,                                -- the permit number
  fe_type          VARCHAR,                                -- the kind of store, as a number: 153, 112 ... 510 is an ice or water kiosk and 515 a vending machine
  food_entity_name VARCHAR,                                -- the name on the store, often with a store number
  address_line_1   VARCHAR,                                -- the store's street, with its unit
  city             VARCHAR,
  zip              VARCHAR,
  county           VARCHAR,                                -- the county's name. 21 permits have none
  owners_pk        VARCHAR,                                -- the state's own number for the permit holder, which all stores of one holder share
  longitude        VARCHAR,
  latitude         VARCHAR,
  source_file      VARCHAR,                                -- which staged file the row came from (provenance)
  loaded_at        TIMESTAMP_NTZ                           -- when COPY loaded it (provenance)
);

CREATE TABLE IF NOT EXISTS datum.raw.tax_roll_state (      -- one row per business per site in one county's roll
  co_no       VARCHAR,                                     -- the state's number for the county: 26 is Duval
  acct_id     VARCHAR,                                     -- the county's account number
  asmnt_yr    VARCHAR,                                     -- the roll's year. What is on it stood on January 1
  naics_cd    VARCHAR,                                     -- the business's industry, a NAICS code (North American Industry Classification System)
  own_nam     VARCHAR,                                     -- the owner, which most counties cut at 30 letters. It can be a person
  own_addr    VARCHAR,                                     -- the owner's mailing address, four fields
  own_city    VARCHAR,
  own_state   VARCHAR,
  own_zipcd   VARCHAR,
  phy_addr    VARCHAR,                                     -- where the property is, three fields. This is the store's address
  phy_city    VARCHAR,
  phy_zipcd   VARCHAR,
  source_file VARCHAR,
  loaded_at   TIMESTAMP_NTZ
);

CREATE TABLE IF NOT EXISTS datum.raw.tax_roll_duval (      -- one row per account in Jacksonville's own file
  acct_id     VARCHAR,                                     -- the same account number as in the state's copy
  own_nam     VARCHAR,                                     -- the owner's full name. It can be a person
  dba_nam     VARCHAR,                                     -- the name on the store ("doing business as")
  source_file VARCHAR,
  loaded_at   TIMESTAMP_NTZ
);

-- ---------------------------------------------------------------------------
-- COPY: stage to raw table, by position. A COPY that selects its columns does not check how many fields a file holds,
-- so two other checks keep the positions right: the programs of step 1 refuse a file whose header is not the one they
-- expect, and tests/test_store_records_raw.py compares that header with the tables and the statements below.
-- ---------------------------------------------------------------------------

COPY INTO datum.raw.fdacs_food_permits
FROM (
  SELECT $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, METADATA$FILENAME, CURRENT_TIMESTAMP()
  FROM @datum.raw.fdacs_food_permits_stage
);

COPY INTO datum.raw.tax_roll_state
FROM (
  SELECT $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, METADATA$FILENAME, CURRENT_TIMESTAMP()
  FROM @datum.raw.tax_roll_state_stage
);

COPY INTO datum.raw.tax_roll_duval
FROM (
  SELECT $1, $2, $3, METADATA$FILENAME, CURRENT_TIMESTAMP()
  FROM @datum.raw.tax_roll_duval_stage
);

COPY INTO datum.raw.fetch_manifest                         -- the statement of scripts 18, 21 and 25: the whole manifest again, and staging keeps one row per file
FROM (
  SELECT $1, $2, $3, $4, $5, $6, $7, METADATA$FILENAME, CURRENT_TIMESTAMP()
  FROM @datum.raw.fetch_manifest_stage
);

-- ---------------------------------------------------------------------------
-- CHECK 1: rows per file. Each must equal the count that `python src/datum/fdacs.py validate` and
-- `python src/datum/tax_roll.py validate` print for that file. On 2026-12-24: food permits 45,006, Jacksonville 30,546.
-- repeated_keys is 0 for every file. Above 0, a file was loaded twice, or, in Jacksonville's file alone, one account
-- stands under two owners or two store names. Then validate prints rows_loaded minus repeated_keys, and staging takes
-- neither of the two names and keeps the state's.
-- misread_rows is 0 too. Thousands of rows hold a comma inside a name or a street, and there the file puts the value
-- between quote marks. If Snowflake took those marks for letters, hundreds of values would start with one, and the
-- fields after them would stand one column too far to the right.
-- ---------------------------------------------------------------------------
WITH every_row AS (
  SELECT 'food permits' AS record, source_file, food_entity_num AS record_key,
         STARTSWITH(food_entity_name, '"') OR STARTSWITH(address_line_1, '"')
           OR (owners_pk IS NOT NULL AND TRY_TO_NUMBER(owners_pk) IS NULL) AS misread   -- one column too far to the right, the county's name would stand here
  FROM datum.raw.fdacs_food_permits
  UNION ALL
  SELECT 'tax roll, state', source_file, acct_id,
         STARTSWITH(own_nam, '"') OR STARTSWITH(phy_addr, '"') OR LENGTH(phy_zipcd) > 10
  FROM datum.raw.tax_roll_state
  UNION ALL
  SELECT 'tax roll, Duval', source_file, acct_id,
         STARTSWITH(own_nam, '"') OR STARTSWITH(dba_nam, '"')
  FROM datum.raw.tax_roll_duval
)
SELECT record,
       source_file,
       COUNT(*)                                            AS rows_loaded,
       COUNT(*) - COUNT(DISTINCT record_key)               AS repeated_keys,       -- expected 0
       COUNT_IF(misread)                                   AS misread_rows         -- expected 0
FROM every_row
GROUP BY 1, 2
ORDER BY 1, 2;

-- ---------------------------------------------------------------------------
-- CHECK 2: every file has its row in the fetch manifest, and the reverse.
-- Expected: 0 in both columns on the right, always. The first load has 1 file of permits, 67 of the state's roll and 1 of
-- Jacksonville's. Later loads add to that, and a county whose roll the state has replaced keeps its older file here too.
-- ---------------------------------------------------------------------------
WITH manifest AS (
  SELECT DISTINCT source, file_name || '.gz' AS source_file FROM datum.raw.fetch_manifest   -- PUT adds .gz to the name
  WHERE source IN ('fdacs', 'tax_roll', 'duval_tax_roll')
),
raw_files AS (
  SELECT DISTINCT 'fdacs' AS source, source_file FROM datum.raw.fdacs_food_permits
  UNION ALL
  SELECT DISTINCT 'tax_roll', source_file FROM datum.raw.tax_roll_state
  UNION ALL
  SELECT DISTINCT 'duval_tax_roll', source_file FROM datum.raw.tax_roll_duval
)
SELECT COALESCE(r.source, m.source)                        AS source,
       COUNT(r.source_file)                                AS files_in_raw,
       COUNT_IF(m.source_file IS NULL)                     AS files_without_a_manifest_row,   -- expected 0: their facts would have no fetch time
       COUNT_IF(r.source_file IS NULL)                     AS manifest_rows_without_a_file    -- expected 0
FROM manifest AS m
FULL OUTER JOIN raw_files AS r ON r.source = m.source AND r.source_file = m.source_file
GROUP BY 1
ORDER BY 1;

-- ---------------------------------------------------------------------------
-- CHECK 3: the two stores Andres searched for on 2026-12-23, which no table held before this script.
-- Expected: four rows at 11112 San Jose Blvd, a permit and a tax account for Barnes & Noble and for Trader Joe's.
-- ---------------------------------------------------------------------------
SELECT 'food permit' AS record, food_entity_num AS record_key, food_entity_name AS name, address_line_1 AS street, source_file
FROM datum.raw.fdacs_food_permits
WHERE food_entity_num IN ('75022', '380129')
UNION ALL
SELECT 'tax account', acct_id, own_nam, phy_addr, source_file
FROM datum.raw.tax_roll_state
WHERE co_no = '26' AND acct_id IN ('8929260000', '9713681800')
ORDER BY 1, 2;

-- Design decision: one script for the three kinds of file and their manifest rows, where leg F1 used two (24 and 25),
-- because all four are written by the same two programs and a load without its manifest rows breaks CLAUDE.md rule 3.
-- The state's 67 county files share one table, told apart by source_file, as the daily and quarterly files of Sunbiz do.
