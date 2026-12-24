-- ---------------------------------------------------------------------------
-- assert_state_file_names_are_read_right.sql: a SINGULAR test (returns the
-- BAD rows; zero rows = PASS).
--
-- What it checks: the two macros in macros/state_files.sql, on the names
-- themselves. It reads no table, so it covers names that no load has brought
-- yet, such as the lists of January 2027.
--
-- A NULL date is a right answer for the names at the end. The staging models
-- then hold a row with no date, and the build stops.
-- ---------------------------------------------------------------------------

with names as (
    -- Each file name, and the kind and date it must give.
    select '20261104flrf.txt.gz' as source_file, 'daily' as kind, '2026-11-04'::date as file_date      -- a daily file, one per source
    union all select '20261202f.txt.gz',               'daily',     '2026-12-02'::date
    union all select '20261202fe.txt.gz',              'daily',     '2026-12-02'::date
    union all select '20261009c.txt',                  'daily',     '2026-10-09'::date
    union all select 'FLRF.TXT.gz',                    'quarterly', '2026-10-03'::date                 -- the lists of October 2026, which have no date in their names
    union all select 'FLRD.TXT.gz',                    'quarterly', '2026-10-03'::date
    union all select 'FLRE.TXT.gz',                    'quarterly', '2026-10-03'::date
    union all select 'FLRS.TXT.gz',                    'quarterly', '2026-10-03'::date
    union all select 'FICFILE.TXT.gz',                 'quarterly', '2026-10-03'::date
    union all select 'FICEVT.TXT.gz',                  'quarterly', '2026-10-03'::date
    union all select 'cordata0.txt.gz',                'quarterly', '2026-10-07'::date
    union all select 'cordata9.txt.gz',                'quarterly', '2026-10-07'::date
    union all select 'CONSTRUCTIONLICENSE_1.csv.gz',   'quarterly', '2026-11-12'::date                 -- DBPR's files, downloaded on Nov 12, 2026
    union all select 'contractor_disc_lic_2526.csv.gz', 'quarterly', '2026-11-12'::date
    union all select '20270103_FLRF.TXT.gz',           'quarterly', '2027-01-03'::date                 -- a list stored under a dated name
    union all select '20270103_FICEVT.TXT.gz',         'quarterly', '2027-01-03'::date
    union all select '20270107_cordata0.txt.gz',       'quarterly', '2027-01-07'::date
    union all select '20270105_CONSTRUCTIONLICENSE_1.csv.gz', 'quarterly', '2027-01-05'::date
    union all select 'FLRF_2.TXT.gz',                  'quarterly', null                               -- no date, and not one of October's names
    union all select 'cordata10.txt.gz',               'quarterly', null
    union all select 'contractor_disc_lic_2627.csv.gz', 'quarterly', null                               -- a fiscal year that was not on DBPR's page yet on Nov 12, 2026
    union all select 'CONSTRUCTIONLICENSE_1 (1).csv.gz', 'quarterly', null                              -- the name a browser gives a second download
    union all select '20271345_FLRF.TXT.gz',           'quarterly', null                               -- eight digits that are no day
    union all select '202701031_FLRF.TXT.gz',          'quarterly', null                               -- nine digits
)

select
    source_file,
    kind                                             as expected_kind,
    {{ state_file_kind('source_file') }}             as got_kind,
    file_date                                        as expected_date,
    {{ state_file_date('source_file') }}             as got_date
from names
where {{ state_file_kind('source_file') }} <> kind
   or {{ state_file_date('source_file') }} is distinct from file_date
-- is distinct from compares like <> and also treats NULL as a value.
