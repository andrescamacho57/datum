# Leg H1: the web app becomes the one site, and its home page is the approved design

Six branches in one stack from `origin/main` at `6665935`: `leg/h1-public-site-1-design-reference`, `leg/h1-public-site-2-shared-look`, `leg/h1-public-site-3-home`, `leg/h1-public-site-4-motion`, `leg/h1-public-site-5-results-report` and `leg/h1-public-site-report` · run on Dec 17, 2026 · risk tiers **Low, Medium, Medium, Medium, Medium and Low** · status: **built, tested offline and checked in Chrome. Nothing is deployed, and the running app was not restarted.**

Until this leg Datum had two faces. The public page under `site/` said what Datum is and had no search. The web app under `src/datum/web` had the search and said nothing about Datum. On Dec 17, 2026 Andres approved a mockup of one home page that does both, `docs/design/home_direction_b.html`, in the look the mockup calls "calm". This leg builds that page into the app, at `/`, and gives every other page the same look.

The leg was built from a brief Andres pasted into the session on Dec 17, 2026. The brief is not a file in `docs/prompts/`, and its six steps and its rules are quoted in section 1.

**The short version**

- **The home page is the approved design, and its search box is the real search.** The page at `/` has the mockup's eight sections in the mockup's order. The form in its hero is `templates/_form.html`, unchanged, and it posts to `/search` as before. Every other route answers as it did.
- **Every page wears the calm look.** One style sheet holds the colors, the two typefaces, the corners and the spacing, and a shortlist and a report read as the same product as the home page. No sentence of a finding or a flag changed, and no code that matches or orders companies.
- **Nothing leaves the app.** The two new font files are copies the app serves itself, downloaded from the two Google Fonts hosts. The policy header that lets a page load files from the app alone is unchanged, word for word. The brief can be read as asking for a link to Google Fonts, and that is open decision Q120.
- **Four of the mockup's sentences were not true enough to ship, and one of its questions had no answer.** "About a minute" is gone, the second step no longer promises "the correct registered business", the registration card no longer implies that a report lists trade names, and "Do you keep what I type?" is left out because no privacy page exists.
- **Rule W4 holds on the home page.** That rule keeps eight words that judge a business off every page of the app, and "credit" is one of them. The mockup says "not a credit report". The page says "Datum looks up businesses, never a person" (open decision Q117).
- **The page moves as the mockup does, and stands still when asked.** One small script with no library does it. It does nothing for a device that asks for less motion, and the page is whole with scripts off.
- **One example name inside the mockup file is a real registered company's, and a second is a legal ending away from another's.** The mockup is committed as approved, as the brief says, and it is in a public repo. Reviewers found both names late in the review. Nothing serves the file. This is open decision Q122, and the recommendation is to swap the names in a pull request of its own.
- **The browser check earned its keep three times.** It found a label drawn apart from the others, four header links showing on a phone, and a name link 4 pixels too short for a thumb. Each was fixed in its own layer before the layer was committed.
- **Two drafts are yours:** the About Datum paragraph (Q118) and "free while Datum is in development" (Q119).
- **Cost.** No Snowflake credit, no Claude API call and no paid service. The leg made four requests to Google's font hosts and GitHub to download two font files and two license texts.

---

## 1. What I built

### The picture

```
                    docs/design/home_direction_b.html   the approved mockup (pull request 1). A reference: never served
                                   │ the calm look only
                                   ▼
 src/datum/web/static/datum.css    one style sheet: tokens (pull request 2), the home page's rules (3),
        │                          the rules for movement (4), the shortlist's and the report's parts (5)
        │
        ├── static/fonts/*.woff2   Instrument Sans and JetBrains Mono, served by the app (2)
        ├── static/datum.js        unchanged: the Search button's label while a search runs
        └── static/motion.js       new (4): the home page's movement. Off for reduced motion

 src/datum/web/site_text.py        what the site says about itself: the footer (2), the home page (3),
        │                          the typed examples (4). Nothing in it is about a company
        ▼
 templates/base.html ──▶ templates/index.html      the home page (3): hero with _form.html ─▶ POST /search (unchanged)
        │
        └──────────────▶ shortlist.html, address.html, report.html, message.html   unchanged files, new look

 src/datum/search.py, report_builder.py, report.py                                 not touched
 src/datum/wording.py                                                              one comment line (4), and no sentence
```

