"""Validation service for proposed changes.

This module provides a single validate_proposal() function that checks a proposal
payload against shared field limits and the registered kind's own validation.
It runs inside a rolled-back transaction and writes nothing.
"""

from datetime import date

from django.db import transaction

from agent_access.change_kinds import ChangeInvalid, all_kinds
from agent_access.change_kinds import get as get_kind
from agent_access.mcp.limits import FIELD_LIMITS, LIMITS
from agent_access.models import ProposedChange
from agent_access.services.pending import PendingCapExceeded, check_pending_cap


class ValidateResult(dict):
    """Container for validate_proposal result with typed access."""

    @property
    def valid(self) -> bool:
        return self.get("valid", False)

    @property
    def errors(self) -> list[str]:
        return self.get("errors", [])

    @property
    def warnings(self) -> list[str]:
        return self.get("warnings", [])

    @property
    def cleaned(self) -> dict:
        return self.get("cleaned", {})

    @property
    def diff(self) -> list[dict]:
        return self.get("diff", [])

    @property
    def pending(self) -> dict:
        return self.get("pending", {})


def validate_proposal(
    connection, kind_key: str, payload: dict, note: str = "", idempotency_key: str = ""
) -> dict:
    """Validate a proposal without writing anything.

    Args:
        connection: The AgentConnection proposing the change.
        kind_key: The registered change kind key.
        payload: The raw payload dict (as the propose tool builds it).
        note: Optional note for the club admin.
        idempotency_key: Optional idempotency key.

    Returns:
        A dict with keys:
        - valid: bool
        - errors: list[str] (all collected, never raises)
        - warnings: list[str] (idempotency key reuse, pending duplicate name)
        - cleaned: dict (the validated payload, empty if errors)
        - diff: list[{label, before, after}] (empty if errors)
        - pending: {count, cap} for this connection and kind
    """
    errors: list[str] = []
    warnings: list[str] = []
    cleaned: dict = {}
    diff_rows: list[dict] = []
    pending_info: dict = {"count": 0, "cap": LIMITS["max_pending_per_connection"]}

    # Run inside a savepoint that we'll roll back.
    # Using savepoint_create directly (not transaction.atomic()) avoids marking the
    # outer test transaction for rollback when set_rollback(True) is called.
    sid = transaction.savepoint_create()
    try:
        # --- 1. Basic envelope checks ---
        if not isinstance(payload, dict):
            errors.append("Payload must be a JSON object.")
            return _result(False, errors, warnings, cleaned, diff_rows, pending_info)

        # Unknown kind
        try:
            kind = get_kind(kind_key)
        except ChangeInvalid:
            known = [k.key for k in all_kinds()]
            errors.append(f"Unknown kind: {kind_key}. Known kinds: {', '.join(known)}")
            return _result(False, errors, warnings, cleaned, diff_rows, pending_info)

        # Pending cap info
        pending_count = ProposedChange.objects.filter(
            connection=connection,
            kind=kind_key,
            status=ProposedChange.Status.PENDING,
            parent__isnull=True,
        ).count()
        pending_info["count"] = pending_count

        # --- 2. Shared field checks on payload ---
        _check_shared_fields(payload, errors)

        # Note length
        if len(note or "") > LIMITS["max_note"]:
            errors.append(f"note must be at most {LIMITS['max_note']} characters")

        # Idempotency key length
        if idempotency_key and len(idempotency_key) > LIMITS["max_idempotency_key"]:
            errors.append(
                f"idempotency_key must be at most {LIMITS['max_idempotency_key']} characters"
            )

        # --- 3. Kind-specific validation ---
        if not errors:
            try:
                kind_cleaned = kind.validate(connection.club, payload)
                cleaned = kind_cleaned
            except ChangeInvalid as exc:
                kind_errors = getattr(exc, "errors", {})
                if kind_errors:
                    # Skip fields already reported by shared checks
                    reported_fields = {e.split(":")[0] for e in errors if ":" in e}
                    for field, msg in kind_errors.items():
                        if field not in reported_fields:
                            errors.append(f"{field}: {msg}")
                else:
                    errors.append(str(exc))

        # --- 4. Pending cap (error, not warning) ---
        if not errors:
            try:
                check_pending_cap(
                    connection, kind_key, kind.label, LIMITS["max_pending_per_connection"]
                )
            except PendingCapExceeded as exc:
                errors.append(exc.message)

        # --- 5. Warnings (idempotency reuse, pending duplicate name) ---
        if not errors:
            # Reused idempotency key
            if idempotency_key:
                existing = ProposedChange.objects.filter(
                    connection=connection, idempotency_key=idempotency_key
                ).first()
                if existing:
                    warnings.append(
                        f"Idempotency key already used (proposed_change_id={existing.pk}). "
                        "Propose would return the existing proposal with created: false."
                    )

            # Pending same-name proposal (case-insensitive) for kinds that have a name field
            name = cleaned.get("name")
            if name:
                pending_same_name = (
                    ProposedChange.objects.filter(
                        connection=connection,
                        kind=kind_key,
                        status=ProposedChange.Status.PENDING,
                        parent__isnull=True,
                    )
                    .filter(payload__name__iexact=name)
                    .first()
                )
                if pending_same_name:
                    warnings.append(
                        f"A pending {kind.label} proposal with this name already exists "
                        f"(proposed_change_id={pending_same_name.pk}). "
                        "Propose would return it with created: false."
                    )

        # --- 6. Snapshot + diff on an unsaved ProposedChange ---
        if not errors:
            try:
                before = kind.snapshot(connection.club, cleaned)
                # Create an unsaved ProposedChange instance for diff
                unsaved_change = ProposedChange(
                    club=connection.club,
                    connection=connection,
                    kind=kind_key,
                    payload=cleaned,
                    before=before,
                )
                diff_list = kind.diff(unsaved_change)
                diff_rows = [
                    {"label": row.label, "before": row.before, "after": row.after}
                    for row in diff_list
                ]
            except Exception as exc:
                # Diff failure is a warning, not an error
                warnings.append(f"Diff generation failed: {exc}")

    finally:
        # Roll back the savepoint (no-op if we're not in a savepoint)
        transaction.savepoint_rollback(sid)

    return _result(len(errors) == 0, errors, warnings, cleaned, diff_rows, pending_info)


