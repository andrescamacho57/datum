-- 33_cap_second_warehouse.sql: put a spending cap on COMPUTE_WH, the warehouse that comes with the account.

-- Why: the monitor of script 01 watches datum_wh alone. A query that names no warehouse can run on compute_wh, which
-- stays awake for 10 minutes after each query. In December 2026 that cost about 1.75 credits, about $5, and no cap saw it.
-- Andres approved this cap on Dec 27, 2026. 1 credit is about $3 at the list price of our Enterprise edition.
-- Datum's own work runs on datum_wh, so nothing of Datum stops when this cap is reached.
--
-- How to run it, once, from the VS Code terminal:
--     snow sql -c datum -f snowflake/33_cap_second_warehouse.sql
-- To undo it: USE ROLE ACCOUNTADMIN; ALTER WAREHOUSE compute_wh UNSET RESOURCE_MONITOR; DROP RESOURCE MONITOR compute_wh_monthly;

USE ROLE ACCOUNTADMIN;                          -- only this role can create a resource monitor and attach it

CREATE RESOURCE MONITOR IF NOT EXISTS compute_wh_monthly
  WITH CREDIT_QUOTA = 1                         -- 1 credit is one hour awake on the smallest size
  FREQUENCY = MONTHLY
  START_TIMESTAMP = IMMEDIATELY
  TRIGGERS ON 80 PERCENT DO NOTIFY
           ON 100 PERCENT DO SUSPEND;           -- running queries finish, then the warehouse stops

ALTER WAREHOUSE compute_wh SET RESOURCE_MONITOR = compute_wh_monthly;

SHOW WAREHOUSES;                                -- proof: the resource_monitor column names a monitor on both rows
