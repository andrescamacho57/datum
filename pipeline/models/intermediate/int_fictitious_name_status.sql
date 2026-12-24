-- ---------------------------------------------------------------------------
-- int_fictitious_name_status.sql: one row per fictitious-name registration
-- that has at least one COMPANY among its owners, that is still on the
-- state's register, and whose owners have not changed since the row we hold
-- was published, with its status today.
--
-- A fictitious name is a name a business trades under that is not its
-- registered name. This model answers three questions the registration's own
-- row cannot answer alone, because the answer arrives in other files:
--
--   1. Is the registration still active? The state's status letter says so
--      as of the file the row came from. A cancellation filed AFTER that
--      file arrives as a CAN event in a later daily file, and it makes the
--      registration cancelled here.
--   2. Are the owners on the row still the owners? An owner added, removed
--      or changed after the row's file arrives as an ADD, DEL or CHO event.
--      An AME event, an amendment, is counted with them: the state's readme
--      does not say what an amendment may change, so it is taken to be able
--      to change the owners (no daily file holds one so far).
--      This model does not try to replay such an event, so it can't say who
--      owns the registration now. Such a registration has NO row here
--      (STEP 3): an owner list we know to be out of date could name a
--      company that no longer trades under the name, and the owners left
--      could all be people (review of leg F1, round 2; question Q78).
--   3. Is the registration still on the register? A snapshot is the state's
--      whole list of active registrations. One that the newest snapshot
--      leaves out, and that no daily file has sent since, is no longer on
--      that list: most often it was cancelled or ran out, and nothing says
--      which. So it has NO row here either (STEP 1). Its row would still say
--      active. A registration whose line a typed line break cut into pieces
--      is lost the same way until the next list, because staging cannot read
--      it (21 of the 789,921 on the October 2026 list, question Q76).
--
-- "After" means, for a row from a daily file: an event in a daily file of the
-- same day or of a later one. The same day counts as after, which is the
-- cautious side: nothing in the files says which of the two came first.
-- For a row from a snapshot: an event in a daily file from the day after the
-- last day the snapshot covers. That is the filed date of the newest
-- registration in it, and it can be a few days before the snapshot's own date.
-- The snapshot dated 2026-10-03 covers Oct 2 whole, and the daily file of
-- Oct 3 is the first one after it (docs/access/sunbiz.md has the check).
--
-- Dates: a filed date before 1900 or after the row's own file, and an
-- expiration date outside 1990 to 2100, are a typing error in the source and
-- become NULL here, as ruling R22 did for Duval's placeholder dates.
--
-- No names: this model carries the registration's number, dates and status,
-- and neither the fictitious name nor any owner (ruling R4).
--
-- People: a registration whose only owners are people has NO row here. The
-- brief of leg F1 says such a record never leaves raw and staging, and a
-- registration's number alone leads to its owner on the state's search.
-- STEP 1 keeps only registrations with an owner the state marks as a company.
-- STEP 3 then leaves out a registration whose owners changed later, because
-- the company on the row we hold may be the owner that was removed.
--
-- Grain: one row per registration (registration_number is unique).
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_FICTITIOUS_NAME_STATUS.
-- ---------------------------------------------------------------------------


with owned_by_a_company as (
    -- STEP 1a: the registrations that have at least one owner the state
    -- marks as a company. One row each.
    select distinct registration_number
    from {{ ref('stg_sunbiz__fic_owners') }}
    where is_company
),

latest_snapshot as (
    -- STEP 1b: the newest snapshot loaded, and the first day whose daily files
    -- are newer than it. A snapshot that arrived cut short would lose names
    -- here, so the tests on the lists (macros/state_lists.sql) hold this model
    -- back.
    select
        published_on                                 as snapshot_date,
        coalesce(
            least(published_on, max(case when filed_date <= published_on then filed_date end) + 1),
            published_on
        )                                            as newer_from
        -- The day after the newest registration in the snapshot was filed, and
        -- never later than the snapshot's own date. The case leaves out a date
        -- mistyped into the future. A date plus 1 is the next day. least gives
        -- NULL when no filed date can be read, and coalesce then takes the
        -- snapshot's own date.
    from {{ ref('stg_sunbiz__fic_filings') }}
    where source_kind = 'quarterly'
    group by published_on
    qualify row_number() over (order by published_on desc) = 1
),

