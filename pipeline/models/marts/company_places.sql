-- ---------------------------------------------------------------------------
-- company_places.sql: the sites of businesses that two public records list,
-- each with its address and, where a ruling can name it, its company (leg N2).
--
-- Why this mart exists: Sunbiz gives each company ONE principal address, so a
-- search could never find a chain's local store. The state's food store
-- permits and the counties' business property tax roll list the sites.
--
-- One row is one RECORD and not one store. A supermarket has a permit and a tax
-- account, and so two rows here. The app puts them together, because a reader
-- should see both records under one address.
--
-- What a row says: this record lists a business by this name at this address.
-- It does not say that the site is open today, and a page may not say so.
--
-- Which records are left out, each on purpose:
--   - every name that is not shown to be a business (ruling R33, the CTEs
--     judged_signs and business_owners). The roll lists thousands of people
--     beside the companies, and rulings R4 and R19 stop a person's name at
--     staging. On a line that names several parties each of them has to be shown
--     to be a business. Otherwise it is cut, or not shown at all
--   - accounts of rented homes (industry 53111...) and of private households
--     (814...), and every site in an apartment or a trailer, because their
--     addresses are homes
--   - ice kiosks (permit type 510) and vending machines (515), which stand in
--     somebody else's store
--   - a tax account whose site address does not begin with a house number, or
--     says VARIOUS. Nobody can find it
--
-- document_number is filled on a CONFIRMED link only (rulings R31, R32, R43 and R44). An
-- AMBIGUOUS or NO_MATCH row stays, without a company, because the record is
-- still true: a business by that name is on record there.
--
-- A record without a ZIP code gets one from another official record of the SAME
-- address, and zip_from says which (ruling R35). "The same" means the house
-- number, the street, its type and its direction, in the same county, and no
-- other town. The site's own mailing address comes first, then its company's
-- principal address, then the other records there. Nothing is guessed: when the records of one address disagree, the
-- ZIP code stays empty.
--
-- For Duval, two files make one row (second_source_file is the second), and
-- fetched_at is the older of their two fetch times.
--
-- Grain: one row per permit or tax account.
-- Becomes the table DATUM.DEV_MARTS.COMPANY_PLACES.
-- ---------------------------------------------------------------------------

with manifest as (
    {{ fetch_manifest_rows() }}
),

permit_links as (
    -- A link model has one row per candidate company. All rows of one record
    -- have the same status, and a CONFIRMED record has one row only.
    select
        source_record_id,
        max(link_status)                             as link_status,
        max(iff(link_status = 'CONFIRMED', document_number, null)) as document_number,
        max(matched_on)                              as matched_on
    from {{ ref('int_food_permit_links') }}
    group by source_record_id
),

account_links as (
    -- An account that ruling R43 or R44 settled takes its company from there.
    select
        l.source_record_id,
        coalesce(max(s.link_status), max(l.link_status)) as link_status,
        coalesce(max(s.document_number), max(iff(l.link_status = 'CONFIRMED', l.document_number, null))) as document_number,
        coalesce(max(s.matched_on), max(l.matched_on)) as matched_on,
        max(s.document_number) is not null           as is_by_its_shop
    from {{ ref('int_tax_account_links') }} as l
    left join {{ ref('int_tax_account_shop_links') }} as s on s.source_record_id = l.source_record_id
    group by l.source_record_id
),

permits as (
    select p.* exclude (street), {{ street_line('p.street') }} as street, l.link_status, l.document_number, l.matched_on
    from {{ ref('stg_fdacs__food_permits') }} as p
    inner join permit_links as l on l.source_record_id = p.permit_number
    -- The link model leaves out types 510 and 515, and so this join does too.
    where not {{ is_in_a_home('p.street') }}
      and {{ street_line('p.street') }} is not null
),

