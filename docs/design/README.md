# docs/design

This folder holds design references for the web app under `src/datum/web`. A design reference is a picture of what a page should look like. Nothing here is served, and no page of the app loads a file from this folder.

## home_direction_b.html

`home_direction_b.html` is the approved mockup of Datum's home page. Andres approved it on Dec 17, 2026, and it can be opened in a browser and compared with the built page. One thing was changed after the approval, the same day and at his request: the example names and example searches, which the next part describes. The look he approved does not depend on them, and nothing else in the file was touched.

The file shows one home page in three looks, with a bar at the top that switches between them.

| Look | Tab in the file | Used |
|---|---|---|
| Calm | B. Calm | Yes. This is the approved direction, and the only one the app is built from |
| Bold | A. Bold | No |
| Classic | C. Classic | No |

In a browser with scripts on, the file opens on the calm look, with "B. Calm" already chosen in the bar. Its markup starts on the bold look and its script switches to calm before the page is drawn, so a browser with scripts off shows bold. Adding `#calm` to the file's address asks for the approved look by name.

## What the app does not take from the mockup

- The switcher bar, and every style of the bold and classic looks.
- The example shortlist and the example report cards. They pair company names with findings that were invented for the picture. As approved, two of the three names were the name of a real registered company or within a legal ending of one. On Dec 17, 2026 Andres had all three swapped for invented names, HARBORLINE ROOFING LLC, HARBORLINE ROOFING & SHEET METAL INC and HARBORLINE ROOF CO, which is his answer to question Q122 in `docs/open_questions.md`. On that day no company and no trade name in the local copy of Florida's register began with HARBORLINE ROOF. The home page shows no sample results.
- The example searches the mockup types into its search box. As approved, one of them misspelled a real company's name. Since Dec 17, 2026 the three are "harborline roofing duval county", "pelican ridge plumbing st johns" and "harborlne roofing jacksonvile". On that day none of them matched a company in the local copy of Florida's register. The app's own example is the one in `src/datum/wording.py`.
- The "Terms" and "Privacy" words in the footer. Those pages are not written yet, and the app's footer links only to pages that exist.
- The fonts as a link to Google Fonts. The mockup loads them from fonts.googleapis.com and fonts.gstatic.com. The app serves its font files itself, from `src/datum/web/static/fonts/`, and links to no font host, because its pages may load nothing from another site.

Every sentence on the built page is checked against `docs/decisions.json` and `docs/PROJECT_CONTEXT.md` before it ships, so the built page's words can differ from the mockup's.
