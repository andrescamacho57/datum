# Hosting Datum on Railway: what it needs, what it costs, and the clicks

**Since Dec 17, 2026 the steps to follow are in `docs/deploy_railway.md`**, for the public beta of decision d37, and its section "What it costs" has the real cost, read on Dec 24, 2026. This file keeps the measurements and the prices of Dec 3 that the plan relied on.

Written on Dec 3, 2026, in leg E2. **No account was created, nothing was deployed and nothing was bought.** This document covers Railway only, because decision d18 in `docs/decisions.json` chose it. Every price was read on the provider's own page that day and is marked ✅ (read today on the linked page), 🟡 (not stated on the pages read, or my estimate) or 🔴 (my assumption).

## The answer first

- **The database does not fit Railway's Hobby plan.** Hobby allows a volume (the disk a database lives on) of at most 5 GB ✅. The database is 6,362 MB today ✅, and a reload needs about twice that for a few minutes.
- **On Railway the plan that fits is Pro, at $20 a month** ✅, plus usage that I estimate at about $13 a month 🟡. Whether Pro's $20 covers that usage, as Hobby's $5 does, was not on the pages I could read 🟡. So plan for **$20 to $33 a month**.
- **The fallback the brief names is Supabase Pro for the database, at $25 a month** ✅, with the app alone on Railway Hobby at $5 ✅: **$30 a month**. It is the fallback and not the recommendation, because it splits Datum over two providers for no saving.
- **My recommendation: do not host yet.** Nobody but you uses the app, and `docs/hosting_cloudflare_tunnel.md` serves it from your Mac for $0 🟡. When a contractor needs it to be up while your Mac is asleep, take Railway Pro. The decision is yours, and it is question Q72 in `docs/open_questions.md`.
- **A host is not permission to show the app to a contractor.** That is Andres's call. The link hand checks passed on Dec 15, 2026 (`PROGRESS.md`, Day 12), and decisions d36 and d33 removed the 90% bar and a lawyer's review as gates before launch. One thing about hosting is new for the lawyer's review when it happens, and I flag it without deciding it: a host puts a copy of the source records on another company's servers. The terms questions already written down are in `docs/access/sunbiz.md`. That file says they concern resale in the later phases and do not block Phase 1, the contractor-facing checks, and nothing here changes that.

Decision d18's own revisit clause reads "At 100 lookups a day, or if the database outgrows the Railway plan." The second half has happened for the Hobby plan.

## What was measured

All on this Mac on Dec 3, 2026, with Postgres 17.12 and the data loaded in leg D4.

### The database and each index

`pg_database_size` and `pg_relation_size` are Postgres's own functions for the bytes a database or one table or index takes on disk.

