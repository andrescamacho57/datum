{#
  ---------------------------------------------------------------------------
  place_matching.sql: the MACROS that tie a store's record to the company
  behind it, and cut a street address into parts that can be compared.

  A "place" is one site of a business: a store, an office, a warehouse. Two
  public records list places: the state's food store permits and the
  counties' business property tax roll (docs/access/).

  Why the macros of company_matching.sql are not enough: they confirm a link
  when the record's ZIP code is the ZIP code of the company's principal
  address (ruling R1). A chain's store is almost never there, and that is the
  whole reason these records are loaded. So ruling R31 in
  docs/phase_b_rulings.md compares more of the name and asks less of the
  address. The macros below are the comparing part of that ruling.
  ---------------------------------------------------------------------------
#}


{% macro legal_name_parts(relation) %}
    {%- for ending in legal_suffixes().split('|') -%}
        {%- if ending not in (legal_form_spellings().values() | sum(start=[])) -%}
            {{ exceptions.raise_compiler_error(ending ~ ' is in legal_suffixes() and has no form in legal_form_spellings()') }}
        {%- endif -%}
    {%- endfor %}
    {#-
      Adds three columns to a relation that has a column name_key (a name
      simplified by the macro name_key):

        legal_form     the legal ending in ONE spelling: L L C, LLC and L C are
                       all LLC. Empty when the name does not end in one
        name_body      the name without that ending, without a leading or
                       trailing THE, without AND, with a few abbreviations
                       spelled out, and with the spaces taken out, so that
                       TRADER JOE S EAST and TRADER JOES EAST are one name
        name_squashed  the whole name without THE, AND and spaces, for a name
                       the source cut short (nothing is spelled out in it,
                       because a cut name can end in the middle of a word)

      Two names are the same legal name when name_body and legal_form are both
      the same. The match key of ruling R1 drops the ending, which is safe
      beside a matching ZIP code and not safe without one: ACME LLC and ACME
      INC are two companies.
    -#}
    select
        * exclude (key_without_the, key_trunk),
        case ltrim(substr(key_without_the, length(key_trunk) + 1))
            {% for form, spellings in legal_form_spellings().items() -%}
            {% for spelling in spellings %}when '{{ spelling }}' then '{{ form }}' {% endfor %}
            {% endfor -%}
            else ''
        end                                          as legal_form,
        -- What the trunk leaves off the end of the name is its legal ending.
        replace({{ spell_out("' ' || key_trunk || ' '") }}, ' ', '') as name_body,
        replace(replace(' ' || key_without_the || ' ', ' AND ', ' '), ' ', '') as name_squashed
    from (
        select
            *,
            {{ match_key('key_without_the') }}       as key_trunk
            -- The name minus ONE legal ending: the macro of ruling R1.
        from (
            select
                *,
                regexp_replace(name_key, '^THE | THE$', '') as key_without_the
                -- THE at the start, or at the end as in BOEING COMPANY THE.
            from {{ relation }}
        )
    )
{% endmacro %}


{% macro legal_form_spellings() %}
    {#- Every ending of legal_suffixes(), filed under one form. LTD is a
        limited partnership's ending in Florida, so it stands with LP. -#}
    {{ return({
        'LLC':  ['LLC', 'L L C', 'LC', 'L C'],
        'PLLC': ['PLLC', 'P L L C', 'PL', 'P L'],
        'INC':  ['INC', 'INCORPORATED'],
        'CORP': ['CORP', 'CORPORATION'],
        'CO':   ['CO', 'COMPANY'],
        'PA':   ['PA', 'P A'],
        'PC':   ['PC', 'P C'],
        'LP':   ['LP', 'L P', 'LTD', 'LIMITED', 'LLLP', 'L L L P'],
        'LLP':  ['LLP', 'L L P'],
        'PLC':  ['PLC'],
    }) }}
{% endmacro %}


{% macro spell_out(expression) -%}
    {#- Drops AND and spells out the abbreviations that the tax roll and the
        register write differently. The text must have a space before and after
        every word, so that FL is replaced as a word and never inside FLOWERS. -#}
    {%- set ns = namespace(sql=expression) -%}
    {%- for short, long in [
        ('AND', ''), ('CO', 'COMPANY'), ('FLA', 'FLORIDA'), ('FL', 'FLORIDA'), ('SVCS', 'SERVICES'), ('SVC', 'SERVICE'),
        ('MGMT', 'MANAGEMENT'), ('MGT', 'MANAGEMENT'), ('ASSOC', 'ASSOCIATES'), ('ASSN', 'ASSOCIATION'),
        ('INTL', 'INTERNATIONAL'), ('INT L', 'INTERNATIONAL'), ('CTR', 'CENTER'), ('BROS', 'BROTHERS'), ('SAINT', 'ST'), ('GRP', 'GROUP'), ('MFG', 'MANUFACTURING')] -%}
        {%- set ns.sql = "replace(" ~ ns.sql ~ ", ' " ~ short ~ " ', ' " ~ long ~ " ')" -%}
    {%- endfor -%}
    {{ ns.sql }}
{%- endmacro %}


{% macro name_before_tail(owner_name) -%}
    {#- The simplified name of a tax account's owner WITHOUT what a county typed
        behind it, or NULL when there is nothing to take off. Two kinds of tail:
          after a legal word   TRADER JOES EAST INC 17690, or a contact, a
                               department, a DBA. A tail that begins with OF is
                               part of the name (WASTE MANAGEMENT INC OF FLORIDA)
          a store number       BURGER BARN #6295, on a name with no legal word
        The tail can also be a real part of a longer company name, as in GROVE
        TOOLS INC MIAMI. So a model tries the name as written first. -#}
    {%- set key = name_key(owner_name) -%}
    case
        when regexp_like({{ key }}, '.* ({{ legal_suffixes() }})') then null
        when regexp_like({{ key }}, '.+ ({{ entity_words() }}) OF .*') then null
        when regexp_like({{ key }}, '.+ ({{ entity_words() }}) .+')
            then regexp_replace({{ key }}, '^(.+ ({{ entity_words() }})) .+$', '\\1')
        when regexp_like(upper({{ owner_name }}), '.+((#| STORE| STR| NO[.]) *[A-Z]{0,2}-?[0-9].*| [0-9]{3,6})')
            then {{ name_key("regexp_replace(upper(" ~ owner_name ~ "), '((#| STORE| STR| NO[.]) *[A-Z]{0,2}-?[0-9].*| [0-9]{3,6})$', '')") }}
    end
{%- endmacro %}


{% macro clear_legal_words() -%}
    {#- The legal words that cannot be read as anything else. CO, PA, PC, PL and LC
        are left out, because in DOE JANE PA they can be initials. A form of several
        words comes before its first word, because the first that fits is taken. -#}
    LIMITED LIABILITY COMPANY|LIMITED PARTNERSHIP|P L L C|L L C|L L L P|L L P|INCORPORATED|CORPORATION|COMPANY|LIMITED|LLLP|PLLC|LLC|LLP|INC|CORP|LTD|LP|PLC
{%- endmacro %}


{% macro points_to_someone(column) -%}
    {#- TRUE when a word in the line says that another name stands beside it, as in
        DOE JANE DBA ACME LLC or ACME LLC C/O JANE DOE. Such a line is never shown,
        because either name can be a person's. -#}
    regexp_like(' ' || {{ name_key(column) }} || ' ',
        '.* (DOING BUSINESS AS|DOING BUS AS|TRADING AS|OPERATING AS|KNOWN AS|FORMERLY|DBA|D B A|AKA|A K A|FKA|F K A|NKA|N K A|T A|C O|ATTN|ATTENTION|TRUSTEE|TRUSTEES|TTEE|TTE|TR|CUST|ESTATE|EST|ET AL|ETAL|ET UX|ET VIR|FBO|F B O|JTRS|H W) .*')
{%- endmacro %}


{% macro folded(column) -%}
    {#- A name in capitals, as the macros below read it, with its length unchanged. The
        accents are folded, because JOSÉ is JOSE. A few signs can join a name or end a
        party, and here the ones that end a party become a |:
          A/C, T/A              the slash joins two letters
          #12, # AB-12          a store's number, and it ends its party. Any other # does too
          NO 12, STORE 12-A     a store's number as well. In #12-JANE only the 12 belongs to it
          ST. JOHN, J. DOE      the stop belongs to a short word. Behind any other it ends a party
          STOP 'N GO            the apostrophe is a part of the word
          CORT�S                a sign that the file has lost. It can be É as well as an
                                apostrophe, so it ends a party and never makes a possessive S -#}
    {%- set k = "translate(upper(" ~ column ~ "), 'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÑÇ’`�~', 'AAAAAEEEEIIIIOOOOOUUUUNC''''||')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '(^|[^A-Z])([A-Z])/([A-Z])([^A-Z]|$)', '\\\\1\\\\2.\\\\3\\\\4')" -%}
    {%- set k = "translate(regexp_replace(" ~ k ~ ", '#( *[A-Z]{0,3}-?[0-9])', '~\\\\1'), '#~', '|#')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '([A-Z0-9''.] *(#| STORE| STR| NO[.]?| NUMBER| UNIT) *#? *[A-Z]{0,3}-?[0-9]+[A-Z]{0,2}(-[A-Z]{0,2}[0-9]+[A-Z]{0,2}|-[A-Z]{1,2})?)[^A-Z0-9]', '\\\\1|')" -%}
    {%- set k = "replace(" ~ k ~ ", ' .', ' |')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' ''((N|R|EM|YA)([^A-Z]|$))', ' .\\\\1')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '(^|[^A-Z])(ST|MT|FT|DR|MR|MRS|MS|NO|CO|BROS|AVE|BLVD|HWY)[.]', '\\\\1\\\\2 ')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '[.]((COM|NET|ORG)([^A-Z]|$))', ' \\\\1')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '([A-Z]{2})''([A-Z]{3})', '\\\\1|\\\\2')" -%}
    regexp_replace(regexp_replace({{ k }}, '([A-Z]{2})[.]', '\\1|'), '([0-9])[.]([^0-9]|$)', '\\1|\\2')
{%- endmacro %}


{% macro folded_words(column) -%}
    {#- The words of a name as an array, without numbers. -#}
    split({{ name_key("regexp_replace(" ~ folded(column) ~ ", '[0-9]+', ' ')") }}, ' ')
{%- endmacro %}


{% macro parties_in_front(column) -%}
    {#- What stands in front of the LAST party that a line names before its first legal
        word, with & behind each party, and '' when it names one party only:
          JANE DOE (ACME FOODS LLC)      JANE DOE &
          DOE, JANE & ACME FOODS LLC     DOE,& JANE &
          JANE DOE & SONS INC            ''. An ending such as & SONS is no second party
          ACME FOODS LLC, JANE DOE       ''. What stands behind is business_part's concern
          JANE DOE & LP GAS INC          JANE DOE &. A legal word can begin a party too
          ACME FOODS, LLC                ''. The sign before a legal ending ends no party
        Any sign ends a party but the few that stand inside names, so a sign that nobody
        thought of ends one too. The comma is kept, because DOE, JANE is a full name.
        A hyphen without spaces joins two words of one name: WAL-MART. -#}
    {%- set ending = "ASSOC|ASSOCIATES|SON|SONS|CO|PARTNERS|BROS|BROTHERS" -%}
    {%- set legal = clear_legal_words() | trim | replace(' ', '[ .]+') -%}
    {%- set line = "regexp_replace(" ~ folded(column) ~ ", ' AND | OR | WITH | CARE OF | -|- |[.-]{2,}| ''|[^A-Z0-9 .,''#-]', ' & ')" -%}
    {%- set line = "replace(" ~ line ~ ", ',', ',& ')" -%}
    {%- set line = "regexp_replace(" ~ line ~ " || ' ', '&[&, ]*((" ~ legal ~ ")([^A-Z0-9&]+(" ~ legal ~ "|P[. ]?[ACL]|((STORE|STR|NO|UNIT)[ .#]*)?[A-Z]{0,2} ?[0-9]+[A-Z]?))*[^A-Z0-9&]*)(&|$)', ' \\\\1\\\\7')" -%}
    {%- set line = "split_part(regexp_replace(" ~ line ~ " || ' ', '[^A-Z0-9](" ~ legal ~ ")[^A-Z0-9]', '~'), '~', 1)" -%}
    {%- set line = "regexp_replace(" ~ line ~ ", '(& *(" ~ ending ~ ")([ .#]+(" ~ ending ~ "|[0-9]+))*[&,. ]*)*$', '')" -%}
    regexp_replace({{ line }}, '(^|&)[^&]*$', '\\1')
{%- endmacro %}


{% macro first_party(column) -%}
    {#- What a line WITHOUT a legal word says before its first comma, slash, bracket, dash or
        the like: UPS STORE 12 of UPS STORE 12, JANE DOE. An & or a + does not end it,
        because on a sign they join what one store sells: WINE & SPIRITS. One word before
        a comma can be a surname, and so DOE, JANE gives '', and so does BAR & DOE, JANE.
        folded() keeps the length, so the letters can be counted in it and taken from the
        line itself. -#}
    iff(regexp_like(upper({{ column }}), '([^,]*( AND | OR | WITH | CARE OF |[&+$!]))? *[^ ,]* *,.*'), '', trim(left({{ column }}, length(split_part({{ sign_parties(column) }}, '|', 1)))))
{%- endmacro %}


{% macro sign_parties(column) -%}
    regexp_replace({{ folded(column) }}, ' -|- |[.-]{2,}| ''|[^A-Z0-9 .''#&+$!-]', '|')
{%- endmacro %}


{% macro all_parties(column) -%}
    {#- Every party of that line with & behind it: UPS STORE 12 & JANE DOE &. -#}
    regexp_replace({{ sign_parties(column) }}, ' AND | OR | WITH | CARE OF |[|&+$!]', ' & ') || ' &'
{%- endmacro %}


{% macro names_someone(parties, given_names, store_words) -%}
    {#- TRUE when a text with & behind each of its parties can hold a person's name. A party
        has to PROVE that it is a business, with a store word or a possessive S, because no
        list holds every given name. The words of all the parties that prove nothing may
        together be one word (TEXACO) or initials (A & B), because neither is a full name.
        A word before a comma is one, as in DOE, JANE. Numbers prove nothing. -#}
    {%- set ns = namespace(unproven="''") -%}
    {%- for n in range(1, 6) -%}
        {%- set party = "split_part(" ~ parties ~ ", '&', " ~ n ~ ")" -%}
        {%- set ns.unproven = ns.unproven ~ " || iff(arrays_overlap(split(" ~ name_key(party) ~ ", ' '), " ~ store_words ~ ") or regexp_like(" ~ party ~ ", '.*''S([^A-Z].*)?'), '', ' ' || " ~ party ~ ")" -%}
    {%- endfor -%}
    ((array_size({{ folded_words(parties) }}) >= 2 and {{ may_be_a_person(parties, given_names) }})
     or regexp_like({{ parties }}, '([^&]*&){6}.*')
     or not regexp_like(regexp_replace({{ ns.unproven }}, '(^|[^A-Z0-9])[0-9][A-Z0-9]*', ' '), '[ .#-]*[A-Z0-9''-]*[ .#-]*|[^A-Z]*([A-Z][^A-Z]+)*[A-Z]?'))
{%- endmacro %}


{% macro business_part(column, front, is_registered, given_names, store_words) -%}
    {#- The part of a name that a clear legal word vouches for, or NULL when there is none
        (ruling R33). front is parties_in_front(column). is_registered is TRUE when the
        whole line is a name on the state's register, and then it needs no other proof:
          ACME FOODS LLC                 the whole line
          ACME FOODS LLC #12             the whole line, a store number behind it
          ACME FOODS LLC, JANE DOE       ACME FOODS LLC. What stands behind can be a person
          ACME FOODS INC OF JANE DOE     ACME FOODS INC
          JANE DOE & ACME FOODS LLC      NULL. What stands in front can be a person too
          JOE'S BAR & ACME FOODS LLC     the whole line -#}
    {%- set legal = clear_legal_words() | trim -%}
    {#- The line up to its first legal word, a ~, and the rest. Its letters are counted in
        it and taken from the line itself, so that the & and the dots stay. -#}
    {%- set cut = "regexp_replace(" ~ folded(column) ~ " || ' ', '([^A-Z0-9](" ~ legal | replace(' ', '[ .]+') ~ "))[^A-Z0-9]', '\\\\1~')" -%}
    case
        when {{ points_to_someone(column) }} or not contains({{ cut }}, '~') then null
        when {{ is_registered }} then {{ column }}
        when {{ names_someone(front, given_names, store_words) }} then null
        when regexp_like({{ name_key("regexp_replace(" ~ cut ~ ", '^[^~]*~', '')") }} || ' ', '(((STORE|STR|NO|UNIT) )?[A-Z]{0,2} ?[0-9]+[A-Z]? |({{ legal }}) | )*') then {{ column }}
        else trim(left({{ column }}, length(split_part({{ cut }}, '~', 1))))
    end
{%- endmacro %}


{% macro may_be_a_person(column, given_names) -%}
    {#- TRUE when a name holds a common given name and no possessive S: MARIA
        GARCIA, GARCÍA MARÍA J #2, and not MICHAEL'S. Some companies register such a
        name as a trade name, and then this is wrong. That hides a store's name and
        shows no person's. -#}
    (arrays_overlap({{ folded_words(column) }}, {{ given_names }})
     and not regexp_like(upper({{ column }}), '.*''S([^A-Z].*)?'))
{%- endmacro %}


{% macro may_be_a_surname_with_initials(column) -%}
    {#- TRUE for one word beside one or two initials: J QUILLBY, O'SHEA J. R. #2.
        T MOBILE has that form too, so a trade name or three permits outweigh this.
        H&R BLOCK and T-MOBILE do not have it. -#}
    {%- set surname = "([A-Z]+[''-])?[A-Z]{2,}" -%}
    regexp_like(upper({{ column }}), ' *(([A-Z][. ] *){1,2}{{ surname }}|{{ surname }},?( +[A-Z][.]?){1,2})( *(#|STORE|NO[.]) *)?[ #0-9]*')
{%- endmacro %}


{% macro is_a_store_name(owner_name, written_key, may_be_cut, given_names) -%}
    {#- TRUE when the owner's name on a tax account can be the name on a store: it has
        no legal word of its own, because ACME FOODS LLC is another company than ACME
        INC, and it is no person's. Some counties cut a name at 30 letters, and the
        legal word with it. written_key is the name_key() of the owner's name, and
        given_names is the seed as one array. -#}
    (not regexp_like({{ written_key }}, '.+ ({{ clear_legal_words() }})( .*)?')
     and not regexp_like({{ written_key }}, '.+ (PA|P A|PC|P C|PL|P L|LC|L C|L P)')
     and not ({{ may_be_cut }} and regexp_like({{ written_key }},
         '.+ (L|LL|L L|LI|LIM|LIMI|LIMIT|LIMITE|LT|P|PL|PLL|P L|P L L|I|IN|INCO.*|C|CO|COM|COMP|COMPA|COMPAN|COR|CORPO.*)'))
     and not {{ may_be_a_person(owner_name, given_names) }}
     and not {{ may_be_a_surname_with_initials(owner_name) }})
{%- endmacro %}


{% macro house_number(column) -%}
    {#- The number an address line begins with, NULL when it begins with none.
        PO BOX 7 and SUITE 5 are no house numbers, and neither is the 1 of
        1ST AVENUE. The nullif keeps "no number" from ever being equal to
        "no number". -#}
    case
        when not regexp_like(upper(trim({{ column }})), '[0-9]+(ST|ND|RD|TH)( .*)?')
            then nullif(regexp_substr(trim({{ column }}), '^[0-9]+'), '')
    end
{%- endmacro %}


{% macro is_florida(column) -%}
    {#- Whether a state field says Florida, NULL when it is empty. The roll has
        it as FL in most counties and as FLORIDA in the others. -#}
    nullif(upper(trim({{ column }})), '') in ('FL', 'FLORIDA')
{%- endmacro %}


{% macro sign_words(column) -%}
    {#- The words of the name on a store's sign, or on a record, for comparing: no
        store number and nothing behind one ("CIRCLE K # 8507", "PUBLIX STORE
        1245"), no legal ending and no AND. A name that is only a store number
        ("#24726", "STORE 24726") is kept whole, because STORE alone would be
        found inside PLAZA STORES. -#}
    {%- set without_number = "regexp_replace(upper(" ~ column ~ "), '((#| STORE| STR| NO[.]| UNIT) *#? *[A-Z]{0,3}-?[0-9].*| [0-9]{2,6})$', '')" -%}
    {{ match_key("trim(replace(' ' || " ~ name_key(
        "iff(regexp_like(" ~ name_key(without_number) ~ ", '(STORE|STR|NO|UNIT|LOCATION)?'), upper(" ~ column ~ "), " ~ without_number ~ ")"
    ) ~ " || ' ', ' AND ', ' '))") }}
{%- endmacro %}


{% macro plain_words(column) -%}
    {#- The words of a name in one string, for asking whether two names are the same one.
        Only an AND, a THE, the signs and a number at the very end may differ, so LARRY'S
        SUBS #12 is THE LARRYS SUBS. A legal word stays, because JANE DOE PA is a business
        and JANE DOE can be its owner. So does a word behind a number: JANE DOE #1 REALTY.
        A name of one word keeps a space at its end, so that it is never the same as two
        words: a shop called JANEDOE proves nothing about JANE DOE. -#}
    {%- set words = "trim(regexp_replace(rtrim(replace(replace(' ' || " ~ name_key(column) ~ " || ' ', ' AND ', ' '), ' THE ', ' ')), '([A-Z0-9]) ((STORE|STR|NO|UNIT) )?[0-9]+$', '\\\\1'))" -%}
    replace({{ words }}, ' ', '') || iff(regexp_like({{ words }}, '[A-Z0-9]+'), ' ', '')
{%- endmacro %}


{% macro sign_key(column) -%}
    {#- The sign_words() without the spaces, so that BARNES & NOBLE #2796 and
        BARNES AND NOBLE are one, and so are WINN DIXIE and WINNDIXIE. -#}
    replace({{ sign_words(column) }}, ' ', '')
{%- endmacro %}


{% macro bare_name(name_key_column) -%}
    {#- A name without THE, AND, the legal endings and the spaces, for seeing that a
        name MAY be a company's: THE GULL, GULL LLC and GULL COMPANY THE are one. It
        says too much to tie a record to a company. Give it a name_key(). -#}
    replace(regexp_replace(' ' || trim(replace(replace(' ' || {{ name_key_column }} || ' ', ' THE ', ' '), ' AND ', ' ')), '( ({{ legal_suffixes() }}))+$', ''), ' ', '')
{%- endmacro %}


{% macro same_sign(one_key, other_key) -%}
    {#- TRUE when one sign key holds the other and the shorter has 5 letters or
        more (PUBLIX is in PUBLIXSUPERMARKETS), or has 4 and starts the longer
        one (WAWA). Fewer would find themselves inside unrelated names. -#}
    ((length({{ one_key }}) >= 5 and contains({{ other_key }}, {{ one_key }}))
     or (length({{ other_key }}) >= 5 and contains({{ one_key }}, {{ other_key }}))
     or (length({{ one_key }}) = 4 and startswith({{ other_key }}, {{ one_key }}))
     or (length({{ other_key }}) = 4 and startswith({{ one_key }}, {{ other_key }})))
{%- endmacro %}


{% macro town_key(column) -%}
    {#- A town's name for comparing: ST. JOHNS and SAINT JOHNS are one, and so
        are FT and FORT. NULL for a site outside every town, which the counties
        write as UNINCORPORATED, COUNTY or CLAY COUNTY. -#}
    {%- set k = "' ' || " ~ name_key(column) -%}
    case when not regexp_like({{ k }}, ' UNINCORPORATED.*|.* COUNTY *')
        then nullif(replace(replace(replace({{ k }} || ' ', ' SAINT ', ' ST '), ' FORT ', ' FT '), ' ', ''), '') end
{%- endmacro %}


{% macro street_words(column) -%}
    {#- An address line as plain words, without its unit, and with a space before
        and after: the first steps of the three macros below.
          1. 6001-24 ARGYLE is house 6001, unit 24
          2. a highway's many names become one word: STATE ROAD 13 is SR13, and
             COUNTY ROAD 13A is CR13A
          3. everything from a unit word on is dropped. LOT, SPACE and BAY need a
             number or one letter behind them, because N BAY ST is a street -#}
    {%- set k = "' ' || " ~ name_key("regexp_replace(upper(" ~ column ~ "), '^ *([0-9]+)-[0-9A-Z]{1,4} ', '\\\\1 ')") ~ " || ' '" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' (STATE ROAD|STATE RD|STATE HWY|STATE HIGHWAY|ST RD|S R|SR|FL|HIGHWAY|HWY) A1A ', ' A1A ')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' (STATE ROAD|STATE RD|STATE HWY|STATE HIGHWAY|ST RD|S R|SR|FL) ([0-9]+[A-Z]?) ', ' SR\\\\2 ')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' (COUNTY ROAD|COUNTY RD|COUNTY HWY|C R|CR) ([0-9]+[A-Z]?) ', ' CR\\\\2 ')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' (US HIGHWAY|US HWY|U S HIGHWAY|U S HWY|HIGHWAY US|HWY US|U S|US) ([0-9]+) ', ' US\\\\2 ')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' (HIGHWAY|HWY) ([0-9]+[A-Z]?) ', ' HWY\\\\2 ')" -%}
    {{ "regexp_replace(" ~ k ~ ", '^( [0-9]+ .+) ((STE|SUITE|BLDG|FLOOR|RM|ROOM|UNIT|APT)|(LOT|SP|SPACE|BAY) ([0-9]+[A-Z]*|[A-Z])) .*$', '\\\\1 ')" }}
{%- endmacro %}


{% macro street_types() -%}
    {#- Each street type with the ways the sources write it. -#}
    {{ return({
        'ST': ['ST', 'STREET'], 'AVE': ['AVE', 'AVENUE', 'AV'], 'RD': ['RD', 'ROAD'], 'BLVD': ['BLVD', 'BV', 'BL', 'BOULEVARD'],
        'DR': ['DR', 'DRIVE'], 'LN': ['LN', 'LANE'], 'CT': ['CT', 'COURT'], 'WAY': ['WAY', 'WY'], 'CIR': ['CIR', 'CIRCLE'],
        'HWY': ['HWY', 'HIGHWAY'], 'PKWY': ['PKWY', 'PARKWAY'], 'PL': ['PL', 'PLACE'], 'TER': ['TER', 'TERRACE'],
        'TRL': ['TRL', 'TRAIL'], 'PLZ': ['PLZ', 'PLAZA'], 'SQ': ['SQ', 'SQUARE'], 'EXPY': ['EXPY', 'EXPRESSWAY'],
    }) }}
{%- endmacro %}


{% macro street_directions() -%}
    {{ return({
        'N': ['N', 'NORTH'], 'S': ['S', 'SOUTH'], 'E': ['E', 'EAST'], 'W': ['W', 'WEST'],
        'NE': ['NE', 'NORTHEAST'], 'NW': ['NW', 'NORTHWEST'], 'SE': ['SE', 'SOUTHEAST'], 'SW': ['SW', 'SOUTHWEST'],
    }) }}
{%- endmacro %}


{% macro last_word_of(words, forms) -%}
    {#- The last of the listed words in a line of street_words(), in its short
        form, or NULL when the line has none. -#}
    {%- set all = forms.values() | sum(start=[]) | join('|') -%}
    case regexp_substr({{ words }}, '.* ({{ all }}) ', 1, 1, 'e', 1)
        {% for form, spellings in forms.items() %}when '{{ spellings[0] }}' then '{{ form }}' {% for s in spellings[1:] %}when '{{ s }}' then '{{ form }}' {% endfor %}{% endfor %}
    end
{%- endmacro %}


{% macro street_type(column) -%}
    {#- ST, AVE, RD ..., or NULL. The ST of 10 ST JOHNS is a saint. -#}
    {{ last_word_of("regexp_replace(" ~ street_words(column) ~ ", '^( [0-9]+( [NSEW]| [NS][EW])?) (ST|SAINT) ', '\\\\1 ')", street_types()) }}
{%- endmacro %}


{% macro street_direction(column) -%}
    {#- N, SW ..., or NULL: the direction that street_key() takes off, and never
        one that is the street's own name. 1000 E SOUTH ST is E, 10 NORTH ST W is
        W, and 10 NORTH ST has none. -#}
    {%- set types = street_types().values() | sum(start=[]) | join('|') -%}
    {%- set directions = street_directions().values() | sum(start=[]) | join('|') -%}
    {%- set core = street_core(column) -%}
    case
        when regexp_like({{ core }}, '[0-9]+ .+ ({{ directions }})')
            then {{ last_word_of("' ' || " ~ core ~ " || ' '", street_directions()) }}
        when regexp_like(regexp_replace({{ core }}, ' ({{ types }})$', ''), '[0-9]+ ({{ directions }}) .+')
            then {{ last_word_of("' ' || split_part(" ~ core ~ ", ' ', 2) || ' '", street_directions()) }}
    end
{%- endmacro %}


{% macro street_core(column) -%}
    {#- A street line of street_words() with one spelling for each word and
        without a unit that has no unit word. Two steps:
          1. SAINT is ST, PLACE is PL, AVENUE is AVE, and an ordinal loses its
             letters: 56TH is 56
          2. a last word that is a number or one letter is a unit, when another
             word stands before it that is no type and no direction. The B of 10
             AVENUE B is the street's name. A direction behind the unit stays -#}
    {%- set types = street_types().values() | sum(start=[]) | join('|') -%}
    {%- set directions = street_directions().values() | sum(start=[]) | join('|') -%}
    {%- set k = "trim(replace(replace(replace(" ~ street_words(column) ~ ", ' SAINT ', ' ST '), ' PLACE ', ' PL '), ' AVENUE ', ' AVE '))" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", ' ([0-9]+)(ST|ND|RD|TH)\\\\b', ' \\\\1')" -%}
    {%- set bare = "regexp_replace(" ~ k ~ ", ' (" ~ types ~ "|" ~ directions ~ ")\\\\b', '')" -%}
    {{ "iff(regexp_like(" ~ bare ~ ", '[0-9]+ .+ ([0-9]+[A-Z]?|[A-Z][0-9]*)'), regexp_replace(" ~ k ~ ", ' ([0-9]+[A-Z]?|[A-Z][0-9]*)(( (" ~ directions ~ "))?)$', '\\\\2'), " ~ k ~ ")" }}
{%- endmacro %}


{% macro street_key(column) -%}
    {#- A street line as "number|name", so that two records of one building are
        equal although each source writes the street its own way:
          11112 SAN JOSE BLVD 8            11112|SANJOSE
          11112 San Jose Boulevard, Ste 8  11112|SANJOSE
        NULL when the line does not begin with a house number. The 1 of 1ST
        AVENUE is none, because letters follow the digits.
        Of the line that street_core() leaves, the last street type goes, and a
        direction before the name or after it, because one source leaves them
        out and another moves them. One inside the name stays: PARK PLACE BLVD
        is not PARK BLVD, and NORTH ST keeps its name.
        So 7TH ST and 7TH AVE have one key, and NW and SW do too. Whoever joins
        on it also asks same_street() below. -#}
    {%- set types = street_types().values() | sum(start=[]) | join('|') -%}
    {%- set directions = street_directions().values() | sum(start=[]) | join('|') -%}
    {%- set k = street_core(column) -%}
    {%- set k = "regexp_replace(regexp_replace(" ~ k ~ ", '^([0-9]+ .+) (" ~ directions ~ ")$', '\\\\1'), '^([0-9]+ .+) (" ~ types ~ ")$', '\\\\1')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '^([0-9]+) (" ~ directions ~ ") (.+)$', '\\\\1 \\\\3')" -%}
    case when regexp_like({{ k }}, '[0-9]+ .+')
        then split_part({{ k }}, ' ', 1) || '|' || replace(substr({{ k }}, position(' ' in {{ k }}) + 1), ' ', '') end
{%- endmacro %}


{% macro exact_street(column) -%}
    {#- A street line with its direction and its type: 10|PALM|W|ST. For taking a
        fact from one record to another, where same_street() is too generous. -#}
    {{ street_key(column) }} || '|' || coalesce({{ street_direction(column) }}, '') || '|' || coalesce({{ street_type(column) }}, '')
{%- endmacro %}


{% macro mail_place(column) -%}
    {#- Where a mailing line WITHOUT a street sends the mail (ruling R44):
          P.O. BOX 460189, POST OFFICE BOX 460189, POB 460189   BOX|460189
          PO BOX 460189 DEPT 5   BOX|460189DEPT5, because a big office sorts by it
          C/O WILDE & FRANKO     NAME|WILDE FRANKO, who receives it
        NULL for every other line, as PO DRAWER 12 and ATTN: PROPERTY TAX DEPT, and for
        C/O with a department behind it: every company has one. -#}
    {%- set key = name_key(column) -%}
    {%- set box = "(([A-Z ]* )?(P ?O ?(BOX|BX|B)|POST OFFICE BOX)|BOX)( NO| NUMBER)? ?([0-9].*)" -%}
    {%- set receiver = "trim(regexp_substr(regexp_replace(" ~ key ~ ", '^C O ', ''), '^[A-Z][A-Z ]{7,}'))" -%}
    case
        when regexp_like({{ key }}, '{{ box }}')
            then 'BOX|' || replace(regexp_replace({{ key }}, '^{{ box }}$', '\\6'), ' ', '')
        when startswith({{ key }}, 'C O ') and not regexp_like({{ key }}, '(.* )?(DEPT|DEPARTMENT|DIVISION|OFFICE|ACCOUNTS?|ACCOUNTING|ACCTS?|PAYABLE|PROPERTY|PROP|TAX|TAXES|TAXATION|AD VALOREM|REAL ESTATE|LEASE|LEASES|LEASING|ADMINISTRATION|HEADQUARTERS)( .*)?')
            then 'NAME|' || nullif({{ receiver }}, '')
    end
{%- endmacro %}


{% macro is_in_a_home(column) -%}
    {#- TRUE when the line has the word APT or APARTMENT, or a trailer's number:
        APT 5, #APT 5B, APT REAR, TRLR LOT 5, MOBILE HOME 5. The 10 TRAILER ST is
        a street, and so is 10 APTOS ST. -#}
    coalesce(regexp_like(upper({{ column }}), '.*[^A-Z]((APT|APARTMENT)([A-Z]{0,3}[0-9].*|[A-Z]?([^A-Z].*)?)|(TRLR|TRAILER|MOBILE HOME)[^A-Z0-9]*((NO|NUMBER|LOT|UNIT|SPACE)[^A-Z0-9]+)?([A-Z]{0,3}-?[0-9][A-Z0-9-]*|[A-Z])([^A-Z0-9].*)?)'), false)
{%- endmacro %}


{% macro same_street(one, other) -%}
    {#- For two lines with one street_key(). FALSE when both lines give a direction, or both a type, and they differ:
        1000 NW 7TH AVE and 1000 SW 7TH ST. A part that one line leaves out says
        nothing. one and other are table aliases with the columns
        street_direction and street_type. -#}
    (coalesce({{ one }}.street_direction = {{ other }}.street_direction, true)
     and coalesce({{ one }}.street_type = {{ other }}.street_type, true))
{%- endmacro %}


{% macro same_town(one, other) -%}
    {#- Whether two records stand in one town: their ZIP codes agree, or their
        towns do, or neither can be compared. Next to an equal street line, one
        of the two is enough, because the sources often file one building under
        two neighbouring ZIP codes. The aliases need the columns zip5 and
        town_key. -#}
    case
        when {{ one }}.zip5 = {{ other }}.zip5 or {{ one }}.town_key = {{ other }}.town_key   then true
        when {{ one }}.zip5 <> {{ other }}.zip5 or {{ one }}.town_key <> {{ other }}.town_key then false
        else true
    end
{%- endmacro %}


{% macro street_line(column) -%}
    {#- An address line in capitals, without the contact that some counties type into it: what
        stands in brackets, and everything from ATTN, C/O or % on. NULL when nothing
        is left. -#}
    nullif(trim(regexp_replace(regexp_replace(upper({{ column }}), '[(][^)]*[)]?', ' '), '(%.*|(^|[^A-Z])((ATT:|C/O).*|(ATTN|ATTENTION|CARE OF)([^A-Z].*)?))$', ''), ' ,'), '')
{%- endmacro %}


{% macro street_without_unit(column) -%}
    {#- A street line in capitals without its unit:
          11112 San Jose Blvd Ste 8   11112 SAN JOSE BLVD
          6001-24 ARGYLE FOREST BLVD  6001 ARGYLE FOREST BLVD
          11112 SAN JOSE BLVD 8       11112 SAN JOSE BLVD
        A bare number at the end is a unit only behind a street type, so 300 US
        HIGHWAY 1 and 9 STATE RD 13 stay whole. BAY, LOT and SPACE need a number
        behind them, because BAY ST is a street. -#}
    {%- set kinds = street_types().values() | sum(start=[]) | reject('in', ['HWY', 'HIGHWAY']) | join('|') -%}
    {%- set k = "regexp_replace(upper(" ~ column ~ "), '^ *([0-9]+)-[0-9A-Z]{1,4} ', '\\\\1 ')" -%}
    {%- set k = "regexp_replace(" ~ k ~ ", '[ ,]+((STE|SUITE|UNIT|BLDG|BUILDING|APT|RM|ROOM)([ .#:]+[A-Z0-9]|[0-9])|(BAY|LOT|SPACE|SP|STORE)[ .#:]*[0-9]|#).*$', '')" -%}
    trim(iff(regexp_like({{ k }}, '.* (STATE|COUNTY|CO|ST) (RD|ROAD) .*'), {{ k }},
        regexp_replace({{ k }}, '( ({{ kinds }})( (N|S|E|W|NE|NW|SE|SW))?),? [A-Z]?[0-9]+[A-Z]?$', '\\1')), ' ,')
{%- endmacro %}


{% macro unit_of_street(column) -%}
    {#- What street_without_unit() takes off, without the word before it: 8, 24
        and 8 in its three examples. NULL when there is no unit, and when it does
        not look like one: at most eight letters and digits with a digit among
        them, or one or two letters. A line can go on with a contact's name. -#}
    {%- set unit = "case
        when regexp_like(upper(" ~ column ~ "), ' *[0-9]+-[0-9A-Z]{1,4} .*')
            then regexp_replace(upper(" ~ column ~ "), '^ *[0-9]+-([0-9A-Z]{1,4}) .*$', '\\\\1')
        else trim(regexp_replace(substr(upper(" ~ column ~ "), length(" ~ street_without_unit(column) ~ ") + 1),
            '^[ ,]*(STE|SUITE|UNIT|BLDG|BUILDING|APT|RM|ROOM|BAY|LOT|SPACE|SP|STORE)?[ .#:]*', ''), ' ,.#')
    end" -%}
    iff(regexp_like({{ unit }}, '[A-Z0-9-]{1,8}') and (regexp_like({{ unit }}, '.*[0-9].*') or length({{ unit }}) <= 2), {{ unit }}, null)
{%- endmacro %}


{% macro words_of_name(name_key) -%}
    {#- The words of a simplified name, each with a space before and after it, for asking
        whether one name begins with another. THE at the start and every AND are left out,
        and a possessive S joins its word: JOE S PANTRY and JOES PANTRY are one name. -#}
    regexp_replace(replace(replace(' ' || {{ name_key }} || ' ', ' S ', 'S '), ' AND ', ' '), '^ THE ', ' ')
{%- endmacro %}


{% macro spelled_words(name_key) -%}
    {#- words_of_name() with the abbreviations of spell_out() written out and one space
        between two words. -#}
    trim(regexp_replace({{ spell_out(words_of_name(name_key)) }}, ' +', ' '))
{%- endmacro %}


{% macro formed_on() -%}
    {#-
      Ruling R46: the day a Florida company came into being. It is NULL for a company formed
      elsewhere, because the state only knows the day such a company registered here, and it
      can be much older than that. Reads the columns file_date and filing_type.
    -#}
    iff(coalesce(filing_type, '') in ('FORP', 'FORL', 'FORNP', 'FORLP'), null, file_date)
{%- endmacro %}


{% macro existed_by(formed_on, record_date) -%}
    {#-
      Ruling R46: could this company have been the one a record means? Not when it was
      formed after the day the record stands for. An unknown day rules nobody out.
    -#}
    coalesce({{ formed_on }} <= {{ record_date }}, true)
{%- endmacro %}


{% macro link_by_legal_name(records_relation) %}
    {#-
      Ruling R31, as the middle of a query: which company does a record that
      names a business at an address belong to? A link model prepares one CTE of
      records, calls this macro after it, and reads the CTE by_legal_name.

      records_relation has exactly one row per record, with
          record_id                  the source record's identifier
          record_date                the day the name stands for (ruling R2)
          written_key                the name as written, simplified by name_key()
          shorter_key                the same by name_before_tail(), or NULL
          name_may_be_cut            TRUE when the source may have cut the name off
          site_number, site_zip5, site_city    the site's address, NULL where unknown
          mail_number, mail_zip5, mail_city    the mailing address, the same
          is_mailed_outside_florida  NULL where unknown

      The ways a name can fit, best first:
          1 name                  the same name AND the same legal ending
          2 cut_name              the source cut the name off, and the company's
                                  name begins with the 20 or more letters left
          3 name_without_ending   the record has no legal ending, the company is
                                  active and has the same name before its ending,
                                  and ONE of the record's two addresses has its
                                  house number AND its ZIP code or city
          4 name_before_tail      like 1, and
          5 name_before_number    like 3, for the shorter name

      Except for 3 and 5, which have it already, a second fact is needed:
          address                 the company's principal ZIP code or city is also
                                  the record's, site or mail. The house number does
                                  not count alone: many towns have a 10 MAIN ST
          only_company_ever       no other company, active or not, had the name.
                                  Ruling R42 takes this one back for a Florida company
                                  whose bill leaves the state while an active company
                                  from elsewhere has a name that begins with the same
                                  words: the link_reason is then bigger_namesake
          both_outside_florida    the company and the mailing address are

      A shorter name has the last two only when what was taken off is a number.
      Words behind a legal word can belong to the name of another company, one
      the register may not have, and then "the only company" is the wrong one.
      A cut name never has the last one: it can be the start of many names.
      Neither counts when the name ends in two spaced letters, as in DOE L C:
      they can be a person's initials. And when a company has the name as
      written without the address, and one or more with a longer name that it
      may be the cut start of have it, all of them stay (AMBIGUOUS).

      Ruling R29 (an unreadable ZIP code never confirms on a name alone) has no
      branch here, because no branch here relies on a ZIP code being absent.

      Ruling R46: a Florida company formed after the record's day is no namesake.
      It counts only when no other company fits, and then ruling R2 keeps the
      record AMBIGUOUS. by_legal_name marks such a row with is_too_young.

      by_legal_name: record_id, document_number, is_confirmed, link_reason,
      is_too_young, newer_namesake_on, bigger_namesake_on. One row for a confirmed
      record, one per candidate company for an ambiguous one, and none when no
      company fits. The two days say from when a confirmed match would not stand
      any more, because a company that was set aside here had come into being: one
      that fits the name too, or a bigger namesake as in ruling R42.
    -#}
    companies as (
        select
            document_number,
            name_key,
            status_code = 'A'                            as is_active,
            file_date,
            {{ formed_on() }}                            as formed_on,
            {{ house_number('principal_address_1') }}    as house_number,
            case when regexp_like(left(trim(principal_zip), 5), '[0-9]{5}') then left(trim(principal_zip), 5) end as zip5,
            nullif(upper(trim(principal_city)), '')      as city,
            not {{ is_florida('principal_state') }}      as is_outside_florida,
            coalesce(filing_type in ('FORP', 'FORL', 'FORNP', 'FORLP'), false) as is_formed_elsewhere
        from {{ ref('entity_lookup') }}
    ),

    record_keys as (
        select *, false as is_shorter, false as is_shorter_by_words, written_key as name_key from {{ records_relation }}
        union all
        select *, true, not regexp_like(substr(written_key, length(shorter_key) + 1), '[0-9 ]+'), shorter_key
        from {{ records_relation }}
        where shorter_key <> ''
    ),

    record_names as ({{ legal_name_parts('record_keys') }}),

    company_names as ({{ legal_name_parts('companies') }}),

    cut_names as (
        select a.record_id, c.document_number, c.formed_on, {{ existed_by('c.formed_on', 'a.record_date') }} as existed
        from record_names as a
        inner join company_names as c
            on  left(c.name_squashed, 20) = left(a.name_squashed, 20)
            and startswith(c.name_squashed, a.name_squashed)
            -- The first line lets Snowflake join on equality. startswith() alone
            -- would compare every record with every company.
        where a.name_may_be_cut and not a.is_shorter and length(a.name_squashed) >= 20
    ),

    written_names_in_register as (
        -- Records whose name AS WRITTEN is some company's name, or the start of
        -- one that the source cut off. For these the shorter name is not tried:
        -- GOLF CO FC is a company of its own, and not its parent GOLF COMPANY.
        -- A company that is too young for the record (ruling R46) leaves only its day.
        select record_id, boolor_agg(existed) as existed, min(iff(existed, null, formed_on)) as newer_on
        from (
            select a.record_id, c.formed_on, {{ existed_by('c.formed_on', 'a.record_date') }} as existed
            from record_names as a
            inner join company_names as c on c.name_body = a.name_body
            where not a.is_shorter
            union all
            select record_id, formed_on, existed from cut_names
        )
        group by record_id
    ),

    tried_names as (
        select a.*
        from record_names as a
        left join written_names_in_register as w on w.record_id = a.record_id
        where not a.is_shorter or not coalesce(w.existed, false)
    ),

    name_fits as (
        select a.record_id, c.document_number, iff(a.is_shorter, 4, 1) as fit, a.is_shorter_by_words
        from tried_names as a
        inner join company_names as c on c.name_body = a.name_body and c.legal_form = a.legal_form
        where a.legal_form <> '' and a.name_body <> ''

        union all

        select record_id, document_number, 2, false from cut_names

        union all

        select a.record_id, c.document_number, iff(a.is_shorter, 5, 3), a.is_shorter_by_words
        from tried_names as a
        inner join company_names as c on c.name_body = a.name_body
        where a.legal_form = '' and length(a.name_body) >= 5
          and c.is_active
          and (
              (c.house_number = a.site_number and (c.zip5 = a.site_zip5 or c.city = a.site_city))
              or (c.house_number = a.mail_number and (c.zip5 = a.mail_zip5 or c.city = a.mail_city))
          )
    ),

    candidates as (
        select
            f.record_id,
            f.fit,
            f.is_shorter_by_words,
            f.document_number,
            regexp_like(coalesce(iff(f.fit in (4, 5), a.shorter_key, a.written_key), ''), '.* [A-Z] [A-Z]')
                and not regexp_like(coalesce(iff(f.fit in (4, 5), a.shorter_key, a.written_key), ''), '.* [A-Z] [A-Z] [A-Z]') as may_end_in_initials,
            a.record_date,
            c.file_date,
            not {{ existed_by('c.formed_on', 'a.record_date') }} as is_too_young,
            c.is_active,
            coalesce(c.zip5 in (a.site_zip5, a.mail_zip5), false)
                or coalesce(c.city in (a.site_city, a.mail_city), false)            as address_agrees,
            -- x IN (y, NULL) is NULL and not false when x is not y.
            coalesce(c.is_active and c.is_outside_florida and a.is_mailed_outside_florida, false) as both_outside_florida,
            min(iff(is_too_young, c.formed_on, null)) over (partition by f.record_id)                   as newer_on,
            min(iff(is_too_young and c.is_active and address_agrees, c.formed_on, null)) over (partition by f.record_id) as newer_at_address_on,
            min(iff(is_too_young, f.fit, null)) over (partition by f.record_id)                         as newer_fit
        from name_fits as f
        inner join {{ records_relation }} as a on a.record_id = f.record_id
        inner join companies as c on c.document_number = f.document_number
        -- Ruling R46. Where everyone is too young they all stay, for ruling R2.
        qualify not is_too_young or booland_agg(is_too_young) over (partition by f.record_id)
    ),

    counted as (
        select
            *,
            count(*) over (partition by record_id, fit)                                  as company_count,
            count_if(is_active) over (partition by record_id, fit)                       as active_count,
            count_if(is_active and address_agrees) over (partition by record_id, fit)    as active_agreeing_count,
            count_if(address_agrees) over (partition by record_id, fit)                  as agreeing_count,
            count_if(both_outside_florida) over (partition by record_id, fit)            as outside_count
        from candidates
    ),

    judged as (
        -- The first branch that fits wins. "ruled_out" is a namesake of a company
        -- that a second fact singled out.
        select
            *,
            case
                when active_agreeing_count = 1                         then iff(is_active and address_agrees, 'address', 'ruled_out')
                when active_agreeing_count > 1                         then 'several_companies'
                when active_count = 1 and company_count = 1 and not is_shorter_by_words and not may_end_in_initials then 'only_company_ever'
                when active_count = 1 and outside_count = 1 and fit <> 2 and not is_shorter_by_words and not may_end_in_initials
                    then iff(is_active, 'both_outside_florida', 'ruled_out')
                when active_count = 0 and agreeing_count = 1 and fit <> 2 then iff(address_agrees, 'address', 'ruled_out')
                -- An inactive company answers only when no active one has the name:
                -- a company can be dissolved after the day the record describes.
                else 'address_differs'
            end                                          as outcome
        from counted
    ),

    undisputed as (
        -- FENNEL FOODS INC can be a whole name, and it can be FENNEL FOODS INCOME
        -- FUND LP cut short. When only longer ones have the address, the record
        -- names them all, however many there are of either.
        select
            * exclude (fit, outcome),
            iff(is_disputed, 1, fit)                     as fit,
            iff(is_disputed, 'several_companies', outcome) as outcome
        from (
            select
                *,
                count_if(fit = 2 and outcome in ('address', 'several_companies')) over (partition by record_id) > 0
                    and count_if(fit = 1) over (partition by record_id) > 0
                    and count_if(fit = 1 and outcome = 'address') over (partition by record_id) = 0 as is_disputed
                -- Only these two ways of fitting are left then: a shorter name is
                -- not tried once a cut name fits (tried_names). Companies that are too
                -- young can add a third one, and nothing is confirmed among them.
            from judged
            where outcome <> 'ruled_out'
        )
    ),

    dated as (
        -- Ruling R2 on top: a record older than the company is not its record.
        -- DISTINCT, because a disputed company can fit in both ways.
        select distinct
            record_id,
            fit,
            document_number,
            is_too_young,
            case
                when outcome in ('several_companies', 'address_differs')  then outcome
                when record_date is null or file_date is null             then 'date_unknown'
                when record_date < file_date                              then 'before_company_filed'
                else decode(fit, 1, 'name', 2, 'cut_name', 3, 'name_without_ending', 4, 'name_before_tail', 'name_before_number') || '_' || outcome
            end                                          as link_reason,
            link_reason not in ('several_companies', 'address_differs', 'date_unknown', 'before_company_filed') as is_confirmed,
            -- An active company at the address keeps the record beside a newer namesake
            -- elsewhere, unless the newer one's name fits better.
            iff(is_active and address_agrees and newer_fit >= fit, newer_at_address_on, newer_on) as newer_on
        from undisputed
    ),

    best_fits as (
        -- One way of fitting speaks for the record: the best one that confirms,
        -- and when none does, the best one that found anybody.
        select * from dated
        qualify dense_rank() over (partition by record_id order by is_confirmed desc, fit) = 1
    ),

    names_from_elsewhere as (
        -- Every start of the names of active companies outside Florida, up to ten words,
        -- without spaces. ADP TOTALSOURCE gives ADP and ADPTOTALSOURCE.
        {% for n in range(1, 11) -%}
        select replace(regexp_substr(name_words, {{ "'^([^ ]+ ){" ~ n ~ "}'" }}), ' ', '') as start_of_name, formed_on
        from (select {{ spelled_words('name_key') }} || ' ' as name_words, formed_on from companies where is_active and is_outside_florida)
        {% if not loop.last %}union{% endif %}
        {% endfor %}
    ),

    billed_far_from_home as (
        -- Ruling R42: a name alone, a company in Florida that was not formed elsewhere, and
        -- a bill that leaves the state.
        select f.record_id, a.record_date, c.name_body
        from best_fits as f
        inner join {{ records_relation }} as a on a.record_id = f.record_id
        inner join company_names as c on c.document_number = f.document_number
        where endswith(f.link_reason, 'only_company_ever')
          and a.is_mailed_outside_florida
          and not c.is_outside_florida
          and not c.is_formed_elsewhere
    ),

    bigger_namesakes as (
        select
            b.record_id,
            boolor_agg({{ existed_by('o.formed_on', 'b.record_date') }}) as existed,
            min(o.formed_on)                             as newer_on
        from billed_far_from_home as b
        inner join names_from_elsewhere as o on o.start_of_name = b.name_body
        group by b.record_id
    ),

    by_legal_name as (
        -- Such a match is taken back at the very end, so that no weaker way of fitting
        -- gets the record instead.
        select
            f.record_id,
            f.document_number,
            f.is_too_young,
            f.is_confirmed and not coalesce(n.existed, false) as is_confirmed,
            iff(n.existed, 'bigger_namesake', f.link_reason) as link_reason,
            iff(f.is_confirmed and not coalesce(n.existed, false), least_ignore_nulls(f.newer_on, iff(f.fit in (4, 5), w.newer_on, null)), null) as newer_namesake_on,
            iff(f.is_confirmed and not coalesce(n.existed, false), n.newer_on, null) as bigger_namesake_on
        from best_fits as f
        left join bigger_namesakes as n on n.record_id = f.record_id
        left join written_names_in_register as w on w.record_id = f.record_id
    )
{% endmacro %}
