-- ---------------------------------------------------------------------------
-- stg_sunbiz__fic_events.sql: the STAGING model for fictitious-name EVENTS.
--
-- What this model does: each raw row is one 762-character line describing
-- one action filed against one registration: a renewal, a cancellation, a
-- change of address, or an owner added, removed or changed. This model cuts
-- out what says WHICH registration, WHEN and WHAT KIND of action.
--
-- Not cut on purpose: the rest of the line holds the registration's old and
-- new address and the name and address of the owner the action is about,
-- who can be a person. Nothing in Datum needs those today, so they stay in
-- raw, and this model holds no name at all.
--
-- Why the events matter: the snapshot lists the registrations that were
-- active when it was written. A cancellation filed since then arrives only
-- as a CAN event in a daily file, and a change of owner only as an ADD, DEL
-- or CHO event.
--
-- Grain: one row per action line per state file.
--
-- Left out: a line that is not 762 characters long (9 events of the
-- 2026-10-03 snapshot, cut into 28 pieces by a line break inside a field).
--
-- Positions: the state's own readme, quoted in docs/access/sunbiz.md.
--
-- Becomes the view DATUM.DEV_STAGING.STG_SUNBIZ__FIC_EVENTS.
-- ---------------------------------------------------------------------------


with source as (
    -- STEP 1: read the raw table and label each row with its file kind and
    -- the date the state published the file.
    select
        line,                                        -- the full 762-character line from the state file
        source_file,                                 -- which staged file the line came from (provenance)
        loaded_at,                                   -- when COPY loaded it (provenance)

        case                                         -- a daily file is named for its date: 20261003fe.txt.gz
            when regexp_like(source_file, '[0-9]{8}fe\\.txt\\.gz') then 'daily'
            else 'quarterly'                         -- otherwise it is the snapshot, FICEVT.TXT.gz
        end as source_kind,

        case
            when regexp_like(source_file, '[0-9]{8}fe\\.txt\\.gz')
                then try_to_date(left(source_file, 8), 'YYYYMMDD')   -- daily: the date is in the name
            else '{{ var("sunbiz_fic_snapshot_date") }}'::date       -- quarterly: the project variable, as in stg_sunbiz__fic_filings
        end as published_on
    from {{ source('sunbiz', 'sunbiz_fic_events') }}
)

-- STEP 2: cut each line into columns with substr(line, start, length).
select
    nullif(trim(substr(line, 1, 12)), '')            as event_doc_number,
    -- Characters 1–12: the event document's own number.

    nullif(trim(substr(line, 13, 12)), '')           as registration_number,
    -- Characters 13–24: the registration the event acts on. Joins to
    -- stg_sunbiz__fic_filings.registration_number. nullif(x, '') makes a
    -- blank a true NULL on both numbers, so that the not_null tests on them
    -- can fail: an event with no registration number would cancel nothing.

    try_to_number(substr(line, 222, 5))              as event_seq,
    -- Characters 222–226: the event's sequence number on its registration.
    -- (Characters 25–216 repeat the fictitious name, and 217–221 count the
    -- event's actions.)

    try_to_date(substr(line, 232, 8), 'MMDDYYYY')    as event_date,
    -- Characters 232–239: the date the event was filed, month first.

    try_to_number(substr(line, 240, 5))              as action_seq,
    -- Characters 240–244: this action's number within the event.

    nullif(upper(trim(substr(line, 245, 3))), '')    as action_code,
    -- Characters 245–247: REN renewal, CAN cancellation, CHF change of the
    -- registration's address, CHO change of an owner, ADD an owner added,
    -- DEL an owner removed, AME amendment.

    source_kind,                                     -- 'quarterly' or 'daily'
    published_on,                                    -- the date the state published the file
    source_file,                                     -- provenance: the exact file
    loaded_at                                        -- provenance: when we loaded it

from source
where length(line) = 762
-- Keep only a line of exactly the documented length.
