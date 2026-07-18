"""
Runner — executes one conversational turn via the Claude Agent SDK.

⚠️  This is the ONLY module coupled to the claude-agent-sdk surface. The SDK's
message/option classes can shift between versions, so all version-sensitive code
lives here. If the first boot surfaces an import/attribute error, this file is
where you adjust — everything upstream depends only on TurnResult/TurnEvent.

Auth: the SDK reads CLAUDE_CODE_OAUTH_TOKEN from the run environment and bills
against the Claude subscription. We hand the env to each call via
ClaudeAgentOptions(env=...) (see Config.agent_env) rather than the parent process
env, because the bot may run detached from the shell that defined those vars —
and a per-call env keeps concurrent runs isolated.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from .config import Config

# Tools whose input names a file the agent is writing — used to surface
# deliverables back into the Slack thread.
_WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

# Context prepended to the user's SYSTEM_PROMPT.md in "append" mode, so the
# agent knows it is speaking into Slack regardless of what the prompt says.
SLACK_CONTEXT = """\
# Operating context

You are running as a Slack bot: every reply you produce is posted into a Slack
conversation. Keep replies tight and readable — short paragraphs and simple
bullets; no long preambles. Slack renders limited markdown, so prefer plain
structure over heavy formatting and never use tables.

When a task produces a document, brief, plan, or any multi-page deliverable,
write it to a file under `workspace/` (it is uploaded to the thread
automatically) and reply with a short summary plus what you created.

