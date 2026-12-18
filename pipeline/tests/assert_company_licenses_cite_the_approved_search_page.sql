-- ---------------------------------------------------------------------------
-- assert_company_licenses_cite_the_approved_search_page.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule (ruling R27, and the same rule the flags follow): a page links a
-- record only to an address on the approved list, the seed
-- search_page_sources. For a DBPR license that is DBPR's own "verify a
-- license" search page, and the license number in the citation is what a
-- reader types there.
--
-- How it checks: every mart row must find its (source, address) pair in the
-- seed, and its citation must end in its own license number.
-- ---------------------------------------------------------------------------

select
    m.document_number,
    m.license_number,
    m.source_url,
    m.citation
from {{ ref('company_licenses') }} as m
left join {{ ref('search_page_sources') }} as a  -- keep every row, approved or not
    on  a.source = m.source
    and a.search_page_url = m.source_url
where a.source is null                                              -- no approved (source, address) pair behind it
   or m.citation is distinct from 'Florida DBPR license ' || m.license_number
