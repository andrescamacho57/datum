-- 24_fictitious_names_raw.sql: raw landing area for the Sunbiz fictitious-name (FIC) files, and their load (leg F1).

-- A fictitious name is a name a business trades under that is not its registered name. The state publishes
-- two kinds of file: the registrations (one line per fictitious name, with up to ten owners on the line) and
-- the events filed against them (renewals, cancellations, changes of address and of owner). So there are two
-- stages and two raw tables. Each table holds BOTH the quarterly snapshot (FICFILE.TXT or FICEVT.TXT) and the
-- daily files published since (20261003f.txt ..., 20261003fe.txt ...). Layouts and counts: docs/access/sunbiz.md.
--
-- An owner of a fictitious name can be a person. These two raw tables therefore hold people's names, as the
-- raw tables of DBPR and Duval do. Nothing past staging may (ruling R4), and the dbt tests of leg F1 check it.
--
-- This script is safe to rerun, and it is meant to be run TWICE:
--   1. Download and inspect the files (every daily line must be the documented length, or the file is
--      quarantined and never uploaded; the snapshot may hold a few records cut in pieces, which are counted).
--        cd ~/datum
--        source .venv/bin/activate
--        python src/datum/sunbiz_fic.py download
--   2. Run this script once to create the stages and tables (the COPYs find no files and load nothing).
--        snow sql -c datum -f snowflake/24_fictitious_names_raw.sql
--   3. Upload the files from the VS Code terminal (PUT only runs from a client on your machine). One PUT per
--      line. The registrations end in f.txt and the events in fe.txt, and a file already staged is skipped.
--        snow sql -c datum -q "PUT file:///Users/anfelca2/datum/data/raw/sunbiz/fic/quarterly/FICFILE.TXT @datum.raw.sunbiz_fic_filings_stage AUTO_COMPRESS=TRUE"
--        snow sql -c datum -q "PUT file:///Users/anfelca2/datum/data/raw/sunbiz/fic/20*[0-9]f.txt         @datum.raw.sunbiz_fic_filings_stage AUTO_COMPRESS=TRUE"
--        snow sql -c datum -q "PUT file:///Users/anfelca2/datum/data/raw/sunbiz/fic/quarterly/FICEVT.TXT  @datum.raw.sunbiz_fic_events_stage  AUTO_COMPRESS=TRUE"
--        snow sql -c datum -q "PUT file:///Users/anfelca2/datum/data/raw/sunbiz/fic/20*fe.txt             @datum.raw.sunbiz_fic_events_stage  AUTO_COMPRESS=TRUE"
--      Every snapshot after the first has its date in front of its name, put there by the download. Its two PUTs
--      are the first and the third above, with names such as 20270103_FICFILE.TXT and 20270103_FICEVT.TXT.
--   4. Run this script again: now the COPYs load the files and the checks at the bottom mean something.
--
-- Inspected before loading (2026-12-03, `python src/datum/sunbiz_fic.py inspect`):
--   FICFILE.TXT   789,954 lines: 789,900 of 2,098 characters and 54 of another length
--   FICEVT.TXT  1,180,318 lines: 1,180,290 of 762 characters and 28 of another length
--   56 daily registration files with 19,178 lines, and 56 daily event files with 11,886 lines, every line
--   the documented length.
-- The 54 and the 28 are 21 registrations and 9 events that a line break typed inside a field cut into
-- pieces. They load as they are, because raw holds a file as it was sent, and staging leaves them out.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

-- ---------------------------------------------------------------------------
-- Stages: one per file kind. Each reuses the fixed_width format from script 02.
-- ---------------------------------------------------------------------------

CREATE STAGE IF NOT EXISTS datum.raw.sunbiz_fic_filings_stage  -- holding area for registration files (FICFILE.TXT + yyyymmddf.txt)
  FILE_FORMAT = datum.raw.fixed_width;                     -- one field per line, Latin-1, never split

CREATE STAGE IF NOT EXISTS datum.raw.sunbiz_fic_events_stage   -- holding area for event files (FICEVT.TXT + yyyymmddfe.txt)
  FILE_FORMAT = datum.raw.fixed_width;                     -- same format: the layout differs, the reading rule doesn't

-- ---------------------------------------------------------------------------
-- Raw tables: one per file kind, the same three columns as every raw table.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS datum.raw.sunbiz_fic_filings (  -- one row per line of a registrations file: one fictitious name and its owners
  line        VARCHAR,                                     -- the full 2,098-character line, untouched
  source_file VARCHAR,                                     -- which staged file it came from (provenance)
  loaded_at   TIMESTAMP_NTZ                                -- when COPY loaded it (provenance)
);