### The brief's six steps, and where each is

| Step of the brief | Branch | Tier, and the file that set it |
|---|---|---|
| 1. Design reference | `leg/h1-public-site-1-design-reference` | Low, `docs/design/README.md` |
| 2. Shared look | `leg/h1-public-site-2-shared-look` | Medium, `src/datum/web/app.py` |
| 3. Home page at `/` | `leg/h1-public-site-3-home` | Medium, `src/datum/web/app.py` |
| 4. Scroll motion | `leg/h1-public-site-4-motion` | Medium, `src/datum/web/app.py` |
| 5. Results and report pages | `leg/h1-public-site-5-results-report` | Medium, `src/datum/web/static/datum.css` |
| 6. Closing pull request | `leg/h1-public-site-report` | Low, `docs/legs/h1-public-site.md` |

No layer touches a High path. `src/datum/report.py` and the report's template are unchanged, and in `src/datum/wording.py` one comment line changed and no sentence (pull request 4). A comment is Low tier in `REVIEW.md`, and pull request 5 changes styles only, so nothing here decides what a report shows or how a finding is worded.

### The size of each pull request

`git diff --shortstat <the branch below>...<the branch> -- . ':(exclude)tests/fixtures' ':(exclude)docs/legs'`, with the two line counts added together. The hard stop is 1,000 changed lines or 20 files.

| Pull request | Files | Lines added | Lines removed | Changed lines |
|---|---|---|---|---|
| 1, the design reference | 3 | 415 | 0 | 415 |
| 2, the shared look | 15 | 183 | 97 | 280 |
| 3, the home page | 10 | 465 | 15 | 480 |
| 4, the motion | 11 | 220 | 15 | 235 |
| 5, the shortlist and report | 1 | 15 | 12 | 27 |
| 6, this report | 3 | measured when it opens | measured when it opens | under the stop: the leg report does not count |

Pull request 3 is over the target of about 400 changed lines of logic and under the hard stop. Its lines are the page's template, its words and its style rules, which belong together. The two font files of pull request 2 are binary and add no lines.

### Pull request 1: the design reference

The mockup, byte for byte as Andres approved it, a README that says which of its three looks is built and what the app leaves out, and row Q122 of `docs/open_questions.md`, about the example names inside the mockup.

### Pull request 2: the shared look

- `datum.css` takes its tokens from the mockup's calm look. A token is a named value that every rule reads: `--paper` is `#fbfaf5`, `--ink` is `#2e2f2c`, `--teal` is `#3f8f8a`, the corner is 10 pixels and the button is a pill.
- The typefaces are Instrument Sans and JetBrains Mono. Archivo and Public Sans, their files and their licenses are removed.
- The footer of every page but a report gains the year, the place and hello@datumriskservices.com, held in the new `datum.web.site_text`.
- The dark theme, which the mockup does not have, is the same look turned over.

### Pull request 3: the home page

The eight sections, in `templates/index.html`, with every word in `site_text.py`. The table says where each sentence came from and what was checked.

| Section | Source of the words | Checked against | Changed from the mockup |
|---|---|---|---|
| Hero | Mockup | Decision d3 (Florida, commercial clients) | The two buttons that filled the box are left out |
| What Datum checks | Mockup and `site/index.html` | `docs/PROJECT_CONTEXT.md`, "Version one sources"; `wording.NOT_CHECKED_ALWAYS` | Trade names: Datum reads them to find a company. "Consumer credit reports" reads "never a person" (Q117) |
| How it works | Mockup | `wording.SEARCH_HINT`; decisions d32 and d36 | "About a minute" is gone. Step 2 says a shortlist of five at most |
| Who it's for | Mockup and `site/index.html` | `docs/PROJECT_CONTEXT.md` sections 1 and 3; decision d16; rule 2 of `CLAUDE.md` | "Not a credit report" reads "no rating of a business" (Q117) |
| About Datum | Mockup, a draft | `docs/PROJECT_CONTEXT.md` section 2; `site/README.md` | "Credit risk" reads "small-business risk" (Q118) |
| Common questions | Mockup | Version one sources; a report's two lists of sources | Three of four questions. The answer about cost is a draft (Q119) |
| Help shape Datum | `site/index.html` | Decision d35 | None. The survey link is the public page's |
| Closing | Mockup and `site/index.html` | The status line of `docs/PROJECT_CONTEXT.md` | "Datum is in development." added, from the public page |

