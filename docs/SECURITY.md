# What Datum guards against, on one page

Read this before you review a change, so the review looks for what matters here. Datum is a public search over public business records. It has no accounts, no payments and no uploads, and it never saves the note a visitor types.

## What could really hurt

| Harm | What stops it today |
|---|---|
| A person's data reaches a page or the public repo | The rule is that no person's name goes past staging, the first cleaning step (rulings R4 and R11). A dbt test refuses a column that is named for one, and it can't see a name inside another column. A "care of" line in a company's address is left out of every page (decision d80). Known gap: a name that stands in an address line with no mark before it, or with one spelled in a way the rule doesn't know, still shows on a report and on the cards of an address search (question Q140). Reviewers check test data for names |
| A report blames the wrong company | A record is shown only when its link to the company is confirmed (ruling R1). Every record links to its official source |
| A password or key lands in the repo | A hook refuses commands that name a secrets file. Reviewers look for secrets. Nothing scans for them yet |
| A stranger runs up the bill | 20 searches in 10 minutes for each network address, 2,000 model calls a day for the whole app, and 20 seconds for each search. The first two cover searches only. Nothing limits how many report pages someone opens, and Railway's hard limit of $40 a month stops the bill by taking the app offline |
| The key of the nightly refresh gets out | Its login can add raw rows and build the live tables, and it can't change the spending cap, the users or the development tables. Whoever has the key could change the live tables, so a wrong report could go out with the next load. They could also read every raw table, and some of these public records hold people's names. The cap stops what it runs on our warehouse, and not Snowflake's AI functions, which every login may use. One line locks the login (`snowflake/34_refresh_login.sql`) |
| The database is opened to the internet | It has no public address. Only the app reaches it, inside Railway's private network |
| A page is used against its visitor | The app escapes what it prints, loads nothing from other sites and can't be shown inside another page |
| A visitor's search leaks | The note travels in the body of the request, is never logged and is on no page. It goes to Claude's API, which reads the name, city and street out of it. Those stay in the app's memory with the page that lists the companies, for a report opened from the list and for the Back button, and never on disk. The list's address is a random code, and whoever has it can open the list until it is dropped. The privacy page says all of this. A report's address holds another code, which doesn't open the list, and both codes stand in the server's log with the address of the page (decision d44) |

## What we don't guard against

- **Someone on the project who hides things on purpose.** One person and their agents write the code. Reviews and hooks catch honest mistakes. They would not stop a person who wants to get around them, so a finding about that is not Important.
- **A flood of traffic.** The search limits protect the model's bill and the database. They would not keep the site up in an attack.
- **Copying the public records from our pages.** They are public, and nothing limits how many report pages someone opens today.
- **Exact limits.** The counts live in the app's memory, so every release starts them again from zero.

When Datum gets accounts, payments or saved searches, this page is wrong and has to be written again first.

## What always goes to Andres

Passwords, keys, sign-in, spending caps, a person's data, the FCRA (the federal law on personal credit data) and a source's terms of use (`REVIEW.md`, the owner's list).

## When a secret or a person's data got out

1. Tell Andres at once. A deleted line stays in Git's history and in copies, so deleting is not enough.
2. For a key: Andres cancels it where it was issued and makes a new one.
3. For a person's data that the code put on a page: take the release back. When it came with the data, a revert doesn't remove it, so ask Andres at once to close the app (`docs/deploy_railway.md`, "To lock it again") or to approve a corrected load. Ask before rewriting any history.
4. Add the test that would have caught it.
