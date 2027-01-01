# Datum on Railway: how it was deployed, and how to do it again

Datum has run on Railway since Dec 23, 2026, as the public beta of decision d37 in `docs/decisions.json`. Three addresses open it: datumriskservices.com, which is the main one, www.datumriskservices.com and app.datumriskservices.com. Nobody needs an access code, and there is no Cloudflare Access lock. The guide was written on Dec 17 as a plan. **Every step was then run between Dec 17 and Dec 24, 2026**, and on Dec 24 the text was corrected to match what happened. Use it to set the app up again, or to look up a setting.

Marks: ✅ seen on the live service, or read on the provider's own page (linked), 🟡 not confirmed, or an estimate, 🔴 an assumption.

## Who does each step

- 🧑 **Andres only.** The step buys something, holds a secret (a password, a key, a database address), or changes the live domain. No agent does these.
- 🤖 **Claude Code can do it** when you ask, as a pull request.

On Dec 23, 2026 Andres asked Claude to do the retry of step 7 and steps 8, 9 and 10, and said yes to each of them that day. Those yeses covered that day's steps and nothing later. Claude also ran the checks of step 6 and read the pages of step 11, which change nothing.

## The map

```
 Mac (data/export/*.csv.gz) ──scripts/load_railway.sh──▶ Railway Postgres (pg_trgm)
                                                                 ▲ private network
 GitHub main ──Dockerfile──▶ Railway app service "datum" ────────┘
                                 ▲
 datumriskservices.com ──────────┤
 www.datumriskservices.com ──────┤  Cloudflare DNS, "DNS only" (grey cloud): no tunnel, no Access lock
 app.datumriskservices.com ──────┘
```

The same project holds a third service, `refresh`, which `docs/refresh_railway.md` describes.

| # | Step | Who | Done in 2026 |
|---|---|---|---|
| 0 | Merge the pull requests this guide needed | 🧑 | Dec 17 |
| 1 | Account, Pro plan, usage limits | 🧑 | Dec 18 |
| 2 | Add Postgres | 🧑 | Dec 18 and 19 |
| 3 | Load the data from the Mac | 🧑 | Dec 19 |
| 4 | Add the app service | 🧑 | Dec 23 |
| 5 | Set its variables and settings, and deploy | 🧑 | Dec 23 |
| 6 | Check it on Railway's own address | 🧑 | Dec 23 |
| 7 | Point app.datumriskservices.com at Railway | 🧑 | Dec 23 |
| 8 | Turn off the Cloudflare Access lock and the tunnel | 🧑 | Dec 23 |
| 9 | Point datumriskservices.com and www at Railway | 🧑 | Dec 23 |
| 10 | Retire the old static page | 🧑 then 🤖 | Dec 23 and 24 |
| 11 | Check what a day costs | 🧑 | Dec 24 |

## What it costs

Read on Dec 24, 2026, on Railway's usage page and on the Claude Console's cost page. Both count days in UTC, so the day began at 7 PM Eastern on Dec 23, about when datumriskservices.com moved.

| Item | Rate | Measured | A month |
|---|---|---|---|
| Railway Pro plan | $20 a month, and it covers the first $20 of usage ✅ | | $20 |
| Railway usage | by the minute and the gigabyte | $0.31 on the first full day ✅: $0.23 for the app's and the database's memory and processor, the rest for the disk and its backups | 🟡 about $9 at that pace, inside the plan |
| Claude API, the extraction step | about $0.0002 a search until Dec 25 ✅, about $0.0003 since | $0.11 for the first 514 searches ✅ | 🟡 about $20 if every day reached `APP_MODEL_CALLS_PER_DAY` = 2,000 |
| **Total** | | | 🟡 **$20, plus up to about $20 on the API** |

