-- ---------------------------------------------------------------------------
-- assert_few_liens_leave_the_list_without_a_reason.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- Why it matters: a lien that the state's newest list leaves out counts as
-- closed (ruling R6). The state has two reasons to leave one out that Datum
-- can see: a certificate of release, or a lien that ran out. A list that lost
-- a part of its lines would leave liens out for no reason at all.
--
-- The rule: of the liens we knew since the list before it, at most 1% may be
-- missing from the newest list with no release and before they ran out. The
-- tests on the raw tables compare the number of lines (macros/state_lists.sql)
-- and let a list shrink by 10%, because liens do run out. This one counts only
-- the liens that should still be there, so it can be much tighter. The 1% is
-- a guess until a second list has arrived.
--
-- When it fails: do not loosen it first. Look up a few of the missing liens on
-- the state's search page. If the list is whole, the limit is what is wrong.
-- ---------------------------------------------------------------------------

with lists as (
    -- One row per list: its date, how many liens it holds, and the date of the
    -- list before it (lag looks one row back). One list alone gives a NULL
    -- there, and the test then finds nothing.
    select
        published_on                                 as list_date,
        count(*)                                     as liens_listed,
        lag(published_on) over (order by published_on) as list_before
    from {{ ref('stg_sunbiz__flr_filings') }}
    where source_kind = 'quarterly'
    group by published_on
),

gone as (
    select s.missing_from_snapshot_on, count(*) as liens_gone
    from {{ ref('int_federal_liens_status') }} as s
    inner join {{ ref('stg_sunbiz__flr_filings') }} as f     -- the lien's own row, for the day it runs out
        on  f.filing_doc_number = s.filing_doc_number
        and f.source_file = s.filing_source_file
    inner join lists as l
        on  l.list_date = s.missing_from_snapshot_on
        and s.lien_published_on >= l.list_before             -- a lien that left an older list already is not counted again
    where s.closed_reason = 'not_in_latest_snapshot'         -- a lien with a release has that as its reason
      and (f.expiration_date is null or f.expiration_date >= s.missing_from_snapshot_on)
    group by s.missing_from_snapshot_on
)

select g.missing_from_snapshot_on as list_date, g.liens_gone, l.liens_listed
from gone as g
inner join lists as l
    on l.list_date = g.missing_from_snapshot_on
where g.liens_gone > 0.01 * l.liens_listed
