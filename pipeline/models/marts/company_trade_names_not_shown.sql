-- ---------------------------------------------------------------------------
-- company_trade_names_not_shown.sql: how many registrations that name a
-- company as an owner a report does not show (leg J1).
--
-- Why it exists: since leg J1 a report lists the names its company is
-- registered to trade under, and says "No trade name registration lists this
-- company as its owner." when it has none. That sentence is only true when
-- the register names the company on no registration at all. Many
-- registrations that do name it never reach company_trade_names: one that a
-- person co-owns, one whose owners changed after the row we hold, one whose
-- link is AMBIGUOUS, one with more owners than its line shows. On Dec 17,
-- 2026, 42,605 companies were named by their document number on such a
-- registration and had no trade name a report could show. This table lets
-- the report tell those companies from the ones the register names nowhere.
--
-- What a row says: "the register names this company, by its document
-- number or on a CONFIRMED link, on this many registrations that are not
-- known to have ended, and a report shows none of those". Nothing more.
--
-- What a "registration that names the company" is here, two kinds, joined:
--   1. An owner block the state marks C whose charter number is the
--      document number of a company in company_search. The registration's
--      status in int_fictitious_name_status is active, or the registration
--      is not in that model at all, which for a registration with a company
--      owner means its owners changed after the row we hold (leg F1): its
--      status is then not known, and it is counted, because it may still name
--      the company.
--   2. An active row of company_trade_names, whatever its link. This adds
--      the few registrations linked by name and zip code, whose owner gave
--      no number.
-- What a report shows (src/datum/report_builder.py, PostgresReportBackend):
--   a row of company_trade_names that is active, has an expiration date and
--   is linked_by_document_number. Those are subtracted.
--
-- Privacy (leg F1): no registration number and no name leaves this model.
-- A registration that a person co-owns, or whose owners changed, has its
-- number held back past staging by assert_no_person_only_registration_past_staging
-- and assert_no_registration_with_changed_owners_past_staging, and this
-- table keeps that promise by holding a count per company and nothing else.
-- The owner's name and address are not selected.
--
-- Columns:
--   document_number          the company's Sunbiz document number
--   registrations_not_shown  how many registrations that name it a report
--                            does not show. At least 1: a company with none
--                            has no row
--
-- Grain: one row per company.
--
-- Becomes the table DATUM.DEV_MARTS.COMPANY_TRADE_NAMES_NOT_SHOWN.
-- ---------------------------------------------------------------------------


with named_by_number as (
    -- STEP 1: kind 1. One row per registration per company it names by
    -- number. The inner join to company_search keeps a charter number only
    -- when it IS a company's document number.
    select distinct
        o.registration_number,
        o.owner_charter_number                       as document_number
    from {{ ref('stg_sunbiz__fic_owners') }} as o
    inner join {{ ref('company_search') }} as c
        on c.document_number = o.owner_charter_number
    where o.is_company
),

not_ended as (
    -- STEP 2: keep a registration that is active, or whose status is not
    -- known because it has no row in the status model.
    select
        n.registration_number,
        n.document_number
    from named_by_number as n
    left join {{ ref('int_fictitious_name_status') }} as s
        on s.registration_number = n.registration_number
    where s.registration_number is null
       or s.status = 'active'
),

named as (
    -- STEP 3: kind 2 joined to kind 1. UNION, not UNION ALL, so a
    -- registration of both kinds is counted once.
    select registration_number, document_number from not_ended
    union
    select registration_number, document_number
    from {{ ref('company_trade_names') }}
    where status = 'active'
),

shown as (
    -- STEP 4: what a report shows, the same three conditions as its query.
    select registration_number, document_number
    from {{ ref('company_trade_names') }}
    where status = 'active'
      and expiration_date is not null
      and linked_by_document_number
)

-- STEP 5: count, per company, what is named and not shown.
select
    n.document_number,
    count(*)                                         as registrations_not_shown
from named as n
left join shown as s
    on s.registration_number = n.registration_number
   and s.document_number = n.document_number
where s.registration_number is null
group by n.document_number
