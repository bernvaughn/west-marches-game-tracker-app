"""Agent tool: read the app changelog. Read only. Returns no club data."""

import logging
from typing import Any

from django.conf import settings

from core.changelog import ChangelogError, load_changelog, releases_since

from .limits import DEFAULT_LIST_LIMIT
from .paging import paginate_list
from .server import ToolError, agent_tool

logger = logging.getLogger(__name__)


@agent_tool(read_only=True)
def list_changelog(
    ctx,
    since: str = "",
    limit: int = DEFAULT_LIST_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """List what is new in the app: one flat list of changelog entries, newest first.

    Read only. Needs no club data and no feature.
    Each entry has `version` and `date` (both null for a change not yet released),
    `summary`, `audience` (everyone, gm or admin), `stories`, `agent_tools` and
    `agent_fields`. The last two name the MCP tools and "tool.field" values an
    agent can now use differently.

    `since`: a version like "v1.7.0". Keeps only entries newer than that version,
    plus entries not yet released. Empty returns every entry.
    `limit`: maximum rows returned, clamped to 1..100 (default: 25).
    `offset` defaults to 0; a negative offset is treated as 0. Repeat with
    `offset += limit` until `has_more` is false to page to the end. The result
    includes `app_version`, `entries`, `total`, `has_more`, `offset` and `limit`.
    """
    since = (since or "").strip()
    try:
        releases = load_changelog()
    except ChangelogError:
        logger.warning("changelog cannot be read", exc_info=True)
        raise ToolError("The changelog cannot be read right now.") from None
    try:
        releases = releases_since(releases, since)
    except ChangelogError:
        raise ToolError(
            f"since must be a version like v1.7.0 (got {since!r}). Leave it empty for every entry."
        ) from None
    flat = [
        {
            "version": release.version,
            "date": release.date.isoformat() if release.date else None,
            "summary": entry.summary,
            "audience": entry.audience,
            "stories": list(entry.stories),
            "agent_tools": list(entry.agent_tools),
            "agent_fields": list(entry.agent_fields),
        }
        for release in releases
        for entry in release.entries
    ]
    rows, meta = paginate_list(flat, limit, offset)
    return {
        "app_version": settings.APP_VERSION or None,
        "since": since or None,
        "entries": rows,
        **meta,
    }
