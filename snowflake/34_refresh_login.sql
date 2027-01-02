-- 34_refresh_login.sql: a login of its own for the nightly refresh, and the schemas where it builds the live tables.

-- Why: the refresh will run on Railway (decision d39), and a program outside this Mac needs a key to get into Snowflake.
-- The key of the "datum" connection can change everything here, so it stays on the Mac. This login can do the night's work
-- and nothing else, so a key that got out could not raise the spending cap, make users or touch the development tables.
-- Andres approved this login on Jan 1, 2027. 1 credit is about $3, and this script uses none worth counting.
--
-- What it can do: use datum_wh, read every raw table, add rows to the ones it loads, and build the tables of the five
-- PROD_ schemas, which it owns. It has no right to delete or change a raw row.
--
-- What somebody with a stolen key could do: change or drop the PROD_ tables, so that a wrong report could go out with the
-- next load, add wrong raw rows, replace or remove the files on the stages, read every raw table (public records, and some
-- hold people's names), and spend money. The cap stops what runs on datum_wh. It does NOT stop everything: by default
-- every login may use Snowflake's AI functions, which no cap on a warehouse counts, and a warehouse and two
-- compute pools that Snowflake makes for notebooks (docs.snowflake.com/en/user-guide/resource-monitors). So lock the login as soon as the key may be out.
--
-- How to run it, once, from the VS Code terminal:
--     snow sql -c datum -f snowflake/34_refresh_login.sql
-- It is safe to run again. The login has no key yet, so nobody can use it. scripts/make_refresh_key.sh makes the key.
-- To lock the login at once:  USE ROLE USERADMIN; ALTER USER datum_refresh_svc SET DISABLED = TRUE;
-- To undo it all:             USE ROLE USERADMIN; DROP USER datum_refresh_svc; DROP ROLE datum_refresh;
--                             USE ROLE SYSADMIN;  DROP SCHEMA datum.prod_staging;   -- and the other four

USE ROLE USERADMIN;

CREATE ROLE IF NOT EXISTS datum_refresh COMMENT = 'The nightly refresh: adds raw rows and builds the PROD_ schemas';

CREATE USER IF NOT EXISTS datum_refresh_svc
  TYPE = SERVICE                                -- a program: it can have no password and can't sign in to the website
  DEFAULT_ROLE = datum_refresh
  DEFAULT_SECONDARY_ROLES = ()                  -- the default, ALL, would add every other role this user is ever given
  DEFAULT_WAREHOUSE = datum_wh
  STATEMENT_TIMEOUT_IN_SECONDS = 1800           -- the longest query of a full build took 7 minutes. This ends a hung one. It is a default, and the login could raise it
  COMMENT = 'The nightly refresh on Railway (decision d39). Its key is made by scripts/make_refresh_key.sh';

GRANT ROLE datum_refresh TO USER datum_refresh_svc;
GRANT ROLE datum_refresh TO ROLE accountadmin;  -- so that an admin can test it. Not to sysadmin, the role of everyday work, which could then overwrite a live table by accident

USE ROLE SYSADMIN;

GRANT USAGE ON WAREHOUSE datum_wh TO ROLE datum_refresh;
GRANT USAGE ON DATABASE datum     TO ROLE datum_refresh;
GRANT USAGE ON SCHEMA datum.raw   TO ROLE datum_refresh;

-- The raw tables. dbt reads them all. The refresh loads eight of them, the ones of src/datum/refresh.py, and
-- tests/test_refresh_login.py compares the two lists. A table that is added later needs a GRANT SELECT of its own.
GRANT SELECT ON ALL TABLES IN SCHEMA datum.raw         TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_cor_daily       TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_flr_filings     TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_flr_debtors     TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_flr_events      TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_flr_secured     TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_fic_filings     TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.sunbiz_fic_events      TO ROLE datum_refresh;
GRANT INSERT ON TABLE datum.raw.fetch_manifest         TO ROLE datum_refresh;

-- Their stages, where a file lands before it is loaded. WRITE includes replacing and removing a file there.
GRANT USAGE ON FILE FORMAT datum.raw.fixed_width                TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_stage               TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_flr_filings_stage   TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_flr_debtors_stage   TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_flr_events_stage    TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_flr_secured_stage   TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_fic_filings_stage   TO ROLE datum_refresh;
GRANT READ, WRITE ON STAGE datum.raw.sunbiz_fic_events_stage    TO ROLE datum_refresh;

-- The live tables' place. dbt names a schema after its target and the folder of the model (pipeline/dbt_project.yml).
-- They are made here, so the login needs no right to make schemas.
CREATE SCHEMA IF NOT EXISTS datum.prod_staging;
CREATE SCHEMA IF NOT EXISTS datum.prod_intermediate;
CREATE SCHEMA IF NOT EXISTS datum.prod_marts;
CREATE SCHEMA IF NOT EXISTS datum.prod_reference;
CREATE SCHEMA IF NOT EXISTS datum.prod_evals;

GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA datum.prod_staging      TO ROLE datum_refresh;
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA datum.prod_intermediate TO ROLE datum_refresh;
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA datum.prod_marts        TO ROLE datum_refresh;
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA datum.prod_reference    TO ROLE datum_refresh;
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA datum.prod_evals        TO ROLE datum_refresh;

USE ROLE SECURITYADMIN;                         -- a grant on tables that don't exist yet needs this role

-- Everyday work may read the live tables and not write them.
GRANT SELECT ON FUTURE TABLES IN SCHEMA datum.prod_staging      TO ROLE sysadmin;
GRANT SELECT ON FUTURE TABLES IN SCHEMA datum.prod_intermediate TO ROLE sysadmin;
GRANT SELECT ON FUTURE TABLES IN SCHEMA datum.prod_marts        TO ROLE sysadmin;
GRANT SELECT ON FUTURE TABLES IN SCHEMA datum.prod_reference    TO ROLE sysadmin;
GRANT SELECT ON FUTURE TABLES IN SCHEMA datum.prod_evals        TO ROLE sysadmin;
GRANT SELECT ON FUTURE VIEWS  IN SCHEMA datum.prod_staging      TO ROLE sysadmin;

SHOW GRANTS TO ROLE datum_refresh;              -- proof: no DELETE, no TRUNCATE, no UPDATE, and nothing in a DEV_ schema
SHOW GRANTS TO USER datum_refresh_svc;          -- proof: one role
SHOW GRANTS TO ROLE public;                     -- what every login here may do besides, this one too
