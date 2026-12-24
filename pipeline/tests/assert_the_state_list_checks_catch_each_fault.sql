-- ---------------------------------------------------------------------------
-- assert_the_state_list_checks_catch_each_fault.sql: a SINGULAR test (returns
-- the BAD rows; zero rows = PASS).
--
-- What it checks: the checks themselves (macros/state_lists.sql). It reads no
-- table. It runs them on made-up lists, each with one fault, and compares
-- what they find with what they must find.
-- ---------------------------------------------------------------------------

with one_file_lists as (
    -- One table, one file per list. A list may shrink to 90% here.
    select 'FLRF.TXT.gz' as source_file, '2026-10-03'::date as list_date, 1 as loads, 100 as line_count
    union all select '20270103_FLRF.TXT.gz',   '2027-01-03'::date, 1,  90          -- exactly 90%: right
    union all select '20270403_FLRF.TXT.gz',   '2027-04-03'::date, 1,  80          -- 80 of 90: too short
    union all select '20270703_FLRF.TXT.gz',   '2027-07-03'::date, 2, 100          -- loaded twice
    union all select '20271003_FLRD.TXT.gz',   '2027-10-03'::date, 1, 100          -- the debtors file, in the table of the liens
    union all select 'FLRF_new.TXT.gz',        null,               1, 100          -- no date, and no name of the state's
),

two_file_lists as (
    -- One table, two files per list.
    select 'cordata0.txt.gz' as source_file, '2026-10-07'::date as list_date, 1 as loads, 50 as line_count
    union all select 'cordata1.txt.gz',          '2026-10-07'::date, 1, 50
    union all select '20270107_cordata0.txt.gz', '2027-01-07'::date, 1, 99          -- its second file is missing
    union all select '20270407_cordata0.txt.gz', '2027-04-07'::date, 1, 50
    union all select '20270407_cordata1.txt.gz', '2027-04-07'::date, 1, 50
    union all select '20270407_cordata2.txt.gz', '2027-04-07'::date, 1, 50          -- one too many
),

no_lists as (
    -- A table that holds no list at all.
    select * from one_file_lists where false
),

raw_lines as (
    -- Lines as COPY writes them. The first file was loaded twice.
    select '20270103_FLRF.TXT.gz' as source_file, '2027-01-04 08:00:00'::timestamp_ntz as loaded_at
    union all select '20270103_FLRF.TXT.gz', '2027-01-05 08:00:00'::timestamp_ntz
    union all select '20270403_FLRF.TXT.gz', '2027-04-04 08:00:00'::timestamp_ntz
    union all select '20270403_FLRF.TXT.gz', '2027-04-04 08:00:00'::timestamp_ntz
    union all select '20270404flrf.txt.gz',  '2027-04-05 08:00:00'::timestamp_ntz   -- a daily file is no list
),

lists_from_lines as (
    {{ state_list_files('raw_lines') }}
),

found as (
    select 'from lines' as lists, list_date, problem
    from ({{ state_list_faults('lists_from_lines', 'FLRF[.]TXT[.]gz', 1, 0.9) }}) as faults
    union all
    select 'one file' as lists, list_date, problem
    from ({{ state_list_faults('one_file_lists', 'FLRF[.]TXT[.]gz', 1, 0.9) }}) as faults
    union all
    select 'two files', list_date, problem
    from ({{ state_list_faults('two_file_lists', 'cordata[0-9][.]txt[.]gz', 2, 0.9) }}) as faults
    union all
    select 'no lists', list_date, problem
    from ({{ state_list_faults('no_lists', 'FLRF[.]TXT[.]gz', 1, 0.9) }}) as faults
    union all
    select 'both tables', list_date, problem
    from ({{ lists_on_one_side('one_file_lists', 'two_file_lists') }}) as faults
    where list_date in ('2026-10-03', '2026-10-07')
    union all
    select 'dates', list_date, 'wrong'
    from (
        select '2027-01-03'::date as list_date, '2027-01-03'::date as fetched_on    -- fetched the same day: right
        union all select '2027-01-04'::date, '2027-07-03'::date                     -- 180 days before: right
        union all select '2027-01-02'::date, '2027-07-02'::date                     -- 181 days before
        union all select '2027-01-05'::date, '2027-01-04'::date                     -- dated after the fetch
        union all select '2027-01-06'::date, null                                   -- no fetch day is known
    ) as dates
    where {{ list_date_is_wrong('list_date', 'fetched_on') }}
),

expected as (
    select 'from lines' as lists, '2027-01-03'::date as list_date, 'this file was loaded more than once' as problem
    union all select 'one file', '2027-04-03'::date, 'this list is far shorter than the one before it'
    union all select 'one file',    '2027-07-03'::date, 'this file was loaded more than once'
    union all select 'one file',    '2027-10-03'::date, 'this file does not belong in this table'
    union all select 'one file',    null,               'this file does not belong in this table'
    union all select 'one file',    null,               'the name of this list file holds no date we know'
    union all select 'two files',   '2027-01-07'::date, 'this list has a file missing or one too many'
    union all select 'two files',   '2027-04-07'::date, 'this list has a file missing or one too many'
    union all select 'no lists',    null,               'this table holds no list'
    union all select 'both tables', '2026-10-03'::date, 'only this table holds this list'
    union all select 'both tables', '2026-10-07'::date, 'only the other table holds this list'
    union all select 'dates',       '2027-01-02'::date, 'wrong'
    union all select 'dates',       '2027-01-05'::date, 'wrong'
    union all select 'dates',       '2027-01-06'::date, 'wrong'
)

(select 'not found' as result, * from expected
 except
 select 'not found', * from found)
union all
(select 'found, and not a fault' as result, * from found
 except
 select 'found, and not a fault', * from expected)
-- except keeps the rows of the first SELECT that the second does not have, and
-- it treats two NULLs as equal.