- The plan had guessed $13 of usage a month and $0.0004 a search, so both came out lower.
- Since Dec 25, 2026 the extraction step reads a longer prompt (`docs/model_policy.md`, "The quick reading"), and a search costs about $0.0003. That is still under the plan's guess.
- No search was refused for passing a cap (`429` in the log). One of the 514 was stopped by the 20-second limit on a search. 🟡 It was almost certainly our own test of that limit, because it came two and a half minutes after pull request 159, which added the limit, was merged.
- 🔴 Most of those searches were our own tests. That is an assumption, because the log does not say who searched.
- 🟡 The store addresses and the nightly refresh will add to this. Decision d39 estimates about $7 a month for the refresh, nearly all of it on Snowflake. Read the pages of step 11 again once both run.

The hard usage limit of step 1 caps the Railway part at $40. The daily cap of step 5 holds the API part down, and it is not a hard ceiling: each release starts the day's count again from zero.

## What a merge does now

Every merge to `main` is a release. Railway deploys it once GitHub's checks on `main` pass (the **Wait for CI** switch of step 5), usually within two minutes, and it reaches all three addresses. Each deploy also starts both search limits again from zero, because the app counts them in memory. A change to a variable or a setting is different: Railway keeps it "staged" until someone selects **Deploy**.

## Step 0. Merge the pull requests this guide needed 🧑

Done on Dec 17, 2026: the spending caps, the terms and privacy pages, the Railway preparation and the Beta tag (pull requests 92 to 95). A new setup has nothing to do here, because all of it is on `main`.

## Step 1. Account, Pro plan and usage limits 🧑

**Why first.** A hard limit set before anything runs means a mistake cannot cost more than the limit.

