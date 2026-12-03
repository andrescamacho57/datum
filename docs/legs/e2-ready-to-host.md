# Leg E2: ready to host, without hosting

Branch `leg/e2-ready-to-host` (from `leg/e1-app-design`) · pull request [#37](https://github.com/andrescamacho57/datum/pull/37) · run on Dec 3, 2026 · risk tier **Medium** · status: **built and reviewed, with every check passing. The Standard review ran two rounds: the first found 7 Important problems and 2 Nits, all fixed, and the second found 3 Nits, also fixed. Nothing is merged, and it merges after leg E1's pull request. That pull request was stopped on a decision of Andres's, he answered it on Dec 3, 2026, and it is no longer stopped. The same day he answered this leg's one question, Q72: no paid host for now.**

Leg E1 gave the app its look. This leg makes the app able to run on a host, and writes down what a host would cost and the exact steps, without creating an account, a hosted database or anything with a bill. The brief is `docs/prompts/app_design.md`, and its additions replace the "three hosting options" with two documents: one for a Cloudflare Tunnel from the Mac, and one for Railway.

**The short version**

- **The app runs from one container image, and it will not start without an access code.** `python -m datum.web.serve` is the image's start command. With no `APP_ACCESS_CODE` it prints one sentence and exits with status 1, before anything listens.
- 🟡 **No image was built, because Docker is not installed on this Mac.** In its place I installed the image's 27 packages alone into an empty environment and started the app from them: it refused to start with no code, and with a code it answered `/healthz`, asked for the code, and served a report in 0.13 seconds.
- **The database does not fit Railway's Hobby plan.** A Hobby volume holds at most 5 GB ✅ (Railway's pricing page, read Dec 3), and the database is 6,362 MB ✅ (measured). Decision d18 chose Railway, and its own revisit clause names this case.
- **On Railway the plan that fits is Pro: $20 a month ✅, plus about $13 of usage 🟡.** Whether the $20 covers that usage was not on the pages I could read, so the range is $20 to $33 a month. The fallback the brief names, Supabase Pro for the database with the app on Railway Hobby, comes to about $30 a month 🟡.
- **My recommendation is not to host yet.** A Cloudflare Tunnel serves the app from the Mac at `app.datumriskservices.com` for $0 🟡, behind a Cloudflare Access rule that admits one email, with the app's own code still required. `docs/hosting_cloudflare_tunnel.md` has every command and click. Nothing in it was installed or run.
- **A tunnel's requests get 403 until one setting is on.** I tested the real app with a request from this Mac that carries a visitor's address, as a tunnel's does: 403 without `APP_ALLOW_OTHER_MACHINES=yes`, and with it 200 for the right code and 401 for a wrong one or none.
- **The loader does not turn on the trigram extension itself.** A fresh database needs `CREATE EXTENSION IF NOT EXISTS pg_trgm;` before `load_postgres.py`, or its index step fails. The documented command includes it.
- The offline tests pass with Postgres stopped: **617**, of which 24 are new in this leg. The total was 616 until leg E1's branch, merged in again on Dec 3, 2026, brought one more test.
- The leg made **0** live extraction calls and used **no Snowflake**. It spent nothing.

**What is left for Andres**

1. Nothing to decide. Andres answered question Q72 on Dec 3, 2026: no paid host for now, the Cloudflare Tunnel from the Mac when he wants the app on his phone, and Railway Pro when a contractor needs the app while the Mac is asleep.
2. If you follow `docs/hosting_cloudflare_tunnel.md`, the first try is also a test of the instructions, because I could run none of them.

---

## 1. What I built

### The picture

```
 on a host                                                     on the Mac, as before
 ─────────                                                     ────────────────────
 the host starts the image and passes settings                 uvicorn datum.web.app:app --host 127.0.0.1
        │  APP_ACCESS_CODE, APP_ALLOW_OTHER_MACHINES,                    │
        │  DATUM_PG_DSN, ANTHROPIC_API_KEY, PORT                         │
        ▼                                                                │
 python -m datum.web.serve   (src/datum/web/serve.py)                    │
        │  no access code? ──▶ one sentence, exit status 1               │
        │  PORT not a port? ─▶ one sentence, exit status 1               │
        ▼                                                                ▼
 uvicorn.run("datum.web.app:app", host=APP_HOST, port=PORT) ──▶ datum.web.app builds the app from the environment
                                                                 (unchanged: the gate, the access code, the three no-index signals)
```