accounts as (
    select a.* exclude (street), {{ street_line('a.street') }} as street, n.county_name, l.link_status, l.document_number, l.matched_on, l.is_by_its_shop
    from {{ ref('stg_tax_roll__accounts') }} as a
    inner join account_links as l on l.source_record_id = a.account_key
    inner join {{ ref('florida_counties') }} as n on n.county_number = a.county_number
    where try_to_number({{ house_number(street_line('a.street')) }}) > 0
      and not {{ is_in_a_home('a.street') }}
      and not regexp_like(upper(a.street), '.*(VARIOUS|CENTRALLY ASSESSED|SCATTERED).*')
      -- Equipment that stands in many places, or in none.
      and coalesce(a.industry_code, '') not like '53111%'
      and coalesce(a.industry_code, '') not like '814%'
),

-- ---------------------------------------------------------------------------
-- Ruling R33: a name is shown only when something proves it is a business's.
-- ---------------------------------------------------------------------------

trade_names as (
    -- A record vouches for a name with the same words (plain_words). The looser sign_key
    -- leaves the legal word out, so JANE DOE LLC and JANE DOE share one, and JANE DOE can
    -- be the owner. A name that shares only that key needs a proof in its own words too.
    select distinct
        {{ sign_key('trade_name') }}                 as sign_key,
        {{ plain_words('trade_name') }}              as plain_words
    from {{ ref('company_trade_names') }}
    where status = 'active'
      and {{ sign_key('trade_name') }} <> ''
      and {{ plain_words('trade_name') }} <> ''
      -- A registered name of signs only, such as ".", vouches for nothing.
),

registered_names as (
    -- The names on the state's register. ACME AND SONS INC is ACME & SONS INC there.
    select replace(name_key, ' AND ', ' ') as registered_key from {{ ref('entity_lookup') }}
    union
    select replace({{ name_key('trade_name') }}, ' AND ', ' ') from {{ ref('company_trade_names') }} where status = 'active'
),

word_lists as (
    select
        (select array_agg(word) from {{ ref('store_words') }} where not can_be_a_name) as store_words,
        (select array_agg(word) from {{ ref('store_words') }} where can_be_a_name)     as words_that_can_be_names,
        (select array_agg(given_name) from {{ ref('given_names') }})                   as given_names
),

signs as (
    -- The names on stores: every permit's, and those that Jacksonville's file
    -- gives a tax account. Only a permit counts as a sign that somebody saw.
    select store_name as written_name, count(*) as permit_count
    from permits
    group by store_name
    union all
    select store_name, 0
    from accounts
    where store_name is not null
    group by store_name
),

parted_signs as (
    -- Each name with the parties it names, for the two macros that judge them.
    -- This DISTINCT and the next ones drop no row. They make Snowflake work these
    -- columns out once. Without them it copies each text into every later use, and
    -- planning the query took longer than running it.
    select distinct
        s.*,
        {{ parties_in_front('s.written_name') }}     as front,
        {{ first_party('s.written_name') }}          as first_party,
        {{ all_parties('s.written_name') }}          as parties,
        regexp_like({{ name_key('s.written_name') }}, '.+ ({{ clear_legal_words() }})( .*)?') as has_legal_word,
        r.registered_key is not null                 as is_registered
    from signs as s
    left join registered_names as r on r.registered_key = replace({{ name_key('s.written_name') }}, ' AND ', ' ')
),

first_signs as (
    -- A sign without a legal word can have somebody beside it: UPS STORE 12, JANE DOE.
    -- Then only its first party is judged below, and shown.
    select distinct
        s.written_name,
        s.permit_count,
        s.has_legal_word,
        s.is_registered,
        {{ business_part('s.written_name', 's.front', 's.is_registered', 'w.given_names', 'w.store_words') }} as vouched_part,
        iff(s.has_legal_word or s.is_registered or not {{ names_someone('s.parties', 'w.given_names', 'w.store_words') }}, s.written_name, s.first_party) as own_name
    from parted_signs as s
    cross join word_lists as w
),