CREATE TABLE IF NOT EXISTS datum.raw.sunbiz_fic_events (   -- one row per line of an events file: one action on one registration
  line        VARCHAR,                                     -- the full 762-character line, untouched
  source_file VARCHAR,                                     -- which staged file it came from (provenance)
  loaded_at   TIMESTAMP_NTZ                                -- when COPY loaded it (provenance)
);

-- ---------------------------------------------------------------------------
-- COPY: stage → raw table. COPY remembers which files it loaded into a table and skips them.
-- ---------------------------------------------------------------------------

COPY INTO datum.raw.sunbiz_fic_filings (line, source_file, loaded_at)  -- destination table and its 3 columns
FROM (
  SELECT $1,                                               -- field 1 = the whole line (the fixed_width format never splits)
         METADATA$FILENAME,                                -- the staged file's name, e.g. FICFILE.TXT.gz or 20261003f.txt.gz
         CURRENT_TIMESTAMP()                               -- the moment this COPY ran
  FROM @datum.raw.sunbiz_fic_filings_stage                 -- every file in the registrations stage not loaded before
);

COPY INTO datum.raw.sunbiz_fic_events (line, source_file, loaded_at)   -- destination table and its 3 columns
FROM (
  SELECT $1,                                               -- the whole line
         METADATA$FILENAME,                                -- e.g. FICEVT.TXT.gz or 20261003fe.txt.gz
         CURRENT_TIMESTAMP()                               -- the moment this COPY ran
  FROM @datum.raw.sunbiz_fic_events_stage                  -- every new file in the events stage
);

-- ---------------------------------------------------------------------------
-- CHECK 1: rows loaded against each file's own count, for the snapshots and for the dailies as a group.
-- Expected, from the inspection above (the first snapshot alone):
--   filings  snapshot  1 file    789,954 rows   789,900 the documented length   54 another length
--   filings  daily    56 files    19,178 rows    19,178                          0
--   events   snapshot  1 file  1,180,318 rows 1,180,290                         28
--   events   daily    56 files    11,886 rows    11,886                          0
-- An empty piece of a cut record loads as an empty line, of length 0, and so it is one of the lines of
-- another length. The last column counts lines that loaded as NULL, whose length cannot be compared at
-- all. Expected 0 on every row, as it was on 2026-12-03.
-- ---------------------------------------------------------------------------
WITH every_line AS (                                       -- both raw tables stacked, each line labelled with its kind and its documented length
  SELECT 'filings' AS kind, 2098 AS documented_length, source_file, LENGTH(line) AS line_length FROM datum.raw.sunbiz_fic_filings
  UNION ALL
  SELECT 'events', 762, source_file, LENGTH(line) FROM datum.raw.sunbiz_fic_events
)
SELECT kind,
       IFF(REGEXP_LIKE(source_file, '[0-9]{8}fe?\\.txt\\.gz'), 'daily', 'snapshot') AS file_kind,   -- a daily file's name is 8 digits, f or fe, .txt.gz; anything else is the snapshot
       COUNT(DISTINCT source_file)                         AS files,
       COUNT(*)                                            AS rows_loaded,             -- must equal the lines the inspection counted
       COUNT_IF(line_length = documented_length)           AS lines_documented_length, -- the lines staging will read
       COUNT_IF(line_length <> documented_length)          AS lines_another_length,    -- pieces of records cut by a line break inside a field
       COUNT_IF(line_length IS NULL)                       AS null_lines               -- lines that loaded as NULL: expected 0
FROM every_line
GROUP BY 1, 2                                              -- GROUP BY 1, 2 = group by the first two output columns
ORDER BY 1 DESC, 2 DESC;                                   -- filings before events, snapshot before daily

-- ---------------------------------------------------------------------------
-- CHECK 2: rows loaded per daily file date, one column per kind.
-- Expected: the same table `python src/datum/sunbiz_fic.py inspect` prints: 56 dates from 2026-10-03 to
-- 2026-12-02, a registrations file and an events file on every one, and 0 lines of another length.
-- ---------------------------------------------------------------------------
WITH every_line AS (
  SELECT 'filings' AS kind, 2098 AS documented_length, source_file, LENGTH(line) AS line_length FROM datum.raw.sunbiz_fic_filings
  UNION ALL
  SELECT 'events', 762, source_file, LENGTH(line) FROM datum.raw.sunbiz_fic_events
)
SELECT TRY_TO_DATE(LEFT(source_file, 8), 'YYYYMMDD')       AS file_date,               -- a daily file starts with its date
       COUNT_IF(kind = 'filings')                          AS filings,                 -- rows of each kind for that date
       COUNT_IF(kind = 'events')                           AS events,
       COUNT(DISTINCT source_file)                         AS files_with_rows,         -- expected 2 on every date
       COUNT_IF(line_length IS DISTINCT FROM documented_length) AS lines_wrong_length  -- expected 0. IS DISTINCT FROM also catches a NULL
