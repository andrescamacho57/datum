-- ---------------------------------------------------------------------------
-- five_digits_or_null.sql: a GENERIC test, which is one a .yml file can put
-- on any column by name (returns the BAD rows; zero rows = PASS).
--
-- The rule (leg F3, rule P2): a zip code column holds exactly five digits or
-- nothing. A value that is there and is anything else fails: four digits,
-- nine digits, a letter among them, or an empty text where a NULL belongs.
--
-- Used by company_trade_names.mailing_zip in models/marts/_trade_names.yml.
-- ---------------------------------------------------------------------------

{% test five_digits_or_null(model, column_name) %}

select
    {{ column_name }} as not_five_digits         -- the value that broke the rule
from {{ model }}
where {{ column_name }} is not null
  and not regexp_like({{ column_name }}, '[0-9]{5}')
  -- regexp_like must match the WHOLE value: exactly five characters, each a
  -- digit. An empty text is not NULL, so it reaches this line and fails it.

{% endtest %}