own_signs as (
    select distinct
        s.*,
        s.own_name <> s.written_name                 as is_cut,
        -- An & mostly joins what one store sells (WINE & SPIRITS), so it cuts nothing
        -- off. It can join a person too, so what stands on each side needs a proof.
        not s.is_registered
            and regexp_like({{ all_parties('s.own_name') }}, '.*&.*[A-Z0-9].*')
            and {{ names_someone(all_parties('s.own_name'), 'w.given_names', 'w.store_words') }} as may_join_a_person,
        {{ sign_key('s.own_name') }}                 as sign_key,
        {{ plain_words('s.own_name') }}              as plain_words
    from first_signs as s
    cross join word_lists as w
),

judged_signs as (
    select
        s.written_name,
        s.sign_key,
        s.permit_count,
        s.plain_words,
        sum(iff(s.may_join_a_person or s.is_cut and contains(s.own_name, ' '), 0, s.permit_count))
            over (partition by s.plain_words) >= 3 as has_three_permits,
        -- A number is a proof of its own sign only.
        has_three_permits or not regexp_like(s.own_name, '.*[0-9].*') as proves_its_words,
        case
            when s.vouched_part is not null          then s.vouched_part
            when {{ points_to_someone('s.written_name') }} then null
            -- Another name stands beside the legal word, so no store word helps.
            when s.has_legal_word                    then null
            when arrays_overlap(split({{ name_key('s.own_name') }}, ' '), w.store_words) and not s.may_join_a_person
                then s.own_name
            when regexp_like({{ name_key('s.own_name') }}, '[A-Z0-9]{2,}') and not s.is_cut
                then s.own_name
            -- One word alone is never a person's full name.
            when {{ may_be_a_person('s.own_name', 'w.given_names') }} then null
            when has_three_permits
              or t.sign_key is not null
             and (e.plain_words is not null or not {{ names_someone(all_parties('s.own_name'), 'w.given_names', 'w.store_words') }})
             and not (s.is_cut and regexp_like({{ name_key('s.own_name') }}, '[A-Z0-9]*'))
                then s.own_name
            -- With somebody beside it, a sign needs one of the proofs above.
            when s.is_cut or s.may_join_a_person     then null
            when {{ may_be_a_surname_with_initials('s.own_name') }} then null
            when regexp_like(s.own_name, '.*[0-9].*')
              or regexp_like({{ name_key('s.own_name') }}, '.+ ({{ entity_words() }})')
              or arrays_overlap(split({{ name_key('s.own_name') }}, ' '), w.words_that_can_be_names)
                then s.own_name
        end                                          as shown_name
    from own_signs as s
    cross join word_lists as w
    left join (select distinct sign_key from trade_names) as t on t.sign_key = s.sign_key
    left join (select distinct plain_words from trade_names) as e on e.plain_words = s.plain_words
),

business_signs as (
    -- One spelling can be on a permit and on the roll, so this keeps one row each.
    select written_name, sign_key, shown_name, plain_words, proves_its_words, max(permit_count) as permit_count
    from judged_signs
    where shown_name is not null and sign_key <> ''
    group by written_name, sign_key, shown_name, plain_words, proves_its_words
),

proven_names as (
    select plain_words from trade_names
    union
    select plain_words from business_signs where permit_count > 0 and proves_its_words and plain_words <> ''
),

owners as (
    select distinct owner_name as written_name
    from accounts
    where (document_number is null or is_by_its_shop) and owner_name is not null
    -- An account with a company shows the company's own name, never the owner's
    -- line of the roll: some counties type a contact person behind it.
    -- Rulings R43 and R44 are the exception: there the line is a shop's name, and it has to pass
    -- the same proofs.
),

parted_owners as (
    select distinct
        o.written_name,
        {{ parties_in_front('o.written_name') }}     as front,
        {{ first_party('o.written_name') }}          as first_party,
        {{ all_parties('o.written_name') }}          as parties,
        r.registered_key is not null                 as is_registered
    from owners as o
    left join registered_names as r on r.registered_key = replace({{ name_key('o.written_name') }}, ' AND ', ' ')
),

