-- A permit or tax account whose county is not in the seed florida_counties
-- would drop out of every join on the county, without an error. (The list itself gives 21 permits no county at all.)
select distinct 'permit' as record, p.county_name as county
from {{ ref('stg_fdacs__food_permits') }} as p
left join {{ ref('florida_counties') }} as n on n.county_name = p.county_name
where p.county_name is not null and n.county_name is null
union all
select distinct 'tax account', a.county_number
from {{ ref('stg_tax_roll__accounts') }} as a
left join {{ ref('florida_counties') }} as n on n.county_number = a.county_number
where n.county_number is null
