# Extraction fixtures

## `note_place_replies.json`

Six replies of the Claude API to six invented notes, as the extraction step of `src/datum/extract.py` received them. The test `tests/test_extract.py` hands each reply to the step in place of a call, and checks the fields that come out and the search they lead to.

| | |
|---|---|
| **Origin** | Six calls to the Claude API with the call `ask_model()` makes: the model, the effort, the reply schema and the system prompt of `src/datum/extract.py` as it was that day. The file records the model, the effort and the SHA-256 fingerprint of the prompt's text |
| **Captured** | Dec 16, 2026 |
| **Fields** | `note` (what was sent), `stop_reason` and `reply_text` (the reply's text block, byte for byte) |

The six notes have the shape of the six lookups that were dead ends in the live app on Dec 16, 2026, with invented business names in place of the names that were typed: a county with the word county, a county after "in", a county with no such word, St Johns after a legal ending, a city after a three-word name, and a misspelled name with a misspelled city. The change of Dec 16 fixed the reading of the first five. The sixth was read as its prompt asks before and after, and its dead end is the order of the search, which the test pins as it is (question Q114 in `docs/open_questions.md`).

A reply is the model's answer on one day. The model does not always read a note the same way twice, so the fixture shows what the code does with these replies and not what the model will return next time. A change to the prompt changes its fingerprint, which a test in `tests/test_extract.py` pins, and the gate of decision d31 is then run on live calls.

No note and no reply holds a person's name, an address or the name of a real company that was looked up.
