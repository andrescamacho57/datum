# One-word brands

`notes.csv` holds short notes: a brand of one word with a ZIP code or alone, a brand of one or two words with a city, and a few notes that only describe somebody.

| | |
|---|---|
| **Origin** | Written for Datum on Dec 26, 2026, after the live app answered "Target 32259" with a question. No note was typed by a visitor. The brands are well-known chains and everyday words, and the ZIP codes and cities stand beside them at random. The people are invented |
| **Fields** | `kind`, `note`, and the name, city and ZIP code that should come back. A note that only describes somebody has none, and the app must ask for a name |

`scripts/read_brands.py` reads them with the real model, and `docs/model_policy.md` has the scores, of these notes and of more. The tests never call the model.
