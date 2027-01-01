-- ---------------------------------------------------------------------------
-- int_tax_account_shop_links.sql: the company of a tax account that its own name
-- could not settle, read from other records that are settled. (Rulings R43 and R44.)
--
-- int_tax_account_links goes first and asks whose legal name the account carries.
-- A county often writes the shop's name there instead, and many shops share their
-- name with no company at all. This model looks at those accounts only:
--   same_shop_permit   the state's food permit for the same name at the same address
--                      has a company, so the account belongs to that one (R43)
--   trade_name_tax_bill  the shop's name is a trade name that a company registered, and
--                      the bill goes where the bills of its other shops go (R44)
--
-- R43 is the mirror of ruling R32, where a permit reads its company from a tax
-- account. It can't live in int_tax_account_links, because the permits are linked
-- from that model. So nothing here ever goes back into a permit.
--
-- No names (ruling R4). Columns are those of every link model, and every row is
-- CONFIRMED: an account that this model can't settle has no row here and keeps what
-- int_tax_account_links says of it.
--
-- Grain: one row per account that it settles.
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_TAX_ACCOUNT_SHOP_LINKS.
-- ---------------------------------------------------------------------------

with accounts as (
    select
        a.account_key                                as record_id,
        a.owner_as_of                                as record_date,
        a.owner_name,
        {{ name_key('a.owner_name') }}               as written_key,
        a.owner_name_may_be_cut                      as name_may_be_cut,
        {{ sign_key('a.owner_name') }}               as sign_key,
        {{ sign_key('a.store_name') }}               as store_sign_key,
        n.county_name,
        a.zip5,
        {{ town_key('a.city') }}                     as town_key,
        {{ street_line('a.street') }}                as written_street,
        {{ exact_street('written_street') }}         as exact_street,
        -- For counting addresses: 60 ELM ST, 60 ELM and 60 W ELM ST may be one.
        {{ street_key('written_street') }}           as street_key,
        n.county_name || '|' || street_key           as site,
        {{ unit_of_street('a.street') }}             as unit,
        coalesce({{ exact_street('a.mail_street') }}, {{ mail_place('a.mail_street') }}) as bill_goes_to,
        a.mail_zip5,
        {{ unit_of_street('a.mail_street') }}        as mail_unit
    from {{ ref('stg_tax_roll__accounts') }} as a
    inner join {{ ref('florida_counties') }} as n on n.county_number = a.county_number
),

open_accounts as (
    -- Not settled yet, and with a shop's name where the owner's belongs.
    select a.*
    from accounts as a
    inner join (
        select source_record_id
        from {{ ref('int_tax_account_links') }}
        group by source_record_id
        -- What ruling R42 took back stays taken back.
        having count_if(link_status = 'CONFIRMED' or link_reason = 'bigger_namesake') = 0
    ) as l on l.source_record_id = a.record_id
    cross join (select array_agg(given_name) as given_names from {{ ref('given_names') }}) as g
    where {{ is_a_store_name('a.owner_name', 'a.written_key', 'a.name_may_be_cut', 'g.given_names') }}
),

settled_bills as (
    -- Where the tax bills go that ruling R31 or R37 tied to a company.
    select a.record_id, l.document_number, a.site, a.sign_key, a.store_sign_key, a.bill_goes_to, a.mail_zip5, a.mail_unit
    from accounts as a
    inner join {{ ref('int_tax_account_links') }} as l on l.source_record_id = a.record_id
    where l.link_status = 'CONFIRMED'
),

settled_permits as (
    select
        p.county_name,
        p.zip5,
        {{ town_key('p.city') }}                     as town_key,
        {{ exact_street(street_line('p.street')) }}  as exact_street,
        {{ unit_of_street('p.street') }}             as unit,
        {{ sign_key('p.store_name') }} as sign_key,
        l.document_number,
        -- A permit that read its company from a tax account (R32) knows nothing new. It
        -- can still speak against another company.
        l.matched_on <> 'tax_account'                as can_settle
    from {{ ref('int_food_permit_links') }} as l
    inner join {{ ref('stg_fdacs__food_permits') }} as p on p.permit_number = l.source_record_id
    where l.link_status = 'CONFIRMED'
),

