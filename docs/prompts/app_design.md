Run unattended. Never ask a question or wait for approval. When something is unclear, take the reading that shows a contractor less and claims less, write the assumption in the leg report, and keep going.

Read first: CLAUDE.md, REVIEW.md, docs/review_process.md, section 3 of docs/prompts/florida_master.md (its rules for git, writing, safety, when to stop, review before the pull request, the Human review section and the leg report all apply here), working rules W1 to W10 and S8 to S16 in that brief, docs/legs/c4-web-app.md, docs/legs/d2-report-summary.md, src/datum/wording.py and everything under src/datum/web/.

First commit of leg E1: save this whole prompt, word for word, as docs/prompts/app_design.md, because REVIEW.md says a brief for an unattended agent lives in docs/prompts/ and is reviewed. Set each leg's risk tier from the table in REVIEW.md.

WHY. Andres opened the app and the pages are plain Pico CSS defaults. He wants to open Datum on his computer and on his phone and be proud of how it looks and feels. Nobody else sees it yet. Two legs, stacked: leg/e1-app-design from origin/main, then leg/e2-ready-to-host from leg/e1-app-design. One pull request per leg, each targeting main. Never merge.

LEG E1. THE APP'S LOOK AND FEEL

Hard limits.
- Change no existing sentence in src/datum/wording.py, and no fact, caveat, citation, match level or count on any page. Layout, order within a section, type, spacing and color may change. The summary stays first on a report (rule S9), and the two sentences of rule W4 stay where they are.
- A new piece of interface text (a button, a nav label, a loading line) goes in src/datum/wording.py, passes the banned-words test of rule W4, and is listed in the leg report in one table.
- No visual verdict. Never a green tick, a red alarm, a traffic light, a shield, a score, a gauge or a star on a company or a report. One exception (question Q129, answered by Andres on Dec 17, 2026: check marks only inside closed dropdowns and only for exact matches): a check mark (✓) may stand only inside a closed "How we matched these" fold, and only before one of the lines that say a typed part agrees with a record, which are these constants of src/datum/wording.py and no others: EVIDENCE_EXACT_NAME, EVIDENCE_CITY_MATCHES, EVIDENCE_CITY_IN_NAME, EVIDENCE_TRADE_NAME, EVIDENCE_TRADE_PLACE_COUNTY and EVIDENCE_TRADE_PLACE_CITY on a shortlist, and MATCHED_HOUSE, MATCHED_STREET and MATCHED_CITY on an address result and a report. It is drawn in the muted text color, never green, and hidden from a screen reader. A similar name, a score and every other line get none, and a run adds no line to that list. Whether a city that only begins with the city typed, and a trade name that holds every typed word among others, are exact matches is question Q130 in docs/open_questions.md. A flag is shown as a neutral record card. "Inactive with the state" may be a plain outlined label. Match levels (Strong, Likely, Possible) keep one neutral style and differ by their word, never by green or red.
- Server-rendered Jinja templates stay. No JavaScript framework, no build step, no third-party request of any kind: fonts, icons and CSS are files in the repo with their license noted, or system fonts. Every page works with JavaScript off. A few lines of plain JavaScript are allowed only to show a "searching" state on the button.
- Rule W8 holds: the access code, the three no-index signals, and listening on 127.0.0.1. The note is never stored, logged or shown back (rule W6).
- No new Python package unless the leg report gives the reason. Playwright may be installed as a development tool only, outside requirements.txt.

What to design.
- One small design system in src/datum/web/static/datum.css: named CSS variables for color, type scale, spacing, radius and shadow, with a light and a dark theme through prefers-color-scheme. Keep pico.min.css only if it still earns its place, and say which way you went and why. Read the public page https://datumriskservices.com once, read only, and match its colors and typeface feel so the app and the site look like one product. If it cannot be fetched, choose a calm, trustworthy palette (deep ink, warm paper, one accent) and say so.
- A header with the Datum name and a way back to search on every page, and a quiet footer with the disclaimer link text that already exists.
- Home: one large, friendly search box that is the obvious first thing, with the existing prompt wording and one example under it.
- Shortlist and address results: cards a thumb can tap (at least 44 pixels high), the company name first, city and match level beside it, the reasons readable in one glance, the existing tie and order sentences kept.
- Report: the summary as a clear panel at the top, flags as record cards with the source link easy to tap, the record table readable at 390 pixels without sideways scrolling, "checked" and "not checked" as two clear lists, a print stylesheet so the report prints cleanly on one or two pages.
- Message, empty, error and 404 pages in the same style.
- Accessibility: WCAG 2.1 AA contrast in both themes, visible keyboard focus, real headings in order, labels on the form, nothing conveyed by color alone.

