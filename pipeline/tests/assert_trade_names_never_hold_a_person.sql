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
--   3. No row's trade name holds the name of a person who co-owns the
--      registration: two or more words of that name, or its only word.
--      Initials and the endings JR, SR, II, III and IV are not counted as
--      words. This branch applies the mart's own rule, written another way
--      (one row per word, where the mart compares arrays), so it catches a
--      slip in the mart's SQL. It cannot catch a gap in the RULE: what the
--      rule leaves in is question Q77 in docs/open_questions.md, and the
--      unit test of the mart spells out by hand which rows must be absent.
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
    select document_number, registration_number, trade_name
    from {{ ref('company_trade_names') }}
),

owners as (
    -- Every owner block, with the state's own letter.
    select registration_number, owner_seq, owner_name, owner_name_format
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

registrations_with_a_company as (
    -- Each registration that has at least one block marked C.
    select distinct registration_number
    from owners
    where owner_name_format = 'C'
),

person_words as (
    -- One row per word of each person owner's name that can tell a name
    -- apart: a word of two letters or more that is not JR, SR, II, III or
    -- IV. split_to_table turns one text into one row per piece; lateral
    -- lets it read the row beside it.
    select distinct
        o.registration_number,
        o.owner_seq,
        w.value::varchar as word
    from owners as o,
        lateral split_to_table({{ name_key('o.owner_name') }}, ' ') as w
    where o.owner_name_format is distinct from 'C'
      -- Anything the state did not mark C is treated as a person.
      and o.owner_name is not null
      and length(w.value::varchar) >= 2
      and w.value::varchar not in ('JR', 'SR', 'II', 'III', 'IV')
),

person_words_checked as (
    -- Each of those words, next to whether the trade name of that
    -- registration holds it. Only registrations in the mart.
    select
        m.registration_number,
        m.trade_name,
        p.owner_seq,
        p.word,
        array_contains(p.word::variant, m.trade_name_words) as word_is_in_the_trade_name
        -- array_contains needs its first argument as a variant, Snowflake's
        -- type for "any value", hence ::variant.
    from (
        select distinct
            registration_number,
            trade_name,
            split({{ name_key('trade_name') }}, ' ') as trade_name_words
            -- The trade name in capitals with single spaces, cut into an
            -- array of its words.
        from mart
    ) as m
    inner join person_words as p
        on p.registration_number = m.registration_number
),

persons_named_in_the_trade_name as (
    -- A person owner with two or more words in the trade name, or with every
    -- word in it when the name has only one. One row per such person per
    -- trade name. The trade name is part of the group, so that if a
    -- registration ever had two rows with two names, each name would be
    -- judged on its own.
    select
        registration_number,
        trade_name,
        owner_seq
    from person_words_checked
    group by registration_number, trade_name, owner_seq
    having count_if(word_is_in_the_trade_name) >= least(2, count(*))
    -- count(*) is how many words the person's name has here, and the
    -- count_if how many of them the trade name holds.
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
left join registrations_with_a_company as r
    on r.registration_number = m.registration_number
where r.registration_number is null

union all
select m.document_number, m.registration_number, '3 the trade name holds two or more words of a person owner''s name, or its only word'
from mart as m
inner join (select distinct registration_number, trade_name from persons_named_in_the_trade_name) as p
    on  p.registration_number = m.registration_number
    and p.trade_name = m.trade_name