at_the_same_shop as (
    -- Ruling R43.
    select a.record_id, p.document_number, boolor_agg(p.can_settle) as can_settle
    from open_accounts as a
    inner join settled_permits as p
        on  p.county_name = a.county_name
        and p.exact_street = a.exact_street
        and p.sign_key = a.sign_key
    where a.sign_key <> ''
      and {{ same_town('a', 'p') }}
      -- Two units of one plaza are two shops. A line without a unit fits any.
      and coalesce(a.unit = p.unit, true)
    group by a.record_id, p.document_number
),

trade_names as (
    -- Of active companies, and only where the registration names the company by its
    -- document number: a report shows no other trade names either (leg J1).
    select distinct t.document_number, {{ sign_key('t.trade_name') }} as sign_key
    from {{ ref('company_trade_names') }} as t
    inner join {{ ref('entity_lookup') }} as c on c.document_number = t.document_number
    where t.status = 'active' and t.linked_by_document_number and c.status_code = 'A'
),

at_the_tax_office as (
    -- Ruling R44. The companies that registered the shop's name and get bills where this
    -- one goes. Two suites of one office tower are two addresses, as in ruling R37.
    -- One shop can have several accounts, so the addresses are counted. This account's own
    -- address proves nothing, and neither does one that can't be read.
    select
        a.record_id,
        a.record_date,
        a.sign_key,
        a.bill_goes_to,
        a.mail_zip5,
        b.document_number,
        count(distinct iff(b.site = a.site, null, b.site)) as other_shops
    from open_accounts as a
    inner join trade_names as t on t.sign_key = a.sign_key
    inner join settled_bills as b
        on  b.document_number = t.document_number
        and b.bill_goes_to = a.bill_goes_to
        and b.mail_zip5 = a.mail_zip5
    where a.sign_key <> ''
      and coalesce(b.mail_unit = a.mail_unit, true)
    group by a.record_id, a.record_date, a.sign_key, a.bill_goes_to, a.mail_zip5, b.document_number
    -- One owner of the name there, even when another has a single bill.
    qualify count(*) over (partition by a.record_id) = 1
),

shops_by_name as (
    -- Every shop whose company is known, by each name that a record gives it, with the
    -- place where a bill goes: by its account, by a food permit of the company, or by a
    -- food permit at the address of any account, whatever that account is called.
    select record_id, document_number, bill_goes_to, mail_zip5, sign_key from settled_bills
    union all
    select record_id, document_number, bill_goes_to, mail_zip5, store_sign_key from settled_bills
    union all
    select b.record_id, b.document_number, b.bill_goes_to, b.mail_zip5, p.sign_key
    from settled_bills as b
    inner join (select distinct document_number, sign_key from settled_permits) as p on p.document_number = b.document_number
    union all
    select a.record_id, p.document_number, a.bill_goes_to, a.mail_zip5, p.sign_key
    from accounts as a
    inner join settled_permits as p
        on  p.county_name = a.county_name
        and p.exact_street = a.exact_street
    where {{ same_town('a', 'p') }}
),

