# Which model does what, and how fast to spend the plan (Nov 18, 2026)

## Models

| Work | Model | Why |
|---|---|---|
| Building a leg in Claude Code | Opus 5.6 at `high` effort | The best model writes the code |
| Reviewing a leg (`reviewer` subagent) | Opus 5.6 | The reviewer starts fresh. It has not seen the conversation in which the change was written, so it judges the change from the diff |
| Helper agents (the other subagents) | Opus 5.6 | No smaller model for judgment work. A subagent that names no model runs on the model of the session that calls it |
| Scheduled tasks (roadmap refresh, outreach) | Opus 5.6 at `medium` effort | Judgment-heavy and unattended. Andres chose `medium` on Dec 26, 2026 |
| Chats and threads in the Claude app | Opus 5.6 | The best model reviews, teaches and writes the documents |
| Wording messages to people outside the project (an email, a forum post, a reply) | ChatGPT's 6.3 Astra at `medium` effort, or `high` when it matters more | Andres chose it on Dec 26, 2026, and approves each text before it goes out. Outreach emails reuse the wording Andres already approved |
| Field extraction inside the app (`src/datum/extract.py`) | Haiku 5.5 at `low` effort | Paid per token through the API, not the plan. The smallest model that passes the eval |

**The rule behind the table.** Andres set it on Dec 23, 2026: always use the best model, and when it is not clear which one that is, let artificial intelligence benchmarks decide. Opus 5.6 took over from Fable 5.2 because it is better and also cheaper, but the rule asks for the best model and not for the cheapest. Two jobs in the table do not follow it. One is the wording of messages to people outside the project: Andres named that model directly, and this file has no benchmark for it. The other is the app's extraction call. The smallest model that passes the eval does it, and Andres kept it there on Dec 19, 2026, because most of the misses start in the search and not in the reading of the note.

