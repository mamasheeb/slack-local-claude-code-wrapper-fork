"""Markdown → Slack mrkdwn conversion + message chunking. Pure functions, no I/O.

Claude writes GitHub-flavored markdown; Slack renders its own "mrkdwn" dialect
(*bold* not **bold**, <url|text> links, no headings). We convert conservatively:
anything ambiguous passes through untouched, and fenced code blocks are never
modified.
"""

from __future__ import annotations

import re

SLACK_MSG_LIMIT = 3800  # chat.postMessage truncates ~4000; leave headroom

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_BOLD_U = re.compile(r"__(.+?)__", re.DOTALL)
_STRIKE = re.compile(r"~~(.+?)~~", re.DOTALL)
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^(\s*)[-*]\s+(.*)$")


def _convert_block(text: str) -> str:
    text = _BOLD.sub(r"*\1*", text)
    text = _BOLD_U.sub(r"*\1*", text)
    text = _STRIKE.sub(r"~\1~", text)
    text = _LINK.sub(r"<\2|\1>", text)

    lines = []
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            title = m.group(2).strip()
            # strip any bold we just added so we don't emit **…** again
            title = title.strip("*").strip()
            lines.append(f"*{title}*" if title else "")
            continue
        m = _BULLET.match(line)
        if m:
            lines.append(f"{m.group(1)}• {m.group(2)}")
            continue
        lines.append(line)
    # splitlines drops trailing newlines; restore them or text preceding a
    # ```fence``` part would merge onto the fence line when parts are rejoined.
    trailing = len(text) - len(text.rstrip("\n"))
    return "\n".join(lines) + "\n" * trailing


def md_to_mrkdwn(text: str) -> str:
    """Convert GitHub-ish markdown to Slack mrkdwn, leaving code fences intact."""
    parts = re.split(r"(```.*?```)", text, flags=re.DOTALL)
    return "".join(p if p.startswith("```") else _convert_block(p) for p in parts)


def chunk_message(text: str, limit: int = SLACK_MSG_LIMIT) -> list[str]:
    """Split long text into Slack-sized chunks, preferring paragraph breaks.

    Never splits inside a fenced code block: fences are closed at the cut and
    reopened in the next chunk.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        window = remaining[:limit]
        cut = window.rfind("\n\n")
        if cut < limit // 2:
            cut = window.rfind("\n")
        if cut < limit // 2:
            cut = limit
        head, remaining = remaining[:cut].rstrip(), remaining[cut:].lstrip("\n")

        # If we cut inside a code fence, close it and reopen in the next chunk.
        if head.count("```") % 2 == 1:
            head += "\n```"
            remaining = "```\n" + remaining
        chunks.append(head)
    if remaining.strip():
        chunks.append(remaining.strip())
    return chunks