first_owners as (
    -- As with a sign, only the first party of a line that names somebody behind it.
    select distinct
        o.written_name,
        {{ business_part('o.written_name', 'o.front', 'o.is_registered', 'w.given_names', 'w.store_words') }} as vouched_part,
        iff(o.is_registered or not {{ names_someone('o.parties', 'w.given_names', 'w.store_words') }}, o.written_name, o.first_party) as own_name
    from parted_owners as o
    cross join word_lists as w
),

own_owners as (
    select distinct
        o.*,
        o.own_name <> o.written_name                 as is_cut,
        {{ sign_key('o.own_name') }}                 as sign_key,
        {{ plain_words('o.own_name') }}              as plain_words,
        {{ plain_words("regexp_replace(upper(o.own_name), ' CO[.]?$', '')") }} as words_without_co
    from first_owners as o
),

business_owners as (
    -- An owner's name. The roll can hold a person here, so less is taken as proof
    -- than on a sign: a store word is not enough (DOE JANE MARKET).
    select
        o.written_name,
        case
            when o.vouched_part is not null          then o.vouched_part
            when {{ points_to_someone('o.written_name') }}
              or {{ may_be_a_person('o.written_name', 'w.given_names') }}
              or regexp_like({{ name_key('o.written_name') }}, '.+ ({{ clear_legal_words() }})( .*)?')
              -- One word with somebody beside it can be a surname.
              or o.is_cut and not contains(o.own_name, ' ') then null
            when e.plain_words is not null or l.plain_words is not null
              or (b.sign_key is not null or t.sign_key is not null)
             and not {{ names_someone(all_parties('o.own_name'), 'w.given_names', 'w.store_words') }}
                then o.own_name
            when regexp_like(upper(o.own_name), '.*(#| STORE| NO[.]) *[A-Z]{0,2}-?[0-9].*')
             and not {{ may_be_a_surname_with_initials('o.own_name') }}
             -- The number vouches for its own party only.
             and not {{ names_someone("regexp_replace(" ~ all_parties('o.written_name') ~ ", '[^&]*(#| STORE| NO) *[A-Z]{0,2}-?[0-9][^&]*&', '')", 'w.given_names', 'w.store_words') }}
                then o.own_name
        end                                          as shown_name
    from own_owners as o
    cross join word_lists as w
    left join proven_names as e on e.plain_words = o.plain_words
    -- (A CO behind a proven name takes nothing from it. A PA would: DOE P A can be a person.)
    left join proven_names as l on l.plain_words = o.words_without_co
    left join (select distinct sign_key from trade_names) as t on t.sign_key = o.sign_key
    left join (select distinct sign_key from business_signs where permit_count > 0) as b on b.sign_key = o.sign_key
    where shown_name is not null
),