- **Benchmarks.** On the [Artificial Analysis Intelligence Index](https://artificialanalysis.ai/models/comparisons/claude-opus-5-6-vs-claude-fable-5-2), one score made from many tests, Opus 5.6 has 61 points and Fable 5.2 has 58, both at `high` effort. Effort is the setting for how much a model thinks before it answers.
- **Cost.** At [Anthropic's list prices](https://platform.claude.com/docs/en/models/overview), a million tokens of new text read and a million written cost $4 and $20 on Opus 5.6, and $8 and $40 on Fable 5.2. Text read again from the cache, which is a short-term copy of earlier text, costs the same on both.
- **The tradeoff.** The builder and the reviewer are now the same model, and so a kind of mistake that one misses, the other may miss too. What still makes the review worth having is the fresh start: Anthropic's [best practices for Claude Code](https://code.claude.com/docs/en/best-practices) say that a fresh reviewer helps because it has not seen the author's reasoning.
- **When to look again.** Look again when a new Claude model comes out, or when Opus 5.6 at `high` effort fails a leg. Anthropic still names Fable 5.2 for "demanding reasoning and long-horizon agentic work".

**This file records the choice and does not make it.** Nothing reads this file to pick a model, so these settings have to agree with it:

- **Claude Code in this repo** takes its model and its effort level from `.claude/settings.json`, in the terminal and in the VS Code panel ([Claude Code's settings](https://code.claude.com/docs/en/settings)). That file wins over the defaults that `/model` and `/effort` save on a computer. A flag or a choice made inside the session wins over the file, and so do `.claude/settings.local.json` and the shell variables `ANTHROPIC_MODEL` and `CLAUDE_CODE_EFFORT_LEVEL` ([the order](https://code.claude.com/docs/en/settings#settings-precedence)). `/status` shows the model that runs, so look at it before a long build. A session that was open before a change, or one that is resumed, keeps the model it had.
- **Start Claude Code in the top folder of a checkout**: `~/datum`, or the top folder of a worktree, which is a second working folder of the repo with its own copy of the settings file. Claude Code reads `.claude/settings.json` from the folder it starts in, and not from a folder above it ([where the file is read](https://code.claude.com/docs/en/settings#where-claude-code-keeps-the-local-file-in-a-git-repository)). A session started further down, such as in `pipeline/`, runs on the computer's own model, and it runs without this repo's hooks and permission rules.
- **The desktop app is different.** The model there is the one in the model picker under the prompt box ([the desktop app's page](https://code.claude.com/docs/en/desktop#shared-configuration)), so check the picker before a build. A worktree session started there reads the settings file of the main checkout ([worktrees](https://code.claude.com/docs/en/worktrees#what-worktrees-share-with-the-main-checkout)).
- **The settings file names the full ID and not the short name `opus`.** The short name moves to a newer Opus when Claude Code updates, and no commit would show that the model had changed. Opus 5.6 needs Claude Code 2.1.354 or later. An older version [stops with an error](https://code.claude.com/docs/en/errors#claude-code-does-not-support-this-model), and then the terminal needs `claude update` and the VS Code panel needs an update of its extension. The cost of the full ID is that every change of the builder's model edits `.claude/`, which makes it a High-tier pull request.
- **The effort level is written down** because Opus 5.6 starts at `medium` where nothing sets one ([Claude Code's model settings](https://code.claude.com/docs/en/model-config)). `high` is the level at which the benchmark above compared the two models, and the level Andres used with Fable 5.2 in Claude Code (project chat, Dec 17, 2026). It uses more of the plan's weekly allowance than `medium`, for the builder and for its subagents, the `reviewer` included, and nobody has measured how much more 🟡. The file can hold `low`, `medium`, `high` or `xhigh`. It cannot hold `max`, which `--effort max` gives to one session.
- **For one session only**, a flag wins over the file and saves nothing. `claude --model claude-fable-5-2 --effort medium` changes both. `--model` alone keeps the level `high`. `--effort medium` alone also lowers the `reviewer` to `medium`, because it runs on the same model as the session. In the VS Code panel, choose another model or level in the model picker, and the next new session in this repo follows the file again. A session that a phone starts through `claude rc` does not get the flags, so pick the model and the level on the phone ([Remote Control](https://code.claude.com/docs/en/remote-control)).
- **A test keeps the settings file and the table in step.** `tests/test_claude_settings.py` fails when `.claude/settings.json` and the first row of the table above name a different model or level.
- **Threads in the Claude app** have a model and an effort setting of their own, on [the project's settings page](https://code.claude.com/docs/en/claude-projects#choose-models-and-let-claude-manage-context).
- **A scheduled task** has a model setting and no effort setting. All nine Datum tasks wake a thread of their own, and a run takes the model and the effort of that thread. So a change is made in each thread, and the model shown in the task list does not prove what ran. These nine threads are the exception to the `high` that the history below gives for chats and threads.
- **ChatGPT's 6.3 Astra** is not a model that Claude Code can start. A session opens a new chat at chatgpt.com in Andres's Chrome and picks the model and the effort there, so Andres's Mac has to be on. A scheduled task that drafts messages carries its own steps for this in its prompt, which is not in this repo.
- **The `reviewer` subagent** has `model: opus` in its file, which means the newest Opus, or the session's own version when the session already runs on an Opus ([how a subagent's model is chosen](https://code.claude.com/docs/en/sub-agents)). A subagent with no `model:` line in its file runs on the same model as the session that calls it. Three small helpers that come with Claude Code name a smaller model themselves, and they stay as they are: one answers questions about Claude Code, one reads a web page and one sets up the status line.

## History: which model did which job

Each row is one stretch of time in which the choice for a job stayed the same. When a model or its effort level changes, write the date in the old row's "To" column, add a new row, and change the table above in the same pull request. When it is the builder's, three more places have to match in that pull request: `.claude/settings.json`, the effort line under "Cost hygiene" in `docs/mvp_plan_nov8.md`, and the sentence on who builds in `docs/project_instructions.md`. The helper agents run on the builder's model and level. The `reviewer` takes its level from the settings file whatever model builds, and it takes the builder's model too when both are an Opus. So change their rows with it. Never delete an old row, and change nothing else in it. In data engineering this shape is called a type 2 slowly changing dimension, which is a table that keeps every past value with the dates it held.

| Job | Model | From | To | Why | Source |
|---|---|---|---|---|---|
| Building | Fable 5.2 | Nov 11, 2026 | Dec 23, 2026 | The strongest model writes the code | `PROGRESS.md`, Day 8, and this file from commit `c6ee605` |
| Building | Opus 5.6 at `high` effort | Dec 23, 2026 | now | It scores higher than Fable 5.2, and it costs half as much for new text and for what it writes | Andres's decision, Dec 23, 2026, and commit `597a854` for the level |
| Reviewing | Opus 5.5 | Nov 18, 2026 | Dec 23, 2026 | A reviewer that is a different model from the author reads the change independently | Commit `c6ee605`. The reviewer's file says `opus`, and the reports of legs G1, G2 and G3 could not confirm the version 🟡 |
| Reviewing | Opus 5.6 | Dec 23, 2026 | now | The newest Opus. The check now rests on the fresh start, not on a different model | Commit `9d73c39`, and Andres on Dec 23, 2026 |
| Answering the quiz of a High-tier pull request (`blind-reviewer` subagent) | Opus 5.5 | Dec 2, 2026 | Dec 2, 2026 | The same reason as reviewing. The quiz was dropped the same day | Commits `6197375` and `dc265fe` |
| Helper agents | Opus 5.5 | Nov 18, 2026 | Dec 23, 2026 | No smaller model for judgment work | The project instructions, under a heading dated Nov 18 (commit `58957d9`). No log shows which model each one ran on 🟡 |
| Helper agents | Opus 5.6 | Dec 23, 2026 | now | The newest Opus | `docs/project_instructions.md`, Dec 23, 2026 |
| Scheduled tasks | Opus 5.5 | Nov 13, 2026 | Dec 22, 2026 | Judgment-heavy and unattended. The exception, on Fable 5.2, was the task that checks whether outreach email lands in spam | The Datum Roadmap's usage log: all 44 scheduled runs it holds, from Nov 13 to Dec 7. For Dec 8 to Dec 22 and for the exception, the project's notes 🟡 |
| Scheduled tasks | Opus 5.6 | Dec 22, 2026 | Dec 26, 2026 | The newest Opus | For the date, the project's notes 🟡. The task list on Dec 23, 2026 shows it for six of eight Datum tasks. The outreach scorecard and the gift card replies show no model 🟡 |
| Scheduled tasks | Opus 5.6 at `medium` effort | Dec 26, 2026 | now | Andres asked for it. Before the change eight of the nine Datum tasks ran at `high` and one, the night research, already at `medium`. The settings of all nine threads were read back after the change | Andres in the project chat, Dec 26, 2026 |
| Chats and threads | Fable 5.2 at `medium` effort, with the project's main chat on Opus 5.5 | Dec 17, 2026 | Dec 23, 2026 | To use the plan's weekly Fable allowance on the work that gains most from it, and Opus 5.5 for the steady work | Andres in the project chat, Dec 17, 2026 |
| Chats and threads | Opus 5.6 at `max` effort until the plan's reset on Dec 24, then `high` | Dec 23, 2026 | now | The best model | Andres in the project chat, Dec 23, 2026 |
| Wording messages to people outside the project | Claude. For outreach, the models in the "Scheduled tasks" rows. For the rest, version not recorded 🟡 | Not recorded 🟡 | Dec 25, 2026 | This table had no row for the job, and Claude drafted the messages | The project's notes 🟡 |
| Wording messages to people outside the project | Claude, and ChatGPT revised its emails, except outreach and what scheduled tasks send. For those two, the models in the "Scheduled tasks" rows. For the rest, versions not recorded 🟡 | Dec 25, 2026 | Dec 26, 2026 | Some of Claude's emails had sounded too much like AI | Andres in the project chat, Dec 25, 2026, and commit `b60ae4c` |
| Wording messages to people outside the project | ChatGPT's 6.3 Astra at `medium` effort, or `high` when it matters more | Dec 26, 2026 | now | Andres asked for it | Andres in the project chat, Dec 26, 2026, and commit `1e2be06` |
| Field extraction | Haiku 5.5 at `low` effort, with a longer prompt | Dec 25, 2026 | now | Andres asked for an average search under 2 seconds without losing accuracy. The numbers are below, under "The quick reading" | Andres in the project chat, Dec 25, 2026 |
| Field extraction | Haiku 5.5 at `medium` effort | Oct 26, 2026 | Dec 25, 2026 | Extraction is a simple task. Sonnet 5.5 was tested twice in December, and the second time the rule was that it had to beat Haiku on two measures. It led on one and tied on the other, and so Haiku stayed. On Dec 19, 2026 Andres kept Haiku again, because most of the misses start in the search and not in the reading of the note 🟡 | Commit `8371321`, `PROGRESS.md`, Day 5, questions Q94 and Q100 in `docs/open_questions.md`, and Andres in a project thread, Dec 19, 2026 |
| Writing synthetic test notes | Sonnet 5.5 🟡 | Dec 10, 2026 | Dec 13, 2026 | A note should not be written by the model that reads it, which is Haiku | The reports of legs G1, G3 and F3. They say "sonnet", and no log confirms the version |

### The quick reading (Dec 25, 2026)

Prompt v7 of `src/datum/extract.py` asks for less thought than prompt v6 did. In exchange, the model first copies the note and then sorts its words, and the prompt holds more rules and twenty-one examples. Each note was read both ways from Andres's Mac on the same evening, and both answers went through the real results page on a copy of the register. "First" counts the notes whose right company stands first, "five" those where it is among the first five, and "wrong first" those where another company stands first.

| Set of notes | Notes | Before: first, five, wrong first, searched | Now: first, five, wrong first, searched |
|---|---|---|---|
| Hidden set 1 | 1,000 | 944, 964, 31, 991 | 956, 976, 27, 991 |
| Hidden set 2 | 1,000 | 946, 971, 31, 991 | 948, 970, 34, 992 |
| Practice notes | 1,000 | 937, 970, 41, 999 | 941, 976, 39, 994 |
| Synthetic notes, panel | 500 | 404, 436, 54, 492 | 413, 446, 52, 496 |
| Synthetic notes, half of the cases | 500 | 376, 429, 84, 488 | 384, 432, 78, 493 |
| All | 4,000 | 3,607, 3,770, 241, 3,961 | 3,642, 3,800, 230, 3,966 |

- **The gate of decision d31** passes on the two hidden sets together: 1,946 notes with the right company in the first five, from 1,935, and 61 of 1,983 searched notes with a wrong company first, from 62 of 1,982. Hidden set 2 alone does not pass, by one note in the first five and three with a wrong company first. A difference that small also appears when the same note is read twice.
- **The 14 checked cases.** None gets worse. "The pool guy off race track rd" now comes back with the street and without the name "Pool", and the page asks for more details either way.
- **A person's name (question Q40).** Sixty invented notes mention a person and their work, such as "olga vantreight, he does painting". The person's name came back as the business for none of them, the old way or the new. When the surname is one that the prompt uses for companies, such as Zentriq, it still can. A note that is nothing but a person's name is still searched, as before.
- **Time.** A note took 0.88 seconds on average, and 1.85 before. The new way was timed with prompt caching on, which the app does not use. The finished code read 36 newly typed notes without it in 0.78 seconds on average.
- **Cost.** About $0.0003 a search, and $0.0002 before, because the prompt is twice as long. At the cap of 2,000 model calls a day that is about 23 cents a day more at most.
- **What the numbers can't show.** The prompt was tuned on the practice and the synthetic notes, so only the two hidden sets are a fair test, and earlier versions of the search and of this prompt had been scored on those too.
- **What did not help.** Nearly the same prompt with `medium` effort was slower, `low` effort without the copied note scored a little below prompt v6, and prompt caching saved no time.

### A note that names two businesses (Dec 26, 2026)

A note such as "Bill to Quil Fern Company. Job site is Zentriq Plumbing, Ocala" names the business that pays and another one at the job site. Plain code finds such a note by its words, and then `src/datum/extract_two.py` reads it with a prompt of its own, in place of the ordinary one. It is still one call per note, by the same model at the same effort.

- **How well it reads.** Forty invented notes in English and Spanish, `tests/fixtures/two_businesses/notes.csv`, were read three times from Andres's Mac with `python scripts/read_two_businesses.py`. In 118 of 120 readings every field of both parts was right. Once "The" was left off a hotel's name, and once the business that pays was lost. In that last case the page says that no name was read for who pays.
- **No person's name came back.** Twelve more invented notes mostly name a person as the one who pays or at the job site, such as "bill to maria quenby". All 52 notes were read twice more the same afternoon, and 103 of 104 readings were right in every field. The twelve were right both times. The one difference was "Saint Petersburg" for a typed "St Pete", and the search takes both spellings of St as one word. Two runs don't prove that a name can never come back.
- **What it can't show.** The prompt was changed after a first run on 30 of these notes, which gave 25 right, so this is no hidden set. Real notes will be written in more ways.
- **Ordinary searches are untouched.** None of 3,800 saved notes, and none of 2.6 million company names, has the words that lead here.
- **Cost.** About $0.0003 a note, as for the ordinary reading.

### One-word brands (Dec 26, 2026)

"Target 32259" often got the answer "That describes a business but doesn't name one". The model took Target for a label and 32259 for what it labels: its own copy of the note was "32259", and the word was gone. Goal, Focus and Guess were lost the same way now and then. Since that evening code puts a note of one word, or of one word and a ZIP code after it, in quotation marks, as the notes in the prompt stand. The prompt did not change, and every other note goes to the model as before. All readings below were made from Andres's Mac.

| Notes of one word, most with a ZIP code | Readings | Right before | Right now |
|---|---|---|---|
| Brands and everyday words, read once | 206 | 199 | 205 |
| Saved test notes: right company first | 273 | 224 | 226 |
| Saved test notes: right company in the first five | 273 | 239 | 240 |

- **The finished code** read ten brands with a ZIP code, "Target 32259" among them, right in 50 of 50 readings. Everyday words that sound like a label came back right in 68 of 70: "Guess 34470" was still lost twice.
- **The saved notes.** None got worse, two got better, and the app asked about none of them. They come from sets that earlier versions of the search had been scored on. The 14 checked cases are longer notes, so nothing changes for them.
- **Still missed:** "Office", which the model now and then takes for a description, as before.
- **A trade and a ZIP code** ("bakery 32259") is still read both ways: as a description in 15 of 32 readings, and in 16 of 32 before.
- **What did not work.** Quotation marks around every note, with one more example in the prompt, read brands just as well. But of 2,514 saved notes 15 got worse and 12 better, because names that begin with a number, such as "411 zentriq", became streets. New rules in the prompt fixed Target and made other notes worse.
- **Still open.** A short brand with a city can keep the city in its name. Of 50 readings of ten such notes 38 were right, and "Hertz Ocala" was wrong all five times. This change does not touch those notes.
- **To check again:** `python scripts/read_brands.py`, about $0.08, reads the 49 notes of `tests/fixtures/one_word_brands/notes.csv` five times each.

### What the commits show

The table above says what was decided. The commits show what ran, because Claude ends a commit message with a `Co-Authored-By` line that names its model. This command counts those lines:

```
git log origin/main --format='%(trailers:key=Co-Authored-By,valueonly)' | grep Claude | sort | uniq -c
```

On Dec 23, 2026, at commit `11662cb`, it counted 756 commits by Fable 5.2, 177 by Opus 5.5, 41 by Opus 5.6, one by Opus 5, one by Sonnet 5.5 and 37 that say only "Claude".

- **Before Nov 11** no model was assigned to building. Five commits name one: Opus 5 on Sep 15, and Opus 5.5 and Sonnet 5.5 on Nov 6.
- **Chats had no assigned model before Dec 17.** Andres said that day that most of them had run on Fable 5.2 at `medium`. Their commits have `Claude` as the author. Up to that day, with merges left out, they name Fable 5.2 (36 commits), Opus 5.5 (27) or no version (11).
- **Phase A and leg C0** are among the 37 commits with no version. `PROGRESS.md` says that Fable 5.2 built Florida from Nov 11, and no commit confirms it for these two 🟡.
- **Fifteen pull requests that Claude Code built on the Mac came mostly from Opus 5.5** while this file named Fable 5.2: 11, 30 (leg D4), 31, 65, 86 to 95 (leg J1 is 87) and 108. Commits made on the Mac have Andres as their author. No record says why the model differed 🟡. Since Dec 23, 2026 `.claude/settings.json` names the model, which closes one way for this to happen in a session started in the top folder: a model that the computer had saved.

## Pace

The plan's weekly allowance resets Thursday at 9:00 PM Eastern. Allowance that is unused at the reset is gone, so the target is to use it on work that saves Andres's attention.

- Five working days in each week (Friday, Monday, Tuesday, Wednesday, Thursday): a pace of 20% a day.
- **Under pace** (used less than 20% times the working days so far): spend the room, in this order:
  1. The weekly bug hunt over code already on `main`.
  2. The next goal, overnight.
  3. More test cases for Andres to check.
- **On pace:** reviews run at the depth `REVIEW.md` sets. Nothing extra.
- **More than 15 points over pace:** the bug hunt pauses and no new goal starts. Reviews and the builder's model do not change.

Nothing reads the plan's usage automatically. Andres reads it in Claude Code with `/usage` and tells a Datum chat ("usage is 55%"); the chat updates the pace card on the Datum Roadmap dashboard.
