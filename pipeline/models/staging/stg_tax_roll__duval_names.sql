-- ---------------------------------------------------------------------------
-- stg_tax_roll__duval_names.sql: the STAGING model for Jacksonville's own copy
-- of the business property tax roll (leg N1).
--
-- Why it is read beside the state's copy, which also holds Duval: it gives the
-- owner's full name, where the state's stops at 30 letters, and the name on
-- the store, which the state's does not have.
--
-- Grain: one row per account, from the newest file only. An account that gives
-- two different owners or store names is left out, because nothing says which
-- one is right. The state's copy then speaks for it.
--
-- People: an owner or a store name can be a person's name. Allowed in staging,
-- and no further (rulings R4 and R19).
--
-- Becomes the view DATUM.DEV_STAGING.STG_TAX_ROLL__DUVAL_NAMES.
-- ---------------------------------------------------------------------------

with newest_file as (
    select * from {{ source('tax_roll', 'tax_roll_duval') }}
    qualify source_file = max(source_file) over ()
),

distinct_rows as (
    select
        trim(acct_id)                                      as account_number,
        nullif(trim(regexp_replace(own_nam, '\\s+', ' ')), '') as owner_name,
        coalesce(length(trim(own_nam)) = 50, false)        as owner_name_may_be_cut,
        -- 70 names have exactly 50 letters, almost twice as many as have 49,
        -- and 23% of them end in a whole legal word like INC. Of the names a
        -- few letters shorter or longer 81% do, and of the 16 names with 51
        -- letters 15 do.
        nullif(trim(regexp_replace(dba_nam, '\\s+', ' ')), '') as store_name,
        to_date(regexp_substr(source_file, '[0-9]{4}-[0-9]{2}-[0-9]{2}')) as as_of,
        -- The day the county dated the file, which stands in its name.
        source_file,
        max(loaded_at)                                     as loaded_at
    from newest_file
    group by all
    -- Equal rows become one, so a file that is loaded twice changes nothing.
)

select * from distinct_rows
qualify count(*) over (partition by account_number) = 1
