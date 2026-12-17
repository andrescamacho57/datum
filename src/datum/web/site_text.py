"""site_text.py: the words of the site's own pages, which say nothing about any one company (leg H1).

Why a second module beside datum.wording: wording.py holds every sentence Datum can say ABOUT
a company, on a shortlist or a report, and a reviewer of a report's words reads that file and
nothing else. The words here are the site talking about itself: the footer of every page and,
from the next layer of leg H1, the home page. Keeping them apart means a change to the home
page never touches the file that words a finding.

Three rules hold for every line in this file:
    1. It is true on the day it ships. Each claim is checked against docs/decisions.json and
       docs/PROJECT_CONTEXT.md, and the comment beside it names what supports it.
    2. It names no company, no customer, no number of users and no price that no decision set.
    3. Rule W4 holds here as on every page: none of wording.BANNED_WORDS appears, so the pages
       of the app can all be read by the same test.

The templates take this module as `s`, beside `w` for wording.py, and hold no sentence of their own.
"""

# --- The footer of every page -----------------------------------------------------------------
COPYRIGHT = "© 2026 Datum"
PLACE = "Jacksonville, Florida"
# Both lines are the footer of the public page in site/index.html, word for word.
CONTACT_EMAIL = "hello@datumriskservices.com"
CONTACT_MAILTO = "mailto:" + CONTACT_EMAIL
# The contact address of the public page (site/index.html), Datum's own and no person's. A tap on
# it opens the visitor's mail program. The app itself sends nothing and loads nothing.
# The mockup's footer also reads "Terms · Privacy". Neither page is written yet (PROGRESS.md,
# "Write the terms of use and the privacy policy"), so the footer does not name them.
