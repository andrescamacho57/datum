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

In the comments below, "the old public page" is the static page that datumriskservices.com showed
until Dec 23, 2026, when the app took its place. Its file was site/index.html, which is still in the
repo's history.
"""

# --- The header of every page -----------------------------------------------------------------
BETA = "Beta"
# The tag beside the name in the header of every page of the app, from Dec 17, 2026, when Andres decided to open Datum as a public beta.


# --- What a search engine's result and a shared link show (Dec 23, 2026) -----------------------
HOME_TITLE = "Datum | Public-records checks for trade contractors"
HOME_DESCRIPTION = ("Datum checks public records on commercial clients so small trade and construction contractors can see what is on file "
                    "about a client before committing labor and materials.")
SHARE_DESCRIPTION = "Public-records checks on commercial clients, built for small trade and construction contractors."
# The three lines are the head of the old public page, word for word, so that Datum's result in a search engine still reads the
# same now that the app's home page has taken that page's place.


# --- The footer of every page -----------------------------------------------------------------
COPYRIGHT = "© 2026 Datum"
PLACE = "Jacksonville, Florida"
# Both lines are the footer of the old public page, word for word.
CONTACT_EMAIL = "hello@datumriskservices.com"
CONTACT_MAILTO = "mailto:" + CONTACT_EMAIL
# The contact address of the old public page, Datum's own and no person's. A tap on
# it opens the visitor's mail program. The app itself sends nothing and loads nothing.
FOOTER_TERMS = "Terms"
FOOTER_PRIVACY = "Privacy"
# The mockup's footer reads "Terms · Privacy". Both pages exist since Dec 17, 2026, at /terms and /privacy.


# --- The terms of use and the privacy page (Dec 17, 2026) ---------------------------------------
# DRAFTS for a lawyer's review, questions Q132 and Q133 in docs/open_questions.md, which do not block the launch. Each section is
# (heading, paragraphs). Every sentence is backed by the file named in the comment beside it, and by nothing else.
# Rule W4 holds: neither page uses a word of wording.BANNED_WORDS, so "credit" is not written even where the FCRA would name it.
LEGAL_BETA = "Beta"
TERMS_UPDATED = "Last updated December 26, 2026."
PRIVACY_UPDATED = "Last updated December 26, 2026."   # the section on the microphone came and went that day (decision d59)
LEGAL_CONTACT = "Questions go to"              # followed on the page by the contact address, as a link

WRONG_ON_REPORT = "Is something about your business wrong? Write to"   # followed by the contact address, as a link, and the next line
WRONG_ON_REPORT_END = "and we will check it."

TERMS_TITLE = "Terms of use"
TERMS_INTRO = "Datum is in beta. By using it you agree to these terms."
TERMS_SECTIONS = (
    ("When you use Datum",
     ("By searching, you agree to these terms. Datum repeats public records, and those can hold mistakes. "
      "You check the official record before you decide anything, and you don't hold Datum responsible for a mistake in it.",)),
    # Decision d61, and the line at the Search button, wording.SEARCH_AGREE. No lawyer has read it yet (question Q132).
    ("What Datum shows",
     ("Datum shows public business records published by the State of Florida and its counties, each with a link to its official source.",)),
    # docs/PROJECT_CONTEXT.md, "Version one sources", and rule 3 of CLAUDE.md: every fact carries its source's address.
    ("It is not advice",
     ("What Datum shows is information, not legal, financial or business advice. "
      "It gives no rating of a business and does not tell you whether to work with one.",)),
    # docs/PROJECT_CONTEXT.md, section 1, "Analysis, not advice"; no rating: decision d16.
    ("It is not a consumer report",
     ("What Datum shows is not a consumer report. Datum looks up businesses, never a person.",)),
    # Rule 2 of CLAUDE.md: business and public records only, never an owner or a guarantor. The FCRA question itself is for the lawyer (Q132).
    ("Records can be incomplete or out of date",
     ("Datum copies the published files from time to time, and each record shows the date it was fetched. "
      "A record may be missing, incomplete or out of date, and finding no record does not mean nothing is on file.",)),
    # The fetch date is on every Fact (src/datum/models.py, rule W1). The loads are run by hand (PROGRESS.md, "automated loads" is under Later).
    ("What kind of business it is",
     ("The kind of business comes mostly from a code in a public record, which Datum puts into everyday words. The code can be wrong or out of date.",)),
    # src/datum/descriptions.py, and docs/access/tax-roll.md for how often a sentence did not fit what the web says.
    ("Check the official record",
     ("Before you rely on anything Datum shows, check it on the official record, using the link beside it.",)),
    # The disclaimer on every page, wording.DISCLAIMER, says the same.
    ("If something about your business is wrong",
     ("Write to the address below and we will check it.",)),
    # Andres, Dec 26, 2026. The end of a report says the same (WRONG_ON_REPORT), so somebody has to read and answer that mail.
    ("A beta can change",
     ("Datum may change, be unavailable or stop at any time. The number of searches may be limited.",)),
    # The two caps of src/datum/web/limits.py, from the pull request that adds them.
)

# --- How Datum matches companies: /matching, one tap from every list of companies (Andres, Dec 24, 2026) ---
# What is the same for every search. A list says only why ITS companies are on it (wording.WHY_NAME and the lines under it).
MATCHING_TITLE = "How Datum matches companies"
MATCHING_INTRO = "Datum compares the name and place you type with Florida's public records. These rules are the same for every search."
MATCHING_SECTIONS = (
    ("When a name matches",
     ("A name matches when a registered name, a trade name or the name of a location on record holds every word you typed. "
      "Legal endings such as LLC, INC and CORP don't count, and neither do \"the\" and \"and\". So compare the ending yourself: a name with LLC and the same name with INC can be two companies.",
      "Capital letters don't matter. \"And\" and \"&\" are the same, and so are JOE'S and JOES. Any other sign is read as a space, so A+ ROOFING counts as A ROOFING. When a word is missing or spelled another way, the name is only similar.",
      "A road typed behind a name, without a house number, can look like a part of the name. When the name as Datum read it ends in a road, Datum takes that road for a street if a location by the rest of the name is on record on it, in or near the place you typed, and it finds no company or location with all of those words in its name. An active company's principal address on that road counts too, when the company has exactly the rest of the name or few others share its words.")),
    # places.what_fits(), holds_it(): search.name_holds_every_word() and the readings of an apostrophe; Fit.name. The last one: roads.road_out_of_name() (decision d63).
    ("When a place matches",
     ("Datum compares the place you typed with a company's principal address, its locations on record and the registration of its trade name. One match is enough.",
      "A principal address or a location matches when it is in the ZIP code, in the city, or at the house number and street you typed. "
      "The city on record may be longer, so Ponte Vedra also finds Ponte Vedra Beach. With a ZIP code, a location within 25 miles of it matches too, when Datum knows where that ZIP code is.",
      "When you typed a city or a ZIP code, the same house number and street in another town matches in two cases only: "
      "its ZIP code begins with the same three digits as the one you typed, or it is a location within those 25 miles.",
      "The registration of a trade name matches when its mailing address is in the ZIP code or the city you typed, or when it names that city as its county.")),
    # places.what_fits(), at_the_street(), registered_place() and places.NEAR_MILES. tests/test_places.py puts each of these sentences beside the code.
    ("What the labels mean",
     ("Name and place match: the name and the place both match.",
      "Name and city match: you typed a street too, and Datum did not match it to an address on record for the company in or near that place. The card shows the typed street beside the one on record when the record has a street line it can show. \"Check the street\" on a card means that the typed street was not matched, and that the card can't show the street line on record.",
      "Name and area match: the same, when it is the ZIP code, the county or a location within 25 miles that matches.",
      "Name and place match different records: the name is on one record of the company, and the location that matches the place you typed is on record under another name.",
      "Only the name matches: no record that Datum compared puts the company in the place you typed.",
      "Similar name, place matches: the place matches, and the name is only close.",
      "Similar name, city matches, and Similar name, area matches: the street was not matched either.",
      "Similar name only: the name is close, and no record that Datum compared puts the company in the place you typed.",
      "Name matches, and Similar name: you gave no house number, city or ZIP code to compare, so only the name was compared.")),
    # wording.MATCH_LABELS, every one of the eleven.
    ("Why other companies are listed",
     ("Two companies can have almost the same name, and one wrong letter can point to another company. So Datum lists the closest names it found, active or not, and you choose.",
      "First come the active companies labeled \"Name and place match\", then the ones labeled \"Name and city match\" or \"Name and area match\", and then all the others. "
      "A company that is not active joins the first two groups only when you typed its full name. When one active company with a matching name comes closest to the place you typed, it stands before all of them. "
      "Inside a group, the order comes from how much of the name agrees, how rare its words are among registered names, how close the place on record is, and how Datum's first search ranked the company. "
      "Among the active companies in a group that have exactly the name you typed, those on a road you typed without a house number come first: a location by that name or the principal address is on it, in or near the place you typed. "
      "Several active companies can share one registration of the name you typed, and with it one mailing address. Inside a group, Datum puts those with a location by that name in order of distance among themselves: first the ones with such a location in the ZIP code you typed, or in the city when you typed no ZIP code that Datum can place, then the others in steps of about five miles. One with no location by that name that Datum can measure to keeps its place, and so does one whose own registered name is the name you typed. When you typed a road without a house number, none of them moves for its distance. "
      "Not being active with the state counts against a company, but one with a closer name can still stand above an active one. The order says nothing about how good a business is.",
      "When your words may only describe a business, such as \"the painter\", Datum asks for its name. Under the question it lists only active companies that have those words as their name, or a name very close to it.")),
    # search.shortlist(): five at most, and a company known by a location can join them. The second: places.label_group(), places.only_fit() (decision d42), name_ranking.MEASURES and NOT_ACTIVE (decision d53), places.on_the_road_first() (decision d63), places.nearest_of_one_registration() (decision d65). The third: search.companies_that_go_by() (decision d50).
    ("When Datum asks which shop you mean",
     ("Several companies can run shops under one name. When you type such a name with a city or a ZIP code, Datum can list the shops instead of the companies. "
      "It does so when at least two addresses in or within about 25 miles of that place are on record under a name that begins with the words you typed, and more than half of them either have just that name or are known to be one kind of business. It does not when one company is on record for all of them, or for three or more and over half: that company's own card lists its stores.",
      "When one company fits the name and the place best, Datum shows that company and not the list. The exception is a company with no store or restaurant on record in or near that place whose registered name is not just the name you typed, while stores or restaurants with that name are near and none of them is at its principal address. Then the shops come first and that company stands below them. The list of companies also stays when the company it puts first has no shop in or near that place that Datum matched to it, or when another company whose name and place both match has none.",
      "A row names a company for one of two reasons. A record of the shop is matched to it, or it uses the name you typed and gave the state the shop's address as its principal address. When both have a unit number, the units must agree too. A company that is not active is marked there. "
      "When a company that uses the name has no location on record by that name, and the address it gave the state has one business of the same kind, that address is listed too. Datum looks this up for ten such companies at most. "
      "A row without a company means that Datum did not find which one runs the shop.",
      "When Datum would put one company first in its list of companies, that company's shop is the first row. The others go by ZIP code: the straight line from the middle of the one you typed, or of the city, to the middle of the shop's. Companies that use the name and have no shop in a row stand below them, five at most.")),
    # shops.shop_list() (decision d67). The tests are in tests/test_shops.py.
    ("What the sources and dates are",
     ("Datum reads files that the state and the counties publish. The date is the day Datum fetched the file, and \"about\" means that the day is an estimate. "
      "A change made after that day is not shown, so check the official record before you rely on it. "
      "Some links open the record itself. Others, such as those of federal tax liens, contractor licenses and most county tax records, open a page of the agency instead.",
      "When the link of a trade name registration opens the state's own page for it, Datum built that link from the registration's number and does not check what the page shows.")),
    # rule W1 (models.Fact), question Q79 and wording.TRADE_NAME_PAGE_ADDRESS.
)

PRIVACY_TITLE = "Privacy"
PRIVACY_INTRO = "This page says what the Datum app keeps about a visit, and for how long."
PRIVACY_SECTIONS = (
    ("What you type",
     ("What you type in the search box is sent to Anthropic's Claude API, which reads the business name, city and street out of it. A ZIP code is read by Datum's own code. When you name both a business that pays and a job site, the Claude API also says which ZIP code belongs to which. "
      "If that request fails, it is sent again, at most twice more. "
      "Datum does not save what you typed, does not write it to a log and does not show it back on a page. "
      "The business name, street, unit, city and ZIP code read from it can be shown to you, for example above the results and in the search box.",)),
    # src/datum/extract.py, ask_model(): one call to the Messages API. The client in create_app_from_environment keeps the Anthropic
    # library's default of two retries after a failed request. src/datum/web/app.py, rule W6: the note arrives by POST and is never
    # logged, stored or shown back; tests/test_web.py checks all three.
    ("What Datum read from it",
     ("The business name, city, ZIP code, street and unit read from your search are kept in the app's memory, "
      "so that a report opened from the list can say how its company was found. They are not written to disk "
      "and at most the 200 most recent lists are kept. Lists older than an hour are dropped the next time anyone gets a list of companies, "
      "goes back to one or opens a report from one, "
      "and restarting the app clears them all.",
      "The page with your list is kept with them, so that your browser's Back button can show it again. Its address is a random code that says nothing about your search. "
      "Anyone you give that address to can open the list until it is dropped.")),
    # src/datum/web/app.py, class Picks: in memory only, at most 200 lists; forget_old() runs only in put() (a list is made), in
    # page() (a list is shown, at once or after Back) and in get() with a token (a report opened from a list), so other pages drop nothing and an idle app keeps its last entries.
    ("Your network address",
     ("To limit how many searches one visitor can run, the app keeps your network (IP) address and the times of your searches in memory. "
      "Once 10 minutes have passed since your last search, they are dropped the next time anyone searches, "
      "and restarting the app clears them all.",)),
    # src/datum/web/limits.py, SearchesPerVisitor, with the default window of 10 minutes (APP_SEARCH_WINDOW_MINUTES).
    ("The server's log",
     ("The program that serves the app writes one line to its log for each request: the network address the request came from, "
      "the page asked for and the answer's status. The app itself logs only the kind of an error, never what was typed. "
      "Datum's code deletes none of these lines, so how long they are kept depends on the machine or service that runs the app.",)),
    # Uvicorn's access log, on by default, as started by src/datum/web/serve.py; src/datum/web/app.py logs only an error's class name.
    ("No cookies and no tracking",
     ("The app sets no cookies and uses no analytics or advertising tools. Its pages, styles, scripts and fonts all come from Datum itself.",)),
    # No cookie is set anywhere under src/datum/web/; the Content-Security-Policy in src/datum/web/app.py lets a page load only from the app.
    ("Links that leave Datum",
     ("A link to an official record, to the survey or to an email address takes you to another site or program, whose own privacy terms apply. "
      "The button that opens a company's state record sends its document number to the State of Florida's search.",)),
    # The record links open the source's own page; the Sunbiz button posts the document number (SUNBIZ_DOCUMENT_SEARCH in app.py).
)


# --- The home page (leg H1) --------------------------------------------------------------------
# The page is the calm look of docs/design/home_direction_b.html, the mockup Andres approved on
# Dec 17, 2026. Its words come from that mockup and from the old public page. A
# sentence that differs from both says why in the comment beside it. The sections are in the
# order the brief for leg H1 lists them. That is the mockup's order with one move. Count the hero
# as the first section and leave out the mockup's example shortlist (its section `try`, which the
# page does not build): "Help shape Datum" then stands fourth in the mockup and seventh here. The page shows no sample shortlist and no
# sample report.

# The header's links to the page's sections, which a phone does not show, and its button.
NAV_CHECKS = "What Datum checks"
NAV_HOW = "How it works"
NAV_HELP = "Help shape it"
NAV_CONTACT = "Contact"
NAV_SEARCH = "Check a company"                 # on the home page the button leads to the search box in the hero. Elsewhere it is wording.NAV_NEW_SEARCH

# The hero: the search box itself, under these three lines. The box, its label, its hint and its
# example are the ones of every other page (templates/_form.html and datum.wording).
HERO_EYEBROW = "/public records for trade contractors"
HERO_HEADING = "Know who you're working for"
HERO_HEADING_ACCENT = "before you take the job"
HERO_LEDE = "One search of Florida's public business records on your commercial client."
# Florida and commercial clients only: decision d3 in docs/decisions.json.
TYPING_EXAMPLES = ("florida power and light juno beach", "publix super markets 33811")
# What static/motion.js types into the search box as its placeholder, one after the other, when a browser allows
# movement. One has a city and the other a ZIP code, because either helps. The first is the example under the box (wording.SEARCH_EXAMPLE), which says why they are real companies.
# A bar may not stand in an example, because the page joins them with one.

# What Datum checks. The three records a report can show (docs/PROJECT_CONTEXT.md, "Version one
# sources": the Sunbiz bulk files and the DBPR license files).
CHECKS_EYEBROW = "What Datum checks"
CHECKS_HEADING = "The public record, in one place"
CHECKS_INTRO = "Before you send a crew, you should know the business on the other end is real and what is on the public record against it."
# The first word of each entry names its line icon, which templates/index.html draws. It is never shown as text.
CHECKS = (
    ("registration", "Business registration",
     "Whether the company is registered with the Florida Division of Corporations and whether it is still active. "
     "Datum also reads the trade names that companies register, so it can find a company by the name it trades under."),
    # The old public page said "and the trade names it files under". Since leg J1 a report lists the trade names of registrations
    # owned only by companies that name it by document number, and keeps "Fictitious names" under "Not checked" (question Q128).
    ("licenses", "Contractor licenses",
     "A Florida contractor license that names the company in the state's licensee file is listed with its number and expiration date "
     "when it is current and active and that date has not passed, and is shown as a flag when it is current and inactive."),
    # The mockup and the old public page say "Whether the company holds a Florida contractor license, and that license's
    # status". A report shows a license in two ways and says nothing of any other. Since leg K1 (Dec 18, 2026) its
    # "Contractor licenses" section lists each license that names the company and is current and active in DBPR's
    # file (the mart company_licenses, wording.LICENSE_LINE), when its expiration date has not passed on the day the
    # report is built: a license whose date has passed, or that has none, is left out (report_builder.license_facts).
    # A license that DBPR's file gives as current and inactive is a flag (dbpr_license_inactive in
    # pipeline/models/marts/company_flags.sql). The sentence claims nothing about a license on probation or
    # suspended. The list leaves one out (question Q141). Since Dec 18, 2026 the flag's rule leaves one out too,
    # whatever its second status, which is why the sentence says "current and inactive"; on Dec 18, 2026 the 24
    # flags in the local database are the 24 licenses that question Q141 counts as current and inactive. "Names the company" and not "the company
    # holds": a license is held by a person and names the business (ruling R11, question Q142).
    ("liens", "Federal tax liens", "Federal tax liens filed against the business with the State of Florida."),
)
CHECKS_NOTE = ("Public business records only. Datum looks up businesses, never a person. "
               "County liens and judgments, court cases, and UCC (Uniform Commercial Code) filings are not shown today.")
# Rule 2 of CLAUDE.md: business and public records only, never an owner or a guarantor. The mockup and the old public page say
# this with the words "consumer credit reports". Rule W4 keeps the word "credit" off every page of the app, so that a
# report can never read as a rating, and this page keeps that rule (question Q117 in docs/open_questions.md).
# The mockup and the old public page say these "are planned for later versions". One county's liens are in version one's
# plan, and they are built and not displayed (dbt's show_duval is false, ruling R20). Courts and UCC are version 1.1.
# So the page says only what is true of a report today, and promises no version.

# How it works: the four steps a search really takes today.
HOW_EYEBROW = "How it works"
HOW_HEADING = "Four steps"
# The mockup's heading ends "about a minute". No file measures the whole visit, so the page gives no time.
HOW_STEPS = (
    ("Type what you know", "The Florida business's name with its city or ZIP code, or a street address that begins with its house number."),
    # What the two searches use, as wording.SEARCH_HINT says.
    ("Pick the company you mean",
     "Names are messy. For a name, Datum lists the registered companies closest to what you typed and says how much of each record agrees. "
     "For an address, it lists the active companies whose principal address matches, unless too many companies match to list them."),
    # The mockup says Datum "matches the name you have to the correct registered business". The app shows a list and the
    # contractor picks. A name search lists five companies, each with what of the name and place matched, or shows the only one that fits both and keeps the others behind one tap (decision d42). Under them stands any other company
    # at the level Strong (decisions d32 and d36). An address search gives no level (rule S4) and lists no company at all
    # when more than 50 companies match, the inactive ones counted too (search.MOST_AT_AN_ADDRESS), so the page names no
    # number and says "too many companies", as wording.ADDRESS_TOO_MANY does. Its other words are the app's own as well:
    # "principal address" and "matches", never "is at" or "registered there", because the comparison is looser than
    # that (the comment under wording.ADDRESS_COMPARED says why).
    ("Datum pulls the records", "Registration status, inactive contractor licenses and federal tax liens tied to that business."),
    ("You get a plain-English summary", "What was found and what wasn't, with the official source for each."),
)

# Who it's for, with what Datum is and is not.
WHO_EYEBROW = "Who it's for"
WHO_HEADING = "Shops that do the work before they get paid"
WHO_INTRO = ("HVAC, plumbing and electrical shops, construction subcontractors and other trade businesses. "
             "When a client doesn't pay, a small shop carries the cost of the labor and materials already in the job.")
WHO_CARDS = (
    ("What Datum is", "A lookup of public business records. Every record it shows links to its official source."),
    # Rule 3 of CLAUDE.md: every fact carries a source URL and a fetch time. The mockup says "on every line". A report's
    # summary and its "Not checked" list are lines with no link, so the page says "every record".
    ("What Datum is not",
     "It is not advice, and it gives no rating of a business. Datum is not a lender or a collections agency, "
     "and it looks up businesses only, never an owner's personal finances."),
    # docs/PROJECT_CONTEXT.md, section 1: "Analysis, not advice" and "Datum is not: a lender, a collections agency ...".
    # No rating: decision d16. Never an owner: rule 2 of CLAUDE.md. The mockup's words here are "not a credit report" and
    # "consumer credit data", which rule W4 keeps off the page (question Q117).
    ("Where it works today", "Florida businesses. More states and more record types are planned for later."),
    # Decision d3, and its note to revisit: expand to more states.
)

# About Datum. DRAFT: Andres has not approved this paragraph (question Q118). It names the founder and no one else.
ABOUT_EYEBROW = "About Datum"
ABOUT_HEADING = "A fixed point to measure a client against"
ABOUT_PARAGRAPHS = (
    "Small contractors do the work first and get paid later, and so a client who doesn't pay becomes the contractor's loss. "
    "Datum exists so a shop can look up the business on the other end before the job starts, using records the state already publishes.",
    "A datum is the reference point a surveyor measures everything else from. It is also the singular of data. "
    "Datum is built in Florida by Andres, an engineer who spent five years in small-business risk at American Express.",
    # docs/PROJECT_CONTEXT.md, section 2: an engineer and builder, five years inside American Express small-business risk.
)
ABOUT_CONTACT = "Questions go to"              # followed on the page by the contact address, as a link

# Common questions. Only questions a repo file answers. The mockup's fourth, "Do you keep what I type?", is left out: its
# answer there points at a privacy page, and that page is not written.
FAQ_EYEBROW = "Common questions"
FAQ_HEADING = "Plain answers"
FAQ = (
    ("Where do the records come from?",
     "From files that the State of Florida and its counties publish: the Division of Corporations for registrations, trade names and federal tax liens, "
     "the Department of Business and Professional Regulation for contractor licenses, "
     "and the counties' business property tax rolls and the state's food store permits for a company's locations. The tax rolls and the licenses also say what kind of business it is."),
    ("What does it cost?", "Looking up a company is free while Datum is in development."),
    # DRAFT: no decision sets a price, and docs/PROJECT_CONTEXT.md, section 5, says pricing is open (question Q119).
    ("What if Datum finds nothing?",
     "When no company matches, Datum says so. A report also says when it shows no federal tax lien, and it lists the sources it checked and some it did not. "
     "Where Datum has no license, location or kind of business on record, the report leaves that part out. Finding no record does not mean nothing is on file anywhere."),
    # A report's summary reads "in the sources checked", and every report ends with its two lists, Checked and Not checked. No line says that a license is missing (wording.LICENSE_LABEL), nor a kind of business (decision d60).
)

# Help shape Datum: the two offers of decision d35, in the words of the old public page. Since decision d38, of Dec 23, 2026, both
# cards are Home Depot cards and the survey card has no limit on the number of responses.
HELP_EYEBROW = "Help shape Datum"
HELP_HEADING = "Help shape Datum, and get a gift card"
HELP_INTRO = ("We're building Datum around how contractors really check out new clients. "
              "If you run a licensed Florida trade or construction business, pick whichever works for you.")
SURVEY_REWARD = "$10"
SURVEY_HEADING = "Answer a 3-minute survey"
SURVEY_TEXT = "Six short questions about how you check out new commercial customers. Answer all six and get a $10 Home Depot e-gift card."
SURVEY_BUTTON = "Take the survey"
SURVEY_NEW_TAB = " (opens in a new tab)"       # read aloud after the button's label, and not shown
SURVEY_URL = "https://docs.google.com/forms/d/e/1FAIpQLSd7qHP60lcCptoag9YjJGJrNO9ff2u0FhBUi7Dl5fROVkF51A/viewform"
# The Google Form "Datum contractor survey" of decision d35. It is the one
# address outside the app that the home page links to, and a link is all it is: the page loads nothing from it.
CALL_REWARD = "$50"
CALL_HEADING = "Talk with us for 15 minutes"
CALL_TEXT = "A phone call about the same questions. It's research, not a sales call, and there's nothing to buy. Afterward we send a $50 Home Depot e-gift card."
CALL_BUTTON = "Email us to set up a call"
CALL_MAILTO = CONTACT_MAILTO + "?subject=15-minute%20call"
HELP_TERMS = "The survey card is one per business, for licensed Florida trade contractors. The survey form lists its full terms."

# The closing call to action.
CLOSING_HEADING = "See what is on file before you take the work."
CLOSING_STATUS = "Datum is in development."     # the old public page's own line, and docs/PROJECT_CONTEXT.md's status: pre-launch


# --- When a limit is reached (src/datum/web/limits.py, Dec 17, 2026) -----------------------------
# Each is shown instead of a result. For the first two no call to the extraction step is made.
LIMIT_VISITOR_ONE = "That's a lot of searches in a few minutes. You can search again in about a minute."
LIMIT_VISITOR_MANY = "That's a lot of searches in a few minutes. You can search again in about {count} minutes."
# One network address ran more searches in the window than APP_SEARCHES_PER_VISITOR allows. The window slides, so the wait
# is the time until the oldest search in it is old enough (limits.minutes_to_wait).
LIMIT_TODAY = "Datum has reached its search limit for today. Please try again later."
# The whole app made APP_MODEL_CALLS_PER_DAY calls to the extraction step in this UTC day. "Later" and not "tomorrow",
# because the UTC day ends at 7 or 8 in the evening in Florida.
LIMIT_TIME = "That search took too long, so Datum stopped it and no company is shown. Type the business's full name, or try again in a few minutes."
# The database had no answer within SEARCH_SECONDS, and the model was already asked. The full name helps when one common
# word was typed. The wait helps when it was the full name and the database was busy. A city would make nothing faster,
# because it only orders what the lookup found.


def limit_visitor_text(minutes: int) -> str:
    return LIMIT_VISITOR_ONE if minutes == 1 else LIMIT_VISITOR_MANY.format(count=minutes)