records as (
    select
        'fdacs:' || p.permit_number                  as place_id,
        'fdacs'                                      as source,
        p.permit_number                              as source_record_id,
        coalesce(b.shown_name, c.entity_name)        as place_name,
        p.street,
        p.city,
        p.zip5,
        p.county_name,
        p.latitude,
        p.longitude,
        p.document_number,
        p.link_status,
        p.matched_on,
        cast(null as varchar)                        as industry_code,
        '{{ var("fdacs_permit_url_start") }}' || p.permit_number || '{{ var("fdacs_permit_url_end") }}' as source_url,
        'Florida food store permit ' || p.permit_number as citation,
        p.source_file,
        cast(null as varchar)                        as second_source_file
    from permits as p
    left join business_signs as b on b.written_name = p.store_name
    left join {{ ref('entity_lookup') }} as c on c.document_number = p.document_number

    union all

    select
        'tax:' || a.account_key,
        'tax_roll',
        a.account_key,
        coalesce(
            iff(c.document_number is not null or o.shown_name is not null, b.shown_name, null),
            iff(a.is_by_its_shop, o.shown_name, null),
            c.entity_name,
            o.shown_name
        ),
        -- The store's name needs an owner that is a business as well. A person who
        -- owns a store is a person (ruling R19), as with the trade names of leg F1.
        -- Under rulings R43 and R44 the owner's name IS the shop's, and people know the shop by it.
        a.street,
        a.city,
        a.zip5,
        a.county_name,
        null,
        null,
        a.document_number,
        a.link_status,
        a.matched_on,
        a.industry_code,
        iff(a.county_number = '26', '{{ var("duval_tax_account_url") }}' || a.account_number, '{{ var("tax_roll_page_url") }}'),
        a.county_name || ' County business property tax account ' || a.account_number || ', ' || year(a.roll_date) || ' roll',
        a.source_file,
        a.second_source_file
    from accounts as a
    left join business_signs as b on b.written_name = a.store_name
    left join business_owners as o on o.written_name = a.owner_name
    left join {{ ref('entity_lookup') }} as c on c.document_number = a.document_number
),

-- ---------------------------------------------------------------------------
-- Ruling R35: a ZIP code and a map position from other records of one address.
-- ---------------------------------------------------------------------------

addresses as (
    -- The address of every record, also of those whose name is not shown: a
    -- hidden record's ZIP code can show that two records disagree.
    select distinct
        place_id,
        county_name,
        county_name || '|' || {{ exact_street('street') }} as address_key,
        try_to_number(split_part(address_key, '|', 2)) as house_number,
        replace(address_key, '|' || split_part(address_key, '|', 2) || '|', '|') as street_key,
        {{ town_key('city') }}                       as town_key,
        zip5,
        latitude,
        longitude
    from (
        select 'fdacs:' || permit_number as place_id, county_name, street, city, zip5, latitude, longitude from permits
        union all
        select 'tax:' || account_key, county_name, street, city, zip5, null, null from accounts
    )
),

county_zips as (
    -- Many counties have a 10 MAIN ST. When a record names no town, only a ZIP
    -- code that other records of its county have can be the site's.
    select distinct county_name, zip5 from addresses where zip5 is not null
),

mailing_zips as (
    -- The tax mail goes to the site itself, so its ZIP code is the site's.
    select 'tax:' || a.account_key as place_id, a.mail_zip5 as zip5
    from accounts as a
    left join county_zips as z on z.county_name = a.county_name and z.zip5 = a.mail_zip5
    where a.zip5 is null
      and {{ is_florida('a.mail_state') }}
      and {{ exact_street('a.mail_street') }} = {{ exact_street('a.street') }}
      and coalesce({{ town_key('a.mail_city') }} = {{ town_key('a.city') }}, z.zip5 is not null)
),

company_zips as (
    -- The site is the company's own principal address.
    select a.place_id, left(trim(c.principal_zip), 5) as zip5
    from records as r
    inner join addresses as a on a.place_id = r.place_id
    inner join {{ ref('entity_lookup') }} as c on c.document_number = r.document_number
    left join county_zips as z on z.county_name = r.county_name and z.zip5 = left(trim(c.principal_zip), 5)
    where a.zip5 is null
      and {{ is_florida('c.principal_state') }}
      and a.address_key = r.county_name || '|' || {{ exact_street('c.principal_address_1') }}
      and coalesce({{ town_key('c.principal_city') }} = a.town_key, z.zip5 is not null)
      and regexp_like(left(trim(c.principal_zip), 5), '[0-9]{5}')
),

known_addresses as (
    -- One row per address on which every record that has a ZIP code agrees.
    select
        address_key,
        street_key,
        house_number,
        min(zip5)                                    as zip5,
        min(iff(zip5 is null, null, town_key))       as one_town,
        max(iff(zip5 is null, null, town_key))       as other_town,
        -- One building can stand under the name of its town and of its suburb.
        median(latitude)                             as latitude,
        median(longitude)                            as longitude
    from addresses
    where address_key is not null
    group by address_key, street_key, house_number
    having min(zip5) = max(zip5)
),

