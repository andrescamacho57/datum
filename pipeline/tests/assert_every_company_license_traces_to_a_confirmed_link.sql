-- ---------------------------------------------------------------------------
-- assert_every_company_license_traces_to_a_confirmed_link.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg K1, CLAUDE.md rule 3 and rulings R11 and R12): every row of
-- the mart company_licenses stands on a CONFIRMED link to a contractor
-- license that is current (C) and active (A) in DBPR's file. A row on an
-- AMBIGUOUS link, a row for a license on probation or suspended, and a row
-- for a record that is not a contractor license are each a row a page must
-- never show.
--
-- How it checks: it joins every mart row back to the link model and to the
-- staging model by the license number, and returns the rows where one of the
-- two is missing or says something else. It reads the two sources again and
-- does not trust the mart's own WHERE clause.
-- ---------------------------------------------------------------------------

with confirmed_links as (
    select distinct source_record_id as license_number, document_number
    from {{ ref('int_dbpr_license_links') }}
    where link_status = 'CONFIRMED'
)

select
    m.document_number,
    m.license_number,
    case
        when c.document_number is null             then 'no CONFIRMED link behind this license'
        when l.alternate_license_number is null    then 'no contractor license of this number in staging'
        when l.primary_status is distinct from 'C' then 'the license is not current in the file'
        when l.secondary_status is distinct from 'A' then 'the license is not active in the file'
        else 'the code or the expiration date is not the license''s own'
    end as problem
from {{ ref('company_licenses') }} as m
left join confirmed_links as c                   -- keep every mart row, matched or not
    on  c.license_number = m.license_number
    and c.document_number = m.document_number
left join {{ ref('stg_dbpr__licenses') }} as l
    on  l.alternate_license_number = m.license_number
    and l.record_kind = 'contractor_license'
where c.document_number is null                  -- no CONFIRMED link
   or l.alternate_license_number is null         -- not a contractor license
   or l.primary_status is distinct from 'C'      -- probation, suspended or unknown
   or l.secondary_status is distinct from 'A'    -- inactive or unknown
   or m.occupation_code is distinct from l.occupation_code
   or m.expiration_date is distinct from l.expiration_date