### Pull request 4: the motion

`static/motion.js`, 91 lines with its comments, and the style rules it drives. The script sets a class and four numbers, and the style sheet turns them into movement. Every rule that moves something starts with `.motion`, the class only the script sets.

### Pull request 5: the shortlist and the report

Eight rules of `datum.css` change and two are added, one of them for paper. No template changed.

### Files

| File | Pull request | What changed |
|---|---|---|
| `docs/design/home_direction_b.html`, `docs/design/README.md` | 1 | New: the mockup and what is used of it |
| `src/datum/web/static/datum.css` | 2, 3, 4, 5 | The tokens, the home page's rules, the rules for movement, the shortlist's and report's parts |
| `src/datum/web/static/fonts/` | 2 | Instrument Sans and JetBrains Mono with their licenses in, Archivo and Public Sans out |
| `src/datum/web/static/README.md` | 2, 4 | Where each file came from, and what is not the mockup's |
| `src/datum/web/site_text.py` | 2, 3, 4 | New: the footer, the home page's words, the typed examples |
| `src/datum/web/templates/base.html` | 2, 3 | The footer's three lines, and the blocks the home page's header fills |
| `src/datum/web/templates/index.html` | 3, 4 | The home page, and the tag that loads `motion.js` |
| `src/datum/web/static/motion.js` | 4 | New: the movement |
| `src/datum/web/app.py` | 2, 3, 4 | The templates get `site_text` as `s`, the home page gets `home=True`, and comments. No route, header or gate changed |
| `src/datum/web/static/datum.js`, `src/datum/wording.py` | 4 | One comment each: `datum.js` is no longer "the app's one script". No code and no sentence changed |
| `scripts/preview_pages.py` | 2, 3, 4 | A contrast pair for the search box, the home state's description, and stills taken with less motion asked for |
| `tests/test_web.py`, `tests/test_web_design.py`, `tests/test_preview_pages.py` | 2, 3, 4 | Five new tests, and the assertions that pinned the old fonts, footer, heading and script count |
| `docs/open_questions.md` | 1, 2, 3 | Rows Q117 to Q122: Q122 in pull request 1, Q120 in 2, and Q117, Q118, Q119 and Q121 in 3 |

Not changed: `site/`, `src/datum/web/serve.py`, the Dockerfile, the hosting guide, every template but two, `src/datum/search.py`, `src/datum/report_builder.py` and `src/datum/report.py`.

---

## 2. Checks

Every command was run on Dec 17, 2026, from a worktree at the tip of the stack, with the `.venv` of the main checkout. Check 3 and check 4 start the Google Chrome on this Mac through Playwright, a library that drives a real browser. Playwright is a development tool and is not in `requirements.txt`.

### Check 1: the offline tests and the lint

```
$ pytest -q
963 passed in 10.14s
$ ruff check src tests scripts
All checks passed!
```

`origin/main` at `6665935` has 958 tests. The leg adds five: the site's own words, the home page's sections, the home page's claims, the motion script, and the home page's route with its form.

### Check 2: the brief's test, word for word

The brief asks that "`/` returns 200 and contains the search form". `tests/test_web.py::test_the_home_page_answers_200_holds_the_search_form_and_its_form_reaches_the_search` asserts a 200, exactly one `<form method="post" action="/search">`, the field named `note` with its label, and that a POST of that field reaches the shortlist. It is among the 963.

### Check 3: every page state in Chrome, at 390 and 1,280 pixels, light and dark

`python scripts/preview_pages.py --out <a scratch folder>` draws the 18 page states the app can show, from the invented fixture companies, and measures each.

