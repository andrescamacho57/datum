-- ---------------------------------------------------------------------------
-- assert_store_records_are_not_empty.sql: a SINGULAR test (returns the BAD
-- rows; zero rows = PASS).
--
-- The rule (leg N1): the staging models of the food store permits and of
-- Jacksonville's tax roll each hold at least one row.
--
-- Why: every other test on these two models looks for a bad row, which an
-- empty table does not have. If a file was never uploaded, all of them would
-- pass, and every store of that record would silently be missing. The state's
-- tax roll needs no line here, because assert_tax_roll_covers_every_county.sql
-- counts its counties.
-- ---------------------------------------------------------------------------

select 'stg_fdacs__food_permits has no row' as problem
where not exists (select 1 from {{ ref('stg_fdacs__food_permits') }})

union all

select 'stg_tax_roll__duval_names has no row'
where not exists (select 1 from {{ ref('stg_tax_roll__duval_names') }})
