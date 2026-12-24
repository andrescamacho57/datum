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
-- The rule, the same as for the liens
-- (assert_few_liens_leave_the_list_without_a_reason.sql): of the registrations
-- we knew since the list before it, at most 1% may be missing from the newest
-- list with no cancellation and before they ran out. The 1% is a guess until a
-- second list has arrived.
--
-- When it fails: do not loosen it first. Look up a few of the missing
-- registrations on the state's search page. If the list is whole, the limit is
-- what is wrong.
-- ---------------------------------------------------------------------------

with lists as (
    -- One row per list: its date, its number of lines, and the date of the
    -- list before it. The lines are counted in raw, because staging keeps only
    -- the newest row of a registration.
    select
        {{ state_file_date('source_file') }}         as list_date,
        count(*)                                     as lines_listed,
        lag({{ state_file_date('source_file') }}) over (order by {{ state_file_date('source_file') }}) as list_before
    from {{ source('sunbiz', 'sunbiz_fic_filings') }}
    where {{ state_file_kind('source_file') }} = 'quarterly'
    group by {{ state_file_date('source_file') }}
),

newest_list as (
    select list_date, lines_listed, list_before
    from lists
    qualify row_number() over (order by list_date desc) = 1
),

cancelled as (
    select distinct registration_number
    from {{ ref('stg_sunbiz__fic_events') }}
    where action_code = 'CAN'
)

select l.list_date, count(*) as names_gone, max(l.lines_listed) as lines_listed
from {{ ref('stg_sunbiz__fic_filings') }} as f
inner join newest_list as l
    on  f.published_on < l.list_date                         -- the newest row we hold is older than the list
    and f.published_on >= l.list_before                      -- NULL while there is one list, and then nothing is found
left join cancelled as c
    on c.registration_number = f.registration_number
where c.registration_number is null
  and (f.expiration_date is null or f.expiration_date >= l.list_date)
group by l.list_date
having count(*) > 0.01 * max(l.lines_listed)