| What | Kind | Size | Rows |
|---|---|---|---|
| **The whole database `datum_dev`** | | **6,362 MB** (6,670,735,027 bytes) | |
| `company_search` | table | 2,986 MB | 12,988,435 |
| `company_search_names` | table | 850 MB | 12,988,435 |
| `company_search_addresses` | table | 769 MB | 🟡 about 13.2 million (Postgres's estimate) |
| `company_search_pkey` | index, B-tree | 625 MB | |
| `company_search_name_key_trgm` | index, GIN trigram | 588 MB | |
| `company_search_names_name_key_trgm` | index, GIN trigram | 441 MB | |
| `company_search_addresses_house_number` | index, B-tree | 89 MB | |
| `company_flags` | table | 4.2 MB | 🟡 about 9,950 |
| `company_flags_document_number` | index, B-tree | 232 kB | |
| `source_coverage` and its index | table | 24 kB | 5 |
| `company_possible_matches` and its index | table | 8 kB | 0 |

- A B-tree is the ordinary index, which finds a value or a range of values. A GIN trigram index finds names that share three-letter pieces with what was typed, which is how the name search finds a misspelled name.
- 🟡 `company_search_name_key_trgm`, 588 MB, is the index on the wide table. Since leg C2 the name search reads the narrow table's index, and only the evaluation's comparison backend reads this one. Dropping it is a decision leg C2 left with you. It would bring the database to about 5,774 MB, which is still over Hobby's 5 GB.
- The exported files the database is loaded from are 469 MB on disk, compressed.

### The memory the search needs

| What | Measured | How |
|---|---|---|
| The app process | 90 MB | The resident memory (RSS, the memory a process really holds) of `python -m datum.web.serve` after it served a report |
| Postgres's own shared memory | 128 MB | `shared_buffers`, the default setting. It is the part of the data Postgres keeps in its own memory |
| Postgres's processes at rest | 29 to 44 MB | The sum of the RSS of its 7 processes |
| The name search, right after Postgres restarted | p50 169 ms, p95 408 ms, slowest 979 ms | 12 name searches |
| The name search, warm | p50 80 ms, p95 177 ms | 60 name searches |
| The address search | p50 25 ms, p95 150 ms | 20 address searches |

The p50 is the time that half of the searches beat, and the p95 is the time that 95 of every 100 beat. The target since leg C2 is a p95 under 1 second.

🟡 **What these numbers do not show.** This Mac has 16 GB of memory, and macOS keeps recently read parts of the database in memory that it does not count against Postgres. So the searches above were fast partly because the two indexes they read, 441 MB and 89 MB, were already in the Mac's memory. On a host, the database's container has to hold them itself. I could not measure the search inside a small container, because Docker is not installed on this Mac. My estimate is that Postgres needs **1 GB of memory** to keep the name search under a second, and 2 GB to be comfortable 🟡. The first thing to do after a deploy is to time ten searches.

## Railway's prices, read on Dec 3, 2026

Sources: https://railway.com/pricing and https://docs.railway.com/reference/pricing/plans

| What | Price or limit | Mark |
|---|---|---|
| Hobby plan | "$5/month, including $5 of monthly usage credits" | ✅ |
| Hobby, largest volume | 5 GB | ✅ (also https://docs.railway.com/reference/volumes) |
| Pro plan | $20 a month | ✅ |
| Pro, largest volume | 1,000 GB | ✅ |
| Whether Pro's $20 includes $20 of usage | not on the pages read | 🟡 |
| Memory | $10 per GB per month | ✅ |
| CPU | $20 per vCPU (virtual processor) per month | ✅ |
| Volume storage | $0.15 per GB per month, for the storage used | ✅ |
| Network egress (data sent out) | $0.05 per GB | ✅ |
| Building the image | "Service builds are free." | ✅ |
| Smallest hard usage limit | $10 | ✅ (https://docs.railway.com/reference/usage-limits) |

### Does a 5.5 GB database with its indexes fit the Hobby plan?

No. The brief asks about 5.5 GB, which was the size on Nov 24. It is 6,362 MB since leg D4, and either number is over the 5 GB limit of a Hobby volume. Three things make the real need larger still:

- Railway's volumes page says about 2 to 3% of a volume goes to the file system itself ✅.
- Postgres keeps a log of recent changes beside the data, up to 1 GB by default 🔴 (Postgres's default `max_wal_size`, which I did not read on Railway).
- 🟡 The loader asks Postgres for up to 1 GB of memory while it builds each index (`INDEX_MEMORY = "1GB"` in `src/datum/load_postgres.py`). On a database service held to 1 GB in all, the load may fail for lack of memory. Railway bills memory by use and does not hold a service to 1 GB, so there it costs a few cents more for the minutes of the load. On Supabase's Micro size, which has 1 GB, I could not test it.
- The loader builds new tables beside the old ones and swaps them in one step, so that a failed load never leaves the app reading half a table. A RELOAD therefore needs room for both copies, about 12.7 GB. The first load, into an empty database, needs one copy.

So the volume should have been **16 GB**: one copy, the second copy during a reload, the log, and room to spare. The next lines replace that number.

✅ **Read on Dec 25, 2026:** the volume was 50 GB from the start, because that is the Pro plan's own size. A reload with the 500,535 store records of leg N2 needed about 15.7 GB at its peak on the Mac, so 16 GB would have been too tight. The search's lookup tables add about 2.2 GB to each copy (measured on a test copy the same day).

### The monthly estimate on Railway Pro

| Item | Rate | Units | Monthly estimate |
|---|---|---|---|
| Pro plan | $20 a month ✅ | 1 | $20.00 |
| Volume | $0.15 per GB per month ✅ | 6.6 GB used most of the month (6,362 MB plus the file system's share) | 🟡 $1.00 |
| Postgres memory | $10 per GB per month ✅ | 🟡 1 GB | 🟡 $10.00 |
| App memory | $10 per GB per month ✅ | 0.09 GB measured ✅ | $0.90 |
| CPU, both services | $20 per vCPU per month ✅ | 🟡 0.05 vCPU on average: the app waits for a visitor nearly all the time | 🟡 $1.00 |
| Egress | $0.05 per GB ✅ | well under 1 GB: a page is a few kilobytes | 🟡 $0.05 |
| **Usage** | | | 🟡 **about $13** |
| **Total** | | | 🟡 **$20 if the plan covers its own $20 of usage, and about $33 if it does not** |
| Claude API, the extraction step | 🟡 about $0.0004 a search (the plan's figure) | 100 searches a day | 🟡 about $1.20 |

### The fallback: Supabase Pro for the database

The brief says to name Supabase Pro only if the database does not fit, and it does not fit Hobby. Source: https://supabase.com/pricing, read Dec 3, 2026.

| What | Price or limit | Mark |
|---|---|---|
| Pro plan | "from $25/month" | ✅ |
| Disk included | "8 GB disk size per project (then $0.125 per GB)" | ✅ |
| Compute included | $10 of compute credits, which cover one project on Micro compute: shared CPU, 1 GB of memory | ✅ |
| Next sizes | Small, 2 GB of memory, $15 a month. Medium, 4 GB, $60 a month | ✅ |
| Spending cap | "Spend caps are on by default on the Pro Plan." | ✅ |
| Pausing | "Projects on paid plans are not paused for inactivity." | ✅ |
| The `pg_trgm` extension the search needs | not named on the page I read | 🟡 |

- The database fits the 8 GB, with little to spare, and a reload would need about 13 GB for a few minutes, which is 5 GB more at $0.125: about $0.63 in a month when the disk stays that large.
- Supabase hosts the database only. The app would still run on Railway Hobby at $5 a month, where its usage of about $1 sits inside the plan's $5.
- **Total: about $30 a month** 🟡, over two providers, two bills and two sets of settings. Railway Pro alone is simpler and costs $20 to $33.

## The clicks and commands, for the day you decide to host

**Nothing below was run.** Railway's pages do not show every click, and each gap is marked 🟡.

### Before you start

- Legs E1 and E2 are merged, so `main` on GitHub holds the `Dockerfile`.
- The exported files are still in `~/datum/data/export/`. They are 469 MB and the loader reads them.
- You have chosen an access code that is NOT the one in your Mac's secrets file. A host keeps its own.

### Step 1. Create the account, the plan and the usage limit first

**Why first.** A hard limit set before anything runs means a mistake cannot cost more than the limit.

1. Open https://railway.com and sign up with your GitHub account.
2. Choose the **Pro** plan and enter a card. This is the purchase. The brief for leg E2 made it a stop condition for me, so it is yours.
3. Open https://railway.com/workspace/usage and select **Set Usage Limits**.
4. Set a **Custom email alert** at $25 and a **Hard limit** at $40 for Compute Usage. ✅ The smallest hard limit is $10.

✅ When the hard limit is reached, "all your workloads will be taken offline to prevent them from incurring further resource usage." The app goes down and the bill stops. To start it again you raise the limit.

From a terminal the same limit is: `railway usage limit set --target workspace --soft 25 --hard 40` ✅ (Railway's own command, on https://docs.railway.com/reference/usage-limits).

**Done when** the usage page shows both limits.

### Step 2. Add the database

1. 🟡 Create a new project. Railway's pages that I read do not list the clicks. In the dashboard it is the **New Project** button.
2. In the project, press Command and K, or select **+ New**, and add **PostgreSQL** ✅.
3. Open the Postgres service, then **Settings** > **Networking**, and add **Public Access** ✅. This creates the variable `DATABASE_PUBLIC_URL`, an address your Mac can reach. ✅ "you will be billed for Network Egress when using the TCP Proxy", at $0.05 per GB, and a load sends data IN, which is not egress.
4. ✅ Nothing to grow: on Dec 25, 2026 the volume was 50 GB, the Pro plan's own size. Its page has a **Live resize** button in case that changes.

**Done when** the Postgres service is running and its Variables page shows `DATABASE_URL` and `DATABASE_PUBLIC_URL`. `docs/deploy_railway.md` (step 3) says how to open that page.

### Step 3. Load the database from your Mac, with the existing loader

**Why this way.** `src/datum/load_postgres.py` already checks every file's header, loads into new tables, compares every row count with Snowflake's and swaps the tables in one step. It reads which database to load from one environment variable, `DATUM_PG_DSN`. Pointing that variable at Railway is the only change.

In the VS Code terminal. Copy the value of `DATABASE_PUBLIC_URL` first, as step 3 of `docs/deploy_railway.md` says.

```
cd ~/datum
source .venv/bin/activate
read -s HOST_DSN
```

`read -s HOST_DSN` waits for you to paste the address and press Enter. The `-s` keeps it off the screen, and because it is pasted and not typed after a command, it does not land in the shell's history file. The address holds the database's password, so treat it as a secret.

```
/opt/homebrew/opt/postgresql@17/bin/psql "$HOST_DSN" -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
DATUM_PG_DSN="$HOST_DSN" python src/datum/load_postgres.py
unset HOST_DSN
```

| Piece | What it does |
|---|---|
| `/opt/homebrew/opt/postgresql@17/bin/psql` | Postgres's command-line client. Homebrew does not put it on the PATH, so the full path is typed |
| `"$HOST_DSN"` | The address you pasted. `$` reads a variable, and the quotes keep it as one piece |
| `-c "..."` | Run this one SQL statement and exit |
| `CREATE EXTENSION IF NOT EXISTS pg_trgm;` | Turns on the trigram extension in that database. **The loader does not do this itself**, and its index step fails without it. On the Mac, leg C2 turned it on by hand |
| `DATUM_PG_DSN="$HOST_DSN"` | A setting for this one command: which database the loader writes to |
| `python src/datum/load_postgres.py` | The loader, unchanged |
| `unset HOST_DSN` | Forgets the address in this terminal |

- 🔴 I assume the `pg_trgm` extension is available on Railway's Postgres, because it ships with the standard Postgres image. Railway's page does not name it. If the first command fails, stop: the search cannot work without it.
- ✅ On the Mac a full load took 11 minutes 53 seconds (leg D4). 🟡 Over the internet it will take longer, because 469 MB of files are sent and three indexes are built on the host's CPU.

**Done when** the loader prints a table in which every "Postgres loaded" count equals its "Snowflake exported" count, with 12,988,435 for `company_search`, and a "database total" line near 6,362 MB. Then, in Railway, remove **Public Access** from the Postgres service again. The app reaches the database over Railway's private network and does not need it.

### Step 4. Deploy the container

1. 🟡 In the project, select **+ New** and choose the GitHub repo `andrescamacho57/datum`. Railway's pages that I read do not list these clicks.
2. ✅ Railway finds the file by itself: "Railway will look for and use a `Dockerfile` at the root of the source directory." Its build log then says "Using detected Dockerfile!".
3. Open the app service's **Variables** tab and select **New Variable** for each of these ✅:

| Variable | Value | Why |
|---|---|---|
| `APP_ACCESS_CODE` | the code you chose for the host | Without it the container exits at once with "APP_ACCESS_CODE is not set, so the app will not start." |
| `APP_ALLOW_OTHER_MACHINES` | `yes` | Every request to a container comes from another machine. Without it the app answers 403 to everyone. The image does not set it, on purpose |
| `DATUM_PG_DSN` | `${{Postgres.DATABASE_URL}}` | ✅ Railway fills this in with the database's private address. The name before the dot must be your Postgres service's name |
| `ANTHROPIC_API_KEY` | your key | The extraction step |
| `PORT` | `8000` | 🟡 Railway's pages do not say which port it expects, so the port is set here and chosen again in step 5 |

4. ✅ "Adding, updating, or removing variables, results in a set of staged changes that you must review and deploy." Select **Deploy**.

**Done when** the deploy log ends with `Uvicorn running on http://0.0.0.0:8000`.

### Step 5. Give it the address app.datumriskservices.com, with HTTPS

1. Open the app service's **Settings** tab. In **Public Networking**, select **+ Custom Domain** ✅ and type `app.datumriskservices.com`. Choose port 8000.
2. ✅ Railway shows two records: a `CNAME` record and a `TXT` record. "create **both** the `CNAME` record and the `TXT` record exactly as shown in the Railway dashboard."
3. Open https://dash.cloudflare.com, open `datumriskservices.com`, go to **DNS**, and add both records. Set the `CNAME` record to **DNS only** (the grey cloud).
   - ✅ Railway's page says that with Cloudflare's proxy on (the orange cloud), Cloudflare's SSL/TLS setting must be **Full**, and that Full (Strict) "will not work as intended". DNS only avoids the question.
4. ✅ "Railway will automatically generate and apply a Let's Encrypt certificate", usually within an hour. That certificate is what makes the address HTTPS, and HTTPS is what keeps the access code from travelling unencrypted (leg C4's report marked that 🔴).

**Done when** `https://app.datumriskservices.com/healthz` shows `ok`, and `https://app.datumriskservices.com` shows the browser's sign-in box.

If the Cloudflare Tunnel of `docs/hosting_cloudflare_tunnel.md` is using the name `app`, delete its record first, or use another name here, such as `check`.

### Step 6. Check it, then time it

1. Sign in and search for `ferguson ac boynton beach`. FERGUSON AIR CONDITIONING & REFRIGERATION, INC. should be first (acceptance test A1).
2. Search ten different names and watch how long each takes. If they take over a second, give the Postgres service more memory before anything else.
3. Look at the usage page after a day. It shows what a month will cost better than my estimate does.

## How to turn it off

| What you do | What still runs | What it still costs a month, by the estimate above |
|---|---|---|
| Remove the app service's deployment | Postgres and its volume | 🟡 About $11 of usage keeps running: Postgres's memory ($10) and the volume ($1). Only the app's own share stops, about $1 to $2: its memory ($0.90) and its part of the CPU and egress lines. So the bill stays $20 if the plan covers its own usage, and falls from about $33 to about $31 if it does not |
| Delete the app service and the Postgres service | Nothing. The data is gone, and the exported files on your Mac can load it again | The plan's $20. ✅ Volume storage is billed only while it is used |
| Cancel the Pro plan in the workspace's billing settings 🟡 (not on the pages read) | Nothing | $0 |

Then delete the two DNS records for `app` in Cloudflare. The hard usage limit of step 1 is the backstop for all of this: at $40 everything is taken offline.

## What is not proven

- 🟡 No image was built, because Docker is not installed on this Mac. What was checked instead is in `docs/legs/e2-ready-to-host.md`: the image's 27 packages were installed alone into an empty environment, and the app started from them and served a report.
- 🟡 The memory Postgres needs on a small host, as said above.
- 🟡 Whether Pro's $20 covers its own usage, and so whether the bill is $20 or about $33.
- 🔴 That `pg_trgm` can be turned on in Railway's Postgres.
- 🟡 The clicks to create a project, to add a GitHub repo and to grow a volume, which the pages I read do not list.
- 🟡 The time a page takes on a phone against a host (acceptance test A1 asks for under 3 seconds).
