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
-- a registration with ANY owner event in a daily file.
--
-- This is stricter than the model on purpose. The status model counts an
-- owner event as later when the registration's row is from the snapshot, or
-- when the event's daily file is of the same day as the row's or a later
-- day. An owner event OLDER than its registration's own daily row can only
-- exist for a registration the state sent twice, and nothing says the newer
-- row carries that change. No such event exists today (counted on Dec 4,
-- 2026: 0), and if one ever arrives this test fails, so that somebody looks
-- before the registration goes on (review of leg F1, round 3).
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

owners_changed_later as (
    -- Each registration with an owner event in a daily file.
    select distinct registration_number
    from {{ ref('stg_sunbiz__fic_events') }}
    where action_code in ('ADD', 'DEL', 'CHO', 'AME')     -- an owner added, removed or changed, or an amendment
      and source_kind = 'daily'                      -- the snapshot's own events were applied when the state wrote it
)

select
    p.model,                                         -- the table that holds the registration
    count(*) as rows_of_a_registration_whose_owners_changed   -- how many of its rows belong to such a registration
from past_staging as p
inner join owners_changed_later as c                 -- keep only the rows of such a registration
    on c.registration_number = p.registration_number
group by p.model
