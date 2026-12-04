-- ---------------------------------------------------------------------------
-- assert_no_registration_with_changed_owners_past_staging.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule: a fictitious-name registration whose owners changed after the
-- row we hold goes no further than staging. An owner added, removed or
-- changed arrives as an ADD, DEL or CHO event in a later daily file, and
-- nothing in Datum replays such an event (question Q78). So the owner list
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
-- How it checks: it works out "changed later" from the two staging models
-- again, without reading the status model's own answer, and returns each
-- table past staging that holds such a registration.
--
-- "Later" is the rule of int_fictitious_name_status: an event in a daily
-- file, when the registration's row is from the quarterly snapshot, or an
-- event in a daily file of the same day or a later day, when the row is
-- itself from a daily file.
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
    -- Each registration with an owner event published after its row.
    select distinct f.registration_number
    from {{ ref('stg_sunbiz__fic_filings') }} as f
    inner join {{ ref('stg_sunbiz__fic_events') }} as e
        on e.registration_number = f.registration_number
    where e.action_code in ('ADD', 'DEL', 'CHO')     -- an owner added, removed or changed
      and e.source_kind = 'daily'                    -- the snapshot's own events were applied when the state wrote it
      and (f.source_kind = 'quarterly' or e.published_on >= f.published_on)
      -- A snapshot row is older than every daily file; a daily row is older
      -- than an event of the same day or a later one.
)

select
    p.model,                                         -- the table that holds the registration
    count(*) as rows_of_a_registration_whose_owners_changed   -- how many of its rows belong to such a registration
from past_staging as p
inner join owners_changed_later as c                 -- keep only the rows of such a registration
    on c.registration_number = p.registration_number
group by p.model
