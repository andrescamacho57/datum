-- ---------------------------------------------------------------------------
-- assert_tax_roll_marks_every_cut_name.sql: a SINGULAR test
-- (returns the BAD rows; zero rows = PASS).
--
-- The rule: where a county cuts its owner names at a number of letters, every
-- name of that length carries the mark owner_name_may_be_cut.
--
-- Why it matters: stg_tax_roll__accounts takes the longest names of a county
-- for the cut ones. A few longer ones, such as names typed in by hand, could
-- take the mark from every cut name of that county, and a link rule would then
-- read a name without its end as a whole one.
--
-- How a cut shows: from 25 letters on, each further letter leaves a little
-- fewer names, and at a cut they stop at once. So a row here is a length that
-- 10 names or more have, that hardly any name goes beyond by one letter, and
-- at which some names have no mark.
--
-- When it fails: look at that county's names. Its limit has to be written into
-- the model, because the longest name no longer tells it.
-- ---------------------------------------------------------------------------

with names_by_length as (
    select
        a.county_number,
        length(trim(r.own_nam))                            as letters,
        -- Counted as the county sent them, as the model does.
        count(*)                                           as names,
        count_if(a.owner_as_of = a.roll_date and not a.owner_name_may_be_cut) as names_without_the_mark
        -- A later date than the roll's means that the name is Jacksonville's,
        -- which has a rule of its own.
    from {{ ref('stg_tax_roll__accounts') }} as a
    inner join {{ source('tax_roll', 'tax_roll_state') }} as r
        on  r.source_file = a.source_file
        and trim(r.acct_id) = a.account_number
    where trim(r.own_nam) <> ''
    group by a.county_number, letters
)

select
    n.*,
    coalesce(longer.names, 0)                              as names_one_letter_longer
from names_by_length as n
left join names_by_length as longer
    on  longer.county_number = n.county_number
    and longer.letters = n.letters + 1
where n.letters >= 25
  and n.names >= 10
  and coalesce(longer.names, 0) < n.names / 10
  and n.names_without_the_mark > 0