```
18 page states rendered
datum.css is 33360 bytes
  contrast, light: main text on the page: #2e2f2c on #fbfaf5 = 12.89:1 (AA)
  contrast, light: main text on a card: #2e2f2c on #fdfcf8 = 13.12:1 (AA)
  contrast, light: text in the search box: #2e2f2c on #ffffff = 13.47:1 (AA)
  contrast, light: quiet text on the page: #6a6c66 on #fbfaf5 = 5.09:1 (AA)
  contrast, light: quiet text on a card: #6a6c66 on #fdfcf8 = 5.18:1 (AA)
  contrast, light: a link on the page: #286a76 on #fbfaf5 = 5.89:1 (AA)
  contrast, light: a link on a card: #286a76 on #fdfcf8 = 5.99:1 (AA)
  contrast, light: the button's label: #fbfaf5 on #2e2f2c = 12.89:1 (AA)
  contrast, light: text on the summary panel: #fbfaf5 on #2e2f2c = 12.89:1 (AA)
  contrast, light: quiet text on the summary panel: #c9cac3 on #2e2f2c = 8.16:1 (AA)
  contrast, light: a link on the summary panel: #a9d6d2 on #2e2f2c = 8.49:1 (AA)
  contrast, dark: main text on the page: #ecebe4 on #1b1c1a = 14.31:1 (AA)
  contrast, dark: main text on a card: #ecebe4 on #252623 = 12.73:1 (AA)
  contrast, dark: text in the search box: #ecebe4 on #2b2c29 = 11.75:1 (AA)
  contrast, dark: quiet text on the page: #a9aba3 on #1b1c1a = 7.36:1 (AA)
  contrast, dark: quiet text on a card: #a9aba3 on #252623 = 6.55:1 (AA)
  contrast, dark: a link on the page: #8fcfd0 on #1b1c1a = 9.78:1 (AA)
  contrast, dark: a link on a card: #8fcfd0 on #252623 = 8.7:1 (AA)
  contrast, dark: the button's label: #1b1c1a on #ecebe4 = 14.31:1 (AA)
  contrast, dark: text on the summary panel: #f3f2ec on #33352f = 11.07:1 (AA)
  contrast, dark: quiet text on the summary panel: #bfc1b9 on #33352f = 6.83:1 (AA)
  contrast, dark: a link on the summary panel: #a9d6d2 on #33352f = 7.83:1 (AA)
72 screenshots saved.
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

"0 problems" means four things on every one of the 72 pictures: no page is wider than its screen, no link or button on a phone is under 44 pixels, no page asked for an address outside the app, and every match level and inactive mark is drawn the same way. The script found three real problems on the way, one in each of three layers, and each was fixed in its layer:

| Layer | What the first run measured | The fix |
|---|---|---|
| 2, the shared look | The labels on a shortlist were drawn in 2 ways: the mark inside a heading took the heading's letter spacing | The one rule for both labels sets its own letter spacing |
| 3, the home page | A tap target of 43 by 163 pixels, the link "Contact": the header's section links showed on a phone | The rule that hides them was weaker than the rule that draws them, and now names the header |
| 5, the shortlist and report | 24 tap targets of 40 pixels: a company's name, set smaller, made its link shorter | The link's padding grew from 0.55rem to 0.7rem |

Since the review the script photographs with less motion asked for, so the home page's lower sections are not faded out in a still picture. Its measurements are the same either way.

### Check 4: the served app in Chrome, with its real headers

A scratch script built the app with `create_app` and the fixture companies, served it with uvicorn on `127.0.0.1`, and drove it in Chrome with the access code. Unlike check 3, the pages here arrive with the app's own headers, the policy header included. Each line is one run of the home page.

```
motion_390 {"status": 200, "motion_class": true, "progress_lines": 1, "placeholder": ["a", "acme roofing j"], "vars_at_bottom": ["1.0000", "1.0000", "1.000"], "reveal_total_and_in": [26, 26], "hidden_text": 1, "overflow": 0, "sections": 8, "after_search": "Which company do you mean?", "errors": [], "outside_requests": []}
motion_1280 {"status": 200, "motion_class": true, "progress_lines": 1, "placeholder": ["a", "acme roofing j"], "vars_at_bottom": ["1.0000", "1.0000", "1.000"], "reveal_total_and_in": [26, 26], "hidden_text": 1, "overflow": 0, "sections": 8, "after_search": "Which company do you mean?", "errors": [], "outside_requests": []}
reduced_390 {"status": 200, "motion_class": false, "progress_lines": 0, "placeholder": [null, null], "vars_at_bottom": ["", "", ""], "reveal_total_and_in": [0, 0], "hidden_text": 0, "overflow": 0, "sections": 8, "after_search": "Which company do you mean?", "errors": [], "outside_requests": []}
reduced_1280 {"status": 200, "motion_class": false, "progress_lines": 0, "placeholder": [null, null], "vars_at_bottom": ["", "", ""], "reveal_total_and_in": [0, 0], "hidden_text": 0, "overflow": 0, "sections": 8, "after_search": "Which company do you mean?", "errors": [], "outside_requests": []}
noscript_390 {"status": 200, "hidden_text": 0, "overflow": 0, "sections": 8, "after_search": "Which company do you mean?", "errors": [], "outside_requests": []}
noscript_1280 {"status": 200, "hidden_text": 0, "overflow": 0, "sections": 8, "after_search": "Which company do you mean?", "errors": [], "outside_requests": []}
reduced_turned_on_later_390 {"placeholder_before": "acme roof", "p_before": "0.5000", "placeholder_after_twice": [null, null], "p_after_scroll": "0.5000", "span_position": "0px 0px", "h1_transform_opacity": ["none", "1"], "progress_display": "none", "hidden_text": 0}
```

How to read it:

- `errors` is the browser's console, where a script or style the policy header refused would show. It is empty in every run.
- `outside_requests` is every request to anything but the app. It is empty in every run.
- `after_search` is the heading of the page a search from the hero reached: the shortlist, in all six runs that searched.
- With motion on, all 26 pieces that fade in were shown after a scroll to the bottom. The one element of `hidden_text` is the hero's heading, which the parallax fades to half once the page is scrolled past it.
- With less motion asked for, the script set no class, no line and no placeholder. With scripts off no text was hidden.
- In the last run the setting was turned on after the page had loaded and the typing had started. The placeholder went away and stayed away, the number `--p` stopped at 0.5 through a further scroll, and the heading stood still.

### Check 5: each new test can fail

| Test | What was planted | Result |
|---|---|---|
| The motion script's test | A sixth rule that moves by one of the script's numbers, with no answer in the reduced-motion block | Failed: 9 rules where 8 are pinned |
| The motion script's test | The reviewer's rule that moves by an animation, with no answer in the block | Passed before the last fix, failed after it |
| The contrast test | The reviewer set the search box's color to the ink's, in memory | The new pair failed at 1.0 to 1, where every check passed before the pair was added |
| The browser check | Not planted: its first runs on layers 2, 3 and 5 | Failed three times, as check 3 shows |

The planted rules were put into the style sheet, the test was run, and the file was put back from a copy. No reviewer was reading the worktree at the time.

### Check 6: the access lock, the headers and `site/` are untouched

```
$ git diff origin/main...leg/h1-public-site-5-results-report --stat -- site .github Dockerfile docs/hosting_cloudflare_tunnel.md src/datum/web/serve.py
(no output)
$ git diff origin/main...leg/h1-public-site-5-results-report -- src/datum/web/app.py | grep -c "^[-+].*\(SECURITY_HEADERS\|Content-Security-Policy\": \|open_paths\|compare_digest\)"
0
```

The test that pins the policy header word for word, and the one that asks every address for a 401 without the code, are unchanged and pass.

---

## 3. Decisions I made and why

1. **The fonts are served by the app.** The brief says "Fonts come from the same two Google Fonts hosts site/ already uses". The app has loaded nothing from another site since leg E1, and its policy header and two tests hold that. So the files were downloaded from those hosts and are served from `static/fonts`, as leg E1 did. A link would have meant loosening the header on every page, a report included. This is open decision Q120.
2. **Rule W4 holds on the home page.** A test reads every page state for the eight banned words. The page says what Datum is not without them (Q117).
3. **The site's own words have a module of their own, `datum.web.site_text`.** `wording.py` holds every sentence about a company, and a reviewer of a report's words reads that file alone. Keeping the home page's copy out of it keeps this leg off the file that words a finding. One comment line of `wording.py` changed, and no sentence.
4. **The sections follow the brief's list where it differs from the mockup.** The brief says "in the mockup's order" and then lists "Help shape Datum" seventh, where the mockup has it fourth. The list is the more exact instruction.
5. **The home page's section links are in the home page's header only.** A shortlist and a report keep the one button, "New search". A report is not the place for links about Datum.
6. **The two buttons under the mockup's search box are left out.** They fill the box by script, so they do nothing with scripts off, and filling the box means a script that writes to the field the note is typed in. The app's own hint and example stand under the box.
7. **A card does not lift under a pointer.** The brief names five kinds of movement and that is not one of them. A card that lifts also looks like something to tap, and it is not.
8. **The dark theme was kept.** The mockup is light only. The app has had a dark theme since leg E1, tests require it, and dropping it would have been a change nobody asked for.
9. **The no-green rule was kept, and three of the mockup's colors moved to fit it** (Q121).
10. **No test for pull request 5.** It adds no logic, and a test of a style rule's text would only repeat the rule.
11. **The mockup was committed as it is,** with its example names, as the brief says. The review then found that one of the names is a registered company's and a second is a legal ending away from another's. The brief's instruction was followed, both facts are written into row Q122, and the recommendation there is to swap all three shortlist names and the misspelled search.

---

## 4. What I couldn't verify

### Not verified

1. **No person has looked at the pages.** An agent built them and judged them from screenshots, at 390 and 1,280 pixels, in the light and the dark theme. Nobody compared the built home page with the mockup side by side, pixel for pixel.
2. **Only Chrome was used.** Every browser check ran in the Google Chrome on this Mac, driven by Playwright. Safari on an iPhone was not tried, and three things the page uses can differ there: the blurred glass of the search box (`backdrop-filter`), the two-teal heading (`background-clip: text`) and the media query spelled `width >= 40rem`.
3. **Nothing was deployed and the running app was not restarted.** The app at app.datumriskservices.com still runs commit `fb2a02c`. The new pages were never opened through the Cloudflare Tunnel or behind Cloudflare Access.
4. **The home page is not public.** The brief calls the app "the one public site". The access lock was left alone, as the brief says, so every page still needs the access code and still tells search engines to stay out (question Q92 is open).
5. **The claims were checked by the agent that wrote them.** Each sentence of `src/datum/web/site_text.py` names the decision or file that supports it. Two are drafts: the About paragraph (Q118) and "free while Datum is in development" (Q119).
6. **A terms-of-use or FCRA flag, repeated from the description of pull request 3.** The home page says "Datum looks up businesses, never a person" and "never an owner's personal finances", where the mockup says "consumer credit reports". Both wordings stand near the FCRA (Fair Credit Reporting Act). This is flagged and not decided (Q117).
7. **The survey link was not opened.** Its address was copied from `site/index.html`, and since the review a test holds that the two files give the same address. No request was made to Google.
8. **The fonts' weight ranges are declared, not read from the files.** The style sheet says Instrument Sans holds weights 400 to 600 and JetBrains Mono 400 to 500, which is what the mockup asks Google Fonts for. No font tool was installed to read the files. The pages drew at every weight in Chrome.
9. **The dark theme is this leg's own.** The mockup is light only. The dark colors pass the contrast tests, and nobody approved how they look.
10. **The sections are in the brief's order, not the mockup's.** Counting the hero as the first section and leaving out the mockup's example shortlist section, which the page does not build, the brief lists "Help shape Datum" seventh, and the mockup has it fourth. The two disagree, and the brief's list was followed.
10a. **What the home page leaves out of the mockup:** the example shortlist and report cards, the section "Type a name, get a shortlist of five" that held them, the two buttons that filled the search box, the lift of a card under a pointer, the fourth question, and the words "Terms" and "Privacy". The terms of use and the privacy policy are not built.
11. **Colors that have no counterpart in the mockup:** the button under a pointer (`#151614`), and quiet text (`#C9CAC3`) and a link (`#A9D6D2`) on a report's summary panel. Nobody approved them.
11a. **Colors that differ from the mockup:** a link (`#286A76` for `#2F7F8C`), a field's border (`#84867E` for `#E6E3D8`), the lower sky (`#D2E3E0` for `#CFE3DF`), the chip (`#DDE9E6` for `#DCEBE6`) and the heading's light teal (`#4F9690` for `#6AA89C`). The landscape keeps a weak sage, inside the unchanged test (Q121).
12. **The public page under `site/` was not touched, and three of its sentences are not true of the app.** It says Datum checks "the trade names it files under", and a report lists trade names under "Not checked". It says "whether the company holds a Florida contractor license", and a report shows a license only when it is inactive. It says Datum "matches the name you have to the correct registered business", and the app shows a list to pick from. The home page says none of the three. All three were so before the leg, and correcting `site/` is a follow-up.
13. **The home page names two real companies, Home Depot and Lowe's,** as the gift cards of decision d35, in the public page's words. It names no company as the subject of a finding.
14. **Pull request 5 adds no test.** It changes eight style rules, adds two and adds no logic. The existing tests and the browser check are what hold it.
15. **The test of `motion.js` is a list, not a proof.** It refuses the ordinary ways of reading a field, sending a request or stopping a form, and pins every piece of text in the code. Reduced motion, at load and turned on later, was checked by Chrome's emulation of the setting, not on a device with the setting on. A resize leaves the two decorative lines as they were until the next scroll.
16. **No screen reader was used.** The typed placeholder changes many times a second, and nobody heard what a screen reader does with it. The search box keeps its real label.
17. **The home page on paper was not looked at.** Each report still prints on 2 sheets.
18. **`scripts/preview_pages.py` still writes to `data/screens/e1/` by default.** The folder's name is leg E1's. This leg's runs wrote to a scratch folder with `--out`.
19. **Commits and sentences no reviewer read.** The last commit of pull request 1 changes row Q122 and one sentence of `docs/design/README.md`, after its fix-only check, and three sentences of its description changed with it. The last commit of pull request 4 changes two lines of the motion test, after its fix-only check. One sentence of pull request 3's description, the recommendation of decision 1, changed after its fix-only check. On the closing branch, no reviewer read the last two commits. One writes the closing pull request's own last-round result and its size into its own row of `docs/review_log.csv` and into row 6 of the review table of this report, and touches no other row. The other replaces each branch name in `docs/review_log.csv` with its pull request's number.
20. **The security pass's two notes about the mockup file, not acted on.** `docs/design/home_direction_b.html` holds three example company names beside match levels and a status, marked "Example data", a separate lien card that names no company, and one typed example close to a real company's name. The review of pull request 1 looked the three names up in the local copy of the register. One matches nothing. ACME ROOFING CO is the exact name of a registered company, inactive and in Bradenton, which the mockup shows with the city Orange Park. ACME ROOFING & SHEET METAL INC is a legal ending away from a registered company that is active and in Dothan, Alabama, which the mockup shows with the city Jacksonville. Opened in a browser it asks Google Fonts for its fonts. The brief says to commit it as it is, the repo is public, and nothing serves the file. Whether to swap those names for plainly made-up ones is Andres's call, and it is open decision Q122, which travels with pull request 1.
21. **Typed examples.** "acme roofing jacksonville" and "acme plumbing saint augustine" are made up. A reviewer found companies named ACME PLUMBING and ACME ROOFING in the state's license file, none in those two cities, and did not search the zipped company file.
22. **A layer's comment that is true only once the stack is merged.** Between pull requests 3 and 5 a comment in `datum.css` says no rule reads JetBrains Mono yet, which pull request 3 makes untrue and pull request 5 corrects.
23. **The first security pass read the stack before the review's fixes.** It ran when round 1 began, and the fixes that followed changed `motion.js`, the style sheet, `site_text.py` and the tests. A second pass read `git diff f00db39 leg/h1-public-site-5-results-report`, which is everything that changed after the first, and found nothing. It ran before the last two commits of pull request 1, which change one row of `docs/open_questions.md` and one sentence of a README.

