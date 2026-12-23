# Serving Datum from your Mac at app.datumriskservices.com, through a Cloudflare Tunnel

Written on Dec 3, 2026, in leg E2. **Nothing in this document was installed or run.** It is the list of commands and clicks for you to follow when you want to open Datum on your phone from anywhere, without paying for a host. Every fact from Cloudflare below was read on its own pages that day, and each is marked ✅ (read today on the linked page), 🟡 (not stated on the pages read) or 🔴 (my assumption).

## The answer first

- **What it is.** A Cloudflare Tunnel is a small program on your Mac, `cloudflared`, that opens a connection OUT to Cloudflare. Cloudflare then sends visitors of `app.datumriskservices.com` down that connection to the app on your Mac. Your router is not opened and your home address is not published.
- **What it costs.** 🟡 $0 a month as far as I could read, and Cloudflare asks for a payment card anyway (details under "Cost").
- **What it needs from you.** The Mac must be awake, with Postgres, the app and `cloudflared` running. When the Mac sleeps, the address stops answering.
- **The one app setting that matters.** `APP_ALLOW_OTHER_MACHINES=yes`. Without it the app answers 403 to every visitor that comes through the tunnel. I tested that on Dec 3 (see "Why that setting").
- **Three locks, in this order.** Cloudflare Access (only your email gets past Cloudflare), then the app's own access code, then the fact that the app still listens on `127.0.0.1` only.

```
your phone ──HTTPS──▶ Cloudflare ──▶ Cloudflare Access: is this andres's email?  ──no──▶ blocked at Cloudflare
                                          │ yes
                                          ▼
                          the tunnel (an outgoing connection your Mac opened)
                                          │
                                          ▼
                      cloudflared on your Mac ──http──▶ 127.0.0.1:8000  the Datum app
                                                              │
                                                              ▼
                                         the app's gate: access code?  ──no──▶ 401, the browser's sign-in box
                                                              │ yes
                                                              ▼
                                                          the page
```

## Cost

