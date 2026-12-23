"""Shared contract for bulk approve of proposed changes.

This module holds the contract and the service implementation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.db import transaction

from ..change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable, ChangeStale
from ..change_kinds import get as get_kind
from ..models import ProposedChange
from ..services.changes import approve, reject
from ..summary import change_summary

logger = logging.getLogger(__name__)

BULK_APPROVE_LIMIT = 50
SESSION_KEY = "wm_bulk_approve_result"
STALE_REASON = "Changed since you opened the list"


class BulkLimitExceeded(Exception):
    """Raised when a bulk request names more ids than BULK_APPROVE_LIMIT."""

    def __init__(self, limit: int, count: int):
        self.limit = limit
        self.count = count
        super().__init__(f"At most {limit} ids at a time; got {count}.")


@dataclass(frozen=True)
class ApprovedRow:
    """A successfully approved change."""

    pk: int
    kind_label: str
    name: str


@dataclass(frozen=True)
class RefusedRow:
    """A change that could not be approved."""

    pk: int | None
    kind_label: str
    name: str
    reason: str


@dataclass(frozen=True)
class BulkResult:
    """Outcome of a bulk approve or bulk reject attempt.

    `approved` holds the rows the action succeeded on, whatever the action.
    `action` is "approve" or "reject".
    """

    approved: list[ApprovedRow]
    refused: list[RefusedRow]
    action: str = "approve"

    def to_session(self) -> dict:
        """Serialize to plain JSON values for storage in the session."""
        return {
            "action": self.action,
            "approved": [
                {"pk": row.pk, "kind_label": row.kind_label, "name": row.name}
                for row in self.approved
            ],
            "refused": [
                {"pk": row.pk, "kind_label": row.kind_label, "name": row.name, "reason": row.reason}
                for row in self.refused
            ],
        }

    @classmethod
    def from_session(cls, data) -> BulkResult | None:
        """Rebuild a BulkResult from session data.

        Returns None for missing, falsy or malformed data so a stale session
        value never breaks the list view.
        """
        if not data:
            return None
        try:
            approved = [
                ApprovedRow(pk=int(item["pk"]), kind_label=item["kind_label"], name=item["name"])
                for item in data.get("approved", [])
            ]
            refused = [
                RefusedRow(
                    pk=item.get("pk"),
                    kind_label=item["kind_label"],
                    name=item["name"],
                    reason=item["reason"],
                )
                for item in data.get("refused", [])
            ]
        except (TypeError, KeyError, ValueError, AttributeError):
            return None
        action = data.get("action")
        return cls(
            approved=approved, refused=refused, action=action if action == "reject" else "approve"
        )


def _enchantment_name(change, payload) -> str:
    """Name pattern of the enchantment a change is about, or an empty string."""
    state = (change.before or {}).get("state") or {}
    pattern = state.get("name_pattern") or payload.get("name_pattern")
    if pattern:
        return str(pattern)
    enchantment_id = payload.get("enchantment_id")
    if enchantment_id:
        from items.models import Enchantment

        found = Enchantment.objects.filter(club_id=change.club_id, pk=enchantment_id).first()
        if found:
            return str(found.name_pattern)
    return ""


def _change_name(change) -> str:
    payload = change.effective_payload or {}
    name = payload.get("name") or payload.get("new_name")
    if not name and change.kind.startswith("enchantment_"):
        name = _enchantment_name(change, payload)
    if not name:
        summary = change_summary(change)
        if summary and summary != change.kind:
            name = summary
    return str(name) if name else ""


def row_label(change: ProposedChange) -> tuple[str, str]:
    """Return (kind_label, name) for a change. Never raises.

    An empty name means the row shows the kind label alone.
    """
    try:
        kind_label = get_kind(change.kind).label
    except ChangeInvalid:
        kind_label = change.kind
    try:
        name = _change_name(change)
    except Exception:
        logger.exception("Could not label proposed change %s", change.pk)
        name = ""
    return kind_label, name


def bulk_approve(club, ids, actor, revisions=None) -> BulkResult:
    """Approve multiple proposals in bulk.

    Each id is processed in its own transaction via services.changes.approve.
    Refusals (non-pending, child, other-club, non-integer, duplicate) are
    recorded but do not stop other approvals.

    `revisions` maps each id to the revision the list showed. A row whose
    revision differs, or is missing from the map, is refused as changed.
    None skips the check.

    More than BULK_APPROVE_LIMIT distinct ids raises BulkLimitExceeded and
    approves none.
    """
    # Normalise and dedupe ids in first-seen order.
    seen = set()
    norm_ids = []
    refused: list[RefusedRow] = []

    for raw_id in ids:
        try:
            pk = int(raw_id)
        except (TypeError, ValueError):
            refused.append(
                RefusedRow(
                    pk=None,
                    kind_label="Proposal",
                    name=f"#{raw_id}",
                    reason="Not a valid proposal id",
                )
            )
            continue
        if pk in seen:
            continue
        seen.add(pk)
        norm_ids.append(pk)

    # Check limit before any approvals.
    if len(norm_ids) > BULK_APPROVE_LIMIT:
        raise BulkLimitExceeded(BULK_APPROVE_LIMIT, len(norm_ids))

    if not norm_ids:
        return BulkResult(approved=[], refused=refused)

    # Fetch all changes in this club in list order (-created, -pk).
    # Other-club ids will not be found and become refusal rows.
    changes_qs = (
        ProposedChange.objects.for_club(club).filter(pk__in=norm_ids).order_by("-created", "-pk")
    )
    found_map = {c.pk: c for c in changes_qs}

    approved: list[ApprovedRow] = []

    for pk in norm_ids:
        change = found_map.get(pk)
        if change is None:
            # Not in this club (or not found at all).
            refused.append(
                RefusedRow(
                    pk=pk,
                    kind_label="Proposal",
                    name=f"#{pk}",
                    reason="Not in this club",
                )
            )
            continue

        # Pre-checks: top-level and pending.
        if change.parent_id:
            kind_label, name = row_label(change)
            refused.append(
                RefusedRow(
                    pk=pk,
                    kind_label=kind_label,
                    name=name,
                    reason="Not a top-level proposal",
                )
            )
            continue

        if change.status != ProposedChange.Status.PENDING:
            kind_label, name = row_label(change)
            refused.append(
                RefusedRow(
                    pk=pk,
                    kind_label=kind_label,
                    name=name,
                    reason=f"Not pending (current: {change.status})",
                )
            )
            continue

        # Approve this change in its own transaction.
        kind_label, name = row_label(change)
        expected = None if revisions is None else revisions.get(pk, -1)
        try:
            with transaction.atomic():
                approve(change, actor, edited_raw=None, expected_revision=expected)
            approved.append(ApprovedRow(pk=pk, kind_label=kind_label, name=name))
        except ChangeStale:
            refused.append(RefusedRow(pk=pk, kind_label=kind_label, name=name, reason=STALE_REASON))
        except (ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable, NotImplementedError) as exc:
            reason = str(exc).strip() or "Could not apply this proposal."
            refused.append(
                RefusedRow(
                    pk=pk,
                    kind_label=kind_label,
                    name=name,
                    reason=reason,
                )
            )

    return BulkResult(approved=approved, refused=refused)


def bulk_reject(club, ids, actor, reason="") -> BulkResult:
    """Reject multiple pending proposals in bulk with one shared reason.

    Each id is processed via services.changes.reject. Refusals (not in this
    club, child of a bundle, not pending, non-integer) are recorded and do not
    stop the others. More than BULK_APPROVE_LIMIT distinct ids raises
    BulkLimitExceeded and rejects none.
    """
    seen = set()
    norm_ids = []
    refused: list[RefusedRow] = []
    for raw_id in ids:
        try:
            pk = int(raw_id)
        except (TypeError, ValueError):
            refused.append(
                RefusedRow(
                    pk=None,
                    kind_label="Proposal",
                    name=f"#{raw_id}",
                    reason="Not a valid proposal id",
                )
            )
            continue
        if pk not in seen:
            seen.add(pk)
            norm_ids.append(pk)

    if len(norm_ids) > BULK_APPROVE_LIMIT:
        raise BulkLimitExceeded(BULK_APPROVE_LIMIT, len(norm_ids))

    found_map = {c.pk: c for c in ProposedChange.objects.for_club(club).filter(pk__in=norm_ids)}
    done: list[ApprovedRow] = []

    for pk in norm_ids:
        change = found_map.get(pk)
        if change is None:
            refused.append(
                RefusedRow(pk=pk, kind_label="Proposal", name=f"#{pk}", reason="Not in this club")
            )
            continue
        kind_label, name = row_label(change)
        if change.parent_id:
            reason_text = "Not a top-level proposal"
        elif change.status != ProposedChange.Status.PENDING:
            reason_text = f"Already {change.status}"
        else:
            try:
                reject(change, actor, reason=reason)
            except ChangeNotApplicable:
                change.refresh_from_db()
                reason_text = f"Already {change.status}"
            else:
                done.append(ApprovedRow(pk=pk, kind_label=kind_label, name=name))
                continue
        refused.append(RefusedRow(pk=pk, kind_label=kind_label, name=name, reason=reason_text))

    return BulkResult(approved=done, refused=refused, action="reject")
