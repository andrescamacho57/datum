-- ---------------------------------------------------------------------------
-- int_federal_liens_status.sql: is each federal tax lien open or closed?
--
-- The rule (ruling R6): a lien is OPEN if it is in the latest quarterly
-- snapshot or in a daily filings file published after it, and no certificate
-- of release (action code COR) is later than that file. The snapshot lists
-- only liens the state considers active, so being in it means "active on the
-- snapshot date"; the daily events files then say what was released after.
--
-- A lien the latest snapshot does not hold is closed: the state has dropped it
-- from its active list, most often because it ran out. One case looks the same
-- and is not: a lien filed so close to the snapshot that the snapshot was cut
-- before it arrived. The October 2026 list is dated Oct 3 and its newest lien
-- was filed on Oct 1. So a lien from a daily file is closed this way only when
-- the state published it before the last day the snapshot covers (STEP 6,
-- question Q155).
--
-- A lien whose expiration date has passed is closed too, unless a refiling is
-- on record (ruling R38). The state takes a lapsed lien off its next list, so
-- without this rule a lien that ran out after the newest list would stay open
-- here for up to three months.
--
-- Where the status comes from (ruling R5): the FILINGS file only. The status
-- letter repeated on debtor and secured-party rows is ignored.
--
-- A certificate of DISCHARGE (COD) does not close a lien (ruling R6). A
-- discharge normally frees one piece of property and leaves the lien on the
-- rest, so its date is carried as a fact and the lien stays as it was.
--
-- Records we can't explain produce no flag (ruling R7). They are marked
-- is_unexplained = TRUE here, and the flags mart skips them:
--   - an active lien that carries a cancellation date
--   - a lien with a debtor or secured-party row whose status is C, a value
--     the state's layout does not list
--   - a lien that is still in the active snapshot although the state had
--     its certificate of release by then: the release is in the snapshot's
--     own events file, or in a daily file from before the last day the
--     snapshot covers (STEP 4a; two liens in October 2026: a release, then an
--     amendment, and the state still lists them). This third case is this
--     model's own cautious addition, in the spirit of R7.
--
-- No names: this model reads filings and events, which hold none.
--
-- Grain: one row per lien (filing_doc_number is unique).
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_FEDERAL_LIENS_STATUS.
-- ---------------------------------------------------------------------------


with filing_rows as (
    -- STEP 1: one row per lien: the newest published row for it.
    select
        filing_doc_number,
        filing_date,
        filing_status,                               -- A active, L lapsed, T terminated (the authority, ruling R5)
        cancellation_date,                           -- NULL on every lien but one
        expiration_date,                             -- the day the lien lapses, unless the IRS files it again
        source_kind,                                 -- 'quarterly' or 'daily'
        published_on,                                -- the date the state published the file the lien is in
        source_file,
        max(iff(source_kind = 'quarterly', 1, 0)) over (partition by filing_doc_number, published_on) = 1 as is_in_the_list
        -- Is the lien also in the list of that date? Its daily file wins the
        -- row then, and STEP 4a still has to know how far the list reached.
    from {{ ref('stg_sunbiz__flr_filings') }}
    qualify row_number() over (
        partition by filing_doc_number
        order by {{ newest_state_file_first() }}
    ) = 1
),

snapshots as (
    -- STEP 2: one row per quarterly snapshot loaded, with how far it reaches.
    -- Staging reads each snapshot's own date from its file name (ruling R26).
    select
        published_on                                 as snapshot_date,
        max(source_file)                             as snapshot_file,
        -- The name of its filings file. A snapshot is one filings file, so
        -- all its rows name the same one.
        max(case when filing_date <= published_on then filing_date end) as covers_to
        -- The day the newest lien in the snapshot was filed. The snapshot
        -- holds nothing that was filed later, whatever its own date says. The
        -- case leaves out a filing date mistyped into the future.
    from {{ ref('stg_sunbiz__flr_filings') }}
    where source_kind = 'quarterly'
    group by published_on
),

