"""
Load the agent definition from the agent directory.

The agent directory is the whole personality of your bot:

    agent/
      SYSTEM_PROMPT.md            the agent's job, vibe, and rules
      .claude/commands/*.md       slash commands (invoked from Slack as !name)
      .claude/skills/*/SKILL.md   skills Claude auto-applies when relevant
      workspace/                  where the agent writes deliverables

The wrapper only *reads* this directory for the system prompt and for building
the !help listing — commands and skills are executed by Claude Code itself
(the SDK loads them because runs use cwd=agent_dir + setting_sources=["project"]).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

SYSTEM_PROMPT_FILE = "SYSTEM_PROMPT.md"


@dataclass(frozen=True)
class CommandInfo:
    name: str  # invoked as /name (Claude Code) or !name (Slack)
    description: str = ""


@dataclass(frozen=True)
class SkillInfo:
    name: str
    description: str = ""


@dataclass(frozen=True)
class AgentDefinition:
    system_prompt: str | None
    commands: tuple[CommandInfo, ...] = ()
    skills: tuple[SkillInfo, ...] = ()


def parse_frontmatter(text: str) -> dict[str, str]:
    """Minimal YAML-frontmatter reader: top-level `key: value` string pairs only."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        if ":" in line and not line.startswith((" ", "\t")):
            key, _, val = line.partition(":")
            out[key.strip()] = val.strip().strip("'\"")
    return {}  # no closing fence ⇒ not frontmatter


def _strip_frontmatter(text: str) -> str:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return text
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "\n".join(lines[i + 1:])
    return text


def _first_sentence(text: str, limit: int = 140) -> str:
    for line in _strip_frontmatter(text).splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line if len(line) <= limit else line[: limit - 1] + "…"
    return ""


def load_agent(agent_dir: Path) -> AgentDefinition:
    agent_dir = Path(agent_dir)

    system_prompt: str | None = None
    prompt_path = agent_dir / SYSTEM_PROMPT_FILE
    if prompt_path.is_file():
        content = prompt_path.read_text().strip()
        system_prompt = content or None

    commands: list[CommandInfo] = []
    commands_dir = agent_dir / ".claude" / "commands"
    if commands_dir.is_dir():
        for path in sorted(commands_dir.glob("*.md")):
            text = path.read_text()
            meta = parse_frontmatter(text)
            commands.append(
                CommandInfo(
                    name=path.stem,
                    description=meta.get("description") or _first_sentence(text),
                )
            )

    skills: list[SkillInfo] = []
    skills_dir = agent_dir / ".claude" / "skills"
    if skills_dir.is_dir():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            meta = parse_frontmatter(skill_md.read_text())
            skills.append(
                SkillInfo(
                    name=meta.get("name") or skill_md.parent.name,
                    description=meta.get("description", ""),
                )
            )

    return AgentDefinition(
        system_prompt=system_prompt,
        commands=tuple(commands),
        skills=tuple(skills),
    )