### Each piece in plain English

| Piece | What it is | Why it exists |
|---|---|---|
| `src/datum/web/serve.py` | The image's start command. It reads `APP_HOST` and `PORT`, checks that `APP_ACCESS_CODE` is set, and hands over to Uvicorn, the program that serves the app | A container has no command line to type `--host` into. A host passes settings as environment variables, which are named values a program is started with |
| `Dockerfile` | The recipe for the image: Python 3.12, the 27 packages, and `src/` | "Runnable from one container", as the brief asks. A container is a program packed with everything it needs, so it runs the same on any host |
| `.dockerignore` | The list of what `docker build` never sends into an image: `data/`, the secrets file, every key, git's own folder, the tests and the docs. Each secrets pattern is listed twice, once for the top of the repo and once with `**/` for every folder under it | The Dockerfile copies only two things. This file is the second lock, and it matters most for `src/`, the folder that is copied |
| `requirements-app.txt` | The 27 packages the app needs to serve, each copied from `requirements.txt` with the same exact version | The full list also installs Snowflake's connector, the downloaders' libraries and the test tools, which a serving image does not need |
| `tests/test_container.py` | 24 tests that read the three files and call `serve.py` with a made-up environment | The brief: "A test that the container settings fail closed: no access code means no start." |
| `docs/hosting_cloudflare_tunnel.md` | The commands and clicks to serve the app from the Mac through a Cloudflare Tunnel | Addition 2a of the brief |
| `docs/hosting_options.md` | The measured sizes and memory, Railway's prices, whether the database fits, the monthly estimate, and the clicks and commands to deploy | Addition 2b of the brief |

### The settings, and where each is read

| Setting | Read by | Default | In the image? |
|---|---|---|---|
| `APP_ACCESS_CODE` | `serve.py`, and again by `datum.web.app` when the app is built | none: no start | No |
| `APP_HOST` | `serve.py` | `127.0.0.1` | Yes, `0.0.0.0`, because inside a container "this machine" is the container |
| `PORT` | `serve.py` | `8000` | No |
| `DATUM_PG_DSN` (the database address) | `datum.web.app`, as before this leg | `dbname=datum_dev` | No |
| `ANTHROPIC_API_KEY` | the Claude client, as before | none | No |
| `APP_ALLOW_OTHER_MACHINES` | `datum.web.app`, as before | off | **No, on purpose** |

The brief asks for settings read from environment variables for the database address, the access code and the listen address. The first two were already read that way by `datum.web.app` since leg C4, so this leg changed no line of `app.py`. The listen address is the one that was missing.

No new Python package was added. Docker itself was not installed.

---

## 2. Checks

### Check 1: the tests

```
$ brew services stop postgresql@17
==> Successfully stopped `postgresql@17` (label: sh.brew.postgresql@17)
$ pytest
617 passed in 4.77s
$ ruff check src tests
All checks passed!
```

The tests of `tests/test_container.py`, and the input that makes each fail:

| Test | The input that makes it fail |
|---|---|
| `test_with_no_access_code_nothing_is_asked_to_listen_and_the_exit_status_is_1`, run for 5 environments | A `serve.py` that calls the function that serves, or exits with 0, when the code is missing, empty, only spaces, or set under the wrong letter case |
| `test_the_start_command_and_the_app_refuse_the_same_codes` | A code that `serve.py` accepts and `create_app()` refuses, or the other way round |
| `test_the_access_code_is_never_printed` | A `print` of the environment, or a refusal of a bad port that repeats the port's value |
| `test_the_listen_address_comes_from_the_environment_and_defaults_to_this_machine_only` | A default of `0.0.0.0`, or an `APP_HOST` or `PORT` that is ignored |
| `test_a_port_that_is_not_a_port_refuses_the_start_and_is_not_repeated`, run for 10 values | A port of `0`, `65536`, text, text with a command in it, or a character such as `²` that Python calls a digit and cannot turn into a number |
| `test_serve_hands_uvicorn_the_app_by_name_so_the_app_is_built_from_the_environment` | Uvicorn handed anything but `datum.web.app:app`, the host, the port and the fixed list of forwarders it may believe |
| `test_the_image_holds_no_secret_and_does_not_open_the_app_to_other_machines_by_itself` | Any instruction of the Dockerfile, in any letter case, that names the access code, the API key, the database address or `APP_ALLOW_OTHER_MACHINES`. A third `RUN` line. A start command other than `serve` |
| `test_the_documented_way_to_run_the_image_on_the_mac_opens_it_to_this_machine_only_and_types_no_secret` | A run line in the Dockerfile's comment that publishes the port with `-p 8000:8000`, `--publish 8000:8000` or `-P`, or that types a secret as `NAME=value` |
| `test_the_image_copies_only_the_package_list_and_the_source_and_runs_as_an_ordinary_user` | `COPY . .`, a second `FROM`, a download in the build, or no `USER` line |
| `test_the_ignore_file_keeps_the_data_and_every_secret_out_of_an_image` | A `.dockerignore` that lacks `data/`, `.DS_Store` or any pattern of `.gitignore`'s Secrets block, in its plain form or in its `**/` form. A new pattern added to that block of `.gitignore`. A `!` line that lets something back in |
| `test_every_package_of_the_image_is_pinned_exactly_as_requirements_txt_pins_it` | A package in `requirements-app.txt` at a version `requirements.txt` does not pin, a version range, or a test tool on the list |

### Check 2: the image build 🟡

```
$ which docker
docker not found
```

Docker is not installed on this Mac, and the brief says to mark the check 🟡 in that case and to install nothing for it. So no image was built and the Dockerfile's own lines have never run.

**What I checked in its place.** The two things an image build would prove are that the package list is complete and that the start command works with only those packages. Both can be checked without Docker:

```
$ python3.12 -m venv <scratch>/appvenv                      # an empty environment
$ <scratch>/appvenv/bin/pip install --no-cache-dir -r requirements-app.txt
$ <scratch>/appvenv/bin/pip freeze | wc -l
      27                                                    # exactly the 27 pinned packages, and nothing pip had to add

--- 1. no access code:
$ PYTHONPATH=src <scratch>/appvenv/bin/python -m datum.web.serve
APP_ACCESS_CODE is not set, so the app will not start. Set it and start again.
exit status 1

--- 2. started from the clean environment on port 8012, with a throwaway code on the command line only:
/healthz                                       ok
home without the code:                         401
home with the code:                            200
a report with the code (no extraction call):   200 in 0.131802s      "No flags found in the sources checked." is on it
```

- ✅ The 27 packages are enough: the app imported everything it needs, connected to Postgres and rendered a report.
- 🟡 Not proven: that `python:3.12-slim` builds, that `psycopg-binary` has a ready-built file for that image's processor, that the `useradd` line works there, and that the app answers through a host's proxy.
- The throwaway code was made by the shell, kept in a shell variable for one command, and is in no file and no log. I searched the server's log for it and found 0 lines.

### Check 3: how the gate treats a request that carries a visitor's address

The brief asks which app setting lets a tunnel's requests through. I read the gate in `src/datum/web/app.py`, and then tested the real app, started as in check 2, with a request from this Mac that carries the header a proxy adds.

```
--- without APP_ALLOW_OTHER_MACHINES:
with X-Forwarded-For: 203.0.113.9 and the code:      403
/healthz with X-Forwarded-For: 203.0.113.9:          403
--- with APP_ALLOW_OTHER_MACHINES=yes:
with X-Forwarded-For and the code:                   200
with X-Forwarded-For and no code:                    401
with X-Forwarded-For and a wrong code:               401
```

- ✅ The setting is `APP_ALLOW_OTHER_MACHINES=yes`, and the access code is still required with it.
- The reason is Uvicorn's default: when a request arrives from `127.0.0.1` with an `X-Forwarded-For` header, Uvicorn reports the address in the header as the client. The gate then sees a machine that is not this one.
- ✅ `/healthz` also answers 403 to such a request without the setting. That is the gate's first check, which comes before the `/healthz` exception, and it was so before this leg.
- 🟡 Not tested through a real tunnel. `203.0.113.9` is an address reserved for examples.

