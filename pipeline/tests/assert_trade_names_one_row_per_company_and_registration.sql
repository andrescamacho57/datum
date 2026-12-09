-- ---------------------------------------------------------------------------
-- assert_trade_names_one_row_per_company_and_registration.sql: a SINGULAR
-- test (returns the BAD rows; zero rows = PASS).
--
-- The grain of company_trade_names: one row per company per registration.
-- A company that sits in two owner blocks of one registration still gets one
-- row. A second row would show the search the same trade name twice for one
-- company, and the Postgres copy of leg F2 would count it twice.
-- ---------------------------------------------------------------------------

select
    document_number,                             -- the company
    registration_number,                         -- the registration that appears more than once for it
    count(*) as times_seen                       -- how many times
from {{ ref('company_trade_names') }}
group by document_number, registration_number    -- one group per company per registration
having count(*) > 1                              -- keep only the duplicates