### The review

Every pull request was reviewed against the branch below it by the `reviewer` subagent, in a fresh context each time, before any branch was pushed. Pull request 1 is Low tier and had a Quick review. Pull requests 2 to 5 are Medium and had a Standard review of one reviewer. A security pass read `git diff origin/main...leg/h1-public-site-5-results-report` when round 1 began, and a second one read everything that changed after it.

| Pull request | Rounds | Important | Nit | The fix-only check |
|---|---|---|---|---|
| 1, the design reference | 3 | 1 | 7 | Ran once, on the fix of round 3: 3 Nit, all in row Q122 or the description. Fixed in a last commit that no reviewer read |
| 2, the shared look | 3 | 2 | 6 | Ran once, on the README fix after round 3: 0 findings |
| 3, the home page | 3 | 5 | 9 | Ran once: 1 Nit, in a sentence of the description. Fixed, and no reviewer read that fix |
| 4, the motion | 3 | 2 | 8 | Ran once: 2 Nits, in the test. Fixed in a last commit that no reviewer read |
| 5, the shortlist and report | 3 | 1 | 4 | Not needed: round 3 found nothing |
| 6, this report | 3 | 5 | 5 | Ran once, on the fix of round 3: 0 findings |

Every Important finding was fixed. None was closed with a reason.

