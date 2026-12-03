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
from html.parser import HTMLParser          # reads a rendered page's tags
from pathlib import Path                    # the app's templates and static files

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:            # scripts/ is not a package, so its folder goes on the import path
    sys.path.insert(0, str(SCRIPTS))

import preview_pages                        # noqa: E402  scripts/preview_pages.py: every page state, and the contrast arithmetic
import datum.web.app as web                 # noqa: E402
from datum import wording                   # noqa: E402

WEB = Path(web.__file__).resolve().parent   # src/datum/web/
TEMPLATES = sorted((WEB / "templates").glob("*.html"))
SHEET = WEB / "static" / "datum.css"
CSS = SHEET.read_text()
W4_WORDS = ("clean", "safe", "risky", "trustworthy", "reliable", "credit", "score", "recommend")   # typed out, not read from wording.py

# Words that would make a look into a judgment about a company. No class in a template, no selector in the style sheet and no
# color keyword may be one of them, or be built from one (`flag-danger`, `is_safe`). The brief names the first six.
VERDICT_WORDS = {"success", "danger", "safe", "risky", "green", "red", "warning", "alert", "error", "good", "bad", "ok", "pass", "fail",
                 "positive", "negative", "amber", "yellow", "orange", "lime", "crimson", "tomato", "tick", "check", "cross", "shield",
                 "star", "score", "gauge", "meter", "rating", "grade", "trust", "trusted", "verified", "approved", "clear", "clean"}


def without_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", " ", css, flags=re.DOTALL)


def test_no_template_and_no_style_rule_names_an_address_outside_the_app():
    # A page may LINK to a source's own site, and that address comes from the data, inside {{ }}. What a page LOADS, and every
    # address typed into a template or a style rule, has to be the app's own: it starts with one slash, or with # for a place on the page.
    assert len(TEMPLATES) == 9
    for path in TEMPLATES:
        text = path.read_text()
        assert not re.findall(r"https?:|//[a-z0-9]", text, flags=re.IGNORECASE), path.name          # no address of another site, with or without its scheme
        for attribute, value in re.findall(r'\b(href|src|action|srcset|poster|data)\s*=\s*"([^"]*)"', text):
            from_the_data = re.fullmatch(r"\{\{[^}]+\}\}", value)                                   # a source's address, filled in from a Fact
            own = value.startswith(("/", "#")) and not value.startswith("//")
            assert from_the_data or own, (path.name, attribute, value)
            if attribute != "href":                                                                 # only a link may leave the app. Nothing is loaded or sent elsewhere
                assert own, (path.name, attribute, value)
    for path in sorted((WEB / "static").glob("*.*")):                                               # the style sheet, the tab's picture, and any script
        if path.suffix == ".md":
            continue                                                                                # the README says where each file came from, and is not loaded by a page
        text = without_comments(path.read_text()).replace('xmlns="http://www.w3.org/2000/svg"', "")   # the name of the SVG format, which a browser never fetches
        assert not re.findall(r"https?:|//[a-z0-9]", text, flags=re.IGNORECASE), path.name
        assert "@import" not in text, path.name
        for target in re.findall(r"url\(\s*[\"']?([^\"')]+)", text):
            assert target.startswith("/static/"), (path.name, target)                               # a font, from the app's own folder


def test_no_class_selector_or_color_is_named_for_a_verdict():
    def words(name: str) -> set[str]:
        return set(re.split(r"[-_\s]+", name.lower()))

    for path in TEMPLATES:
        for classes in re.findall(r'class\s*=\s*"([^"]*)"', path.read_text()):
            for name in classes.split():
                assert not words(name) & VERDICT_WORDS, (path.name, name)
        assert not re.findall(r"[✓✔✗✘★☆⚠⛔🛡]|&#x?[0-9a-f]+;|&(check|cross|star)[a-z]*;", path.read_text(), flags=re.IGNORECASE), path.name   # no tick, cross, star or shield drawn as a character
    css = without_comments(CSS)
    for name in re.findall(r"[.#]([A-Za-z_][\w-]*)\s*[^;{}]*\{", css) + re.findall(r"(--[\w-]+)\s*:", css):
        assert not words(name.lstrip("-")) & VERDICT_WORDS, name                                    # no selector and no variable named for a verdict
    for value in re.findall(r":\s*([^;{}]+);", css):
        assert not set(re.findall(r"[a-z]+", value.lower())) & VERDICT_WORDS, value                 # no color keyword such as green or red, in any rule
    assert not re.findall(r"content\s*:\s*[\"'][^\"']*[✓✔✗✘★☆⚠⛔🛡]", css)                          # and no such character drawn by a rule


