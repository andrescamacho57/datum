-- ---------------------------------------------------------------------------
-- assert_no_registration_with_changed_owners_past_staging.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule: a fictitious-name registration whose owners changed after the
-- row we hold goes no further than staging. An owner added, removed or
-- changed arrives as an ADD, DEL or CHO event in a later daily file, and
-- nothing in Datum replays such an event (question Q78). An AME event, an
-- amendment, counts too: nothing says what an amendment may change. So the owner list
-- on the row is known to be out of date: the company on it may be the owner
-- that was removed, and the owners left may all be people. The brief of leg
-- F1 says a registration whose only owner is a person never leaves raw and
-- staging, and the cautious reading is to hold back every registration we
-- can't be sure about.
--
-- Why a test of its own: assert_no_person_only_registration_past_staging.sql
-- reads the owner blocks of the row we hold, so it can't see an owner removed
-- since (review of leg F1, round 2).
--
-- How it checks: it reads the events in staging again, without reading the
-- status model's own answer, and returns each table past staging that holds
-- a registration with an owner event in a daily file that its row may not
-- carry yet.
--
-- One kind of row carries the change: a snapshot's row, when the snapshot's
-- own events hold the same event. The state then had it on its register when it
-- wrote the snapshot. The status model decides by dates instead, so the two can
-- be wrong only apart. That a snapshot repeats a daily event under the same
-- number has not been seen yet, because no daily file before January 2027 is
-- older than a snapshot loaded here. If it does not, this test fails on the
-- first such list, and somebody looks.
--
-- For a row from a daily file, this is stricter than the model on purpose.
-- The status model counts an owner event as later when its daily file is of
-- the same day as the row's or a later day. An owner event OLDER than its
-- registration's own daily row can only exist for a registration the state
-- sent twice, and nothing says the newer row carries that change. No such
-- event exists today (counted on Dec 4, 2026: 0), and if one ever arrives
-- this test fails, so that somebody looks before the registration goes on
-- (review of leg F1, round 3).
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

owners_changed as (
    -- Each registration with an owner event its row may not carry yet.
    select distinct e.registration_number
    from {{ ref('stg_sunbiz__fic_events') }} as e
    inner join {{ ref('stg_sunbiz__fic_filings') }} as f     -- the row we hold for the registration: staging keeps the newest
        on f.registration_number = e.registration_number
    left join {{ ref('stg_sunbiz__fic_events') }} as q       -- the same event among the events of the snapshot the row came from
        on  q.source_kind = 'quarterly'
        and q.published_on = f.published_on
        and q.registration_number = e.registration_number
        and q.event_doc_number = e.event_doc_number
        and q.action_code = e.action_code
    where e.action_code in ('ADD', 'DEL', 'CHO', 'AME')      -- an owner added, removed or changed, or an amendment
      and e.source_kind = 'daily'                            -- a snapshot's own events were applied when the state wrote it
      and not (f.source_kind = 'quarterly' and q.registration_number is not null)
)

select
    p.model,                                         -- the table that holds the registration
    count(*) as rows_of_a_registration_whose_owners_changed   -- how many of its rows belong to such a registration
from past_staging as p
inner join owners_changed as c                       -- keep only the rows of such a registration
    on c.registration_number = p.registration_number
group by p.model
