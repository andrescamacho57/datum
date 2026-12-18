-- ---------------------------------------------------------------------------
-- assert_company_licenses_read_each_license_from_one_file.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg K1): a contractor license number stands ONCE in staging:
-- in one file of DBPR's, one time.
--
-- Why: the mart company_licenses, like the inactive-license flag, reads every
-- DBPR file that staging holds. Today that is one snapshot. When a second
-- snapshot is loaded (snowflake/14_dbpr_raw.sql plans dated folders), one
-- license will stand in two files, and it can be active in the older one and
-- inactive in the newer. The mart would then keep "current, active" from the
-- old file while the flag says inactive from the new one, on one report.
-- This test stops the build on that day, until the mart and the flag both
-- take each license from its newest file.
--
-- It counts rows and not file names, because a second snapshot can arrive
-- under the first one's file name. A license with no number is left out:
-- there is nothing to be the same.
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
