# Static files of the web app

Everything a page loads is in this folder, so a contractor's phone asks Datum for it and never calls a third party. The app's Content-Security-Policy header forbids loading a style sheet, a script, a font or a picture from anywhere else, and it forbids a script written into a page.

| File | What it is | Where it came from |
|---|---|---|
| `datum.css` | The whole look of the app: one small design system, with named variables for color, type, spacing, corners and shadow, a light and a dark theme, and a layout for paper | Written in leg E1 (Dec 3, 2026). It replaced the four rules of leg C4 |
| `datum.js` | The app's one script, of a few lines. It changes the Search button's label to "Searching…" from the tap until the answer arrives, and stops a second tap from sending the note twice. It reads nothing that was typed and sends nothing. Every page works the same without it | Written in leg E1 (Dec 3, 2026) |
| `fonts/archivo-latin.woff2` | Archivo, the typeface of the headings. One file holds the weights 600 to 800 and the widths 75% to 100%, for the Latin alphabet | Downloaded on Dec 3, 2026 from `https://fonts.gstatic.com/s/archivo/v25/k3kQo8UDI-1M0wlSfdnoLmvDIaI.woff2`, the file Google Fonts serves for the request the public site makes. The file is unchanged. Its SHA-256 checksum is `4c98b9d490d1698ec95f2ff17a6c7d0e72691864c0c5d7bc2a2c161b45afe5ad` |
| `fonts/public-sans-latin.woff2` | Public Sans, the typeface of the body text. One file holds the weights 400 to 600, for the Latin alphabet | Downloaded the same day from `https://fonts.gstatic.com/s/publicsans/v21/ijwRs572Xtc6ZYQws9YVwnNGfJ7QwOk1.woff2`. The file is unchanged. Its SHA-256 checksum is `c1b6da516e0062e9c2f341b3a51dd2d621d946da72f06c6cfe05fd9d2dd8622d` |
| `fonts/ARCHIVO_OFL.txt` | Archivo's license, the SIL Open Font License 1.1, which allows the font to be copied and used as long as this notice travels with it | Downloaded the same day from the `ofl/archivo` folder of `github.com/google/fonts` |
| `fonts/PUBLIC_SANS_OFL.txt` | Public Sans's license, the same SIL Open Font License 1.1 | Downloaded the same day from the `ofl/publicsans` folder of `github.com/google/fonts` |
| `favicon.svg` | The small picture a browser shows on the app's tab: Datum's mark, a circle with a level line and a triangle under it | Copied on Dec 3, 2026 from the public site, `https://datumriskservices.com`, which holds it inside its own page |

## Why the colors and the typefaces are these

The public site at `https://datumriskservices.com` was read once, on Dec 3, 2026, and `datum.css` takes its palette and its two typefaces from it: a deep ink (`#1C2B36`), a warm paper (`#F6F7F5`), one blue for links and the button (`#2F5D7C`), and brass (`#A9853A`) for lines only. The site loads its fonts from Google Fonts. The app keeps a copy of the same two files here, because the app may make no request to a third party.

## Why Pico CSS is gone

Leg C4 styled the pages with Pico CSS 2.1.1, a ready-made style sheet of 83,319 bytes, and four rules of Datum's own (decision d20). The brief for leg E1 asked for Datum's own design system and said to keep Pico only if it still earned its place. It did not, for three reasons.

- The app uses about twenty kinds of HTML element, and the new design sets every one of them. Pico's rules for those elements would each have been overridden, and its own color variables would have had to be kept in step with Datum's in both themes.
- Pico decides the width of the page at five screen sizes, and its widest column is too wide to read a report in.
- One file of Datum's own is smaller than Pico was, and a reviewer can read all of it.

## Upgrading a font

Download the new file, replace the old one, and update its checksum in the table above, in a commit of its own. `tests/test_web_design.py` fails when a font file's checksum is not in this README.
