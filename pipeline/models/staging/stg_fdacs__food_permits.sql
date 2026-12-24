-- ---------------------------------------------------------------------------
-- stg_fdacs__food_permits.sql: the STAGING model for the state's food store
-- permits (leg N1).
--
-- Why Datum has it: Sunbiz holds one principal address per company. This list
-- holds the stores themselves, each with its street and map position.
--
-- Grain: one row per permit, from the NEWEST download only. A store that
-- closed is missing from the newer list, so an older list must not answer.
-- Every permit is here, also the ice kiosks (type 510) and the vending
-- machines (515), which are not stores: 3,381 of 45,006 on Dec 24, 2026.
--
-- What it does not decide: which company holds the permit. The list names no
-- company, only owner_key, a number all permits of one holder share. Tying
-- that number to a company is the work of the link models.
--
-- People: a small store can carry its owner's name. Allowed in staging, and no
-- further (rulings R4 and R19).
--
-- Becomes the view DATUM.DEV_STAGING.STG_FDACS__FOOD_PERMITS.
-- ---------------------------------------------------------------------------

with newest_file as (
    -- The file name ends in the date, so the largest name is the newest file.
    select * from {{ source('fdacs', 'fdacs_food_permits') }}
    qualify source_file = max(source_file) over ()
),

cleaned as (
    select
        trim(food_entity_num)                              as permit_number,
        trim(fe_type)                                      as store_type_code,
        nullif(trim(regexp_replace(food_entity_name, '\\s+', ' ')), '') as store_name,
        nullif(trim(regexp_replace(address_line_1, '\\s+', ' ')), '')   as street,
        nullif(trim(regexp_replace(city, '\\s+', ' ')), '')             as city,
        -- 148 permits hold a line break in a value, most of them at the end of
        -- the street or the city. trim() alone takes away spaces only.
        nullif(trim(zip), '')                              as zip,
        -- As sent, so that a wrong ZIP code can be told from a missing one
        -- (ruling R29).
        iff(regexp_like(trim(zip), '[0-9]{5}(-?[0-9]{4})?'), left(trim(zip), 5), null) as zip5,
        -- Three ZIP codes have a digit too many or too few. Which one is wrong
        -- cannot be told, so they become NULL instead of another town's code.
        nullif(trim(county), '')                           as county_name,
        trim(owners_pk)                                    as owner_key,
        try_to_double(longitude)                           as longitude,
        try_to_double(latitude)                            as latitude,
        source_file,
        loaded_at
    from newest_file
)

select
    * exclude (longitude, latitude),
    -- A dozen permits carry a position outside Florida, though each has a
    -- Florida address. Such a position is a mistake of the list, and a store
    -- must not be called near or far because of it. The box is the state's.
    iff(longitude between -87.7 and -79.8 and latitude between 24.3 and 31.1, longitude, null) as longitude,
    iff(longitude between -87.7 and -79.8 and latitude between 24.3 and 31.1, latitude, null)  as latitude
from cleaned
