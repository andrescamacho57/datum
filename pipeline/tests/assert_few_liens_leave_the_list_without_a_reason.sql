-- ---------------------------------------------------------------------------
-- assert_few_liens_leave_the_list_without_a_reason.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- Why it matters: a lien that the state's newest list leaves out counts as
-- closed (ruling R6). The state has two reasons to leave one out that Datum
-- can see: a certificate of release, or a lien that ran out. A list that lost
-- a part of its lines would leave liens out for no reason at all.
--
-- The rule: the liens that are missing from the newest list with no release,
-- and before they ran out, may be at most 1% of the liens on it. The tests on
-- the lists compare the number of lines (macros/state_lists.sql) and let a
-- list shrink by 10%, because liens do run out. This one counts only the
-- liens that should still be there, so it can be much tighter.
--
-- The SQL is the macro too_many_left_the_list in macros/state_lists.sql.
-- tests/assert_the_state_list_checks_catch_each_fault.sql runs it on made-up
-- rows, because while there is one list this test can find nothing.
--
-- When it fails: do not loosen it first. Look up a few of the missing liens on
-- the state's search page. If the list is whole, the limit is what is wrong.
-- ---------------------------------------------------------------------------

with lists as (
    select published_on as list_date, count(*) as listed
    from {{ ref('stg_sunbiz__flr_filings') }}
    where source_kind = 'quarterly'
    group by published_on
),

records as (
    select
        s.lien_published_on                          as last_seen_on,
        f.expiration_date                            as runs_out_on,
        s.closed_reason is distinct from 'not_in_latest_snapshot' as has_reason
        -- An open lien, or one that a release closed, needs no other reason.
    from {{ ref('int_federal_liens_status') }} as s
    inner join {{ ref('stg_sunbiz__flr_filings') }} as f     -- the lien's own row, for the day it runs out
        on  f.filing_doc_number = s.filing_doc_number
        and f.source_file = s.filing_source_file
)

{{ too_many_left_the_list('lists', 'records') }}
