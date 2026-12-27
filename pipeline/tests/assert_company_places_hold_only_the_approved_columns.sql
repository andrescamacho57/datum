-- ---------------------------------------------------------------------------
-- assert_company_places_hold_only_the_approved_columns.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule (rulings R4 and R19): the tax roll carries people, mailing addresses,
-- exemptions and values beside the businesses, and the permits carry a risk
-- word and contacts. None of that may reach the mart, and so its columns are
-- fixed here. How the check works is told in
-- assert_company_licenses_hold_only_the_approved_columns.sql.
--
-- A new column needs a decision first, and then its name in the list below.
-- ---------------------------------------------------------------------------

{% set mart = ref('company_places') %}

with approved as (
    select column1 as column_name
    from values
        ('PLACE_ID'), ('SOURCE'), ('SOURCE_RECORD_ID'), ('PLACE_NAME'), ('NAME_KEY'),
        ('STREET'), ('UNIT'), ('HOUSE_NUMBER'), ('CITY'), ('ZIP5'), ('ZIP_FROM'), ('NEAR_ZIP5'), ('COUNTY'),
        ('LATITUDE'), ('LONGITUDE'), ('POSITION_FROM'),
        ('DOCUMENT_NUMBER'), ('LINK_STATUS'), ('MATCHED_ON'), ('INDUSTRY_CODE'),
        ('SOURCE_URL'), ('CITATION'), ('SOURCE_FILE'), ('SECOND_SOURCE_FILE'), ('FETCHED_AT'), ('FETCHED_AT_IS_APPROXIMATE')
),

actual as (
    select column_name
    from {{ mart.database }}.information_schema.columns
    where upper(table_schema) = upper('{{ mart.schema }}')
      and upper(table_name) = upper('{{ mart.identifier }}')
)

select
    coalesce(actual.column_name, approved.column_name) as column_name,
    case when approved.column_name is null then 'not approved' else 'missing' end as problem
from actual
full outer join approved on approved.column_name = actual.column_name
where actual.column_name is null
   or approved.column_name is null