latest_snapshot as (
    -- The newest of them. A lien that is only in an older one is no longer "in
    -- the latest snapshot", and STEP 6 closes it. A snapshot that arrives cut
    -- short would make its missing liens look closed, so the tests on the lists
    -- (macros/state_lists.sql) hold this model back.
    select snapshot_date, snapshot_file, covers_to
    from snapshots
    qualify row_number() over (order by snapshot_date desc) = 1
),

lien_events as (
    -- STEP 3: release and discharge events, one row each. The same event can
    -- sit in more than one file, so the rows are de-duplicated by the
    -- event's own document number, keeping the first time it was published.
    select
        filing_doc_number,                           -- the lien the event acts on
        event_doc_number,
        action_code,                                 -- COR = certificate of release, COD = certificate of discharge
        event_filing_date,                           -- the day the event was filed with the state
        source_kind,                                 -- 'quarterly' or 'daily'
        published_on,                                -- the date the state published the file the event is in
        source_file
    from {{ ref('stg_sunbiz__flr_events') }}
    where action_code in ('COR', 'COD')
    qualify row_number() over (
        partition by filing_doc_number, event_doc_number, action_code
        order by published_on, iff(source_kind = 'quarterly', 0, 1), loaded_at    -- the list of a date is older than its daily file
    ) = 1
),

snapshot_releases as (
    -- STEP 4: the releases each snapshot holds in its own events file. STEP 3
    -- keeps the first file of an event, so it can no longer say this.
    select distinct filing_doc_number, event_doc_number, published_on
    from {{ ref('stg_sunbiz__flr_events') }}
    where action_code = 'COR' and source_kind = 'quarterly'
),

lien_releases as (
    -- STEP 4a: every release of a lien we hold, and whether it is later than
    -- the file the lien's own row came from.
    select
        f.filing_doc_number,
        e.event_filing_date,
        e.published_on,
        e.source_file,
        case
            when h.filing_doc_number is not null then false
            -- The snapshot that lists the lien as active holds the release
            -- too, so the state knew of it.
            when f.is_in_the_list and e.source_kind = 'daily'
                then e.published_on >= coalesce(s.covers_to, f.published_on)
            -- The lien is in a snapshot and the release in a daily file. The
            -- snapshot can be dated a few days after the last thing in it, so
            -- a daily file from those days is later, whatever the two dates
            -- say. The last day itself counts as later too, because it may be
            -- only partly in the snapshot. What counts is the day the state
            -- published the release. One that was filed before the last day
            -- and published after it is news to the snapshot.
            else e.published_on > f.published_on
        end                                          as is_later
    from filing_rows as f
    inner join lien_events as e
        on  e.filing_doc_number = f.filing_doc_number
        and e.action_code = 'COR'
    left join snapshots as s
        on s.snapshot_date = f.published_on
    left join snapshot_releases as h
        on  h.filing_doc_number = e.filing_doc_number
        and equal_null(h.event_doc_number, e.event_doc_number)   -- like =, and two NULLs are equal
        and h.published_on = f.published_on
),

