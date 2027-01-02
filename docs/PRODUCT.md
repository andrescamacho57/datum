# What Datum is, on one page

Read this before you decide what to build or how it should behave. The long version is `docs/PROJECT_CONTEXT.md`, and approved decisions are in `docs/decisions.json`. They win over this page.

## Who it is for

A small trade contractor in Florida, such as an owner of an air conditioning company with five employees. A new commercial client asks to pay 30 days after the job. The contractor is outside on a phone, remembers half of the client's name, and has a minute.

## The question it answers

"Is this a real, active company, and what is on the public record against it?"

## What good looks like

1. **The right company comes first, however it is typed.** People type a trade name, a slip, a store with its city or an address. When a company is in the register and the name people use for it doesn't find it, that is our bug. When it isn't in the register, "not found" is the right answer.
2. **Every record links to its official source**, or to the official search page with the record's number, and says when it was fetched.
3. **"Can't tell" beats a wrong answer.** A link between a record and a company is confirmed, ambiguous or not found. Datum never fills a gap with a guess.
4. **The record speaks, and Datum doesn't conclude.** "1 federal tax lien, filed Mar 3, 2026" is a fact. "Risky client" is a conclusion, and it never appears.
5. **The answer is on the first screen of a phone.** Details come below it.

## What it will not do

- It never looks up a person, and it never shows a person's credit or history. A company's registered address is shown as the state has it, without a "care of" line (decision d80), and that can be somebody's home (questions Q54 and Q140 in `docs/open_questions.md`).
- It gives no score and no advice on whether to take a job.
- It covers Florida only, until 10 users pay.
- It doesn't lend, insure, collect or file liens.

## What to work on

The order of work is the Next list in `PROGRESS.md`.
