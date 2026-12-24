-- ---------------------------------------------------------------------------
-- assert_tax_roll_covers_every_county.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule: the business property tax roll holds accounts of all 67 counties.
--
-- Why it matters: the state publishes one file per county, and fetching all
-- of them takes hours, because its server limits how often it may be asked.
-- If someone loads the files before the last one is here, a county without
-- rows would read as "no stores there", and no search would say so.
--
-- The state numbers the counties 11 to 77, from Alachua to Washington.
-- ---------------------------------------------------------------------------

select
    count(distinct county_number)                          as counties_with_accounts,
    count_if(try_to_number(county_number) between 11 and 77) as accounts_with_a_county,
    count(*)                                               as accounts
from {{ ref('stg_tax_roll__accounts') }}
having counties_with_accounts <> 67 or accounts_with_a_county <> accounts
