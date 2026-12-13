"""Agent tool: update a pending proposed change.

Only the owning connection can change its own pending proposal.
"""

from typing import Any

from django.db import transaction
from mcp.server.mcpserver import Context

from agent_access.mcp.limits import MAX_NOTE
from agent_access.services.pending_update import PendingUpdateError, update_pending

from .server import ToolError, agent_tool
from .tools_changes import _serialize_change


@agent_tool
def update_pending_proposal(
    ctx,
    mcp_ctx: Context,
    proposed_change_id: int,
    payload: dict[str, Any],
    note: str | None = None,
) -> dict[str, Any]:
    """Replace the full payload of a pending proposed change.

    Only the connection that created the proposal can call this, and only while
    the proposal is pending. The `kind` cannot be changed.

    For a single proposal, `payload` is the FULL new payload for the proposal's
    kind (not a patch). Lists such as entries and slots replace the whole list.

    For a bundle, `proposed_change_id` is the bundle's id and `payload` is the
    full new bundle content in the same shape as `propose_bundle` (flat format
    with `item_retires`, `item_updates`, `items`, `shops`, `stock`, `rotation`,
    `action`, `quest`, `starting_entries`, or native `children` format). Children are matched by
    temp id: known ids update in place, new ids add a child, left-out children
    are dropped. A child already approved or rejected cannot be changed or
    dropped (an approved item update or retire child is compared against its
    stored payload); an unchanged approved child is accepted. The bundle
    revision goes up once. An identical retry is a no-op
    with no audit row. The pending cap is not used up.

    `note` is optional. If omitted, the existing note is kept.

    Returns the updated proposal with `revision`, `changed_at`, and `changed: bool`.
    `changed` is false if the payload and note are identical to the stored values
    (no revision bump, no audit row). This makes retries safe.

    For bundles, the result also includes `added`, `changed_children`, and `dropped`
    (lists of temp ids), `admin_edits_replaced` / `admin_edited_fields`
    (flattened list of all admin-edited fields across children), and
    `admin_edited_fields_by_child` (object mapping child temp id to list of
    field names the admin had edited on that child) when admin edits on children
    were set aside.

    If an admin had edited the proposal, the admin's edits are set aside (not
    applied) and saved in `replaced_edits` on the proposal. The result includes
    `admin_edits_replaced: bool` and `admin_edited_fields: list[str]` listing
    which fields the admin had changed. `list_proposed_changes` returns the
    admin's edited values in `edited_payload` while the proposal is pending,
    so the agent can read them before updating.

    Refusals (all return isError):
    - Proposal not found or not owned by this connection:
      "No proposal with id N from this connection."
    - Proposal not pending:
      "Proposal N is <status> and can no longer be changed."
    - Part of a bundle:
      "Proposal N is part of bundle M; change the bundle."
    - Invalid payload: validation errors from the kind's validate().
    - Frozen child changed or dropped: names the child and its status.
    - Note too long: "Note must be at most 2000 characters."
    """
    if note is not None and len(note) > MAX_NOTE:
        raise ToolError(f"Note must be at most {MAX_NOTE} characters.")

    try:
        with transaction.atomic():
            change, changed = update_pending(
                connection=ctx.connection,
                change_id=proposed_change_id,
                raw_payload=payload,
                note=note,
            )
    except PendingUpdateError as exc:
        if exc.errors:
            msg = "; ".join(f"{k}: {v}" for k, v in exc.errors.items())
            raise ToolError(f"{exc.message}: {msg}") from exc
        raise ToolError(exc.message) from exc

    serialized = _serialize_change(change, mcp_ctx)
    serialized["revision"] = change.revision
    serialized["changed_at"] = change.changed_at.isoformat() if change.changed_at else None
    serialized["changed"] = changed
    serialized["admin_edits_replaced"] = getattr(change, "admin_edits_replaced", False)
    serialized["admin_edited_fields"] = getattr(change, "admin_edited_fields", [])
    serialized["admin_edited_fields_by_child"] = getattr(change, "admin_edited_fields_by_child", {})
    if getattr(change, "kind", "") == "bundle":
        serialized["added"] = getattr(change, "added", [])
        serialized["changed_children"] = getattr(change, "changed_list", [])
        serialized["dropped"] = getattr(change, "dropped", [])
    return serialized
