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
-- If it is whole and DBPR really dropped the kind, leave that kind out below,
-- with the date of the file.
--
-- The SQL is the macro kinds_that_shrank in macros/state_lists.sql, and
-- tests/assert_the_state_list_checks_catch_each_fault.sql runs it on made-up
-- numbers, because while there is one file this test can find nothing.
-- ---------------------------------------------------------------------------

with kinds as (
    -- One row per kind of record per file.
    select
        {{ state_file_date('source_file') }}         as file_date,
        trim(occupation_code)                        as occupation_code,
        count(*)                                     as line_count
    from {{ source('dbpr', 'dbpr_licenses') }}
    group by {{ state_file_date('source_file') }}, trim(occupation_code)
)

{{ kinds_that_shrank('kinds') }}
