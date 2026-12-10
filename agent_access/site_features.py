"""Read-only search over the site's own features: shipped stories and MCP tools.

Used by ``search_site_features`` so an agent can check whether a feature it
wants already exists before asking for it.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from agent_access.mcp.limits import DEFAULT_LIST_LIMIT, MAX_LIMIT, MAX_TEXT

_STORY_LINE = re.compile(r"\*\*([A-Z]\d+) (.+?)\.\*\* (.*)")
_REPO_ROOT = Path(__file__).resolve().parent.parent
_STORIES_PATH = _REPO_ROOT / "docs" / "USER_STORIES.md"


def _cap(text: str) -> str:
    """Return `text` capped at MAX_TEXT characters."""
    if len(text) > MAX_TEXT:
        return text[:MAX_TEXT]
    return text


@functools.cache
def _load_stories() -> list[dict]:
    """Load shipped user stories from docs/USER_STORIES.md, once per process.

    Each story keeps its id, title and text (the story sentence plus the
    bullets that follow). A missing file yields an empty list, never an error.
    """
    try:
        raw = _STORIES_PATH.read_text(encoding="utf-8")
    except OSError:
        return []

    stories: list[dict] = []
    buffer = ""
    for line in raw.splitlines():
        match = _STORY_LINE.match(line)
        if match:
            if buffer:
                stories[-1]["text"] = _cap(buffer)
                buffer = ""
            story_id, title, sentence = match.groups()
            stories.append({"id": story_id, "title": title, "text": sentence.strip() + " "})
        elif line.startswith("- ") and stories:
            buffer += line[2:].strip() + " "
    if buffer:
        stories[-1]["text"] = _cap(buffer)
    return stories


@functools.cache
def _load_tools() -> list[dict]:
    """List registered MCP tools (name + docstring), once per process.

    `server` is imported lazily to avoid an import cycle: server.py imports
    the MCP tool modules at the bottom.
    """
    from agent_access.mcp.server import server

    tools = []
    for tool in server._tool_manager.list_tools():
        tools.append({"name": tool.name, "title": tool.name, "text": tool.description or ""})
    return tools


def search_all(query: str = "", kind: str = "") -> list[dict]:
    """Return every matching story/tool, with no limit.

    Every word of `query` must appear in a row's title or text (case-insensitive
    AND). Title hits rank first. An empty query lists everything. The order is
    stable: title matches first, then catalogue order.
    """
    if kind and kind not in {"story", "tool"}:
        raise ValueError('kind must be "story" or "tool".')
    words = [word for word in query.lower().split() if word]

    def matches(row: dict) -> bool:
        if not words:
            return True
        blob = (row["title"] + " " + row["text"]).lower()
        return all(word in blob for word in words)

    rows: list[dict] = []
    for story in _load_stories():
        if kind and kind != "story":
            continue
        if matches(story):
            rows.append(
                {
                    "kind": "story",
                    "id": story["id"],
                    "title": story["title"],
                    "text": story["text"],
                }
            )
    for tool in _load_tools():
        if kind and kind != "tool":
            continue
        if matches(tool):
            rows.append(
                {
                    "kind": "tool",
                    "id": tool["name"],
                    "title": tool["name"],
                    "text": tool["text"],
                }
            )

    rows.sort(key=lambda row: not any(word in row["title"].lower() for word in words))
    return rows


def search(query: str = "", kind: str = "", limit: int = DEFAULT_LIST_LIMIT) -> list[dict]:
    """Search stories and tools, capped at ``limit``.

    Every word of `query` must appear in a row's title or text (case-insensitive
    AND). Title hits rank first. An empty query lists everything. `limit` is
    clamped to 1..MAX_LIMIT.
    """
    limit = max(1, min(int(limit), MAX_LIMIT))
    return search_all(query, kind=kind)[:limit]
