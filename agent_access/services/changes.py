"""Services for proposing, approving, rejecting, and undoing changes."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.permissions import membership_in
from accounts.plan_limits import LimitReached

from ..change_kinds import (
    ChangeInvalid,
    ChangeNotApplicable,
    ChangeNotUndoable,
    ChangeStale,
    admin_only_message,
    kind_feature_off,
    refuse_if_off,
)
from ..change_kinds import get as get_kind
from ..mcp.limits import MAX_NOTE
from ..models import ProposedChange, TokenAuditLog
from ..summary import change_summary
from .audit import write_audit
from .plan_room import refused_from, require_agent_room


def _refuse_child(change: ProposedChange) -> None:
    """Refuse to decide a child proposal on its own: bundles are decided on the bundle page."""
    if change.parent_id:
        raise ChangeNotApplicable(
            "This proposal is part of a bundle; decide it on the bundle page."
        )


def _notify_proposer(change: ProposedChange, actor, outcome: str) -> None:
    """Tell the proposer their change was decided. Skips children and self-decisions."""
    from player_items.notices import notify_decision

    proposer = change.connection.user
    if change.parent_id or proposer.pk == actor.pk:
        return
    membership = membership_in(proposer, change.club_id)
    if membership is None:
        return
    try:
        label = get_kind(change.kind).label
    except ChangeInvalid:
        label = change.kind
    text = f'Your proposed {label} "{change_summary(change)}" was {outcome}.'
    if change.decision_note:
        text += f" Club admin note: {change.decision_note}"
    notify_decision(membership, None, text)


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

    # Refuse proposals of an off feature: nothing is written.
    refuse_if_off(connection.club, kind)

    # Admin-only kinds need a club admin's connection.
    admin_message = admin_only_message(connection, kind)
    if admin_message is not None:
        raise ChangeInvalid(admin_message)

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
    pending_clash = getattr(kind, "pending_clash", None)
    if pending_clash is not None:
        clashes = pending_clash(connection.club, cleaned, set())
        if clashes:
            raise ChangeInvalid(next(iter(clashes.values())), errors=clashes)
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


def edit(change: ProposedChange, actor, raw: dict) -> ProposedChange:
    """Validate and store edits to a pending change's payload in edited_payload.

    The original payload is never overwritten. If the cleaned edit equals the
    original payload, edited_payload is cleared (None).
    """

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        if change.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending changes can be edited (current: {change.status})"
            )

        kind = get_kind(change.kind)

        # Refuse edits to a pending proposal of an off feature.
        refuse_if_off(change.club, kind)

        try:
            cleaned = kind.validate(change.club, raw)
        except ChangeInvalid:
            raise
        except Exception as exc:
            raise ChangeInvalid(f"Validation failed: {exc}") from exc

        if cleaned == change.payload:
            change.edited_payload = None
        else:
            change.edited_payload = cleaned
        change.save(update_fields=["edited_payload"])

        # Audit the edit
        write_audit(change, actor, TokenAuditLog.Action.EDIT)

        return change


def approve(
    change: ProposedChange,
    actor,
    edited_raw: dict | None = None,
    expected_revision: int | None = None,
) -> ProposedChange:
    """Approve a pending change. Calls kind.apply and sets target/applied.

    If ``edited_raw`` is given, the edit is validated and applied in the same
    transaction (approve-with-edits). An invalid edit leaves the change pending.

    If ``expected_revision`` is given and differs from the stored revision, the
    change was updated after the approver saw it: ``ChangeStale`` is raised and
    nothing is stored. ``None`` skips the check.
    """

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        _refuse_child(change)
        if change.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending changes can be approved (current: {change.status})"
            )
        if expected_revision is not None and expected_revision != change.revision:
            raise ChangeStale("This proposal changed after it was shown.")

        kind = get_kind(change.kind)

        # Feature off: the change waits (stays pending); it is not rejected.
        off_message = kind_feature_off(change)
        if off_message is not None:
            raise ChangeNotApplicable(off_message)
        # A bundle waits while any of its pending children is of an off feature.
        if kind.key == "bundle":
            for child in change.children.filter(status=ProposedChange.Status.PENDING):
                child_off = kind_feature_off(child)
                if child_off is not None:
                    raise ChangeNotApplicable(child_off)

        # Validate and store any edits before applying, atomically.
        if edited_raw is not None:
            edit_locked(change, actor, edited_raw)

        if kind.key != "bundle":
            require_agent_room(change.club, [change.kind])

        try:
            # Call the kind's apply (reads effective_payload)
            target_obj = kind.apply(change, actor)
        except NotImplementedError:
            raise
        except LimitReached as exc:
            raise refused_from(exc) from exc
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
        extra = {"edited": change.edited_payload is not None}
        write_audit(change, actor, TokenAuditLog.Action.APPROVE, extra=extra)
        _notify_proposer(change, actor, "approved")

        return change


def edit_locked(change: ProposedChange, actor, raw: dict) -> None:
    """Validate and store edits inside an already-open transaction (no lock)."""

    kind = get_kind(change.kind)

    # Merge the edited fields with the original payload for validation
    merged_payload = {**change.payload, **raw}

    try:
        cleaned = kind.validate(change.club, merged_payload)
    except ChangeInvalid:
        raise
    except Exception as exc:
        raise ChangeInvalid(f"Validation failed: {exc}") from exc

    # Store only the fields that were explicitly edited (keys in raw)
    # A legacy item payload (traits) also keeps the tags that validate converted from it.
    legacy = "traits" in raw
    edited_fields = {
        k: v for k, v in cleaned.items() if k in raw or (legacy and k not in change.payload)
    }

    if edited_fields == {k: change.payload[k] for k in raw if k in change.payload}:
        change.edited_payload = None
    else:
        change.edited_payload = edited_fields
    change.save(update_fields=["edited_payload"])

    # Audit the edit
    write_audit(change, actor, TokenAuditLog.Action.EDIT)


def reject(change: ProposedChange, actor, reason: str = "") -> ProposedChange:
    """Reject a pending change, with an optional reason saved to decision_note."""

    note = (reason or "").strip()[:MAX_NOTE]

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        _refuse_child(change)
        if change.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending changes can be rejected (current: {change.status})"
            )

        change.status = ProposedChange.Status.REJECTED
        change.rejected_by = actor
        change.rejected_at = timezone.now()
        change.decision_note = note
        change.save(update_fields=["status", "rejected_by", "rejected_at", "decision_note"])

        # Reject cascades to pending children: nothing in a bundle is half-applied.
        change.children.filter(status=ProposedChange.Status.PENDING).update(
            status=ProposedChange.Status.REJECTED,
            rejected_by=actor,
            rejected_at=timezone.now(),
            decision_note=note,
        )

    # Audit the rejection
    extra = {"reason": note} if note else None
    write_audit(change, actor, TokenAuditLog.Action.REJECT, extra=extra)
    _notify_proposer(change, actor, "rejected")

    return change


def undo(change: ProposedChange, actor) -> ProposedChange:
    """Undo an approved change. Calls kind.undo."""

    with transaction.atomic():
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)
        _refuse_child(change)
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