### Check 4: the sizes and the memory

```
database | 6362 MB | 6670735027
r | company_search                         | 2986 MB
r | company_search_names                   |  850 MB
r | company_search_addresses               |  769 MB
i | company_search_pkey                    |  625 MB   btree
i | company_search_name_key_trgm           |  588 MB   gin
i | company_search_names_name_key_trgm     |  441 MB   gin
i | company_search_addresses_house_number  |   89 MB   btree
r | company_flags                          | 4200 kB
i | company_flags_document_number          |  232 kB   btree
shared_buffers | 16384 | 8kB        (128 MB, the default)
server_version | 17.12 (Homebrew)
select count(*) from company_search  →  12988435

postgres RSS before (MB, processes): (43.8, 7)
name search, first pass after the restart: {'n': 12, 'p50_ms': 169, 'p95_ms': 408, 'max_ms': 979}
name search, warm: {'n': 60, 'p50_ms': 80, 'p95_ms': 177, 'max_ms': 487}
address search: {'n': 20, 'p50_ms': 25, 'p95_ms': 150, 'max_ms': 184}
postgres RSS after (MB, processes): (28.8, 7)
app process memory (RSS): 90.0938 MB
16 GB of RAM on this Mac
```

- `r` is a table and `i` is an index. RSS (resident set size) is the memory a process really holds.
- The timings come from a scratch script that I did not commit. It calls the app's own search functions (`search_pool` and `shortlist` for 12 business names, `address_search` for 4 addresses) against the local Postgres, right after a restart and then four more times. Two of the names and one address are from `pipeline/seeds/test_set.csv`, and the rest are made up.
- 🟡 These are 12 names and 4 addresses, not the 200 of leg D3's speed check, so they show the size of the numbers and are not a new speed result.
- 🟡 The Mac's 16 GB hide what a small host would show. `docs/hosting_options.md` says so beside the numbers.

### Check 5: the prices, read on Dec 3, 2026

| Fact | Source | Mark |
|---|---|---|
| Railway Hobby: "$5/month, including $5 of monthly usage credits" | https://railway.com/pricing | ✅ |
| Railway Hobby: largest volume 5 GB | https://railway.com/pricing, https://docs.railway.com/reference/pricing/plans, https://docs.railway.com/reference/volumes | ✅ |
| Railway Pro: $20 a month, largest volume 1,000 GB | https://railway.com/pricing | ✅ |
| Railway usage: memory $10 per GB per month, CPU $20 per vCPU per month, volume $0.15 per GB per month, egress $0.05 per GB | https://docs.railway.com/reference/pricing/plans | ✅ |
| Railway: the smallest hard usage limit is $10, and at the limit "all your workloads will be taken offline" | https://docs.railway.com/reference/usage-limits | ✅ |
| Whether Railway Pro's $20 includes $20 of usage | not on the pages read | 🟡 |
| Supabase Pro: "from $25/month", "8 GB disk size per project (then $0.125 per GB)", Micro compute with 1 GB of memory covered | https://supabase.com/pricing | ✅ |
| Cloudflare Zero Trust Free plan: a card is needed, "but you will not be charged" | https://developers.cloudflare.com/cloudflare-one/setup/ | ✅ |
| Cloudflare: the price of the Free plan, its user limit, and the price of Tunnel | `https://www.cloudflare.com/plans/zero-trust-services/` gave none in its text. `https://www.cloudflare.com/zero-trust/pricing/` answered "not found" | 🟡 |

I read these pages through a helper that fetches a page and reports what it says. Every ✅ is a sentence or a table row the helper quoted from the page. I did not open the pages in a browser myself.

---

## 3. Decisions I made and why