1. Open https://railway.com and sign up with your GitHub account.
2. Choose the **Pro** plan and enter a card. This is the purchase.
3. Open https://railway.com/workspace/usage and select **Set Usage Limits**.
4. Set a **Custom email alert** at $25 and a **Hard limit** at $40. ✅ At the hard limit, Railway takes every service offline until you raise it (https://docs.railway.com/reference/usage-limits).

**Done when** the usage page shows both limits.

## Step 2. Add Postgres 🧑

1. Create a project, then add **PostgreSQL** to it ✅.
2. Look at the region in the service's settings before anything is loaded, and choose **US East**. ✅ Railway had chosen Amsterdam, for the database and later for the `refresh` service too. Moving an empty database is quick.
3. Open **Settings** > **Networking**, and add **Public Access** ✅. That creates `DATABASE_PUBLIC_URL`, an address your Mac can reach (https://docs.railway.com/databases/postgresql). It comes off again at the end of step 3.
4. Read the size of the volume, the disk that the database lives on: select the volume under the Postgres service, then **Settings** > **Size**. ✅ On Dec 25 it was 50 GB, the Pro plan's own size, so nothing had to grow. Grow a volume of less than 20 GB before a load. A reload with the stores needs about 16 GB for a few minutes ✅ (measured on the Mac that day, because the loader writes a second copy of every table before it swaps them), and since the search's lookup tables came in it needs about 4.5 GB more. ✅ Railway charges for the space used and not for the size, and a volume can grow but never shrink (https://docs.railway.com/volumes/reference).

**Done when** the Postgres service's Variables page (step 3 says how to open it) shows `DATABASE_URL` and `DATABASE_PUBLIC_URL`.

## Step 3. Load the data from the Mac 🧑

**Why you.** The address you paste holds the database's password, so no agent should see it.

**On a new database, one thing comes first.** 🤖 Ask Claude Code for a pull request that makes `scripts/load_railway.sh` run the two lines below before it loads. ✅ The first load of Dec 19 stopped with "No space left on device". The disk was fine. Postgres had split a large check among helper processes that share memory, and Railway gives a database 64 MB of shared memory (https://docs.railway.com/databases/postgresql). Both lines tell Postgres to use no helpers, the first for queries and the second for building indexes:

```sql
ALTER ROLE CURRENT_USER SET max_parallel_workers_per_gather = 0;
ALTER ROLE CURRENT_USER SET max_parallel_maintenance_workers = 0;
```

They belong in the script because it is the one place that handles the database's address safely. Do not paste the address into a plain `psql` command, where other programs on the Mac can read it. The live database has had both settings since Dec 19, and they stay in force, so a reload needs nothing. Railway also has a variable that raises the 64 MB. Leave it alone: Railway warns that a database whose variables are changed by hand loses its support.

`scripts/load_railway.sh` takes the target database's address as its first argument. Given `-` in its place, it asks for the address and reads it without showing it, which keeps it out of the shell's history and out of the list of running programs that any program on the Mac can read. It requires encryption and channel binding, which ties the login to the connection this Mac made, and refuses an address whose options could weaken either, turns on the `pg_trgm` extension the name search needs, then runs the existing loader, `src/datum/load_postgres.py`, against that address. The loader checks every exported file, loads into new tables, compares every row count with Snowflake's and swaps the tables in one step. The script never prints the address. If the loader cannot connect, its own error may name the host and the user, never the password.

**On a reload, three things come first, in this order.** Run the Snowflake scripts 23, 28, 29 and 31 and download their files, because the loader can't tell that an export is old. When the export holds a kind of link between a record and a company that is new, changed or was never sampled, have a sample of the links checked (question Q157 in `docs/open_questions.md`), and don't go on before that is settled. Then add **Public Access** again (step 2, point 3) and select **Deploy**, because the last load ended by removing it. Do that right before you copy the address, so that the database is open no longer than the load needs.

In the VS Code terminal. First copy the value of `DATABASE_PUBLIC_URL` in Railway. ✅ On Dec 25 the Postgres service showed no **Variables** tab, but its page still opened: take the address of the service's **Settings** page and write `variables` in place of `settings`. The values are hidden, and **Copy value** appears when the mouse is over the line.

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

**To build only the search's lookup tables**, add `--only-name-lookup` behind the dash: `bash scripts/load_railway.sh - --only-name-lookup`. They hold every name of an active company beside the place it stands in (`src/datum/name_lookup.py`), and they are made from the tables that are in the database already, so no exported file is read and no other table changes. A full load builds them too. They need about 2.2 GB of the database's disk, and 4.5 GB for a few minutes when older ones are replaced.

**To load only the stores**, add `--only-places` behind the dash: `bash scripts/load_railway.sh - --only-places`. Run `dbt build --select company_places` and Snowflake script 31 first, and download the two folders that the script names. It loads `company_places`, swaps it in, and builds the lookup tables again, because the stores' names are in them, so it needs the same 4.5 GB for a few minutes. ✅ It ran against Railway on December 26, 2026, and took between 14 and 23 minutes.

Then close the database again, also when the load failed. The app reaches it over Railway's private network and needs no public address.

1. In the Postgres service, open **Settings** > **Networking**, select the trash icon beside the public address, then **Remove**. ✅ The address stops answering at once, before any deploy (tested on Dec 25).
2. Select **Staged** at the bottom of the page. It lists one change, the variable `DATABASE_PUBLIC_URL` being removed. Select **Deploy**, and reload the page first if the button is grey. ✅ Postgres restarts, and was back within 30 seconds.

✅ On Dec 19 `pg_trgm` could be turned on, and the login accepted channel binding. If the script ever says "pg_trgm could not be turned on", stop, because the search cannot work without it. The word in brackets says why. If it is `OperationalError`, the script could not connect or log in, so ask Claude Code why before loosening anything.

**Done when** the loader's table shows every "Postgres loaded" count equal to its "Snowflake exported" count, and Public Access is removed again. On Dec 19 `company_search` held 12,988,435 companies. The load of Dec 25 was the first with the stores, 500,535 records in `company_places` (a store on two lists has two), and it took about 45 minutes from the Mac. The site stayed up during it and showed the old data until the tables were swapped.

## Step 4. Add the app service 🧑

1. In the project, add a service from the GitHub repo `andrescamacho57/datum` ✅.
2. ✅ "Railway will always build with a Dockerfile if it finds one." The repo's `Dockerfile` is the recipe.
3. Check the region here too: **US East**, beside the database.

**Done when** the service appears in the project. Its first deploy fails until step 5: with no access code and nothing that says it is public, the app stops itself on purpose (rule W8).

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

Then, in the service's **Settings**:

1. **Source**: branch `main`, and **Wait for CI** switched on ✅. With it off, Railway would release a merge without waiting for GitHub's checks.
2. **Healthcheck Path**: `/healthz`.
3. **Restart Policy**: **On Failure**, with at most 10 tries ✅.
4. **Replicas**: 1. Both spending caps count in memory, so two copies would each allow the full amount. The lists of companies are in memory too, so a search answered by one copy would not find its list on the other (decision d44).

All four are set by hand, and the values are the ones the live app had on Dec 24, 2026. The repo once held a `railway.json` with the health check and the restarts. It was removed that day, because Railway applied it to every service in the project (question Q134).

Select **Deploy** ✅ ("Adding, updating, or removing variables, results in a set of staged changes that you must review and deploy"). When the button stays grey, reload the page.

**Done when** the deploy log ends with `Uvicorn running on http://0.0.0.0:` and a port, and the deploy shows as healthy.

## Step 6. Check it on Railway's own address 🧑

In the service's **Settings** > **Networking**, select **Generate Domain** ✅. It gives an address ending in `.up.railway.app`. On it:

1. `/healthz` shows `ok`.
2. The home page opens with no sign-in box, and "Beta" stands beside the Datum name.
3. The footer links to **Terms** and **Privacy**, and both open.
4. Search for `ferguson ac boynton beach`. FERGUSON AIR CONDITIONING & REFRIGERATION, INC. should be first (acceptance test A1).
5. Search ten other names and note how long each takes. ✅ On Dec 23 ten took 1.3 to 4.7 seconds, and all ten put the right company first.

A search waits for the model first and for the database second, and the two were measured on two days. On Dec 23 a note that never reached the database took about 3 seconds, so in an ordinary search most of the wait seems to be the model. On Dec 24 the model's part took about one second, while the slowest real name found, two initials and a very common word, took 11.4 seconds (`SEARCH_SECONDS` in `src/datum/web/limits.py`). So a very slow search is probably waiting for the database. 🟡 Nobody has tried yet whether more memory for Postgres shortens that.

**Done when** all five pass. Then remove the generated domain, so the app has only the addresses below.

## Step 7. Point app.datumriskservices.com at Railway 🧑

These steps work for any address.

1. In Railway, open the app service's **Settings** > **Public Networking** > **+ Custom Domain** ✅, type the address, and choose the port the deploy log shows.
2. Railway shows a `CNAME` and a `TXT` record. ✅ "Both records are required." Put both in Cloudflare's **DNS** tab (https://dash.cloudflare.com, `datumriskservices.com` > **DNS**), and set the `CNAME` to **DNS only** (the grey cloud). ✅ With the orange cloud, Cloudflare's SSL/TLS mode would have to be **Full**, and "Full (Strict) will not work as intended" (https://docs.railway.com/networking/domains/working-with-domains). DNS only avoids that. If the name already has an `A`, `AAAA` or `CNAME` record, change that one, because a name can point to one place only.
3. Never change or delete an `MX` or `TXT` record that is already there. They carry the domain's email, and the bare name has some of its own, so Railway's `TXT` is always added beside them.
4. ✅ Railway gets the HTTPS certificate itself. On Dec 23 that took under a minute for www and about five minutes for the bare domain.

**When the browser shows a certificate error.** ✅ On Dec 23 Railway's first try for `app` failed, and one **Try Again** beside the domain in Railway fixed it within a minute. Do not delete the domain and add it again: the certificate's issuer limits how often it is asked, and Railway may give the address a new target. Railway can also say "Cloudflare proxy detected" for a while after a record changes to DNS only. That is harmless, so trust the page in a browser.

**Done when** the address with `/healthz` behind it shows `ok`, and the home page opens with no sign-in page.

## Step 8. Turn off the Cloudflare Access lock and the tunnel 🧑

Done on Dec 23, 2026, and there is nothing to repeat. Until step 7 the app ran on the Mac, a Cloudflare tunnel carried visitors to it, and the lock kept strangers out. The lock was deleted, then the tunnel's program and the app on the Mac were stopped, and then the tunnel was deleted. The site kept opening, so the Mac can be off. `docs/hosting_cloudflare_tunnel.md` still says how that setup worked.

## Step 9. Point datumriskservices.com and www at Railway 🧑

Do step 7 again for each address, with these differences:

- **Search engines first.** https://app.datumriskservices.com/robots.txt must say `Allow: /`, and the source of the home page must not hold `noindex` (question Q135). ✅ Pull request 120 did this before the move.
- **The bare domain** takes a `CNAME` with the name `@`. ✅ "Railway supports CNAME Flattening", which Cloudflare does for a `CNAME` at the root, and DNS only works there too.
- **www** had no record at all and showed an error until it got its own.

The bare domain was offline for about five minutes, from the change until its certificate came.

**Done when** `https://datumriskservices.com` and `https://www.datumriskservices.com` show the app's home page with the Beta tag, and a search works.

## Step 10. Retire the old static page 🧑 then 🤖

Done on Dec 23 and 24, 2026, and there is nothing to repeat. datumriskservices.com used to show a static page from the Cloudflare project `datum-site`, whose source was the folder `site/`.

- The project was deleted for good. The three versions it held are in this repo's history, byte for byte, as `site/index.html` in commits `b198cf6`, `099ba38` and `0e96c8a`.
- Pull request 125 took the folder out of the repo, and pull request 128 moved its review rule to the app's home page.

So no older site is standing by. When the app is down, the fix is in Railway.

## Step 11. Check what a day costs 🧑

1. https://railway.com/workspace/usage shows the cost so far. Under the project's name, **Service** splits it between the app and the database.
2. https://platform.claude.com/spending/cost, with **Group by** set to **API key**, shows what the key of step 5 spent on each day.
3. In the Railway project, **Observability** > the logs, with the range at seven days, takes these searches:

| Search | What it finds |
|---|---|
| `logs{"429 Too Many"}` | A visitor or the whole app reached a cap. Many on one day means the caps may be too low, or someone is scripting the search |
| `logs{"the search failed"}` | A search the database could not finish, with the kind of error |
| `logs{"POST /search"}` | Every search, so a cost can be divided by it |

`404 Not Found` finds thousands of lines, and that is normal: bots try addresses that Datum does not have.

**Done when** both numbers are within the cost table above.

## To lock it again, or turn it off

| What you want | What to do |
|---|---|
| Close it to the public, keep it running | Set `APP_ACCESS_CODE` to a new code and `APP_PUBLIC` to `no`, then deploy. Every page asks for the code again |
| Stop every model call at once | Remove `ANTHROPIC_API_KEY` and deploy. `APP_MODEL_CALLS_PER_DAY` cannot be 0, so `1` still lets one call a day through |
| Take it offline | First, in the app service's **Settings** > **Source**, select **Disable** beside "Auto deploys when pushed to GitHub", because the next merge would put the app back online. Look at the switch again a day later: on the `refresh` service it was found on again after it had been turned off (`docs/refresh_railway.md`). Then remove the app service's deployment. Postgres keeps running and billing (🟡 about $8 a month at the pace of Dec 24, inside the plan's $20) |
| Remove it all | Delete the three services, then the records of the three addresses in Cloudflare |

## What is still open

- 🟡 Whether Railway's proxy replaces an `X-Real-IP` header a visitor sends (question Q131). The daily cap bounds the cost either way.
- 🟡 The caps guard only searches. In public mode a script can open report pages, `/company/<document number>`, with no limit. That costs no model call, but it loads Postgres and the container, which Railway bills up to the $40 hard limit of step 1, and the limit then takes the app offline. A per-visitor limit on report pages is a follow-up.
- 🟡 Where the seconds of each search go. The app does not log the model's part and the database's part apart yet, and that comes before any decision on more memory.
- `scripts/load_railway.sh` does not run the two lines of step 3 yet. Only a new database needs them.
