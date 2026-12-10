"""Shared paging for MCP read tools.

Paging uses offset (no cursors). ``limit`` is clamped to 1..MAX_LIMIT and a
negative offset becomes 0; a non-integer offset is refused with a clear
message. Callers pass a queryset that is already ordered with the id as the
last sort key, so the page order is stable and no row appears on two pages.
"""

from mcp.server.mcpserver.exceptions import ToolError

from agent_access.mcp.limits import MAX_LIMIT


def clamp_page(limit, offset):
    """Return ``(limit, offset)`` clamped to the paging contract.

    ``limit`` is clamped to 1..MAX_LIMIT (current behaviour). A negative
    offset becomes 0. A non-integer offset raises :class:`ToolError`.
    """
    if isinstance(offset, bool) or not isinstance(offset, int):
        raise ToolError("offset must be an integer (0 or more).")
    if offset < 0:
        offset = 0
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        raise ToolError("limit must be an integer (1 to 100).") from None
    limit = max(1, min(limit, MAX_LIMIT))
    return limit, offset


def paginate(qs, limit, offset):
    """Page a queryset and return ``(rows, meta)``.

    ``qs`` must already be ordered with the id as the last sort key.
    ``meta`` holds ``total`` (all matching rows), ``has_more``, ``offset``
    and ``limit`` (the values used).
    """
    limit, offset = clamp_page(limit, offset)
    total = qs.count()
    rows = list(qs[offset : offset + limit])
    meta = {
        "total": total,
        "has_more": offset + len(rows) < total,
        "offset": offset,
        "limit": limit,
    }
    return rows, meta


def paginate_list(seq, limit, offset):
    """Page a Python list like :func:`paginate` pages a queryset."""
    limit, offset = clamp_page(limit, offset)
    total = len(seq)
    rows = seq[offset : offset + limit]
    meta = {
        "total": total,
        "has_more": offset + len(rows) < total,
        "offset": offset,
        "limit": limit,
    }
    return rows, meta
