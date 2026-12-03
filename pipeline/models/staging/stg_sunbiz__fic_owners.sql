-- ---------------------------------------------------------------------------
-- stg_sunbiz__fic_owners.sql: the STAGING model for the OWNERS of a
-- fictitious name.
--
-- What this model does: a registration line ends with ten owner blocks of
-- 171 characters each, side by side. This model turns each block that is
-- filled in into its own row, so a registration with three owners has three
-- rows here.
--
-- People are in this model. The state marks each owner P (a person) or
-- C (a company), and about 4 owners in 10 are people. Staging is the last
-- layer where a person's row may exist (ruling R4): the link model reads
-- only the rows where is_company is true, and no model past staging carries
-- an owner's name. A test fails if one does.
--
-- Grain: one row per owner block per registration, read from the same line
-- stg_sunbiz__fic_filings keeps (the newest file's).
--
-- Positions: the state's own readme, quoted in docs/access/sunbiz.md. Block
-- n starts at character 389 + 171 × (n − 1).
--
-- Becomes the view DATUM.DEV_STAGING.STG_SUNBIZ__FIC_OWNERS.
-- ---------------------------------------------------------------------------


with kept as (
    -- STEP 1: which file each registration's row came from. Reading it from
    -- the registrations model means the two models can never pick different
    -- lines for one registration.
    select
        registration_number,
        published_on,
        source_kind,
        source_file
    from {{ ref('stg_sunbiz__fic_filings') }}
),

lines as (
    -- STEP 2: the raw line of each kept registration.
    select
        k.registration_number,
        k.published_on,
        k.source_kind,
        k.source_file,
        r.loaded_at,
        r.line
    from {{ source('sunbiz', 'sunbiz_fic_filings') }} as r
    inner join kept as k
        on  k.source_file = r.source_file
        and k.registration_number = trim(substr(r.line, 1, 12))
    where length(r.line) = 2098
    -- The same length rule as the registrations model.

    qualify row_number() over (
        partition by k.registration_number
        order by r.loaded_at desc, r.line desc
    ) = 1
    -- One line per registration, chosen by the same sort keys the
    -- registrations model uses within one file.
),

slots as (
    -- STEP 3: the numbers 1 to 10, one row each. Joining every line to these
    -- ten rows gives ten rows per line, one per owner block.
    select row_number() over (order by seq4()) as owner_seq
    from table(generator(rowcount => 10))
    -- generator makes rows out of nothing: here ten of them. seq4() gives
    -- each a number, and row_number() turns those into exactly 1 to 10.
),

blocks as (
    -- STEP 4: cut out each owner block.
    select
        l.registration_number,
        s.owner_seq,
        substr(l.line, 389 + 171 * (s.owner_seq - 1), 171) as block,
        -- Block 1 starts at 389, block 2 at 560, and so on.
        l.published_on,
        l.source_kind,
        l.source_file,
        l.loaded_at
    from lines as l
    cross join slots as s
    -- cross join pairs every line with every one of the ten numbers.
),

parsed as (
    -- STEP 5: cut each block into columns. Positions are inside the block.
    select
        registration_number,
        owner_seq,
        -- Which block the owner sits in, 1 to 10.

        nullif(trim(substr(block, 13, 55)), '')          as owner_name,
        -- Block characters 13–67: the owner's name. A person's name for a P
        -- owner. (Characters 1–12 repeat the registration number.)

        nullif(trim(substr(block, 68, 1)), '')           as owner_name_format,
        -- Block character 68: P = a person, C = a company.

        coalesce(substr(block, 68, 1) = 'C', false)      as is_company,
        -- TRUE only when the state marked the owner C. Anything else, a
        -- blank included, is treated as a person: when the record does not
        -- say "company", the row goes no further than staging.

        nullif(trim(substr(block, 69, 40)), '')          as owner_address,
        -- Block characters 69–108: street address.

        nullif(trim(substr(block, 109, 28)), '')         as owner_city,
        -- Block characters 109–136: city.

        nullif(trim(substr(block, 137, 2)), '')          as owner_state,
        -- Block characters 137–138: two-letter state code.

        nullif(trim(substr(block, 139, 10)), '')         as owner_zip,
        -- Block characters 139–148: ZIP code as written, 5 digits or ZIP+4.

        nullif(trim(substr(block, 139, 5)), '')          as owner_zip5,
        -- The first 5 characters of the same field. The link model checks
        -- that they are five digits before it compares them.

        nullif(trim(substr(block, 149, 2)), '')          as owner_country,
        -- Block characters 149–150: country code.

        nullif(upper(trim(substr(block, 160, 12))), '')  as owner_charter_number,
        -- Block characters 160–171: the state calls this the owner's charter
        -- number. For a company registered in Florida it is the company's
        -- Sunbiz document number, the same number entity_lookup is keyed on.
        -- (Characters 151–159 are a federal employer number, left in raw.)

        published_on,                                -- the date the state published the file
        source_kind,                                 -- 'quarterly' or 'daily'
        source_file,                                 -- provenance: the exact file
        loaded_at                                    -- provenance: when we loaded it
    from blocks
    where trim(substr(block, 13)) <> ''
    -- Skip a block that holds nothing after the repeated registration
    -- number: an unused block. substr with two arguments runs to the end.
)

select * from parsed