releases as (
    -- STEP 4b: per lien, the later releases and the earlier ones.
    --
    -- Open or closed is decided on a release EVENT existing, never on its
    -- date. Staging reads the date with try_to_date, which gives NULL when
    -- the text is not a date, so a rule that waited for a date would leave a
    -- released lien open, and an open federal lien is shown to a contractor.
    select
        filing_doc_number,
        count_if(is_later) > 0                       as has_later_release,
        -- A release that is news to the file that lists the lien (STEP 4a):
        -- this is the "later COR" of ruling R6. count_if counts the rows where the
        -- condition is true; "> 0" turns the count into TRUE or FALSE.
        count_if(not is_later) > 0                   as has_earlier_release,
        -- A release that was already on record when the state published the
        -- lien as active. See "Records we can't explain" in the header.
        min(case when is_later then event_filing_date end) as released_on,
        -- The filing date of the first later release, for the report's
        -- wording ONLY. NULL when there is none, or when its date is unreadable.
        min_by(source_file,
               case when is_later
                    then to_char(coalesce(event_filing_date, '9999-12-31'::date), 'YYYYMMDD')
                         || '|' || to_char(published_on, 'YYYYMMDD')
                         || '|' || source_file
               end)                                  as release_source_file
        -- min_by(a, b) returns the value of a on the row where b is
        -- smallest: here, the file holding that first later release. Rows
        -- where b is NULL are ignored, which is how earlier releases drop out.
        --
        -- b is a FULL ordering written as one piece of text. Two releases
        -- can only tie when they are in the same file, so the same file is
        -- named on every run:
        --   1. the release's filing date (a release with no readable date
        --      is given the year 9999: it sorts last and still names its file)
        --   2. then the date its file was published, earliest first
        --   3. then the file name itself
        -- Dates written as YYYYMMDD sort as text in the same order as dates.
        -- The file decides fetched_at in company_flags, so an arbitrary pick
        -- here would make a flag's fetch time change between runs.
    from lien_releases
    group by filing_doc_number
),

refilings as (
    -- STEP 4c: per lien, the latest notice of refiling. The state writes RNC
    -- or RNL for it.
    select
        filing_doc_number,
        max(event_filing_date)                       as refiled_on
        -- For the report's wording only. NULL when no date could be read, and
        -- the lien still counts as refiled.
    from {{ ref('stg_sunbiz__flr_events') }}
    where action_code in ('RNC', 'RNL')
    group by filing_doc_number
),

files_through as (
    -- STEP 4d: the last day the lien files loaded cover (macros/flag_rules.sql).
    -- A lien is past its expiration date when the date lies before this day.
    -- Today's date would not do: a refiling made after this day is not in the
    -- files, so a lien that ran out since then can't be called closed.
    {{ lien_files_through_rows() }}
),

discharges as (
    -- STEP 5: per lien, the latest certificate of discharge, whenever it
    -- was published.
    select
        filing_doc_number,
        max(event_filing_date) as discharge_recorded_on
    from lien_events
    where action_code = 'COD'
    group by filing_doc_number
),

odd_party_rows as (
    -- Liens with a debtor or secured-party row whose status letter is C
    -- (ruling R7). A row from a file older than the one the lien itself came
    -- from is left out: a newer snapshot replaces the older one, party rows
    -- included.
    select distinct f.filing_doc_number
    from filing_rows as f
    inner join (
        select filing_doc_number, source_kind, published_on from {{ ref('stg_sunbiz__flr_debtors') }} where filing_status = 'C'
        union all
        select filing_doc_number, source_kind, published_on from {{ ref('stg_sunbiz__flr_secured') }} where filing_status = 'C'
    ) as p
        on  p.filing_doc_number = f.filing_doc_number
        and not {{ state_file_is_older('p', 'f') }}
),

