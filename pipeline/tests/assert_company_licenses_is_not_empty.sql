-- ---------------------------------------------------------------------------
-- assert_company_licenses_is_not_empty.sql: a SINGULAR test (returns the BAD
-- rows; zero rows = PASS).
--
-- The rule (leg K1): the mart company_licenses holds at least one row.
--
-- Why: if a label the model filters on changed upstream (staging writing
-- record_kind another way, say), the mart would come back empty. The test
-- for missing licenses reads staging through the same label, so it would
-- find nothing missing, and every other test looks for a bad row, which an
-- empty table does not have. Every test would pass, and every card would
-- silently lose its license line.
-- ---------------------------------------------------------------------------

select 'company_licenses has no row' as problem
where not exists (select 1 from {{ ref('company_licenses') }})
