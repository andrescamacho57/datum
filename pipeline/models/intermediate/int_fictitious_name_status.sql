-- ---------------------------------------------------------------------------
-- int_fictitious_name_status.sql: one row per fictitious-name registration,
-- with its status today and whether its owners may have changed since the
-- row we hold was published.
--
-- A fictitious name is a name a business trades under that is not its
-- registered name. This model answers two questions the registration's own
-- row cannot answer alone, because later events arrive in other files:
--
--   1. Is the registration still active? The state's status letter says so
--      as of the file the row came from. A cancellation filed AFTER that
--      file arrives as a CAN event in a later daily file, and it makes the
--      registration cancelled here.
--   2. Are the owners on the row still the owners? An owner added, removed
--      or changed after the row's file arrives as an ADD, DEL or CHO event.
--      This model does not try to replay such an event. It only marks the
--      registration (roster_changed_since), and the link model then refuses
--      to confirm any link on it: an owner list we know to be out of date
--      could name a company that no longer trades under the name.
--
-- "After" means: an event in a daily file, when the registration's row is
-- from the quarterly snapshot (every daily we load was published after the
-- snapshot was written; docs/access/sunbiz.md has the check), or an event in
-- a daily file of the same day or a later day, when the row is itself from
-- a daily file. The same day counts as after, which is the cautious side:
-- nothing in the files says which of the two came first that day.
--
-- Dates: a filed date before 1900 or after the row's own file, and an
-- expiration date outside 1990 to 2100, are a typing error in the source and
-- become NULL here, as ruling R22 did for Duval's placeholder dates.
--
-- No names: this model carries the registration's number, dates and status,
-- and neither the fictitious name nor any owner (ruling R4).
--
-- Grain: one row per registration (registration_number is unique).
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_FICTITIOUS_NAME_STATUS.
-- ---------------------------------------------------------------------------


with registrations as (
    -- STEP 1: every registration, one row each (staging guarantees that).
    select
        registration_number,
        status_code,                                 -- the state's letter: A active, C cancelled, E expired
        filed_date,
        cancellation_date,
        expiration_date,
        published_on,                                -- the date the state published the file the row came from
        source_kind,                                 -- 'quarterly' or 'daily'
        source_file                                  -- that file's name in raw: the mart finds the fetch time with it
    from {{ ref('stg_sunbiz__fic_filings') }}
),

later_events as (
    -- STEP 2: for each registration, the events published after its row.
    -- One row per registration that has at least one.
    select
        r.registration_number,
        min(case when e.action_code = 'CAN' then e.event_date end)      as cancelled_on,
        -- The date of the earliest later cancellation, NULL when there is
        -- none. min skips NULLs, and a case with no else returns NULL.
        count_if(e.action_code in ('ADD', 'DEL', 'CHO'))                as roster_events_since
        -- How many later events added, removed or changed an owner.
    from registrations as r
    inner join {{ ref('stg_sunbiz__fic_events') }} as e
        on e.registration_number = r.registration_number
    where e.source_kind = 'daily'
      -- Only a daily event can be later: the snapshot's events were already
      -- applied to the snapshot's own rows when the state wrote it.
      and (r.source_kind = 'quarterly' or e.published_on >= r.published_on)
      -- A snapshot row is older than every daily file. A daily row is older
      -- than an event of the same day or a later one.
    group by r.registration_number
)

-- STEP 3: one row per registration, with the answers.
select
    r.registration_number,

    case
        when r.status_code = 'C' or l.cancelled_on is not null then 'cancelled'
        when r.status_code = 'E'                               then 'expired'
        when r.status_code = 'A'                               then 'active'
    end                                              as status,
    -- The state's own letter in words, or cancelled when a later CAN event
    -- says so. A registration whose expiration date has passed while its
    -- letter still says A stays active here: this column repeats the record
    -- and does not work a status out from a date (CLAUDE.md rule 3). A
    -- letter that is none of the three leaves the status NULL, and a
    -- not_null test then stops the build.

    r.status_code = 'A' and r.cancellation_date is not null and l.cancelled_on is null as is_unexplained,
    -- TRUE when the state says active and also gives a cancellation date,
    -- with no later cancellation event. We can't say what that means, and
    -- so the mart leaves such a registration out, as ruling R7 does for the
    -- one active lien that has a cancellation date.

    case
        when r.filed_date between '1900-01-01'::date and r.published_on then r.filed_date
    end                                              as filed_date,
    -- NULL when the date is missing, before 1900, or later than the file it
    -- arrived in. The link model then can't check ruling R2 and does not
    -- confirm the link.

    case
        when r.expiration_date between '1990-01-01'::date and '2100-12-31'::date then r.expiration_date
    end                                              as expiration_date,
    -- NULL when the date is missing or far outside any registration's life.

    l.cancelled_on,
    -- The date of a cancellation filed after the row we hold. NULL when
    -- there is none, also for a row the state already marks C.

    coalesce(l.roster_events_since, 0) > 0           as roster_changed_since,
    -- TRUE when an owner was added, removed or changed after the row we
    -- hold. coalesce turns "no later event at all" into 0. The roster is
    -- the registration's list of owners. The column is not called
    -- owners_changed_since because assert_no_name_columns_past_staging
    -- refuses any column past staging with OWNER in its name, whatever it
    -- holds, and that test is not loosened for a yes-or-no column.

    r.published_on,
    r.source_file
from registrations as r
left join later_events as l
    on l.registration_number = r.registration_number
-- LEFT JOIN: most registrations have no later event, and keep NULLs here.
