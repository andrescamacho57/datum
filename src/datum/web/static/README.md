# Static files of the web app

Everything a page loads is in this folder, so a contractor's phone asks Datum for it and never calls a third party. The app's Content-Security-Policy header forbids loading a style sheet, a script, a font or a picture from anywhere else, and it forbids a script written into a page.

| File | What it is | Where it came from |
|---|---|---|
| `datum.css` | The whole look of the app: one small design system, with named variables for color, type, spacing, corners and shadow, a light and a dark theme, and a layout for paper | Written in leg E1 (Dec 3, 2026). It replaced the five rules of leg C4. Leg H1 (Dec 17, 2026) changed its colors and typefaces to the calm look of the approved home page mockup, `docs/design/home_direction_b.html` |
| `datum.js` | The script of the search form, of a few lines, loaded by every page that has the form. A report and a page with no form don't load it. It changes the Search button's label to "Searching…" from the tap until the answer arrives. It reads nothing that was typed, sends nothing, and never stops the form from being sent. Every page works the same without it | Written in leg E1 (Dec 3, 2026) |
| `back.js` | One line on a report that a search led to, "Back to your results". It does what the browser's Back button does, and stays hidden when the page before it is not one of Datum's | Written for this app (decision d46) |
| `voice.js` | The microphone in the search box, on every page that has the form. The browser's own speech recognition (the Web Speech API) turns speech into words, and the script writes them into the box. It is free, needs no key, and sends Datum no recording. The button is shown only by a browser that can listen. On iPhones and iPads, where listening often hears nothing (WebKit bug 321436), the button opens the keyboard and points to the keyboard's own microphone. The script never reads the box, sends nothing and never sends the form: a person checks the words and taps Search | Written for this app (Dec 26, 2026) |
| `motion.js` | The home page's movement as it scrolls, with no library: sections fade up as they come onto the screen, the hero's hills drift, the search box shows an example being typed as its placeholder, a thin line across the top grows with the scroll, and a line draws across the four steps. It reads nothing that was typed, sends nothing, and never stops the form or changes what it sends. It does write the search box's placeholder. It does nothing at all for someone who asked their device for less motion, and it stops if that is asked for while the page is open, and the page is complete with scripts switched off. Only the home page loads it | Written in leg H1 (Dec 17, 2026), from the script inside the approved mockup, `docs/design/home_direction_b.html` |
| `fonts/instrument-sans-latin.woff2` | Instrument Sans, the typeface of the headings and the body text. One file holds the weights 400 to 600, for the Latin alphabet | Downloaded on Dec 17, 2026 from `https://fonts.gstatic.com/s/instrumentsans/v4/pxiTypc9vsFDm051Uf6KVwgkfoSxQ0GsQv8ToedPibnr0SZe1ZuWi3g.woff2`, the file Google Fonts serves for the request the mockup makes. The file is unchanged. Its SHA-256 checksum is `6219bc4bfdfc5d9b2201dcdf046218b122a758f932e25ed5f168f929b7ca2311` |
| `fonts/jetbrains-mono-latin.woff2` | JetBrains Mono, the look's typeface for small labels, such as the line above a heading on the home page. The home page is the first page to use it. One file holds the weights 400 and 500, for the Latin alphabet | Downloaded the same day from `https://fonts.gstatic.com/s/jetbrainsmono/v24/tDbv2o-flEEny0FZhsfKu5WU4zr3E_BX0PnT8RD8yKwBNntkaToggR7BYRbKPxDcwgknk-4.woff2`. The file is unchanged. Its SHA-256 checksum is `2c32b9b3ee358c119e210f6f5195f9bd34894d78a785ff2e95d60e718e400af4` |
| `fonts/INSTRUMENT_SANS_OFL.txt` | Instrument Sans's license, the SIL Open Font License 1.1, which allows the font to be copied and used as long as this notice travels with it | Downloaded the same day from the `ofl/instrumentsans` folder of `github.com/google/fonts` |
| `fonts/JETBRAINS_MONO_OFL.txt` | JetBrains Mono's license, the same SIL Open Font License 1.1 | Downloaded the same day from the `ofl/jetbrainsmono` folder of `github.com/google/fonts` |
| `favicon.svg` | The small picture a browser shows on the app's tab: Datum's mark, a circle with a level line and a triangle under it | Copied on Dec 3, 2026 from the public site that `https://datumriskservices.com` showed then, which held it inside its own page |

## Why the colors and the typefaces are these

Until leg H1 the app wore the palette and the two typefaces of the static page that datumriskservices.com showed until Dec 23, 2026: a deep ink, a warm paper, one blue and brass, set in Archivo and Public Sans. On Dec 17, 2026 Andres approved a new home page, the "calm" look of `docs/design/home_direction_b.html`, and `datum.css` now takes its colors and typefaces from that mockup: an off-white page (`#FBFAF5`), a soft dark ink (`#2E2F2C`), and one teal for lines (`#3F8F8A`), set in Instrument Sans with JetBrains Mono for small labels. Archivo and Public Sans are no longer used, and their files were removed.

The page, a card, the ink, the quiet text, a hairline, the button, the teal, the 10-pixel corner, the 14-pixel corner of the search box and the pill button are the mockup's. What follows is not.

- A link is `#286A76`. The mockup's darker teal, `#2F7F8C`, measures 4.43 to 1 against the page, and body text needs 4.5 to 1 (WCAG 2.1 level AA).
- The border of a field or a label is `#84867E`, because the mockup's hairline, `#E6E3D8`, is too faint to show where a field is. A hairline between two things still uses the mockup's color.
- Three colors have no counterpart in the mockup, because it has no report and no button under a pointer: the button under a pointer (`#151614`), and quiet text (`#C9CAC3`) and a link (`#A9D6D2`) on a report's summary panel.
- The small corner of a label and of a message box is 6 pixels, up from 4. The mockup's only labels of that kind, the match levels on its example shortlist, are pills, and it has no corner under 8 pixels.
- The dark theme is not in the mockup, which is light only. It is the same look turned over: a dark warm page, light ink, and a lighter teal.

The mockup loads its fonts from Google Fonts, on the hosts fonts.googleapis.com and fonts.gstatic.com. The app keeps a copy of the same two files here, downloaded from those hosts, because the app may make no request to a third party.

## Why Pico CSS is gone

Leg C4 styled the pages with Pico CSS 2.1.1, a ready-made style sheet of 83,319 bytes, and five rules of Datum's own (decision d20). The brief for leg E1 asked for Datum's own design system and said to keep Pico only if it still earned its place. It did not, for three reasons.

- The app uses about twenty kinds of HTML element, and the new design sets every one of them. Pico's rules for those elements would each have been overridden, and its own color variables would have had to be kept in step with Datum's in both themes.
- Pico decides the width of the page at five screen sizes, and its widest column is too wide to read a report in.
- One file of Datum's own is smaller than Pico was, and a reviewer can read all of it.

## Upgrading a font

Download the new file, replace the old one, and update its checksum in the table above, in a commit of its own. `tests/test_web.py` fails when a font file's checksum is not in this README.
