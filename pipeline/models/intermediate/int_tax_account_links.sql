-- ---------------------------------------------------------------------------
-- int_tax_account_links.sql: which company does each business property tax
-- account belong to? (Leg N2.)
--
-- Why not link_to_companies(), the macro of the other link models: that rule
-- confirms a name at the ZIP code of the company's principal address (R1), and
-- a chain's store is almost never there. So this model follows ruling R31, the
-- macro link_by_legal_name(), which compares the WHOLE legal name, its legal
-- ending included, and then asks for a second fact.
--
-- An account whose name fits no company that way can still belong to one, by
-- ruling R37: CINEMARK DURBIN PARK AND XD begins with the name of CINEMARK USA,
-- INC., and its tax mail goes to that company's head office.
--
-- No names (ruling R4). Columns are those of every link model, and two more.
-- party_seq is always 1, and source_date is the day the owner's name stands for.
-- newer_company_on and bigger_company_on are days from which a match by ruling
-- R31 may not stand any more, because of a newer company (ruling R46).
-- int_food_permit_links asks for them. A match by ruling R37 has neither.
--
-- Grain: one row per account per candidate company.
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_TAX_ACCOUNT_LINKS.
-- ---------------------------------------------------------------------------

with accounts as (
    select
        account_key                                  as record_id,
        owner_as_of                                  as record_date,
        {{ name_key('owner_name') }}                 as written_key,
        {{ name_before_tail('owner_name') }}         as shorter_key,
        owner_name_may_be_cut                        as name_may_be_cut,
        {{ house_number('street') }}                 as site_number,
        zip5                                         as site_zip5,
        upper(city)                                  as site_city,
        {{ house_number('mail_street') }}            as mail_number,
        mail_zip5,
        upper(mail_city)                             as mail_city,
        not {{ is_florida('mail_state') }}           as is_mailed_outside_florida,
        {{ exact_street('mail_street') }}            as mail_street_key,
        {{ unit_of_street('mail_street') }}          as mail_unit,
        owner_name
    from {{ ref('stg_tax_roll__accounts') }}
),

{{ link_by_legal_name('accounts') }},

head_offices as (
    -- A company's brand is its name without the legal ending and without a
    -- country or Florida beside that, in any order: CINEMARK USA, INC. is
    -- CINEMARK, and so would CINEMARK INC OF FLORIDA be.
    select
        document_number,
        file_date,
        {{ formed_on() }}                            as formed_on,
        {{ exact_street('principal_address_1') }}    as street_key,
        {{ unit_of_street('principal_address_1') }}  as unit,
        left(trim(principal_zip), 5)                 as zip5,
        regexp_replace(regexp_replace(name_key, '^THE ', ''),
            '( ((OF )?(USA|U S A|US|U S|NORTH AMERICA|AMERICA|FLORIDA|FLA|FL)|{{ legal_suffixes() }}))+$', '') as brand
    from {{ ref('entity_lookup') }}
    where status_code = 'A'
),

without_a_company as (
    select
        a.record_id,
        a.record_date,
        regexp_replace(a.written_key, '^THE ', '') || ' ' as written_words,
        a.mail_street_key,
        a.mail_unit,
        a.mail_zip5,
        a.is_mailed_outside_florida
    from accounts as a
    cross join (select array_agg(given_name) as given_names from {{ ref('given_names') }}) as g
    -- A company formed after the roll's day says nothing (ruling R46).
    left join (select distinct record_id from by_legal_name where not is_too_young) as n on n.record_id = a.record_id
    where n.record_id is null
      and {{ is_a_store_name('a.owner_name', 'a.written_key', 'a.name_may_be_cut', 'g.given_names') }}
),

at_the_head_office as (
    -- Ruling R37. The longest brand speaks for the account.
    select
        a.record_id,
        a.record_date,
        a.written_words,
        h.document_number,
        h.brand
    from without_a_company as a
    inner join head_offices as h
        on  h.street_key = a.mail_street_key
        and h.zip5 = a.mail_zip5
        and startswith(a.written_words, h.brand || ' ')
        -- Two suites of one office tower are two addresses.
        and coalesce(h.unit = a.mail_unit, true)
    where length(replace(h.brand, ' ', '')) >= 4
      -- One word can be a surname, and then the address can be a home. A chain's
      -- head office outside Florida is neither.
      and (contains(h.brand, ' ') or a.is_mailed_outside_florida)
      -- OCALA REEF CO is OCALA REEF LLC, but OCALA REEF TRADING CO is another.
      and (not endswith(a.written_words, ' CO ') or a.written_words = h.brand || ' CO ')
      and h.file_date <= a.record_date
    qualify rank() over (partition by a.record_id order by length(h.brand) desc) = 1
),

brand_namesakes as (
    -- A second active company of the brand leaves the account open: WAWA, INC. has
    -- the head office, and WAWA FLORIDA, LLC runs the stores.
    select distinct a.record_id
    from at_the_head_office as a
    inner join head_offices as h on h.brand = a.brand and h.document_number <> a.document_number
    where {{ existed_by('h.formed_on', 'a.record_date') }}
),

longer_brands as (
    -- HAZEL GRILL EXPRESS OCALA can be HAZEL GRILL EXPRESS LLC, wherever that is.
    select distinct a.record_id
    from at_the_head_office as a
    inner join head_offices as h
        on  split_part(h.brand, ' ', 1) = split_part(a.written_words, ' ', 1)
        and startswith(a.written_words, h.brand || ' ')
        and length(h.brand) > length(a.brand)
    where {{ existed_by('h.formed_on', 'a.record_date') }}
),

by_tax_mail as (
    select
        a.record_id,
        a.document_number,
        n.record_id is null and l.record_id is null  as is_confirmed,
        iff(is_confirmed, 'brand_tax_mail', 'several_companies') as link_reason
    from at_the_head_office as a
    left join brand_namesakes as n on n.record_id = a.record_id
    left join longer_brands as l on l.record_id = a.record_id
),

linked as (
    -- A join and not "record_id not in (...)": with that, Snowflake planned for 15 minutes and never ran (Jan 1, 2027)
    select b.record_id, b.document_number, b.is_confirmed, b.link_reason, b.newer_company_on, b.bigger_company_on
    from by_legal_name as b
    left join (select distinct record_id from by_tax_mail) as t on t.record_id = b.record_id
    where not b.is_too_young or t.record_id is null
    union all
    select record_id, document_number, is_confirmed, link_reason, null, null from by_tax_mail
)

select
    a.record_id                                      as source_record_id,
    1                                                as party_seq,
    c.document_number,
    case when c.document_number is null then 'NO_MATCH' when c.is_confirmed then 'CONFIRMED' else 'AMBIGUOUS' end as link_status,
    case when c.is_confirmed then c.link_reason end  as matched_on,
    coalesce(c.link_reason, 'no_company_with_this_name') as link_reason,
    a.record_date                                    as source_date,
    c.newer_company_on,
    c.bigger_company_on
from accounts as a
left join linked as c on c.record_id = a.record_id
