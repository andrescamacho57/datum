-- ---------------------------------------------------------------------------
-- stg_datum__state_lists.sql: which full state lists raw holds, file by file.
--
-- Why it exists: a record that is missing from the state's newest list counts
-- as gone, so a list that arrived cut short, or with one file missing, has to
-- stop the build before anything is made from it. The tests on this table
-- (_datum__state_lists.yml) find such a list, and every staging model that
-- reads a list depends on this table, so dbt skips it when a test here fails.
-- One bad list holds them all back, and the tables of the last good build stay.
--
-- Why a table of its own, and not tests on the raw tables: dbt holds a model
-- back for sure only when the failed test reads ONE table. On Dec 24, 2026 a
-- test that compared two raw tables failed, and dbt 2.0.12 built the liens
-- all the same. Here every test reads this one table.
--
-- Grain: one file of a full list per raw table. Daily files are left out.
-- Becomes the TABLE DATUM.DEV_STAGING.STG_DATUM__STATE_LISTS: the tests read it
-- many times, and the raw company list has 13 million lines.
-- ---------------------------------------------------------------------------

{{ config(materialized='table') }}

{% set raw_tables = [
    ['sunbiz', 'sunbiz_cor_quarterly'],
    ['sunbiz', 'sunbiz_flr_filings'],
    ['sunbiz', 'sunbiz_flr_debtors'],
    ['sunbiz', 'sunbiz_flr_events'],
    ['sunbiz', 'sunbiz_flr_secured'],
    ['sunbiz', 'sunbiz_fic_filings'],
    ['sunbiz', 'sunbiz_fic_events'],
    ['dbpr',   'dbpr_licenses'],
] %}

with list_files as (
    -- STEP 1: one SELECT per raw table, joined with "union all". loop.last is
    -- true on the last turn of the loop, which needs no "union all" after it.
    {% for source_name, table_name in raw_tables %}
    select '{{ table_name }}' as raw_table, source_file, list_date, loads, line_count
    from ({{ state_list_files(source(source_name, table_name)) }}) as files
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

-- STEP 2: the day each file was fetched.
select
    l.raw_table,
    l.source_file,
    l.list_date,                                     -- NULL when the name holds no date we know
    l.loads,                                         -- how many times COPY loaded the file
    l.line_count,
    m.fetched_at_utc::date                           as fetched_on
    -- NULL when the manifest has no row for the file, and then a test stops
    -- the build: nothing could say whether the list's date is right.
from list_files as l
left join {{ ref('stg_datum__fetch_manifest') }} as m
    on m.source_file = l.source_file
