{#
  state_files.sql: the two MACROS that read what a state file is, and which
  day it is from, out of the file's NAME, and the two that say which of two
  files is the newer one.

  What a macro is: a named, reusable piece of SQL. A model calls it inside
  double curly braces, and dbt pastes the macro's SQL in its place before
  sending the query to Snowflake.

  The state publishes two kinds of file. A full LIST comes about every three
  months: every company, or every federal lien or trade name that is active.
  A DAILY file holds what was filed since the file before it. The raw tables
  of the liens and the trade names hold both kinds, and the name tells them
  apart:

      20261104flrf.txt.gz       daily: eight digits, then a small letter.
                                The state names it this way
      20270103_FLRF.TXT.gz      list: eight digits, then an underscore. Datum
                                puts the date there before the upload, because
                                the state calls every list FLRF.TXT
      FLRF.TXT.gz               list, loaded before Datum added dates. Only
                                the lists of October 2026 look like this

  A list's date is the day the state wrote it, which is the time of the file
  inside the state's zip (`unzip -l`). All files of one list get one date: the
  EARLIEST of their days, because a later day would claim filings the list may
  not hold. A daily file with the SAME date is newer than the list: the lists
  dated 2026-10-03 stop at Oct 2.

  DBPR (the Department of Business and Professional Regulation) sends full
  files too, and dates them nowhere. The date in front of a DBPR name is the
  day the file was downloaded:

      20270105_CONSTRUCTIONLICENSE_1.csv.gz

  Why the name, and not the newest date inside the file: a record can carry a
  date that has not come yet. The company list written on 2026-10-07 holds a
  company dated 2026-12-18.

  Why macros: the staging models of the state's files and the tests on the
  full lists ask one or both of these questions, and the answer decides
  whether a lien counts as open. It lives in one place, and
  tests/assert_state_file_names_are_read_right.sql checks it name by name.
#}


{% macro state_file_kind(source_file) -%}
    {#- 'daily' or 'quarterly' (a full list). regexp_like must match the WHOLE
        name: [0-9]{8} is eight digits, [a-z] one small letter, .* the rest. -#}
    case when regexp_like({{ source_file }}, '[0-9]{8}[a-z].*') then 'daily' else 'quarterly' end
{%- endmacro %}


{% macro state_file_date(source_file) -%}
    {#- The file's date, or NULL when the name holds none that we know. NULL
        is on purpose: a not_null test then stops the build, where a guessed
        date would quietly close liens or keep them open.
        [^0-9] is "one character that is not a digit", so a longer number at
        the front is not read as a date. try_to_date gives NULL for a day that
        does not exist. The dates written out below are the only ones: they
        belong to files loaded before names carried a date. -#}
    case
        when regexp_like({{ source_file }}, '[0-9]{8}[^0-9].*')
            then try_to_date(left({{ source_file }}, 8), 'YYYYMMDD')
        when {{ source_file }} in ('FLRF.TXT.gz', 'FLRD.TXT.gz', 'FLRE.TXT.gz', 'FLRS.TXT.gz', 'FICFILE.TXT.gz', 'FICEVT.TXT.gz')
            then '2026-10-03'::date
        when regexp_like({{ source_file }}, 'cordata[0-9]\\.txt\\.gz')
            then '2026-10-07'::date
        when {{ source_file }} = 'CONSTRUCTIONLICENSE_1.csv.gz' or regexp_like({{ source_file }}, 'contractor_disc_lic_(2122|2223|2324|2425|2526)\\.csv\\.gz')
            then '2026-11-12'::date
    end
{%- endmacro %}


{% macro newest_state_file_first() -%}
    {#- The order in which a row of the newest file comes first, for a
        row_number(). A daily file beats the list of its own date, whichever
        was loaded first: the lien and trade name lists stop before that day
        (see the top), and the company list of Oct 7, 2026 was written that
        morning, while a day's file comes out in the evening. Without the
        middle part, a list loaded again took back a correction that the
        daily file of the same date had brought. -#}
    published_on desc, iff(source_kind = 'daily', 1, 0) desc, loaded_at desc
{%- endmacro %}


{% macro state_file_is_older(a, b) -%}
    {#- Is the file that row a came from older than the file of row b, by that
        same order? a and b are the names two rows go by in a query. The time
        of loading says nothing here: files of one date and one kind belong
        together. -#}
    ({{ a }}.published_on < {{ b }}.published_on
     or ({{ a }}.published_on = {{ b }}.published_on and iff({{ a }}.source_kind = 'daily', 1, 0) < iff({{ b }}.source_kind = 'daily', 1, 0)))
{%- endmacro %}
