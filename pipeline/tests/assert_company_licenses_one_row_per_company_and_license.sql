-- ---------------------------------------------------------------------------
-- assert_company_licenses_one_row_per_company_and_license.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg K1): the mart company_licenses has one row per company per
-- license. A page prints one line for each row, so a license listed twice
-- for a company would be printed twice. The join to the seed of license
-- kinds, or a license number that two records share, could double a row.
-- ---------------------------------------------------------------------------

select
    document_number,
    license_number,
    count(*) as rows_for_this_pair
from {{ ref('company_licenses') }}
group by document_number, license_number
having count(*) > 1
