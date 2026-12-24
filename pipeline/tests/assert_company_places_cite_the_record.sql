-- ---------------------------------------------------------------------------
-- assert_company_places_cite_the_record.sql: a SINGULAR test (returns the BAD
-- rows; zero rows = PASS).
--
-- The rule (ruling R34): a food store permit links the state's own page of that
-- one permit, and a Duval tax account links Jacksonville's own page of that one
-- account. For the other 66 counties no such page is known, and so the link is
-- the state's page about the roll, on the approved list search_page_sources,
-- and the citation carries the county, the account number and the roll's year.
--
-- The two addresses are written out here and not read from the project's
-- variables: a test that reads the same setting as the model agrees with
-- whatever the setting says (ruling R28).
-- ---------------------------------------------------------------------------

select p.place_id, p.source_url, p.citation
from {{ ref('company_places') }} as p
left join {{ ref('search_page_sources') }} as a
    on  a.source = p.source
    and a.search_page_url = p.source_url
left join {{ ref('stg_tax_roll__accounts') }} as r on 'tax:' || r.account_key = p.place_id
where case
    when p.source = 'fdacs' then
        p.source_url = 'https://gis.fdacs.gov/mapping/rest/services/DFS/DFS_FOOD_SAFETY_FACILITIES_PUBLIC_VIEW/MapServer/0/query'
            || '?where=FOOD_ENTITY_NUM%3D%27' || p.source_record_id
            || '%27&outFields=FOOD_ENTITY_NUM%2CFOOD_ENTITY_NAME%2CADDRESS_LINE_1%2CCITY%2CZIP%2CCOUNTY&returnGeometry=false&f=html'
        and p.citation = 'Florida food store permit ' || p.source_record_id
    when p.source_record_id like '26-%' then
        p.source_url = 'https://paopropertysearch.coj.net/Tangible/Detail.aspx?TPP=' || substr(p.source_record_id, 4)
        and p.citation = 'Duval County business property tax account ' || r.account_number || ', ' || year(r.roll_date) || ' roll'
    else
        a.source is not null
        and p.citation = p.county || ' County business property tax account ' || r.account_number || ', ' || year(r.roll_date) || ' roll'
end is distinct from true
-- "is distinct from true" also returns a row whose comparison is NULL.