-- ---------------------------------------------------------------------------
-- Ruling R36: about where a site without any ZIP code stands. It is a guess that
-- measures a distance and nothing else: no page shows it as the site's ZIP code.
-- ---------------------------------------------------------------------------

near_zips as (
    -- The ZIP code of the nearest house number on the same street of the county.
    select
        a.place_id,
        k.zip5
    from addresses as a
    inner join known_addresses as k
        on  k.street_key = a.street_key
        and abs(k.house_number - a.house_number) <= 1000
        and coalesce(a.town_key in (k.one_town, k.other_town), true)
    where a.zip5 is null
      and split_part(a.address_key, '|', 3) <> ''
    qualify row_number() over (partition by a.place_id order by abs(k.house_number - a.house_number), k.zip5) = 1
),

placed as (
    select
        k.* exclude (zip5, latitude, longitude),
        coalesce(k.zip5, m.zip5, c.zip5, s.zip5)     as zip5,
        case
            when k.zip5 is not null then 'record'
            when m.zip5 is not null then 'mailing_address'
            when c.zip5 is not null then 'company_address'
            when s.zip5 is not null then 'same_address'
        end                                          as zip_from,
        iff(coalesce(k.zip5, m.zip5, c.zip5, s.zip5) is null, n.zip5, null) as near_zip5,
        coalesce(k.latitude, s.latitude)             as latitude,
        coalesce(k.longitude, s.longitude)           as longitude,
        case when k.latitude is not null then 'record' when s.latitude is not null then 'same_address' end as position_from
    from records as k
    inner join addresses as a on a.place_id = k.place_id
    left join mailing_zips as m on m.place_id = k.place_id
    left join company_zips as c on c.place_id = k.place_id
    left join known_addresses as s
        on  s.address_key = a.address_key
        and coalesce(a.town_key in (s.one_town, s.other_town), true)
    left join near_zips as n on n.place_id = k.place_id
    where k.place_name is not null
)

select
    p.place_id,
    p.source,
    p.source_record_id,
    p.place_name,
    {{ sign_words("replace(p.place_name, '''', '')") }} as name_key,
    -- What a typed name is compared with. The apostrophe goes first, because people
    -- type MACYS for MACY'S, and the app drops it from what they type too.
    {{ street_without_unit('p.street') }}            as street,
    {{ unit_of_street('p.street') }}                 as unit,
    iff({{ house_number('p.street') }} is null, null, regexp_substr({{ street_without_unit('p.street') }}, '^[0-9]+[A-Z]?')) as house_number,
    iff({{ town_key('p.city') }} is null, null, upper(p.city)) as city,
    -- UNINCORPORATED COUNTY is a site outside every town, and no town's name.
    p.zip5,
    p.zip_from,
    p.near_zip5,
    p.county_name                                    as county,
    p.latitude,
    p.longitude,
    p.position_from,
    p.document_number,
    p.link_status,
    p.matched_on,
    p.industry_code,
    -- The county's code for the kind of business (NAICS). The app turns it into words
    -- (src/datum/descriptions.py). A permit has none.
    p.source_url,
    p.citation,
    p.source_file,
    p.second_source_file,
    least(m.fetched_at_utc, iff(p.second_source_file is null, m.fetched_at_utc, n.fetched_at_utc)) as fetched_at,
    m.is_approximate or iff(p.second_source_file is null, false, n.is_approximate) as fetched_at_is_approximate
    -- LEAST gives NULL when the second file has no fetch time on record, and the
    -- not_null test of the column then fails.
from placed as p
left join manifest as m
    on m.source = p.source and m.source_file = p.source_file
left join manifest as n
    on n.source = 'duval_tax_roll' and n.source_file = p.second_source_file
