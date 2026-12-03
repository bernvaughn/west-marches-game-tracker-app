"""Shared helpers for the downtime action change kinds.

Not a registered change kind itself. Holds the field list, date parsing,
text/cost/date validation, the active-action name clash check, and the
action lookup used by create/update/retire.
"""

from datetime import date

from django.utils import timezone

from agent_access.mcp.limits import MAX_DESCRIPTION, MAX_NAME

from .base import ChangeInvalid

FIELDS = ["name", "description", "cost", "start_date", "end_date"]

MAX_PENDING_PER_CONNECTION = 20


def _parse_date(value):
    """Parse an ISO date string or date into a date, or None for empty."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _date_iso(value):
    """Return an ISO date string or None."""
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


def action_fields(action) -> dict:
    """Read a DowntimeAction's proposal fields as JSON-safe values."""
    return {
        "name": action.name,
        "description": action.description,
        "cost": action.cost,
        "start_date": _date_iso(action.start_date),
        "end_date": _date_iso(action.end_date),
    }


def active_name_clash(club, name):
    """Return the active action in the club with this name (case-insensitive)."""
    from downtime.models import DowntimeAction

    today = timezone.localdate()
    return DowntimeAction.objects.for_club(club).live_on(today).filter(name__iexact=name).first()


def find_action(club, name):
    """Return the action in the club with this name (case-insensitive), or None."""
    from downtime.models import DowntimeAction

    return DowntimeAction.objects.for_club(club).filter(name__iexact=name).first()


def validate_name(name):
    """Validate the action name: required, stripped, at most 200 characters."""
    name = (name or "").strip()
    if not name:
        raise ChangeInvalid("Name is required.", errors={"name": "Name is required."})
    if len(name) > MAX_NAME:
        raise ChangeInvalid(
            f"Name exceeds {MAX_NAME} characters",
            errors={"name": f"Name exceeds {MAX_NAME} characters"},
        )
    return name


def validate_description(value):
    """Validate description: at most 5000 characters."""
    text = value or ""
    if len(text) > MAX_DESCRIPTION:
        raise ChangeInvalid(
            f"Description exceeds {MAX_DESCRIPTION} characters",
            errors={"description": f"Description exceeds {MAX_DESCRIPTION} characters"},
        )
    return text


def validate_cost(value):
    """Validate cost: a whole number of 1 or more."""
    if value is None:
        raise ChangeInvalid(
            "Cost must be a whole number.", errors={"cost": "Cost must be a whole number."}
        )
    try:
        cost = int(value)
    except (TypeError, ValueError) as err:
        raise ChangeInvalid(
            "Cost must be a whole number.", errors={"cost": "Cost must be a whole number."}
        ) from err
    if cost < 1:
        raise ChangeInvalid("Cost must be at least 1.", errors={"cost": "Cost must be at least 1."})
    return cost


def validate_dates(start_date, end_date):
    """Validate dates: end not before start. Returns parsed dates."""
    start = _parse_date(start_date)
    end = _parse_date(end_date)
    if start and end and start > end:
        raise ChangeInvalid(
            "The end date must not be before the start date.",
            errors={"end_date": "The end date must not be before the start date."},
        )
    return start, end