**The Important findings, and what each changed**

| Pull request, round | Finding | Fix |
|---|---|---|
| 1, round 1 | The README said the mockup opens on the bold look. Its script switches to calm before the page is drawn | The README says so |
| 2, round 1 | The search box took a color of its own, and nothing measured the contrast of text typed into it | A new pair in `scripts/preview_pages.py`, which the contrast test reads in both themes |
| 2, round 1 | The description and the README claimed a closer match with the mockup than the diff had: three colors and one corner | The search box takes the mockup's 14-pixel corner, and the files name what is not the mockup's |
| 3, round 1 | "Whether the company holds a Florida contractor license" is not true: a report shows a license only when it is inactive | The card and the third step say so |
| 3, round 1 | "Five at most" is not true of an address search, or of a name search with more than five Strong companies | The second step names no number |
| 3, round 1 | The description said the sections follow the mockup's order, and undercounted the sentences that changed | It names the brief's order, and points here for the full list |
| 3, round 1 | The "Not verified" list claimed a test that did not exist, and named one untrue sentence on the public page where there are three | The test was written, and the list names all three |
| 3, round 2 | "The active companies registered there" is not true: the comparison is loose, a crowded address lists nobody, and "registered" names the wrong address | "Whose principal address matches, unless too many companies match to list them" |
| 4, round 1 | Less motion asked for while the page is open left the typing and two movements running | The script asks again before each number and each letter, and the style sheet stills the heading |
| 4, round 1 | The files said the script "never touches the form". It writes the search box's placeholder | They say it never stops the form or changes what it sends |
| 5, round 1 | The description said a row's label changed everywhere. It changed on a phone only | The description says so |

