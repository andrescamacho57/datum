-- ---------------------------------------------------------------------------
-- stg_sunbiz__fic_filings.sql: the STAGING model for fictitious-name
-- REGISTRATIONS.
--
-- A fictitious name is a name a business trades under that is not its
-- registered name (a trade name, or DBA). Each raw row is one 2,098-character
-- line: one registration, with up to ten owners written side by side at the
-- end of the line. This model cuts the registration's own fields into named
-- columns. The owners are cut by stg_sunbiz__fic_owners.
--
-- Grain: one row per registration number. The same registration can be sent
-- twice (it happened once between 2026-10-26 and 2026-11-18), and the row
-- from the newest file wins.
--
-- Left out: a line that is not 2,098 characters long. The snapshot of
-- 2026-10-03 holds 21 registrations that a line break typed inside a field
-- cut into 54 pieces. Their fields cannot be found by position, so they stop
-- at raw (snowflake/24_fictitious_names_raw.sql counts them).
--
-- Positions: the state's own readme, quoted in docs/access/sunbiz.md.
--
-- Becomes the view DATUM.DEV_STAGING.STG_SUNBIZ__FIC_FILINGS.
-- ---------------------------------------------------------------------------


with source as (
    -- STEP 1: read the raw table and label each row with its file kind and
    -- the date the state published the file.
    select
        line,                                        -- the full 2,098-character line from the state file
        source_file,                                 -- which staged file the line came from (provenance)
        loaded_at,                                   -- when COPY loaded it (provenance)

        case                                         -- a daily file is named for its date: 20261003f.txt.gz
            when regexp_like(source_file, '[0-9]{8}f\\.txt\\.gz') then 'daily'
            else 'quarterly'                         -- otherwise it is the snapshot, FICFILE.TXT.gz
        end as source_kind,
        -- regexp_like must match the WHOLE text: eight digits, the letter f,
        -- then the literal ending .txt.gz. The two backslashes reach the
        -- pattern as one, which makes each dot a literal dot.

        case
            when regexp_like(source_file, '[0-9]{8}f\\.txt\\.gz')
                then try_to_date(left(source_file, 8), 'YYYYMMDD')   -- daily: the date is in the name
            else '{{ var("sunbiz_fic_snapshot_date") }}'::date
            -- quarterly: the day the state wrote the snapshot. The file has
            -- no date in its name, so the date is one project variable
            -- (dbt_project.yml), read by every fictitious-name model.
        end as published_on
    from {{ source('sunbiz', 'sunbiz_fic_filings') }}
),

parsed as (
    -- STEP 2: cut each line into columns with substr(line, start, length).
    select
        nullif(trim(substr(line, 1, 12)), '')            as registration_number,
        -- Characters 1–12: the registration's own number, e.g. G00000000000.

        nullif(trim(substr(line, 13, 192)), '')          as fictitious_name,
        -- Characters 13–204: the name the business trades under.
        -- nullif(x, '') makes a blank a true NULL. It matters most on these
        -- two columns: a line is never NULL, so without it a blank number or
        -- name would be an empty text, and the not_null tests on them could
        -- never fail (review of leg F1, round 1).

        nullif(trim(substr(line, 205, 12)), '')          as county,
        -- Characters 205–216: the county, or MULTIPLE.

        nullif(trim(substr(line, 217, 40)), '')          as address_1,
        -- Characters 217–256: the mailing address the registration gave, first line.

        nullif(trim(substr(line, 257, 40)), '')          as address_2,
        -- Characters 257–296: second address line, usually blank.

        nullif(trim(substr(line, 297, 28)), '')          as city,
        -- Characters 297–324: city.

        nullif(trim(substr(line, 325, 2)), '')           as state,
        -- Characters 325–326: two-letter state code.

        nullif(trim(substr(line, 327, 10)), '')          as zip,
        -- Characters 327–336: ZIP code, 5 digits or ZIP+4.

        nullif(trim(substr(line, 337, 2)), '')           as country,
        -- Characters 337–338: country code.

        try_to_date(substr(line, 339, 8), 'MMDDYYYY')    as filed_date,
        -- Characters 339–346: the date the registration was filed, month
        -- first. try_to_date returns NULL when the text is not a date. A few
        -- dozen rows hold a year such as 9401: they parse, and the models
        -- past staging treat a date outside a sane range as unknown.

        substr(line, 352, 1)                             as status_code,
        -- Character 352: A = active, C = cancelled, E = expired. (Characters
        -- 347–351 are a page count, which nothing here needs.)

        try_to_date(substr(line, 353, 8), 'MMDDYYYY')    as cancellation_date,
        -- Characters 353–360: the date the registration was cancelled, blank on most rows.

        try_to_date(substr(line, 361, 8), 'MMDDYYYY')    as expiration_date,
        -- Characters 361–368: the date the registration will expire. A
        -- registration runs to December 31 of its fifth year.

        try_to_number(substr(line, 369, 5))              as owner_count,
        -- Characters 369–373: how many owners the state counts on the registration.

        nullif(trim(substr(line, 388, 1)), '')           as more_than_ten_owners,
        -- Character 388: Y when the registration has more owners than the
        -- ten the line has room for. (Characters 374–387 are a federal
        -- employer number, which is left in raw: nothing here needs it.)

        source_kind,                                 -- 'quarterly' or 'daily'
        published_on,                                -- the date the state published the file
        source_file,                                 -- provenance: the exact file
        loaded_at                                    -- provenance: when we loaded it

    from source
    -- Read from STEP 1 above.

    where length(line) = 2098
    -- Keep only a line of exactly the documented length. A blank line and a
    -- piece of a cut record both fail this, and neither can be cut by position.

    qualify row_number() over (
        partition by nullif(trim(substr(line, 1, 12)), '')
        order by published_on desc, loaded_at desc, line desc
    ) = 1
    -- One row per registration: number that registration's rows from the
    -- newest file to the oldest and keep the first. qualify filters on a
    -- window function, the way where filters on a column. The last sort key,
    -- the line itself, only makes the choice repeatable if one file ever
    -- holds the same registration twice. stg_sunbiz__fic_owners sorts the
    -- same way, so both models read the same line. Lines with a blank
    -- number, if one ever arrives, fall into one group and keep one row with
    -- a NULL number, and the not_null test then stops the build.
)

select * from parsed
