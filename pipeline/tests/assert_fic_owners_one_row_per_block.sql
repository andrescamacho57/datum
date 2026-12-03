-- ---------------------------------------------------------------------------
-- assert_fic_owners_one_row_per_block.sql: a registration's owner block
-- appears once in stg_sunbiz__fic_owners.
--
-- Why: the link model identifies an owner by its registration number and its
-- block number (1 to 10). If the staging model ever read two lines for one
-- registration, every block would come out twice, and one owner would look
-- like two parties.
--
-- A singular test passes when its query returns no rows. Each row returned
-- is one block that appears more than once.
-- ---------------------------------------------------------------------------

select
    registration_number,                         -- the registration
    owner_seq,                                   -- the block that appears more than once
    count(*) as times_seen                       -- how many times
from {{ ref('stg_sunbiz__fic_owners') }}
group by registration_number, owner_seq          -- one group per block per registration
having count(*) > 1                              -- keep only the duplicates
