# Leg E1: the app's look and feel

Branch `leg/e1-app-design` (from `main`) · pull request [#36](https://github.com/andrescamacho57/datum/pull/36) · run on Dec 3, 2026 · risk tier **High** · status: **built and reviewed, and no longer stopped. The Deep review ran its three rounds, and the fix-only check of round 3's fixes found one Important problem in a test, which stopped the pull request as question Q73. Andres answered Q73, Q70 and Q71 on Dec 3, 2026, the three answers were applied, and a second fix-only check of those commits found no Important problem and one Nit, which is fixed. Every finding is answered and every check passes. Nothing is merged.**

On Dec 2 Andres opened the app and saw plain Pico CSS defaults. He wants to open Datum on his computer and on his phone and be proud of how it looks and feels. This leg gives the app its own design and changes nothing the app says about a company. The brief is `docs/prompts/app_design.md`, saved word for word as this leg's first commit.

**The short version**

- **This pull request was stopped by one finding, and it is no longer stopped.** After the third and last review round, one fresh reviewer read only that round's fixes. It found that one fix had made a test weaker: the test that refuses a color written by name, such as `darkred`, read 14 kinds of property, and a green written in a property outside them passed. The rule is that I try no other fix after that check, so the finding went to Andres as question Q73. He answered on Dec 3, 2026: refuse a name in every property except a short list whose values never hold a color. The test now does that, `-webkit-text-fill-color: forestgreen` is refused again, and a second fix-only check of the fix found no Important problem. Nothing on a page was ever wrong, because the sheet holds no color name anywhere.

- **The app has its own look, and it is the public site's.** One style sheet, `src/datum/web/static/datum.css`, names every color, type size, space, corner and shadow as a variable, with a light and a dark theme and a layout for paper. The palette and the two typefaces were read from `https://datumriskservices.com` on Dec 3: ink, paper, one blue and brass, with Archivo for headings and Public Sans for text.
- **No sentence in `wording.py` changed, and no fact left a page.** A reviewer rendered all 18 page states with `main`'s templates and with this branch's and compared the text a person reads. The differences were the new header, the footer, the example line and one separator dot, which is back.
- **Four pieces of interface text are new:** "New search", "Skip to content", "For example: acme roofing jacksonville" and "Searching…". The table is in section 1.
- **Nothing looks like a verdict.** No color is green or red, a flag is a plain card, and the match levels and "Inactive with the state" are outlined labels in one neutral style. Tests hold each of those.
- **Pico CSS is gone.** The new sheet sets every element the app uses, so Pico's 83,319 bytes would only have been overridden. `datum.css` is 19,156 bytes.
- **The app has one small script, and the policy header changed for it.** `static/datum.js` changes the Search button's label to "Searching…" while a search runs. It reads nothing that was typed and sends nothing, and every page works without it. The header that says what a page may load now allows that one file and the app's own fonts. **Three existing tests changed for a reason other than moved markup**, and section 3 says which.
- **Every page fits a phone, and every tap target is at least 44 pixels.** `scripts/preview_pages.py` renders 18 page states from fixtures and photographs each at 390 and 1280 pixels wide, light and dark: 72 screenshots a round. Round 1 measured 36 problems, and rounds 2 to 4 measured 0.
- **Contrast passes WCAG 2.1 AA in both themes.** Main text is 13.49 to 1 in the light theme and 14.2 to 1 in the dark one, and a link is 6.56 and 8.28. The full table is in check 3.
- **A report prints on two sheets of paper,** for each of the seven report states.
- **The real app works with it.** Four live searches: `ferguson ac boynton beach` put FERGUSON AIR CONDITIONING & REFRIGERATION, INC. first in 1.87 seconds, and `the pool guy off race track rd` showed no company. The browser reported no error and no request to another site.
- The offline tests pass with Postgres stopped: **593**, of which 14 are new in this leg. The fourteenth came with the answer to Q73.
- The leg made **4** of the 5 live extraction calls it was allowed, and used **no Snowflake**.

**What is left for Andres**

1. Open the screenshots: `~/datum/data/screens/e1/after/index.html` shows all 72 on one page.
2. Start the app as leg C4's report describes and look at it on your Mac and your phone. A screenshot is not a phone.
3. No decision is open. Andres answered all three of this leg's on Dec 3, 2026, and section 6 says what each answer changed.

---

## 1. What I built

### The picture

```
 src/datum/wording.py ──(every sentence, 4 of them new)──┐
                                                          ▼
 src/datum/web/app.py ──▶ templates/*.html (9 files: the same facts, new layout)
        │                          │
        │ one header on every      │ loads, all from the app itself:
        │ answer says what a       ├── static/datum.css      the design system: variables, two themes, print
        │ page may load            ├── static/fonts/*.woff2  Archivo and Public Sans, with their licenses
        ▼                          ├── static/favicon.svg    the mark on the browser's tab
 Content-Security-Policy:          └── static/datum.js       "Searching…" on the button, and nothing else
   + the app's own fonts
   + the app's one script
   - pictures written into a file (only Pico needed them)

 scripts/preview_pages.py ──▶ 18 page states from tests/fixtures/report/ ──▶ data/screens/e1/<round>/  (git-ignored)
        │                                                                      72 screenshots, checks.json, 7 PDFs
        └── measures each page: wider than the screen? a tap target under 44 pixels? a request to another site?
```

### Each piece in plain English

| Piece | What it is | Why it exists |
|---|---|---|
| `static/datum.css` | A design system: a set of named values (color, type size, spacing, corner, shadow) and the rules that use only those names | The brief asks for one. A color is changed in one place, and a test can read the names |
| CSS variable | A named value in a style sheet, such as `--ink: #1c2b36`, that rules refer to as `var(--ink)` | The dark theme is the same rules with other values for the same names |
| `prefers-color-scheme` | A question a style sheet can ask the browser: is the device set to dark? | The light and the dark theme follow the phone's own setting |
| `static/fonts/` | Archivo and Public Sans as files, each with its license (the SIL Open Font License) | The public site loads them from Google. The app may make no request to a third party, so it keeps a copy |
| `static/datum.js` | The app's one script, 30 lines | A search takes one to two seconds, and a tap on Search looked as if nothing had happened |
| The header and the footer | On every page: Datum's mark and name, a link "New search", and at the bottom the disclaimer that already existed | The brief. A report's own last line is the disclaimer, so its footer does not say it twice |
| `scripts/preview_pages.py` | Renders 18 page states from the fixtures and, with Playwright, photographs and measures each | The brief. A look can only be judged by looking, and most states are hard to reach by hand |
| Playwright | A library that drives a real browser from Python. It drove the Google Chrome already on the Mac | It is a development tool, installed in the virtual environment and NOT in `requirements.txt`, as the brief allows |
| `tests/test_web_design.py` | 10 tests of what can be read from the files | The rules the design may not break, however it changes later |

### The new interface text

Every one is in `src/datum/wording.py`, holds no word of rule W4's list, and says nothing about a company.

| Name in `wording.py` | The text | Where it shows |
|---|---|---|
| `NAV_NEW_SEARCH` | New search | The header of every page, as a link to the search box |
| `SKIP_TO_CONTENT` | Skip to content | The first thing the Tab key reaches. It is off the screen until then |
| `SEARCH_EXAMPLE` | For example: acme roofing jacksonville | Under the search box, after the hint that already existed |
| `SEARCH_BUSY` | Searching… | On the Search button, from the tap until the answer |

No existing sentence, label or constant in `wording.py` changed. The diff of that file only adds lines.

### What moved on a page, and what did not

| Page | What changed | What is the same |
|---|---|---|
| Every page | The header and the footer. One style sheet in place of two | The viewport tag, the no-index meta tag, every header of rule W8 |
| Home | A large heading and box, the example line, the button beside the box on a wide screen | The heading, the label and the hint |
| Shortlist | Each company is a card. Its name is a link 44 pixels tall. The level is an outlined label, and so is "Inactive with the state" | The order of the cards, the text of every line, the tie line above, the search-order sentence below, the Strong companies that did not fit |
| Address results | Cards, and the two explaining sentences in quieter type | Every sentence and count, in the same order. Section 6 has a decision about that order |
| Report | The summary in a panel at the top. Flags as cards. The record table stacks on a phone. "Sources checked" and "Not checked" as two lists, side by side on a wide screen | The summary first (rule S9) with rule W4's sentence right after it, every fact, caveat, citation and fetch date, and the disclaimer |
| Message, error and 404 | The same header, footer and type | The one sentence each of them says |

### Files

| File | New or changed |
|---|---|
| `docs/prompts/app_design.md` | New: the brief, word for word |
| `src/datum/web/static/datum.css` | Rewritten: 953 bytes of five rules became the design system |
| `src/datum/web/static/datum.js`, `favicon.svg`, `fonts/` (2 fonts, 2 licenses) | New |
| `src/datum/web/static/pico.min.css`, `PICO_LICENSE.md` | Removed |
| `src/datum/web/static/README.md` | Rewritten: where each file came from, and why Pico is gone |
| `src/datum/web/templates/` (9 files) | Changed: layout only |
| `src/datum/web/app.py` | Changed: the policy header's text and the comments about it. The gate is untouched |
| `src/datum/wording.py` | Changed: 4 entries added |
| `scripts/preview_pages.py` | New |
| `tests/test_preview_pages.py`, `tests/test_web_design.py` | New |
| `tests/test_web.py` | Changed: section 3 lists each change |
| `docs/open_questions.md` | Changed: Q70, Q71 and Q73 added, and each marked answered on Dec 3, 2026. Q72 is leg E2's |
| `docs/decisions.json` | Changed after Andres's answer to Q71: d20 says "one style sheet of Datum's own" where it named Pico CSS, and nothing else in the file changed |

No Snowflake object, no dbt model, no Postgres table and no line of `requirements.txt` was touched.

---

## 2. Checks

### Check 1: the tests, with Postgres stopped

Run again on Dec 3, 2026 after the answers were applied, on commit `cdd1357`, the last one that changes a test. `main` has 579 tests, and this leg adds 14: 11 in `tests/test_web_design.py` and 3 in `tests/test_preview_pages.py`. Before the answer to Q73 the leg had 13 new tests and the total was 592. The count of `tests/test_web.py` is unchanged, because one test there was replaced by one.

```
$ brew services stop postgresql@17
==> Successfully stopped `postgresql@17` (label: sh.brew.postgresql@17)
$ pg_isready
/tmp:5432 - no response
$ pytest
593 passed in 4.85s
$ ruff check src tests
All checks passed!
```

### Check 2: the screenshots, round by round

`python scripts/preview_pages.py --label <name>` writes to `data/screens/e1/<name>/`, which git ignores. I copied every round to `~/datum/data/screens/e1/` in the main checkout, so they are in one place.

| Folder | What it holds |
|---|---|
| `before/` | The 18 states as they looked on `main`, with Pico: 72 screenshots |
| `round1/`, `round2/`, `round3/`, `round4/` | The design after each round of fixes |
| `after/` | The design as this pull request has it |
| `live/` | 28 screenshots of the real app's pages from the four live searches. They show real companies' public records |

In each folder a file is named `<state>_<width>_<theme>.png`, for example `12_report_federal_lien_390_dark.png`. The 18 states are:

`01_home`, `02_shortlist_tie`, `03_shortlist_rank_order`, `04_shortlist_mixed`, `05_address_results`, `06_address_only_inactive`, `07_address_too_many`, `08_address_not_found`, `09_ask_for_more`, `10_search_unavailable`, `11_not_found`, `12_report_federal_lien`, `13_report_inactive_license`, `14_report_inactive_company`, `15_report_new_company`, `16_report_no_flags`, `17_report_from_shortlist`, `18_report_possible_match`.

The brief lists 14 states. I added four: a shortlist with an inactive company and Possible matches, an address nobody matches, a report opened from a shortlist, and a report on a Possible match. Each folder also has `index.html` (every screenshot on one page), `checks.json` (the measurements), each state's HTML, and from round 3 on a PDF of each report. `after/` also has `01_home_searching_390_light.png`, the button while a search waits.

**What "looked at" means here.** Every round the script measured all 72 screenshots: is the page wider than its screen, is any link, button or box under 44 pixels on the phone, and did the page ask for anything outside the app. I looked at a part of them by eye each round, as the table says, and not at all 72. Across the rounds I looked at every state at least once, except the report with no flags (state 16), which I saw only through the measurements. Its layout is the other reports' without the Flags section.

| Round | Measured on all 72 | Looked at by eye | Problems found | Fixed |
|---|---|---|---|---|
| Before | 0 pages wider than the screen. 55 tap targets under 44 pixels on the 18 light phone pages alone | Home, shortlist and the lien report on the phone. Home and the lien report on the desktop | Pico's defaults: no header, a link 18 pixels tall, a report that opens with three weights of the same gray | The redesign |
| 1 | 36 problems, all one: the "Skip to content" link was 42 pixels tall, on every state in both themes | Phone, light: home, the tied shortlist, the ask-for-more page, the 404, the mixed shortlist, the address with only inactive companies, the lien report, the address nobody matches. Desktop, light: home and the mixed shortlist. Desktop, dark: the lien report | (1) The skip link under 44 pixels. (2) Headings in the condensed face ran their words together: "Checka company". (3) "Inactive with the state" was indented when it wrapped under a long name. (4) A separator dot was left alone at the end or the start of a line on a card. (5) Three underlined lines of source on every card were the heaviest thing on it. (6) The caution on a Possible match was louder than the company's name, and a "no company matches" message of twenty lines was all in bold. (7) On the desktop the column of text was 670 pixels wide and looked lost | All seven: a taller skip link, word spacing on headings, no indent, each dot kept with the words after it, a lighter underline, a smaller caution and a lighter weight in a message box, and a column of 50rem |
| 2 | 0 problems | Phone, dark: the shortlist in search order, the too-many page, the unavailable page, the report on an inactive company. Phone, light: the address results. Desktop, dark: home. Desktop, light: the report with an inactive license | (1) In the dark theme the Search button was the link's pale blue as one large block, the loudest thing on the page. (2) I had drawn Datum's mark large beside the search box on the desktop. It squeezed the box, and a ring with tick marks around a balance reads like a gauge. (3) On the address page a screen of small text about how an address is compared comes before the answer | (1) A mid blue with a white label, 5.09 to 1. (2) The large mark is removed. The small mark in the header stays. (3) NOT fixed: the order is pinned by rule S18's test, and it is decision 1 in section 6 |
| 3 | 0 problems. Each report printed on 2 sheets or fewer | The lien report as a PDF. The keyboard's focus ring on the skip link, a card, the search box and the button, in both themes. Phone, light: the report on a Possible match. Phone, dark: the tied shortlist | (1) On paper the two source lists moved to the second sheet whole and left the first half empty. (2) The focus ring around a source link was drawn around its 44-pixel tap area and crossed the lines above and below | (1) On paper the lists flow from one sheet to the next. (2) The ring hugs the words |
| 4, after the script was added | 0 problems. The button said "Searching…" with scripts on, and the search went through with scripts on and off | Phone: the home page while searching, and the home page in the dark theme | None | |
| After, with the review's fixes | 0 problems. Each report printed on 2 sheets. The script let both of two taps through. The 26 match levels and inactive marks of each theme are drawn in 1 way, by a comparison of 31 computed properties that round 3 of the review added | Phone, light: the report on a new company. Phone, dark: the mixed shortlist. Desktop, light: the address results. Desktop, dark: the report opened from a shortlist | None. The sentence of rule W4 is at full size in the summary panel, and the dot beside an inactive mark does not show | |

The last run's output:

```
$ python scripts/preview_pages.py --label after
18 page states rendered to data/screens/e1/after
datum.css is 19156 bytes
72 screenshots saved. Open data/screens/e1/after/index.html to see them all.
  labels, light: 26 match levels and inactive marks compared, drawn in 1 way
  labels, dark: 26 match levels and inactive marks compared, drawn in 1 way
  the Search button, scripts on: {'label_while_waiting': 'Searching…', 'aria_busy_while_waiting': 'true', 'taps_let_through_of_two': 2, 'label_after_the_second_tap': 'Searching…', 'searches_sent': 1, 'page_after_the_answer': 'Which company do you mean?'}
  the Search button, scripts off: {'searches_sent': 1, 'page_after_the_answer': 'Which company do you mean?'}
  printed: 12_report_federal_lien.pdf is 2 sheets of US Letter paper
  printed: 13_report_inactive_license.pdf is 2 sheets of US Letter paper
  printed: 14_report_inactive_company.pdf is 2 sheets of US Letter paper
  printed: 15_report_new_company.pdf is 2 sheets of US Letter paper
  printed: 16_report_no_flags.pdf is 2 sheets of US Letter paper
  printed: 17_report_from_shortlist.pdf is 2 sheets of US Letter paper
  printed: 18_report_possible_match.pdf is 2 sheets of US Letter paper
0 problems measured.
```

### Check 3: contrast, for the main text and the link colors in both themes

WCAG (the Web Content Accessibility Guidelines) 2.1 asks 4.5 to 1 for text at level AA, and 3 to 1 for the edge of a field and for the focus ring. The ratio runs from 1 (the same color) to 21 (black on white). `scripts/preview_pages.py` computes these from the colors in `datum.css`, and `tests/test_web_design.py` fails below the level.

| Pair | Light theme | Ratio | Dark theme | Ratio |
|---|---|---|---|---|
| Main text on the page | `#1c2b36` on `#f6f7f5` | **13.49** | `#e4e9e9` on `#131b21` | **14.2** |
| Main text on a card | `#1c2b36` on `#ffffff` | 14.5 | `#e4e9e9` on `#1d2a33` | 11.97 |
| A link on the page | `#2f5d7c` on `#f6f7f5` | **6.56** | `#8fb8d6` on `#131b21` | **8.28** |
| A link on a card | `#2f5d7c` on `#ffffff` | 7.05 | `#8fb8d6` on `#1d2a33` | 6.98 |
| Quiet text on the page | `#52606a` on `#f6f7f5` | 6.03 | `#a1aeb4` on `#131b21` | 7.65 |
| Quiet text on a card | `#52606a` on `#ffffff` | 6.48 | `#a1aeb4` on `#1d2a33` | 6.45 |
| The button's label | `#ffffff` on `#2f5d7c` | 7.05 | `#ffffff` on `#3f7399` | 5.09 |
| Text on the summary panel | `#eef1f0` on `#1c2b36` | 12.76 | `#eef1f0` on `#2a3d4b` | 9.89 |
| Quiet text on the summary panel | `#b4c0c6` on `#1c2b36` | 7.8 | `#b4c0c6` on `#2a3d4b` | 6.05 |

- ✅ Every pair is above 4.5.
- 🟡 These are the ratios of the colors in the file. I did not measure a rendered pixel, and I did not run a screen reader.
- Nothing is told by color alone: a match level is a word, the inactive mark is words, a link is underlined, and the focus ring is a 3-pixel outline.

### Check 4: the size of the style sheet

```
$ wc -c src/datum/web/static/datum.css src/datum/web/static/datum.js
   19156 src/datum/web/static/datum.css
    1709 src/datum/web/static/datum.js
$ git cat-file -s origin/main:src/datum/web/static/pico.min.css
83319
$ git cat-file -s origin/main:src/datum/web/static/datum.css
953
```

| File | `main` | This leg |
|---|---|---|
| `pico.min.css` | 83,319 bytes | removed |
| `datum.css` | 953 bytes | 19,156 bytes |
| `datum.js` | none | 1,709 bytes |
| The two font files | none | 116,732 bytes together |

A first visit now loads about 137 KB of style, script and fonts, where it loaded 84 KB. The fonts are most of that. The app sends `Cache-Control: no-store` on every answer since leg C4, so a browser fetches them again on each page. 🟡 On the Mac that takes no time I could see. On a slow phone network it may, and I did not measure it.

### Check 5: the real app, and the live searches

Started as leg C4's report describes, from this branch, with a throwaway access code made by the shell, kept in a shell variable for one command and written nowhere. A real browser typed each note into the search box once, so each note is one extraction call.

```
healthz                                  ok
home without the code:                   401
home with the code:                      200
static css without the code:             401
font with the code:                      200 font/woff2 90096
script with the code:                    200 text/javascript; charset=utf-8

--- ferguson ac boynton beach | 1.87 s | fonts loaded | h1: Which company do you mean? | cards 1 | levels ['Likely']
    first: FERGUSON AIR CONDITIONING & REFRIGERATION, INC.
    read as: the business name "Ferguson Air Conditioning", the city "Boynton Beach"
    its report: 0.1 s | flags 0 | Active with the state as of Oct 7, 2026. Florida corporation (for profit), on record since 1998. No flags found in the sources checked.
--- the pool guy off race track rd | 0.76 s | h1: Check a company | cards 0
    "That describes a business but doesn't name one. Add its name, or its street address beginn..."
--- 8586 palm pwwy | 0.77 s | h1: Companies by principal address | cards 1 | "1 active company matches."
    its report: 0.1 s | flags 0
--- v pizza orlando | 1.69 s | h1: Which company do you mean? | cards 5 | levels ['Likely', 'Likely', 'Possible', 'Possible', 'Possible'] | 2 inactive marks
    "2 companies on this list match at the level Likely. Check which one you mean before you op..."
    its report: 0.09 s | flags 0

requests to another site: []        errors and warnings in the browser's console: []
pages wider than their screen: 0    tap targets under 44 pixels: 0     (7 real pages, each at 390 and 1280 pixels, light and dark)
content-security-policy: default-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'
x-robots-tag: noindex, nofollow     cache-control: no-store     referrer-policy: no-referrer
```

| Check | Result |
|---|---|
| `ferguson ac boynton beach` puts FERGUSON AIR CONDITIONING & REFRIGERATION, INC. first (acceptance test A1) | ✅ |
| `the pool guy off race track rd` shows no company (A2) | ✅ |
| The browser refused nothing: an empty console means the new policy header lets the app's own files load | ✅ |
| No page asked for anything outside `127.0.0.1` | ✅ |
| The server's log holds 4 `POST /search` lines and no word of any note, and no access code | ✅ I searched it for "ferguson", "pool guy", "race track", "palm" and "pizza": 0 lines |

- ✅ **4 live extraction calls**, of the 5 the brief allows. The fifth was kept in reserve and not used.
- 🟡 For `8586 palm pwwy` the page shows the street "8586 palm pwwy", which is the same text as the note. That is the extracted street, which the page has shown since leg D1, and not the note itself.
- 🟡 This was the Mac's own browser, not a phone.
- The shell on this Mac sets an `ANTHROPIC_API_KEY` of its own, which was rejected on Nov 26. I unset it for the start command, so the app took the key from the secrets file. I did not test whether the shell's key works now.

---

## 3. Decisions I made and why

| # | Decision | Why | The tradeoff |
|---|---|---|---|
| 1 | Pico CSS is removed | The new design sets every element the app uses, so each of Pico's rules for them would have been overridden, and its color variables kept in step with Datum's in two themes. Its page widths are also too wide to read a report in | Decision d20 in `docs/decisions.json` still names Pico (decision 2 in section 6). Datum now owns every rule, such as how a form control looks in each browser |
| 2 | The two fonts are files in the repo | The site's look is its condensed heavy headings, and no system font is close. The brief allows fonts as "files in the repo with their license noted" | 117 KB more per first visit. Latin letters only: a letter outside that set falls back to a system font |
| 3 | **The policy header changed, and so did the test that pins it** | A font or a script from the app's own folder is refused by the old policy, `default-src 'none'; style-src 'self'; img-src 'self' data:`. The brief allows both. The new policy adds `font-src 'self'` and `script-src 'self'` and takes away `data:`, which only Pico needed | **This is not a markup change**, and the brief's rule for tests speaks only of markup. A script from the app's own folder may now run. A script written into a page, which is what markup that slipped through would be, is still refused, and so is a script from any other site |
| 4 | **The test that said no page holds a script now allows exactly one tag** | The same reason. It now fails on a second script, on code between the tags, on any `on...=` handler and on `javascript:` | Also not a markup change |
| 5 | The script only changes the label | The brief: "only to show a 'searching' state on the button". My first version also stopped a second tap from sending the note again. Round 1 of the review found that a search stopped in the browser then left the form dead until a reload, and that the block went beyond the brief | A double tap sends the note twice, as it did before this leg: two extraction calls, about $0.0008 🟡 |
| 6 | **The check of Pico's checksum became a check of the two font files' checksums** | The files that came from somewhere else are now the fonts. A replaced font file fails the test until the README says so | The third test that changed for a reason other than moved markup: it has a new name and all new assertions, because the file it read is gone |
| 7 | Three more existing tests changed, each for markup that moved | The mark beside an inactive company's name gained a class and a hidden dot, the 404 page's text now has the header and the footer, and one style sheet is loaded where two were | `tests/test_web.py`'s diff is the list. One more test lost a comment about Pico and no assertion |
| 8 | The existing width test is unchanged, and a second test covers what it cannot see | The old test refuses `width: 40rem`. It does not see `max-width: var(--measure)` or a breakpoint written `(width >= 40rem)`, which is how the new sheet is written. I did not write the sheet that way to get past the test: a variable is what a design system uses, and the range spelling lets an old browser fall back to the phone layout. But the effect is that the old test reads less of the sheet. `test_nothing_sets_a_width_wider_than_a_phone_also_not_through_a_variable` fills every variable in first, and the browser measurement checks all 72 pages | Two tests for one rule |
| 9 | A report's footer is empty | A report ends with the disclaimer as part of the document, so it prints with it. A footer that said it again 100 pixels lower looked like a mistake | The brief says a footer on every page. The disclaimer is on every page exactly once, and a test checks that |
| 10 | The footer holds the disclaimer as text, with no link | The brief says "the disclaimer link text that already exists". There is a disclaimer sentence and no disclaimer page, so there was nothing to link to. I took the reading that adds nothing | If a disclaimer page is meant, it is a new page with new wording, which is not this leg's |
| 11 | The example is "acme roofing jacksonville" | ACME is the stock name for a made-up business. A real client's name as the example would put one company on every visitor's screen | A reviewer counted 14 Florida companies whose names begin ACME ROOF, none of them in Jacksonville. Typed into the app, the example lists real companies, as any note does |
| 12 | Rule W4's sentence is the same size and color as the text around it | My first version made it smaller and quieter under an enlarged summary line. Round 1 of the review noted that "No flags found in the sources checked." then outweighed the sentence that balances it more than on `main` | The panel is a little taller |
| 13 | The caution on a Possible match has a neutral gray rule beside it, on the shortlist and on the report | It is the one box that shows for one level only, and `main` already showed that sentence for that level only. Gray says nothing about the company | |
| 14 | No template has a comment, and the reason a report's footer is empty is written here | A test fails on any word in a template that is not a tag, and a comment is words | |
| 15 | Playwright was installed with `pip install playwright`, into the project's virtual environment | The brief allows it as a development tool outside `requirements.txt`. It drove the Chrome already on the Mac, so no browser was downloaded | The environment now holds two packages (`playwright` and `greenlet`, with `pyee`) that `requirements.txt` does not list |
| 16 | The screenshots are 2x on the phone and 1x on the desktop | A phone's screen has two device pixels per CSS pixel, and text at 1x looks rougher than it is | A phone screenshot is 780 pixels wide for a 390-pixel page |

---

## 4. What I couldn't verify, and open questions for Andres

### What I couldn't verify

0. 🟡 **One commit was read by no reviewer: `cdd1357`.** It changes one comment in `tests/test_web_design.py`, for the Nit of the second fix-only check, and that check runs once. The finding that stopped this pull request is fixed (question Q73, answered on Dec 3, 2026), and the second fix-only check read the fix, so the two earlier unread commits no longer stand alone: `6beb2a2` corrected three comments and `e1d6729` added Q73, neither changes code, and the comments of `6beb2a2` were not changed again. The changes to this report, to the Human review section and to the review log row that say the pull request is no longer stopped were written after the second check, and no reviewer read them. `scripts/preview_pages.py` was not run again, because the style sheet and the templates did not change after its last run.

1. 🟡 **The app on a real phone.** Every measurement is of Chrome on the Mac at a phone's width. A thumb, the on-screen keyboard, Safari and the sign-in box on iOS are Andres's to try.
2. 🟡 **Safari and Firefox.** Only Chrome rendered these pages. The sheet uses two newer spellings, `@media (width >= 40rem)` and `text-wrap: balance`. A browser that does not know the first shows the phone layout at every width, and one that does not know the second breaks a heading's lines unevenly.
3. 🟡 **I did not look at every screenshot.** Section 2 says which ones I looked at. The measurements cover all of them, and they cannot see uneven spacing or a weak hierarchy.
4. 🟡 **A screen reader.** The pages have one `h1`, headings in order, a labelled box, a skip link and a `main` landmark, and tests check those. Nobody listened to a page.
5. 🟡 **The record table read by a screen reader on a phone.** Below 640 pixels each row is shown as a label over its value, and some browsers then stop announcing it as a table. The label still comes right before its value.
6. 🟡 **The weight of the fonts on a slow network** (check 4).
7. 🟡 **That the print layout is one or two pages on A4, or from Safari.** The seven PDFs are US Letter from Chrome.
8. 🟡 **The cost of an extraction call.** About $0.0004 is the plan's figure.
9. 🟡 **Whether the shell's own `ANTHROPIC_API_KEY` works now** (check 5).
10. 🔴 **That brass does not read as a warning color.** It is the brand's second color, at a hue of about 40 degrees, used for the focus ring and the top edge of every report's summary, the same on every report. The test refuses red and green and lets brass through, by my choice.

### Questions added to `docs/open_questions.md`

| # | The question, in short |
|---|---|
| Q70 | On the address page, should the answer come before the long sentence about how an address is compared? Answered Dec 3, 2026: the order stays as it is |
| Q71 | Decision d20 names Pico CSS, and Pico is gone. Should d20's text be brought up to date? Answered Dec 3, 2026: yes, and d20 is reworded |
| Q73 | Where should a color's name be refused in the style sheet? The finding that stopped this pull request. Answered Dec 3, 2026: in every property except a short list that never holds a color |

### The review

- **Tier:** High. The leg saves a brief under `docs/prompts/` and adds text to `src/datum/wording.py`, and `REVIEW.md` puts both in its High tier.
- **Depth:** Deep. In round 1, three `reviewer` subagents ran in parallel, each with one hunt, and a fourth checked every finding against the code. The hunts were those the Florida brief sets for a High leg of the app: (1) a sentence or a look that the data does not support, that draws a conclusion, reassures or reads as a verdict; (2) the note or a person's data reaching a page, a log or git, any way past the access code, and any request to a third party; (3) a test that cannot fail, with the saved brief read for a rule that contradicts another. A security review ran as well, because `src/` changed.
- **Rounds:** three, which is the most the rules allow, and then the fix-only check, which is not a round. That check stopped the pull request. After Andres answered, a second fix-only check read the commits that applied his answers, as he asked.
- **Findings over the rounds and the two checks:** 9 Important and 14 Nit, and none Pre-existing. Round 1 had 4 Important and 7 Nit, round 2 had 3 and 3, round 3 had 1 and 2, the first fix-only check had 1 and 1, and the second had 0 and 1. Twenty-two are fixed and one Nit is closed with a reason. **No finding is open.** The Important finding of the first check, which stopped the pull request, was fixed on Dec 3, 2026 by Andres's answer to question Q73.
- **What no reviewer read:** the commit `cdd1357`, which corrects one comment for the second fix-only check's Nit, and the changes made after that check to this report, to the Human review section and to the review log row. No code is in any of them. The second check read the three commits that applied Andres's answers, and so it read the fix for question Q73. It did not read `6beb2a2` or `e1d6729`, the two commits of the first stop, which change comments and add a question. Reviewers are told to skip leg reports, so this report's text was checked only where the Human review section repeats it.

**Round 1** (three reviewers, then a verifier, on the first four commits).

The three reviewers posted 11 findings and 3 things they were not sure of. The verifier confirmed all 11, **4 Important and 7 Nit**, and judged the 3 unsure ones not to be findings. All 11 are answered, 10 by a fix and 1 with a reason, and I changed the 3 others too.

| Finding | Tag | Answer |
|---|---|---|
| The test for verdict names read only the first class of each selector, only values that end in a semicolon, and whole words only. `.summary .flag-danger`, `color: red }` and `color: darkred` passed | Important | Fixed. Every class and id of every selector is read, a value ends at `;` or `}`, and every color CSS knows by name is refused |
| The tests for green and red read `#rrggbb` and `rgb()` with whole numbers, and refused too few other forms. A red written `#c0392bff`, `rgba(...)` or `rgb(75% 20% 20%)` passed | Important | Fixed. Any hex that is not six digits fails, and so does any color function but `rgb()` with three whole numbers |
| `theme_colors()` gave the dark theme the light theme's colors whenever the dark block was not read, and the contrast test's guard was always true. A dark color with too little contrast could go unread | Important | Fixed. With no dark block there is no "dark" answer, and the test requires each color of a pair to be set by the dark block itself |
| The test of the script did not read text between backticks, so a sentence written that way passed | Important | Fixed |
| The preview test did not tell state 12 from state 13, and had no check of the home page | Nit | Fixed |
| One assertion in `tests/test_web.py`, about `unsafe`, could not fail, because the lines above it pin the whole header | Nit | Fixed by removing it. The pin is the check |
| The brief says "every existing test passes unchanged, unless it pins markup", and it also allows a script and font files, which the old policy header refuses. It does not say which rule wins | Nit | **Closed with a reason, not fixed.** The file is the prompt as it was given, saved word for word as its own first instruction asks, so I did not edit it. Decisions 3, 4 and 6 above and the Human review section say which three tests changed for a reason other than markup |
| A comment in `datum.css` said a test checks that the two labels share one style, and none did | Nit | Fixed with a test, `test_the_two_labels_are_styled_by_one_rule_and_by_no_other` |
| The script's first line said it "does nothing else", and it also cancelled every later tap | Nit | Fixed by removing the block (decision 5) |
| After a search was stopped in the browser, the button stayed "Searching…" and the form sent nothing until a reload | Nit | Fixed by the same change |
| The README named the wrong test file for the font checksums, and a comment in `tests/test_web.py` still spoke of Pico | Nit | Fixed |

The three the verifier called "not a finding", and what I did anyway:

| What a reviewer noticed | What I did |
|---|---|
| The "·" that `main` had between a company's name and its inactive mark was gone | It is back, hidden on the screen and still read aloud and copied, so the text of the heading is `main`'s |
| Rule W4's sentence was smaller and quieter than on `main`, under an enlarged summary line | It is the size and color of the text around it (decision 12) |
| A comment said nothing in the sheet is amber, and brass is arguably amber | The comment now says what brass is used for (item 10 of "What I couldn't verify") |

The reviewers changed copies of the files and ran the tests against them. ✅ After the fixes I repeated 19 of the changes they named, and each one now fails a test:

```
a verdict class second in a selector: .summary .flag-danger                    CAUGHT
a verdict class after a comma: .note, .danger                                  CAUGHT
color: red with no semicolon                                                   CAUGHT
color: darkred                                                                 CAUGHT
color: forestgreen                                                             CAUGHT
an 8-digit red as a variable: --rule: #c0392bff                                CAUGHT
rgba() red as a variable                                                       CAUGHT
rgb() in percentages as a variable                                             CAUGHT
hsla() red in a rule                                                           CAUGHT
a six-digit red variable                                                       CAUGHT
the dark block spelled 'screen and', with a low-contrast muted                 CAUGHT
a low-contrast dark muted, block spelled as today                              CAUGHT
a dark panel written as rgb()                                                  CAUGHT
a sentence in backticks in the script                                          CAUGHT
the script blocks a tap again                                                  CAUGHT
a Possible label styled apart: .meta strong gets its own color                 CAUGHT
state 12 rendered as the license company                                       CAUGHT
state 01 rendered as a shortlist                                               CAUGHT
a level given a class of its own                                               CAUGHT
```

**The security review** read both legs' diffs for a vulnerability it was at least 80% sure of, and reported none. It examined ten candidates and dropped each: the templates still escape every value, the script has no place where a value becomes markup, `script-src 'self'` has nothing to run but the app's own file because no address of the app repeats what it was sent, the start command of leg E2 cannot listen without a code, and Uvicorn trusts a forwarded address only from this machine. Its one hardening note is about leg E2's `.dockerignore` and is fixed there. The round 1 reviewer of hunt 2 also sent requests at the app inside its own process: every new static file answers 401 without the code and 403 from another machine.

**Round 2** (one reviewer on the fix commit and on the Human review section).

**3 Important and 3 Nit.** All are fixed.

| Finding | Tag | Answer |
|---|---|---|
| The new test of the two labels could still be fooled: `.mark { border-left: ... }`, `.meta > strong { color: ... }`, `h2 small { color: ... }` and a `:has()` selector that colors only the Possible level all passed | Important | Fixed. The test now finds every rule whose selector ends in `strong`, `small` or `.mark`, allows four named ones the one property each sets, and refuses any other that touches how a label looks |
| The Human review section said two existing tests changed beyond markup. There are three: the Pico checksum test became the font test | Important | Fixed in the section, and in this report |
| The section said `main`'s sheet held four rules, and it held five. It also called `wording.py` "the one file that holds every sentence", and it holds every fixed sentence: a linked record's wording comes from the mart | Important | Fixed in the section, in the README and in this report |
| The home page's check could not tell it from the two message pages with the same heading | Nit | Fixed |
| The color tests read lower case only and did not know the system's color names, such as `ActiveText`. A class written by an expression or with no quotes was not read | Nit | Fixed. The classes are now also read from the 18 rendered pages |
| The script test refused `preventDefault` and missed `returnValue`, `onsubmit` and `return false` | Nit | Fixed |

The reviewer also noted, without counting it, that the sheet does not take every size from a variable, as a comment and the section said. Both now say that every color comes from a variable and most sizes do.

✅ I repeated 16 of round 2's changes, and each now fails a test:

```
.mark { border-left: 4px solid var(--brass); }                           CAUGHT
.mark { outline-color: var(--brass); }                                   CAUGHT
.meta strong { border-top-color: var(--brass); }                         CAUGHT
.meta > strong { color: var(--brass); }                                  CAUGHT
h2 small { color: var(--brass); }                                        CAUGHT
.meta:has(+ .caution) strong { border-color: var(--brass); }             CAUGHT
.caution + .reasons, .meta strong { color: var(--link); }                CAUGHT
--brass: HSL(0 100% 40%)                                                 CAUGHT
.mark { outline-color: RGB(200 0 0); }                                   CAUGHT
.built { color: ActiveText; }                                            CAUGHT
.built { color: AccentColor; }                                           CAUGHT
a class written by an expression: class="{{ 'danger' if ... }}"          CAUGHT
a class with no quotes: class=danger                                     CAUGHT
event.returnValue = false                                                CAUGHT
event.target.onsubmit = function () { return false; }                    CAUGHT
01_home rendered as the ask-for-more page                                CAUGHT
```

**Round 3** (one reviewer on round 2's fix commit and on the four sentences of the Human review section that changed). This is the last round the rules allow.

**1 Important and 2 Nit.** The reviewer confirmed that the four corrected sentences of the section are true.

| Finding | Tag | Answer |
|---|---|---|
| Two comments that round 2's fixes added said the test of the two labels refuses any rule that would give either label a look of its own. It cannot: `.mark { --edge: var(--brass); }`, `.meta > :first-child { border-color: ... }`, `article:first-of-type .meta > * { background: ... }` and `.mark { font-size: ...; text-transform: uppercase; }` all passed | Important | Fixed three ways. The comments now list the four things the test reads, call it a tripwire and not a proof, and name what it does not read. The test also refuses a variable set outside the `:root` blocks. And `scripts/preview_pages.py` now asks the browser how every match level and inactive mark is drawn, and reports a page or a theme where they differ |
| The system color names `background` and `field` made legitimate values fail, such as `transition: background 0.2s` | Nit | Fixed by refusing a color's name only in a property that can hold a color. **This is the fix the fix-only check then found fault with** |
| A comment said the script test refuses "any of the ways a script can" stop a form, and `event.target.remove();` passed | Nit | Fixed. The list is longer, and the comment says it is a list and not a proof |

✅ I repeated nine of round 3's changes. Six fail a test, and three that no test can see are caught by the new comparison in the browser:

```
.mark { --edge: var(--brass); }                                            pytest: CAUGHT
.meta { --edge: var(--brass); }                                            pytest: CAUGHT
.built { color: Background; }                                              pytest: CAUGHT
button { transition: background 0.2s; }  (legitimate: must pass)           pytest: passes
event.target.remove(); in the script                                       pytest: CAUGHT
button.type = button.localName; in the script                              pytest: CAUGHT
.meta > :first-child { border-color: var(--brass); }                       pytest: passes | browser: CAUGHT
.mark { font-size: var(--text-lg); text-transform: uppercase; }            pytest: passes | browser: CAUGHT
article:first-of-type .meta > * { background: var(--panel); }              pytest: passes | browser: CAUGHT
```

**The fix-only check** (one fresh reviewer on round 3's fix commit alone, as `REVIEW.md` asks when the last round leaves fixes. It may raise no new topic).

**1 Important and 1 Nit.** It judged that each of the three fixes does what its finding asked, and that one of them brought a problem of its own.

| Finding | Tag | Answer |
|---|---|---|
| The fix for the second Nit of round 3 made a guard weaker without saying so. A color's name is now refused in 14 kinds of property, and other properties can hold a color. `filter: drop-shadow(0 0 4px darkred)` and `-webkit-text-fill-color: forestgreen` failed before the fix and pass now. The second draws every match level in green, and the browser comparison misses it too, because the text's fill color is not among the 31 properties it reads. Two unchanged comments in the test file now say more than is true | Important | Not fixed at the time, and the pull request was stopped, because `REVIEW.md` says that after this check the author tries no other fix, and question Q65 says no agent applies one until Andres answers. **Fixed on Dec 3, 2026 in commit `dac3a46`, after Andres answered question Q73.** The test now refuses a color's name in every property except the seven of `NEVER_A_COLOR`, and the two comments are corrected. The second fix-only check, below, read that commit |
| The comments about the browser comparison said it compares how every label is drawn. It compares 31 computed properties, and `font-variant: small-caps` or a `transform` on a label gets past it | Nit | Fixed in commit `6beb2a2` by saying "31 computed properties" in the three comments. The rules allow a Nit of this check to be fixed, and no reviewer read that commit |

**The second fix-only check** (Dec 3, 2026: one fresh reviewer on the three commits that applied Andres's answers, `dac3a46`, `db72717` and `f5748c0`, and on nothing else. It may raise no new topic).

**0 Important and 1 Nit.** It judged that each commit does what its answer asked. It put seven broken versions of the new function `colors_by_name()` in its place, the old 14-property logic among them, and the new test failed on every one. It added `-webkit-text-fill-color: forestgreen`, a red `drop-shadow`, `transition-duration: red`, `font: 1rem Linen` and `caret-color: green` to the real sheet, one at a time, and the sheet's test failed each time, and it passed with `will-change: background` and with `grid-area: field`. It found no color name that gets past the test inside `@media`, `@keyframes`, a nested rule, a `var()` fallback, a gradient, `mask` or `border-image`. It confirmed that only d20's `decision` text changed in `docs/decisions.json`.

| Finding | Tag | Answer |
|---|---|---|
| One corrected comment said a property of `NEVER_A_COLOR` names "a property or an area". Two of the seven, `animation-name` and `font-family`, name a set of keyframes and a typeface | Nit | Fixed in commit `cdd1357`, with the words of the comment beside the list. The check runs once, so no reviewer read that commit |

What the first check's finding meant in practice, while it was open: nothing a contractor sees was affected. The style sheet holds no color written by name, in any property. It passed the stricter test as it stood before round 3's fix, and no rule of the sheet changed after that. What is weaker is the test's power to catch a FUTURE change that writes a green or a red by name in one of the properties it no longer reads.

---

## 5. Cost

| Item | Rate | Units | Cost |
|---|---|---|---|
| Snowflake | About $2 a credit | 0 credits. The leg made no call to Snowflake | $0 |
| Claude API, the extraction step | 🟡 About $0.0004 a call (the plan's figure) | 4 calls | 🟡 About $0.0016 |
| Playwright, Chrome, the two fonts | Free. The fonts are under the SIL Open Font License | | $0 |

---

## 6. Open decisions for Andres

No decision of this leg is open. Andres answered all three on Dec 3, 2026, and this is what each answer changed. The list below them is the three decisions as they were put to him, kept as history.

- **A color's name (question Q73).** His answer: refuse a color's name in every property of the style sheet, except a short list of properties whose values name a property or an area and never a color. `tests/test_web_design.py` now holds that list as `NEVER_A_COLOR`, with seven properties by their whole names: `transition`, `transition-property`, `will-change`, `grid-area`, `grid-template-areas`, `animation-name` and `font-family`. He named five of them and allowed any other that can be shown never to hold a color. I added `transition-property`, which holds the names of properties, and `animation-name`, which holds the name of a set of keyframes.
- **The address page's order (question Q70).** His answer: leave it as it is. Nothing changed.
- **Decision d20 (question Q71).** His answer: reword it. d20 now reads "Web stack: FastAPI + server-rendered Jinja templates + one style sheet of Datum's own, no JavaScript framework", and nothing else in `docs/decisions.json` changed.

The decisions as they were put to him:

1. **Where should a color's name be refused in the style sheet: in every property, or only where a color can stand (question Q73)? This is the finding that stopped the pull request, and it waits for your answer. No fix is applied until you give one.** The sheet may hold no green and no red, and a test can read the hue only of a color written as six hex digits, so the test refuses a color written by name. Until round 3 it refused a name in any value, which also failed two legitimate values, `transition: background 0.2s` and `grid-area: field`, because `background` and `field` are names of system colors. My fix narrowed the refusal to 14 kinds of property, and the fix-only check showed that a green in a property outside them, such as `-webkit-text-fill-color: forestgreen`, now passes. The choices:
   - refuse a name in every property except a short list whose values name a property or an area and never a color, such as `transition`, `will-change`, `grid-area` and `font-family`;
   - refuse it everywhere again, and accept that a value such as `transition: background` must then be written another way;
   - keep today's 14 and correct the two comments that say more.

   **My recommendation is the first**, because it reads every property a color can stand in, including ones nobody has listed, and still lets the two legitimate values through. It is a recommendation and not a working rule: under question Q65 a pull request that this check stopped waits for you.
2. **On the address page, should the answer come before the sentence that says how an address is compared (question Q70)?** Today the page shows what was read, then about ten lines of small text on the comparison, and only then "1 active company matches." and the company. On a phone the answer is a screen down. The order is the terminal's, and rule S18's test fails when the page and the terminal say their sentences in different orders, so moving it is a change to that rule and to the terminal. **My recommendation: leave it**, because the sentence says what "matches" means before the count is read, which three rounds of leg D4's review asked for, and because the page and the terminal then stay one thing.
3. **Should decision d20 in `docs/decisions.json` be reworded, now that Pico CSS is gone (question Q71)?** It reads "FastAPI + server-rendered Jinja templates + Pico CSS, no JavaScript framework". The brief for this leg let me drop Pico, and `static/README.md` records why. The decisions file is yours and I did not edit it. **My recommendation: reword it to "one style sheet of Datum's own" when you next edit that file**, so that a later run does not read d20 and put Pico back.
