# How Datum looks and speaks, on one page

Read this before you change a page. The approved look of the home page is the calm one in `docs/design/home_direction_b.html`. The colors, sizes and rules are in `src/datum/web/static/datum.css`, and every sentence is in `src/datum/wording.py` or `src/datum/web/site_text.py`.

## The look

1. **A phone first.** The phone layout is the base, and wider screens add to it. Anything to tap is at least 44 pixels high.
2. **Calm.** A warm off-white page, dark ink and one teal for lines. Use the names in the first block of `datum.css`, and use them before you think of a new color.
3. **No verdict in the design.** Nothing is green or red, and there is no tick, cross, shield, star or gauge. A flag is a plain card like any other record. Two exceptions were approved: "Active with the state" sits on a pale teal (question Q146), and a quiet check mark may stand inside a closed "How we matched these" fold, beside a typed part that agrees with the record (Q129 and Q130).
4. **Light and dark themes, and paper.** Every page has to read well in both themes, and a report has to print.
5. **Nothing comes from another site.** Fonts, styles and scripts are our own files.

## The words

1. Say what the record says, with its date. Don't soften it and don't add to it.
2. Use the words a contractor uses. When a legal term has to stay, explain it in the same sentence.
3. Full sentences and no jargon. An error says what happened and what to do next.
4. Claim on a page only what an approved decision or the code supports.
5. Call Datum "risk and verification", never "credit".
6. Never repeat a contractor's note on a page, in an address or in a log. The page shows only how Datum read it.

## How to check it

Run `python scripts/preview_pages.py --label <name>` and look at the pictures, phone width first, in both themes. `tests/test_web_design.py` fails when a color or a contrast breaks these rules. The look of today was chosen by Andres from mockups, and a whole new look is best chosen the same way.
