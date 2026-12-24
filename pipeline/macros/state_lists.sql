{#
  state_lists.sql: the tests that a full state list arrived whole, and the
  MACROS behind them.

  Why it matters: a lien that is missing from the state's newest list counts
  as closed (ruling R6). So a list that arrived cut short, or with one file
  missing, would close liens that are still open, and nothing on the page
  would look wrong.

  The tests are at the end of this file. They all read one table,
  stg_datum__state_lists, and are declared in its yml file:
      whole_state_list                  each list in one raw table is whole
      same_state_lists                  two raw tables of one source hold the
                                        same lists
      state_list_dates_fit_their_fetch  a list's date fits the day we
                                        fetched the file

  Why macros under them: tests/assert_the_state_list_checks_catch_each_fault.sql
  runs the same SQL on made-up lists, each with one fault. Real lists hold no
  fault, so without it a broken check would pass every day.

  When one of these tests fails: do not loosen it. Look at the file on disk
  first, and download the list again if it is not whole. Take the lines of the
  bad file out of raw before the good one goes in: every list loaded is
  compared with the one before it, so a short one fails for as long as it stays.
#}


{% macro state_list_files(raw_table) %}
    {#- One row per file of a full list in one raw table. The daily files are
        left out. COPY writes one loaded_at per run, so two values mean the
        file was loaded twice. -#}
    select
        source_file,
        {{ state_file_date('source_file') }}         as list_date,
        count(distinct loaded_at)                    as loads,
        count(*)                                     as line_count
    from {{ raw_table }}
    where {{ state_file_kind('source_file') }} = 'quarterly'
    group by source_file
{% endmacro %}


{% macro state_list_faults(list_files, name_pattern, files_expected, smallest_share) %}
    {#- The faults of the lists in one table, one row each. list_files is the
        name of a CTE with the columns of state_list_files above.
        name_pattern: the state's own name for the file, as a regular
          expression. A date may stand in front of it.
        files_expected: how many files one list has in this table.
        smallest_share: the smallest part of the list before it that a list
          may shrink to. -#}
    select list_date, source_file as found, 'the name of this list file holds no date we know' as problem
    from {{ list_files }}
    where list_date is null

    union all
    select list_date, source_file, 'this file does not belong in this table'
    -- The four lien files are uploaded one by one, and two of them have
    -- lines of the same length. In each other's table, the lender would be
    -- read as the company that owes the tax.
    from {{ list_files }}
    where not regexp_like(source_file, '([0-9]{8}_)?{{ name_pattern }}')

    union all
    select list_date, source_file, 'this file was loaded more than once'
    -- Also what happens when a new list is uploaded under the name of an old
    -- one: both would then carry the old date.
    from {{ list_files }}
    where loads > 1

    union all
    select list_date, count(*) || ' files, expected {{ files_expected }}', 'this list has a file missing or one too many'
    from {{ list_files }}
    group by list_date
    having count(*) <> {{ files_expected }}

    union all
    select list_date, line_count || ' lines, ' || lines_before || ' before', 'this list is far shorter than the one before it'
    from (
        -- lag looks one row back, in the order of the dates.
        select
            list_date,
            sum(line_count)                                       as line_count,
            lag(sum(line_count)) over (order by list_date)        as lines_before
        from {{ list_files }}
        group by list_date
    ) as lists
    where line_count < {{ smallest_share }} * lines_before

    union all
    select null, '0 files', 'this table holds no list'
    -- Also what happens when the name of the raw table is mistyped where the
    -- test is declared: without this, the test would pass every day.
    from (select count(*) as files from {{ list_files }}) as counted
    where files = 0
{% endmacro %}


{% macro lists_on_one_side(these, those) %}
    {#- The lists that one of two tables holds and the other does not. Both
        arguments are names of CTEs with a column list_date. -#}
    select
        coalesce(a.list_date, b.list_date)           as list_date,
        iff(a.list_date is null, 'only the other table holds this list', 'only this table holds this list') as problem
    from (select distinct list_date from {{ these }}) as a
    full outer join (select distinct list_date from {{ those }}) as b
        on b.list_date = a.list_date
    where a.list_date is null or b.list_date is null
{% endmacro %}


{% macro list_date_is_wrong(list_date, fetched_on) -%}
    {#- TRUE when a list is dated after the day we fetched it, or more than
        180 days before. The state replaces a Sunbiz list every quarter, so it
        is about three months old at most when we fetch it, and a DBPR file
        carries the day we fetched it. Last year's number in
        a January name would put the newest list behind the old one, and every
        new lien would count as closed. TRUE as well when no fetch day is
        known, because the date is then checked against nothing. -#}
    ({{ fetched_on }} is null or {{ list_date }} not between {{ fetched_on }} - 180 and {{ fetched_on }})
{%- endmacro %}


{% macro too_many_left_the_list(lists, records) %}
    {#- One row when too many records are missing from the newest list for no
        reason that we know. Both arguments are names of CTEs.
        lists: one row per list, with list_date and listed (how many records
          it holds).
        records: one row per record, with last_seen_on (the date of the newest
          file that holds it), runs_out_on, and has_reason (TRUE when we know
          why it could be missing).
        The limit is 1% of the newest list. It is a guess until a second list
        has arrived. Only the newest list and the one before it are compared,
        so run a build after each list that is loaded. -#}
    select l.list_date, count(*) as gone_without_a_reason, max(l.listed) as listed
    from (
        -- lag looks one row back, in the order of the dates. While there is
        -- one list it gives NULL, and then nothing is found.
        select list_date, listed, lag(list_date) over (order by list_date) as list_before
        from {{ lists }}
        qualify row_number() over (order by list_date desc) = 1
    ) as l
    inner join {{ records }} as r
        on  r.last_seen_on < l.list_date                 -- not in the newest list
        and r.last_seen_on >= l.list_before              -- one that had left an older list already is not counted again
    where not r.has_reason
      and (r.runs_out_on is null or r.runs_out_on >= l.list_date)
    group by l.list_date
    having count(*) > 0.01 * max(l.listed)
{% endmacro %}


{% macro kinds_that_shrank(kinds) %}
    {#- One row per kind of license that lost more than 20% and more than 50
        lines from one DBPR file to the next, one that is gone included. kinds
        is the name of a CTE with file_date, occupation_code and line_count,
        one row per kind per file. -#}
    select
        f.file_date,
        b.occupation_code,
        b.line_count                                 as lines_before,
        coalesce(n.line_count, 0)                    as line_count
    from (
        -- Each file, with the date of the file before it.
        select file_date, lag(file_date) over (order by file_date) as file_before
        from (select distinct file_date from {{ kinds }}) as dates
        where file_date is not null                  -- a name with no date is stopped by dbpr_licenses_lists_are_whole
    ) as f
    inner join {{ kinds }} as b                      -- every kind of the file before
        on b.file_date = f.file_before
    left join {{ kinds }} as n                       -- the same kind in this file, if it is there
        on n.file_date = f.file_date and n.occupation_code = b.occupation_code
    where coalesce(n.line_count, 0) < 0.8 * b.line_count
      and b.line_count - coalesce(n.line_count, 0) > 50
{% endmacro %}


{% test whole_state_list(model, raw_table, name_pattern, files_expected=1, smallest_share=0.8) %}
    with list_files as (
        select * from {{ model }} where raw_table = '{{ raw_table }}'
    )
    {{ state_list_faults('list_files', name_pattern, files_expected, smallest_share) }}
{% endtest %}


{% test same_state_lists(model, raw_table, other) %}
    -- A federal lien list is four files and a trade name list two, one per raw table.
    with these as (
        select * from {{ model }} where raw_table = '{{ raw_table }}'
    ),
    those as (
        select * from {{ model }} where raw_table = '{{ other }}'
    )
    {{ lists_on_one_side('these', 'those') }}
{% endtest %}


{% test state_list_dates_fit_their_fetch(model) %}
    select raw_table, source_file, list_date, fetched_on
    from {{ model }}
    where {{ list_date_is_wrong('list_date', 'fetched_on') }}
{% endtest %}
