"""owner_check.py: a pull request that changes the rules must link to Andres's answer.

    gh pr diff 170 --name-only | NUMBER=170 BODY="$(gh pr view 170 --json body --jq .body)" python scripts/owner_check.py

GitHub runs it on every pull request (.github/workflows/owner-check.yml). It covers item 6 of the
owner's list in REVIEW.md, the rules themselves, because that is the one item a file's path can show.
Whether a change brings a new matching rule or touches a person's data is for the reviewer to see.
It guards against forgetting to ask, and not against somebody who hides things on purpose.

Exit status: 0 when the pull request may go on, 1 when the line is missing or no file was given.
"""

import os
import re
import sys

RULES = ("REVIEW.md", "CLAUDE.md", "AGENTS.md", "docs/review_process.md", "docs/project_instructions.md", "scripts/owner_check.py",
         ".github/", ".claude/settings.json", ".claude/hooks/", ".claude/agents/")      # a path that ends in "/" covers its folder
LAST_BEFORE_THE_RULE = 162                  # pull requests up to this number were opened under the older rules
ANSWER = re.compile(r"^\W*Andres's answer:\W*https://[^\s/]+/\S+", re.MULTILINE)
HIDDEN = re.compile(r"<!--.*?-->", re.DOTALL)              # the template's own comment holds an example of the line


def rule_files(files: list[str]) -> list[str]:
    return [name for name in files if any(name == rule or (rule.endswith("/") and name.startswith(rule)) for rule in RULES)]


def problem(number: int, files: list[str], body: str) -> str:
    """What is missing, in one sentence, or an empty text."""
    if not files:
        return "No changed file was given, so nothing could be checked."
    touched = rule_files(files)
    if number <= LAST_BEFORE_THE_RULE or not touched or ANSWER.search(HIDDEN.sub("", body.replace("\u2019", "'"))):
        return ""
    return f"This changes the rules ({', '.join(touched)}), so its description needs a line \"Andres's answer: https://...\" with a link to their yes (REVIEW.md, the owner's list)."


if __name__ == "__main__":
    missing = problem(int(os.environ["NUMBER"]), sys.stdin.read().split("\n")[:-1], os.environ["BODY"])
    print(missing or "Nothing is missing.")
    sys.exit(1 if missing else 0)
