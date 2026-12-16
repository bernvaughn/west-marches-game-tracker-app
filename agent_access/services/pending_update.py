"""Service for updating a pending proposed change.

No ToolError here — that belongs to the MCP layer.
"""

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, feature_off_message
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import update_bundle_children
from agent_access.models import ProposedChange, TokenAuditLog


class PendingUpdateError(Exception):
    """Raised when a pending proposal cannot be updated."""

    def __init__(self, message: str, errors: dict | None = None):
        self.message = message
        self.errors = errors or {}
        super().__init__(message)


def _set_aside_admin_edits(change, old_payload) -> list[str]:
    """Save admin's edited_payload to replaced_edits and clear edited_payload.

    Returns sorted list of field keys where the old edited_payload differed
    from the old payload.
    """
    old_edits = change.edited_payload
    if old_edits is None:
        return []
    # Fields where admin's edit differed from the agent's original payload
    admin_edited_fields = sorted(
        k
        for k in set(old_edits.keys()) | set(old_payload.keys())
        if old_edits.get(k) != old_payload.get(k)
    )
    change.replaced_edits = {
        "payload": old_edits,
        "replaced_at": timezone.now().isoformat(),
        "revision": change.revision,
        "admin_edited_fields": admin_edited_fields,
    }
    change.edited_payload = None
    return admin_edited_fields


def update_pending(
    connection,
    change_id: int,
    raw_payload: dict,
    note: str | None = None,
) -> tuple[ProposedChange, bool]:
    """Update the payload of a pending proposed change.

    Args:
        connection: The AgentConnection making the request.
        change_id: The ProposedChange primary key.
        raw_payload: The full new payload for the proposal's kind (not a patch).
        note: Optional new note. If None, the existing note is kept.

    Returns:
        A tuple of (ProposedChange, changed). `changed` is False if the payload
        and note are unchanged (no revision bump, no audit row).

    Raises:
        PendingUpdateError: If the change cannot be updated (not found, not owner,
            not pending, bundle/child, invalid payload, note too long, etc.).
    """
    from agent_access.mcp.limits import MAX_NOTE

    with transaction.atomic():
        # 1. Lock the row and verify ownership + club in one query.
        change = (
            ProposedChange.objects.for_club(connection.club)
            .select_for_update()
            .filter(pk=change_id, connection=connection)
            .first()
        )
        if change is None:
            raise PendingUpdateError(f"No proposal with id {change_id} from this connection.")

        # 2. Must be pending.
        if change.status != ProposedChange.Status.PENDING:
            raise PendingUpdateError(
                f"Proposal {change_id} is {change.status} and can no longer be changed."
            )

        # 3. Refuse child (part of a bundle). Parent (bundle) is handled below.
        if change.parent_id is not None:
            raise PendingUpdateError(
                f"Proposal {change_id} is part of bundle {change.parent_id}; change the bundle."
            )

        # 4. Bundle: delegate to the bundle helper.
        if change.kind == "bundle":
            return _update_bundle(connection, change, raw_payload, note)

        # 5. Refuse update of a pending proposal of an off feature: it waits.
        kind = get_kind(change.kind)
        kind_feature = getattr(kind, "feature", None)
        if kind_feature is not None:
            off_message = feature_off_message(connection.club, kind_feature)
            if off_message is not None:
                raise PendingUpdateError(off_message)

        # 6. Validate the new payload against the stored kind.
        try:
            cleaned = kind.validate(connection.club, raw_payload)
        except ChangeInvalid as exc:
            raise PendingUpdateError(str(exc), errors=getattr(exc, "errors", {})) from exc
        pending_clash = getattr(kind, "pending_clash", None)
        if pending_clash is not None:
            clashes = pending_clash(connection.club, cleaned, {change.pk})
            if clashes:
                raise PendingUpdateError(next(iter(clashes.values())), errors=clashes)
        before = kind.snapshot(connection.club, cleaned)

        # 6. Note handling.
        new_note = note if note is not None else change.note
        if len(new_note) > MAX_NOTE:
            raise PendingUpdateError(f"Note must be at most {MAX_NOTE} characters.")

        # 7. No-op check: same payload and same note -> return unchanged.
        # Keep admin's edits on no-op (do not clear edited_payload).
        if cleaned == change.payload and new_note == change.note:
            change.admin_edits_replaced = False
            change.admin_edited_fields = []
            return change, False

        # 8. If admin edited, set aside their edits.
        old_edits = change.edited_payload
        admin_edited_fields = _set_aside_admin_edits(change, change.payload)
        admin_edits_replaced = old_edits is not None

        # 9. Update the row.
        all_keys = set(cleaned.keys()) | set(change.payload.keys())
        changed_fields = [k for k in all_keys if cleaned.get(k) != change.payload.get(k)]
        change.payload = cleaned
        change.before = before
        change.note = new_note
        # Use F() for atomic increment on the locked row.
        change.revision = F("revision") + 1
        change.changed_at = timezone.now()
        update_fields = [
            "payload",
            "before",
            "note",
            "revision",
            "changed_at",
        ]
        if admin_edits_replaced:
            update_fields.extend(["replaced_edits", "edited_payload"])
        change.save(update_fields=update_fields)
        # Refresh to get the actual revision value after F() assignment.
        change.refresh_from_db(fields=["revision"])

        # 10. Audit the change.
        target = None
        if change.target_content_type and change.target_id:
            ct = change.target_content_type
            target = f"{ct.app_label}.{ct.model}:{change.target_id}"

        metadata = {
            "proposed_change_id": change.pk,
            "kind": change.kind,
            "revision": change.revision,
            "changed_fields": changed_fields,
            "target": target,
        }
        if admin_edits_replaced:
            metadata["admin_edits_replaced"] = True
            metadata["admin_edited_fields"] = admin_edited_fields
            metadata["replaced_edits"] = change.replaced_edits

        TokenAuditLog.objects.create(
            connection=change.connection,
            user=connection.user,
            club=change.club,
            action=TokenAuditLog.Action.CHANGE,
            metadata=metadata,
        )

        # Set transient attributes for the tool result.
        change.admin_edits_replaced = admin_edits_replaced
        change.admin_edited_fields = admin_edited_fields

    return change, True


