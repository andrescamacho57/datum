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
        -- Where the bill goes, for ruling R41 only: a street, a post office box or who
        -- receives it, as in C/O WILDE & FRANKO.
        coalesce(mail_street_key, {{ mail_place('mail_street') }}) as bill_goes_to,
        {{ words_of_name(name_key('owner_name')) }}  as account_words,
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
        {{ words_of_name('name_key') }}              as whole_name,
        {{ exact_street('principal_address_1') }}    as street_key,
        {{ unit_of_street('principal_address_1') }}  as unit,
        left(trim(principal_zip), 5)                 as zip5,
        regexp_replace(regexp_replace(name_key, '^THE ', ''),
            '( ((OF )?(USA|U S A|US|U S|NORTH AMERICA|AMERICA|FLORIDA|FLA|FL)|{{ legal_suffixes() }}))+$', '') as brand,
        {{ words_of_name('brand') }}                 as brand_words,
        replace({{ spelled_words('brand') }}, ' ', '') as brand_squashed,
        replace({{ core_words('brand') }}, ' ', '')  as brand_core,
        replace({{ core_words('name_key') }}, ' ', '') as name_core,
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

bills_with_a_company as (
    select
        s.record_id,
        s.document_number,
        a.account_words,
        {{ words_of_name('c.name_key') }}            as registered_words,
        {{ spelled_words('a.account_words') }}       as account_spelled,
        {{ spelled_words('registered_words') }}      as registered_spelled,
        {{ starts_of_name('account_spelled') }} || {{ starts_of_name('registered_spelled') }} as starts,
        a.bill_goes_to,
        a.mail_zip5,
        a.mail_unit,
        a.is_mailed_outside_florida
    from settled as s
    inner join accounts as a on a.record_id = s.record_id
    inner join {{ ref('entity_lookup') }} as c on c.document_number = s.document_number
    where a.mail_zip5 is not null
),

bills_of_a_brand as (
    -- Ruling R41. The bills of a company's stores that carry its brand.
    select
        b.bill_goes_to,
        b.mail_zip5,
        b.mail_unit,
        h.document_number,
        h.brand_words,
        h.brand_squashed,
        h.brand_core,
        h.whole_name,
        h.file_date
    from bills_with_a_company as b
    inner join head_offices as h on h.document_number = b.document_number
    where b.bill_goes_to is not null
      and startswith(b.account_words, h.brand_words)
      -- As in ruling R37: one word can be a surname, and the address a home.
      and length(replace(h.brand, ' ', '')) >= 4
      and (contains(h.brand, ' ') or b.is_mailed_outside_florida)
),

offices_of_a_brand as (
    select
        bill_goes_to, mail_zip5, document_number, brand_words, brand_squashed, brand_core, whole_name, file_date,
        count(*)                                     as stores,
        count_if(mail_unit is null)                  as stores_without_a_unit
    from bills_of_a_brand
    group by all
    having count(*) >= 3
),

units_of_an_office as (
    select bill_goes_to, mail_zip5, document_number, mail_unit, count(*) as stores
    from bills_of_a_brand
    where mail_unit is not null
    group by all
),

bills_by_their_name as (
    -- And those that no rule settled, but whose name is an active company's: WADER WASTE
    -- INC OF FLORIDA. For seeing that a sister gets her bills there too.
    select record_id, document_number, true as is_settled, account_words, starts, mail_zip5 from bills_with_a_company
    union all
    select a.record_id, h.document_number, false, a.account_words, {{ starts_of_name(spelled_words('a.account_words')) }}, a.mail_zip5
    from accounts as a
    inner join head_offices as h
        on h.name_core = regexp_replace(replace({{ core_words('a.account_words') }}, ' ', ''), '(STORE|UNIT|NO)?[0-9]+$', '')
    left join settled as s on s.record_id = a.record_id
    where s.record_id is null
      and a.mail_zip5 is not null
      and regexp_like(a.written_key, '.+ ({{ clear_legal_words() }})( .*)?')
),

tax_offices as (
    -- Not when the same office gets the bills of a sister company whose name begins
    -- with the brand too: IBIS KITCHEN, INC. and IBIS KITCHEN OF OHIO, LLC. A store's
    -- sign does not say which of them runs it. The county and the state can write the
    -- sister's name differently, so both are read, and spaces and abbreviations do not
    -- count: CRANE-MART STORES EAST is a sister of CRANEMART. One stray bill in fifty
    -- is let pass.
    -- Two bills have to agree in full to speak FOR a company, but a sister's bill speaks
    -- against it with the same ZIP code alone. One office has too many spellings to
    -- compare: PO DRAWER 14, MS 0555 PO BOX 14 and C/O WILDE & FRANKO can be one place.
    select
        o.bill_goes_to, o.mail_zip5, o.document_number, o.brand_words, o.brand_squashed, o.brand_core, o.whole_name, o.file_date, o.stores, o.stores_without_a_unit
    from offices_of_a_brand as o
    left join bills_by_their_name as b
        on  b.mail_zip5 = o.mail_zip5
        and contains(b.starts, '|' || o.brand_squashed || '|')
        and b.document_number <> o.document_number
        and (b.is_settled or not {{ begins_with_legal_name('b.account_words', 'o.whole_name') }})
    group by all
    having count(distinct b.record_id) * 50 <= o.stores
),

