"""Shared helpers for pending-proposal caps and idempotency lookups.

No ToolError here — that belongs to the MCP layer.
"""

from agent_access.models import ProposedChange


class PendingCapExceeded(Exception):
    """Raised when a connection would exceed its pending-proposal cap."""

    def __init__(self, limit: int, label: str):
        self.limit = limit
        self.message = f"At most {limit} pending {label} proposals allowed per connection."
        super().__init__(self.message)


def pending_count(connection, kind: str) -> int:
    """Count pending ProposedChange rows for a connection and kind (top-level only)."""
    return (
        ProposedChange.objects.filter(
            connection=connection,
            kind=kind,
            status=ProposedChange.Status.PENDING,
            parent__isnull=True,
        )
        .count()
    )


def check_pending_cap(connection, kind: str, label: str, cap: int = 20) -> None:
    """Raise PendingCapExceeded if the connection has cap or more pending proposals of this kind."""
    if pending_count(connection, kind) >= cap:
        raise PendingCapExceeded(cap, label)


def find_by_idempotency_key(connection, key: str):
    """Return the existing ProposedChange for a connection+key, or None.

    Empty key returns None.
    """
    if not key:
        return None
    return (
        ProposedChange.objects.filter(connection=connection, idempotency_key=key)
        .first()
    )