shops_of_others as (
    -- Two companies run shops of the name from this tax office, and the name does not say
    -- which. (What the account's own permit says is compared further down.)
    select distinct o.record_id
    from at_the_tax_office as o
    inner join shops_by_name as b
        on  b.sign_key = o.sign_key
        and b.bill_goes_to = o.bill_goes_to
        and b.mail_zip5 = o.mail_zip5
        and b.document_number <> o.document_number
        and b.record_id <> o.record_id
),

active_companies as (
    select
        document_number,
        split_part(regexp_replace(name_key, '^THE ', ''), ' ', 1) as first_word,
        {{ bare_name('name_key') }}                  as bare_name,
        {{ street_key('principal_address_1') }}      as street_key,
        left(principal_zip, 5)                       as zip5,
        -- Ruling R46: a company formed after the account's day takes no shop from another.
        {{ formed_on() }}                            as formed_on
    from {{ ref('entity_lookup') }}
    where status_code = 'A'
),

namesakes as (
    -- The shop's name can be the legal name of another active company: with its number, as
    -- PIER 21 is PIER 21 INC, or without a store number, as GULL #12 is THE GULL LLC.
    select distinct o.record_id
    from at_the_tax_office as o
    inner join (
        select record_id, {{ bare_name('written_key') }} as bare_name from open_accounts
        union
        select record_id, {{ bare_name(sign_words('owner_name')) }} from open_accounts
    ) as a on a.record_id = o.record_id
    inner join active_companies as c on c.bare_name = a.bare_name and c.document_number <> o.document_number
    where {{ existed_by('c.formed_on', 'o.record_date') }}
),

sister_owners as (
    -- Another company whose name begins with the same word registered the shop's name as
    -- well. It may get no bill at this office that we know of, and still run the shop.
    select distinct o.record_id
    from at_the_tax_office as o
    inner join active_companies as own on own.document_number = o.document_number
    inner join trade_names as t on t.sign_key = o.sign_key and t.document_number <> o.document_number
    inner join active_companies as c on c.document_number = t.document_number and c.first_word = own.first_word
    where {{ existed_by('c.formed_on', 'o.record_date') }}
),

companies_at_the_shop as (
    -- Another company gave the state the shop's own address, and its name begins like the
    -- first one's or has the shop's name in it, as SUNSHINE FUEL 186 INC at FUEL #186.
    select distinct o.record_id
    from at_the_tax_office as o
    inner join open_accounts as a on a.record_id = o.record_id
    inner join active_companies as own on own.document_number = o.document_number
    inner join active_companies as c on c.street_key = a.street_key and c.document_number <> o.document_number
    where coalesce(c.zip5 = a.zip5, true)
      and {{ existed_by('c.formed_on', 'o.record_date') }}
      and (c.first_word = own.first_word or {{ same_sign('c.bare_name', 'a.sign_key') }})
),

by_trade_name as (
    select record_id, document_number
    from at_the_tax_office
    where other_shops >= 3
      and record_id not in (
          select record_id from shops_of_others
          union all
          select record_id from namesakes
          union all
          select record_id from sister_owners
          union all
          select record_id from companies_at_the_shop
      )
),

named as (
    select record_id, document_number, iff(can_settle, 'same_shop_permit', null) as evidence from at_the_same_shop
    union all
    select record_id, document_number, 'trade_name_tax_bill' from by_trade_name
),

settled as (
    -- One company, or none, also when the two rulings or two permits name two.
    select record_id, min(document_number) as document_number, min(evidence) as evidence
    from named
    group by record_id
    having count(distinct document_number) = 1 and count(evidence) > 0
)

select
    a.record_id                                      as source_record_id,
    1                                                as party_seq,
    s.document_number,
    'CONFIRMED'                                      as link_status,
    s.evidence                                       as matched_on,
    s.evidence                                       as link_reason,
    a.record_date                                    as source_date
from settled as s
inner join open_accounts as a on a.record_id = s.record_id
inner join {{ ref('entity_lookup') }} as c on c.document_number = s.document_number
-- Where ruling R31 or R37 left the account open between companies, another one can't
-- be the answer. A company formed after the account's day is none of them (ruling R46).
left join (
    select l.source_record_id, array_agg(l.document_number) as candidates
    from {{ ref('int_tax_account_links') }} as l
    inner join (select document_number, {{ formed_on() }} as formed_on from {{ ref('entity_lookup') }}) as e
        on e.document_number = l.document_number
    where {{ existed_by('e.formed_on', 'l.source_date') }}
    group by l.source_record_id
) as o on o.source_record_id = a.record_id
where c.status_code = 'A'
  -- Ruling R2, as in every link model.
  and c.file_date <= a.record_date
  and coalesce(array_contains(s.document_number::variant, o.candidates), true)
