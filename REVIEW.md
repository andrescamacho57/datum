# REVIEW.md: how a change goes live in Datum

Claude builds, reviews and merges. Andres decides what is on the owner's list. It was tried from December 24, 2026, and Andres kept it for good on December 26 (decision d55). The approach is Anthropic's: ask what could go wrong with this change and which check should catch it, not whether a person read every line (https://claude.dev/blog/solving-code-review-at-anthropic/).

## What failure looks like

| Failure | Example |
|---|---|
| A report says something false about a company | A lien linked to the wrong company, a released lien shown as open, a sentence that draws a conclusion |
| A person's data gets past staging | A name column in an intermediate model, a person's name in a test file or a report |
| A load loses or doubles rows without saying so | The rows loaded differ from the source's own total |
| A check that cannot fail | A filter that removes the rows the test was meant to count |
| A fact with no source | A flag without `source_url` or `fetched_at` |
| A secret or a personal detail lands in git | A key, a password, a personal email address. The repo is public |
| Money is spent by surprise | A larger warehouse, a removed spending cap, a paid service |

## When Claude merges

Merge without asking when all five are true:

1. The checks on GitHub are green.
2. A fresh reviewer, who did not write the change, found no Important problem, or the ones it found are fixed (see "How deep to review").
3. The author used the changed part the way a contractor would (`.claude/skills/verify/SKILL.md`), and the proof is on the pull request. A change that a contractor can't see needs the check that proves it works.
4. One revert takes the change back.
5. The change is not on the owner's list, or Andres said yes to it and the description links to that yes.

## The owner's list

Ask Andres before you build, with your recommendation, and wait for the answer. Put a line in the description that starts with "Andres's answer:" and holds a link to it. `scripts/owner_check.py` turns a pull request red when it touches a file of item 6 and has no such line. For the other items the reviewer looks (question 8).

1. A new rule for which company a search shows, or for what a report says about one. Making an agreed rule work as agreed is not a new rule.
2. A person's data, the FCRA (the federal law on personal credit data) or a source's terms of use.
3. Passwords, keys, sign-in or spending caps.
4. A new cost or a promise of money.
5. Anything one revert can't take back, such as deleting data, loading the live database outside the approved refresh, moving the domain or messaging a person.
6. The rules: this file, `CLAUDE.md`, `AGENTS.md`, `docs/review_process.md`, the project instructions, the checks on GitHub, or Claude Code's settings, hooks and agents.

Making a guard on one of these weaker counts too, wherever it is written, such as a brief's rule on privacy, on cost or on when to stop.

## How deep to review

- **Everyday changes** get one review by one fresh reviewer. Nobody reads the fixes again, unless a fix changed how Datum behaves.
- **Careful changes** are matching, report words, privacy, security, downloads, loads, public pages, and what steers later work: briefs, rulings and skills. They get a new review after each round of fixes until one finds nothing Important, three at most. When code under `src/` changes, run `/security-review` too.
- **Three reviews, then step back.** When the third still finds an Important problem, don't patch it, because nobody would read that fix. Choose a different approach, a smaller change, or dropping it. One new attempt, however it is split, gets three reviews. If it ends the same way, drop it. Review rounds alone never bring a change to Andres.
- **When you drop a change**, close its pull request with the reason, and put one line in the day's message to Andres that says what stays broken. If they asked for the change, add what was tried and what you recommend.

## What a finding looks like

- It quotes a file and a line, and it names the test that would catch the problem.
- It names the whole kind of mistake, so that the author fixes every case at once. A later review first checks that each earlier Important finding is fixed, and says which are not. It repeats no other finding. The third reads only that and what changed since the second.
- It is **Important** when it causes one of the failures above. Anything else is a **Nit**. A review lists three nits at most, and a nit never stops a merge.
- Wording is a nit. A false sentence that a contractor or the public will read is Important.
- Assume honest mistakes, and not a person who hides things on purpose (`docs/SECURITY.md`).
- Start with the count, such as "3 findings: 1 Important, 2 nits".

## Questions every review answers

1. What input would make each new test fail?
2. Do the loaded row counts equal the source's own totals?
3. Does a secret, or a person's name or contact detail, get into git? Does a person's data get past staging?
4. Does every flag trace to a CONFIRMED link, with `source_url`, `fetched_at` and a record number?
5. Do Duval rows past staging stay inside the list of allowed record types?
6. Does a Snowflake statement change or drop an existing object, or use a warehouse other than `datum_wh`?
7. Does a public page claim anything that `docs/decisions.json` or the code doesn't support?
8. Is anything on the owner's list, without a link to Andres's answer?

For a change to the rules or to a brief, look for a step an agent can't do alone, two rules that contradict each other, and a guard that got weaker without saying so.

In the downloaders, look for certificate checks switched off, a secret printed or logged, a command built from typed input, and a file written outside `data/`.

Skip `data/`, `target/`, `logs/`, the rows in `tests/fixtures/` (but check that they hold no person's name) and the text of `docs/legs/` reports.

## After a merge

- The live check runs after every release. If it fails, revert first and look for the cause second.
- After a failed live check, a plain revert of that release needs only green checks: no review, no proof and no yes from Andres. When it takes back a change to the rules, its "Andres's answer:" line links to the issue that the live check opened.
- For the seven days after the revert, changes to the part that failed go to Andres before they merge.
- Add the search or the test that would have caught it.
- After a day with two or more site changes, test them together on the live site (`.claude/skills/verify/SKILL.md`, "After a day of site changes"). A site change is one that alters what a search finds or what a page or a report shows. Each one passed its own review, and a fault can sit between them (decision d73).
