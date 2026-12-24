# What Datum guards against, on one page

Read this before you review a change, so the review looks for what matters here. Datum is a public search over public business records. It has no accounts, no payments and no uploads, and it never saves the note a visitor types.

## What could really hurt

| Harm | What stops it today |
|---|---|
| A person's data reaches a page or the public repo | No person's name goes past staging, the first cleaning step (rulings R4 and R11). A dbt test keeps names out of the marts. Reviewers check test data for names |
| A report blames the wrong company | A record is shown only when its link to the company is confirmed (ruling R1). Every line links to its official record |
| A password or key lands in the repo | A hook refuses commands that name a secrets file. Reviewers look for secrets. GitHub's secret scanning is planned |
| A stranger runs up the bill | 20 searches in 10 minutes for each network address, 2,000 model calls a day for the whole app, and 20 seconds for each search |
| The database is opened to the internet | It has no public address. Only the app reaches it, inside Railway's private network |
| A page is used against its visitor | The app escapes what it prints, loads nothing from other sites and can't be shown inside another page |
| A visitor's search leaks | The note travels in the body of the request, is never logged and is on no page. It goes to Claude's API, which reads the name, city and street out of it. Those stay in the app's memory for a report opened from the list, and never on disk. The privacy page says all of this |

## What we don't guard against

- **Someone on the project who hides things on purpose.** One person and their agents write the code. Reviews and hooks catch honest mistakes. They would not stop a person who wants to get around them, so a finding about that is not Important.
- **A flood of traffic.** The limits protect the bill and the database. They would not keep the site up in an attack.
- **Copying the public records from our pages.** They are public. The limits only slow it down.
- **Exact limits.** The counts live in the app's memory, so every release starts them again from zero.

When Datum gets accounts, payments or saved searches, this page is wrong and has to be written again first.

## What always goes to Andres

Passwords, keys, sign-in, spending caps, a person's data, the FCRA (the federal law on personal credit data) and a source's terms of use (`REVIEW.md`, the owner's list).

## When a secret or a person's data got out

1. Tell Andres at once. A deleted line stays in Git's history and in copies, so deleting is not enough.
2. For a key: Andres cancels it where it was issued and makes a new one.
3. For a person's data: take the release back, and ask Andres before rewriting any history.
4. Add the test that would have caught it.
