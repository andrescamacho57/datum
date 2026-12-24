-- Ruling R33 on every spelling that anybody thought of: a person who is on no list of
-- given names, beside a business, with each sign between them and in both orders. Rows
-- are returned when a line shows the person, and the test fails. Every name is invented.
--
-- It asks the macros, as assert_names_and_units_are_read_as_written.sql does for single
-- lines. What the model does with a line that names somebody is in its unit tests.
--
-- Known to be open (question Q158), and so not in the lists: names joined by no sign at
-- all, or by a hyphen without spaces. A stop behind an initial is no such sign.
with people as (
    select * from (values
        ('XANTHE QUILLBY'), ('Xanthe Quillby'), ('XANTHÉ QUILLBY'), ('QUILLBY, XANTHE'), ('QUILLBY,XANTHE'), ('QUILLBY XANTHE'),
        ('X QUILLBY'), ('X.QUILLBY'), ('QUILLBY, X'), ('XANTHE QUILLBY JR'), ('XANTHE QUILLBY, MD'), ('MR. QUILLBY'),
        ('XANTHE O''QUILLBY'), ('XANTHE FERN-QUILLBY'), ('XANTHE & JOE QUILLBY'), ('XANTHE QUILLBY 904-555-0100')
    ) as v (person)
),

businesses as (
    -- has_legal_word is TRUE when business_part() decides about the line.
    select * from (values
        ('ACME FOODS LLC', true), ('ACME FOODS, LLC', true), ('ACME L.L.C.', true), ('ACME, INC. #12', true), ('ACME & SONS LLC', true),
        ('JOE''S BAR INC', true), ('ACME INC OF FLORIDA', true), ('PARTNERS BAR LLC', true), ('SONS OF ACME INC', true),
        -- a legal word can begin a business's name
        ('LIMITED BRANDS LLC', true), ('COMPANY STORE INC', true), ('LP GAS INC', true), ('CORPORATION SERVICE COMPANY', true),
        ('SUBWAY', false), ('SUBWAY #12', false), ('SUBWAY NO 12', false), ('SUBWAY STORE NUMBER 12', false), ('STORE 12', false), ('CORNER MARKET', false), ('JOE''S BAR', false), ('12TH ST', false)
    ) as v (business, has_legal_word)
),

signs as (
    select * from (values
        (' / ', ''), ('/', ''), (' /', ''), ('/ ', ''), (' - ', ''), (' -', ''), ('- ', ''),
        (' -- ', ''), ('--', ''), (' (', ')'), ('(', ')'), (' [', ']'), (' {', '}'), (' "', '"'),
        (' ''', ''''), (' `', '`'), (': ', ''), (':', ''), ('; ', ''), (', ', ''), (',', ''), (' ,', ''),
        (' . ', ''), ('...', ''), (' | ', ''), (' \\ ', ''), (' * ', ''), (' @ ', ''), (' = ', ''),
        (' ~ ', ''), (' _ ', ''), (' ? ', ''), (' % ', ''), (' < ', ''), (' > ', ''), (' ^ ', ''),
        (' – ', ''), (' — ', ''), (' • ', ''), (' W/ ', ''), (' DBA ', ''), (' D/B/A ', ''), (' C/O ', ''),
        (' DOING BUSINESS AS ', ''), (' TRADING AS ', ''), (' KNOWN AS ', ''), (' FORMERLY ', ''), (' CARE OF ', ''),
        ('.', ''), (' .', ''),
        (' & ', ''), ('&', ''), (' + ', ''), (' ! ', ''), (' $ ', ''), (' AND ', ''), (' OR ', ''), (' WITH ', '')
    ) as v (sign, closing)
),

lines as (
    select person || sign || business || closing as line, has_legal_word from people cross join businesses cross join signs
    -- (the stop in QUILLBY, X.SUBWAY belongs to the initial, so no sign stands there)
    where not (sign = '.' and person = 'QUILLBY, X')
    union all
    select business || sign || person || closing,        has_legal_word from people cross join businesses cross join signs
),

parted as (
    select
        *,
        -- XANTHE is on no list. JOE is, as in the seed.
        array_construct('MARIA', 'JOE')                    as given_names,
        array_construct('MARKET', 'BAR', 'STORE', 'FOODS') as store_words,
        {{ parties_in_front('line') }}                     as front,
        {{ all_parties('line') }}                          as parties,
        {{ first_party('line') }}                          as first_party
    from lines
),

judged as (
    select
        line,
        case
            when {{ points_to_someone('line') }} then null
            when has_legal_word then {{ business_part('line', 'front', 'false', 'given_names', 'store_words') }}
            -- Without a legal word the model shows a line as it is written when nobody stands in it, and
            -- otherwise its first party, when nobody stands in that one.
            when not {{ names_someone('parties', 'given_names', 'store_words') }} then line
            when not {{ names_someone(all_parties('first_party'), 'given_names', 'store_words') }} then first_party
        end                                                as shown
    from parted
)

select line, shown from judged where contains(upper(shown), 'QUILLBY')
