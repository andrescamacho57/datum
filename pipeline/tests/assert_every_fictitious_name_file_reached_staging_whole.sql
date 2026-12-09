-- ---------------------------------------------------------------------------
-- assert_every_fictitious_name_file_reached_staging_whole.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule: every fictitious-name file the downloader fetched is in raw, and
-- every line of a DAILY file has the documented length, so staging reads
-- all of it.
--
-- Why it matters: a registration's cancellation, and a change of its owners,
-- arrive only as events in a daily file. int_fictitious_name_status holds a
-- registration back when an owner event followed its row, because the
-- company on the row may be the owner that was removed. An event that never
-- reaches staging can't hold anything back, and the registration would go
-- on to the mart as if nothing had happened.
--
-- Two ways an event can go missing, and one branch for each:
--   1. The downloader sets a daily file aside when one of its lines has the
--      wrong length, after it has written the file's fetch-manifest row. So
--      a manifest row with no rows in raw is a file that was fetched and
--      never loaded.
--   2. Staging leaves out a line that is not exactly as long as the layout
--      says. In the quarterly snapshot that is known and counted (a line
--      break inside a field; docs/access/sunbiz.md), and the snapshot's
--      events were already applied to its own rows. In a daily file it would
--      be an event or a new registration lost without a word.
--
-- assert_every_raw_file_has_a_fetch_manifest_row.sql checks the other
-- direction: a file in raw with no manifest row.
--
-- What it can't see: a day for which the state published no file at all
-- (the leg report of F1 lists five such days in November 2026).
-- ---------------------------------------------------------------------------

with raw_lines as (
    -- Every line of the two raw tables, with the length its layout documents.
    select source_file, line, 2098 as documented_length
    from {{ source('sunbiz', 'sunbiz_fic_filings') }}
    union all
    select source_file, line, 762
    from {{ source('sunbiz', 'sunbiz_fic_events') }}
),

raw_files as (
    -- One row per file in raw: how many lines, and how many of another length.
    select
        source_file,
        regexp_like(source_file, '[0-9]{8}fe?\\.txt\\.gz')              as is_daily,
        -- A daily file is named for its date: eight digits, f or fe, then
        -- .txt.gz. regexp_like must match the whole name, and e? is "an e
        -- or none". Anything else is a quarterly snapshot.
        count(*)                                                         as lines,
        count_if(line is null or length(line) <> documented_length)     as lines_of_another_length
    from raw_lines
    group by source_file
)

select
    '1 fetched and not in raw' as problem,
    m.source_file,                               -- the file the manifest names
    0 as lines                                   -- it has none in raw
from {{ ref('stg_datum__fetch_manifest') }} as m
left join raw_files as r                         -- keep every manifest row, matched or not
    on r.source_file = m.source_file
where m.source = 'sunbiz_fic'
  and r.source_file is null                      -- no partner in raw = a bad row

union all
select
    '2 a daily file with a line of another length',
    source_file,
    lines_of_another_length
from raw_files
where is_daily
  and lines_of_another_length > 0
