-- ---------------------------------------------------------------------------
-- int_fictitious_name_links.sql: which company does each company owner of a
-- fictitious name point at?
--
-- A fictitious name is a name a business trades under that is not its
-- registered name. Its registration lists up to ten owners, and the state
-- marks each one P (a person) or C (a company). This model takes ONLY the
-- owners marked C and looks for the registered company each one is. An
-- owner who is a person is never read here: that row stops at staging.
--
-- Two ways to find the company, and the record decides which applies:
--
--   1. BY DOCUMENT NUMBER. The registration carries each company owner's
--      "charter number", which for a company registered in Florida is its
--      Sunbiz document number. 99.9% of company owners give one. The link is
--        CONFIRMED  (matched_on = document_number) when a company has that
--                   document number AND the owner's name agrees with that
--                   company's name. Agreeing means the same namesake key,
--                   the looser key of ruling R30: capitals, punctuation,
--                   a leading THE, AND versus &, and trailing legal
--                   suffixes do not count. Two fields of the state's own
--                   record then say the same thing. Two EMPTY keys do not
--                   agree: a name made only of legal-form words has nothing
--                   left to compare
--        AMBIGUOUS  when a company has that number and the names differ
--                   (owner_name_differs). The number may be mistyped, or the
--                   company may have changed its name since. We can't tell
--                   which, so the company is offered and not confirmed
--        NO_MATCH   when no company we hold has that number
--                   (owner_number_not_in_register). The name is NOT then
--                   tried: the record named its company by number, and a
--                   namesake found by name would be some other company
--   2. BY NAME AND ZIP CODE, only when the owner gave no number at all.
--      This is the rule of rulings R1, R2, R29 and R30, the same macro the
--      other four link models call (macros/company_matching.sql). One more
--      caution here: the owner's name field is 55 characters wide, and a
--      longer name is cut off. A name that fills the field may be only the
--      start of a name, so a link made on it is never CONFIRMED
--      (owner_name_cut_short).
--
-- On top of both, two rules that can only lower a link to AMBIGUOUS:
--   - ruling R2: a registration filed before the company's own filing date
--     is never CONFIRMED (before_company_filed), nor is one whose date is
--     unknown (date_unknown). The macro applies this to the name links, and
--     STEP 4 applies the same rule to the number links.
--   - owners_changed_since: an owner was added, removed or changed in a
--     daily file published after the row we hold (the column
--     roster_changed_since of int_fictitious_name_status). The owner list
--     is then out of date, and no link on that registration is confirmed.
--
-- No names (ruling R4): an owner's name is used to compute the match and is
-- not written to this table. Neither is the fictitious name.
--
-- Columns (the same seven as every link model):
--   source_record_id  the registration number, e.g. G00000000000
--   party_seq         which owner block on that registration, 1 to 10
--   document_number   the company's Sunbiz document number; NULL on NO_MATCH
--   link_status       CONFIRMED / AMBIGUOUS / NO_MATCH
--   matched_on        document_number, name_zip or unique_name on a CONFIRMED row, else NULL
--   link_reason       why the row got its status
--   source_date       the date the registration was filed
--
-- Grain: one row per company owner per candidate company. A CONFIRMED owner
-- has exactly one row.
--
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_FICTITIOUS_NAME_LINKS.
-- ---------------------------------------------------------------------------


with registrations as (
    -- STEP 1: one row per registration, for its filed date and for whether
    -- its owners changed after the row we hold.
    select
        registration_number,
        filed_date,
        -- Already NULL when the source's date is missing or impossible.
        roster_changed_since
        -- TRUE when an owner was added, removed or changed after the row we hold.
    from {{ ref('int_fictitious_name_status') }}
),

company_owners as (
    -- STEP 2: the owners the state marks as companies, and nobody else.
    select
        o.registration_number                        as source_record_id,
        o.owner_seq                                  as party_seq,
        {{ name_key('o.owner_name') }}               as source_name_key,
        -- The owner's name simplified the same way company names are. It
        -- lives only inside this query: nothing below outputs it.
        coalesce(o.owner_zip5, o.owner_zip)          as source_zip5,
        -- coalesce returns its first value that is not NULL. owner_zip5 is
        -- the first five characters of the ZIP field, NULL when they are
        -- blank. If something still follows the blanks, that leftover is
        -- passed on, so the macro sees a ZIP code it can't read (ruling R29)
        -- and does not treat the owner as having given none.
        r.filed_date                                 as source_date,
        o.owner_charter_number,
        -- The company's document number as the registration gives it, NULL when it gives none.
        length(o.owner_name) >= 55                   as fills_the_field,
        -- TRUE when the owner's name is as long as its field, 55 characters,
        -- and so may have been cut off. Not output.
        r.roster_changed_since
    from {{ ref('stg_sunbiz__fic_owners') }} as o
    inner join registrations as r
        on r.registration_number = o.registration_number
    where o.is_company
    -- The one line that keeps people out of everything past staging.
),

