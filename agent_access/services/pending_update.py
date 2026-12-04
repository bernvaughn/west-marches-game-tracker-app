"""Service for updating a pending proposed change.

No ToolError here — that belongs to the MCP layer.
"""

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange, TokenAuditLog


class PendingUpdateError(Exception):
    """Raised when a pending proposal cannot be updated."""

    def __init__(self, message: str, errors: dict | None = None):
        self.message = message
        self.errors = errors or {}
        super().__init__(message)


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
            not pending, already edited by admin, bundle/child, invalid payload,
            note too long, etc.).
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

        # 3. Refuse bundle parent or child.
        if change.parent_id is not None:
            raise PendingUpdateError(
                f"Proposal {change_id} is part of bundle {change.parent_id}; change the bundle."
            )
        if change.children.exists():
            raise PendingUpdateError("Bundles cannot be changed yet.")

        # 4. Refuse if admin has already edited this proposal.
        if change.edited_payload is not None:
            raise PendingUpdateError("An admin has already edited this proposal; send a new one.")

        # 5. Validate the new payload against the stored kind.
        kind = get_kind(change.kind)
        try:
            cleaned = kind.validate(connection.club, raw_payload)
        except ChangeInvalid as exc:
            raise PendingUpdateError(str(exc), errors=getattr(exc, "errors", {})) from exc
        before = kind.snapshot(connection.club, cleaned)

        # 6. Note handling.
        new_note = note if note is not None else change.note
        if len(new_note) > MAX_NOTE:
            raise PendingUpdateError(f"Note must be at most {MAX_NOTE} characters.")

        # 7. No-op check: same payload and same note -> return unchanged.
        if cleaned == change.payload and new_note == change.note:
            return change, False

        # 8. Update the row.
        all_keys = set(cleaned.keys()) | set(change.payload.keys())
        changed_fields = [k for k in all_keys if cleaned.get(k) != change.payload.get(k)]
        change.payload = cleaned
        change.before = before
        change.note = new_note
        # Use F() for atomic increment on the locked row.
        change.revision = F("revision") + 1
        change.changed_at = timezone.now()
        change.save(
            update_fields=[
                "payload",
                "before",
                "note",
                "revision",
                "changed_at",
            ]
        )
        # Refresh to get the actual revision value after F() assignment.
        change.refresh_from_db(fields=["revision"])

        # 9. Audit the change.
        target = None
        if change.target_content_type and change.target_id:
            ct = change.target_content_type
            target = f"{ct.app_label}.{ct.model}:{change.target_id}"

        TokenAuditLog.objects.create(
            connection=change.connection,
            user=connection.user,
            club=change.club,
            action=TokenAuditLog.Action.CHANGE,
            metadata={
                "proposed_change_id": change.pk,
                "kind": change.kind,
                "revision": change.revision,
                "changed_fields": changed_fields,
                "target": target,
            },
        )

    return change, True