def _update_bundle(
    connection,
    change: ProposedChange,
    raw_payload: dict,
    note: str | None = None,
) -> tuple[ProposedChange, bool]:
    """Update a pending bundle's children by temp id matching.

    Called from update_pending inside the same transaction.atomic() block.
    Delegates to update_bundle_children for the diff and writes, then bumps
    the parent revision, sets changed_at, and writes one CHANGE audit row.
    """
    from agent_access.mcp.limits import MAX_NOTE

    # Note limit check.
    new_note = note if note is not None else change.note
    if len(new_note) > MAX_NOTE:
        raise PendingUpdateError(f"Note must be at most {MAX_NOTE} characters.")

    try:
        result = update_bundle_children(connection, change, raw_payload, new_note)
    except ChangeInvalid as exc:
        raise PendingUpdateError(str(exc), errors=getattr(exc, "errors", {})) from exc

    if not result.changed:
        change.admin_edits_replaced = False
        change.admin_edited_fields = []
        change.added = []
        change.changed_list = []
        change.dropped = []
        return change, False

    # update_bundle_children already wrote: parent payload/revision/changed_at,
    # child updates/creates/deletes. Now write the audit row and set transient
    # attributes for the tool result.
    change.refresh_from_db(fields=["revision", "changed_at"])

    target = None
    if change.target_content_type and change.target_id:
        ct = change.target_content_type
        target = f"{ct.app_label}.{ct.model}:{change.target_id}"

    metadata = {
        "proposed_change_id": change.pk,
        "kind": "bundle",
        "revision": change.revision,
        "added": result.added,
        "changed": result.changed_list,
        "dropped": result.dropped,
        "target": target,
    }
    if result.admin_edit_children:
        metadata["admin_edits_replaced"] = True
        metadata["admin_edited_fields_by_child"] = result.admin_edit_children

    TokenAuditLog.objects.create(
        connection=change.connection,
        user=connection.user,
        club=change.club,
        action=TokenAuditLog.Action.CHANGE,
        metadata=metadata,
    )

    # Set transient attributes for the tool result.
    change.admin_edits_replaced = bool(result.admin_edit_children)
    change.admin_edited_fields = sorted(
        f for fields in result.admin_edit_children.values() for f in fields
    )
    change.admin_edited_fields_by_child = result.admin_edit_children
    change.added = result.added
    change.changed_list = result.changed_list
    change.dropped = result.dropped

    return change, True
