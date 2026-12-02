"""Services for proposing, approving, rejecting, and undoing changes."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from ..change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from ..change_kinds import get as get_kind
from ..models import ProposedChange, TokenAuditLog
from .audit import write_audit


def propose(
    connection,
    kind_key: str,
    raw: dict,
    note: str = "",
    idempotency_key: str = "",
) -> tuple[ProposedChange, bool]:
    """Propose a new change.

    Returns (change, created). If idempotency_key is given and a row exists
    for this connection+key, returns the existing row with created=False.
    """
    if len(note) > 2000:
        raise ChangeInvalid("Note exceeds 2000 characters")

    idempotency_key = idempotency_key or ""

    kind = get_kind(kind_key)

    # Idempotency: check for existing row first
    if idempotency_key:
        try:
            existing = ProposedChange.objects.get(
                connection=connection, idempotency_key=idempotency_key
            )
            return existing, False
        except ProposedChange.DoesNotExist:
            pass

    # Create the row outside the atomic block for the idempotency race
    # so we can catch IntegrityError and re-fetch without TransactionManagementError
    change = ProposedChange(
        club=connection.club,
        connection=connection,
        kind=kind_key,
        payload={},  # Will be set in atomic block
        before={},
        note=note,
        idempotency_key=idempotency_key,
        status=ProposedChange.Status.PENDING,
    )

    # Validate and snapshot (no DB writes yet)
    cleaned = kind.validate(connection.club, raw)
    before = kind.snapshot(connection.club, cleaned)

    change.payload = cleaned
    change.before = before

    # Save inside its own atomic block (savepoint) so a race IntegrityError
    # doesn't break the outer transaction.
    try:
        with transaction.atomic():
            change.save()
    except IntegrityError:
        # Race: another request created it with the same key
        existing = ProposedChange.objects.get(
            connection=connection, idempotency_key=idempotency_key
        )
        return existing, False

    # Audit the proposal (outside the save atomic, still in outer context)
    write_audit(change, connection.user, TokenAuditLog.Action.PROPOSE)

    return change, True


def approve(change: ProposedChange, actor) -> ProposedChange:
    """Approve a pending change. Calls kind.apply and sets target/applied."""

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        if change.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending changes can be approved (current: {change.status})"
            )

        kind = get_kind(change.kind)

        try:
            # Call the kind's apply
            target_obj = kind.apply(change, actor)
        except NotImplementedError:
            raise
        except (ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable):
            # Let known errors propagate; atomic block rolls back
            raise
        except Exception as exc:
            # Wrap unexpected errors
            raise ChangeInvalid(f"Apply failed: {exc}") from exc

        # Set target, status, who/when.
        # The kind is responsible for setting change.applied (a JSON-safe dict).
        change.target = target_obj
        change.status = ProposedChange.Status.APPROVED
        change.approved_by = actor
        change.approved_at = timezone.now()
        change.save(
            update_fields=[
                "target_content_type",
                "target_id",
                "applied",
                "status",
                "approved_by",
                "approved_at",
            ]
        )

        # Audit the approval
        write_audit(change, actor, TokenAuditLog.Action.APPROVE)

        return change


def reject(change: ProposedChange, actor) -> ProposedChange:
    """Reject a pending change."""

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        if change.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending changes can be rejected (current: {change.status})"
            )

        change.status = ProposedChange.Status.REJECTED
        change.rejected_by = actor
        change.rejected_at = timezone.now()
        change.save(update_fields=["status", "rejected_by", "rejected_at"])

        # Audit the rejection
        write_audit(change, actor, TokenAuditLog.Action.REJECT)

        return change


def undo(change: ProposedChange, actor) -> ProposedChange:
    """Undo an approved change. Calls kind.undo."""

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        if change.status != ProposedChange.Status.APPROVED:
            raise ChangeNotApplicable(
                f"Only approved changes can be undone (current: {change.status})"
            )

        kind = get_kind(change.kind)

        try:
            kind.undo(change, actor)
        except NotImplementedError:
            raise
        except (ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable):
            # Let known errors propagate; atomic block rolls back
            raise
        except Exception as exc:
            # Wrap unexpected errors
            raise ChangeInvalid(f"Undo failed: {exc}") from exc

        change.status = ProposedChange.Status.REVERSED
        change.reversed_by = actor
        change.reversed_at = timezone.now()
        change.save(update_fields=["status", "reversed_by", "reversed_at"])

        # Audit the undo
        write_audit(change, actor, TokenAuditLog.Action.UNDO)

        return change