| Item | Rate | Units | Monthly estimate |
|---|---|---|---|
| Cloudflare Tunnel | 🟡 No price is stated on the pages I read. The account-limits page allows 1,000 tunnels per account and names no charge ✅ | 1 tunnel | 🟡 $0 |
| Cloudflare Zero Trust Free plan (Access is part of Zero Trust) | 🟡 The plan page says "Start a proof of concept with our free plan today." ✅ and gives no price or user limit in the text I could read | 1 user | 🟡 $0 |
| A payment card on file | ✅ "If you chose the Zero Trust Free plan, this step is still needed but you will not be charged." | once | $0 |
| The domain | Already yours, already on Cloudflare | | no change |
| Claude API, the extraction step | 🟡 About $0.0004 a search (the plan's figure) | your own searches | cents |

Sources, all read on Dec 3, 2026:
- Zero Trust plans: https://www.cloudflare.com/plans/zero-trust-services/
- The card on the Free plan: https://developers.cloudflare.com/cloudflare-one/setup/
- Limits: https://developers.cloudflare.com/cloudflare-one/account-limits/
- `https://www.cloudflare.com/zero-trust/pricing/` answered "not found", and `https://www.cloudflare.com/products/tunnel/` redirects to the documentation, so neither gave a price.

🟡 Because no page I could read states "$0" for the Free plan or for Tunnel, check the price on the plan screen in step 2 before you confirm it. If that screen shows anything other than $0 for the Free plan, stop there.

## Why that setting: how the app's gate treats another machine

Working rule W8 of the Florida brief says the app is private and fails closed. In `src/datum/web/app.py` one piece of code, the gate, runs around every request, and its first check is this:

```python
client = request.client.host if request.client else ""          # the address the request came from
if local_only and client not in LOOPBACK:                       # not this machine: refused, before anything else is looked at
    answer = PlainTextResponse("", status_code=403)
```

- `LOOPBACK` is `127.0.0.1` and `::1`, the two addresses that mean "this machine itself".
- `local_only` is true unless the environment variable `APP_ALLOW_OTHER_MACHINES` is exactly `yes`.

`cloudflared` runs on your Mac and connects to the app from `127.0.0.1`. So you might expect the gate to let its requests through with no setting. It does not, and the reason is worth knowing.

- Cloudflare adds a header to every request it forwards, `X-Forwarded-For`, which holds the visitor's real address ✅ (https://developers.cloudflare.com/fundamentals/reference/http-headers/).
- Uvicorn, the program that serves the app, trusts that header when the connection comes from `127.0.0.1`, and reports the visitor's address as the client. That is Uvicorn's default behavior.
- So the gate sees your phone's address, which is not loopback, and answers 403.

✅ I tested this on Dec 3 with the real app on this Mac and a made-up visitor address in that header:

| Request from this Mac, carrying `X-Forwarded-For: 203.0.113.9` | Without the setting | With `APP_ALLOW_OTHER_MACHINES=yes` |
|---|---|---|
| The right access code | 403 | 200 |
| No access code | 403 | 401 |
| A wrong access code | 403 | 401 |

🟡 I did not test it through a real tunnel, because nothing was installed. If `cloudflared` sent no such header, the app would see `127.0.0.1` and the access code would still be asked for. Either way the access code is required, and setting `APP_ALLOW_OTHER_MACHINES=yes` is what makes the tunnel work.

**What the setting does NOT do.** It does not remove the access code. It lets a request from another machine reach the access-code check, and since question Q43 was built it lets one address answer without the code: a plain GET of `/robots.txt`, the file that tells a search engine's crawler to stay out. Uvicorn still listens on `127.0.0.1`, so a machine on your home network still cannot connect to the app directly: only `cloudflared`, on the Mac itself, can.

## Before you start

1. Postgres is running: in the VS Code (Visual Studio Code) terminal, `brew services start postgresql@17`.
2. Your secrets file in `~/datum` holds an `APP_ACCESS_CODE` line (leg C4's report, section 7, step 1). Make it long: four unrelated words with hyphens. This code is the second lock, so do not reuse a password.
3. You can sign in at https://dash.cloudflare.com with the account that holds `datumriskservices.com`.

## Step 1. Install cloudflared

**Why.** It is the program that opens the tunnel from your Mac.

In the VS Code terminal:

```
brew install cloudflared
```

| Piece | What it does |
|---|---|
| `brew` | Homebrew, the program that installs command-line tools on a Mac |
| `install` | Download and install |
| `cloudflared` | Cloudflare's tunnel program. The final `d` stands for daemon, a program that runs in the background |

✅ The command is Cloudflare's own (https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/). It is free.

**Done when** `cloudflared --version` prints a version number.

## Step 2. Turn on Zero Trust, on the Free plan

**Why.** Cloudflare Access, the lock that admits only your email, is part of Zero Trust, and it has to exist BEFORE the tunnel publishes the app. Cloudflare's own page says: "If you do not have an Access application in place, the published application will be available to anyone on the Internet." ✅

1. Open https://one.dash.cloudflare.com and pick your account.
2. If it asks for a team name, type one, such as `datum`. It becomes part of the address of your sign-in page.
3. Choose the **Zero Trust Free** plan. 🟡 Check that the screen shows $0.
4. Enter a payment card when asked. ✅ Cloudflare's page says the step "is still needed but you will not be charged."

**Done when** you see the Zero Trust dashboard with a menu on the left.

## Step 3. Add the email code as a way to sign in

**Why.** Access has to know how to check who you are. A one-time PIN is the simplest way: Cloudflare emails you a code. ✅ It is no longer switched on by default for a new organization.

1. In the Zero Trust dashboard, go to **Integrations** > **Identity providers**.
2. Select **Add new identity provider**, then **One-time PIN**.

Source: https://developers.cloudflare.com/cloudflare-one/identity/one-time-pin/

**Done when** One-time PIN is listed as a login method.

## Step 4. Create the Access application that admits only your email

1. Go to **Access controls** > **Applications**, and select **Create new application**.
2. Select **Self-hosted and private**, then **Add public hostname**.
3. In the **Domain** list choose `datumriskservices.com`, and type `app` as the subdomain, so the hostname reads `app.datumriskservices.com`.
4. Under **Access policies**, create one policy:
   - Action: **Allow**
   - Rule type: **Include**
   - Selector: **Emails**
   - Value: your own email address
5. Choose **One-time PIN** as the login method.
6. 🟡 **Session Duration** is how long a sign-in lasts before Cloudflare asks again. The page gives no default. A day is a sensible choice for a phone.
7. Select **Create**.

✅ "All Access applications are deny by default -- a user must match an Allow policy before they are granted access." So an email that is not yours gets no code. The sign-in page still says a code was sent, by design, so that nobody can test which addresses are allowed.

Sources: https://developers.cloudflare.com/cloudflare-one/applications/configure-apps/self-hosted-public-app/ and https://developers.cloudflare.com/cloudflare-one/policies/access/

**Done when** the application `app.datumriskservices.com` is listed with one Allow policy that holds one email.

## Step 5. Create the tunnel

**Why.** This makes the tunnel and the DNS (Domain Name System) record that points `app.datumriskservices.com` at it. I chose the tunnel that is managed from the dashboard, because every setting is then visible on one screen and you can delete it there.

1. In the Zero Trust dashboard go to **Networking** > **Tunnels**, and select **Create a tunnel**.
2. Type a name, such as `datum-mac`, and select **Create Tunnel**.
3. Choose **macOS**. The page shows one command that ends in a long token.
   - 🟡 Cloudflare's page does not print that command, so I cannot show it. It installs `cloudflared` as a service, which means it starts by itself when you log in.
   - **The token is a secret.** Anyone who has it can run your tunnel. Do not paste it into a file in the repo or into a chat.
   - **Do not paste the whole command into the terminal as it is.** A shell saves every command line in its history file, `~/.zsh_history`, and the token would sit there in plain text. Give the shell the token on its own first:
     ```
     read -s TUNNEL_TOKEN
     ```
     Paste ONLY the token (the long last part of Cloudflare's command) and press Enter. `read -s` keeps it off the screen and out of the history. Then type the rest of Cloudflare's command with `"$TUNNEL_TOKEN"` where the token stood, and forget it afterwards:
     ```
     sudo cloudflared service install "$TUNNEL_TOKEN"
     unset TUNNEL_TOKEN
     ```
     🔴 `sudo cloudflared service install <token>` is the command as I expect the page to show it. If the page shows another command, keep its words and put `"$TUNNEL_TOKEN"` in place of the token.
   - If the token did land in the history, open the tunnel in the dashboard and refresh its token 🟡 (the pages I read do not list the clicks), and delete that line from `~/.zsh_history`.
4. Wait until the page shows the connection, then select **Continue**.
5. Open your tunnel, open the **Routes** tab, select **Add route**, then **Published application**.
6. Subdomain `app`, domain `datumriskservices.com`.
7. **Service URL**: `http://localhost:8000`
8. Select **Add route**.

Source: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/get-started/create-remote-tunnel/

**Done when** the tunnel is listed with the status `Healthy`.

## Step 6. Start the app so that it answers the tunnel

In the VS Code terminal:

```
cd ~/datum
source .venv/bin/activate
APP_ALLOW_OTHER_MACHINES=yes PYTHONPATH=src uvicorn datum.web.app:app --host 127.0.0.1
```

| Piece | What it does |
|---|---|
| `cd ~/datum` | Moves the terminal into the project folder |
| `source .venv/bin/activate` | Switches this terminal to the project's own Python and packages |
| `APP_ALLOW_OTHER_MACHINES=yes` | A setting for this one command. It lets a request that came from another machine reach the access-code check, and it lets `/robots.txt` answer without the code. Type it exactly: only the lower-case word `yes` works |
| `PYTHONPATH=src` | Tells Python that the `datum` package is in the folder `src` |
| `uvicorn` | The program that serves the app |
| `datum.web.app:app` | Which app to serve: the thing called `app` in `src/datum/web/app.py` |
| `--host 127.0.0.1` | Listen only for this Mac itself. Leave it as it is: `cloudflared` is on this Mac. Do NOT type `0.0.0.0` here |

The app reads `APP_ACCESS_CODE` and `ANTHROPIC_API_KEY` from your secrets file, as before.

**Done when** the terminal says `Uvicorn running on http://127.0.0.1:8000`.

**After every start or restart, run the smoke check** (added Dec 16, 2026). The app keeps the first terminal tab busy, so open a second tab of the same terminal and type:

```
cd ~/datum
bash scripts/smoke_search.sh
```

It asks the app for `/healthz` and then runs one extraction on a made-up note, which is one real call to the Claude API on the model the extraction step uses. It prints one sentence and ends with exit code 0 when both passed, or 1 when either failed. `/healthz` alone is not enough: it answers `200` without the extraction step, so on Dec 16, 2026 the app looked healthy while every search answered "The search is unavailable right now".

One cause it names when it sees it: a terminal that already holds an `ANTHROPIC_API_KEY` of its own. The app uses that key and not the one in your secrets file, because the secrets file never replaces a variable that is already set. A terminal that a coding agent runs commands in can hold such a key. Start the app from there with `env -u ANTHROPIC_API_KEY` in front of the command, which removes that one variable for that one command and puts no key on the command line.

The check runs in a process of its own and sees the environment of the terminal it is run from, not the app's. A second tab matches the first only while nothing was exported by hand in the first. An agent that starts the app detached, with `nohup` and `&`, runs the check in the same shell, right after the start, with the same `env` words in front of it that stood in front of the start: an app started with `env -u ANTHROPIC_API_KEY` is checked with `env -u ANTHROPIC_API_KEY bash scripts/smoke_search.sh`. A check whose environment differs from the app's can pass while the app's searches fail, or fail while they work.

## Step 7. Try it from your phone

1. Turn the phone's Wi-Fi off, so that it is certainly not on your home network.
2. Open `https://app.datumriskservices.com`.
3. Cloudflare's sign-in page appears. Type your email, select **Send login code**, and type the code from the email. ✅ The code lasts 10 minutes and works once.
4. The browser's own sign-in box appears next. Type anything as the name and your access code as the password.
5. You see "Check a company".

🟡 Two things I could not check without running it:
- That the app's sign-in box (HTTP Basic) passes through Cloudflare unchanged. Cloudflare's pages do not mention it. If the box never appears and you get an error instead, that is the first thing to tell me.
- That the page loads in under 3 seconds on a phone network (acceptance test A1).

**Done when** you have searched for a company on the phone, over mobile data, and read its report. Then try it once in a private browser window with an email that is not yours: you should never reach the app's sign-in box.

## How to turn it off

From quickest to most complete:

| What you want | What to do |
|---|---|
| Stop it for now | Press Control and C in the terminal that runs the app. The address then shows a Cloudflare error page, and nothing of Datum is reachable |
| Stop the tunnel too | In the Zero Trust dashboard, **Networking** > **Tunnels**, open the tunnel and delete it. 🟡 Cloudflare's pages do not list the clicks |
| From the terminal | `cloudflared tunnel list` shows your tunnels. `cloudflared tunnel delete <NAME>` deletes one ✅. A tunnel with a live connection is not deleted until `cloudflared` is stopped, or the command is given `-f` ✅ (https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/local-management/tunnel-useful-commands/) |
| Stop `cloudflared` starting at login | 🔴 `sudo cloudflared service uninstall`. The command exists in the program, and the pages I read do not document it. **Check that it worked:** after the next login, `pgrep cloudflared` should print nothing. Until it does, the tunnel program still starts with its token. Deleting the tunnel, the row above, makes that token useless either way |
| Remove the address | In https://dash.cloudflare.com, open `datumriskservices.com`, go to **DNS**, and delete the record named `app` |
| Remove the lock | In the Zero Trust dashboard, **Access controls** > **Applications**, delete `app.datumriskservices.com`. Do this LAST: while the tunnel and the record exist, the Access application is what keeps strangers out |

After you stop the app, start it the normal way next time, without `APP_ALLOW_OTHER_MACHINES=yes`.

## What this is not

- It is not hosting. A contractor could not rely on it, because it stops when your Mac sleeps. `docs/hosting_options.md` covers a host.
- Question Q43 has since been built: with the setting on, a crawler can read `/robots.txt` without the access code, and the file tells it to stay out. With Access in front, a crawler does not reach the app at all.
- The app shows a real company's public record to whoever passes both locks. Today that is you. Before anyone else gets a code, one gate outside this leg still applies, which is the link hand checks. The 90% bar and the lawyer's review were gates too. Decision d36 made the bar a goal for after the launch, and decision d33 moved the lawyer's review to later, before Datum is offered to contractors beyond the launch.
