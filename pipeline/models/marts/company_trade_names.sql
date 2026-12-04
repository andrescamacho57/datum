-- ---------------------------------------------------------------------------
-- company_trade_names.sql: the names a company is registered to trade under.
--
-- A fictitious name (a trade name, or DBA) is a name a business trades under
-- that is not its registered name. The state keeps a register of them, and
-- each registration names its owners. This mart holds one row for each
-- registration that a company owns, so that a search for the name on a
-- shop's sign can reach the company behind it (question Q66 in
-- docs/open_questions.md).
--
-- What reaches this table, and what does not:
--   - Only an owner the state marks as a company, and only when its link to
--     a registered company is CONFIRMED (int_fictitious_name_links). An
--     AMBIGUOUS or NO_MATCH link produces no row.
--   - A registration whose only owners are people has no company owner, so
--     it has no link and no row. No owner's name is in this table at all.
--   - A registration owned by a company AND a person has no row either
--     (STEP 3): every owner of a registration in this table is a company.
--     The first versions kept such a registration for its company unless
--     the trade name held the person's name, and each of the three rounds
--     of leg F1's review found another way of writing a name that the rule
--     let through. Whether a trade name holds a co-owner's name can't be
--     told reliably from its words. So this model reads no person's name
--     at all, and whether to bring those registrations back is question
--     Q77 in docs/open_questions.md.
--   - A registration with more owners than its line shows has no row: the
--     state's own owner count is above the owner blocks that are filled
--     in, or its more-than-ten mark is Y, or the count can't be read. An
--     owner we can't see may be a person.
--   - A registration the state marks active while also giving it a
--     cancellation date is left out: we can't say what that means (the same
--     caution as ruling R7).
--
-- What a row says: "this company is registered with the state to trade
-- under this name". It is what the register says, and nothing more. It does
-- not say the company uses the name, or that a shop with that name on its
-- sign is run by this company.
--
-- Columns:
--   document_number            the company's Sunbiz document number
--   trade_name                 the fictitious name, as registered
--   registration_number        the registration's own number, e.g. G00000000000
--   status                     active, cancelled or expired
--   filed_date                 the date the registration was filed
--   expiration_date            the date the registration expires
--   source_url                 the state's search page, where a reader looks the
--                              registration up by its number (ruling R9)
--   fetched_at                 when the file the row came from was fetched, UTC
--   fetched_at_is_approximate  TRUE when that time is an estimate
--
-- Grain: one row per company per registration. A registration owned by two
-- companies has two rows, and a company with three trade names has three.
--
-- Becomes the table DATUM.DEV_MARTS.COMPANY_TRADE_NAMES.
-- ---------------------------------------------------------------------------


with confirmed as (
    -- STEP 1: every company that is a CONFIRMED owner of a registration.
    -- distinct, because one company can sit in two owner blocks of the same
    -- registration, and it still gets one row.
    select distinct
        source_record_id                             as registration_number,
        document_number
    from {{ ref('int_fictitious_name_links') }}
    where link_status = 'CONFIRMED'
    -- CONFIRMED only. This compares with the literal word, as every flag
    -- test does, and never with a setting.
),

registrations as (
    -- STEP 2: the registration's own facts. The name comes from staging,
    -- and the status and the dates from the status model, which has already
    -- applied later cancellations and removed impossible dates.
    select
        s.registration_number,
        f.fictitious_name                            as trade_name,
        s.status,
        s.filed_date,
        s.expiration_date,
        s.source_file
    from {{ ref('int_fictitious_name_status') }} as s
    inner join {{ ref('stg_sunbiz__fic_filings') }} as f
        on f.registration_number = s.registration_number
    where not s.is_unexplained
    -- Leave out "active, with a cancellation date".
),

owner_blocks as (
    -- STEP 3a: for each registration, how many owner blocks are filled in,
    -- and how many of them the state does not mark as a company. No name is
    -- read: the mark alone is counted.
    select
        registration_number,
        count(*)                                     as filled_blocks,
        count_if(not is_company)                     as blocks_not_a_company
        -- is_company is TRUE only for the mark C. A person, and a block
        -- with no mark at all, both count here.
    from {{ ref('stg_sunbiz__fic_owners') }}
    group by registration_number
),

not_only_companies as (
    -- STEP 3b: the registrations that we can't say are owned by companies
    -- alone. One row per such registration (staging holds one row per
    -- registration, and the join finds at most one row of STEP 3a).
    select
        f.registration_number
    from {{ ref('stg_sunbiz__fic_filings') }} as f
    left join owner_blocks as o
        on o.registration_number = f.registration_number
    where coalesce(o.blocks_not_a_company, 0) > 0
       -- An owner that is a person, or that the state did not mark.
       or f.more_than_ten_owners = 'Y'
       -- The state says the registration has more owners than the ten its
       -- line has room for.
       or f.owner_count is null
       or f.owner_count > coalesce(o.filled_blocks, 0)
       -- The state's own count of owners is above the blocks filled in, or
       -- can't be read. Either way there may be an owner we don't see.
),

fictitious_name_files as (
    -- STEP 4: the fetch time of each fictitious-name file, from the fetch
    -- manifest (ruling R23).
    select
        source_file,                                 -- the file's name as raw writes it, e.g. FICFILE.TXT.gz
        fetched_at_utc,                              -- the fetch time, UTC
        is_approximate                               -- TRUE when that time is a modification time
    from {{ ref('stg_datum__fetch_manifest') }}
    where source = 'sunbiz_fic'
)

-- STEP 5: one row per company per registration.
select
    c.document_number,
    r.trade_name,
    c.registration_number,
    r.status,
    r.filed_date,
    r.expiration_date,

    '{{ var("sunbiz_fictitious_name_search_url") }}' as source_url,
    -- Ruling R9: no address leads to one registration, so the row cites the
    -- state's search page, and the registration number beside it is what a
    -- reader types there. The address is one project variable and one row
    -- of the seed search_page_sources, which a test compares it with.

    m.fetched_at_utc                                 as fetched_at,
    m.is_approximate                                 as fetched_at_is_approximate

from confirmed as c
inner join registrations as r
    on r.registration_number = c.registration_number
left join not_only_companies as p
    on p.registration_number = c.registration_number
left join fictitious_name_files as m
    on m.source_file = r.source_file
-- LEFT JOIN on the manifest: a row whose file had no manifest row would keep
-- a NULL fetch time, and the not_null test on fetched_at would then stop
-- the build, where an inner join would quietly drop the row.
where p.registration_number is null
-- Keep a registration only when STEP 3 did NOT find it: every owner we know
-- of is a company, and the state counts no owner beyond them.
