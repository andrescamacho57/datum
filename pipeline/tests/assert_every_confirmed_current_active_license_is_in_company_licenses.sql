-- ---------------------------------------------------------------------------
-- assert_every_confirmed_current_active_license_is_in_company_licenses.sql:
-- a SINGULAR test (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg K1): the mart company_licenses loses no license. Every
-- contractor license that is current (C) and active (A) in DBPR's file and
-- stands on a CONFIRMED link has its row in the mart, for that company.
--
-- Why: the test assert_every_company_license_traces_to_a_confirmed_link reads
-- the mart's rows and asks whether each belongs there. It cannot see a row
-- that is missing. A page shows nothing for a company with no row, and a
-- reader can take that silence to mean "no license", so a join or a filter
-- that quietly drops rows is the fault this test is for.
--
-- What it cannot see: it names the kind of record the same way the mart does
-- (record_kind = 'contractor_license'). If staging ever writes that label
-- another way, both sides come back empty together.
-- assert_company_licenses_is_not_empty.sql is the test for that day.
-- ---------------------------------------------------------------------------

select
    ll.document_number,
    lic.alternate_license_number as license_number
from {{ ref('int_dbpr_license_links') }} as ll
inner join {{ ref('stg_dbpr__licenses') }} as lic
    on  lic.alternate_license_number = ll.source_record_id
    and lic.record_kind = 'contractor_license'
left join {{ ref('company_licenses') }} as m     -- keep every such license, in the mart or not
    on  m.document_number = ll.document_number
    and m.license_number  = lic.alternate_license_number
where ll.link_status = 'CONFIRMED'
  and lic.primary_status = 'C'
  and lic.secondary_status = 'A'
  and m.license_number is null                   -- the mart has no row for it
