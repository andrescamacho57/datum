-- ---------------------------------------------------------------------------
-- stg_tax_roll__accounts.sql: the STAGING model for the business property tax
-- roll of all 67 counties (leg N1).
--
-- Why Datum has it: the roll names the company that owns the equipment at an
-- address, which is what ties a store to its company. Sunbiz holds only each
-- company's principal address.
--
-- Grain: one row per account, which is one business at one site, from each
-- county's NEWEST roll in the state's copy. For Duval the owner and the store's
-- name come from Jacksonville's own file where it has the account, because
-- that file is fuller and eleven months newer. The street always comes from the
-- state's copy.
--
-- What is not here: 358 accounts that only Jacksonville's newer file has, and
-- the second and later addresses of 112 Duval accounts with several sites,
-- because the state's copy gives each account one.
--
-- People: the owner of an account can be a person, such as a landlord with
-- furnished homes. Allowed in staging, and no further (rulings R4 and R19).
--
-- Becomes the view DATUM.DEV_STAGING.STG_TAX_ROLL__ACCOUNTS.
-- ---------------------------------------------------------------------------

with newest_rolls as (
    -- NAP26F202601_20260928T175042Z.csv is the roll of county 26, and the time
    -- is when the state last changed that county's zip. The state keeps one
    -- zip per county, so the latest time is the county's roll today. That a
    -- county's second roll holds all its accounts again is assumed from the
    -- state's words "Only the most current version of each roll type is posted"
    -- (docs/access/tax-roll.md).
    select * from {{ source('tax_roll', 'tax_roll_state') }}
    qualify split_part(source_file, '_', 2) = max(split_part(source_file, '_', 2)) over (partition by left(source_file, 5))
),

state_accounts as (
    select
        trim(co_no)                                        as county_number,
        trim(acct_id)                                      as account_number,
        to_date(trim(asmnt_yr) || '-01-01')                as roll_date,
        -- A roll describes January 1 of its year.
        nullif(trim(naics_cd), '')                         as industry_code,
        nullif(trim(regexp_replace(own_nam, '\\s+', ' ')), '')  as owner_name,
        length(trim(own_nam))                              as owner_letters,
        -- Counted with the double spaces, as the county counted them.
        nullif(trim(regexp_replace(own_addr, '\\s+', ' ')), '') as mail_street,
        nullif(trim(regexp_replace(own_city, '\\s+', ' ')), '') as mail_city,
        nullif(trim(own_state), '')                        as mail_state,
        iff(regexp_like(trim(own_zipcd), '[0 -]*') or trim(own_zipcd) = '99999', null, trim(own_zipcd)) as mail_zip,
        -- 00000, 99999 and a lone dash stand where a county has no ZIP code.
        -- Any other value is kept as sent, so that one that cannot be read,
        -- such as a Canadian code, can be told from a missing one (ruling R29).
        nullif(trim(regexp_replace(phy_addr, '\\s+', ' ')), '') as street,
        nullif(trim(regexp_replace(phy_city, '\\s+', ' ')), '') as city,
        iff(regexp_like(trim(phy_zipcd), '[0 -]*') or trim(phy_zipcd) = '99999', null, trim(phy_zipcd)) as zip,
        source_file,
        loaded_at
    from newest_rolls
)

select
    a.county_number || '-' || a.account_number             as account_key,
    -- An account number is a county's own, so two counties can use the same one.
    a.county_number,
    a.account_number,
    a.roll_date,
    a.industry_code,
    coalesce(d.owner_name, a.owner_name)                   as owner_name,
    case
        when d.owner_name is not null then d.owner_name_may_be_cut
        else coalesce(a.owner_letters >= percentile_disc(0.999) within group (order by a.owner_letters) over (partition by a.county_number) - 1, false)
    end                                                    as owner_name_may_be_cut,
    -- A county that cuts names writes them into a column of fixed width, so its
    -- longest names are the cut ones: 28 letters in Alachua and 30 in most
    -- others. One letter less counts too, for a cut that fell on a space.
    -- The longest is the length that 999 of 1,000 names stay within, because a
    -- few can be longer than the column: nine of Broward's hold a damaged
    -- letter, which counts as two or three. A county that never cuts has its
    -- longest names marked for nothing. Where more than one name in 1,000 is
    -- longer, the cut ones would lose their mark. Then
    -- assert_tax_roll_marks_every_cut_name.sql fails, and that county's limit
    -- has to be written in here.
    iff(d.owner_name is null, a.roll_date, d.as_of)        as owner_as_of,
    d.store_name,
    a.mail_street,
    a.mail_city,
    a.mail_state,
    a.mail_zip,
    iff(regexp_like(a.mail_zip, '[0-9]{5}(-?[0-9]{4})?'), left(a.mail_zip, 5), null) as mail_zip5,
    a.street,
    a.city,
    a.zip,
    iff(regexp_like(a.zip, '[0-9]{5}(-?[0-9]{4})?'), left(a.zip, 5), null) as zip5,
    a.source_file,
    d.source_file                                          as second_source_file,
    -- The second file this row was made from, where there is one (CLAUDE.md rule 3).
    a.loaded_at
from state_accounts as a
left join {{ ref('stg_tax_roll__duval_names') }} as d
    on  a.county_number = '26'                             -- Duval
    and d.account_number = a.account_number
    and d.as_of > a.roll_date
    -- When the state posts next year's roll and Jacksonville's newest file is
    -- still this year's, the state's copy is the one that knows the owner.
