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
-- And by ruling R41 it can belong to the company whose other stores of the brand
-- have their tax bills sent to the same place. A chain often pays a tax agent, so
-- the mail goes to neither the store nor the head office.
--
-- No names (ruling R4). Columns are those of every link model. party_seq is
-- always 1, and source_date is the day the owner's name stands for.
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
        -- Where the bill goes, for ruling R41 only: a street, a post office box, or
        -- a line that names only who receives it, as C/O WILDE & FRANKO does.
        coalesce(
            mail_street_key,
            'BOX|' || regexp_substr(regexp_substr({{ name_key('mail_street') }}, 'P ?O BOX [0-9]+$'), '[0-9]+$'),
            'NAME|' || nullif(trim(regexp_substr(regexp_replace({{ name_key('mail_street') }}, '^(C O|CO|ATTN|ATTENTION) ', ''), '^[A-Z][A-Z ]{7,}')), '')
        )                                            as bill_goes_to,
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
        regexp_replace(name_key, '^THE ', '')        as whole_name,
        {{ exact_street('principal_address_1') }}    as street_key,
        {{ unit_of_street('principal_address_1') }}  as unit,
        left(trim(principal_zip), 5)                 as zip5,
        regexp_replace(regexp_replace(name_key, '^THE ', ''),
            '( ((OF )?(USA|U S A|US|U S|NORTH AMERICA|AMERICA|FLORIDA|FLA|FL)|{{ legal_suffixes() }}))+$', '') as brand,
        count(*) over (partition by brand)           as companies_of_the_brand
    from {{ ref('entity_lookup') }}
    where status_code = 'A'
),

store_names as (
    -- The accounts whose name can be the name on a store: no legal word of its own,
    -- and no person.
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
    where true
      -- A legal word of its own makes it another company: ACME FOODS LLC is not ACME INC.
      and not regexp_like(a.written_key, '.+ ({{ clear_legal_words() }})( .*)?')
      and not regexp_like(a.written_key, '.+ (PA|P A|PC|P C|PL|P L|LC|L C|L P)')
      -- Some counties cut a name at 30 letters, and the legal word with it.
      and not (a.name_may_be_cut and regexp_like(a.written_key,
          '.+ (L|LL|L L|LI|LIM|LIMI|LIMIT|LIMITE|LT|P|PL|PLL|P L|P L L|I|IN|INCO.*|C|CO|COM|COMP|COMPA|COMPAN|COR|CORPO.*)'))
      and not {{ may_be_a_person('a.owner_name', 'g.given_names') }}
      and not {{ may_be_a_surname_with_initials('a.owner_name') }}
),

without_a_company as (
    select s.*
    from store_names as s
    left join by_legal_name as n on n.record_id = s.record_id
    where n.record_id is null
),

