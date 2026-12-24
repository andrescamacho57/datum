# Food store permit fixtures

Real answers of the state's food permit layer, so that the tests of `src/datum/fdacs.py` run offline (CLAUDE.md rule 4). The layer belongs to FDACS, the Florida Department of Agriculture and Consumer Services. Its terms and the fields Datum never asks for are in `docs/access/fdacs-food-permits.md`.

Origin: `https://gis.fdacs.gov/mapping/rest/services/DFS/DFS_FOOD_SAFETY_FACILITIES_PUBLIC_VIEW/MapServer/0/query`, captured 2026-12-24 between 02:08:32 and 02:08:38 UTC.

| Fixture | What it is |
|---|---|
| `count.json` | The real answer to the question how many permits the layer holds, asked for these two permits only. Captured 2026-12-24 at 04:40:45 UTC |
| `page_1.json`, `page_2.json` | One real answer that held two permits, cut into two pages of one permit each. Nothing else was changed |
| `page_empty.json` | The real answer to a question after the last row, which is how the download knows it is done |
| `refused.json` | The real refusal of a question the layer does not understand. It arrives with HTTP status 200, which normally means success |

**Who is in them.** The two permits are stores of national chains, Barnes & Noble and Trader Joe's, at the address Andres searched for on Dec 23, 2026. The answers were asked for with the program's own field list, so they hold no contact name, email or phone number. `tests/test_fixture_privacy.py` allows no other field, and no store that is not one of these two chains, because a small store can carry its owner's name.
