# Sunbiz corporate (COR) fixtures

These two files are in the layout of the state's corporate files, so that the tests of `evals/synth_build.py` run offline (CLAUDE.md rule 4). The corporate files are the company register itself.

**Every value in them is invented.** They were not cut from a real file, because a real line also holds a mailing address, a registered agent and officers, who are people, and a principal address can be someone's home, and the repository is public. They were written on 2026-12-10, during leg G1, by a short script that pads each field to the positions `pipeline/models/staging/stg_sunbiz__cor.sql` cuts, which are the state's published layout as `docs/access/sunbiz.md` records it. The real files they imitate are `cordata0.txt`, a member of `doc/quarterly/cor/cordata.zip`, and `doc/cor/20261009c.txt`, both on `sftp.floridados.gov`.

| Fixture | What it is |
|---|---|
| `cordata0.txt` | 26 invented companies, as one member of the quarterly snapshot. Every line is 1,440 characters: 1,436 of content and 4 NUL bytes of padding, as in the real files |
| `20261009c.txt` | 2 invented companies, as one daily file: one that the snapshot holds as active and this file holds as inactive, and one the snapshot does not hold |

Three of the companies (`T26000000001`, `T26000000003` and `T26000000005`) are the owners in `tests/fixtures/sunbiz_fic/20261104f.txt`, so the two fixtures can be read together.

The companies cover what the draw has to tell apart: an inactive company, a company filed in 2026, a company outside Florida, a principal address that is a post office box, two companies that share a name once the legal ending is removed, and sixteen ordinary ones.

**How to tell the values are invented.** `tests/test_fixture_privacy.py` checks each of these on every line:

- A document number starts with `T`. No company in the state's file has one that does.
- A company name holds the word `INVENTED` and ends like a business.
- The principal address holds the word `INVENTED`, and the ZIP code is `99999`.
- Every field after the principal address is blank, apart from the file date: no mailing address, no federal employer number, no registered agent and no officer.
