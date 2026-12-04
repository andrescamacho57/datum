-- ---------------------------------------------------------------------------
-- assert_trade_names_never_hold_a_person.sql: a SINGULAR test (returns the
-- BAD rows; zero rows = PASS).
--
-- The privacy rule of leg F1 (docs/prompts/fictitious_names.md): an owner of
-- a fictitious name can be a person, and a person's name, and any
-- registration whose only owner is a person, never leaves raw and staging.
-- The mart company_trade_names is built to keep that rule. This test checks
-- the RESULT on its own, reading staging again:
--
--   1. Every row of the mart stands on an owner block that the state marks
--      C (a company) and that is CONFIRMED to the row's company. A row
--      without one would be a trade name hung on a company through a
--      person, or through no owner at all.
--   2. No row belongs to a registration with no owner block marked C. This
--      is the rule's own wording: a registration whose only owner is a
--      person. Branch 1 already implies it, and it is written out so that a
--      failure names the rule that broke.
--   3. No row belongs to a registration that has ANY owner block the state
--      does not mark C: a person, or a block with no mark. The mart keeps a
--      trade name only when every owner of its registration is a company.
--      Earlier versions kept a registration owned by a company and a person
--      unless the trade name held the person's name, and three rounds of
--      review each found a name the word rule let through. This test, like
--      the mart, now reads no owner's name.
--   4. No row belongs to a registration with more owners than its line
--      shows: the state's more-than-ten mark, an owner count above the
--      filled owner blocks, or a count that can't be read. An owner we
--      can't see may be a person.
--
-- What it can't see: a trade name that only companies own and that still
-- holds some person's name, such as a founder's. Nothing in the file marks
-- one (question Q77 in docs/open_questions.md).
--
-- The state's letter is compared with the literal 'C' here, and not with
-- the staging column is_company: a test that read the same switch as the
-- model would agree with whatever the switch says (the reasoning of ruling
-- R28).
--
-- The other half of the rule, that no table past staging has a column named
-- like a person's name, is assert_no_name_columns_past_staging.sql.
-- ---------------------------------------------------------------------------

with mart as (
    select document_number, registration_number
    from {{ ref('company_trade_names') }}
),

owners as (
    -- Every owner block, with the state's own letter. No name is read.
    select registration_number, owner_seq, owner_name_format
    from {{ ref('stg_sunbiz__fic_owners') }}
),

company_blocks_confirmed as (
    -- Each (registration, company) that a block marked C is CONFIRMED to.
    select distinct
        l.source_record_id as registration_number,
        l.document_number
    from {{ ref('int_fictitious_name_links') }} as l
    inner join owners as o
        on  o.registration_number = l.source_record_id
        and o.owner_seq = l.party_seq
    where l.link_status = 'CONFIRMED'
      and o.owner_name_format = 'C'
),

blocks_per_registration as (
    -- For each registration: its filled owner blocks, and how many of them
    -- are marked C.
    select
        registration_number,
        count(*)                                     as filled_blocks,
        count_if(owner_name_format = 'C')            as blocks_marked_c
        -- count_if skips a NULL mark, so a block with no mark is not counted as a company.
    from owners
    group by registration_number
),

registrations as (
    -- Each registration's own count of owners and its more-than-ten mark,
    -- next to what its owner blocks show.
    select
        f.registration_number,
        f.owner_count,
        f.more_than_ten_owners,
        coalesce(b.filled_blocks, 0)                 as filled_blocks,
        coalesce(b.blocks_marked_c, 0)               as blocks_marked_c
    from {{ ref('stg_sunbiz__fic_filings') }} as f
    left join blocks_per_registration as b
        on b.registration_number = f.registration_number
)

select m.document_number, m.registration_number, '1 no company owner block is CONFIRMED to this company' as broken_rule
from mart as m
left join company_blocks_confirmed as c
    on  c.registration_number = m.registration_number
    and c.document_number = m.document_number
where c.registration_number is null

union all
select m.document_number, m.registration_number, '2 the registration has no owner marked as a company'
from mart as m
left join registrations as r
    on r.registration_number = m.registration_number
where coalesce(r.blocks_marked_c, 0) = 0
-- Also true when the registration is not in staging at all.

union all
select m.document_number, m.registration_number, '3 the registration has an owner the state does not mark as a company'
from mart as m
inner join registrations as r
    on r.registration_number = m.registration_number
where r.blocks_marked_c < r.filled_blocks

union all
select m.document_number, m.registration_number, '4 the registration has more owners than its line shows'
from mart as m
inner join registrations as r
    on r.registration_number = m.registration_number
where r.more_than_ten_owners = 'Y'
   or r.owner_count is null
   or r.owner_count > r.filled_blocks