| # | Decision | Why | The tradeoff |
|---|---|---|---|
| 1 | The image does not set `APP_ALLOW_OTHER_MACHINES` | A container that is started with only an access code then answers 403 to everyone, which is the closed side to fail on (rule W8). Opening the app to other machines stays a step someone takes knowingly | One more variable to set on the host, and a container that looks broken until it is set. The Dockerfile, `serve.py` and both documents say so |
| 2 | `serve.py` checks the access code itself, before Uvicorn starts | The app already refuses to be built without a code, and Uvicorn would fail on that a moment later. Checking first gives one clear sentence and the exit status 1, and no port is opened in between | The rule "what counts as a code" now exists in two places. A test holds the two together |
| 3 | A refused port is not repeated in the message | A setting's value is not mine to print: a host's log is read by more people than the secrets file | The message does not show what was wrong with the value |
| 4 | A separate `requirements-app.txt`, held to `requirements.txt` by a test | The image is smaller and holds less software. A version is still chosen in one place | Two files. A package the app starts to need must be added to both, and the clean-environment check of section 2 is what would notice |
| 5 | The database address stays `DATUM_PG_DSN`, and no `DATABASE_URL` was added | The app, the loader, the terminal command and the evaluation all read that one name already. On Railway one variable, `DATUM_PG_DSN=${{Postgres.DATABASE_URL}}`, connects the two | A host's default name is not picked up by itself |
| 6 | The Railway document sets `PORT=8000` as a variable | Railway's pages that I read do not say which port it expects | If Railway sets its own `PORT`, the variable is a harmless repeat |
| 7 | The tunnel document uses the tunnel that is managed from Cloudflare's dashboard | Every setting is on one screen, and it is deleted there. The other kind keeps a credentials file in the home folder | The install command holds a token, which is a secret, and the document says so |
| 8 | The Access application is created BEFORE the tunnel's route | Cloudflare's own page says a route with no Access application "will be available to anyone on the Internet" | The steps are in a different order from Cloudflare's tunnel guide |
| 9 | I recommend not hosting yet | Nobody but Andres uses the app, the tunnel costs nothing, and a host costs $20 to $33 a month for one user | The app is down when the Mac sleeps |
| 11 | `serve.py` tells Uvicorn outright which forwarders to believe: this machine only | Uvicorn otherwise reads the list from the environment variable `FORWARDED_ALLOW_IPS`. A host that set it to `*` would let a visitor claim to be `127.0.0.1` and pass the gate's first check. The review found this | A host whose proxy should be believed needs a code change, which is the closed side |
| 12 | The run line in the Dockerfile's comment publishes on `127.0.0.1` and passes each secret by name | `-p 8000:8000` opens the port on every network the Mac is on, and `NAME=value` on a command line is saved in the shell's history. The review found both | The line is longer, and the shell needs each value first |
| 10 | The loader was not changed to create the `pg_trgm` extension | The brief says "with the existing loader". The documented command creates the extension first | A person who skips that line gets a failed index build. Nothing is lost, because the loader swaps tables in only after the indexes exist |

---

## 4. What I couldn't verify, and open questions for Andres

### What I couldn't verify

0. **Leg E1's pull request, which this one sits on, was stopped** by its fix-only check, and it is no longer stopped: Andres answered question Q73 on Dec 3, 2026, and a second fix-only check of the fix found no Important problem. That question is about a test of the style sheet and touches nothing in this leg. One commit of this leg was read by no reviewer: `5d2c887`, which fixes round 2's three Nits. No reviewer read the third merge of leg E1's branch either, or the commit that marks Q72 answered, which changes one row of `docs/open_questions.md`.