numbered as (
    -- STEP 3: owners that gave a number, each next to the company that has
    -- that document number, if any. A document number is unique, so this
    -- join finds at most one company and adds no rows.
    select
        o.source_record_id,
        o.party_seq,
        o.source_date,
        c.document_number,
        c.file_date                                  as company_file_date,
        {{ namesake_key(match_key('o.source_name_key')) }} = {{ namesake_key('c.match_key') }}
            and {{ namesake_key(match_key('o.source_name_key')) }} <> ''                      as name_agrees
        -- TRUE when the owner's name and the company's registered name have
        -- the same namesake key, and that key is not empty. A name made only
        -- of legal-form words, such as INC, has an empty key, and two empty
        -- keys are equal without either being a name. NULL when no company
        -- was found.
    from company_owners as o
    left join {{ ref('int_company_match_keys') }} as c
        on c.document_number = o.owner_charter_number
    where o.owner_charter_number is not null
),

by_number as (
    -- STEP 4: the outcome for an owner that gave a number. Read the
    -- branches top to bottom: the first one that fits wins.
    select
        source_record_id,
        party_seq,
        document_number,
        case
            when document_number is null                              then 'owner_number_not_in_register'
            -- No company we hold has this document number. It may be a
            -- company formed after our company files were published, a
            -- company registered in another state, or a mistyped number.
            when not coalesce(name_agrees, false)                     then 'owner_name_differs'
            -- A company has the number, and its name is not the owner's name.
            -- coalesce turns "can't compare" (an owner block with no name
            -- gives NULL) into "does not agree", so a missing name can never
            -- slip past this branch.
            when source_date is null or company_file_date is null     then 'date_unknown'
            -- Ruling R2 can't be checked without both dates.
            when source_date < company_file_date                      then 'before_company_filed'
            -- Ruling R2: the registration is older than the company.
            else 'document_number'
        end                                          as link_reason,
        source_date
    from numbered
),

source_names as (
    -- STEP 5: owners that gave NO number, as the five columns the linking
    -- macro expects.
    select
        source_record_id,
        party_seq,
        source_name_key,
        source_zip5,
        source_date
    from company_owners
    where owner_charter_number is null
),

by_name as (
    -- STEP 6: rulings R1, R2, R29 and R30 for those owners. The macro
    -- writes its own CTEs and a final SELECT, so it sits inside this CTE
    -- behind a WITH of its own; `true` means "this source has a ZIP code".
    with {{ link_to_companies('source_names', true) }}
),

linked as (
    -- STEP 7: both kinds of link in one shape.
    select
        source_record_id,
        party_seq,
        document_number,
        case
            when link_reason = 'owner_number_not_in_register' then 'NO_MATCH'
            when link_reason = 'document_number'              then 'CONFIRMED'
            else 'AMBIGUOUS'
        end                                          as link_status,
        link_reason,
        source_date,
        false                                        as cut_short
        -- A cut-off name cannot confirm a number link by mistake: it fails
        -- the name check of STEP 4 and is AMBIGUOUS there already.
    from by_number

    union all

    select
        n.source_record_id,
        n.party_seq,
        n.document_number,
        n.link_status,
        n.link_reason,
        n.source_date,
        coalesce(o.fills_the_field, false)           as cut_short
        -- TRUE when this name link was made on a name that fills its field.
    from by_name as n
    left join company_owners as o
        on  o.source_record_id = n.source_record_id
        and o.party_seq = n.party_seq
)

-- STEP 8: two last cautions. The registration's owners changed after the row
-- we hold: nothing on it stays CONFIRMED. And a name link made on a name
-- that fills its 55-character field is not CONFIRMED either.
select
    l.source_record_id,
    l.party_seq,
    case when l.link_status = 'NO_MATCH' then null else l.document_number end as document_number,
    -- The company's Sunbiz document number. NULL on a NO_MATCH row.
    case
        when l.link_status = 'CONFIRMED' and (r.roster_changed_since or l.cut_short) then 'AMBIGUOUS'
        else l.link_status
    end                                              as link_status,
    -- CONFIRMED, AMBIGUOUS or NO_MATCH. Never a yes/no (CLAUDE.md rule 3).
    case
        when l.link_status = 'CONFIRMED' and not r.roster_changed_since and not l.cut_short then l.link_reason
    end                                              as matched_on,
    -- document_number, name_zip or unique_name on a CONFIRMED row; NULL otherwise.
    case
        when l.link_status = 'CONFIRMED' and r.roster_changed_since then 'owners_changed_since'
        when l.link_status = 'CONFIRMED' and l.cut_short            then 'owner_name_cut_short'
        else l.link_reason
    end                                              as link_reason,
    l.source_date
    -- The date the registration was filed, carried so R2 can be re-checked by a test.
from linked as l
inner join registrations as r
    on r.registration_number = l.source_record_id
