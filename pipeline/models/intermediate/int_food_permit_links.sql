-- ---------------------------------------------------------------------------
-- int_food_permit_links.sql: which company runs the store of each food store
-- permit? (Ruling R32, leg N2.)
--
-- The permit list names no company. It gives the store's sign, its address,
-- and owner_key, a number that all permits of one holder share. So three
-- pieces of evidence are read, and each can name a company:
--   legal_name     the sign itself is a company's legal name, by ruling R31
--   tax_account    a tax account at the same street address in the same county
--                  and town, which ruling R31 ties to a company, carries the
--                  store's name: as its owner, as its store name, as the
--                  company's name or as one of its active trade names
--   permit_owner   the holder's OTHER permits. When the first two tied at least
--                  two of them, or one with the same sign, and 80 of 100 or
--                  more agree on one company, that company holds this one too
-- The first two name companies, and the third can only choose among those. It
-- names one itself when the first two name nobody. Whatever does not fit
-- together is AMBIGUOUS.
--
-- Left out: ice kiosks (type 510) and vending machines (515), which stand in
-- somebody else's store.
--
-- No names (ruling R4). Columns are those of every link model. source_date is
-- the day the permit list was downloaded: it holds today's permits, and says
-- nothing about when a store opened.
--
-- Grain: one row per permit per candidate company.
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_FOOD_PERMIT_LINKS.
-- ---------------------------------------------------------------------------

with permits as (
    select
        permit_number                                as record_id,
        to_date(regexp_substr(source_file, '[0-9]{4}-[0-9]{2}-[0-9]{2}')) as record_date,
        {{ name_key('store_name') }}                 as written_key,
        {{ name_before_tail('store_name') }}         as shorter_key,
        false                                        as name_may_be_cut,
        {{ house_number('street') }}                 as site_number,
        zip5                                         as site_zip5,
        upper(city)                                  as site_city,
        cast(null as varchar)                        as mail_number,
        cast(null as varchar)                        as mail_zip5,
        cast(null as varchar)                        as mail_city,
        cast(null as boolean)                        as is_mailed_outside_florida,
        -- The list has no mailing address. The columns from here on are this
        -- model's own.
        owner_key,
        county_name,
        zip5,
        {{ sign_key('store_name') }}                 as sign_key,
        {{ town_key('city') }}                       as town_key,
        {{ street_key('street') }}                   as street_key,
        {{ street_type('street') }}                  as street_type,
        {{ street_direction('street') }}             as street_direction
    from {{ ref('stg_fdacs__food_permits') }}
    where store_type_code not in ('510', '515')
),

{{ link_by_legal_name('permits') }},

linked_accounts as (
    select
        l.document_number,
        n.county_name,
        a.zip5,
        {{ town_key('a.city') }}                     as town_key,
        {{ street_key('a.street') }}                 as street_key,
        {{ street_type('a.street') }}                as street_type,
        {{ street_direction('a.street') }}           as street_direction,
        {{ sign_key('a.owner_name') }}               as owner_sign_key,
        {{ sign_key('a.store_name') }}               as store_sign_key,
        {{ sign_key('c.name_key') }}                 as company_sign_key,
        -- The day from which ruling R42 takes the account's company back: from the start, or
        -- once a bigger namesake came into being (ruling R46). NULL when it never does.
        iff(l.link_status <> 'CONFIRMED', to_date('0001-01-01'), l.bigger_namesake_on) as doubtful_since,
        l.newer_namesake_on
    from {{ ref('int_tax_account_links') }} as l
    inner join {{ ref('stg_tax_roll__accounts') }} as a on a.account_key = l.source_record_id
    inner join {{ ref('florida_counties') }} as n on n.county_number = a.county_number
    inner join {{ ref('entity_lookup') }} as c on c.document_number = l.document_number
    -- An account that ruling R42 took back still speaks here, and what it alone settles is
    -- taken back at the end (checked). Without it another company would get the permit.
    where (l.link_status = 'CONFIRMED' or l.link_reason = 'bigger_namesake')
      -- Ruling R37 is the weakest link of an account, and it settles no permit.
      and coalesce(l.matched_on, '') <> 'brand_tax_mail'
),

