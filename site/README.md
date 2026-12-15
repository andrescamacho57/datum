# site

This folder holds the public marketing page for datumriskservices.com. It is one self-contained file, `index.html`, with its styles inline and no build step. The only outside request it makes is for two Google Fonts.

The page is served by Cloudflare Workers static assets, as the project `datum-site` in Andres's Cloudflare account. It was first uploaded by hand on Dec 15, 2026, through Compute, then Workers & Pages, then Create application, then "Upload your static files". The custom domain datumriskservices.com is attached to that project under its Domains tab.

To publish a change, open the `datum-site` project in the Cloudflare dashboard, choose "New deployment", and upload this folder's `index.html`. The file must be named `index.html`, because that is the file a web server sends when a visitor asks for the bare domain.

Every sentence on the page must be true on the day it is published. The page names no customers, metrics, funding or staff, and it says the product is in development.
