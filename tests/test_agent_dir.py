from pathlib import Path

from slackagent.agent_dir import load_agent, parse_frontmatter

REPO_AGENT = Path(__file__).resolve().parents[1] / "agent"


def _make_agent(tmp_path, *, prompt="Be helpful.", commands=(), skills=()):
    (tmp_path / "SYSTEM_PROMPT.md").write_text(prompt)
    cmd_dir = tmp_path / ".claude" / "commands"
    cmd_dir.mkdir(parents=True)
    for name, body in commands:
        (cmd_dir / f"{name}.md").write_text(body)
    for name, body in skills:
        d = tmp_path / ".claude" / "skills" / name
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(body)
    return tmp_path


def test_parse_frontmatter():
    assert parse_frontmatter("---\ndescription: hi there\n---\nbody") == {
        "description": "hi there"
    }
    assert parse_frontmatter("no frontmatter") == {}
    assert parse_frontmatter("---\nunclosed: yes\n") == {}
    assert parse_frontmatter('---\nname: "quoted"\n---\n') == {"name": "quoted"}


def test_load_full_agent(tmp_path):
    _make_agent(
        tmp_path,
        commands=[
            ("brief", "---\ndescription: write a brief\n---\nDo it: $ARGUMENTS"),
            ("bare", "# Bare command\nJust a body line."),
        ],
        skills=[("voice", "---\nname: brand-voice\ndescription: apply voice\n---\n# x")],
    )
    agent = load_agent(tmp_path)
    assert agent.system_prompt == "Be helpful."
    names = [c.name for c in agent.commands]
    assert names == ["bare", "brief"]  # sorted
    by_name = {c.name: c for c in agent.commands}
    assert by_name["brief"].description == "write a brief"
    # no frontmatter → first content line as description
    assert by_name["bare"].description == "Bare command"
    assert agent.skills[0].name == "brand-voice"
    assert agent.skills[0].description == "apply voice"


def test_missing_everything(tmp_path):
    agent = load_agent(tmp_path)
    assert agent.system_prompt is None
    assert agent.commands == ()
    assert agent.skills == ()


def test_empty_system_prompt_is_none(tmp_path):
    (tmp_path / "SYSTEM_PROMPT.md").write_text("   \n  ")
    agent = load_agent(tmp_path)
    assert agent.system_prompt is None


def test_shipped_example_agent_loads():
    """The marketing agent in this repo must always parse cleanly."""
    agent = load_agent(REPO_AGENT)
    assert agent.system_prompt and "marketing" in agent.system_prompt.lower()
    assert {c.name for c in agent.commands} == {
        "brief", "post", "plan", "remember", "forget", "memories", "memory-gc",
    }
    assert all(c.description for c in agent.commands)
    assert {s.name for s in agent.skills} == {
        "brand-voice", "competitor-analysis", "memory",
    }
    assert all(s.description for s in agent.skills)


def test_shipped_memory_wiring():
    """CLAUDE.md must import the index and the seed index must exist."""
    claude_md = (REPO_AGENT / "CLAUDE.md").read_text()
    assert "@memory/MEMORY.md" in claude_md
    assert (REPO_AGENT / "memory" / "MEMORY.md").is_file()
