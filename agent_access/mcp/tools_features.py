"""Agent tools: search site features and propose feature requests.

Searching is read only and needs no club data. A feature request is a normal
proposed change: nothing on the site changes until a club admin marks it
handled or closed in the review queue.

Routing rule (shared with all tools):
Needs the app's code to change (a bug, a new field, a new option, a change to
a screen or an MCP tool) -> report_to_site_admins.
propose_feature_request is only for what this club's admins can decide or do
with the app as it is (loot, rulings, content).
Example report_to_site_admins:
"Add a per-option hidden flag to container slots."
Example propose_feature_request:
"Ask the club admins to add a Cloak of Elvenkind to the loot table."
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp.limits import (
    DEFAULT_LIST_LIMIT,
    MAX_IDEMPOTENCY_KEY,
    MAX_NOTE,
    MAX_TEXT,
)
from agent_access.models import TokenAuditLog
from agent_access.services.audit import write_audit
from agent_access.site_features import search_all as search_site_features_impl

from ._common import (
    serialize_change,
    submit_proposal,
)
from .paging import paginate_list
from .server import ToolError, agent_tool

# Shared routing rule text used in docstrings and search_site_features result
ROUTING_RULE = (
    "Needs the app's code to change (a bug, a new field, a new option, a change to "
    "a screen or an MCP tool) -> report_to_site_admins. "
    "propose_feature_request is only for what this club's admins can decide or do "
    "with the app as it is (loot, rulings, content)."
)

# Serializer: note_created + before_applied for note, created, before, applied
_serialize_change = partial(serialize_change, note_created=True, before_applied=True)


@agent_tool(read_only=True)
def search_site_features(
    ctx,
    query: str = "",
    kind: str = "",
    limit: int = DEFAULT_LIST_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """Search the site's own features: shipped stories and registered MCP tools.

    Read only. Needs no club data.
    Anything that needs the app's code to change (a bug, a new field, a new
    option, a change to a screen or an MCP tool) goes to report_to_site_admins.
    propose_feature_request is only for what this club's admins can decide or
    do with the app as it is (loot, rulings, content).
    Example: "Ask the club admins to add a Cloak of Elvenkind to the loot table."

    `query`: space-separated words; every word must appear in a story or tool's
    title or text (case-insensitive AND). Empty query lists everything.
    `kind`: optional filter — "story" or "tool".
    `limit`: maximum rows returned, clamped to 1..100 (default: 25).
    `offset` defaults to 0; a negative offset is treated as 0. Results are in
    catalogue order, so paging is stable: repeat with `offset += limit` until
    `has_more` is false to page to the end. The result includes `results`,
    `total` (all rows matching the filters), `has_more`, `offset` and `limit`.
    """
    if kind and kind not in {"story", "tool"}:
        raise ToolError('kind must be "story" or "tool".')
    rows = search_site_features_impl(query, kind=kind)
    rows, meta = paginate_list(rows, limit, offset)
    routing = (
        f"{ROUTING_RULE} "
        "Example report_to_site_admins: "
        '"Add a per-option hidden flag to container slots." '
        "Example propose_feature_request: "
        '"Ask the club admins to add a Cloak of Elvenkind to the loot table."'
    )
    return {
        "query": query,
        "kind": kind or None,
        "limit": meta["limit"],
        "offset": meta["offset"],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "results": rows,
        "routing": routing,
    }


@agent_tool
def propose_feature_request(
    ctx,
    mcp_ctx: Context,
    text: str = "",
    related_change_id: int | None = None,
    related_tool: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a feature request for this club's admins.

    Read-only request: nothing on the site changes. A club admin marks it
    handled or closed in the review queue.
    Anything that needs the app's code to change (a bug, a new field, a new
    option, a change to a screen or an MCP tool) goes to report_to_site_admins.
    propose_feature_request is only for what this club's admins can decide or
    do with the app as it is (loot, rulings, content).
    Example: "Ask the club admins to add a Cloak of Elvenkind to the loot table."

    `text`: the request (required, max 5000 characters).
    `related_change_id`: optional id of a proposal in this club it relates to.
    `related_tool`: optional free-text name of an MCP tool it relates to.
    `note`: optional note (max 2000 characters).
    `idempotency_key`: optional key; repeating it returns the same request.

    Limits: text 5000 chars, note 2000 chars, idempotency key 200 chars,
    related_tool 100 chars. At most 20 pending feature requests per connection.
    Repeating the same pending text from this connection returns the existing
    request with created: false.
    """
    text = (text or "").strip()
    if not text:
        raise ToolError("text is required.")
    if len(text) > MAX_TEXT:
        raise ToolError(f"text must be at most {MAX_TEXT} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    related_tool = (related_tool or "").strip()
    if len(related_tool) > 100:
        raise ToolError("related_tool must be at most 100 characters.")

    raw = {"text": text, "related_tool": related_tool}
    if related_change_id is not None:
        raw["related_change_id"] = related_change_id

    def _on_created(change):

        write_audit(
            change,
            ctx.connection.user,
            TokenAuditLog.Action.FEATURE_REQUEST,
            extra={
                "related_change_id": change.payload.get("related_change_id"),
                "related_tool": change.payload.get("related_tool"),
            },
        )

    return submit_proposal(
        ctx,
        mcp_ctx,
        "feature_request",
        "feature request",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("text", text),
        on_created=_on_created,
    )
