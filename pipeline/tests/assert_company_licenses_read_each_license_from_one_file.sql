-- ---------------------------------------------------------------------------
-- assert_company_licenses_read_each_license_from_one_file.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg K1): a contractor license number stands ONCE in staging:
-- in one file of DBPR's, one time.
--
-- Why: the mart company_licenses and the inactive-license flag both read
-- staging. One license can be active in an older DBPR file and inactive in a
-- newer one. If staging held both, one report would say "current, active" from
-- the old file and "inactive" from the new. So staging keeps one file
-- only, and this test proves that on every build. Which file, the newest, is
-- proven by the unit tests in models/staging/_dbpr__models.yml.
--
-- It counts rows and not file names, because a second file can also arrive
-- under the first one's name. A license with no number is left out: there is
-- nothing to be the same.
-- ---------------------------------------------------------------------------

-- depends_on: {{ ref('company_licenses') }}
-- The line above is a comment to SQL and an instruction to dbt: it ties this
-- test to the mart, so `dbt build --select company_licenses` runs it too.

select
    alternate_license_number as license_number,
    count(*) as times_in_staging,
    count(distinct source_file) as files
from {{ ref('stg_dbpr__licenses') }}
where record_kind = 'contractor_license'
  and alternate_license_number is not null
group by alternate_license_number
having count(*) > 1
