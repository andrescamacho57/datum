-- ---------------------------------------------------------------------------
-- assert_trade_names_cite_the_approved_search_page.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule: CLAUDE.md rule 3 wants a source URL that points at the specific
-- record. No address leads to one fictitious-name registration, so ruling R9
-- is applied to it: a trade name cites the state's search page, and the
-- registration number on the same row is what a reader types there. The one
-- approved address is the row sunbiz_fic of the seed search_page_sources.
-- This test fails when any trade name cites anything else, for example
-- after the project variable was changed and the seed was not.
--
-- Each row returned is one address that is not the approved one, with how
-- many trade names carry it.
-- ---------------------------------------------------------------------------

select
    t.source_url,                                -- the address that is not the approved one
    count(*) as trade_names                      -- how many rows carry it
from {{ ref('company_trade_names') }} as t
left join {{ ref('search_page_sources') }} as a  -- keep every row, approved or not
    on  a.source = 'sunbiz_fic'
    and a.search_page_url = t.source_url
where a.source is null                           -- no approved address behind this row
group by t.source_url
