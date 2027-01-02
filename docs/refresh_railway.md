# The refresh programs on Railway

The nightly refresh (decision d39 in `docs/decisions.json`) will run on Railway, beside the app. This page says how its service is set up. It holds two programs:

- **The night itself**, `python -m datum.nightly`. With `look` it checks that it can get into Snowflake and lists the new files, and it changes nothing. With `run` it loads the new files, and then builds and tests the tables. The image starts with `look`, and nothing starts `run` by itself yet.
- **The test visit**, `python -m datum.source_visit`. It asks each publisher for the names of its newest files and downloads none of them. To run it, set **Settings** > **Deploy** > **Custom Start Command** to `python -m datum.source_visit`, and empty the field afterwards. The sections on what the visit answers, what it found and what it costs are about this one.

✅ The service was set up this way on Dec 24, 2026, and ran twice that afternoon, both times by hand and from the branch of the pull request that wrote this page. It then ran by itself at 3 AM Eastern on five nights, Dec 25, 26, 29, 30 and 31, and its schedule was removed after the last of them. It starts again only when somebody starts it. [What the visits found](#what-the-visits-found) holds the result.

Marks: ✅ read on Railway's own page (linked), 🟡 not stated there, or an estimate.

## What the visit answers

| Question | How the log answers it |
|---|---|
| Does each publisher answer a program that runs on Railway? | A line that starts with `ok` or with `FAILED` for each one. The state's file server is the open one, because it uses port 22 and not the web |
| At what hour is a night's file ready? | The posting times of the last five files of every daily folder |

It asks for a list of names in the state's file server, one list on floridarevenue.com, one page on www.jacksonville.gov and one count on gis.fdacs.gov. It does not ask a second time when it is refused.

## Set up the service

In the Railway project that holds the app, on https://railway.com/dashboard:

1. **+ Add**, type `empty`, and choose **Empty Service**. Name it `refresh`. An empty service builds nothing while its settings are still wrong.
2. **Settings** > **Deploy** > **Cron Schedule** > **Custom**: `0 8 * * 2-6`, which is 3 AM Eastern in winter from Tuesday to Saturday, because Railway counts in UTC ✅ (https://docs.railway.com/reference/cron-jobs). The page then shows the restart policy as **Never** and says "Services with a cron schedule do not have a restart policy" ✅.
3. **Settings** > **Scale** > **Regions**: **US East**, where the app and the database are. Railway had chosen Amsterdam.
4. **Settings** > **Source** > **Connect Repo**: `andrescamacho57/datum`, branch `main`. Then select **Disable** beside "Auto deploys when pushed to GitHub". Each release of this service is reported to GitHub as if it were the app's, and it would start or cancel the app's live check. Choosing another branch later can turn the switch on again ✅. It was also on again on Dec 25, 2026, after the last change of branch had left it off, and nobody here knows why. So also fill in **Settings** > **Build** > **Watch Paths** with four files: `/Dockerfile.refresh`, `/requirements-refresh.txt`, `/src/datum/source_visit.py` and `/src/datum/sunbiz_flr.py`. (The night's programs and `pipeline/` are left out on purpose: each release of the service starts its program once, so a person deploys it after such a change.) Railway then skips every merge that changes none of them, and says "No changes to watched files" ✅.
5. **Settings** > **Build** > **Dockerfile Path**: `/Dockerfile.refresh`. The field shows once Railway has found a Dockerfile, which can take a first deploy.
6. Leave the health check path empty, and make no domain. The program answers nobody. The test visit needs no variable. The refresh needs the two of [its own login](#the-refreshs-own-login-to-snowflake).
7. **Deploy**. When the button stays grey, reload the page.
8. Open **View logs** > **Build Logs**. The line "load build definition from" has to name `Dockerfile.refresh`. The details page is no proof: it named the right file while the web app was being built (question Q134).
9. **Cron Runs** > **Run now**, for one run by hand.

The program also uses `fdacs.py`, `http_fetch.py`, `sunbiz_cor.py`, `sunbiz_fic.py` and `tax_roll.py`, which are not among the watch paths, so a merge that changes one of them leaves the old code running here. After such a change, deploy the service again by hand: the menu (⋮) of the newest deployment, and there the choice that takes the newest commit 🟡.

**Done when** the log of a run ends with `Night done: everything is in order.` Without the two variables of the login it ends with `NIGHT FAILED`. A run of the test visit starts with `Visit of`, in exactly one line, and ends with `Every publisher answered.`, or names the publisher that did not.

The test visit ran for five nights, and then the schedule was removed: **Settings** > **Deploy** > **Cron Schedule** > **No schedule**, and **Deploy**. By then the hours were known, and the publishers should not be asked for nothing. Such a deploy runs the program once more. The nightly refresh gets a schedule of its own when it is built.

Railway skips a run when the one before it is still going ✅, so each program has to end by itself. The visit gives each publisher five minutes at most, which makes about 20 minutes the longest run. The night stops loading after 45 minutes, and each build after 45 minutes.

## The refresh's own login to Snowflake

The nightly refresh loads files into Snowflake and builds tables there, so it needs a way in. It has a login of its own, which Andres approved on Jan 1, 2027 (decision d77). `snowflake/34_refresh_login.sql` makes it, and says what it can do and what someone with a stolen key could do. In short: it can read the raw tables and add rows to the eight that it loads, it builds the live tables in the schemas that start with `PROD_`, and it can't change the spending cap, the users or the development tables. The cap covers what it runs on our warehouse, and not Snowflake's AI functions.

1. On the Mac, once: `snow sql -c datum -f snowflake/34_refresh_login.sql`. The login then exists and has no key, so nobody can use it.
2. Andres runs `bash scripts/make_refresh_key.sh` on the Mac. It gives Snowflake the public half of a new key and puts the private half on the clipboard. Nothing shows it and no file keeps it.
3. Andres pastes it on Railway: the service `refresh` > **Variables** > **New Variable**, with the name `DBT_ENV_SECRET_SNOWFLAKE_KEY`. dbt hides the value of a variable whose name starts this way in its own messages ✅ (https://docs.getdbt.com/reference/dbt-jinja-functions/env_var).
4. A second variable, `DATUM_SNOWFLAKE_ACCOUNT`, holds the account's name, which step 2 printed. It is no secret, and it stays out of this public repo all the same.
5. In the menu of the key's row choose **Seal**. Railway then never shows the value again, and it can't be unsealed ✅ (https://docs.railway.com/variables).
6. Choose **Deploy**. Railway keeps a changed variable aside until then ✅ (same page). If the service has no schedule, this runs its program once.

**To change the key**, do step 2 again, and paste the new key over the old one: in the menu of the key's row choose **Edit** 🟡. It stays sealed. Then **Deploy**, as in step 6. The old key stops working in step 2, so do it in one go. **To lock the login at once**, run the line at the top of script 34 that disables it.

Not done: Snowflake can also refuse a key that comes from another address than Railway's. That needs an address on Railway that stays the same, which the service does not have yet.

## How a run ends

The night's log ends with `Night done` or with `NIGHT FAILED` and the names of what failed, and the program ends without an error both times, for the reason below. So the log says how a night went, and Railway's own mark does not.

A publisher that does not answer is a result, so the program ends without an error and the log names the publisher. Railway tells GitHub about a run that ends with an error as if a release had failed. The first run did that, and the live check raised a false alarm about the web app (issue 166). The second run had the same publisher missing and ended without an error, and GitHub got no new status ✅.

## What the visits found

| Visit | The state's file server | State tax roll | Jacksonville's tax roll | Food permits |
|---|---|---|---|---|
| Thu, Dec 24, 2:16 PM Eastern | FAILED: `EOF during negotiation` | ok: 67 counties, newest posted Dec 22 | ok: dated Dec 1 | ok: 45,006 |
| Thu, Dec 24, 2:28 PM Eastern | the same | the same | the same | the same |
| Fri, Dec 25, 3:00 AM Eastern | the same | ok | ok | ok |
| Sat, Dec 26, 3:01 AM Eastern | the same | ok | ok | ok |
| Tue, Dec 29, 3:02 AM Eastern | ok | ok | ok | ok |
| Wed, Dec 30, 3:02 AM Eastern | ok | ok | ok | ok |
| Thu, Dec 31, 3:01 AM Eastern | ok | ok: newest posted Dec 22 | ok: dated Dec 1 | ok: 45,006 |

**Does each publisher answer from Railway?** Yes ✅. The state's file server let the program in on every visit, and until Dec 26 it hung up before the first list. It did the same to the Mac on Dec 24, so Railway was not the cause. Since Dec 29 it gives its lists again. `docs/access/sunbiz.md` has the whole story.

**At what hour is a night's file ready?** The last five files of each kind were all posted before midnight Eastern, so a start at 3 AM would have found them ✅. This is what the visit of Dec 31 read:

| Daily file | Newest file | Posted, Eastern |
|---|---|---|
| Company filings | Dec 30 | between 10:20 and 10:50 PM |
| Company events | Dec 30 | about 11:45 PM |
| Trade name registrations | Dec 30 | about 10:03 PM, once 10:20 PM |
| Trade name events | Dec 20 | about 10:02 PM |
| Federal tax liens | Dec 9 | 7:02 PM |

**Which days have no file?** Counted on the Mac on Dec 31, 2026, after it fetched everything in the two folders from Dec 3 on ✅:

- Trade name registrations: none for Nov 25 to 29 and Dec 23 to 27.
- Trade name events: none for the same days, and none since Dec 20. The registrations went on to Dec 30, so a new trade name can be known here while its cancellation is not.
- Federal tax liens: five files between Nov 9 and Dec 9, and none since.

The liens are stricter: on each of the nine days that had any lien file, Oct 19 to Dec 9, all four kinds were there, an empty one when there was nothing, and every one of the 559 liens had its debtor in the same day's files ✅. So a lien day with a kind missing stops the liens there: the refresh loads the days before it, says which file is missing, and tries again the next night.

**What a person does when the log keeps naming a file:**

- *A lien file is missing for more than a few days:* ask the state's Division of Corporations whether it exists. The liens stay as they were, with the day they were covered through, until it comes. If it never will, that day needs an exception in `compare` in `src/datum/refresh.py`, with a test. Nothing else lets the liens go on.
- *A loaded file changed its size or its number of lines:* its old rows are the only ones we have, so delete them last.
  1. See that the log names no missing lien file. A file that waits behind a gap would not be loaded again.
  2. Download the file and check that it is whole: every line has the length that `docs/access/` gives for its kind.
  3. In one transaction, delete its rows from its raw table, where its name ends in `.txt.gz` (a few old ones have no `.gz`), and its rows from `datum.raw.fetch_manifest`, where it has none. When the Mac's `data/raw/fetch_manifest.csv` names the file, take that line out too, or the next load by hand brings it back.
  4. Run `python -m datum.refresh run` at once, and see that it loads the file and names it no more.

For the other sources one missing file is not an error, and a folder that stays silent is worth an alarm. The refresh needs a limit for each kind of file, in days without a new one.

The full lists on the server on Dec 31 were still the ones of October.

## What it costs

| What | Rate | Use | One run |
|---|---|---|---|
| Memory | $10 per GB per month ✅ | 🟡 0.1 GB for a minute | 🟡 under $0.01 |
| CPU | $20 per vCPU (virtual processor) per month ✅ | 🟡 under a minute a run | 🟡 under $0.02 |

The rates are from https://docs.railway.com/reference/pricing/plans.

## To stop it

Delete the `refresh` service. Nothing else depends on it.
