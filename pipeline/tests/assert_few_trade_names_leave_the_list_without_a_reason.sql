-- ---------------------------------------------------------------------------
-- assert_few_trade_names_leave_the_list_without_a_reason.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- Why it matters: a trade name that the state's newest list leaves out is no
-- longer shown (int_fictitious_name_status). The state has two reasons to
-- leave one out that Datum can see: a cancellation, or a registration that ran
-- out. A list that lost a part of its lines, or a mistake in how staging picks
-- the newest row, would drop trade names for no reason at all.
--
-- The rule is the same as for the liens
-- (assert_few_liens_leave_the_list_without_a_reason.sql): the registrations
-- that are missing from the newest list with no cancellation, and before they
-- ran out, may be at most 1% of the lines in it.
--
-- When it fails: do not loosen it first. Look up a few of the missing
-- registrations on the state's search page. If the list is whole, the limit is
-- what is wrong.
-- ---------------------------------------------------------------------------

with lists as (
    -- The number of lines in each list. Staging cannot give it, because it
    -- keeps only the newest row of a registration.
    select list_date, line_count as listed
    from {{ ref('stg_datum__state_lists') }}
    where raw_table = 'sunbiz_fic_filings'
),

cancelled as (
    select distinct registration_number
    from {{ ref('stg_sunbiz__fic_events') }}
    where action_code = 'CAN'
),

records as (
    select
        f.published_on                               as last_seen_on,
        f.expiration_date                            as runs_out_on,
        c.registration_number is not null            as has_reason
    from {{ ref('stg_sunbiz__fic_filings') }} as f
    left join cancelled as c
        on c.registration_number = f.registration_number
)

{{ too_many_left_the_list('lists', 'records') }}
