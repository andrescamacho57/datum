# Deploying the public beta on Railway

Written on Dec 17, 2026, for decision d37 in `docs/decisions.json`: Datum opens as a public beta on Railway Pro, at both datumriskservices.com and app.datumriskservices.com, with no access code and no Cloudflare Access lock. **Nothing here has been run.** No account was created and nothing was deployed or bought. `docs/hosting_options.md` holds the measurements and prices this guide relies on, read on Dec 3, 2026.

Marks: ✅ read on the provider's own page (linked), 🟡 not stated on the pages read, or an estimate, 🔴 an assumption.

## Who does each step

- 🧑 **Andres only.** The step buys something, holds a secret (a password, a key, a database address), or changes the live domain. No agent does these.
- 🤖 **Claude Code can do it** when you ask, as a pull request.

## The map

```
 Mac (data/export/*.csv.gz) ──scripts/load_railway.sh──▶ Railway Postgres (pg_trgm, 16 GB volume)
                                                                 ▲ private network
 GitHub main ──Dockerfile──▶ Railway app service ────────────────┘
                                 ▲
 datumriskservices.com ──────────┤  Cloudflare DNS, "DNS only" (grey cloud): no tunnel, no Access lock
 app.datumriskservices.com ──────┘
```

| # | Step | Who | About |
|---|---|---|---|
| 0 | Merge the four pull requests this guide needs | 🧑 | 10 min |
| 1 | Account, Pro plan, usage limits | 🧑 | 10 min |
| 2 | Add Postgres | 🧑 | 5 min |
| 3 | Load the data from the Mac | 🧑 | 20 to 40 min |
| 4 | Add the app service | 🧑 | 5 min |
| 5 | Set its variables and settings, and deploy | 🧑 | 10 min |
| 6 | Check it on Railway's own address | 🧑 | 10 min |
| 7 | Point app.datumriskservices.com at Railway | 🧑 | up to an hour |
| 8 | Turn off the Cloudflare Access lock and the tunnel | 🧑 | 5 min |
| 9 | Point datumriskservices.com at Railway | 🧑 | up to an hour |
| 10 | Retire the static page under `site/` | 🧑 then 🤖 | 15 min |
| 11 | Watch the cost for a day | 🧑 | 5 min |

## Cost

| Item | Rate | Units | Monthly estimate |
|---|---|---|---|
| Railway Pro plan | $20 a month ✅ | 1 | $20 |
| Railway usage: Postgres memory, the volume, the app, egress | per `docs/hosting_options.md` | 1 GB of Postgres memory 🟡 | 🟡 about $13, which Pro's $20 may or may not cover |
| Claude API, the extraction step | 🟡 about $0.0004 a search (`docs/hosting_options.md`) | at most `APP_MODEL_CALLS_PER_DAY` = 2,000 calls a day | 🟡 at most about $0.80 a day, about $24 a month if the cap is reached every day |
| **Total** | | | 🟡 **$20 to $33 on Railway, plus at most about $24 on the API** |

The hard usage limit of step 1 caps the Railway part at $40. The daily cap of step 5 caps the API part.

## Step 0. Merge the pull requests this guide needs 🧑

**Why.** The app on `main` today still asks every visitor for the access code and has no spending caps. Railway builds from `main`.

Merge these four on https://github.com/andrescamacho57/datum/pulls. Three of them are a stack: each is built on the branch of the one below it, and every one targets `main`, so merge them from the bottom up, in this order (`docs/review_process.md`, "Size, stacks and the description"):

1. The spending caps (branch `feat/spending-cap`), the bottom of the stack. It adds the four `APP_SEARCH…`, `APP_MODEL…` and `APP_CLIENT_IP_HEADER` settings.
2. The terms and privacy pages (branch `feat/terms-privacy`). Its privacy page describes the address limit of the spending caps.
3. This one, the Railway preparation (branch `feat/railway-prep`), the top of the stack. It adds `APP_PUBLIC`, `railway.json` and `scripts/load_railway.sh`.
4. The Beta tag (branch `feat/beta-label`), at any point: it stands alone on `main`.

Until the lower ones are merged, GitHub's "Files changed" tab for an upper one also shows the layers below it. The conflicts between the three were resolved when they were stacked. The Beta tag, the check-mark brief (pull request 91) and the top of the stack, which holds the rows of all three, each add rows at the end of `docs/review_log.csv`, so whichever merges later shows a conflict in that one file, and the fix keeps every row.