reasons as (
    -- STEP 6: why each lien is closed. NULL = it is open.
    select
        f.filing_doc_number,
        case
            when f.filing_status <> 'A'              then 'filing_status_not_active'
            -- Ruling R5: the filings file says lapsed or terminated.

            when r.has_later_release                 then 'certificate_of_release'
            -- A certificate of release is later than the file that lists the
            -- lien (STEP 4a, ruling R6), whether or not its date could be read. A lien with no
            -- release at all has no row in releases, so this is NULL, which a
            -- case treats as "not true". It stands before the next line
            -- because a certificate says more than a gap in a list.

            when f.published_on < s.snapshot_date
                 and (f.source_kind = 'quarterly' or f.published_on < s.covers_to)
                                                     then 'not_in_latest_snapshot'
            -- The newest row we hold for this lien is older than the latest
            -- snapshot, so that snapshot does not list it. A lien from a daily
            -- file must also have been published before the day of the
            -- snapshot's newest lien, because that last day may be only partly
            -- in it and nothing later is in it.

            when f.expiration_date < t.through_date
                 and f.expiration_date > f.filing_date
                 and n.filing_doc_number is null     then 'past_expiration_date'
            -- Ruling R38. The second line leaves a mistyped date alone: a lien
            -- can't run out before it was filed. The third is TRUE when no
            -- refiling is on record. This reason stands last, so a lien with a
            -- release, or one the state's list dropped, keeps the reason it had.
        end                                          as closed_reason
    from filing_rows as f
    cross join latest_snapshot as s
    -- cross join = attach the single snapshot row to every lien.
    cross join files_through as t
    left join refilings as n
        on n.filing_doc_number = f.filing_doc_number
    left join releases as r
        on r.filing_doc_number = f.filing_doc_number
)

-- STEP 7: one row per lien, open or closed.
select
    f.filing_doc_number,
    f.filing_date,
    f.published_on                                   as lien_published_on,
    -- The date of the state file the lien is in: the snapshot date, or the
    -- date of the daily file that first carried it.

    iff(c.closed_reason is null, 'open', 'closed')   as lien_status,
    c.closed_reason,
    -- Why a closed lien is closed. NULL on an open lien.

    case when c.closed_reason = 'not_in_latest_snapshot' then s.snapshot_date end as missing_from_snapshot_on,
    case when c.closed_reason = 'not_in_latest_snapshot' then s.snapshot_file end as missing_from_snapshot_file,
    -- The date and the name of the snapshot that no longer lists the lien.
    -- NULL when the lien is open, or closed for another reason.

    case when c.closed_reason = 'past_expiration_date' then t.through_file end as no_refiling_in_file,
    -- The newest events file, which holds no refiling of a lien that ran out.
    -- NULL when the lien is open, or closed for another reason.

    r.released_on,
    -- The filing date of the certificate of release that closed it. For the
    -- report's wording only: NULL does not mean "not released".

    d.discharge_recorded_on,
    -- The date of any certificate of discharge. A fact to show, not a
    -- status: the lien is open or closed regardless of it (ruling R6).

    f.expiration_date,
    -- The date the state's file gives for the lien to run out (ruling R38).

    n.filing_doc_number is not null                  as is_refiled,
    n.refiled_on,
    -- Whether a refiling is on record, and the date of the latest one.

    (   f.cancellation_date is not null
     or o.filing_doc_number is not null
     or (coalesce(r.has_earlier_release, false) and not coalesce(r.has_later_release, false))
    )                                                as is_unexplained,
    -- TRUE = ruling R7 applies: produce no flag from this lien.
    -- coalesce(x, false): a lien with no release has no row in releases, so
    -- both marks are NULL there, and "false or NULL" would be NULL, not FALSE.

    case
        when f.cancellation_date is not null then 'cancellation_date_on_an_active_lien'
        when o.filing_doc_number is not null then 'party_row_with_status_c'
        when r.has_earlier_release and not r.has_later_release then 'release_recorded_before_the_snapshot_that_lists_it'
    end                                              as unexplained_reason,

    f.source_file                                    as filing_source_file,
    -- The state file the lien row came from (provenance; joins to the fetch manifest).

    r.release_source_file
    -- The state file the closing release came from. NULL on an open lien.

from filing_rows as f
inner join reasons as c        on c.filing_doc_number = f.filing_doc_number
cross join latest_snapshot as s
cross join files_through as t
left join releases as r        on r.filing_doc_number = f.filing_doc_number
left join discharges as d      on d.filing_doc_number = f.filing_doc_number
left join refilings as n       on n.filing_doc_number = f.filing_doc_number
left join odd_party_rows as o  on o.filing_doc_number = f.filing_doc_number
-- LEFT JOINs: most liens have no release, no discharge, no refiling and no odd row.
