# The refresh programs on Railway

The nightly refresh (decision d39 in `docs/decisions.json`) will run on Railway, beside the app. This page says how its service is set up. Today it runs one program, the test visit, which asks each publisher for the names of its newest files and downloads none of them (`src/datum/source_visit.py`). ✅ The service was set up this way on Dec 24, 2026, and ran twice that afternoon, both times by hand and from the branch of the pull request that wrote this page. [What the visits found](#what-the-visits-found) holds the result.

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
4. **Settings** > **Source** > **Connect Repo**: `andrescamacho57/datum`, branch `main`. Then select **Disable** beside "Auto deploys when pushed to GitHub". Each release of this service is reported to GitHub as if it were the app's, and it would start or cancel the app's live check. Choosing another branch later turns the switch on again ✅, so look at it after every change here.
5. **Settings** > **Build** > **Dockerfile Path**: `/Dockerfile.refresh`. The field shows once Railway has found a Dockerfile, which can take a first deploy.
6. Leave the health check path empty, make no domain and add no variable. The program answers nobody and needs no secret.
7. **Deploy**. When the button stays grey, reload the page.
8. Open **View logs** > **Build Logs**. The line "load build definition from" has to name `Dockerfile.refresh`. The details page is no proof: it named the right file while the web app was being built (question Q134).
9. **Cron Runs** > **Run now**, for one run by hand.

After a change to the program, deploy the service again by hand: the menu (⋮) of the newest deployment, and there the choice that takes the newest commit 🟡.

**Done when** a run's log starts with `Visit of` and ends with `Every publisher answered.`, or names the publisher that did not. A run has exactly one line that starts with `Visit of`.

Let it run for a week, five nights, and then remove the schedule. By then the hours are known, and the publishers are not asked for nothing.

Railway skips a run when the one before it is still going ✅, so the program has to end by itself. It gives each publisher five minutes at most, which makes about 20 minutes the longest run.

## How a run ends

A publisher that does not answer is a result, so the program ends without an error and the log names the publisher. Railway tells GitHub about a run that ends with an error as if a release had failed. The first run did that, and the live check raised a false alarm about the web app (issue 166). The second run had the same publisher missing and ended without an error, and GitHub got no new status ✅.

## What the visits found

| Visit | The state's file server | State tax roll | Jacksonville's tax roll | Food permits |
|---|---|---|---|---|
| Thu, Dec 24, 2:16 PM Eastern | FAILED: `EOF during negotiation` | ok: 67 counties, newest posted Dec 22 | ok: dated Dec 1 | ok: 45,006 |
| Thu, Dec 24, 2:28 PM Eastern | the same | the same | the same | the same |

The state's file server let the program in from Railway, so port 22 is open there, and then hung up before the first list. It did the same to the Mac at 12:47 PM and 2:03 PM that day. `docs/access/sunbiz.md` says what else changed.

## What it costs

| What | Rate | Use | A month |
|---|---|---|---|
| Memory | $10 per GB per month ✅ | 🟡 0.1 GB for a minute, 5 times | 🟡 under $0.01 |
| CPU | $20 per vCPU (virtual processor) per month ✅ | 🟡 under a minute a run | 🟡 under $0.02 |

The rates are from https://docs.railway.com/reference/pricing/plans.

## To stop it

Delete the `refresh` service. Nothing else depends on it.
