"""test_web_design.py: offline tests for the look of the web app (leg E1): static/datum.css and the templates.

A look cannot be tested by reading a file, and the screenshots of scripts/preview_pages.py are
what a person judges. What CAN be read from the files is tested here, because each is a rule
the design may not break, however it changes later:

    - no page loads anything from another site, and no style rule names one;
    - nothing looks like a verdict: no class or color named for one, and no green or red;
    - main text and links keep the contrast WCAG 2.1 asks at level AA, in both themes;
    - nothing sets a width wider than a phone, also not through a variable;
    - every page has one main heading and headings in order, and the box has a label.

Run from ~/datum:  pytest
"""

import colorsys                             # turns a color into hue, lightness and saturation
import re                                   # patterns for colors, classes, addresses and widths
import sys                                  # the import path
from html import unescape                   # turns &#39; back into an apostrophe, as a browser does
from html.parser import HTMLParser          # reads a rendered page's tags
from pathlib import Path                    # the app's templates and static files

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:            # scripts/ is not a package, so its folder goes on the import path
    sys.path.insert(0, str(SCRIPTS))

import preview_pages                        # noqa: E402  scripts/preview_pages.py: every page state, and the contrast arithmetic
import datum.web.app as web                 # noqa: E402
from datum import wording                   # noqa: E402
from datum.web import site_text             # noqa: E402  the site's own words: the footer, and from leg H1's next layer the home page

WEB = Path(web.__file__).resolve().parent   # src/datum/web/
TEMPLATES = sorted((WEB / "templates").glob("*.html"))
SHEET = WEB / "static" / "datum.css"
CSS = SHEET.read_text()
W4_WORDS = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # typed out, not read from wording.py
OFFERS = ((site_text.SURVEY_REWARD, site_text.SURVEY_HEADING, site_text.SURVEY_TEXT),
          (site_text.CALL_REWARD, site_text.CALL_HEADING, site_text.CALL_TEXT))              # the two gift card offers: amount, heading and sentence

# Words that would make a look into a judgment about a company. No class in a template, no selector in the style sheet and no
# color keyword may be one of them, or be built from one (`flag-danger`, `is_safe`). The brief names the first six.
VERDICT_WORDS = {"success", "danger", "safe", "risky", "green", "red", "warning", "alert", "error", "good", "bad", "ok", "pass", "fail",
                 "positive", "negative", "amber", "yellow", "orange", "lime", "crimson", "tomato", "tick", "check", "cross", "shield",
                 "star", "score", "gauge", "meter", "rating", "grade", "trust", "trusted", "verified", "approved", "clear", "clean"}


# Every color CSS knows by name, and the names a browser gives its own system colors, such as ActiveText, which is red in most
# browsers. The sheet may use none of them as a color: a color is a variable, written as six hex digits, so that the tests below
# can read it. One of these words may still stand in a property of NEVER_A_COLOR, where it names a property, an area of a grid,
# a set of keyframes or a typeface, and not a color. `transparent` and `currentColor` are not on the list, because neither is a color of its own.
NAMED_COLORS = set("""
    accentcolor accentcolortext activetext buttonborder buttonface buttontext canvas canvastext field fieldtext graytext highlight
    highlighttext linktext mark marktext selecteditem selecteditemtext visitedtext activeborder activecaption appworkspace background
    buttonhighlight buttonshadow captiontext inactiveborder inactivecaption inactivecaptiontext infobackground infotext menu menutext
    scrollbar threeddarkshadow threedface threedhighlight threedlightshadow threedshadow window windowframe windowtext
    aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown
    burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod
    darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue
    darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen
    fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred
    indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray
    lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime limegreen
    linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred
    midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
    palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple
    red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue
    slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat
    white whitesmoke yellow yellowgreen
""".split())


def without_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", " ", css, flags=re.DOTALL)


def test_no_template_and_no_style_rule_names_an_address_outside_the_app():
    # A page may LINK to a source's own site, and that address comes from the data, inside {{ }}. What a page LOADS, and every
    # address typed into a template or a style rule, has to be the app's own: it starts with one slash, or with # for a place on the page.
    assert len(TEMPLATES) == 14
    survey = sunbiz = 0
    for path in TEMPLATES:
        text = path.read_text()
        assert not re.findall(r"https?:|//[a-z0-9]", text, flags=re.IGNORECASE), path.name          # no address of another site, with or without its scheme
        for attribute, value in re.findall(r'\b(href|src|action|srcset|poster|data)\s*=\s*"([^"]*)"', text):
            from_the_data = re.fullmatch(r"\{\{[^}]+\}\}", value)                                   # a source's address, filled in from a Fact, or one of the three
            survey += value == "{{ s.SURVEY_URL }}"                                                 # addresses site_text.py holds: two that open the mail program, and the survey
            own = value.startswith(("/", "#")) and not value.startswith("//")
            assert from_the_data or own, (path.name, attribute, value)
            sunbiz += (attribute, value) == ("action", "{{ sunbiz }}")                             # Dec 17, 2026: one form, a company record link, is sent to the state's search
            if attribute != "href" and (attribute, value) != ("action", "{{ sunbiz }}"):              # only a link, and that one form, may leave the app. Nothing is loaded elsewhere
                assert own, (path.name, attribute, value)
    assert sunbiz == 1 and web.SUNBIZ_DOCUMENT_SEARCH == "https://search.sunbiz.org/Inquiry/CorporationSearch/ByDocumentNumber"   # once, and to that exact address
    assert survey == 1 and site_text.SURVEY_URL.startswith("https://docs.google.com/forms/d/e/") and site_text.CALL_MAILTO.startswith("mailto:hello@datumriskservices.com?")
    for name, value in vars(site_text).items():                                                     # and site_text.py holds no other address: only the form of decision d35 leaves the app
        if isinstance(value, str) and name != "SURVEY_URL":
            assert not re.findall(r"https?:|//[a-z0-9]", value, flags=re.IGNORECASE), name
    for path in sorted((WEB / "static").glob("*.*")):                                               # the style sheet, the tab's picture, and any script
        if path.suffix == ".md":
            continue                                                                                # the README says where each file came from, and is not loaded by a page
        text = without_comments(path.read_text()).replace('xmlns="http://www.w3.org/2000/svg"', "")   # the name of the SVG format, which a browser never fetches
        assert not re.findall(r"https?:|//[a-z0-9]", text, flags=re.IGNORECASE), path.name
        assert "@import" not in text, path.name
        for target in re.findall(r"url\(\s*[\"']?([^\"')]+)", text):
            assert target.startswith("/static/"), (path.name, target)                               # a font, from the app's own folder


