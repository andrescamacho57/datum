"""Offline tests for scripts/owner_check.py, its workflow, and the pull request template it reads."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:   # scripts/ is not a package, so its folder goes on the import path
    sys.path.insert(0, str(ROOT / "scripts"))

import owner_check                          # noqa: E402

NEW = owner_check.LAST_BEFORE_THE_RULE + 1
LINK = "Andres's answer: https://claude.ai/artifact/abc"


@pytest.mark.parametrize("name", ["REVIEW.md", "CLAUDE.md", ".github/workflows/ci.yml", ".claude/settings.json", ".claude/hooks/block-secrets.sh", "scripts/owner_check.py"])
def test_a_change_to_the_rules_needs_the_link(name):
    assert name in owner_check.problem(NEW, ["src/datum/search.py", name], "## Problem")
    assert owner_check.problem(NEW, [name], f"On the owner's list.\n{LINK}\n\n## Problem") == ""


@pytest.mark.parametrize("name", ["src/datum/search.py", "docs/REVIEW.md", "README.md", ".claude/skills/verify/SKILL.md"])
def test_other_files_need_nothing(name):
    assert owner_check.problem(NEW, [name], "") == ""


@pytest.mark.parametrize("body", ["Andres's answer: yes", "Andres's answer:\n", "Andres's answer: https://...", f"<!-- {LINK} -->", f"I wait for {LINK}"])
def test_words_without_a_real_link_are_not_an_answer(body):
    assert owner_check.problem(NEW, ["REVIEW.md"], body) != ""


@pytest.mark.parametrize("body", [f"**{LINK}**", LINK.replace("'", "\u2019"), f"Careful.\r\n{LINK}\r\n"])
def test_a_link_counts_however_it_is_typed(body):
    assert owner_check.problem(NEW, ["REVIEW.md"], body) == ""


def test_the_template_as_it_stands_is_not_an_answer():
    assert owner_check.problem(NEW, ["REVIEW.md"], (ROOT / ".github" / "pull_request_template.md").read_text()) != ""


def test_older_pull_requests_are_left_alone_and_an_empty_list_is_an_error():
    assert owner_check.problem(NEW - 1, ["REVIEW.md"], "") == ""
    assert owner_check.problem(NEW, [], LINK) != ""


@pytest.mark.parametrize("body, status", [("", 1), (LINK, 0)])
def test_the_script_ends_with_the_right_status(body, status):
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "owner_check.py")], input="src/a.py\nREVIEW.md\n", text=True, capture_output=True,
                          env={"NUMBER": str(NEW), "BODY": body})
    assert done.returncode == status and done.stderr == ""


def test_every_rule_it_guards_exists():
    assert [rule for rule in owner_check.RULES if not (ROOT / rule).exists()] == []


def test_the_workflow_runs_the_script_and_cannot_hide_a_failure():
    # Whole lines from the first key to the last, for the reason given in tests/test_ci_workflow.py.
    lines = (ROOT / ".github" / "workflows" / "owner-check.yml").read_text().splitlines()
    assert "\n".join(line.split("  #")[0].rstrip() for line in lines if not line.strip().startswith("#")) == """name: owner's list

on:
  pull_request:
    types: [opened, reopened, synchronize, edited]

permissions:
  contents: read
  pull-requests: read

jobs:
  owner-check:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - name: A change to the rules links to Andres's answer
        shell: bash
        env:
          GH_TOKEN: ${{ github.token }}
          NUMBER: ${{ github.event.pull_request.number }}
          BODY: ${{ github.event.pull_request.body }}
        run: |
          gh api --paginate "repos/$GITHUB_REPOSITORY/pulls/$NUMBER/files" --jq '.[] | .filename, (.previous_filename // empty)' | python3 scripts/owner_check.py"""
