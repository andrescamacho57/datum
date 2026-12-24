-- ---------------------------------------------------------------------------
-- int_tax_account_links.sql: which company does each business property tax
-- account belong to? (Leg N2.)
--
-- Why not link_to_companies(), the macro of the other link models: that rule
-- confirms a name at the ZIP code of the company's principal address (R1), and
-- a chain's store is almost never there. So this model follows ruling R31, the
-- macro link_by_legal_name(), which compares the WHOLE legal name, its legal
-- ending included, and then asks for a second fact.
--
-- No names (ruling R4). Columns are those of every link model. party_seq is
-- always 1, and source_date is the day the owner's name stands for.
--
-- Grain: one row per account per candidate company.
-- Becomes the table DATUM.DEV_INTERMEDIATE.INT_TAX_ACCOUNT_LINKS.
-- ---------------------------------------------------------------------------

with accounts as (
    select
        account_key                                  as record_id,
        owner_as_of                                  as record_date,
        {{ name_key('owner_name') }}                 as written_key,
        {{ name_before_tail('owner_name') }}         as shorter_key,
        owner_name_may_be_cut                        as name_may_be_cut,
        {{ house_number('street') }}                 as site_number,
        zip5                                         as site_zip5,
        upper(city)                                  as site_city,
        {{ house_number('mail_street') }}            as mail_number,
        mail_zip5,
        upper(mail_city)                             as mail_city,
        not {{ is_florida('mail_state') }}           as is_mailed_outside_florida
    from {{ ref('stg_tax_roll__accounts') }}
),

{{ link_by_legal_name('accounts') }}

select
    a.record_id                                      as source_record_id,
    1                                                as party_seq,
    c.document_number,
    case when c.document_number is null then 'NO_MATCH' when c.is_confirmed then 'CONFIRMED' else 'AMBIGUOUS' end as link_status,
    case when c.is_confirmed then c.link_reason end  as matched_on,
    coalesce(c.link_reason, 'no_company_with_this_name') as link_reason,
    a.record_date                                    as source_date
from accounts as a
left join by_legal_name as c on c.record_id = a.record_id
