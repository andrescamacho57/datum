-- ---------------------------------------------------------------------------
-- int_tax_account_shop_links.sql: the company of a tax account that its own name
-- could not settle, read from another record that is settled. (Ruling R43.)
--
-- int_tax_account_links goes first and asks whose legal name the account carries.
-- A county often writes the shop's name there instead, and many shops share their
-- name with no company at all. This model looks at those accounts only:
--   same_shop_permit   the state's food permit for the same name at the same address
--                      has a company, so the account belongs to that one (R43)
--
-- It is the mirror of ruling R32, where a permit reads its company from a tax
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
        {{ unit_of_street('a.street') }}             as unit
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

named as (
    select record_id, document_number, 'same_shop_permit' as evidence from at_the_same_shop
),

settled as (
    -- One company, or none.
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