registrations as (
    -- STEP 1c: those registrations, one row each (staging guarantees one
    -- row per registration, from the newest file that holds it). The inner
    -- join is what keeps a registration owned only by people out of this table.
    select
        f.registration_number,
        f.status_code,                               -- the state's letter: A active, C cancelled, E expired
        f.filed_date,
        f.cancellation_date,
        f.expiration_date,
        f.published_on,                              -- the date the state published the file the row came from
        iff(f.source_kind = 'quarterly', s.newer_from, f.published_on) as changes_from,
        -- The first day whose daily files can hold a change this row does not.
        f.source_file                                -- that file's name in raw: the mart finds the fetch time with it
    from {{ ref('stg_sunbiz__fic_filings') }} as f
    inner join owned_by_a_company as c
        on c.registration_number = f.registration_number
    cross join latest_snapshot as s
    -- cross join = attach the single snapshot row to every registration.
    where f.published_on >= iff(f.source_kind = 'quarterly', s.snapshot_date, s.newer_from)
    -- An older row is a registration the newest snapshot leaves out: had it
    -- been there, the snapshot's row would be the newer. A row of an older
    -- snapshot is always older, also when the two are dated days apart.
),

later_events as (
    -- STEP 2: for each registration, the events published after its row.
    -- One row per registration that has at least one.
    select
        r.registration_number,
        count_if(e.action_code = 'CAN')                                 as cancellations_since,
        -- How many later events cancelled the registration. The STATUS is
        -- decided by this count and never by a date: a cancellation whose
        -- date could not be read is still a cancellation.
        min(case when e.action_code = 'CAN' then e.event_date end)      as cancelled_on,
        -- The date of the earliest later cancellation, for a reader. NULL
        -- when there is none or when its date could not be read. min skips
        -- NULLs, and a case with no else returns NULL.
        count_if(e.action_code in ('ADD', 'DEL', 'CHO', 'AME'))         as roster_events_since
        -- How many later events added, removed or changed an owner, or
        -- amended the registration in a way the file does not spell out.
    from registrations as r
    inner join {{ ref('stg_sunbiz__fic_events') }} as e
        on e.registration_number = r.registration_number
    where e.source_kind = 'daily'
      -- Only a daily event can be later: a snapshot's events were already
      -- applied to the snapshot's own rows when the state wrote it.
      and e.published_on >= r.changes_from
      -- What an older daily file sent, the state had applied to its register
      -- before it wrote a snapshot's row. For a row from a daily file nothing
      -- says so, and assert_no_registration_with_changed_owners_past_staging
      -- fails when an owner change is older than the row. It reads the finished
      -- tables, so nothing may be exported from a run in which it failed.
    group by r.registration_number
)

-- STEP 3: one row per registration whose owners have not changed since.
select
    r.registration_number,

    case
        when r.status_code = 'C' or coalesce(l.cancellations_since, 0) > 0 then 'cancelled'
        when r.status_code = 'E'                               then 'expired'
        when r.status_code = 'A'                               then 'active'
    end                                              as status,
    -- The state's own letter in words, or cancelled when a later CAN event
    -- says so. A registration whose expiration date has passed while its
    -- letter still says A stays active here: this column repeats the record
    -- and does not work a status out from a date (CLAUDE.md rule 3). A
    -- letter that is none of the three leaves the status NULL, and a
    -- not_null test then stops the build.

    r.status_code = 'A' and r.cancellation_date is not null and coalesce(l.cancellations_since, 0) = 0 as is_unexplained,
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
    -- there is none, when its date could not be read, and for a row the
    -- state already marks C.

    r.published_on,
    r.source_file
from registrations as r
left join later_events as l
    on l.registration_number = r.registration_number
-- LEFT JOIN: most registrations have no later event, and keep NULLs here.
where coalesce(l.roster_events_since, 0) = 0
-- Leave out a registration with an owner added, removed or changed after the
-- row we hold. coalesce turns "no later event at all" into 0. The roster is
-- the registration's list of owners.
