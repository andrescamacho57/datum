-- 32_sample_store_links.sql: draw 50 links between a store and its company for an outside check (leg N2, question Q157).

-- Why: the links of rulings R31, R32, R37, R43 and R44 are made by rules, and the tests only show that the rules do what they say.
-- Whether a store really belongs to the company needs somebody who looks it up. Since Dec 25, 2026 that is an AI that is
-- not one of our own models, with a few wrong links mixed in to show that it notices them.
--
-- The draw leans toward the kinds of link that could be wrong most easily, so it does not measure how many of ALL links
-- are right. The numbers in the DECODE lists say how many of each kind are drawn. A kind that is not named gets one link
-- (the last number of the list), so that it shows up here. One link clears nothing: name the kind and give it 10.
-- On Dec 25, 2026 the kinds cut_name_only_company_ever, name_before_tail_* and name_before_number_address were drawn and
-- checked in a second round, two links of each.
-- MD5 of a fixed word and the place's id puts the rows in an order that nobody chose and that a rerun repeats. Change the
-- word for a new sample.
--
-- How to run it, from the VS Code terminal, after `dbt build`:
--     snow sql -c datum -f snowflake/32_sample_store_links.sql
-- It only reads. Its rows can name a person (name_on_the_tax_record), so they stay on this Mac: read them before any of
-- them is given to an outside model, and hand over only the business's name, its address and the company.
-- Cost: one query on the X-Small warehouse, under a minute of the 1 credit an hour it costs while it runs.

USE ROLE SYSADMIN;                                         -- the role that owns DATUM
USE WAREHOUSE datum_wh;                                    -- the cost-capped X-Small warehouse (the only one we use)

WITH tie AS (
    -- every confirmed link, with the number of links of its kind to draw
    SELECT 'tax_roll' AS source, source_record_id, document_number, matched_on,
           DECODE(matched_on, 'brand_tax_mail', 3, 'name_without_ending_address', 2, 'cut_name_address', 2,
                  'name_only_company_ever', 1, 'name_both_outside_florida', 1, 'name_address', 1,
                  'cut_name_only_company_ever', 2, 'name_before_tail_address', 2, 'name_before_tail_only_company_ever', 2,
                  'name_before_tail_both_outside_florida', 2, 'name_before_number_address', 2, 1) AS links_to_draw
    FROM datum.dev_intermediate.int_tax_account_links
    WHERE link_status = 'CONFIRMED'
    UNION ALL
    SELECT 'tax_roll', source_record_id, document_number, matched_on, 10
    FROM datum.dev_intermediate.int_tax_account_shop_links
    UNION ALL
    SELECT 'fdacs', source_record_id, document_number, matched_on,
           DECODE(matched_on, 'permit_owner', 4, 'tax_account', 3, 'legal_name', 3, 1)
    FROM datum.dev_intermediate.int_food_permit_links
    WHERE link_status = 'CONFIRMED'
),

drawn AS (
    SELECT p.source, t.matched_on, p.source_record_id, p.place_name, p.street, p.unit, p.city, p.zip5, p.county,
           p.citation, p.source_url, p.document_number, t.links_to_draw,
           COUNT(*) OVER (PARTITION BY p.source, t.matched_on) AS links_of_this_kind,
           ROW_NUMBER() OVER (PARTITION BY p.source, t.matched_on ORDER BY MD5('dec25' || p.place_id)) AS n
    FROM datum.dev_marts.company_places AS p
    INNER JOIN tie AS t
        ON t.source = p.source AND t.source_record_id = p.source_record_id AND t.document_number = p.document_number
)

SELECT d.source, d.matched_on, d.links_of_this_kind, d.source_record_id, d.place_name, d.street, d.unit, d.city, d.zip5,
       d.county, d.citation, d.source_url, a.owner_name AS name_on_the_tax_record,
       d.document_number, c.entity_name, c.status_code, c.principal_address_1, c.principal_city, c.principal_state,
       c.principal_zip, c.file_date
FROM drawn AS d
INNER JOIN datum.dev_marts.entity_lookup AS c ON c.document_number = d.document_number
LEFT JOIN datum.dev_staging.stg_tax_roll__accounts AS a ON d.source = 'tax_roll' AND a.account_key = d.source_record_id
WHERE d.n <= d.links_to_draw
ORDER BY d.source, d.matched_on, d.n;