at_a_tax_office as (
    select
        a.record_id,
        a.account_words,
        a.name_may_be_cut,
        n.record_id is null                          as is_by_whole_name,
        o.document_number,
        o.brand_words,
        o.brand_core,
        replace({{ spelled_words('o.whole_name') }}, ' ', '') as whole_squashed,
        {{ core_words('a.account_words') }}          as account_core,
        {{ starts_of_name('account_core') }}         as core_starts,
        replace({{ spelled_words('a.account_words') }}, ' ', '') as account_squashed
    from accounts as a
    inner join tax_offices as o
        on  o.bill_goes_to = a.bill_goes_to
        and o.mail_zip5 = a.mail_zip5
        and startswith(a.account_words, o.brand_words)
    left join units_of_an_office as u
        on  u.bill_goes_to = o.bill_goes_to
        and u.mail_zip5 = o.mail_zip5
        and u.document_number = o.document_number
        and u.mail_unit = a.mail_unit
    left join settled as s on s.record_id = a.record_id
    left join store_names as n on n.record_id = a.record_id
    where s.record_id is null
      and o.file_date <= a.record_date
      -- Two suites of one office tower are two addresses, as in ruling R37, so the
      -- three bills have to fit the suite of this one. A line without a suite fits any.
      and (a.mail_unit is null or o.stores_without_a_unit + coalesce(u.stores, 0) >= 3)
      -- The name is a store's, or it begins with this company's whole legal name:
      -- ACME FOODS INC MANDARIN. A second legal word makes it another company, and
      -- so does OF: ACME FOODS INC OF OHIO. A name that the county cut can have lost
      -- such a word, so it has to be a store's.
      and (
          n.record_id is not null and (not endswith(a.account_words, ' CO ') or a.account_words = o.brand_words || 'CO ')
          or not a.name_may_be_cut and {{ begins_with_legal_name('a.account_words', 'o.whole_name') }}
      )
    -- The longest brand speaks for the account, as in ruling R37.
    qualify rank() over (partition by a.record_id order by length(o.brand_words) desc) = 1
),

names_of_others as (
    -- The account's name is the whole name of another company, active or not, without
    -- counting spaces, abbreviations or a store number behind a legal name. An inactive
    -- namesake of this very company is no other company to choose.
    select distinct t.record_id
    from (
        select record_id, document_number, whole_squashed, account_squashed as name from at_a_tax_office
        union
        select record_id, document_number, whole_squashed, regexp_replace(account_squashed, '(STORE|UNIT|NO)?[0-9]+$', '') from at_a_tax_office where is_by_whole_name
    ) as t
    inner join {{ ref('entity_lookup') }} as c
        on  replace({{ spelled_words('c.name_key') }}, ' ', '') = t.name
        and c.document_number <> t.document_number
        and (c.status_code = 'A' or t.name <> t.whole_squashed)
),

names_of_the_active as (
    -- Without the country too: HAZEL GRILL EXPRESS OCALA can be HAZEL GRILL EXPRESS OF
    -- FLORIDA LLC.
    select document_number, brand_core as name from head_offices
    union
    select document_number, name_core from head_offices
),

by_tax_office as (
    -- Two companies of the brand that share the office leave the account as it was,
    -- and so does an active company somewhere else that has more of the account's name:
    -- TANAGER FLORIDA #12 is not TANAGER INC beside a TANAGER FLORIDA LLC. And where
    -- R31 or R37 found several companies at the address, this rule doesn't choose one.
    select t.record_id, min(t.document_number)       as document_number
    from at_a_tax_office as t
    left join names_of_others as x on x.record_id = t.record_id
    left join (
        select record_id from by_legal_name where link_reason = 'several_companies'
        union
        select record_id from by_tax_mail where link_reason = 'several_companies'
    ) as m on m.record_id = t.record_id
    left join names_of_the_active as h
        on  left(h.name, 4) = left(replace(t.account_core, ' ', ''), 4)
        and length(h.name) > length(t.brand_core)
        and h.document_number <> t.document_number
        and (contains(t.core_starts, '|' || h.name || '|') or t.name_may_be_cut and startswith(h.name, replace(t.account_core, ' ', '')))
    where x.record_id is null and m.record_id is null
    group by t.record_id
    having count(distinct t.document_number) = 1 and count(h.name) = 0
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
