# The refresh programs on Railway

The nightly refresh (decision d39 in `docs/decisions.json`) will run on Railway, beside the app. This page says how its service is set up. Today it runs one program, the test visit, which asks each publisher for the names of its newest files and downloads none of them (`src/datum/source_visit.py`). **Nothing here has been run on Railway yet.**

Marks: ✅ read on Railway's own page (linked), 🟡 not stated there, or an estimate.

## What the visit answers

| Question | How the log answers it |
|---|---|
| Does each publisher answer a program that runs on Railway? | A line that starts with `ok` or with `FAILED` for each one. The state's file server is the open one, because it uses port 22 and not the web |
| At what hour is a night's file ready? | The posting times of the last five files of every daily folder |

It asks for a list of names in the state's file server, one list on floridarevenue.com, one page on www.jacksonville.gov and one count on gis.fdacs.gov. It does not ask a second time when it is refused.

## Set up the service

In the Railway project that holds the app, on https://railway.com/dashboard:

1. **+ New**, then the GitHub repo `andrescamacho57/datum` 🟡. It gets a service of its own. Name it `refresh`.
2. **Variables**: add `RAILWAY_DOCKERFILE_PATH` with the value `Dockerfile.refresh` ✅ (https://docs.railway.com/reference/dockerfiles). Without it Railway builds the app a second time. Add no other variable: the visit needs no secret.
3. **Settings** > **Cron Schedule**: `0 8 * * 2-6`, which is 3 AM Eastern in winter from Tuesday to Saturday, because Railway counts in UTC ✅ (https://docs.railway.com/reference/cron-jobs).
4. **Settings** > **Restart Policy**: **Never** ✅ (https://docs.railway.com/deployments/restart-policy). The program exits with 1 when a publisher did not answer, and Railway's default starts a program that failed again up to 10 times. Each start would ask every publisher again, the one that has just refused included.
5. Leave the health check path empty and make no domain. The program answers nobody. `railway.json` in this repo sets both the restarts and the health check for the app. Railway says that a new service does not read it (question Q134). If the build log names `Dockerfile` and not `Dockerfile.refresh`, it was read: stop, and take the service down.
6. **Deploy**.

**Done when** a run's log starts with `Visit of` and ends with `Every publisher answered.`, or names the publisher that did not. A run has exactly one line that starts with `Visit of`.

Let it run for a week, five nights, and then remove the schedule. By then the hours are known, and the publishers are not asked for nothing.

Railway skips a run when the one before it is still going ✅, so the program has to end by itself. It gives each publisher five minutes at most, which makes about 20 minutes the longest run.

## What it costs

| What | Rate | Use | A month |
|---|---|---|---|
| Memory | $10 per GB per month ✅ | 🟡 0.1 GB for a minute, 5 times | 🟡 under $0.01 |
| CPU | $20 per vCPU (virtual processor) per month ✅ | 🟡 under a minute a run | 🟡 under $0.02 |

The rates are from https://docs.railway.com/reference/pricing/plans.

## To stop it

Delete the `refresh` service. Nothing else depends on it.
