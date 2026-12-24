# What Datum is, on one page

Read this before you decide what to build or how it should behave. The long version is `docs/PROJECT_CONTEXT.md`, and approved decisions are in `docs/decisions.json`. They win over this page.

## Who it is for

A small trade contractor in Florida, such as an owner of an air conditioning company with five employees. A new commercial client asks to pay 30 days after the job. The contractor is outside on a phone, remembers half of the client's name, and has a minute.

## The question it answers

"Is this a real, active company, and what is on the public record against it?"

## What good looks like

1. **The right company comes first, however it is typed.** People type a trade name, a slip, a store with its city or an address. When a typed name finds nobody, that is our bug and not the contractor's mistake.
2. **Every line links to its official record** and says when it was fetched.
3. **"Can't tell" beats a wrong answer.** A link between a record and a company is confirmed, ambiguous or not found. Datum never fills a gap with a guess.
4. **The record speaks, and Datum doesn't conclude.** "1 federal tax lien, filed Mar 3, 2026" is a fact. "Risky client" is a conclusion, and it never appears.
5. **The answer is on the first screen of a phone.** Details come below it.

## What it will not do

- It never shows a person's credit, home address or history. Datum is about businesses.
- It gives no score and no advice on whether to take a job.
- It covers Florida only, until 10 users pay.
- It doesn't lend, insure, collect or file liens.

## How to choose between two pieces of work

Take the one that helps more contractors find the right company, and then the one that makes a report more complete or more current. A bug that a contractor can see goes before a new feature. Work on our own rules and tools comes last, unless it is what slows the other two.
