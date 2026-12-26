# Extraction fixtures

## `note_place_replies.json`

Eleven replies of the Claude API to eleven invented notes, as the extraction step of `src/datum/extract.py` received them. The test `tests/test_extract.py` hands each reply to the step in place of a call, and checks the fields that come out and the search they lead to.

| | |
|---|---|
| **Origin** | Eleven calls to the Claude API with the call `ask_model()` makes: the model, the effort, the reply schema and the system prompt of `src/datum/extract.py` as it was that day. The file records the model, the effort and the SHA-256 fingerprint of the prompt's text |
| **Captured** | Dec 25, 2026, with prompt v7. The replies of prompt v6, captured on Dec 16, 2026, are in Git's history |
| **Fields** | `note` (what was sent), `stop_reason` and `reply_text` (the reply's text block, byte for byte) |

The first six notes have the shape of the six lookups that were dead ends in the live app on Dec 16, 2026, with invented business names in place of the names that were typed: a county with the word county, a county after "in", a county with no such word, St Johns after a legal ending, a city after a three-word name, and a misspelled name with a misspelled city. The change of Dec 16 fixed the reading of the first five. The sixth was read as its prompt asks before and after, and its dead end is the order of the search, which the test pins as it is (question Q114 in `docs/open_questions.md`).

The other five are for two rules that prompt v7 must not lose: a person in a sentence about their work is not the business (question Q40), and a five-digit number right after the name stays in the name, so that code can ask the register about it (question Q105). One of them, "my buddy sam zentriq does concrete in tampa", comes back with the person in the name. And "brightnook super markets lakeland", one of the first six, comes back with two typed words as one, which happened for none of the 4,000 notes of `docs/model_policy.md`. The tests pin both as they are.

A reply is the model's answer on one day. The model does not always read a note the same way twice, so the fixture shows what the code does with these replies and not what the model will return next time. A change to the prompt changes its fingerprint, which a test in `tests/test_extract.py` pins, and the gate of decision d31 is then run on live calls.

The people in the notes are invented. No note and no reply holds a real person's name, an address or the name of a real company that was looked up.
