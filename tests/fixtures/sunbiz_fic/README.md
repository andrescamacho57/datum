# Sunbiz fictitious-name (FIC) fixtures

These two files are in the layout of the state's daily fictitious-name files, so that the tests of `src/datum/sunbiz_fic.py` run offline (CLAUDE.md rule 4). A fictitious name is a name a business trades under that is not its registered name.

**Every value in them is invented.** They were not cut from a real file, because an owner of a fictitious name can be a person, and the repository is public. They were written on 2026-12-03 by a short script that pads each field to the width the state's own readme gives (`Ficreadme.txt` in `doc/fic/Events` on `sftp.floridados.gov`, fetched 2026-12-03, and described in `docs/access/sunbiz.md`). The real files they imitate are `doc/fic/20261104f.txt` and `doc/fic/Events/20261104fe.txt`.

| Fixture | What it is |
|---|---|
| `20261104f.txt` | 6 invented registrations, every line 2,098 characters, lines ending with LF as the state's daily files do |
| `20261104fe.txt` | 4 invented events, every line 762 characters |

The six registrations cover the owner shapes the real files hold:

| Registration | Owners |
|---|---|
| `X26000900001` | one company, with its document number |
| `X26000900002` | one person |
| `X26000900003` | one company and one person |
| `X26000900004` | one company that gave no document number |
| `X26000900005` | two companies |
| `X26000900006` | one company; the events file cancels this registration |

**How to tell the values are invented.** `tests/test_fixture_privacy.py` checks each of these on every line:

- A registration number starts with `X`. Every real one starts with `G`.
- An owner's document number starts with `T`. No company in the state's file has one that does.
- A fictitious name and a company owner's name hold the word `INVENTED`.
- A person owner is written `REDACTED PERSON`, with the address `REDACTED`.
- Every street address holds the word `INVENTED` or `REDACTED`, and every ZIP code is `99999`.

The tests that need a damaged file (a short line, a file cut off mid-line, a record cut in pieces) make it from these files in a temporary folder, so no damaged file is committed.
