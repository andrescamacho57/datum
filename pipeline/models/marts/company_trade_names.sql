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
--   - A registration owned by a company AND a person is kept for its
--     company, with one exception: when the trade name holds two or more
--     pieces of that person's name (or the one word, when the name has only
--     one), the trade name is taken to be a person's name, and the
--     registration is left out (STEP 3). An initial and the endings JR, SR,
--     II, III and IV count as a piece only beside a real word of the name:
--     a family name with JR is a person's name, and an initial alone is not.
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

person_words as (
    -- STEP 3a: for each PERSON who co-owns a registration, the pieces of the
    -- person's name, and among them the words that can tell a name apart.
    -- The name is read here to make the comparison and is not output.
    select
        o.registration_number,
        o.owner_seq,
        {{ name_key('o.owner_name') }}               as all_pieces,
        -- Every piece of the name, initials and endings included.
        -- "ROE, RICHARD Q JR" becomes ROE RICHARD Q JR.
        trim(regexp_replace(
            regexp_replace({{ name_key('o.owner_name') }}, '\\b(JR|SR|II|III|IV|[A-Z0-9])\\b', ''),
            ' +', ' '))                              as name_words
        -- name_key writes the name in capitals with single spaces. The inner
        -- regexp_replace removes every one-letter word (an initial) and the
        -- endings JR, SR, II, III and IV: \\b is the edge of a word, and the
        -- backslash is typed twice because SQL text uses one to escape the
        -- next character. The outer one closes the gaps that leaves.
        -- "ROE, RICHARD Q JR" becomes ROE RICHARD.
    from {{ ref('stg_sunbiz__fic_owners') }} as o
    where not o.is_company
      and o.owner_name is not null
),

named_after_a_person as (
    -- STEP 3b: registrations whose trade name holds a person co-owner's
    -- name: two or more pieces of it, at least one of them a word that can
    -- tell a name apart, or the only such word when the name has one. One
    -- row per such registration.
    -- Two pieces, and not every piece: a person is often written with a
    -- middle name that the trade name leaves out. One shared word is not
    -- enough when the name has two: a family name alone is part of many
    -- business names, and of many company names too (question Q77). A
    -- family name with JR, or with the person's initial, is two pieces, and
    -- the registration is left out (review of leg F1, round 2).
    select distinct
        w.registration_number
    from person_words as w
    inner join {{ ref('stg_sunbiz__fic_filings') }} as f
        on f.registration_number = w.registration_number
    where w.name_words <> ''
      -- A name made only of initials has no word left to compare.
      and array_size(array_intersection(
              array_distinct(split(w.all_pieces, ' ')),
              array_distinct(split({{ name_key('f.fictitious_name') }}, ' '))
          )) >= least(2, array_size(array_distinct(split(w.name_words, ' '))))
      -- The trade name holds two pieces of the person's name, or one when
      -- the name has only one word.
      and array_size(array_intersection(
              array_distinct(split(w.name_words, ' ')),
              array_distinct(split({{ name_key('f.fictitious_name') }}, ' '))
          )) >= 1
      -- ... and at least one of them is a word that can tell a name apart,
      -- so an initial and JR together are not taken for a name.
    -- split cuts a text into an array of words, and array_distinct counts a
    -- repeated word once. array_intersection keeps the words that are in
    -- both arrays, and array_size counts them. least(2, n) is 2 for a name
    -- of two or more words and 1 for a name of one word.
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
left join named_after_a_person as p
    on p.registration_number = c.registration_number
left join fictitious_name_files as m
    on m.source_file = r.source_file
-- LEFT JOIN on the manifest: a row whose file had no manifest row would keep
-- a NULL fetch time, and the not_null test on fetched_at would then stop
-- the build, where an inner join would quietly drop the row.
where p.registration_number is null
-- Keep a registration only when STEP 3 did NOT find it.
