-- ---------------------------------------------------------------------------
-- assert_company_licenses_is_not_empty.sql: a SINGULAR test (returns the BAD
-- rows; zero rows = PASS).
--
-- The rule (leg K1): the mart company_licenses holds at least one row.
--
-- Why: every other test of the mart passes on an empty table, because each
-- one looks for a bad row and an empty table has none. If a label the model
-- filters on changed upstream, the mart would come back empty, every test
-- would pass, and every card would silently lose its license line.
-- ---------------------------------------------------------------------------

select 'company_licenses has no row' as problem
where not exists (select 1 from {{ ref('company_licenses') }})