names_at_address as (
    -- Every name a company goes by at an address, one per row.
    select * exclude (owner_sign_key, store_sign_key, company_sign_key), owner_sign_key as known_as from linked_accounts
    union
    select * exclude (owner_sign_key, store_sign_key, company_sign_key), store_sign_key from linked_accounts
    union
    select * exclude (owner_sign_key, store_sign_key, company_sign_key), company_sign_key from linked_accounts
    union
    select a.* exclude (owner_sign_key, store_sign_key, company_sign_key), {{ sign_key('t.trade_name') }}
    from linked_accounts as a
    inner join {{ ref('company_trade_names') }} as t on t.document_number = a.document_number and t.status = 'active'
),

at_address as (
    select p.record_id, n.document_number, booland_agg(coalesce(n.doubtful_since <= p.record_date, false)) as is_doubtful
    from permits as p
    inner join names_at_address as n on n.county_name = p.county_name and n.street_key = p.street_key
    where {{ same_sign('p.sign_key', 'n.known_as') }}
      and {{ same_street('p', 'n') }}
      and {{ same_town('p', 'n') }}
      -- Ruling R46: the roll is older than the permit list. An account that a company formed
      -- between the two days would leave open says nothing about who holds the permit now.
      and coalesce(p.record_date < n.newer_namesake_on, true)
    group by p.record_id, n.document_number
),

named as (
    -- The companies that the permit's own evidence names, one row per company.
    select
        record_id,
        document_number,
        count_if(evidence = 'legal_name') > 0        as by_name,
        count_if(evidence = 'tax_account') > 0       as by_account
    from (
        select record_id, document_number, 'legal_name' as evidence from by_legal_name where is_confirmed
        union all
        select record_id, document_number, 'tax_account' from at_address
    )
    group by record_id, document_number
),

own_evidence as (
    -- One company stands out when it is the only one named, or when the sign is
    -- its legal name AND one of the tax accounts is its own.
    select
        *,
        count(*) over (partition by record_id) = 1 or (by_name and by_account) as stands_out
    from named
),

exact_names as (
    -- Companies with the sign as their legal name that ruling R31 did not
    -- confirm, where the sign is the whole legal name, ending included, or
    -- several companies of that name are in town.
    select l.record_id, l.document_number
    from by_legal_name as l
    inner join permits as p on p.record_id = l.record_id
    where not l.is_confirmed
      -- A company formed after the list's day can't be the one on the sign (ruling R46).
      and not l.is_too_young
      and (l.link_reason = 'several_companies' or regexp_like(p.written_key, '.+ ({{ legal_suffixes() }})'))
),

votes as (
    -- One vote per permit whose own evidence makes one company stand out. A
    -- permit whose exact name is another company's has none: it is AMBIGUOUS
    -- itself (names_another), so it can't settle the holder's other permits.
    select e.record_id, p.owner_key, p.sign_key, e.document_number
    from own_evidence as e
    inner join permits as p on p.record_id = e.record_id
    left join exact_names as x on x.record_id = e.record_id
    where e.stands_out
    group by e.record_id, p.owner_key, p.sign_key, e.document_number
    having count(x.document_number) = 0 or count_if(x.document_number = e.document_number) > 0
),

vote_counts as (
    select owner_key, document_number, count(*) as votes_for, sum(count(*)) over (partition by owner_key) as votes_in_all
    from votes
    group by owner_key, document_number
),

same_sign_votes as (
    -- For a holder with one or two votes: does another permit's vote come from
    -- a store with the same sign?
    select p.record_id, max(iff({{ same_sign('v.sign_key', 'p.sign_key') }}, 1, 0)) as has_same_sign
    from permits as p
    inner join votes as v on v.owner_key = p.owner_key and v.record_id <> p.record_id
    inner join vote_counts as o on o.owner_key = v.owner_key and o.document_number = v.document_number and o.votes_in_all <= 2
    group by p.record_id
),

through_owner as (
    -- A permit's own vote is taken off first, or it would settle its own case.
    select p.record_id, o.document_number
    from permits as p
    inner join vote_counts as o on o.owner_key = p.owner_key
    left join votes as v on v.record_id = p.record_id
    left join same_sign_votes as s on s.record_id = p.record_id
    where o.votes_for - iff(v.document_number = o.document_number, 1, 0) >= 0.8 * (o.votes_in_all - iff(v.record_id is null, 0, 1))
      -- 80 of 100 leaves room for one store that changed hands. More than half
      -- have to agree, so a holder never gets two companies here.
      and (o.votes_in_all - iff(v.record_id is null, 0, 1) >= 2 or coalesce(s.has_same_sign, 0) = 1)
),

