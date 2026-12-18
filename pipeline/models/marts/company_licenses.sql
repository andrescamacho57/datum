-- ---------------------------------------------------------------------------
-- company_licenses.sql: the DBPR contractor licenses that name a company and
-- are current and active in DBPR's file (leg K1).
--
-- DBPR = Florida Department of Business and Professional Regulation.
--
-- Why this mart exists: a shortlist card and a report say what kind of
-- contractor license names the company, with the license number and a link
-- to DBPR's own search, so that a reader can tell two companies apart and
-- check the license at the source. The kind is read from the license record
-- and from nothing else. It is never guessed from the company's name.
--
-- What a row says, and what it does not (ruling R11): in Florida a PERSON
-- holds the license that qualifies a business, and the license names that
-- business. A row here says that DBPR's file holds a current, active
-- contractor license that names this company. It does not say the company
-- holds a license, and it says nothing about the work the company does.
--
-- Which licenses are here:
--   - contractor licenses on a CONFIRMED link (int_dbpr_license_links), and
--   - only those whose status in the file is C (current) and A (active).
-- Which are not, each on purpose:
--   - an INACTIVE license (secondary status I). It is already a flag in
--     company_flags, and one record is not said twice on a report.
--   - a license on PROBATION or SUSPENDED (primary status P or S). Those two
--     statuses say something about discipline against the license holder,
--     who is a person, and ruling R12 keeps discipline off every page until
--     counsel has reviewed it (question Q1). Such a license is left out
--     whole: a line that named it without its status would read as if
--     nothing were the matter with it.
--   - a license whose file gives no second status. Nothing can be said of it.
--   - QB business records. The state gives them no number, and DBPR's search
--     finds a record by its number (ruling R27).
--   - AMBIGUOUS and NO_MATCH links (CLAUDE.md rule 3).
--
-- No names (ruling R4): neither the license holder's name nor the business
-- name on the license is in this table. The test
-- assert_company_licenses_hold_only_the_approved_columns.sql fixes the list
-- of columns.
--
-- The kind of license in words: the seed dbpr_license_type_map holds DBPR's
-- own words for 18 of the 25 contractor codes (ruling R14: the words are the
-- ones DBPR's discipline files print). For the other 7 codes license_type is
-- NULL, and a page then gives the code and no words. Nobody here wrote a
-- name for a code that DBPR's files did not give.
--
-- Grain: one row per company per license.
-- Becomes the table DATUM.DEV_MARTS.COMPANY_LICENSES.
-- ---------------------------------------------------------------------------

with manifest as (
    -- When each source file was fetched (ruling R23), and whether that time
    -- is an estimate. The SELECT is the macro fetch_manifest_rows in
    -- macros/flag_rules.sql, the same one company_flags reads.
    {{ fetch_manifest_rows() }}
),

license_kinds as (
    -- DBPR's words for a license code. The seed's test keeps one row per
    -- kind, and the code is unique in it as well (tested in _seeds.yml), so
    -- this join can never double a license.
    select
        occupation_code,
        license_type
    from {{ ref('dbpr_license_type_map') }}
)

select distinct
    ll.document_number,
    -- The company's Sunbiz document number.

    lic.alternate_license_number                     as license_number,
    -- The number as printed on the license, e.g. CGC9900001. It is what
    -- DBPR's search takes (ruling R27).

    lic.occupation_code,
    -- DBPR's code for the kind of license: the letters the number starts with.

    k.license_type,
    -- The kind in DBPR's words, e.g. Certified Roofing Contractor. NULL for
    -- a code the seed does not hold.

    case
        when lic.primary_status = 'C' and lic.secondary_status = 'A' then 'current, active'
    end                                              as license_status,
    -- The two statuses of the record in DBPR's file, in words. Every row has
    -- the same value, because the WHERE below keeps no other. The words are
    -- worked out from the record's own two statuses and are not a constant:
    -- if the WHERE ever let another record through (a license on probation,
    -- say), that row would arrive with NO status. The not_null test stops the
    -- build on it. Past the build, Postgres refuses the whole load that holds
    -- such a row, so the last good load stays live, and a page prints no
    -- license without the status. A constant would have labelled that record
    -- "current, active".

    lic.expiration_date,
    -- The day the license expires, as the file gives it.

    'dbpr'                                           as source,
    '{{ var("dbpr_license_search_url") }}'           as source_url,
    -- DBPR offers no link to one license (ruling R27): this is its own
    -- "verify a license" search page, and the license number finds the record.

    'Florida DBPR license ' || lic.alternate_license_number as citation,
    lic.source_file,
    m.fetched_at_utc                                 as fetched_at,
    m.is_approximate                                 as fetched_at_is_approximate
    -- TRUE when the license file's fetch time is an estimate (ruling R23).

from {{ ref('int_dbpr_license_links') }} as ll
inner join {{ ref('stg_dbpr__licenses') }} as lic
    on  lic.alternate_license_number = ll.source_record_id
    and lic.record_kind = 'contractor_license'
left join license_kinds as k
    on k.occupation_code = lic.occupation_code
left join manifest as m
    on m.source = 'dbpr' and m.source_file = lic.source_file
where ll.link_status = 'CONFIRMED'
  and lic.primary_status = 'C'
  and lic.secondary_status = 'A'
  -- C = current and A = active. A NULL in either column fails the comparison
  -- and so leaves the license out, which is what the header asks for.
