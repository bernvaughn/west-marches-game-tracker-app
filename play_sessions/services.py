"""Service layer for scheduling, editing, and cancelling play sessions."""

from datetime import datetime

from django.db import transaction

from . import core
from .models import PlaySession, SessionSettings


def default_location(club):
    """Return the club's default session location, or "" when none is set."""
    value = (
        SessionSettings.objects.filter(club=club).values_list("default_location", flat=True).first()
    )
    return value or ""


@transaction.atomic
def create_sessions(club, membership, data):
    """Create exactly one PlaySession from form data.

    Returns a list with the single created session (for API compatibility).
    """
    starts_at = core.from_club_local(
        club,
        datetime.combine(data["date"], data["start_time"]),
    )
    if data.get("end_time"):
        ends_at = core.from_club_local(
            club,
            datetime.combine(data["date"], data["end_time"]),
        )
    else:
        ends_at = None

    location = data.get("location")
    if location is None:
        location = default_location(club)
    session = PlaySession.objects.create(
        club=club,
        title=data["title"],
        starts_at=starts_at,
        ends_at=ends_at,
        location=location,
        notes=data.get("notes", ""),
    )
    return [session]


@transaction.atomic
def update_session(session, data):
    """Edit one session row only."""
    session.title = data["title"]
    session.starts_at = core.from_club_local(
        session.club,
        datetime.combine(data["date"], data["start_time"]),
    )
    if data.get("end_time"):
        session.ends_at = core.from_club_local(
            session.club,
            datetime.combine(data["date"], data["end_time"]),
        )
    else:
        session.ends_at = None
    session.location = data.get("location", "")
    session.notes = data.get("notes", "")
    session.save()
    return session


class SessionAlreadyPlayed(Exception):
    """Raised when a session with attendance or a wrap-up is cancelled."""


def has_been_played(session):
    """True if the session has an attendance row or an active wrap-up."""
    return session.attendance.exists() or session.wrapups.filter(undone_at__isnull=True).exists()


def can_cancel(session):
    """True if the session may still be cancelled."""
    return not session.cancelled and not has_been_played(session)


class SessionNotCancelled(Exception):
    """Raised when a cancel reason is set on a session that is not cancelled."""


def set_cancel_reason(session, reason):
    """Add or change the reason on a cancelled session. Sends no email."""
    if not session.cancelled:
        raise SessionNotCancelled(session.pk)
    session.cancel_reason = reason
    session.save(update_fields=["cancel_reason", "updated"])
    return session


def cancel_session(session, reason=""):
    """Mark a session as cancelled, with an optional reason. The row stays. Idempotent.

    Raises SessionAlreadyPlayed if the session has attendance or a wrap-up.
    """
    if session.cancelled:
        return session
    if has_been_played(session):
        raise SessionAlreadyPlayed(session.pk)
    session.cancelled = True
    session.cancel_reason = reason
    session.save()
    return session


def can_uncancel(session):
    """True if a cancelled session may still be put back on."""
    return session.cancelled and not has_been_played(session)


def uncancel_session(session):
    """Put a cancelled session back on and clear its reason. Idempotent.

    Raises SessionAlreadyPlayed if the session has attendance or a wrap-up.
    """
    if not session.cancelled:
        return session
    if has_been_played(session):
        raise SessionAlreadyPlayed(session.pk)
    session.cancelled = False
    session.cancel_reason = ""
    session.save()
    return session