per_company as (
    -- One row per permit and company that anything names. "unsettled" is a
    -- company with the sign as its legal name that ruling R31 did not confirm. It
    -- counts when there is no other evidence. It also counts against evidence
    -- that names a company outside the unsettled ones, when it is_exact. ACME MARKET LLC is not the tax account's ACME
    -- MARKET HOLDINGS LLC, although nobody can tell yet which ACME MARKET LLC
    -- it is. ACME MARKET LLC #17 is one store of a chain, and the chain's other
    -- permits know its company better than the sign does.
    select
        record_id,
        document_number,
        boolor_agg(by_name)                          as by_name,
        boolor_agg(by_account)                       as by_account,
        boolor_agg(stands_out)                       as stands_out,
        boolor_agg(by_owner)                         as by_owner,
        max(unsettled)                               as unsettled,
        boolor_agg(is_exact)                         as is_exact
    from (
        select record_id, document_number, by_name, by_account, stands_out, false as by_owner, cast(null as varchar) as unsettled, false as is_exact from own_evidence
        union all
        select record_id, document_number, false, false, false, true, null, false from through_owner
        union all
        select l.record_id, l.document_number, false, false, false, false, l.link_reason, x.document_number is not null
        from by_legal_name as l
        left join exact_names as x on x.record_id = l.record_id and x.document_number = l.document_number
        where not l.is_confirmed
    )
    group by record_id, document_number
),

compared as (
    select
        *,
        by_name or by_account                                                        as is_named,
        count_if(by_name or by_account) over (partition by record_id)                as named_count,
        count_if(by_name) over (partition by record_id)                              as name_count,
        count_if(stands_out) over (partition by record_id)                           as standing_count,
        count_if(by_owner) over (partition by record_id)                             as owner_count,
        count_if(by_owner and stands_out) over (partition by record_id)              as owner_standing_count,
        count_if(by_owner and (by_name or by_account)) over (partition by record_id) as owner_named_count,
        count_if(is_exact) over (partition by record_id) > 0
            and count_if(is_exact and (by_account or by_owner)) over (partition by record_id) = 0
            and count_if(by_account or by_owner) over (partition by record_id) > 0   as names_another
    from per_company
),

settled as (
    select
        record_id,
        document_number,
        case
            when names_another                               then 'evidence_disagrees'
            when named_count = 0 and owner_count = 0         then unsettled
            when named_count = 0                             then iff(by_owner, 'permit_owner', 'ruled_out')
            when standing_count = 1 and owner_count = owner_standing_count
                then case when not stands_out then 'ruled_out' when by_name then 'legal_name' else 'tax_account' end
            when standing_count = 0 and owner_named_count = 1 then iff(by_owner, 'permit_owner', 'ruled_out')
            when not is_named and not by_owner               then 'ruled_out'
            when name_count = 0 and owner_count = 0          then 'several_companies'
            else 'evidence_disagrees'
        end                                          as outcome
    from compared
),

checked as (
    -- Ruling R2 on top, as in every link model.
    select
        s.record_id,
        s.document_number,
        case
            when s.outcome not in ('legal_name', 'tax_account', 'permit_owner') then s.outcome
            -- Ruling R42: every account here that names this company was taken back. For
            -- the holder's other permits one such account anywhere is enough: stricter
            -- than needed, and it can only take a company away.
            when s.outcome = 'tax_account' and t.is_doubtful or s.outcome = 'permit_owner' and d.doubtful_since <= p.record_date then 'bigger_namesake'
            when p.record_date is null or c.file_date is null then 'date_unknown'
            when p.record_date < c.file_date                  then 'before_company_filed'
            else s.outcome
        end                                          as link_reason
    from settled as s
    inner join permits as p on p.record_id = s.record_id
    inner join {{ ref('entity_lookup') }} as c on c.document_number = s.document_number
    left join at_address as t on t.record_id = s.record_id and t.document_number = s.document_number
    left join (select document_number, min(doubtful_since) as doubtful_since from linked_accounts group by document_number) as d on d.document_number = s.document_number
    where s.outcome <> 'ruled_out'
)

select
    p.record_id                                      as source_record_id,
    1                                                as party_seq,
    k.document_number,
    case
        when k.document_number is null then 'NO_MATCH'
        when k.link_reason in ('legal_name', 'tax_account', 'permit_owner') then 'CONFIRMED'
        else 'AMBIGUOUS'
    end                                              as link_status,
    iff(k.link_reason in ('legal_name', 'tax_account', 'permit_owner'), k.link_reason, null) as matched_on,
    coalesce(k.link_reason, 'no_company_found')      as link_reason,
    p.record_date                                    as source_date
from permits as p
left join checked as k on k.record_id = p.record_id