def _check_shared_fields(payload: dict, errors: list[str]) -> None:
    """Run shared field checks from FIELD_LIMITS on the payload."""
    for field, limit_key in FIELD_LIMITS.items():
        if field not in payload:
            continue
        value = payload[field]
        limit_value = LIMITS.get(limit_key)

        if limit_key == "max_name":
            if isinstance(value, str):
                stripped = value.strip()
                if len(stripped) > limit_value:
                    errors.append(f"name must be at most {limit_value} characters")

        elif limit_key == "max_text":
            if isinstance(value, str) and len(value) > limit_value:
                errors.append(f"{field} must be at most {limit_value} characters")

        elif limit_key == "max_note":
            if isinstance(value, str) and len(value) > limit_value:
                errors.append(f"note must be at most {limit_value} characters")

        elif limit_key == "max_idempotency_key":
            if isinstance(value, str) and len(value) > limit_value:
                errors.append(f"idempotency_key must be at most {limit_value} characters")

        elif limit_key == "min_cost":
            # Cost must be an int >= min_cost
            if value is not None:
                try:
                    cost = int(value)
                except (TypeError, ValueError):
                    errors.append("cost must be a whole number")
                else:
                    if cost < limit_value:
                        errors.append(f"cost must be at least {limit_value}")

        elif limit_key == "max_limit":
            # Limit field (e.g., for list tools) must be int <= max_limit
            if value is not None:
                try:
                    lim = int(value)
                except (TypeError, ValueError):
                    errors.append("limit must be a whole number")
                else:
                    if lim > limit_value:
                        errors.append(f"limit must be at most {limit_value}")

    # Date validation: start_date / end_date order
    start_raw = payload.get("start_date")
    end_raw = payload.get("end_date")
    if start_raw is not None or end_raw is not None:
        start = _parse_date(start_raw)
        end = _parse_date(end_raw)
        if start and end and start > end:
            errors.append("end_date must not be before start_date")


def _parse_date(value):
    """Parse an ISO date string or date into a date, or None for empty."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _result(valid, errors, warnings, cleaned, diff, pending):
    return {
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "cleaned": cleaned,
        "diff": diff,
        "pending": pending,
    }