def test_no_color_in_the_style_sheet_is_green_or_red():
    # A name can be innocent and the color still say "go" or "stop". Every color the sheet holds is read as a hue: a color with any
    # strength to it (saturation of a quarter or more) may not sit in the red or the green part of the color wheel. The palette is
    # ink and blue (hue 200 to 210 degrees), brass (about 40) and grays.
    css = without_comments(CSS)
    colors = set(re.findall(r"#[0-9a-fA-F]{6}\b", css))
    for red, green, blue in re.findall(r"rgb\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)", css):
        colors.add(f"#{int(red):02x}{int(green):02x}{int(blue):02x}")
    assert len(colors) >= 20 and not re.findall(r"#[0-9a-fA-F]{3,4}\b(?![0-9a-fA-F])", re.sub(r"#[0-9a-fA-F]{6}\b", "", css))   # every color is written in the six-digit form this test reads
    assert not re.findall(r"\b(hsl|hwb|lab|lch|oklab|oklch|color)\(", css)                          # and in no form it cannot read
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
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", rules) and "rgb(" not in rules                    # a rule takes its color from a variable, never from a number of its own
    defined = set(re.findall(r"(--[\w-]+)\s*:", css))
    used = set(re.findall(r"var\(\s*(--[\w-]+)", css))
    assert used <= defined, sorted(used - defined)
    for group in ("--paper", "--ink", "--link", "--text-base", "--space-4", "--radius", "--shadow-card"):   # color, type, spacing, corner and shadow each have their names
        assert group in defined, group
    assert "prefers-color-scheme: dark" in css and "@media print" in css                            # the dark theme and the layout for paper


def test_main_text_and_links_meet_wcag_aa_contrast_in_both_themes():
    rows = preview_pages.contrast_table(CSS)
    assert {theme for theme, *_ in rows} == {"light", "dark"} and len(rows) == 2 * len(preview_pages.TEXT_PAIRS)   # every pair was found in both themes
    for theme, what, text, background, ratio in rows:
        assert ratio >= 4.5, (theme, what, text, background, ratio)                                 # WCAG 2.1, success criterion 1.4.3 at level AA
    colors = preview_pages.theme_colors(CSS)
    for theme in ("light", "dark"):
        for line, background in (("--edge", "--paper"), ("--edge", "--surface"), ("--brass", "--paper"), ("--brass", "--surface"), ("--brass", "--panel")):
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
    assert set(breakpoints) == {"40rem"} and "100vw" not in css                                     # one breakpoint, and nothing as wide as the window plus its scroll bar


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
        elif tag == "input":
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
        assert f'<nav class="site-nav"><a href="/">{wording.NAV_NEW_SEARCH}</a></nav>' in state.html, state.name
        assert '<a class="skip" href="#main">' in state.html and '<main id="main"' in state.html, state.name
        assert state.html.count(wording.DISCLAIMER) == 1, state.name                                # the disclaimer, once: in the footer, or at the end of a report
        if "_report_" not in state.name:
            assert f'<footer class="site-footer">\n<div class="wrap"><p>{wording.DISCLAIMER}</p></div>' in state.html, state.name


def test_the_new_interface_text_is_held_in_wording_and_says_nothing_about_a_company():
    # Typed out here, so a change to any of them is a change to this test too. The home page shows the example once, under the box.
    new_text = (wording.NAV_NEW_SEARCH, wording.SKIP_TO_CONTENT, wording.SEARCH_EXAMPLE, wording.SEARCH_BUSY)
    assert new_text == ("New search", "Skip to content", "For example: acme roofing jacksonville", "Searching…")
    banned = re.compile(r"\b(" + "|".join(W4_WORDS) + ")", re.IGNORECASE)
    for text in new_text:
        assert not banned.findall(text), text
    home = next(state for state in preview_pages.page_states() if state.name == "01_home").html
    assert home.count(wording.SEARCH_EXAMPLE) == 1 and home.index(wording.SEARCH_HINT) < home.index(wording.SEARCH_EXAMPLE) < home.index("<button")


def test_the_one_script_reads_nothing_that_was_typed_sends_nothing_and_holds_no_word_of_its_own():
    # Rule W6: the note goes to the extraction step and nowhere else. The script only changes the button's label, so its code may not
    # touch a field's contents, the network, or anything a browser keeps. This reads the code with its comments removed.
    code = re.sub(r"/\*.*?\*/|//[^\n]*", " ", (WEB / "static" / "datum.js").read_text(), flags=re.DOTALL)
    for forbidden in (".value", "FormData", "fetch", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage", "sessionStorage",
                      "indexedDB", "cookie", "console", "innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval", "Function(", "import",
                      "location", "history", "navigator", "postMessage", "setTimeout", "setInterval", "input", "note"):
        assert forbidden not in code, forbidden
    assert re.findall(r"[\"\']([^\"\']*)[\"\']", code) == ["use strict", "submit", "button[data-busy]", "data-idle", "data-busy", "aria-busy", "true",
                                                         "pageshow", "button[aria-busy]", "data-idle", "aria-busy"]   # every piece of text in the code: names, and no sentence
    assert len(code.split()) < 120                                                                  # "a few lines", as the brief allows
    form = (WEB / "templates" / "_form.html").read_text()
    assert 'data-busy="{{ w.SEARCH_BUSY }}"' in form and form.count("<script") == 1                 # the label comes from wording.py, through the page
    assert '<form method="post" action="/search">' in form and 'type="submit"' in form              # and the form is a plain one, which a browser sends with no script
    assert [path.name for path in sorted((WEB / "static").glob("*.js"))] == ["datum.js"]            # one script, and no second one beside it
