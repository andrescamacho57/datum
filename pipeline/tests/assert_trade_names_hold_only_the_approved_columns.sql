-- ---------------------------------------------------------------------------
-- assert_trade_names_hold_only_the_approved_columns.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg F3, rule P1 of docs/prompts/trade_name_places.md): the mart
-- company_trade_names holds thirteen columns and no others. Nine are leg F1's.
-- Three came with leg F3: the county a registration names, and the city and
-- the five-digit zip code of the mailing address it gave. One came with leg
-- J1: whether the registration names the company by its document number. No street line, no
-- state, no country, no owner's name and no owner's address may be added,
-- because a street line of a mailing address can be a person's home.
--
-- How it checks: like assert_no_name_columns_past_staging.sql, it looks at
-- the table's SHAPE and not at its data. Snowflake's catalogue,
-- information_schema.columns, lists every column of the table. The test
-- returns two kinds of row:
--   not approved   a column of the table that is not one of the thirteen
--   missing        one of the thirteen that the table does not have
-- The second kind is what keeps this test from passing on nothing: if the
-- table were renamed, or looked for in the wrong schema, the catalogue would
-- list no column at all, and a test that only looked for extra columns would
-- return zero rows and pass. Here that case returns thirteen rows.
--
-- A new column needs a decision first (question Q88 was the one for these
-- three), and then its name in the list below.
-- ---------------------------------------------------------------------------

{% set mart = ref('company_trade_names') %}
{#- ref() gives the relation object of the model, which knows the database,
    the schema and the table name it was built under. It also tells dbt to
    run this test after the model is built. -#}

with approved as (
    -- The thirteen approved column names, one row each. Snowflake stores a
    -- column's name in capitals.
    select column1 as column_name
    from values
        ('DOCUMENT_NUMBER'), ('TRADE_NAME'), ('REGISTRATION_NUMBER'), ('STATUS'),
        ('FILED_DATE'), ('EXPIRATION_DATE'), ('SOURCE_URL'), ('FETCHED_AT'),
        ('FETCHED_AT_IS_APPROXIMATE'),
        ('REGISTRATION_COUNTY'), ('MAILING_CITY'), ('MAILING_ZIP'),
        ('LINKED_BY_DOCUMENT_NUMBER')
        -- Leg J1: whether the registration names the company by its document number. A flag, not a name.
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
-- A FULL OUTER JOIN keeps the rows of both sides, matched where the names
-- are equal. A column on one side only has NULL on the other side.
where actual.column_name is null
   or approved.column_name is null
