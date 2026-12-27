-- ---------------------------------------------------------------------------
-- assert_company_places_company_comes_from_a_confirmed_link.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule (CLAUDE.md rule 3, rulings R31, R32, R43 and R44): a place names a company
-- exactly when its record has a CONFIRMED link, and then it names that one. An
-- AMBIGUOUS record that named one of its candidates would send a reader to the
-- wrong company. A mart without any place, or without any company, is bad too:
-- it would pass every other test.
-- ---------------------------------------------------------------------------

with links as (
    select 'fdacs:' || source_record_id as place_id, document_number
    from {{ ref('int_food_permit_links') }} where link_status = 'CONFIRMED'
    union all
    select 'tax:' || source_record_id, document_number
    from {{ ref('int_tax_account_links') }} where link_status = 'CONFIRMED'
    union all
    select 'tax:' || source_record_id, document_number
    from {{ ref('int_tax_account_shop_links') }} where link_status = 'CONFIRMED'
)

select p.place_id, p.document_number as company_shown, l.document_number as company_linked
from {{ ref('company_places') }} as p
left join links as l on l.place_id = p.place_id
where p.document_number is distinct from l.document_number
   or (p.link_status = 'CONFIRMED') <> (l.document_number is not null)

union all

select 'the mart has no place with a company', null, null
where not exists (select 1 from {{ ref('company_places') }} where document_number is not null)
