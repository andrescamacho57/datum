-- ---------------------------------------------------------------------------
-- assert_company_licenses_hold_only_the_approved_columns.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg K1, rulings R4 and R11): the mart company_licenses holds
-- twelve columns and no others. A DBPR license is held by a person, and the
-- license file carries that person's name and address beside the business
-- it names. None of that may reach the mart: not the holder's name, not the
-- business name on the license, not an address, not a county.
--
-- How it checks: like assert_trade_names_hold_only_the_approved_columns.sql,
-- it looks at the table's SHAPE and not at its data. Snowflake's catalogue,
-- information_schema.columns, lists every column of the table. The test
-- returns two kinds of row:
--   not approved   a column of the table that is not one of the twelve
--   missing        one of the twelve that the table does not have
-- The second kind keeps this test from passing on nothing: if the table
-- were renamed, or looked for in the wrong schema, the catalogue would list
-- no column at all, and the test then returns twelve rows.
--
-- A new column needs a decision first, and then its name in the list below.
-- ---------------------------------------------------------------------------

{% set mart = ref('company_licenses') %}
{#- ref() gives the relation object of the model, which knows the database,
    the schema and the table name it was built under. It also tells dbt to
    run this test after the model is built. -#}

with approved as (
    -- The twelve approved column names, one row each. Snowflake stores a
    -- column's name in capitals.
    select column1 as column_name
    from values
        ('DOCUMENT_NUMBER'), ('LICENSE_NUMBER'), ('OCCUPATION_CODE'), ('LICENSE_TYPE'),
        ('LICENSE_STATUS'), ('EXPIRATION_DATE'), ('SOURCE'), ('SOURCE_URL'),
        ('CITATION'), ('SOURCE_FILE'), ('FETCHED_AT'), ('FETCHED_AT_IS_APPROXIMATE')
),

actual as (
    -- The columns the table has today, from the catalogue.
    select column_name
    from {{ mart.database }}.information_schema.columns
    where upper(table_schema) = upper('{{ mart.schema }}')
      and upper(table_name) = upper('{{ mart.identifier }}')
)

select
    coalesce(actual.column_name, approved.column_name) as column_name,   -- the column the row is about
    case
        when approved.column_name is null then 'not approved'            -- the table has it, and the list does not
        else 'missing'                                                   -- the list has it, and the table does not
    end as problem
from actual
full outer join approved
    on approved.column_name = actual.column_name
where actual.column_name is null
   or approved.column_name is null
