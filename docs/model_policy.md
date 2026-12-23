# Which model does what, and what extra work comes first (Nov 18, 2026)

## Models

| Work | Model | Why |
|---|---|---|
| Building a leg in Claude Code | Fable 5.2 | The strongest model writes the code |
| Reviewing a leg (`reviewer` subagent) | The latest Opus | A reviewer that is a different model from the author reads the change independently |
| Scheduled tasks (roadmap refresh, outreach) | The latest Opus | Judgment-heavy and unattended |
| Field extraction inside the app (`src/datum/extract.py`) | Haiku 5.5 | Paid per token through the API, not the plan. The smallest model that passes the eval |

"The latest Opus" is the newest Opus model available, which is Opus 5.6 on Dec 23, 2026. Those two rows name no version, so they do not go out of date when a new Opus comes out (changed Dec 23, 2026; until then it said Opus 5.5).

A subagent with no `model:` line in its file runs on the same model as the session that calls it.

## Extra work

Nobody tracks the plan's usage in this project (Andres's decision, Dec 23, 2026), because the Claude app shows it. No chat, agent or dashboard asks him for a percentage.

Reviews run at the depth `REVIEW.md` sets. When Andres says there is room for extra work, it is spent in this order:

1. Deep reviews of open pull requests: three reviewers and a verifier.
2. The next build phase, overnight.
3. A whole-repo bug hunt over code already on `main`.
4. More test cases and link samples for Andres to check.

Allowance is never spent just to use it up. The builder stays on Fable 5.2, and no smaller model does judgment work to save allowance.
