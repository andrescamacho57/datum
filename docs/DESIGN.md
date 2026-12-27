# How Datum looks and speaks, on one page

Read this before you change a page. The approved look of the home page is the calm one in `docs/design/home_direction_b.html`. The colors, sizes and rules are in `src/datum/web/static/datum.css`, and every sentence is in `src/datum/wording.py` or `src/datum/web/site_text.py`.

## The look

1. **A phone first.** The phone layout is the base, and wider screens add to it. Anything to tap is at least 44 pixels high.
2. **Calm.** A warm off-white page, dark ink and one teal for lines. Use the names in the first block of `datum.css`, and use them before you think of a new color.
3. **No verdict in the design.** Nothing is green or red, and there is no tick, cross, shield, star or gauge. A flag is a plain card like any other record. Two exceptions were approved: "Active with the state" sits on a pale teal (question Q146), and a quiet check mark may stand inside a closed "How we matched these" fold of an address search or a report, beside a typed part that agrees with the record (Q129 and Q130).
4. **Light and dark themes, and paper.** Every page has to read well in both themes, and a report has to print.
5. **A result card answers one question: is this the place?** (Andres, December 24, 2026.) It shows the name, one sentence on what the company is when a public record says it, the addresses with the local one first, the status and the license. A label says what matched, in words and with no grade. When one company alone fits the name and the place, it is the only card, and the others wait behind one tap (decision d42). When the typed street or city is not the one on record, the card and the report show both addresses (decision d47), and they do the same for a ZIP code (decision d58), or ask the reader to check the street when the one on record can't be printed on a card (decision d49). One button opens the report, and the line above the cards shows the search as Datum read it, with Edit (decision d48). The company's own record is linked on the card with the day it was fetched, and so is the trade name's. The cards of a search by address, and of a location with no company named, show their sources the same way. One closed fold under the list says in a line why each company is there, and the general rules have a page of their own (decision d45). The "Trades as" line never carries the number of another store than the one at the typed place, unless somebody typed that number, and the report begins with the location its card began with (decision d56). When the typed place can't tell a company's stores apart, the card lists a few with one tap each and puts none forward (decisions d64 and d66). When a brand's locations near the typed place belong to several companies, a box above the list shows the locations first, each with the company on its own record (decision d69). A tap on one opens the page of that location, which says for each company what ties it there (decision d70). The report holds the rest.
6. **A report's first screen answers four questions.** (Andres, December 24, 2026, decision d46.) Is the company registered, are there federal tax liens, does a contractor license name it, and what did Datum not check? Each source's answer has the date its data runs through. The state's own record is one tap away, and everything else stands below. A page never assumes why somebody is searching.
7. **Nothing comes from another site.** Fonts, styles and scripts are our own files.

## The words

1. Say what the record says, with its date. Don't soften it and don't add to it.
2. Use the words a contractor uses. When a legal term has to stay, explain it in the same sentence.
3. Full sentences and no jargon. An error says what happened and what to do next.
4. Claim on a page only what an approved decision or the code supports.
5. Call Datum "risk and verification", never "credit".
6. Never repeat a contractor's note on a page, in an address or in a log. The page shows only how Datum read it.

## How to check it

Run `python scripts/preview_pages.py --label <name>` and look at the pictures, phone width first, in both themes. `tests/test_web_design.py` fails when a color or a contrast breaks these rules. The look of today was chosen by Andres from mockups, and a whole new look is best chosen the same way.
