# Notes that name a payer and a job site

`notes.csv` holds invented notes that name the business that pays and the job site, each with the fields that the model should read from it.

| | |
|---|---|
| **Origin** | Written for Datum. No note was typed by a visitor, and every business, person, street and phone number in them is invented |
| **Written** | Dec 26, 2026. Notes 1 to 40 are about businesses, and 41 to 52 mostly name a person, whose name must not come back (question Q40). Notes 53 to 57, added Dec 31, 2026, say it in words that the first version of the code missed. The real model has not read those five in a counted run |
| **Fields** | `note`, and the name, street, city and ZIP code of the payer and of the site. An empty field means that the note gives none, or gives a person |

`scripts/read_two_businesses.py` reads them with the real model and prints what differs, and `docs/model_policy.md` has the scores. The tests never call the model. `tests/test_two_businesses.py` checks that plain code sends every one of these notes to the two-part reading.
