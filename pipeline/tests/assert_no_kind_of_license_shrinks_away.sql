-- ---------------------------------------------------------------------------
-- assert_no_kind_of_license_shrinks_away.sql: a SINGULAR test (returns the
-- BAD rows; zero rows = PASS).
--
-- Why it matters: staging reads DBPR's newest license file and no other, so a
-- license that is missing from it leaves every report. The test on the whole
-- file (models/staging/_datum__state_lists.yml) lets it shrink by 20%, and almost
-- half of the file is business records with no license number, which no page
-- shows. Every roofing license could be gone and that test would pass.
--
-- So this one counts each kind of record on its own, by its code (CCC is a
-- certified roofing contractor). It returns a kind that lost more than 20%
-- and more than 50 lines from one file to the next, one that is gone
-- included. The 50 is for the small kinds, where a few licenses are already
-- 20%. All but two of the 29 kinds in the file of Nov 12, 2026 have more.
--
-- When it fails: look at the file on disk first. If it is not whole, download
-- it again, and take the lines of the bad file out of raw. Every file is
-- compared with the one before it, so the test fails for as long as they stay.
-- ---------------------------------------------------------------------------

with files as (
    -- One row per file, with the date of the file before it.
    select
        file_date,
        lag(file_date) over (order by file_date)     as file_before
    from (
        select distinct {{ state_file_date('source_file') }} as file_date
        from {{ source('dbpr', 'dbpr_licenses') }}
    ) as dates
    where file_date is not null                      -- a name with no date is stopped by dbpr_licenses_lists_are_whole
),

kinds as (
    -- One row per kind of record per file.
    select
        {{ state_file_date('source_file') }}         as file_date,
        trim(occupation_code)                        as occupation_code,
        count(*)                                     as line_count
    from {{ source('dbpr', 'dbpr_licenses') }}
    group by {{ state_file_date('source_file') }}, trim(occupation_code)
)

select
    f.file_date,
    b.occupation_code,
    b.line_count                                     as lines_before,
    coalesce(n.line_count, 0)                        as line_count
from files as f
inner join kinds as b                                -- every kind of the file before
    on b.file_date = f.file_before
left join kinds as n                                 -- the same kind in this file, if it is there
    on n.file_date = f.file_date and n.occupation_code = b.occupation_code
where coalesce(n.line_count, 0) < 0.8 * b.line_count
  and b.line_count - coalesce(n.line_count, 0) > 50