1. 🟡 **The image build.** Docker is not installed. Check 2 says what was checked in its place and what was not.
2. 🟡 **Everything in `docs/hosting_cloudflare_tunnel.md`.** Nothing was installed or run. Two points matter most: whether the app's sign-in box (HTTP Basic) passes through Cloudflare unchanged, which Cloudflare's pages do not mention, and whether `cloudflared` sends the visitor's address in `X-Forwarded-For`, which Cloudflare's header page says and no tunnel showed me.
3. 🟡 **The price of Cloudflare's Free plan and of Tunnel.** No page I could read states $0. The document tells Andres to check the plan screen before he confirms it.
4. 🟡 **Whether Railway Pro's $20 covers its own usage.** It decides between $20 and about $33 a month.
5. 🟡 **The memory Postgres needs on a small host.** The Mac has 16 GB. My estimate of 1 GB is not a measurement.
6. 🔴 **That `pg_trgm` can be turned on in Railway's Postgres, and in Supabase's.** Neither provider's page that I read names it. I assume it, because the extension ships with the standard Postgres image.
7. 🟡 **The clicks to create a Railway project, to add a GitHub repo and to grow a volume, and which port Railway expects.** The pages I read do not say.
10. 🔴 **Three commands and numbers I wrote from what I know and not from a page:** `sudo cloudflared service uninstall`, the shape of the command that installs the tunnel program with its token, and the 1 GB of change log (Postgres's default `max_wal_size`) that the 16 GB volume allows for.
11. 🟡 **Whether the loader's request for 1 GB of memory per index build fits a small database service,** such as Supabase's Micro size.
12. **Flagged, not decided:** showing the app to a contractor waits on a lawyer's review, a gate the Florida brief names outside these legs. A host puts a copy of the source records on another company's servers, which is new for that review.
8. 🟡 **That the prices are what Andres would be charged.** I read each page through a helper, on one day.
9. 🟡 **The speed on a phone against a host** (acceptance test A1).

### Questions added to `docs/open_questions.md`

| # | The question, in short |
|---|---|
| Q72 | The database does not fit Railway's Hobby plan. Host on Railway Pro, split over Supabase and Railway Hobby, or not host yet and use the tunnel? Answered Dec 3, 2026: no paid host for now, the tunnel for his phone, and Railway Pro when a contractor needs the app while the Mac is asleep |

### The review

- **Tier:** Medium. The leg adds one file of app code, `src/datum/web/serve.py`, and no file that `REVIEW.md` puts in its High tier.
- **Depth:** Standard: one `reviewer` subagent, and a security pass because `src/` changed.
- **Rounds:** two. Round 1 read the leg's four commits, and round 2 read round 1's fixes.
- **Findings:** 7 Important and 5 Nit, and none Pre-existing. Round 1 had 7 Important and 2 Nit, and round 2 had 0 Important and 3 Nit. All twelve are fixed. One of the seven is a flag for the lawyer's review and decides nothing.
- **What no reviewer read:** the commit `5d2c887`, which fixes round 2's three Nits, the two merges of leg E1's branch, this report and the review log row. Reviewers are told to skip leg reports, so this report's text was checked only where the Human review section repeats it.

**The security review** read both legs' diffs for a vulnerability it was at least 80% sure of, and reported none. For this leg it checked that the start command cannot listen without a code or with a default one, that it prints no setting's value, that Uvicorn believes a forwarded address only from this machine, and that the Dockerfile copies no secret. It left one hardening note: a `.dockerignore` pattern such as `*.pem` matches at the top of the repo only. Round 1 found the same thing and it is fixed.

**Round 1** (one reviewer on the leg's four commits and on the Human review section).

**7 Important and 2 Nit.** All are fixed.

| Finding | Tag | Answer |
|---|---|---|
| A `.dockerignore` pattern matches at the top of the repo only, where the same pattern in `.gitignore` matches in every folder. So no secrets pattern protected `src/`, the one folder the image copies, and a `.DS_Store` under `src/` would have been copied. The test only checked that six fixed strings were present, and three comments claimed more | Important | Fixed. Each secrets pattern, `data/` and `.DS_Store` is also listed with `**/` in front. The test reads the list from `.gitignore`'s own Secrets block. The comments say what the file does |
| The run line in the Dockerfile's comment used `-p 8000:8000`, which publishes the port on every network the Mac is on. With `APP_ALLOW_OTHER_MACHINES=yes`, any machine on the same Wi-Fi would reach the access-code check over plain http, against rule W8 | Important | Fixed: `-p 127.0.0.1:8000:8000`, explained beside it, and a test holds the line |
| Two documented commands saved a secret in the shell's history file: the tunnel's install command with its token, and `-e NAME=value` in the Dockerfile's comment | Important | Fixed. The token is given to the shell with `read -s`, and the run line passes each secret by name |
| The Dockerfile tests matched `ENV`, `ARG`, `COPY` and `USER` in capitals only, and never read a `RUN` line. `env APP_ALLOW_OTHER_MACHINES=yes`, `copy . .` and a `RUN` that writes a setting into a file all passed | Important | Fixed. Each instruction's first word is read in capitals, every instruction is searched for the secret names, and the `RUN` lines must be exactly the two the build needs |
| The hosting document said that removing the app's deployment leaves "about $1 a month". Postgres keeps running then, at about $11 of usage on top of the plan | Important | Fixed with a table of what each step leaves running and what it still costs |
| The Human review section left out three things the documents mark 🔴 or 🟡: the uninstall command, the 1 GB of change log, and the port Railway expects | Important | Fixed in the section and in items 7 and 10 above |
| Recommending a host "when a contractor needs it" touches a source's terms of use, and a host holds a copy of the records. Only the tunnel document named the lawyer's review as a gate | Important, flagged and not decided | The hosting document, Q72 and the section now say that a host is not permission to show the app to a contractor, and flag the copy on another company's servers for the lawyer's review. Nothing is decided |
| A port such as `²` passed `isdigit()` and then stopped the start with an error that repeats the value | Nit | Fixed, with three more cases in the test |
| `serve.py` left Uvicorn's list of trusted forwarders to an environment variable | Nit | Fixed (decision 11) |

The reviewer was unsure of one more point and did not count it: the loader asks for 1 GB of memory per index build, and the documents priced Postgres at 1 GB. The hosting document now says so (item 11 above).

**Round 2** (one reviewer on round 1's fix commit and on the changed sentences of the Human review section).

**0 Important and 3 Nit.** The reviewer changed copies of the Dockerfile and the ignore file and ran the tests against them: `env APP_ALLOW_OTHER_MACHINES=yes`, `arg APP_ACCESS_CODE`, `copy . .`, a final `user root`, `RUN export APP_ACCESS_CODE=x` and a `RUN` that writes a setting into a file each fail a test now, and so does an ignore file without one of the `**/` patterns. It confirmed that the new comment about Uvicorn is true of the installed version, 0.54.0.

| Finding | Tag | Answer |
|---|---|---|
| The new text pinned the lawyer's review on `docs/access/sunbiz.md`. That note says its two terms questions concern resale in the later phases and do not block Phase 1, the contractor-facing checks. The gate itself is right, and it comes from the Florida brief | Nit | Fixed in the hosting document, in Q72, in the section and in this report. The text names the brief's gate and keeps the one new flag, that a host holds a copy of the source records |
| The row about removing the app's deployment gave the bill for one of the two cost cases only | Nit | Fixed: it gives both |
| The test of the documented run line still passed with `--publish 8000:8000` or `-P` added, and a comment about the port cases was wrong for one of them | Nit | Fixed. No reviewer read this last commit |

---

## 5. Cost

| Item | Rate | Units | Cost |
|---|---|---|---|
| Snowflake | About $2 a credit | 0 credits. The leg made no call to Snowflake | $0 |
| Claude API, the extraction step | 🟡 About $0.0004 a call | 0 calls | $0 |
| Hosting, accounts, Docker | | None created or installed | $0 |
| Postgres and Python on the Mac | Free | | $0 |

---

## 6. Open decisions for Andres

No decision of this leg is open. Andres answered question Q72 on Dec 3, 2026: no paid host for now, the Cloudflare Tunnel from the Mac when he wants the app on his phone, and Railway Pro when a contractor needs the app while the Mac is asleep. Nothing was bought and no account was created. The question as it was put to him follows, kept as history.

1. **Where should Datum be hosted, now that the database does not fit Railway's Hobby plan (question Q72)?** Decision d18 chose Railway when the database was planned at a size that fit. Today it is 6,362 MB against Hobby's 5 GB. The choices are Railway Pro at $20 to $33 a month 🟡, Supabase Pro for the database with the app on Railway Hobby at about $30 a month 🟡, or no host for now and the Cloudflare Tunnel from the Mac at $0 🟡. **My recommendation: no host for now, and Railway Pro when a contractor needs the app while the Mac is asleep**, because nobody else uses the app yet and one provider is simpler than two.
