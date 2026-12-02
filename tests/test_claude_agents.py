"""test_claude_agents.py: the blind reviewer's definition still lists no tools.

.claude/agents/blind-reviewer.md defines the subagent that answers a High-tier pull request's five
questions from the Human review section alone (docs/prompts/florida_master.md, "Human review section",
step 1). The answers are in the repo, in the pull request's answer key and in section 6 of the leg
report, and so a blind reviewer that can open a file proves nothing. The definition keeps it blind with
one line of its header, `tools: []`.

That line fails without any error. Claude Code gives a subagent every tool when its definition has no
`tools` line ("If omitted, inherits every tool available to subagents",
https://code.claude.com/docs/en/agent-sdk/subagents), and so deleting the line, or naming one tool on
it, would hand the reviewer the files again while every review still ran and still reported letters.
This test reads the header and fails on either change.

It checks the definition as written. It cannot prove how Claude Code applies it. That was observed and
not just read: on Dec 2, 2026, on this Mac, with Claude Code 2.1.319, a subagent started from this
definition reported that it had no tools, and the harness counted 0 tool calls. The pages above do not
say what an empty list means, which is why each review still reads that count.

Run from the repo root:  pytest tests/test_claude_agents.py
"""

from pathlib import Path                    # file paths

REPO_ROOT = Path(__file__).parent.parent                                    # tests/ -> repo root
BLIND_REVIEWER = REPO_ROOT / ".claude" / "agents" / "blind-reviewer.md"     # the definition under test
# Header keys that give a subagent tools by another road than `tools`: servers that bring their own
# tools, and skills, which can carry instructions to read files.
OTHER_WAYS_TO_GET_TOOLS = ("mcpServers", "skills")


def header_of(path: Path) -> dict[str, str]:
    """The definition's header, the lines between the first two `---` lines, as key -> value."""
    lines = path.read_text().splitlines()
    assert lines[0] == "---", f"{path} does not start with a header"
    end = lines.index("---", 1)                                             # the line that closes the header
    header = {}
    for line in lines[1:end]:
        key, _, value = line.partition(":")                                 # split at the first colon only: a description may hold more
        header[key.strip()] = value.strip()
    return header


def test_the_blind_reviewer_lists_no_tools():
    header = header_of(BLIND_REVIEWER)
    # A missing line would mean "every tool", so the key has to be there and its value has to be the empty list.
    assert "tools" in header, "with no `tools` line a subagent inherits every tool"
    assert header["tools"] == "[]", f"the blind reviewer must list no tools, and it lists: {header['tools']}"


def test_the_blind_reviewer_gets_tools_by_no_other_road():
    header = header_of(BLIND_REVIEWER)
    for key in OTHER_WAYS_TO_GET_TOOLS:
        assert key not in header, f"`{key}` would give the blind reviewer a way to reach beyond its prompt"


def test_the_blind_reviewer_is_named_as_the_brief_names_it_and_runs_on_opus():
    header = header_of(BLIND_REVIEWER)
    assert header["name"] == "blind-reviewer"                               # the brief starts it by this name
    assert header["model"] == "opus"                                        # a different model from the author (docs/model_policy.md)
    brief = (REPO_ROOT / "docs" / "prompts" / "florida_master.md").read_text()
    assert "`blind-reviewer` subagent" in brief, "the brief no longer names the definition this test guards"