Build, break, fix.
- Write scripts/preview_pages.py. It renders every page state from the existing fakes and fixtures (no API call, no database): home, shortlist with a tie, shortlist in rank order with the rule S12 sentence, address results, address with only inactive companies, too many at one address, ask-for-more, search unavailable, 404, and reports for a federal lien flag, an inactive license, an inactive company, a new company and no flags. It saves a screenshot of each at 390 and at 1280 pixels wide, light and dark, under data/screens/e1/, which git ignores.
- Do at least three rounds: take the screenshots, look at each one, write down what is wrong (overflow, cramped or uneven spacing, weak hierarchy, low contrast, a tap target under 44 pixels, anything that reads as a verdict), fix it, and shoot again. Put the list of problems found and fixed per round in the leg report.
- Then start the real app as docs/legs/c4-web-app.md describes, with a throwaway APP_ACCESS_CODE on the command line only, and run at most 5 live searches to check the real pages, including "ferguson ac boynton beach" and "the pool guy off race track rd". Make no other live extraction call.
- Tests: every existing test passes unchanged, unless it pins markup that the redesign moved, in which case change only the markup it reads and say so. Add a test that every page state in the preview script renders without error and holds no banned word, a test that no template or stylesheet references an address outside the app, and a test that no template uses a class or color name from a verdict list you define (success, danger, safe, risky, green, red).

Done when the leg report holds: the before and after screenshots' file names, the problems found and fixed in each round, the table of new interface text, the contrast ratios of the main text and link colors in both themes, the CSS file size, `pytest` and `ruff check src tests` passing with Postgres stopped, and the number of live calls made.

LEG E2. READY TO HOST, WITHOUT HOSTING

Create no account, no hosted database and nothing with a bill. That is a stop condition.
- Make the app runnable from one container: a Dockerfile, a .dockerignore that keeps data/, .env and every secret out, and settings read from environment variables (database address, access code, listen address). The app still refuses to start with no access code. Build the image locally if Docker is installed, and otherwise mark that check 🟡.
- A way to load Postgres on a host from the files in data/export/ with the existing loader, written as a documented command and not run against any host.
- docs/hosting_options.md: the measured size of the database and each index, the memory the search needs, and three hosting options for the app plus Postgres at that size, each with its monthly price from the provider's own pricing page (link each page and mark each price ✅ read today or 🟡), how HTTPS and a custom subdomain such as app.datumriskservices.com work there, and the exact clicks Andres would make. Recommend one and say why. Add the open question to docs/open_questions.md with the next free number.
- A test that the container settings fail closed: no access code means no start.

Done when the leg report holds: the image build output or the 🟡 mark, the sizes, the three options with prices and links, and the recommendation.

REVIEW AND HAND-OFF. Review each leg as section 3 of the brief says for its tier, add its row to docs/review_log.csv, open its pull request with a "## Human review" section first, and never merge. Final message, in full sentences: each pull request's number, link, tier and findings (Important first), where the screenshots are, the hosting recommendation with its monthly price, and everything not verified, marked 🟡 or 🔴.

Additions, which win over anything above that disagrees.

1. Nothing in this run waits for Andres. Never stop to ask, and never end a leg because a tool or a service is missing. If Postgres is stopped, start it with `brew services start postgresql@17`. If Docker, Playwright, the live searches or the marketing site cannot be used, mark that one check 🟡 in the leg report, say why in one sentence, and carry on with everything else. Stop a leg only for the reasons section 3 of the brief gives, and then write the report and start the next leg.

2. Leg E2 replaces its "three hosting options" bullet with two documents, and still creates no account and nothing with a bill.
   a. docs/hosting_cloudflare_tunnel.md. Andres's domain datumriskservices.com is already on Cloudflare. Write the exact commands and clicks to serve the app from his Mac at app.datumriskservices.com through a Cloudflare Tunnel, with a Cloudflare Access rule that admits only his email, and with the app's own access code still required. Say which app setting lets requests from the tunnel through (read how rule W8's gate treats another machine), what it costs (check Cloudflare's pricing pages today and link them), and how to turn it off. Install nothing and run none of it.
   b. docs/hosting_options.md covers Railway only, because decision d18 in docs/decisions.json already chose it. Read Railway's pricing page today, check that a 5.5 GB database with its indexes fits the Hobby plan, estimate the monthly cost from the measured sizes and memory, and write the exact clicks and commands to deploy the container, load Postgres, set the access code and set a usage limit. Name Supabase Pro as the fallback only if the database does not fit.