FROM every_line
WHERE REGEXP_LIKE(source_file, '[0-9]{8}fe?\\.txt\\.gz')     -- daily files only. A snapshot's name can start with a date too (20270103_FICFILE.TXT.gz)
GROUP BY 1
ORDER BY 1;

-- ---------------------------------------------------------------------------
-- CHECK 3: the edge between a snapshot and the daily files after it. The first snapshot is the register as it stood
-- at the end of 2026-10-02, and the dailies from 2026-10-03 on carry what was added after. So each daily file is
-- compared with the snapshots dated on or before its own day. A later snapshot holds the registration as it should.
-- Expected: 0 registrations of a daily file are also in such a snapshot (19,177 daily registrations on 2026-12-03).
-- A number above 0 can be right after a later snapshot. Its registrations can reach the date in its name, and then
-- that day's daily file, a few hundred registrations, is in it already. The state can also send one again. Look at
-- a few of them before you go on.
-- ---------------------------------------------------------------------------
WITH snapshots AS (                                        -- every registration number in a snapshot, with the snapshot's date
  SELECT SUBSTR(line, 1, 12) AS registration_number,       -- positions 1 to 12
         COALESCE(TRY_TO_DATE(LEFT(source_file, 8), 'YYYYMMDD'), DATE '2026-10-03') AS snapshot_date   -- the first snapshot, FICFILE.TXT, has no date in its name
  FROM datum.raw.sunbiz_fic_filings
  WHERE NOT REGEXP_LIKE(source_file, '[0-9]{8}f\\.txt\\.gz') AND LENGTH(line) = 2098
),
daily AS (                                                 -- every registration number in a daily file, with the file's date
  SELECT DISTINCT SUBSTR(line, 1, 12) AS registration_number,
         TRY_TO_DATE(LEFT(source_file, 8), 'YYYYMMDD') AS file_date
  FROM datum.raw.sunbiz_fic_filings
  WHERE REGEXP_LIKE(source_file, '[0-9]{8}f\\.txt\\.gz')     -- a later snapshot is not a daily file
)
SELECT COUNT(DISTINCT d.registration_number)               AS daily_registrations,
       COUNT(DISTINCT s.registration_number)               AS also_in_snapshot         -- expected 0. COUNT skips the NULLs a LEFT JOIN leaves
FROM daily AS d
LEFT JOIN snapshots AS s                                   -- LEFT JOIN keeps every daily registration, matched or not
  ON s.registration_number = d.registration_number AND s.snapshot_date <= d.file_date;


-- Syntax: IFF(condition, a, b) returns a when the condition is true and b otherwise. REGEXP_LIKE must match the WHOLE text, so '[0-9]{8}fe?\\.txt\\.gz' is eight digits, an f, an optional e (the ? makes it optional), and the literal ending .txt.gz; the two backslashes reach the pattern as one, which makes each dot a literal dot. COUNT_IF(condition) counts the rows where the condition is true. IS DISTINCT FROM compares like <> and also treats NULL as a value, so a NULL length counts as wrong.

-- Concept: a file's own count. A fixed-width file carries no total of its own, so its count is its number of lines, measured on disk before the upload. A load is proven when the rows in raw equal that number for every file. Proving it per file and not in total matters, because a file loaded twice and a file missing would cancel out in a total.

-- Design decision: raw holds every line the state sent, the 82 pieces of the 30 cut records included, and the staging models keep only lines of the documented length. The other choice was to mend the cut records in a copy before the upload, as ruling R15 did for Duval's files. That needs a ruling of its own, because a mended record is a record we wrote, and so the cautious choice until Andres decides is to load the file as it is and leave 21 registrations and 9 events out past raw, counted. The snapshot and the dailies share a table per kind, told apart by source_file, as script 13 did for the liens, so staging reads one table per kind. The fixed_width format reads Latin-1, where one character is always one byte, so position 389 is byte 389 even on the 7,782 lines of the snapshot that hold an accented letter.