def selectors_and_values(css: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Every selector of the sheet (the text before each `{`) and every declaration as (property, value): `name: value`, up to `;` or `}`."""
    selectors = [text.strip() for text in re.findall(r"([^{};]+)\{", css) if not text.strip().startswith("@")]
    declared = re.findall(r"([\w-]+)\s*:\s*([^;{}]+?)\s*(?=[;}])", re.sub(r"[^{};]+\{", "{", css))   # the selectors are cut away first, so `a:hover` is not read as a value
    return selectors, [(name.lower(), value) for name, value in declared]


NEVER_A_COLOR = {"transition", "transition-property", "will-change", "grid-area", "grid-template-areas", "animation-name", "font-family"}
# The properties whose value names a property, an area of a grid, a set of keyframes or a typeface, and can never be a color.
# `transition: background 0.2s` names the property that changes, and `grid-area: field` names an area, and `background` and
# `field` are also names of system colors. A color's name is refused in EVERY other property (question Q73, answered Dec 3, 2026),
# because a list of the properties that CAN hold a color is never complete: `-webkit-text-fill-color` and `filter` hold one too.
# A property is on this list by its whole name, so `transition-duration` or `grid-template` is read like any other.


def colors_by_name(css: str) -> list[tuple[str, str]]:
    """Every declaration of `css` that writes a color by name, in any letter case, outside the properties of NEVER_A_COLOR."""
    kept = []
    for name, value in selectors_and_values(without_comments(css))[1]:
        found = set(re.findall(r"[a-z]+", re.sub(r"var\(\s*--[\w-]+\s*\)", " ", value.lower())))   # the words of the value, without the names of variables
        if name not in NEVER_A_COLOR and found & NAMED_COLORS:
            kept.append((name, value))
    return kept


def test_a_color_by_name_is_refused_in_every_property_but_the_ones_that_never_hold_a_color():
    # The cases question Q73 names. The first two failed the test before round 3 of leg E1's review and passed after it, which is
    # what stopped pull request 36: a green that fills every match level, and a red shadow drawn by a filter.
    assert colors_by_name(".x { -webkit-text-fill-color: forestgreen }") == [("-webkit-text-fill-color", "forestgreen")]
    assert colors_by_name(".x { filter: drop-shadow(0 0 4px darkred) }") == [("filter", "drop-shadow(0 0 4px darkred)")]
    assert colors_by_name(".x { color: Background; --edge: ActiveText }") == [("color", "Background"), ("--edge", "ActiveText")]   # a system color, and a variable
    assert colors_by_name(".x { transition: background 0.2s }") == []                               # names the property that changes
    assert colors_by_name(".x { grid-area: field }") == []                                          # names an area of a grid
    assert colors_by_name('.x { will-change: background; grid-template-areas: "field menu"; font-family: "Linen", var(--font-body) }') == []
    assert colors_by_name(".x { transition-duration: red; grid-template: tan; animation: gold 1s }") == [
        ("transition-duration", "red"), ("grid-template", "tan"), ("animation", "gold 1s")]         # a neighbor of a listed property is not let through with it
    assert colors_by_name(".x { TRANSITION: background 0.2s; COLOR: ForestGreen }") == [("color", "ForestGreen")]   # a property is read in any letter case
    assert colors_by_name(".x { /* color: red */ color: var(--red-ink) }") == []                    # a comment and a variable's name are not values


def test_no_class_selector_or_color_is_named_for_a_verdict():
    def words(name: str) -> set[str]:
        return set(re.split(r"[-_\s]+", name.lower()))

    for path in TEMPLATES:
        for classes in re.findall(r"class\s*=\s*[\"']([^\"']*)[\"']", path.read_text()):       # either kind of quote
            for name in classes.split():
                assert not words(name) & VERDICT_WORDS, (path.name, name)
        assert not re.findall(r"[✓✔✗✘★☆⚠⛔🛡]|&#x?[0-9a-f]+;|&(check|cross|star)[a-z]*;", path.read_text(), flags=re.IGNORECASE), path.name   # no tick, cross, star or shield drawn as a character
    for module in (wording, site_text):                                                            # nor in the words a template fills in, but for the one mark
        for name, value in vars(module).items():                                                   # of question Q129, which a page may draw only inside a fold
            texts = [value] if isinstance(value, str) else [item for item in value if isinstance(item, str)] if isinstance(value, tuple) else []
            if name != "CHECK_MARK":                                                               # a string, or each string of a tuple such as NOT_CHECKED_ALWAYS
                assert not any(re.findall(r"[✓✔✗✘★☆⚠⛔🛡]", text) for text in texts), (module.__name__, name)
    for state in preview_pages.page_states():                                                      # and on the pages as a browser gets them, where a class
        for classes in re.findall(r"class\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", state.html):   # written by an expression, or with no quotes, shows up too
            for name in " ".join(classes).split():
                assert not words(name) & VERDICT_WORDS, (state.name, name)
    css = without_comments(CSS)
    selectors, values = selectors_and_values(css)
    names = [name for selector in selectors for name in re.findall(r"[.#]([A-Za-z_][\w-]*)", selector)]   # EVERY class and id of every selector, not the first one only
    assert {"tag", "meta", "caution", "summary", "label", "dot"} <= set(names) and len(values) > 150   # the patterns really read the sheet, `.record .label` included
    assert selectors_and_values(".x { transition: background 0.2s; color: Background }")[1] == [("transition", "background 0.2s"), ("color", "Background")]
    assert colors_by_name(css) == []                                                                # no color by name in any property that could hold one: `red`, `darkred`, `ForestGreen` and the system's `ActiveText` alike
    for name in names + re.findall(r"(--[\w-]+)\s*:", css):
        assert not words(name.lstrip("-")) & VERDICT_WORDS, name                                    # no selector and no variable named for a verdict
    for name, value in values:
        found = set(re.findall(r"[a-z]+", re.sub(r"var\(\s*--[\w-]+\s*\)", " ", value.lower())))    # the words of the value, in any letter case, without the names of variables
        assert not found & VERDICT_WORDS, (name, value)
    assert not re.findall(r"content\s*:\s*[\"'][^\"']*[✓✔✗✘★☆⚠⛔🛡]", css)                          # and no such character drawn by a rule


LOOK = ("color", "background", "border", "outline", "box-shadow", "text-decoration", "font-weight", "font-style", "opacity", "filter", "fill", "stroke", "text-shadow")
# The properties that change how a label LOOKS, by the start of their names: `border` also stands for border-left and border-top-color.


def test_a_cards_tags_are_styled_by_one_rule_and_only_the_active_tag_has_the_soft_teal_behind_it():
    # A card's tags are the status with the state and the match level (the card of Dec 18, 2026). "Strong match", "Likely match",
    # "Possible match", "Inactive with the state" and "Status not on record" may differ by their word only: each is a
    # <span class="tag">, drawn by the one rule `.tag`. One tag is styled apart, because Andres asked for it on Dec 18, 2026
    # (question Q146): "Active with the state" is a <span class="tag soft">, and `.tag.soft` makes its background and its border
    # the soft teal of --chip, so it has no gray outline, and sets nothing else. This test is a tripwire for the ordinary ways of styling a tag apart, and it is NOT a proof that
    # no rule can. It reads four things, and nothing else:
    #   1. the rules whose selector ENDS in strong, small, span or a .tag, and the rules that name the row, .tags, anywhere. Only
    #      `.tag` and `.tag.soft` may set a property of LOOK on a tag, and `.tag.soft` only its background and its border's
    #      color. Seven others exist for text that is not a tag, and each is named here with the properties it sets;
    #   2. those same selectors, for a part that could pick out one card or one level (:has, a sibling, a position, an attribute);
    #   3. the whole sheet, for a variable set outside the :root blocks, which would change a tag's border color for one place;
    #   4. the rendered pages, for a tag that carries a class it should not: `soft` on anything but the active tag, or any third class.
    # A rule it does not read can still reach a tag: one that does not name the row and ends in `*`, a bare `:first-child` or
    # `:is(span)`, such as `article :first-child`, or one that sets a property LOOK does not list, such as font-size. This test does not catch those. scripts/preview_pages.py catches some
    # of them: it compares 31 computed properties of every outlined tag as the browser draws it, on every page state. A property
    # that is not among the 31, such as font-variant or transform, gets past both. That script is run by hand.
    css = without_comments(CSS)
    allowed = {"strong": {"font-weight"}, ".callout strong": {"font-weight"}, "form small": {"color"}, ".identified strong": {"color"},
               ".land form small": {"color"},                                                       # the hint under the home page's search box, on the landscape (leg H1). It is no label
               ".tag.soft": {"border-color", "background"},                                         # the one tag styled apart (question Q146)
               ".home .hero h1 span": {"background", "background-clip", "color"}, ".motion .hero h1 span": {"background-position", "background-size"}}   # the home page's heading, which is no tag and stands on no card

    assert len(allowed) == 8                                              # the seven that are no tag, and `.tag.soft`

    def reaches_a_tag(selector: str) -> bool:
        # A tag is a <span class="tag"> inside a <p class="tags">. A rule reaches one when its last part is a strong, a small, a span
        # or anything with .tag, or when it names the row, .tags, anywhere (review round 1: `.tags span:last-child` was not read).
        last = [part for part in re.split(r"[\s>+~]+", selector.strip()) if part][-1]
        return (bool(re.match(r"(strong|small|span)(?![\w-])", last, flags=re.IGNORECASE)) or bool(re.search(r"\.tag(?![\w-])", last))
                or bool(re.search(r"\.tags(?![\w-])", selector)))

    def found_in(sheet: str) -> tuple[list, set]:
        """What a sheet does to a tag that it may not, and the selectors that were read."""
        rules = [(selector.strip(), body) for selector, body in re.findall(r"([^{};]+)\{([^{}]*)\}", sheet) if not selector.strip().startswith("@")]
        wrong, read = [], set()
        for selector, body in ((part.strip(), body) for selector, body in rules for part in selector.split(",") if reaches_a_tag(part)):
            read.add(selector)
            if selector == ".tag":
                continue
            looks = {name for name in re.findall(r"(?<![\w-])([a-z-]+)\s*:", body.lower()) if name.startswith(LOOK)}
            if not looks <= allowed.get(selector, set()):
                wrong.append((selector, sorted(looks)))
            if re.findall(r":has\(|:nth-|:first-|:last-|:only-|:not\(|\[|[+~]", selector):   # nothing that could tell one card or one level from another
                wrong.append((selector, "picks one out"))
        return wrong, read

    rules = [(selector.strip(), body) for selector, body in re.findall(r"([^{};]+)\{([^{}]*)\}", css) if not selector.strip().startswith("@")]
    shared = [body for selector, body in rules if selector == ".tag"]
    assert len(shared) == 1 and "border: 1px solid var(--edge)" in shared[0] and "color: var(--ink)" in shared[0] and "background" not in shared[0]
    soft = [body for selector, body in rules if selector == ".tag.soft"]
    assert len(soft) == 1 and soft[0].strip() == "border-color: var(--chip); background: var(--chip);"   # the soft teal, and nothing else: no other color, weight or mark
    wrong, seen = found_in(css)
    assert wrong == []
    assert {".tag.soft", ".tags", ".caution strong", "small", ".home .hero h1 span"} <= seen   # the pattern really finds the rules that end in a label
    assert sorted(selector for selector, _ in rules if re.search(r"\.(tag|soft)(?![\w-])", selector)) == [".tag", ".tag.soft"]   # no other rule names a tag, as a part of any selector
    for planted in (".tags span:last-child { color: var(--teal); }", ".tags span + span { border-color: var(--teal); }", ".tags > :first-child { background: var(--chip); }",
                    "p.tags span { font-weight: 400; }", "article span { color: var(--muted); }", ".tag.soft { color: var(--link); }", ".tag:first-child { opacity: 0.5; }",
                    ".tags .tag { border: 0; }"):
        assert found_in(css + "\n" + planted)[0], planted                # each ordinary way of styling one tag apart trips the test
    assert ":has(" not in css                                                                       # and no rule anywhere looks at what a card holds
    outside_root = re.sub(r":root\s*\{.*?\}", " ", css, flags=re.DOTALL)
    assert not re.findall(r"(?<![\w-])--[\w-]+\s*:", outside_root)                                   # a variable is given its value in a :root block and nowhere else
    tags_seen = set()
    for state in preview_pages.page_states():
        assert not re.findall(r"<strong[^>]*>(Strong|Likely|Possible)( match)?</strong>", state.html), state.name   # a level is a tag, and no longer a bare <strong>
        for classes, words in re.findall(r'<span class="([^"]*\btag\b[^"]*)">([^<]*)</span>', state.html):
            assert classes == ("tag soft" if words == "Active with the state" else "tag"), (state.name, classes, words)   # only the active tag is soft, and no tag has a third class
            assert words in ("Active with the state", "Inactive with the state", "Status not on record", *wording.MATCH_LABELS.values()), (state.name, words)
            tags_seen.add(words)
        assert len(re.findall(r"\bsoft\b", state.html)) == state.html.count('<span class="tag soft">Active with the state</span>'), state.name   # the class stands nowhere else on a page
    assert {"Active with the state", "Inactive with the state", "Name and place match", "Only the name matches", "Similar name only"} <= tags_seen   # the pages really show the tags


def test_a_card_reads_top_to_bottom_in_the_order_andres_gave_and_its_fold_is_closed():
    # Dec 18 and 24, 2026: name, the trade-name pill, the addresses beside a pin (a location in or near the typed place first, else the principal one), the fold of the other locations, the tags, the
    # license line, one sentence when nothing above it explains the match, and the sources in view, each with the day it was fetched. A license's source and a location's wait in one closed fold.
    # It fails if a part of the card is moved, if the company's own source goes behind a tap again, or if the reasons come back onto the card. The template is read, so the order holds for every card.
    card = (WEB / "templates" / "_candidate.html").read_text()
    parts = ["<h2>", '<p class="trades-as">', '<p class="about">', '(("location", "principal") if leads else ("principal", "location"))', '<p class="where-label">{{ candidate.sites.label }}</p>', "links.address_row(candidate.street, candidate.place, ", '<details class="fold sites">', '<p class="tags">',
             '<p class="license">', '<p class="reason as-recorded">', '<div class="card-sources">', "links.record_link(candidate.source, candidate.document_number)", "{{ candidate.source.fetched_line }}", "links.trade_source(candidate.trade_source, ",
             '<details class="fold more-sources">', "links.about_source(about)", "links.trade_source(about_trade, ", "{{ candidate.licenses[0].fetched_line }}", "{{ links.record_source(record) }}"]
    places = [card.index(part) for part in parts]
    assert places == sorted(places) and all(card.count(part) == 1 for part in parts)
    in_view = card[card.index('<div class="card-sources">'):card.index('<details class="fold more-sources">')]
    assert "<details" not in in_view and card.count("<details") == 2 and card.count("fetched_line") == 2   # the company's own record and its trade name's stand open, and every source has its day
    for macro, fact in (("record_source", "record"), ("about_source", "about"), ("trade_source", "source")):
        assert f"{{{{ {fact}.fetched_line }}}}" in re.search(rf"macro {macro}\(.*?endmacro", (WEB / "templates" / "_links.html").read_text(), flags=re.DOTALL).group()
    assert "candidate.why" not in card and "candidate.evidence" not in card and "candidate.mark" not in card   # the reasons are in the page's one fold, and the old bullets and the mark beside the name are gone
    # The head of a report lays the name, the pill and the address out in the same order, with the card's own classes, so one set of rules styles both (Dec 18, 2026).
    report = (WEB / "templates" / "report.html").read_text()
    head = [report.index(part) for part in ('<h1 class="company">', '<p class="trades-as"><span class="trade-name"><span class="trade-label">{{ w.LABEL_TRADES_AS }}</span>',
                                            "links.address_row(report.head_street, report.head_place)",
                                            '<section class="summary">')]
    assert head == sorted(head) and '<span class="tag' not in report    # the status is the first row under it (decision d46)
    row = re.search(r"\{% macro address_row\(street, place, aloud=w\.LABEL_ADDRESS\) -%\}(.*?)\{%- endmacro %\}", (WEB / "templates" / "_links.html").read_text(), flags=re.DOTALL).group(1)
    row = row[row.index('<p class="where">'):]                                # the markup, after the line that builds the map link from the same two values
    assert row.index("<svg") < row.index("street.text") < row.index("place.text") and 'aria-hidden="true"' in row   # the pin, the street, the city and state; the pin is not read aloud
    # Dec 18, 2026: with a street, the pin and both lines stand inside one link to a map, which opens and closes on the same condition.
    assert row.index("{% if map %}<a ") < row.index("<svg") and row.index("place.text") < row.index("{% if map %}</a>{% endif %}</p>") and row.count("<a ") == row.count("</a>") == 1
    assert 'target="_blank" rel="noopener noreferrer">{% endif %}<svg' in row and "aria-label" not in row   # no label of its own: a label would be read in place of the address (question Q147)
    assert row.index("place.text") < row.index('{% if map %}<span class="unseen">{{ w.MAPS_LINK_NOTE }}</span>{% endif %}</span>{% if map %}</a>')   # the unseen words end the link
    assert "w.title_case(street.text)" in row and "w.place_title_case(place.text)" in row and "{% if aloud %}" in row
    screen = without_comments(CSS).split("@media print")[0]
    rules = {selector.strip(): body for selector, body in re.findall(r"([^{}]+?)\s*\{([^{}]*)\}", screen)}
    assert "fill: none" in rules[".pin"] and "stroke: var(--teal)" in rules[".pin"]                  # a line icon in the look's teal, which is for lines
    assert "border-radius: var(--radius-pill)" in rules[".trade-name"] and "background: var(--chip)" in rules[".trade-name"] and "display: inline-flex" in rules[".trade-name"]   # as wide as its words, round ends, soft teal
    assert "font-weight: 600" in rules[".trade-name"] and "font-size: var(--text-sm)" in rules[".trade-name"] and "--text-sm: 0.9375rem" in CSS and "--text-lg: 1.25rem" in CSS   # 15 pixels, under the name's 20
    assert "text-transform: uppercase" in rules[".trade-label"] and "letter-spacing: 0.08em" in rules[".trade-label"] and "color: var(--chip-muted)" in rules[".trade-label"]
    assert "font-weight: 500" in rules[".where .street"] and "color: var(--muted)" in rules[".where .place"]
    # The street says "link" by a faint line in the color of the card's edge and a small teal arrow, a line drawing like the pin. The link sets no color
    # and no size of its own, so the street keeps its ink and the city its muted gray, and it is as tall as a thumb needs.
    link, road, arrow = rules[".map-link"], rules[".map-link .road"], rules[".out"]
    assert "color: inherit" in link and "text-decoration: none" in link and "min-height: var(--tap)" in link and "font" not in link
    assert "grid-column: 1 / -1" in link and "display: grid" in link and "grid-template-columns: auto minmax(0, 1fr)" in link   # the pin stays beside the two lines
    assert not [selector for selector in rules if selector not in (".map-link", ".map-link .road", ".map-link:hover .road") and re.search(r"\.where\s+a\b|\.map-link", selector)]   # no other rule names the link or a link beside the pin; the sheet's general rules for every link still apply
    # On paper the address is printed in words and nothing more: a source's address is printed beside its link, and a map is no source.
    paper = without_comments(CSS).split("@media print")[1]
    printed = {selector.strip(): body for selector, body in re.findall(r"([^{}]+?)\s*\{([^{}]*)\}", paper)}
    hidden = next(selector for selector, body in printed.items() if ".site-nav" in selector and "display: none" in body)
    assert {".open-report", ".read-back a", ".open-record"} <= {part.strip() for part in hidden.split(",")}   # a button and Edit are no use on paper
    assert "content: none" in printed[".map-link[href]::after"] and "display: none" in printed[".out"] and "text-decoration: none" in printed[".map-link .road"]
    assert paper.index('a[href^="http"]::after') < paper.index(".map-link[href]::after")
    assert all(part in road for part in ("text-decoration: underline", "text-decoration-color: var(--rule)", "text-decoration-thickness: 1.5px", "text-underline-offset: 4px"))
    assert re.search(r"\narticle \{[^}]*border: 1px solid var\(--rule\);", screen)   # the card's own line is that color
    assert "fill: none" in arrow and "stroke: var(--teal)" in arrow and "text-decoration" not in rules[".where .place"]
    assert "font-size: var(--text-sm)" in rules[".card-sources"] and "display: block" in rules[".fetched"]   # the day has a line of its own


def test_no_color_in_the_style_sheet_is_green_or_red():
    # A name can be innocent and the color still say "go" or "stop". Every color the sheet holds is read as a hue: a color with any
    # strength to it (saturation of a quarter or more) may not sit in the red or the green part of the color wheel. The palette is
    # a warm ink and its grays (too weak a color to count), and teal (hue 175 to 190 degrees, past the end of green at 170). A color is allowed in two written forms only, so that this
    # test reads every one: #rrggbb, and rgb() with three whole numbers and an optional alpha. Another color function fails here in
    # any letter case. A color by name, the system's own names included, is not read here:
    # colors_by_name() refuses it in every property except the seven of NEVER_A_COLOR, whose values cannot be a color.
    css = without_comments(CSS).lower()
    every_hex = re.findall(r"#[0-9a-fA-F]+\b", css)
    assert every_hex and all(len(color) == 7 for color in every_hex), [color for color in every_hex if len(color) != 7]   # no #rgb, #rgba or #rrggbbaa
    colors = {color.lower() for color in every_hex}
    for inside in re.findall(r"rgb\(([^)]*)\)", css):
        whole = re.fullmatch(r"\s*(\d+)\s+(\d+)\s+(\d+)\s*(?:/\s*[\d.]+\s*)?", inside)
        assert whole, inside                                                                        # no percentages, and nothing this test cannot turn into a hue
        colors.add("#" + "".join(f"{int(part):02x}" for part in whole.groups()))
    assert len(colors) >= 20
    assert not re.findall(r"\b(rgba|hsl|hsla|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)\(", css)   # and in no form it cannot read
    for color in sorted(colors):
        red, green, blue = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        hue, _, saturation = colorsys.rgb_to_hls(red, green, blue)
        degrees = hue * 360
        if saturation >= 0.25:
            assert not (degrees >= 330 or degrees <= 20), (color, round(degrees))                   # red
            assert not (70 <= degrees <= 170), (color, round(degrees))                              # green, from yellow-green to teal


def test_every_color_a_rule_uses_is_a_named_variable_and_every_variable_it_uses_exists():
    css = without_comments(CSS)
    rules = re.sub(r":root\s*\{.*?\}", " ", css, flags=re.DOTALL)                                   # everything but the blocks that name the variables
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", rules) and not re.findall(r"\b(rgba?|hsla?)\(", rules, flags=re.IGNORECASE)   # a rule takes its color from a variable, never from a number of its own
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    used = set(re.findall(r"var\(\s*(--[\w-]+)", css))
    assert used <= defined, sorted(used - defined)
    for group in ("--paper", "--ink", "--link", "--text-base", "--space-4", "--radius", "--shadow-card"):   # color, type, spacing, corner and shadow each have their names
        assert group in defined, group
    assert "prefers-color-scheme: dark" in css and "@media print" in css                            # the dark theme and the layout for paper


def test_main_text_and_links_meet_wcag_aa_contrast_in_both_themes():
    rows = preview_pages.contrast_table(CSS)
    assert {theme for theme, *_ in rows} == {"light", "dark"} and len(rows) == 2 * len(preview_pages.TEXT_PAIRS)   # every pair was found in both themes
    # The dark theme is measured only if its block was really read. A dark block spelled another way, or a dark color written in a form
    # theme_colors() does not read, would otherwise take the light theme's value without a word. So every color a pair uses must be set
    # by the dark block ITSELF, and in the light block too.
    needed = {name for _, text, background in preview_pages.TEXT_PAIRS for name in (text, background)} | {"--edge", "--teal", "--field"}
    own_dark = preview_pages.dark_colors(CSS)
    assert needed <= set(own_dark), sorted(needed - set(own_dark))
    assert needed <= set(preview_pages.theme_colors(CSS)["light"])
    assert len(re.findall(r"prefers-color-scheme", without_comments(CSS))) == 1                      # one dark block, the one that was read
    assert preview_pages.theme_colors(":root { --ink: #000000; }") == {"light": {"--ink": "#000000"}}   # with no dark block there is no "dark" answer at all
    for theme, what, text, background, ratio in rows:
        assert ratio >= 4.5, (theme, what, text, background, ratio)                                 # WCAG 2.1, success criterion 1.4.3 at level AA
    colors = preview_pages.theme_colors(CSS)
    for theme in ("light", "dark"):
        for line, background in (("--edge", "--paper"), ("--edge", "--surface"), ("--edge", "--field"), ("--teal", "--paper"), ("--teal", "--surface"), ("--teal", "--panel")):
            ratio = preview_pages.contrast(colors[theme][line], colors[theme][background])
            assert ratio >= 3, (theme, line, background, round(ratio, 2))                           # 1.4.11: a field's border and the focus ring, at 3 to 1


def test_nothing_sets_a_width_wider_than_a_phone_also_not_through_a_variable():
    # tests/test_web.py refuses `width: 40rem`. It does not see `width: var(--measure)`, so this test fills every variable in first.
    # A ceiling (max-width) cannot make a page wider than its screen and is allowed. A floor or a fixed width is allowed only as a
    # share of the screen or as a number of pixels a phone has.
    css = without_comments(CSS)
    values = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css))
    filled = re.sub(r"var\(\s*(--[\w-]+)\s*\)", lambda found: values[found.group(1)].strip(), css)
    declared = re.findall(r"(?<![\w-])((?:min-)?(?:width|inline-size))\s*:\s*([^;}]+)", filled)
    assert len(declared) >= 5                                                                       # the pattern still finds the sheet's widths
    for name, value in declared:
        value = value.strip()
        pixels = re.fullmatch(r"(\d+)px", value)
        assert value in ("100%", "34%", "auto") or (pixels and int(pixels.group(1)) <= 390), (name, value)
    breakpoints = re.findall(r"@media[^{]*\bwidth\s*[<>]=?\s*([\w.]+)", css)
    assert set(breakpoints) == {"40rem", "60rem"} and "100vw" not in css                            # two breakpoints, the second for the header's four links alone (a test below), and nothing as wide as the window plus its scroll bar


def declared(name: str, properties: str) -> list[tuple[str, str, str]]:
    # Every declaration of these properties, as (selector, property, value), in each rule whose selector ends in this name. The rules
    # inside an @media block count too. Only those for paper do not, because paper has a layout of its own.
    screen = without_comments(CSS).split("@media print")[0]
    rules = [(selector.strip(), body) for group, body in re.findall(r"([^{};]+)\{([^{}]*)\}", screen) for selector in group.split(",")]
    return [(selector, prop, value.strip()) for selector, body in rules if selector.endswith(name)
            for prop, value in re.findall(rf"(?<![\w-])({properties})\s*:\s*([^;]+)", body)]


def test_the_header_and_the_landscape_reach_both_edges_of_the_window():
    # Dec 23, 2026 (Andres). Both stood in a centered column, and on a laptop the page looked cut off. A browser decides how wide a
    # thing is drawn, so this test measures nothing. It reads the widths, side margins, side padding and `border-radius` that the sheet
    # gives the header, its row, the home page's main part, the hero and the landscape, in each rule whose selector ends in one of
    # those five names. They are typed out here, so a new one fails the test. It does not see a rule that reaches one of the five under
    # another name, such as `.home .wrap` or `body`, or another property that moves an edge, such as `align-self` or `transform`.
    # scripts/preview_pages.py, which is run by hand, measures the edges themselves in Chrome.
    keeps_away = r"(?:min-|max-)?(?:width|inline-size)|(?:margin|padding)(?:-left|-right|-inline[a-z-]*)?|border-radius"
    assert declared(".site-header", keeps_away) == [] and declared(".hero", keeps_away) == []
    assert declared(".site-header .wrap", keeps_away) == [(".site-header .wrap", "max-width", "none")]   # which lifts the ceiling that .wrap gives every column
    assert declared(".home main", keeps_away) == [(".home main", "max-width", "none"), (".home main", "padding", "0")]
    assert declared(".land", keeps_away) == [(".land", "padding", "var(--space-6) var(--gutter) 5.5rem")]   # this holds the search box away from the edges, and not the color behind it
    home = next(state for state in preview_pages.page_states() if state.name == "01_home").html
    hero = home[home.index('<section class="hero" id="search">'):home.index('<section class="band tint" id="checks">')]
    assert re.match(r'<section class="hero" id="search">\s*<div class="wrap wide">(?:(?!</?div).)*</div>\s*<div class="land" ', hero, flags=re.DOTALL)   # the hero's one column is closed before the landscape opens


def test_the_heading_and_its_sentence_have_the_column_that_gives_them_two_lines_and_one():
    # In the mockup Andres approved on Dec 17, 2026 the heading takes two lines on a laptop and the sentence under it takes one. In
    # Chrome this column gives them that. The app had 46rem for the heading and 40rem for the sentence, and they took three and two.
    # A browser counts the lines, so this test only holds the width.
    assert declared(":root", "--measure-heading") == [(":root", "--measure-heading", "56rem")]
    assert declared(".hero h1", "max-width") == [(".home .hero h1", "max-width", "var(--measure-heading)")]
    assert declared(".lede", "max-width") == [(".lede", "max-width", "var(--measure-heading)")]


def test_the_header_cuts_no_word_and_its_row_makes_room_in_two_ways():
    # A page may break a long name anywhere, and until Dec 23, 2026 the header could too, so a window 640 to 887 pixels wide squeezed
    # the four links and the button until "Contact" stood on two lines, as "Conta" over "ct". Now that no word of the header may break,
    # a full row would push the page sideways, so it makes room in two ways. The four links wait for 60rem, because with the name and
    # the button they need a window 888 pixels wide. And where the name and the button do not fit beside each other, in a very narrow
    # window or with the text set large, the button goes under the name. This test reads the sheet. scripts/preview_pages.py, which is
    # run by hand, measures the words and the page's width in Chrome.
    assert declared(".site-header", "overflow-wrap") == [(".site-header", "overflow-wrap", "normal")]
    assert declared(".site-header .wrap", "flex-wrap") == [(".site-header .wrap", "flex-wrap", "wrap")]
    sheet = without_comments(CSS)
    wide = re.search(r"@media \(width >= 60rem\) \{(.*?)\n\}", sheet, flags=re.DOTALL).group(1)
    assert [selector.strip() for selector in re.findall(r"([^{}]+)\{", wide)] == [".site-nav .section-link", ".site-nav .section-link:hover"]   # the second breakpoint is for the four links and nothing else
    assert re.findall(r"\.section-link[^{}]*\{([^{}]*)\}", sheet.replace(wide, "")) == [" display: none; "]   # and below it they are not drawn


class Outline(HTMLParser):
    """Reads a rendered page for its headings, its main part, its labels and its form fields."""

    def __init__(self):
        super().__init__()
        self.headings: list[int] = []
        self.mains = 0
        self.labels: set[str] = set()
        self.fields: list[dict] = []
        self.lang = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        elif tag == "main":
            self.mains += 1
        elif tag == "label":
            self.labels.add(attrs.get("for"))
        elif tag == "input" and attrs.get("type") != "hidden":   # a hidden field of a record link's form is no box: nothing is shown or typed
            self.fields.append(attrs)
        elif tag == "html":
            self.lang = attrs.get("lang")


def test_every_page_has_one_main_heading_headings_in_order_a_labelled_box_and_the_header_and_footer():
    for state in preview_pages.page_states():
        page = Outline()
        page.feed(state.html)
        assert page.lang == "en" and page.mains == 1, state.name
        assert page.headings[0] == 1 and page.headings.count(1) == 1, (state.name, page.headings)   # one h1, and it comes first
        for before, after in zip(page.headings, page.headings[1:]):
            assert after <= before + 1, (state.name, page.headings)                                 # a heading never skips a level on the way down
        for field in page.fields:
            assert field.get("id") in page.labels, (state.name, field)                              # every box has a label that names it
        assert '<a class="brand" href="/">' in state.html and f">{wording.APP_NAME}</a>" in state.html, state.name   # the name, and it leads back to the search
        assert state.html.count('<span class="beta">Beta</span>') == 1 and f'{wording.APP_NAME}</a> <span class="beta">Beta</span></div>' in state.html, state.name   # the public beta's tag, once, right after the name (Dec 17, 2026)
        if state.name == "01_home":                                                                 # the home page's header links to its own sections, and its button leads to the search box in the hero
            assert ('<nav class="site-nav"><a class="section-link" href="#checks">What Datum checks</a><a class="section-link" href="#how">How it works</a>'
                    '<a class="section-link" href="#help">Help shape it</a><a class="section-link" href="#contact">Contact</a><a href="#search">Check a company</a></nav>') in state.html
            for place in ("search", "checks", "how", "help", "contact"):
                assert state.html.count(f' id="{place}"') == 1, place                               # every link of the header leads to a section that exists, once
        else:
            assert f'<nav class="site-nav"><a href="/">{wording.NAV_NEW_SEARCH}</a></nav>' in state.html, state.name
        assert '<a class="skip" href="#main">' in state.html and '<main id="main"' in state.html, state.name
        assert state.html.count(wording.DISCLAIMER) == 1, state.name                                # the disclaimer, once: in the footer, or at the end of a report
        if "_report_" not in state.name:
            assert f'<footer class="site-footer">\n<div class="wrap"><p>{wording.DISCLAIMER}</p>\n<p class="colophon">' in state.html, state.name
            assert state.html.count('<a href="mailto:hello@datumriskservices.com">hello@datumriskservices.com</a> <a href="/terms">Terms</a> <a href="/privacy">Privacy</a></p></div>\n</footer>') == 1, state.name   # the footer ends with Datum's own contact address and the two pages of Dec 17, 2026
            assert re.findall(r'<footer.*?</footer>', state.html, flags=re.DOTALL)[0].count("<a ") == 3, state.name
        else:
            # A report ends with its own disclaimer, how a business gets a mistake put right, and the two pages (Andres, Dec 26, 2026), and has no footer.
            assert "<footer" not in state.html and state.html.count("mailto:") == 1, state.name
            assert ('Is something about your business wrong? Write to <a href="mailto:hello@datumriskservices.com">hello@datumriskservices.com</a> and we will check it.</p>\n'
                    '<p class="colophon"><a href="/terms">Terms</a> <a href="/privacy">Privacy</a></p>') in state.html, state.name


def test_the_new_interface_text_is_held_in_wording_and_says_nothing_about_a_company():
    # Typed out here, so a change to any of them is a change to this test too. The home page shows the example once, under the box.
    new_text = (wording.NAV_NEW_SEARCH, wording.SKIP_TO_CONTENT, wording.SEARCH_EXAMPLE, wording.SEARCH_BUSY)
    assert new_text == ("New search", "Skip to content", "For example: florida power and light juno beach", "Searching…")
    banned = re.compile(r"\b(" + "|".join(W4_WORDS) + ")", re.IGNORECASE)
    for text in new_text:
        assert not banned.findall(text), text
    home = next(state for state in preview_pages.page_states() if state.name == "01_home").html
    assert home.count(wording.SEARCH_EXAMPLE) == 1 and home.index(wording.SEARCH_HINT) < home.index(wording.SEARCH_EXAMPLE) < home.index('<button type="submit"')


def test_every_search_form_says_right_after_its_button_that_a_search_agrees_to_the_terms():
    # Decision d60. No checkbox: the form still sends the note alone, so nobody has to tap more and a program can still search.
    line = '</button>\n<small class="agree">By searching, you agree to our <a href="/terms">terms</a>. Check the official record before you rely on it.</small>\n</form>'
    forms = 0
    for state in preview_pages.page_states():
        assert state.html.count('action="/search"') == state.html.count(line), state.name
        forms += state.html.count(line)
    assert forms > 3 and "checkbox" not in (WEB / "templates" / "_form.html").read_text()


def test_the_one_script_reads_nothing_that_was_typed_sends_nothing_and_holds_no_word_of_its_own():
    # Rule W6: the note goes to the extraction step and nowhere else. The script only changes the button's label, so its code may not
    # touch a field's contents, the network, or anything a browser keeps. This reads the code with its comments removed.
    code = re.sub(r"/\*.*?\*/|//[^\n]*", " ", (WEB / "static" / "datum.js").read_text(), flags=re.DOTALL)
    for forbidden in (".value", "FormData", "fetch", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage", "sessionStorage",
                      "indexedDB", "cookie", "console", "innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval", "Function(", "import",
                      "location", "history", "navigator", "postMessage", "setTimeout", "setInterval", "input", "note"):
        assert forbidden not in code, forbidden
    assert re.findall(r"[\"\']([^\"\']*)[\"\']", code) == ["use strict", "submit", "button[data-busy]", "data-idle", "data-idle", "data-busy", "aria-busy", "true",
                                                         "pageshow", "button[aria-busy]", "data-idle", "aria-busy"]   # every piece of text in the code: names, and no sentence
    assert "`" not in code                                                                          # no text between backticks either, the third way to write a string
    for stops_a_form in ("preventDefault", "stopPropagation", "stopImmediatePropagation", "returnValue", "onsubmit", "return false", "disabled",
                         ".remove(", "replaceChildren", "replaceWith", ".type", ".action", ".method"):
        assert stops_a_form not in code, stops_a_form                                               # the ways of stopping a form that this list names. It is a list, not a proof:
    # the browser check in scripts/preview_pages.py taps Search twice and counts that the script let both taps through, and that check is run by hand.
    assert len(code.split()) < 120                                                                  # "a few lines", as the brief allows
    form = (WEB / "templates" / "_form.html").read_text()
    assert 'data-busy="{{ w.SEARCH_BUSY }}"' in form and form.count("<script") == 2                 # the label comes from wording.py, through the page
    assert '<form method="post" action="/search">' in form and 'type="submit"' in form              # and the form is a plain one, which a browser sends with no script
    assert [path.name for path in sorted((WEB / "static").glob("*.js"))] == ["back.js", "datum.js", "motion.js", "voice.js"]   # this script, the one that goes back to the results, the one that moves the home page and the microphone. The next three tests read those


def test_the_way_back_is_the_browsers_own_and_the_script_reads_and_keeps_nothing():
    # Decision d46. The whole code, typed out: it shows one line and presses Back. It fails on any other line in it.
    code = re.sub(r"/\*.*?\*/|//[^\n]*", " ", (WEB / "static" / "back.js").read_text(), flags=re.DOTALL)
    assert " ".join(code.split()) == ('(function () { "use strict"; var line = document.querySelector(".back"); if (!line || !window.navigation || !navigation.canGoBack) { return; } line.hidden = false; '
                                      'line.querySelector("button").addEventListener("click", function () { history.back(); }); }());')
    assert [path.name for path in TEMPLATES if "back.js" in path.read_text()] == ["report.html"]


def test_the_microphone_writes_what_it_heard_and_never_reads_the_box_sends_anything_or_presses_search():
    # Rule W6 for static/voice.js. It has to write into the box, so `.value` may stand in its code once, with something put into it, and
    # nowhere else. A person checks the words before they are sent, so nothing in it may submit the form or click a button.
    code = re.sub(r"/\*.*?\*/|//[^\n]*", " ", (WEB / "static" / "voice.js").read_text(), flags=re.DOTALL)
    assert re.findall(r"\S*\.value\b[^;]*;", code) == ["box.value = tidy(words).slice(0, box.maxLength);"] and code.count("value") == 1
    for forbidden in ("FormData", "fetch", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage", "sessionStorage", "indexedDB", "cookie", "console",
                      "innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval", "Function(", "import", "location", "history", "postMessage",
                      "MediaRecorder", "getUserMedia", "submit(", "requestSubmit", ".click(", "preventDefault", "stopPropagation", "returnValue", "return false", "disabled", "`", "'"):
        assert forbidden not in code, forbidden
    texts = re.findall(r"\"([^\"]*)\"", code)
    pattern = [text for text in texts if "\\d" in text or text == ")[a-z].* "]                       # the two pieces of the pattern for a house number
    assert len(pattern) == 2 and [text for text in texts if " " in text and text not in pattern] == ["use strict", " ", " ", " "]   # every other piece of text is a name, a street word or a digit: it holds no sentence
    form = (WEB / "templates" / "_form.html").read_text()
    said = set(re.findall(r'(data-[a-z]+)="\{\{ w\.VOICE_[A-Z]+ \}\}"', form))
    assert said == {text for text in texts if text.startswith("data-")} and len(said) == 9         # each sentence it can ask for is on the button, and each on the button is used
    assert '<button type="button" class="mic" hidden ' in form and code.count("button.hidden = false") == 2   # a page with no script never shows it
    assert code.index("if (!button || !(APPLE || (Listener && window.isSecureContext))) { return; }") < code.index("addEventListener")   # and it stops there, before it changes anything
    assert len(re.findall(r"\blisten\b", code)) == 2 and "if (current) { current.halt(); } else { listen(); }" in code   # its definition and one use: it starts from the tap and from nothing else
    assert code.count("focus") == 1 and code.index("if (APPLE) {") < code.index("box.focus()") < code.index("return;", code.index("if (APPLE) {"))   # the keyboard's place moves on iPhones and iPads only, before anything is in the box to send
    assert [path.name for path in TEMPLATES if "voice.js" in path.read_text()] == ["_form.html"]


def test_the_words_of_the_microphone_are_typed_out_here_and_say_nothing_about_a_company():
    words = (wording.VOICE_START, wording.VOICE_STOP, wording.VOICE_ASKING, wording.VOICE_LISTENING, wording.VOICE_CHECK, wording.VOICE_NOTHING, wording.VOICE_BLOCKED, wording.VOICE_UNABLE, wording.VOICE_KEYBOARD)
    assert words == ("Speak your search", "Stop listening", "Starting the microphone. If your browser asks, allow it.", "Listening. Say the business's name and where it is.",
                     "Check the words, then tap Search.", "Nothing was heard. Tap the microphone and try again, or type the name.",
                     "Your browser couldn't use a microphone. Make sure one is connected and allowed for this page, or type the name.",
                     "This browser can't listen right now. Type the name, or use the microphone key on your phone's keyboard.",
                     "Tap the microphone on your keyboard and say the business's name and where it is, or type it.")
    assert not re.search(r"\b(" + "|".join(W4_WORDS) + ")", " ".join(words), re.IGNORECASE)


def test_the_motion_script_reads_nothing_typed_sends_nothing_holds_no_word_and_is_off_for_reduced_motion():
    # Leg H1. static/motion.js is decoration for the home page. Rule W6 holds for it as for datum.js: its code may not touch a
    # field's contents, the network, or anything a browser keeps, and it may not stop the form or change what it sends. It does write the
    # search box's placeholder. This reads the code with its comments removed.
    code = re.sub(r"/\*.*?\*/|//[^\n]*", " ", (WEB / "static" / "motion.js").read_text(), flags=re.DOTALL)
    for forbidden in (".value", "FormData", "fetch", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage", "sessionStorage",
                      "indexedDB", "cookie", "console", "innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval", "Function(", "import",
                      "location", "history", "navigator", "postMessage", "setInterval", "textContent", "innerText", "src", "href",
                      "preventDefault", "stopPropagation", "stopImmediatePropagation", "returnValue", "onsubmit", "return false", "disabled",
                      ".remove(", "replaceChildren", "replaceWith", ".type", ".action", ".method", "submit", "keydown", "keyup", "keypress", "change", "form", "oninput", "onkey", "onchange", "onblur", "onfocus"):
        assert forbidden not in code, forbidden
    assert re.findall(r"addEventListener\(\s*\"([^\"]+)\"", code) == ["scroll"]                      # it listens to the scroll, and to nothing a person types or sends
    assert "`" not in code and "'" not in code                                                      # every piece of text is between double quotes, and is listed here:
    assert re.findall(r"\"([^\"]*)\"", code) == [
        "use strict", "(prefers-reduced-motion: reduce)", "IntersectionObserver", "motion",
        ".band .head, .band .card, .band .fine, .faq details, .portrait, .closing", "in", "0px 0px -6% 0px", "reveal", "--d", "s", "in",
        "div", "progress", "aria-hidden", "true", ".steps", "--sp", "0", "--p", "--steps", "scroll",
        "[data-typing]", "#note", "data-typing", "|", "placeholder", "placeholder", " "]                           # names, selectors and numbers. No sentence, and no example: those come from the page
    guard = 'var less = window.matchMedia("(prefers-reduced-motion: reduce)"); if (less.matches || !("IntersectionObserver" in window)) { return; }'
    flat = " ".join(code.split())
    assert guard in flat and flat.index(guard) < flat.index("classList.add")                       # the first thing it does is stop, before it changes anything, when less motion was asked for. Word for word: a `!` before less.matches would turn it round
    assert "function measure() { waiting = false; if (less.matches) { return; } var most" in flat  # it asks again before the numbers are set, and after the flag is put back so the next scroll is still heard
    assert '(function type() { if (less.matches) { box.removeAttribute("placeholder"); return; } var text' in flat   # and before each typed letter, where it takes the placeholder away and ends
    assert code.count("setAttribute") == 2 and code.count("setProperty") == 4 and code.count("removeAttribute") == 1                       # it writes one placeholder, one aria-hidden and four numbers for the style sheet
    assert len(code.split()) < 420                                                                  # "one small file"
    home = (WEB / "templates" / "index.html").read_text()
    assert home.count('<script src="/static/motion.js" defer></script>') == 1 and "data-typing=\"{{ s.TYPING_EXAMPLES|join('|') }}\"" in home
    assert [path.name for path in TEMPLATES if "motion.js" in path.read_text()] == ["index.html"]   # only the home page loads it
    assert site_text.TYPING_EXAMPLES == ("florida power and light juno beach", "publix super markets 33811")   # typed out, with no bar inside one. Real companies, so that whoever types one finds it (question Q124)
    assert wording.SEARCH_EXAMPLE.endswith(site_text.TYPING_EXAMPLES[0])
    css = without_comments(CSS)
    still = re.findall(r"@media \(prefers-reduced-motion: reduce\)\s*\{((?:[^{}]*\{[^{}]*\})+)\s*\}", css)
    assert len(still) == 3                                                                          # the spinner's block of leg E1, the microphone's, and this leg's
    moving = [selector for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if re.search(r"transition|animation|var\(--(p|sp|steps|d)\)", body)]
    moving = sorted({part.strip() for selector in moving for part in selector.split(",")})
    spinner = 'button[aria-busy="true"]::before'                                                    # leg E1's turning ring on the Search button, the one thing that moves on every page
    assert re.search(re.escape(spinner) + r"\s*\{[^}]*animation: turn ", css) and spinner + " { animation: none; }" in still[0]   # the ring really turns, and it is answered in its own block, the first one
    moving.remove(spinner)
    assert ".mic.on { animation: none; " in still[1]                                               # the microphone's pulse while it listens is answered in the second block
    moving.remove(".mic.on")
    assert len(moving) == 8 and ".motion .hero h1 span" in moving                                   # the pattern finds the rules that move by a transition, an animation or one of the script's four numbers
    assert [part for part in moving if not part.startswith((".motion", ".progress"))] == []         # each needs the class the script sets, or is the line the script makes
    for needed in (".progress, .motion .steps::before { display: none; }", ".motion .reveal { opacity: 1; transform: none; transition: none; }",
                   ".motion .land::before, .motion .land::after, .motion .land form, .motion .hero h1 { transform: none; }",
                   ".motion .hero h1 { opacity: 1; }", ".motion .hero h1 span { background-position: 0 0; }"):
        assert needed in still[2], needed                                                           # if the setting is turned on later, these five rules answer it
    for part in moving:
        assert re.search(re.escape(part) + r"\s*[,{]", still[2]), part                               # and every other rule the pattern finds, a later one included, has its selector in that block
    home_page = next(state for state in preview_pages.page_states() if state.name == "01_home").html
    assert not re.findall(r'class="[^"]*\b(reveal|motion)\b', home_page) and "progress" not in home_page and "placeholder" not in home_page   # the page as it is sent hides nothing: with scripts off it is whole


def test_the_sites_footer_and_its_two_offer_links_are_typed_out_here_and_its_words_hold_no_banned_word():
    # Leg H1. Typed out here, so a change to any of them is a change to this test too. The contact address is Datum's own, at Datum's
    # own domain. The words of the two offers are typed out in the test of the home page's claims below.
    assert (site_text.COPYRIGHT, site_text.PLACE, site_text.CONTACT_EMAIL, site_text.CONTACT_MAILTO) == (
        "© 2026 Datum", "Jacksonville, Florida", "hello@datumriskservices.com", "mailto:hello@datumriskservices.com")
    assert site_text.SURVEY_URL == "https://docs.google.com/forms/d/e/1FAIpQLSd7qHP60lcCptoag9YjJGJrNO9ff2u0FhBUi7Dl5fROVkF51A/viewform"   # the survey of decision d35
    assert site_text.CALL_MAILTO == "mailto:hello@datumriskservices.com?subject=15-minute%20call"    # and the call, which opens the visitor's mail program
    banned = re.compile(r"\b(" + "|".join(W4_WORDS) + ")", re.IGNORECASE)
    texts = every_text(site_text)
    assert len(texts) >= 60 and "Federal tax liens" in texts and "What does it cost?" in texts     # the texts held in a tuple are read too
    for text in texts:
        assert not banned.findall(text), text                                                       # rule W4 holds for the site's own words too


def every_text(module) -> list[str]:
    """Every piece of text a module's capital-letter names hold, also inside a tuple of tuples."""
    def inside(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, tuple):
            for part in value:
                yield from inside(part)
    return [text for name, value in vars(module).items() if name.isupper() for text in inside(value)]


def test_the_home_page_has_the_briefs_sections_in_order_the_real_search_form_and_no_sample_result():
    # Leg H1. The page is the calm look of docs/design/home_direction_b.html. Its hero holds the app's one search form, and nothing
    # on the page is a result: the mockup's example shortlist and example report cards are not built.
    home = next(state for state in preview_pages.page_states() if state.name == "01_home")
    assert home.status == 200
    order = [home.html.index(f'<section class="{kind}" id="{place}">') for kind, place in (
        ("hero", "search"), ("band tint", "checks"), ("band", "how"), ("band tint", "who"), ("band", "about"), ("band tint", "faq"), ("band", "help"), ("band", "contact"))]
    assert order == sorted(order) and home.html.count("<section") == 8                              # the eight sections of the brief, in its order, and no ninth. With the hero counted first and the mockup's example section `try` left out, the mockup has "Help shape Datum" fourth and the page has it seventh
    hero = home.html[order[0]:order[1]]
    assert '<form method="post" action="/search">' in hero and 'name="note"' in hero and home.html.count("<form") == 1   # the real search form, in the hero, once
    for sample in ("Example data", "Strong match", "Possible match", "I read that as", "HARBORLINE", "On file", "<article", "<ol class=\"app\"", "data-fill"):
        assert sample not in home.html, sample                                                      # nothing of the mockup's example shortlist or example report cards
    for unused in ("switch", "tablist", "bold", "classic", "Plus Jakarta", "Archivo"):
        assert unused not in home.html and unused not in without_comments(CSS), unused              # and nothing of its switcher bar or its two other looks
    offers = unescape(home.html[order[6]:order[7]])                                                 # the section "Help shape Datum", as the app draws it
    for reward, heading, sentence in OFFERS:
        assert offers.count(f'<p class="reward">{reward}</p><h3>{heading}</h3><p>{sentence}</p>') == 1, heading   # each offer once, with its own amount
    assert offers.count(f'<p>{site_text.HELP_INTRO}</p>') == 1 and offers.count(f'<p class="fine">{site_text.HELP_TERMS}</p>') == 1   # the intro above them, and the terms of the survey card under them
    assert home.html.count("<details") == 3 and home.html.count("<details open>") == 1              # three questions, each readable with no script
    assert home.html.count('<a href="/terms">Terms</a>') == 1 and home.html.count('<a href="/privacy">Privacy</a>') == 1   # the footer's two links, once each (Dec 17, 2026)


def test_what_the_home_page_claims_is_typed_out_here_so_a_change_to_a_claim_is_a_change_to_this_test():
    # Each claim below is one a reviewer checks against docs/decisions.json and docs/PROJECT_CONTEXT.md. A test that compared a
    # sentence with the constant it came from would pass when the constant changed, so these are typed out.
    assert [title for _, title, _ in site_text.CHECKS] == ["Business registration", "Contractor licenses", "Federal tax liens"]   # the three kinds of record version one shows
    assert site_text.CHECKS_NOTE == ("Public business records only. Datum looks up businesses, never a person. "
                                     "County liens and judgments, court cases, and UCC (Uniform Commercial Code) filings are not shown today.")
    assert site_text.HOW_HEADING == "Four steps" and len(site_text.HOW_STEPS) == 4                  # and no time is promised
    assert site_text.HOW_STEPS[1][1] == ("Names are messy. For a name, Datum lists the registered companies closest to what you typed and says how much of each record agrees. "
                                         "For an address, it lists the active companies whose principal address matches, unless too many companies match to list them.")
    assert site_text.HOW_STEPS[2][1] == "Registration status, inactive contractor licenses and federal tax liens tied to that business."
    assert "principal address" in wording.ADDRESS_HEADING and "match" in wording.ADDRESS_COMPARED and "registered there" not in " ".join(every_text(site_text))   # the step uses the app's own words for an address search
    assert "too many companies to list them" in wording.ADDRESS_TOO_MANY
    assert "correct" not in " ".join(every_text(site_text)) and not re.findall(r"\b(five|5)\b", site_text.HOW_STEPS[1][1])   # the app shows a list. It promises neither the right company nor a number of companies
    # Dec 18, 2026, after leg K1: a report lists a current and active license (wording.LICENSE_LABEL, the mart company_licenses) and flags a
    # current and inactive one (dbpr_license_inactive). The sentence says those two things and nothing about a license in any other status.
    assert site_text.CHECKS[1][2] == ("A Florida contractor license that names the company in the state's licensee file is listed with its number and expiration date "
                                      "when it is current and active and that date has not passed, and is shown as a flag when it is current and inactive.")
    assert "expiration date that had not passed" in wording.LICENSE_NOTE                            # the report's own words for the date half of the sentence
    assert "{license_number}" in wording.LICENSE_LINE and "expiration date" in wording.LICENSE_EXPIRATION and "current and active" in wording.LICENSE_NOTE   # the report's own words for what the sentence promises
    assert site_text.WHO_CARDS[0] == ("What Datum is", "A lookup of public business records. Every record it shows links to its official source.")
    assert site_text.WHO_CARDS[1] == ("What Datum is not", "It is not advice, and it gives no rating of a business. Datum is not a lender or a collections agency, "
                                                           "and it looks up businesses only, never an owner's personal finances.")
    # The sources of the locations and of the kind of business, and what a report does without a record of them (decision d59).
    assert site_text.FAQ[0][1].endswith("and the counties' business property tax rolls and the state's food store permits for a company's locations. The tax rolls and the licenses also say what kind of business it is.")
    assert site_text.FAQ[2] == ("What if Datum finds nothing?", "When no company matches, Datum says so. A report also says when it shows no federal tax lien, and it lists the sources it checked and some it did not. "
                                "Where Datum has no license, location or kind of business on record, the report leaves that part out. Finding no record does not mean nothing is on file anywhere.")
    (dates,) = [lines for heading, lines in site_text.MATCHING_SECTIONS if heading == "What the sources and dates are"]
    assert "Some links open the record itself. Others, such as those of federal tax liens, contractor licenses and most county tax records, open a page of the agency instead." in dates[0]   # wording.TAX_ROLL_PAGE: 439,000 of the 461,000 accounts have no page of their own
    assert wording.LICENSE_SEARCH_LINK == "DBPR's license search page"   # the report's own words for what the link of a license opens
    assert site_text.FAQ[1] == ("What does it cost?", "Looking up a company is free while Datum is in development.")   # a draft: question Q119
    assert site_text.ABOUT_PARAGRAPHS[1].endswith("Datum is built in Florida by Andres, an engineer who spent five years in small-business risk at American Express.")   # a draft: question Q118
    # The two offers are decision d35. Decision d38, of Dec 23, 2026, made both cards Home Depot cards and took away the survey card's limit of 50 responses.
    assert (site_text.SURVEY_REWARD, site_text.CALL_REWARD) == ("$10", "$50")
    assert (site_text.SURVEY_HEADING, site_text.CALL_HEADING) == ("Answer a 3-minute survey", "Talk with us for 15 minutes")
    assert (site_text.HELP_HEADING, site_text.SURVEY_BUTTON, site_text.CALL_BUTTON) == (
        "Help shape Datum, and get a gift card", "Take the survey", "Email us to set up a call")
    assert site_text.HELP_INTRO == ("We're building Datum around how contractors really check out new clients. "
                                    "If you run a licensed Florida trade or construction business, pick whichever works for you.")
    assert site_text.SURVEY_TEXT == "Six short questions about how you check out new commercial customers. Answer all six and get a $10 Home Depot e-gift card."
    assert site_text.CALL_TEXT == ("A phone call about the same questions. It's research, not a sales call, and there's nothing to buy. "
                                   "Afterward we send a $50 Home Depot e-gift card.")
    assert site_text.HELP_TERMS == "The survey card is one per business, for licensed Florida trade contractors. The survey form lists its full terms."
    everything = " ".join(every_text(site_text)).lower()
    assert not re.findall(r"\d\s?(%|percent)", everything)                                         # no share of anything
    for unsupported in ("customers trust", "users", "guarantee", "accurate", "instant", "real-time", "all 67", "every county", "court records are", "bankrupt"):
        assert unsupported not in everything, unsupported                                           # no customer count, no accuracy figure and no source Datum does not show


def test_each_card_of_what_datum_checks_has_its_line_icon_on_the_left_at_every_width_and_no_letter():
    # Dec 18, 2026 (Andres). The letters R, L and T are replaced by three line icons, whose paths are typed out here as he gave them,
    # less the small check mark at the foot of the page, which he removed the same day (question Q144): it fails if that mark comes back.
    # It fails if an icon is missing or redrawn, if a card gets another card's icon, if a letter comes back, if the icon is read
    # aloud, if the page gains another drawing or an img, picture or canvas element, or if a rule that names the card's or the square's own class lays it
    # out again. It does not see a rule under another selector, such as one on every .card of a section.
    drawing = 'viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"'
    icons = {
        "Business registration": '<path d="M8 4h11l6 6v18H8z"/><path d="M19 4v6h6"/><path d="M12 15h8M12 19h5"/>',
        "Contractor licenses": '<path d="M5 22h22"/><path d="M7 22v-3a9 9 0 0 1 18 0v3"/><path d="M13 10.5V7h6v3.5"/><path d="M16 7v8"/><path d="M4 25h24"/>',
        "Federal tax liens": '<path d="M4 12l12-7 12 7z"/><path d="M8 15v9M13.3 15v9M18.7 15v9M24 15v9"/><path d="M5 27h22"/>',
    }
    home = next(state for state in preview_pages.page_states() if state.name == "01_home").html
    checks = home[home.index('<section class="band tint" id="checks">'):home.index('<section class="band" id="how">')]
    cards = re.findall(r'<div class="card kind">.*?</div></div>', checks, flags=re.DOTALL)
    assert len(cards) == 3 and checks.count('class="card ') == 3
    for card, (title, paths) in zip(cards, icons.items(), strict=True):
        text = site_text.CHECKS[list(icons).index(title)][2].replace("'", "&#39;")   # as the page escapes an apostrophe
        assert card == (f'<div class="card kind"><span class="chip" aria-hidden="true"><svg {drawing} focusable="false">{paths}</svg></span>'
                        f'<div class="kind-text"><h3>{title}</h3><p>{text}</p></div></div>'), title   # the icon first, then the title and the sentence together
    assert not re.search(r'<span class="chip"[^>]*>\s*[A-Za-z]', checks)                             # no letter stands in a square any more
    assert home.count("<svg") == 6 and checks.count("<svg") == 3                                     # the three icons, the microphone, the mark in the header and the one in "About": no other art
    assert "<img" not in home and "<picture" not in home and "<canvas" not in home                  # and no picture of another kind
    sheet = without_comments(CSS)
    rules = [(match.start(), match.group(1).strip(), match.group(2).strip()) for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", sheet)]
    side_by_side = [(at, body) for at, selector, body in rules if selector == ".card.kind"]
    assert len(side_by_side) == 1 and "grid-template-columns: 60px minmax(0, 1fr);" in side_by_side[0][1] and "align-items: center;" in side_by_side[0][1]
    at = side_by_side[0][0]
    assert sheet[:at].count("{") == sheet[:at].count("}")                                           # outside every @media block: it holds on a phone
    assert sorted(selector for _, selector, body in rules if ".kind" in selector and "grid-template-columns" in body) == [".card.kind", ".cards.kinds"]   # no other rule lays a card out again: the second is the row of cards, not a card
    assert all("display" not in body and "grid-template" not in body and "flex" not in body for _, selector, body in rules if ".chip" in selector and selector != ".chip")   # and none moves the square
    chip = [body for _, selector, body in rules if selector == ".chip"]
    assert len(chip) == 1 and "width: 60px;" in chip[0] and "height: 60px;" in chip[0] and "border-radius: 14px;" in chip[0]   # a rounded square about 60 pixels wide


def test_on_a_phone_each_part_of_the_row_under_a_name_starts_its_own_line_with_no_dot_in_front():
    # Dec 17, 2026. At 390 pixels the document number and the city did not fit beside the match level on most cards, and a part
    # that did not fit moved to a line of its own with its dot in front: the line began with a stray dot and its words stood to the right of the name above. A
    # browser decides where a line breaks, so this reads the two things the fix is made of. It fails when a card's dot is put
    # back outside the element the phone rule hides, or when that rule is dropped or moved out of the phone-only block.
    for name in ("_address_candidate.html",):                              # a name search's card has no such row since Dec 18, 2026: its parts are lines of their own
        row = re.search(r'<p class="meta">.*?</p>', (WEB / "templates" / name).read_text(), flags=re.DOTALL).group(0)
        assert "·" in row, name                                            # the dot is still in the page, for a screen reader and for a copy
        assert "·" not in re.sub(r'<span class="sep">· </span>', "", row), name   # and every one of them is inside a .sep
    phone = re.search(r"@media \(width < 40rem\) \{(.*?)\n\}", without_comments(CSS), flags=re.DOTALL).group(1)
    rules = dict(re.findall(r"([^{}]+?)\s*\{([^{}]*)\}", phone))
    rules = {selector.strip(): body for selector, body in rules.items()}
    assert "display: block" in rules[".meta .part"]                        # each part on its own line
    assert "clip-path: inset(50%)" in rules[".meta .sep"] and "position: absolute" in rules[".meta .sep"]   # the dot is not drawn, and takes no room
    outside = without_comments(CSS).replace(phone, "")
    assert ".sep" not in outside                                           # on a wide screen the dot is drawn, between the parts of one line


def test_a_folds_summary_row_is_at_least_44_pixels_tall_and_every_fold_starts_closed_with_no_script():
    # Dec 17, 2026. A fold's row is a tap target, so it is held to the 44 pixels of --tap. scripts/preview_pages.py measures every tap
    # target on every page in Chrome at a phone's width and a laptop's, and that check is run by hand. This fails if the row's
    # minimum height is dropped or lowered, if --tap shrinks, if a template opens a fold, or if a fold is given a script.
    screen = without_comments(CSS).split("@media print")[0]                # paper has no tap, and its rule for the row is its own
    rules = {selector.strip(): body for selector, body in re.findall(r"([^{}]+?)\s*\{([^{}]*)\}", screen)}
    assert "min-height: var(--tap)" in rules[".fold > summary"]
    assert re.search(r"--tap:\s*2\.75rem;", CSS)                          # 2.75 times the browser's 16-pixel text: 44 pixels
    folded = [path for path in TEMPLATES if 'class="fold"' in path.read_text()]
    assert sorted(path.name for path in folded) == ["address.html", "report.html", "shortlist.html"]
    assert '<details class="fold more-sources">' in (WEB / "templates" / "_candidate.html").read_text()   # a card's own fold has a second class, and is held to the same rules
    folded.append(WEB / "templates" / "_candidate.html")
    for path in folded:
        text = path.read_text()
        assert not re.search(r'<details[^>]*\bopen\b', text), path.name   # closed until it is opened
        assert "<script" not in text.replace('<script src="/static/back.js" defer></script>', "") and not re.search(r"\bon[a-z]+=", text), path.name   # the browser's own element, and no script
    paper = without_comments(CSS).split("@media print")[1]
    assert re.search(r"details::details-content\s*\{[^{}]*content-visibility: visible", paper)   # paper prints what a fold holds ...
    assert re.search(r"@supports selector\(::details-content\)\s*\{\s*\.fold > summary\s*\{[^{}]*display: none", paper)   # ... and leaves off the row that opens it


def test_a_license_link_keeps_its_tap_height_and_a_licenses_source_stands_on_its_own_line():
    # Leg K1. The link to DBPR's search page is a tap target on a card and on a report, so its padding is held here; the 44 pixels
    # themselves are measured by hand with scripts/preview_pages.py, as for every other link.
    screen = without_comments(CSS).split("@media print")[0]
    rules = {selector.strip(): body for selector, body in re.findall(r"([^{}]+?)\s*\{([^{}]*)\}", screen)}
    assert "padding-block: 0.6rem" in rules[".licenses a, .license a"] and "display: inline-block" in rules[".licenses a, .license a"]
    assert "display: block" in rules[".licenses .registration"]
