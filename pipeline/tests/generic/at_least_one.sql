-- ---------------------------------------------------------------------------
-- at_least_one.sql: a GENERIC test, which is one a .yml file can put on any
-- column by name (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg J1): a count column holds 1 or more. A table that has a row
-- only for something it counted must never hold a 0 or a negative number.
--
-- Used by company_trade_names_not_shown.registrations_not_shown in
-- models/marts/_trade_names.yml.
-- ---------------------------------------------------------------------------

{% test at_least_one(model, column_name) %}

select
    {{ column_name }} as below_one               -- the value that broke the rule
from {{ model }}
where {{ column_name }} < 1

{% endtest %}
