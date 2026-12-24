# Business property tax roll fixtures

Cut from the real files of the state and of Jacksonville, so that the tests of `src/datum/tax_roll.py` run offline (CLAUDE.md rule 4). The roll lists the businesses that own equipment at an address, one account per site. Its terms and the columns Datum never keeps are in `docs/access/tax-roll.md`.

| Fixture | Origin | Captured (UTC) | What it is |
|---|---|---|---|
| `NAP26F202601.csv` | `Duval 26 Final TPP 2026.zip` in the state's folder `Tax Roll Data Files/NAP/2026F` on `floridarevenue.com` | 2026-12-24T00:55Z | The real header and the accounts of two companies |
| `nap_folder.json` | The same folder's own list of its files | 2026-12-24T00:55Z | The names of all 67 zips, one per county, and the time the state last changed each, which are the two fields the program asks for |
| `dcpao_tangible.txt` | The file dated 12-01-2026 on `https://www.jacksonville.gov/departments/property-appraiser/data-offerings` | 2026-12-24T00:55Z | The rows of three companies, changed by hand as described below |
| `data_offerings.html` | That page itself | 2026-12-24T01:50Z | Four of its fourteen links to tangible property files, unchanged: the certified roll, two months and an undated one |

**What is real.** The owners, store names, account numbers, streets and industry codes, as the two offices publish them. All three owners are companies, and the first two are at the address Andres searched for on Dec 23, 2026.

**What was changed by hand.** Three rows of `dcpao_tangible.txt` were changed so that a small file shows the three ways the real one differs from one row per account:

- The first company's row is repeated for a second site, whose street is invented.
- The second company's row is broken over three lines, inside its unit number.
- The third company's row has one separator too many, inside its mailing address, whose street is invented because a small company's mail can go to its owner's home.

**What is invented.** The money and the parcel numbers hold `111111`: the nine columns of tax values and the penalty rate in the state's file, and the last six columns of Jacksonville's. The exemption code is `I;111111` on every row, because a real one can say that the owner is blind or widowed. `tests/test_fixture_privacy.py` checks this on every row. It also refuses an owner who is not plainly a business, and a store name or any piece of a street that is not on its list of checked ones.
