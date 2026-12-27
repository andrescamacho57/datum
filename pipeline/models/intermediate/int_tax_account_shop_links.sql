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

with open_accounts as (
    -- Not settled yet, and with a shop's name where the owner's belongs.
    select
        a.account_key                                as record_id,
        a.owner_as_of                                as record_date,
        a.owner_name,
        {{ name_key('a.owner_name') }}               as written_key,
        a.owner_name_may_be_cut                      as name_may_be_cut,
        {{ sign_key("replace(a.owner_name, '''', '')") }} as sign_key,
        n.county_name,
        a.zip5,
        {{ town_key('a.city') }}                     as town_key,
        {{ exact_street(street_line('a.street')) }}  as exact_street,
        {{ unit_of_street('a.street') }}             as unit,
        coalesce({{ exact_street('a.mail_street') }}, {{ mail_place('a.mail_street') }}) as bill_goes_to,
        a.mail_zip5,
        {{ unit_of_street('a.mail_street') }}        as mail_unit
    from {{ ref('stg_tax_roll__accounts') }} as a
    inner join {{ ref('florida_counties') }} as n on n.county_number = a.county_number
    inner join (
        select source_record_id
        from {{ ref('int_tax_account_links') }}
        group by source_record_id
        -- What ruling R42 took back stays taken back.
        having count_if(link_status = 'CONFIRMED' or link_reason = 'bigger_namesake') = 0
    ) as l on l.source_record_id = a.account_key
    cross join (select array_agg(given_name) as given_names from {{ ref('given_names') }}) as g
    where {{ is_a_store_name('a.owner_name', 'written_key', 'name_may_be_cut', 'g.given_names') }}
),

settled_permits as (
    -- A permit that read its company from a tax account (R32) knows nothing new.
    select
        p.county_name,
        p.zip5,
        {{ town_key('p.city') }}                     as town_key,
        {{ exact_street(street_line('p.street')) }}  as exact_street,
        {{ unit_of_street('p.street') }}             as unit,
        {{ sign_key("replace(p.store_name, '''', '')") }} as sign_key,
        l.document_number
    from {{ ref('int_food_permit_links') }} as l
    inner join {{ ref('stg_fdacs__food_permits') }} as p on p.permit_number = l.source_record_id
    where l.link_status = 'CONFIRMED' and l.matched_on in ('legal_name', 'permit_owner')
),

at_the_same_shop as (
    -- Ruling R43.
    select distinct a.record_id, p.document_number
    from open_accounts as a
    inner join settled_permits as p
        on  p.county_name = a.county_name
        and p.exact_street = a.exact_street
        and p.sign_key = a.sign_key
    where a.sign_key <> ''
      and {{ same_town('a', 'p') }}
      -- Two units of one plaza are two shops. A line without a unit fits any.
      and coalesce(a.unit = p.unit, true)
),

trade_names as (
    -- Of active companies, and only where the registration names the company by its
    -- document number: a report shows no other trade names either (leg J1).
    select distinct t.document_number, {{ sign_key("replace(t.trade_name, '''', '')") }} as sign_key
    from {{ ref('company_trade_names') }} as t
    inner join {{ ref('entity_lookup') }} as c on c.document_number = t.document_number
    where t.status = 'active' and t.linked_by_document_number and c.status_code = 'A'
),

settled_bills as (
    -- Where the tax bills go that ruling R31 or R37 tied to a company.
    select
        a.account_key                                as record_id,
        l.document_number,
        {{ sign_key("replace(a.owner_name, '''', '')") }} as owner_sign_key,
        {{ sign_key("replace(a.store_name, '''', '')") }} as store_sign_key,
        coalesce({{ exact_street('a.mail_street') }}, {{ mail_place('a.mail_street') }}) as bill_goes_to,
        a.mail_zip5,
        {{ unit_of_street('a.mail_street') }}        as mail_unit
    from {{ ref('int_tax_account_links') }} as l
    inner join {{ ref('stg_tax_roll__accounts') }} as a on a.account_key = l.source_record_id
    where l.link_status = 'CONFIRMED'
),

at_the_tax_office as (
    -- Ruling R44. The companies that registered the shop's name and get bills where this
    -- one goes. Two suites of one office tower are two addresses, as in ruling R37.
    select a.record_id, a.sign_key, b.document_number, count(distinct b.record_id) as bills
    from open_accounts as a
    inner join trade_names as t on t.sign_key = a.sign_key
    inner join settled_bills as b
        on  b.document_number = t.document_number
        and b.bill_goes_to = a.bill_goes_to
        and b.mail_zip5 = a.mail_zip5
    where a.sign_key <> ''
      and coalesce(b.mail_unit = a.mail_unit, true)
    group by a.record_id, a.sign_key, b.document_number
    -- One owner of the name there, even when another has a single bill.
    qualify count(*) over (partition by a.record_id) = 1
),

shops_of_others as (
    -- A settled shop with the same name and the same tax office is another company's: two
    -- companies run shops of the name from there, and the name does not say which.
    select distinct o.record_id
    from at_the_tax_office as o
    inner join open_accounts as a on a.record_id = o.record_id
    inner join settled_bills as b
        on  b.bill_goes_to = a.bill_goes_to
        and b.mail_zip5 = a.mail_zip5
        and b.document_number <> o.document_number
    where o.sign_key in (b.owner_sign_key, b.store_sign_key)
),

namesakes as (
    -- The shop's name can be the legal name of another active company.
    select distinct o.record_id
    from at_the_tax_office as o
    inner join {{ ref('entity_lookup') }} as c
        on  {{ sign_key("replace(c.name_key, '''', '')") }} = o.sign_key
        and c.document_number <> o.document_number
        and c.status_code = 'A'
),

by_trade_name as (
    select o.record_id, o.document_number
    from at_the_tax_office as o
    left join shops_of_others as x on x.record_id = o.record_id
    left join namesakes as n on n.record_id = o.record_id
    where o.bills >= 3 and x.record_id is null and n.record_id is null
),

named as (
    select record_id, document_number, 'same_shop_permit' as evidence from at_the_same_shop
    union all
    select record_id, document_number, 'trade_name_tax_bill' from by_trade_name
),

settled as (
    -- One company, or none, also when the two rulings name two.
    select record_id, min(document_number) as document_number, min(evidence) as evidence
    from named
    group by record_id
    having count(distinct document_number) = 1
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
-- be the answer.
left join (
    select source_record_id, array_agg(document_number) as candidates
    from {{ ref('int_tax_account_links') }}
    where document_number is not null
    group by source_record_id
) as o on o.source_record_id = a.record_id
where c.status_code = 'A'
  -- Ruling R2, as in every link model.
  and c.file_date <= a.record_date
  and coalesce(array_contains(s.document_number::variant, o.candidates), true)
