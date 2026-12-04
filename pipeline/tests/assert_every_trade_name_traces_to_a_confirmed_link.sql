-- ---------------------------------------------------------------------------
-- assert_every_trade_name_traces_to_a_confirmed_link.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule: a trade name reaches the mart company_trade_names only on a
-- CONFIRMED link between one of its owners and the company (the brief of
-- leg F1, and decision d19 for every linked record). An AMBIGUOUS link, or
-- no link, must never put a name on a company: a contractor who types that
-- name would be shown a company the record does not tie it to.
--
-- It also re-checks two things the mart promises about the registration:
-- its status is one the status model gives, and it is not one of the
-- registrations marked active with a cancellation date, which the mart
-- leaves out.
-- ---------------------------------------------------------------------------

with confirmed_links as (
    select distinct source_record_id as registration_number, document_number
    from {{ ref('int_fictitious_name_links') }}
    where link_status = 'CONFIRMED'
)

select
    m.document_number,
    m.registration_number,
    case
        when c.document_number is null     then 'no CONFIRMED link behind this trade name'
        when s.registration_number is null then 'the registration has no status row'
        when s.is_unexplained              then 'the registration is active with a cancellation date, which the mart leaves out'
        else 'the status is not the status model''s'
    end as problem
from {{ ref('company_trade_names') }} as m
left join confirmed_links as c                   -- keep every mart row, matched or not
    on  c.registration_number = m.registration_number
    and c.document_number = m.document_number
left join {{ ref('int_fictitious_name_status') }} as s
    on s.registration_number = m.registration_number
where c.document_number is null                  -- no CONFIRMED link
   or s.registration_number is null              -- no status row
   or s.is_unexplained                           -- a registration the mart should have skipped
   or m.status is distinct from s.status         -- a status that came from somewhere else
