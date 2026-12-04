-- ---------------------------------------------------------------------------
-- assert_no_person_only_registration_past_staging.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule (the brief of leg F1, docs/prompts/fictitious_names.md): a
-- fictitious-name registration whose only owner is a person never leaves raw
-- and staging. No intermediate model and no mart may hold it, not even as a
-- bare registration number with a status and two dates: the number alone
-- leads to the person on the state's search.
--
-- How it checks: it lists every registration number in the three tables
-- past staging that hold one, and returns any that has no owner block the
-- state marks C (a company) in staging. The letter is compared with the
-- literal 'C' and not with the staging column is_company, so that a fault in
-- that column cannot hide from this test (the reasoning of ruling R28).
--
-- The first round of leg F1's review found this fault for real: the status
-- model held all 809,077 registrations, 267,760 of them owned only by people.
--
-- What it can't see: an owner removed AFTER the row we hold. It reads the
-- owner blocks of that row. A registration whose owners changed later is
-- kept out by the status model, and
-- assert_no_registration_with_changed_owners_past_staging.sql checks that.
-- ---------------------------------------------------------------------------

with past_staging as (
    select 'int_fictitious_name_status' as model, registration_number
    from {{ ref('int_fictitious_name_status') }}
    union all
    select 'int_fictitious_name_links', source_record_id
    from {{ ref('int_fictitious_name_links') }}
    union all
    select 'company_trade_names', registration_number
    from {{ ref('company_trade_names') }}
),

with_a_company_owner as (
    -- Each registration that has at least one owner block marked C.
    select distinct registration_number
    from {{ ref('stg_sunbiz__fic_owners') }}
    where owner_name_format = 'C'
)

select
    p.model,                                     -- the table that holds the registration
    count(*) as registrations_with_no_company_owner   -- how many of its rows belong to such a registration
from past_staging as p
left join with_a_company_owner as c              -- keep every row, matched or not
    on c.registration_number = p.registration_number
where c.registration_number is null              -- no company among the owners
group by p.model
