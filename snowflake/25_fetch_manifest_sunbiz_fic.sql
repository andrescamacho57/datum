-- 25_fetch_manifest_sunbiz_fic.sql: load the fetch-manifest rows for the state's FICTITIOUS-NAME files (leg F1).

-- Why: CLAUDE.md rule 3 says every fact carries a source URL and a UTC fetch timestamp, and ruling R23 keeps
-- both in the fetch manifest, one row per file. src/datum/sunbiz_fic.py writes a row the moment a file lands:
-- one for each daily file, and one for each file unpacked from a snapshot zip, with the zip's address and the
-- moment the zip finished downloading. Every one of those times was measured, so is_approximate is 'false'.
--
-- This script creates nothing. The format, the stage and the table are the ones script 18 made. It only loads
-- the manifest again and checks the new source against the two raw tables of script 24.
--
-- How to run it, from the VS Code terminal, after script 24 has loaded the files:
--   1. Upload the manifest. OVERWRITE=TRUE because the manifest keeps one name while it grows.
--        snow sql -c datum -q "PUT file:///Users/anfelca2/datum/data/raw/fetch_manifest.csv @datum.raw.fetch_manifest_stage AUTO_COMPRESS=TRUE OVERWRITE=TRUE"
--   2. Run this script and read the two CHECKs at the bottom.
--        snow sql -c datum -f snowflake/25_fetch_manifest_sunbiz_fic.sql
-- Safe to rerun: when the staged manifest has not changed, COPY loads nothing the second time.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

LIST @datum.raw.fetch_manifest_stage;                      -- after the PUT: expect one file, fetch_manifest.csv.gz

-- ---------------------------------------------------------------------------
-- COPY: stage → raw table. The same statement as scripts 18 and 21. The manifest is one growing file, so
-- the whole file loads again and raw then holds the earlier rows once more. That is expected: raw is
-- append-only, and the staging view stg_datum__fetch_manifest keeps one row per file.
-- ---------------------------------------------------------------------------

COPY INTO datum.raw.fetch_manifest                         -- every column, in the table's order
FROM (
  SELECT $1, $2, $3, $4, $5, $6, $7,                       -- the manifest's 7 fields, in file order
         METADATA$FILENAME,                                -- fetch_manifest.csv.gz
         CURRENT_TIMESTAMP()                               -- the moment this COPY ran
  FROM @datum.raw.fetch_manifest_stage
);

-- ---------------------------------------------------------------------------
-- CHECK 1: one manifest row for every fictitious-name file with rows in raw, and the reverse.
-- Expected on 2026-12-03: 114 files in the manifest and 114 in raw (2 snapshot files and 112 dailies),
-- 0 in the manifest only, 0 in raw only, and 0 with an approximate fetch time.
-- PUT compressed every file, so raw names each one with .gz on the end, and the join adds it.
-- ---------------------------------------------------------------------------
WITH manifest AS (                                         -- one row per fictitious-name file in the manifest; repeats from a reloaded manifest collapse here
  SELECT DISTINCT file_name || '.gz' AS source_file,       -- || joins two pieces of text: the file's name as raw writes it
         is_approximate                                    -- 'false' on a measured fetch time
  FROM datum.raw.fetch_manifest
  WHERE source = 'sunbiz_fic'                              -- only the new source
),
raw_files AS (                                             -- every distinct fictitious-name file that has rows in raw
  SELECT DISTINCT source_file FROM datum.raw.sunbiz_fic_filings
  UNION ALL                                                -- no file is in both tables, so nothing is counted twice
  SELECT DISTINCT source_file FROM datum.raw.sunbiz_fic_events
)
SELECT COUNT(m.source_file)                                          AS manifest_files,           -- COUNT(column) skips the NULLs the outer join leaves
       COUNT(r.source_file)                                          AS files_in_raw,
       COUNT_IF(r.source_file IS NULL)                               AS manifest_files_not_in_raw, -- expected 0
       COUNT_IF(m.source_file IS NULL)                               AS raw_files_without_manifest_row,   -- expected 0: such a file's facts would have no fetch time
       COUNT_IF(m.is_approximate = 'true')                           AS approximate_fetch_time    -- expected 0: every file was fetched by the downloader
FROM manifest AS m
FULL OUTER JOIN raw_files AS r                             -- keeps a file that appears on either side only
  ON r.source_file = m.source_file;

-- ---------------------------------------------------------------------------
-- CHECK 2: each file was fetched before it was loaded, and every file cites the state's file server.
-- Expected: fetched_after_loaded 0 and other_address 0.
-- loaded_at was written by CURRENT_TIMESTAMP() into a column with no time zone, so it holds the
-- session's local clock time. CONVERT_TIMEZONE turns it into UTC before the comparison.
-- ---------------------------------------------------------------------------
WITH manifest AS (                                         -- the newest manifest row of each file, with the time as a real timestamp
  SELECT file_name || '.gz' AS source_file,
         source_url,
         MAX(TO_TIMESTAMP_NTZ(fetched_at_utc, 'YYYY-MM-DD"T"HH24:MI:SS"Z"')) AS fetched_at_utc   -- the T and the Z are literal characters, so they sit in double quotes
  FROM datum.raw.fetch_manifest
  WHERE source = 'sunbiz_fic'
  GROUP BY 1, 2
),
loads AS (                                                 -- when each file was first loaded
  SELECT source_file, MIN(loaded_at) AS loaded_at FROM datum.raw.sunbiz_fic_filings GROUP BY 1
  UNION ALL
  SELECT source_file, MIN(loaded_at) FROM datum.raw.sunbiz_fic_events GROUP BY 1
)
SELECT COUNT(*)                                                                                        AS files,
       COUNT_IF(m.fetched_at_utc >= CONVERT_TIMEZONE('America/Los_Angeles', 'UTC', l.loaded_at))       AS fetched_after_loaded,   -- expected 0
       COUNT_IF(NOT STARTSWITH(m.source_url, 'sftp://sftp.floridados.gov/doc/'))                       AS other_address,          -- expected 0: the bulk file server, and never the search site
       MIN(m.fetched_at_utc)                                                                           AS first_fetch_utc,
       MAX(m.fetched_at_utc)                                                                           AS last_fetch_utc
FROM manifest AS m
INNER JOIN loads AS l                                      -- only files on both sides; CHECK 1 already reports the others
  ON l.source_file = m.source_file;


-- Syntax: file_name || '.gz' joins two pieces of text. FULL OUTER JOIN keeps every row from both sides, which is the natural join for comparing two lists: a file on one side only shows up with NULLs on the other, and COUNT_IF(... IS NULL) counts it. STARTSWITH(text, prefix) is true when the text begins with the prefix. CONVERT_TIMEZONE with three arguments reads a timestamp that has no zone as a clock time in the first zone and returns the same moment as a clock time in the second.

-- Concept: provenance measured at the moment of the fetch. The manifest row is written by the same program that downloads the file, in the same step, so the fetch time is a measurement and not a reconstruction. That is the difference between these 114 rows and the corporate files' rows of script 21, whose times are file modification times marked as estimates. A report built on these files can say "fetched Dec 3, 2026" and not "fetched about".

-- Design decision: no new table, stage or format, as in script 21. The manifest already has a source column, so a fifth source is 114 more rows in the same file, loaded by the same COPY, and the staging view picks them up without changing. A file unpacked from a snapshot zip is recorded under its own name (FICFILE.TXT) with the zip's address, because the raw table names the unpacked file and the zip is what was fetched. The check prints counts and not one row per file, because 114 rows of TRUE would hide the one FALSE.
