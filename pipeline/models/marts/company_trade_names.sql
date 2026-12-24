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
--   - A registration that the newest list of the state's register leaves out
--     has no row, unless a daily file sent it after the last day that list
--     covers (int_fictitious_name_status).
--   - A registration the state marks active while also giving it a
--     cancellation date is left out: we can't say what that means (the same
--     caution as ruling R7).
--   - Of the registration's address, three values and no others (leg F3,
--     rule P1 of docs/prompts/trade_name_places.md): the county it names,
--     and the city and the first five digits of the zip code of the mailing
--     address it gave. No street line, no state and no country is selected
--     here. A street line of a mailing address can be a person's home.
--     assert_trade_names_hold_only_the_approved_columns.sql fails the build
--     when this table holds any column beyond the thirteen listed below.
--
-- What a row says: "this company is registered with the state to trade
-- under this name". It is what the register says, and nothing more. It does
-- not say the company uses the name, or that a shop with that name on its
-- sign is run by this company. The county is the county the registration
-- names. The city and the zip code are those of the MAILING address the
-- registration gave, which is not always where a shop stands.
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
--   registration_county        the county the registration names, as the file
--                              writes it, MULTIPLE included (leg F3, rule P2)
--   mailing_city               the city of the mailing address the registration
--                              gave. NULL when that address is not in Florida
--                              (rule P3)
--   mailing_zip                the first five digits of that address's zip
--                              code. NULL when the address is not in Florida,
--                              or when the zip code does not begin with five
--                              digits (rules P2 and P3)
--   linked_by_document_number  TRUE when the registration names the company by
--                              its document number, FALSE when the link came
--                              from the name and zip code rule (leg J1). A
--                              report shows only the first kind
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
    select
        source_record_id                             as registration_number,
        document_number,
        boolor_agg(matched_on = 'document_number')   as linked_by_document_number
        -- Leg J1: TRUE when the registration names this company by its
        -- document number (the owner's charter number), and FALSE when the
        -- only CONFIRMED link came from the name and zip code rule. A report
        -- shows a trade name only on the first kind (Andres, Dec 17, 2026).
        -- BOOLOR_AGG is TRUE when any row of the group is TRUE: a company in
        -- two owner blocks gets one row, linked by number if either block is.
    from {{ ref('int_fictitious_name_links') }}
    where link_status = 'CONFIRMED'
    -- CONFIRMED only. This compares with the literal word, as every flag
    -- test does, and never with a setting.
    group by source_record_id, document_number
    -- One row per company per registration, as SELECT DISTINCT gave before.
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
        s.source_file,

        f.county                                     as registration_county,
        -- Leg F3, rule P2: the county as the file writes it. MULTIPLE stays
        -- MULTIPLE, and it is kept whatever state the mailing address is in.
        -- Staging has already turned a blank into a NULL.

        case when f.state = 'FL' then f.city end     as mailing_city,
        -- Rule P3: the city of the mailing address, and only when that
        -- address is in Florida. A CASE with no ELSE gives NULL, so an
        -- address in another state, or one with no state, has no city here.
        -- A city of the same name in another state would otherwise agree
        -- with a Florida place by accident. The state is read for this one
        -- test and is not a column of the mart.

        case
            when f.state = 'FL' and regexp_like(left(f.zip, 5), '[0-9]{5}')
                then left(f.zip, 5)
        end                                          as mailing_zip
        -- Rules P2 and P3: the first five characters of the zip code when
        -- all five are digits, and NULL otherwise. regexp_like must match
        -- the WHOLE text it is given, so a zip code of four characters fails
        -- it, and so does one that begins with a letter. A nine-digit zip
        -- code keeps its first five. A zip code that can't be read is said
        -- to be missing and is never filled in (CLAUDE.md rule 3).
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
    m.is_approximate                                 as fetched_at_is_approximate,

    r.registration_county,
    r.mailing_city,
    r.mailing_zip,
    -- Leg F3: the three values of rule P1, worked out in STEP 2. They are
    -- the last three columns, so the nine before them stand where they stood.

    c.linked_by_document_number
    -- Leg J1, from STEP 1: whether the registration names this company by
    -- its document number. Last, so every column before it stands where it stood.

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