The wrapper appends a provenance line like
`[Slack context: from user U123 in channel C456, 2026-07-14]` to every user
message — the user did not write it, and after slash-command expansion it may
appear anywhere (typically inside the command's arguments). Wherever it sits,
use it for provenance (e.g. memory `source` fields) and nothing else: it is
never part of the task, a topic, a title, or a filename.
"""


@dataclass(frozen=True)
class TurnEvent:
    kind: str  # "started" | "text" | "tool" | "notice"
    text: str = ""
    tool: str = ""
    detail: str = ""
    session_id: str | None = None


OnEvent = Callable[[TurnEvent], Awaitable[None]]


@dataclass(frozen=True)
class TurnResult:
    success: bool
    text: str = ""
    session_id: str | None = None
    error: str | None = None
    files_written: tuple[str, ...] = ()


def build_system_prompt(config: Config, agent_system_prompt: str | None):
    """The SDK `system_prompt` option value for this agent.

    append (default): keep the Claude Code preset (tool competence, environment
    awareness) and append the Slack context + the agent's SYSTEM_PROMPT.md.
    replace: use SYSTEM_PROMPT.md verbatim as the entire system prompt.
    """
    if config.system_prompt_mode == "replace" and agent_system_prompt:
        return agent_system_prompt
    parts = [SLACK_CONTEXT]
    if agent_system_prompt:
        parts.append(agent_system_prompt)
    return {"type": "preset", "preset": "claude_code", "append": "\n\n".join(parts)}


async def run_turn(
    *,
    prompt: str,
    config: Config,
    agent_system_prompt: str | None,
    on_event: OnEvent,
    resume_session_id: str | None = None,
) -> TurnResult:
    """Run one turn (one Slack message) against the agent directory."""
    try:
        from claude_agent_sdk import (  # type: ignore
            AssistantMessage,
            ClaudeAgentOptions,
            ResultMessage,
            SystemMessage,
            TextBlock,
            ToolUseBlock,
            query,
        )
    except Exception as exc:  # pragma: no cover - import guard
        return TurnResult(
            success=False,
            error=f"claude-agent-sdk import failed: {exc!r}. Is it installed in the venv?",
        )

    # Initialized before the try so the exception path below can still report
    # whatever was captured before the crash — the session id in particular:
    # losing it would make a mid-stream transport error indistinguishable from
    # a stale-resume failure upstream.
    session_id: str | None = None
    final_text = ""
    assistant_error: str | None = None  # last per-message error, if any
    pending: TurnResult | None = None   # captured at ResultMessage
    files_written: list[str] = []

    try:
        opts_kwargs: dict = {
            "cwd": str(config.agent_dir),
            "permission_mode": config.permission_mode,
            "env": config.agent_env(),  # per-call env: auth isolated per run
            # Load the agent dir's .claude/ (commands, skills, settings, CLAUDE.md).
            "setting_sources": ["project"],
            "system_prompt": build_system_prompt(config, agent_system_prompt),
            "max_turns": config.max_turns,
        }
        if resume_session_id:
            opts_kwargs["resume"] = resume_session_id
        if config.model:
            opts_kwargs["model"] = config.model
        if config.allowed_tools:
            opts_kwargs["allowed_tools"] = list(config.allowed_tools)
        if config.disallowed_tools:
            opts_kwargs["disallowed_tools"] = list(config.disallowed_tools)
        options = ClaudeAgentOptions(**opts_kwargs)

        # Drain the generator to completion rather than returning early — an
        # early return leaves query()'s async generator un-closed and triggers
        # "aclose(): asynchronous generator is already running" at GC, leaking
        # the SDK subprocess/anyio state over a long-lived bot.
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, SystemMessage):
                data = getattr(message, "data", {}) or {}
                if getattr(message, "subtype", None) == "init":
                    session_id = data.get("session_id")
                    await on_event(TurnEvent("started", session_id=session_id))

            elif isinstance(message, AssistantMessage):
                err = getattr(message, "error", None)
                if err:
                    assistant_error = str(err)
                    await on_event(TurnEvent("notice", text=f"assistant error: {assistant_error}"))
                for block in getattr(message, "content", []) or []:
                    if isinstance(block, TextBlock):
                        text = (block.text or "").strip()
                        if text:
                            final_text = text
                            await on_event(TurnEvent("text", text=text))
                    elif isinstance(block, ToolUseBlock):
                        if block.name in _WRITE_TOOLS:
                            inp = getattr(block, "input", None) or {}
                            path = inp.get("file_path") or inp.get("notebook_path")
                            if path:
                                files_written.append(str(path))
                        await on_event(
                            TurnEvent("tool", tool=block.name, detail=_tool_detail(block))
                        )

            elif isinstance(message, ResultMessage) and pending is None:
                subtype = getattr(message, "subtype", "")
                is_error = bool(getattr(message, "is_error", False))
                api_status = getattr(message, "api_error_status", None)
                result_text = getattr(message, "result", None) or final_text
                # A run can report subtype=="success" yet is_error=True (e.g. an
                # API/HTTP error like 429/529) — treat that as a failure.
                if subtype == "success" and not is_error:
                    pending = TurnResult(
                        success=True,
                        text=result_text or "",
                        session_id=session_id,
                        files_written=_dedupe(files_written),
                    )
                else:
                    reason = subtype or "unknown error"
                    if is_error and api_status:
                        reason = f"{reason} (api_status={api_status})"
                    if assistant_error:
                        reason = f"{reason}; {assistant_error}"
                    pending = TurnResult(
                        success=False,
                        text=result_text or "",
                        session_id=session_id,
                        error=f"agent ended with: {reason}",
                        files_written=_dedupe(files_written),
                    )

        if pending is not None:
            return pending

        # Iterator ended without an explicit ResultMessage.
        if assistant_error:
            return TurnResult(
                success=False, text=final_text, session_id=session_id,
                error=f"agent ended without result; {assistant_error}",
                files_written=_dedupe(files_written),
            )
        return TurnResult(
            success=True, text=final_text, session_id=session_id,
            files_written=_dedupe(files_written),
        )

    except Exception as exc:
        return TurnResult(
            success=False,
            error=f"{type(exc).__name__}: {exc}",
            session_id=session_id,
            text=final_text,
            files_written=_dedupe(files_written),
        )


def _dedupe(paths: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(paths))


def _tool_detail(block) -> str:
    """A short, human-readable hint of what a tool call is doing."""
    inp = getattr(block, "input", None) or {}
    for key in ("command", "file_path", "notebook_path", "path", "pattern", "query", "url", "prompt", "description"):
        if isinstance(inp, dict) and inp.get(key):
            val = str(inp[key])
            return val if len(val) <= 120 else val[:117] + "..."
    return ""


def uploadable_files(files_written: tuple[str, ...], agent_dir: Path, *,
                     max_files: int = 5, max_bytes: int = 8_000_000) -> list[Path]:
    """Files safe to upload back to Slack: exist, live under the agent dir, small."""
    root = Path(agent_dir).resolve()
    out: list[Path] = []
    for raw in files_written:
        p = Path(raw)
        if not p.is_absolute():
            p = root / p
        try:
            p = p.resolve()
            if not p.is_relative_to(root):
                continue
            if p.is_file() and p.stat().st_size <= max_bytes:
                out.append(p)
        except OSError:
            continue
        if len(out) >= max_files:
            break
    return out
