-- ---------------------------------------------------------------------------
-- int_federal_lien_streets.sql: does a lien give another street number than
-- the company it is linked to? (ruling R40)
--
-- Why: a lien is linked by name and ZIP code (ruling R1), and another street
-- does not by itself stop the link. When the two street numbers differ, the report says so on the
-- lien, and the reader can judge. No link and no flag changes.
--
-- The company has two address lines and so has a debtor, and the street can be
-- on either, so all of them count. is_other_number is TRUE only when both
-- sides have a number and none is the same. A lien with several debtors linked
-- to one company agrees when one of them does. A PO box or a line that starts
-- with a word has no number, and then nothing is said. Debtors that are
-- CONFIRMED on the company and debtors that only may be the company are judged
-- apart: the address of a possible match says nothing about a confirmed one.
--
-- What it can't tell: why. The company may have moved since the lien was
-- filed, or the lien may be another company's.
--
-- No address and no name leaves this model (ruling R4).
--
-- Grain: one row per lien, linked company and link status.
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_FEDERAL_LIEN_STREETS.
-- ---------------------------------------------------------------------------


with debtors as (
    -- STEP 1: the newest row of each debtor, the same one the link was made from.
    select filing_doc_number, debtor_seq, address_1, address_2
    from {{ ref('stg_sunbiz__flr_debtors') }}
    qualify row_number() over (
        partition by filing_doc_number, debtor_seq
        order by published_on desc, loaded_at desc
    ) = 1
),

numbers as (
    -- STEP 2: the number each of the four lines begins with, or NULL.
    select
        l.source_record_id,
        l.document_number,
        l.link_status,
        {{ house_number('d.address_1') }}            as lien_1,
        {{ house_number('d.address_2') }}            as lien_2,
        {{ house_number('c.principal_address_1') }}  as company_1,
        {{ house_number('c.principal_address_2') }}  as company_2
    from {{ ref('int_federal_lien_links') }} as l
    inner join debtors as d
        on d.filing_doc_number = l.source_record_id
        and d.debtor_seq = l.party_seq
    inner join {{ ref('entity_lookup') }} as c
        on c.document_number = l.document_number
)

-- STEP 3: one row per lien, company and link status. An equals sign with a NULL on one side
-- is never true, so an empty line can't agree with an empty line.
select
    source_record_id,
    document_number,
    link_status,
    max(case when coalesce(lien_1, lien_2) is not null
              and coalesce(company_1, company_2) is not null then 1 else 0 end) = 1
    and max(case when lien_1 = company_1 or lien_1 = company_2
                   or lien_2 = company_1 or lien_2 = company_2 then 1 else 0 end) = 0
        as is_other_number
from numbers
group by source_record_id, document_number, link_status
