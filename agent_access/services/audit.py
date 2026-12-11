"""Audit logging for proposed changes."""

from ..models import TokenAuditLog


def write_audit(change, actor, action: str, extra: dict | None = None) -> TokenAuditLog:
    """Create a TokenAuditLog entry for a proposed change action.

    `extra` (if given) is merged into the audit metadata (for example related ids,
    reject reason, or whether the approval carried edits).
    """
    target = None
    if change.target_content_type and change.target_id:
        ct = change.target_content_type
        target = f"{ct.app_label}.{ct.model}:{change.target_id}"

    metadata = {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "target": target,
    }
    if extra:
        metadata.update(extra)

    return TokenAuditLog.objects.create(
        connection=change.connection,
        user=actor,
        club=change.club,
        action=action,
        metadata=metadata,
    )