Nine of the eleven were sentences, on the home page, in a README or in a description, that said something the code or the mockup does not bear out. The other two were gaps in code and tests: the unmeasured search box, and the motion that kept running. Two of the nine were sentences the leg itself had written to replace an untrue one: "five at most", and then "registered there". A claim was only right once it used the app's own words for the thing.

**The security pass** reported no finding in the served app: the access gate, the headers, the policy header and the routes are unchanged, no template output is unescaped, `motion.js` reads no field and sends nothing, the two font files match their checksums, and no test lost a security assertion. It reported two Low notes about the mockup file, which are item 20 of the list above. It read the stack before the review's fixes. A second pass read everything that changed after it and found nothing (item 23).

**Sentences of a description changed after a pull request's last round** were given to its fix-only check, before and after. The counts in the table include what each fix-only check found, and the rounds do not count the check.

---

## 5. Credits used

| What | Used |
|---|---|
| Snowflake credits | 0 |
| Claude API calls by the app or a script | 0 |
| Paid services | 0 |
| Requests to outside hosts | 5: one style sheet from fonts.googleapis.com, two font files from fonts.gstatic.com and two license texts from raw.githubusercontent.com |

The review ran 24 subagents on the plan this session runs under: 22 runs of the `reviewer` subagent and two security passes. The 22 are one fewer than the table's rounds and checks add up to, because one run read round 3 of pull requests 4 and 5 together. They include this report's three rounds and its fix-only check.

