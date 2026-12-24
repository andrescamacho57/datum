-- ---------------------------------------------------------------------------
-- assert_no_kind_of_license_shrinks_away.sql: a SINGULAR test (returns the
-- BAD rows; zero rows = PASS).
--
-- Why it matters: staging reads DBPR's newest license file and no other, so a
-- license that is missing from it leaves every report. The test on the whole
-- file (models/staging/_dbpr__sources.yml) lets it shrink by 20%, and almost
-- half of the file is business records with no license number, which no page
-- shows. Every roofing license could be gone and that test would pass.
--
-- So this one counts each kind of record on its own, by its code (CCC is a
-- certified roofing contractor). It returns a kind that is gone, or that lost
-- more than 20% and more than 50 lines. The 50 is for the small kinds, where a
-- few licenses are already 20%.
--
-- When it fails: look at the file on disk first, and download it again.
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
where n.line_count is null
   or (n.line_count < 0.8 * b.line_count and b.line_count - n.line_count > 50)
