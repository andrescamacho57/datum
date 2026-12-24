-- ---------------------------------------------------------------------------
-- assert_company_places_show_no_person.sql: a SINGULAR test (returns the BAD
-- rows; zero rows = PASS).
--
-- The rule (rulings R4, R19 and R33): no place is shown under a person's name.
-- This test looks at the finished table and asks nothing of the macros that
-- made it, so that a fault in one of them can't hide itself here. It returns a
-- place whose name is not its company's own and holds a common given name and no
-- sign of a business: no legal word, no store word that is not also a surname
-- and no possessive. It also returns every name that points to a second one,
-- such as DOE JANE DBA ACME LLC.
--
-- It can't find a person whose given name is not on the list. That is why the
-- shown names are read by eye again when all counties are loaded (Q158).
--
-- Only the record's identifier is returned, and never the name.
-- ---------------------------------------------------------------------------

with places as (
    select
        p.place_id,
        upper(p.place_name)                          as shown,
        split(trim(regexp_replace(translate(upper(p.place_name), 'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÑÇ', 'AAAAAEEEEIIIIOOOOOUUUUNC'), '[^A-Z0-9]+', ' ')), ' ') as words
    from {{ ref('company_places') }} as p
    left join {{ ref('entity_lookup') }} as c on c.document_number = p.document_number
    where p.place_name is distinct from c.entity_name
    -- A company registered under its owner's name is a business (ruling R33).
),

lists as (
    select
        (select array_agg(word) from {{ ref('store_words') }} where not can_be_a_name) as store_words,
        (select array_agg(given_name) from {{ ref('given_names') }})                   as given_names
)

select p.place_id
from places as p
cross join lists as l
where (
        arrays_overlap(p.words, l.given_names)
    and not arrays_overlap(p.words, l.store_words)
    and not arrays_overlap(p.words, array_construct('LLC', 'INC', 'CORP', 'CORPORATION', 'INCORPORATED', 'COMPANY', 'LIMITED', 'LTD', 'LP', 'LLP', 'LLLP', 'PLLC', 'PLC'))
    and not regexp_like(p.shown, '.*(L[. ]+L[. ]+C|L[. ]+L[. ]+P).*')
    and not contains(p.shown, '''S')
)
or regexp_like(p.shown, '(.*[^A-Z])?(DBA|D/B/A|AKA|A/K/A|FKA|F/K/A|C/O|ATTN|TRUSTEE|TTEE|ET AL|ETAL)([^A-Z].*)?')