---

## 6. Open decisions for Andres

Each has its row in `docs/open_questions.md`, with the recommendation as its working rule.

| Question | The decision | Recommendation |
|---|---|---|
| Q118 | Is the About Datum paragraph the one you want? | Read it before launch. It is a draft |
| Q119 | Is "free while Datum is in development" the answer to "What does it cost?" | Keep it for now. It is a draft |
| Q117 | May the home page say "credit" where it says what Datum is not? | Keep rule W4 on every page |
| Q120 | Fonts served by the app, or linked from Google Fonts? | Keep the copies |
| Q121 | Does the hero's landscape keep its sage hill? | Keep it, inside the unchanged test |
| Q122 | Two example names in the mockup file are a registered company's, or a legal ending away from one. Should they be swapped? | Swap the three shortlist names and the misspelled search, in a pull request of its own. Until you decide, the file stays as approved |

One more thing is yours and has no row, because it is not a decision about this leg's code: when the app is restarted on these pages.

## Follow-ups

- Restart the app on `main` once the stack has merged, and open the home page on an iPhone in Safari.
- Correct the three sentences of `site/index.html` that are not true of the app (item 12).
- Write the terms of use and the privacy policy, then add them to the footer and bring back the question "Do you keep what I type?".
- Decide which pages search engines may index once the app is public (Q92).
