-- ---------------------------------------------------------------------------
-- assert_company_places_lose_no_record.sql: a SINGULAR test (returns the BAD
-- rows; zero rows = PASS).
--
-- A record that falls out of a join leaves no trace, and every other test of
-- the mart passes on what is left. So this one counts:
--   - every permit that a link model can read, and every tax account, has a row
--     in its link model
--   - every permit and every tax account with a company is in the mart, unless
--     the header of the mart gives a reason to leave it out
--   - no place has an empty name_key, which no typed name would find
--   - the mart has tax accounts of all 67 counties, and permits of all 67
-- ---------------------------------------------------------------------------

select 'permit without a link row' as problem, count(*) as records
from {{ ref('stg_fdacs__food_permits') }} as p
left join {{ ref('int_food_permit_links') }} as l on l.source_record_id = p.permit_number
where p.store_type_code not in ('510', '515') and l.source_record_id is null
having count(*) > 0

union all

select 'account without a link row', count(*)
from {{ ref('stg_tax_roll__accounts') }} as a
left join {{ ref('int_tax_account_links') }} as l on l.source_record_id = a.account_key
where l.source_record_id is null
having count(*) > 0

union all

select 'permit with a company and no place', count(*)
from {{ ref('int_food_permit_links') }} as l
inner join {{ ref('stg_fdacs__food_permits') }} as p on p.permit_number = l.source_record_id
left join {{ ref('company_places') }} as m on m.place_id = 'fdacs:' || l.source_record_id
where l.link_status = 'CONFIRMED'
  and m.place_id is null
  and {{ street_line('p.street') }} is not null
  and not {{ is_in_a_home('p.street') }}
having count(*) > 0

union all

select 'account with a company and no place', count(*)
from (
    select source_record_id, link_status from {{ ref('int_tax_account_links') }}
    union all
    select source_record_id, link_status from {{ ref('int_tax_account_shop_links') }}
) as l
inner join {{ ref('stg_tax_roll__accounts') }} as a on a.account_key = l.source_record_id
left join {{ ref('company_places') }} as m on m.place_id = 'tax:' || l.source_record_id
where l.link_status = 'CONFIRMED'
  and m.place_id is null
  and regexp_like({{ street_line('a.street') }}, '0*[1-9][0-9]*[^0-9].*')
  and not regexp_like({{ street_line('a.street') }}, '[0-9]+(ST|ND|RD|TH) .*')
  and not regexp_like(upper(a.street), '.*(VARIOUS|CENTRALLY ASSESSED|SCATTERED).*')
  and not {{ is_in_a_home('a.street') }}
  and not regexp_like(coalesce(a.industry_code, ''), '(53111|814).*')
having count(*) > 0

union all

select 'place that no name can find', count(*)
from {{ ref('company_places') }}
where name_key = ''
having count(*) > 0

union all

select 'counties in the mart from ' || s.source, count(distinct m.county)
from (select 'fdacs' as source union all select 'tax_roll') as s
left join {{ ref('company_places') }} as m on m.source = s.source
group by s.source
having count(distinct m.county) <> 67