**Done when** all four are merged and the checks on `main` are green.

## Step 1. Account, Pro plan and usage limits 🧑

**Why first.** A hard limit set before anything runs means a mistake cannot cost more than the limit.

1. Open https://railway.com and sign up with your GitHub account.
2. Choose the **Pro** plan and enter a card. This is the purchase.
3. Open https://railway.com/workspace/usage and select **Set Usage Limits**.
4. Set a **Custom email alert** at $25 and a **Hard limit** at $40. ✅ At the hard limit, Railway takes every service offline until you raise it (https://docs.railway.com/reference/usage-limits).

**Done when** the usage page shows both limits.

## Step 2. Add Postgres 🧑

1. Select **New Project** 🟡 (the pages read do not list the clicks), then **+ New** and **PostgreSQL** ✅.
2. Open the Postgres service, **Settings** > **Networking**, and add **Public Access** ✅. That creates `DATABASE_PUBLIC_URL`, an address your Mac can reach (https://docs.railway.com/databases/postgresql).
3. Grow the volume to **16 GB** in the Postgres service's settings 🟡 (the clicks are not on the pages read). A reload needs room for two copies of the 6.4 GB database (`docs/hosting_options.md`).

**Done when** the Postgres service's **Variables** tab shows `DATABASE_URL` and `DATABASE_PUBLIC_URL`.

## Step 3. Load the data from the Mac 🧑

**Why you.** The address you paste holds the database's password, so no agent should see it.

`scripts/load_railway.sh` takes the target database's address as its one argument. Given `-` in its place, it asks for the address and reads it without showing it, which keeps it out of the shell's history and out of the list of running programs that any program on the Mac can read. It requires encryption and channel binding, which ties the login to the connection this Mac made, and refuses an address whose options could weaken either, turns on the `pg_trgm` extension the name search needs, then runs the existing loader, `src/datum/load_postgres.py`, against that address. The loader checks every exported file, loads into new tables, compares every row count with Snowflake's and swaps the tables in one step. The script never prints the address. If the loader cannot connect, its own error may name the host and the user, never the password.

In the VS Code terminal. First copy the value of `DATABASE_PUBLIC_URL` from Railway's **Variables** tab.

```bash
cd ~/datum
```

```bash
bash scripts/load_railway.sh -
```

| Piece | What it does |
|---|---|
| `bash scripts/load_railway.sh` | Runs the script with bash |
| `-` | Tells the script to ask for the address. Paste it when it says "Paste the target database's address", then press Enter. Nothing shows while you paste, and that is how it should be |

Then, in Railway, remove **Public Access** from the Postgres service again. The app reaches the database over Railway's private network.

- 🟡 Railway's page does not name `pg_trgm`, and says its image "ships the modules that come with PostgreSQL", which `pg_trgm` is. If the script says "pg_trgm could not be turned on", stop: the search cannot work without it.
- ✅ On the Mac a full load took 11 minutes 53 seconds (leg D4). 🟡 Over the internet it takes longer.

**Done when** the loader's table shows every "Postgres loaded" count equal to its "Snowflake exported" count, with 12,988,435 for `company_search`, and Public Access is removed again.

## Step 4. Add the app service 🧑

1. In the project, select **+ New**, then the GitHub repo `andrescamacho57/datum` 🟡 (clicks not listed on the pages read).
2. ✅ "Railway will always build with a Dockerfile if it finds one." The repo's `Dockerfile` is the recipe, and `railway.json` says the same and adds the health check.

**Done when** the service appears in the project. Its first deploy may fail until step 5: that is expected.

## Step 5. Variables, settings, deploy 🧑

Open the app service's **Variables** tab and add each of these with **New Variable** ✅:

| Variable | Value | Why |
|---|---|---|
| `APP_PUBLIC` | `yes` | The public beta: no page asks for the access code. Only the exact lower-case word works; anything else keeps the code |
| `APP_ALLOW_OTHER_MACHINES` | `yes` | Every request to a container comes from another machine. Without it the app answers 403 to everyone |
| `DATUM_PG_DSN` | `${{Postgres.DATABASE_URL}}` | ✅ Railway fills in the database's private address. The word before the dot is your Postgres service's name |
| `ANTHROPIC_API_KEY` | your key | The extraction step. A key of its own for Railway makes its spending easy to see and to switch off |
| `APP_CLIENT_IP_HEADER` | `X-Real-IP` | ✅ Railway's proxy puts the visitor's address in this header (https://docs.railway.com/networking/public-networking/specs-and-limits). Without it every visitor would share one search count. Question Q131 |
| `APP_SEARCHES_PER_VISITOR` | `20` | Searches one address may run in the window |
| `APP_SEARCH_WINDOW_MINUTES` | `10` | The window |
| `APP_MODEL_CALLS_PER_DAY` | `2000` | Calls to the extraction step the whole app may make in one UTC day |

Leave out `APP_ACCESS_CODE` and `PORT`. Public mode needs no code, and ✅ "Railway will inject a `PORT` environment variable that your application should listen on" (https://docs.railway.com/reference/healthchecks), which the app's start command reads.

Then, in the service's **Settings** 🟡 (clicks not listed):

1. **Healthcheck Path**: `/healthz`. `railway.json` sets it too, but Railway's docs say new services cannot use that file any more (question Q134), so set it by hand as well.
2. **Replicas**: 1. Both spending caps count in memory, so two copies would each allow the full amount.

Select **Deploy** ✅ ("Adding, updating, or removing variables, results in a set of staged changes that you must review and deploy").

**Done when** the deploy log ends with `Uvicorn running on http://0.0.0.0:` and a port, and the deploy shows as healthy.

## Step 6. Check it on Railway's own address 🧑

In the service's **Settings** > **Networking**, select **Generate Domain** 🟡. It gives an address ending in `.up.railway.app`. On it:

1. `/healthz` shows `ok`.
2. The home page opens with no sign-in box, and "Beta" stands beside the Datum name.
3. The footer links to **Terms** and **Privacy**, and both open.
4. Search for `ferguson ac boynton beach`. FERGUSON AIR CONDITIONING & REFRIGERATION, INC. should be first (acceptance test A1).
5. Search ten other names and note how long each takes. Over a second: give Postgres more memory first.

**Done when** all five pass. Then remove the generated domain, so the app has only the two addresses below.

## Step 7. Point app.datumriskservices.com at Railway 🧑

**Why this order.** Today `app` is a record that the Cloudflare Tunnel made, pointing at your Mac. It has to go before Railway's record can take the name.

1. In the Zero Trust dashboard (https://one.dash.cloudflare.com), **Networking** > **Tunnels**, open `datum-mac` (or the name you gave it), the **Routes** tab, and delete the published application `app.datumriskservices.com` 🟡.
2. In https://dash.cloudflare.com, open `datumriskservices.com` > **DNS**. If a record named `app` is still there, delete it.
3. In Railway, the app service's **Settings** > **Public Networking** > **+ Custom Domain** ✅, type `app.datumriskservices.com`, and choose the port the deploy log shows.
4. Railway shows a `CNAME` and a `TXT` record. ✅ "Both records are required." Add both in Cloudflare's **DNS** tab, and set the `CNAME` to **DNS only** (the grey cloud). ✅ With the orange cloud, Cloudflare's SSL/TLS mode would have to be **Full**, and "Full (Strict) will not work as intended" (https://docs.railway.com/networking/domains/working-with-domains). DNS only avoids that.
5. ✅ Railway issues the HTTPS certificate itself, usually within an hour.

**Done when** `https://app.datumriskservices.com/healthz` shows `ok` and the home page opens with no Cloudflare sign-in page and no browser sign-in box.

## Step 8. Turn off the Cloudflare Access lock and the tunnel 🧑

**Why now and not earlier.** Until step 7, the lock was what kept strangers away from the app on your Mac.

1. Zero Trust dashboard > **Access controls** > **Applications**: delete `app.datumriskservices.com`.
2. **Networking** > **Tunnels**: delete the tunnel.
3. On the Mac, stop the app (Control and C in its terminal) and stop `cloudflared` from starting at login:

```bash
sudo cloudflared service uninstall
```

🔴 The command is in the program and not on the pages read (`docs/hosting_cloudflare_tunnel.md`, "How to turn it off").

```bash
pgrep cloudflared
```

**Done when** `pgrep cloudflared` prints nothing, and app.datumriskservices.com still opens (it is Railway now, not the Mac).

## Step 9. Point datumriskservices.com at Railway 🧑

**Why.** The bare domain today serves the static page from the Cloudflare Workers project `datum-site` (`site/README.md`). The app's home page replaces it.

1. Check that search engines may list the app's home page, because Google lists the static page at this address today (question Q135). First, https://app.datumriskservices.com/robots.txt must say `Allow: /`. Second, open https://app.datumriskservices.com, right-click the page, choose **View Page Source** and search the source for `noindex`, which must not be there. If either check fails, stop here, because the move would put that Google result at risk.
2. In https://dash.cloudflare.com, **Compute** > **Workers & Pages**, open `datum-site`, the **Domains** tab, and remove `datumriskservices.com` 🟡. That frees the name.
3. In Railway, add a second custom domain, `datumriskservices.com`, to the app service.
4. Add Railway's two records in Cloudflare's **DNS** tab: the `CNAME` with the name `@`, and the `TXT`. ✅ "Railway supports CNAME Flattening", which Cloudflare does for a `CNAME` at the root. Set it to **DNS only** as in step 7 🟡 (Railway's own example for a root domain shows the orange cloud; the grey one should work the same, with Railway's certificate).
5. Wait for Railway's certificate.

`www.datumriskservices.com` is not covered here. Add it the same way if you want it.

**Done when** `https://datumriskservices.com` shows the app's home page with the Beta tag, and a search from it works.

## Step 10. Retire the static page under site/ 🧑 then 🤖

Only after step 9's check passes.

1. 🧑 In **Workers & Pages**, open `datum-site` > **Settings** and delete the project 🟡.
2. 🤖 Ask Claude Code, in a session of its own, to retire `site/` now that step 9 is done. The change it makes:
   - removes the `site/` folder;
   - changes `tests/test_web_design.py`, whose footer test reads `site/index.html` today, so that it checks `src/datum/web/site_text.py` alone;
   - rewords the comments in `src/datum/web/site_text.py` that name `site/index.html` as the source of a sentence;
   - and, in a separate High-tier pull request, takes `site/` out of the Medium row of `REVIEW.md`.

   No ready-made prompt is saved here on purpose: `REVIEW.md` makes any saved brief for an unattended agent High tier, and such a brief travels in a pull request of its own.

**Done when** those pull requests are merged and `site/` is gone from `main`.

## Step 11. Watch the cost for a day 🧑

1. https://railway.com/workspace/usage after a day: what a month will cost, better than the estimate above.
2. The Claude Console's usage page for the key of step 5.
3. In Railway's logs, search for `429`: each one is a visitor or the whole app reaching a cap. Many on one day means the caps may be too low, or someone is scripting the search.

**Done when** both numbers are within the cost table above.

## To lock it again, or turn it off

| What you want | What to do |
|---|---|
| Close it to the public, keep it running | Set `APP_ACCESS_CODE` to a new code and `APP_PUBLIC` to `no`, then deploy. Every page asks for the code again |
| Stop every model call at once | Remove `ANTHROPIC_API_KEY` and deploy. `APP_MODEL_CALLS_PER_DAY` cannot be 0, so `1` still lets one call a day through |
| Take it offline | Remove the app service's deployment. Postgres keeps running and billing (about $11 a month 🟡) |
| Remove it all | Delete both services, then the two custom domains' records in Cloudflare |

## What is not proven

- 🟡 No image has been built or run on Railway. Docker is not installed on the Mac.
- 🟡 Whether Railway reads `railway.json` for a new service (question Q134). Step 5 sets the health check by hand either way.
- 🟡 Whether Railway's proxy replaces an `X-Real-IP` header a visitor sends (question Q131). The daily cap bounds the cost either way.
- 🔴 That `pg_trgm` can be turned on in Railway's Postgres. The script stops if it cannot.
- 🟡 That Railway's Postgres logs in with SCRAM, which channel binding needs. If step 1 of the script stops with `OperationalError`, ask Claude Code why before loosening anything.
- 🟡 The caps guard only searches. In public mode a script can open report pages, `/company/<document number>`, with no limit. That costs no model call, but it loads Postgres and the container, which Railway bills up to the $40 hard limit of step 1, and the limit then takes the app offline. A per-visitor limit on report pages is a follow-up.
- 🟡 The clicks for several screens, marked where they come up.
- 🟡 Memory Postgres needs for a sub-second search on Railway. Step 6 times it.
