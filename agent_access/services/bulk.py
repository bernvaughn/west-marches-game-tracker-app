"""Shared contract for bulk approve of proposed changes.

This module holds the contract only: no behaviour yet. S2 builds the real
service on top of these types.
"""

from __future__ import annotations

from dataclasses import dataclass

BULK_APPROVE_LIMIT = 50
SESSION_KEY = "wm_bulk_approve_result"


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
    """Outcome of a bulk approve attempt."""

    approved: list[ApprovedRow]
    refused: list[RefusedRow]

    def to_session(self) -> dict:
        """Serialize to plain JSON values for storage in the session."""
        return {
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
        return cls(approved=approved, refused=refused)


def bulk_approve(club, ids, actor) -> BulkResult:
    """Stub: not implemented yet.

    Nothing calls this yet. S2 fills in the body.
    """
    raise NotImplementedError("bulk_approve is not implemented yet.")