at_the_head_office as (
    -- Ruling R37. The longest brand speaks for the account.
    select
        a.record_id,
        a.written_words,
        h.document_number,
        h.brand,
        h.companies_of_the_brand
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

longer_brands as (
    -- HAZEL GRILL EXPRESS OCALA can be HAZEL GRILL EXPRESS LLC, wherever that is.
    select distinct a.record_id
    from at_the_head_office as a
    inner join head_offices as h
        on  split_part(h.brand, ' ', 1) = split_part(a.written_words, ' ', 1)
        and startswith(a.written_words, h.brand || ' ')
        and length(h.brand) > length(a.brand)
),

by_tax_mail as (
    -- A second active company of the brand leaves the account open too: WAWA, INC.
    -- has the head office, and WAWA FLORIDA, LLC runs the stores.
    select
        a.record_id,
        a.document_number,
        a.companies_of_the_brand = 1 and l.record_id is null as is_confirmed,
        iff(is_confirmed, 'brand_tax_mail', 'several_companies') as link_reason
    from at_the_head_office as a
    left join longer_brands as l on l.record_id = a.record_id
),

settled as (
    select record_id, document_number from by_legal_name where is_confirmed
    union all
    select record_id, document_number from by_tax_mail where is_confirmed
),

settled_bills as (
    select
        s.record_id,
        s.document_number,
        regexp_replace(a.written_key, '^THE ', '') || ' ' as account_words,
        a.bill_goes_to,
        a.mail_zip5,
        a.mail_unit,
        a.is_mailed_outside_florida
    from settled as s
    inner join accounts as a on a.record_id = s.record_id
    where a.bill_goes_to is not null
      and a.mail_zip5 is not null
),

offices_of_a_brand as (
    -- Ruling R41. Where the bills of a company's stores go, when at least three
    -- accounts by its brand are settled as its own and share one mailing address.
    -- The unit is compared further down: one line has it and the next does not.
    select
        b.bill_goes_to,
        b.mail_zip5,
        h.document_number,
        h.brand,
        h.whole_name,
        h.file_date,
        count(*)                                     as stores
    from settled_bills as b
    inner join head_offices as h on h.document_number = b.document_number
    where startswith(b.account_words, h.brand || ' ')
      -- As in ruling R37: one word can be a surname, and the address a home.
      and length(replace(h.brand, ' ', '')) >= 4
      and (contains(h.brand, ' ') or b.is_mailed_outside_florida)
    group by all
    having count(*) >= 3
),

tax_offices as (
    -- Not when the same office gets the bills of a sister company whose name begins
    -- with the brand too: IBIS KITCHEN, INC. and IBIS KITCHEN OF OHIO, LLC. A store's
    -- sign does not say which of them runs it. One stray bill in fifty is let pass.
    select o.bill_goes_to, o.mail_zip5, o.document_number, o.brand, o.whole_name, o.file_date
    from offices_of_a_brand as o
    left join settled_bills as b
        on  b.bill_goes_to = o.bill_goes_to
        and b.mail_zip5 = o.mail_zip5
        and b.document_number <> o.document_number
        and startswith(b.account_words, o.brand || ' ')
    group by o.bill_goes_to, o.mail_zip5, o.document_number, o.brand, o.whole_name, o.file_date, o.stores
    having count(b.record_id) * 50 <= o.stores
),

units_of_an_office as (
    select distinct bill_goes_to, mail_zip5, document_number, mail_unit from settled_bills
),

at_a_tax_office as (
    select
        a.record_id,
        o.document_number,
        o.brand,
        regexp_replace(a.written_key, '^THE ', '') || ' ' as account_words
    from accounts as a
    inner join tax_offices as o
        on  o.bill_goes_to = a.bill_goes_to
        and o.mail_zip5 = a.mail_zip5
        and startswith(regexp_replace(a.written_key, '^THE ', '') || ' ', o.brand || ' ')
    -- Two suites of one office tower are two addresses, as in ruling R37.
    inner join units_of_an_office as u
        on  u.bill_goes_to = o.bill_goes_to
        and u.mail_zip5 = o.mail_zip5
        and u.document_number = o.document_number
        and coalesce(u.mail_unit = a.mail_unit, true)
    left join settled as s on s.record_id = a.record_id
    left join store_names as n on n.record_id = a.record_id
    where s.record_id is null
      and o.file_date <= a.record_date
      -- The name is a store's, or it begins with this company's whole legal name:
      -- ACME FOODS INC MANDARIN. A second legal word makes it another company.
      and (
          n.record_id is not null and (not endswith(account_words, ' CO ') or account_words = o.brand || ' CO ')
          or startswith(account_words, o.whole_name || ' ')
              and not regexp_like(substr(account_words, length(o.whole_name) + 1), '.* ({{ clear_legal_words() }}|PA|P A|PC|P C|PL|P L|LC|L C|L P|CO) .*')
      )
    -- The longest brand speaks for the account, as in ruling R37.
    qualify rank() over (partition by a.record_id order by length(o.brand) desc) = 1
),

by_tax_office as (
    -- Two companies of the brand that share the office leave the account as it was,
    -- and so does a longer brand somewhere else.
    select t.record_id, min(t.document_number)       as document_number
    from at_a_tax_office as t
    left join head_offices as h
        on  split_part(h.brand, ' ', 1) = split_part(t.account_words, ' ', 1)
        and startswith(t.account_words, h.brand || ' ')
        and length(h.brand) > length(t.brand)
    group by t.record_id
    having count(distinct t.document_number) = 1 and count(h.brand) = 0
),

linked as (
    select n.record_id, n.document_number, n.is_confirmed, n.link_reason
    from (
        select record_id, document_number, is_confirmed, link_reason from by_legal_name
        union all
        select record_id, document_number, is_confirmed, link_reason from by_tax_mail
    ) as n
    left join by_tax_office as t on t.record_id = n.record_id
    where t.record_id is null
    union all
    select record_id, document_number, true, 'brand_tax_office' from by_tax_office
)

select
    a.record_id                                      as source_record_id,
    1                                                as party_seq,
    c.document_number,
    case when c.document_number is null then 'NO_MATCH' when c.is_confirmed then 'CONFIRMED' else 'AMBIGUOUS' end as link_status,
    case when c.is_confirmed then c.link_reason end  as matched_on,
    coalesce(c.link_reason, 'no_company_with_this_name') as link_reason,
    a.record_date                                    as source_date
from accounts as a
left join linked as c on c.record_id = a.record_id
