"""Builders for session reminder, cancel, and change emails (E5)."""

from django.utils.formats import date_format

from mail.builders import render_email, subject_line
from play_sessions.core import to_club_local
from play_sessions.models import PlayerRSVP
from play_sessions.timefmt import format_session_time


def short_when(club, moment) -> str:
    """Return a short club-local time such as "Thu 7 Jan, 7 PM"."""
    local = to_club_local(club, moment)
    clock = local.strftime("%-I %p") if local.minute == 0 else local.strftime("%-I:%M %p")
    return f"{date_format(local, 'D j M')}, {clock}"


def _reminder_tail(membership, session) -> str:
    answer = None
    if membership is not None:
        rsvp = PlayerRSVP.objects.filter(session=session, member=membership).first()
        answer = rsvp.answer if rsvp else None
    if answer == PlayerRSVP.Answer.YES:
        return "you said yes"
    if answer == PlayerRSVP.Answer.MAYBE:
        return "you said maybe"
    return "are you coming?"


def build_reminder(club, session, days: int, membership=None) -> tuple[str, str, str]:
    """Build the session reminder email content.

    Args:
        club: Club instance.
        session: PlaySession instance.
        days: Number of days before the session.
        membership: Membership the reminder is addressed to (player-level email).

    Returns:
        Tuple of (subject, text, html).
    """
    local_start = to_club_local(club, session.starts_at)
    date_str = date_format(local_start, "l, j M Y")
    when = format_session_time(session.starts_at, club)
    if session.ends_at:
        when = f"{when} - {format_session_time(session.ends_at, club)}"

    detail_rows = [{"label": "Date", "value": f"{date_str} at {when}"}]
    if session.location:
        detail_rows.append({"label": "Location", "value": session.location})

    subject = subject_line(
        club, f"{short_when(club, session.starts_at)} \u2013 {_reminder_tail(membership, session)}"
    )
    context = {
        "club": club,
        "session": session,
        "days": days,
        "membership": membership,
        "user": membership.user if membership is not None else None,
        "subject": subject,
        "detail_rows": detail_rows,
    }

    return render_email("reminder", "session_reminder", context, club)


def build_cancelled(club, session, membership=None) -> tuple[str, str, str]:
    """Build the session cancelled email content.

    Args:
        club: Club instance.
        session: PlaySession instance.
        membership: Membership the email is addressed to (adds the unsubscribe link).

    Returns:
        Tuple of (subject, text, html).
    """
    local_start = to_club_local(club, session.starts_at)
    local_end = to_club_local(club, session.ends_at) if session.ends_at else None

    time_str = format_session_time(session.starts_at, club)
    if local_end:
        time_str = f"{time_str} - {format_session_time(session.ends_at, club)}"
    date_str = date_format(local_start, "l, j M Y")

    detail_rows = [
        {"label": "Date", "value": f"{date_str} at {time_str}"},
    ]
    if session.location:
        detail_rows.append({"label": "Location", "value": session.location})

    context = {
        "club": club,
        "session": session,
        "membership": membership,
        "user": membership.user if membership is not None else None,
        "local_start": local_start,
        "date_str": date_str,
        "local_end": local_end,
        "location": session.location,
        "subject": subject_line(
            club, f"{short_when(club, session.starts_at)} \u2013 session canceled"
        ),
        "detail_rows": detail_rows,
    }

    return render_email("cancel", "session_cancelled", context, club)


def build_back_on(club, session, membership=None) -> tuple[str, str, str]:
    """Build the session back on email content.

    Args:
        club: Club instance.
        session: PlaySession instance.
        membership: Membership the email is addressed to (adds the unsubscribe link).

    Returns:
        Tuple of (subject, text, html).
    """
    local_start = to_club_local(club, session.starts_at)
    local_end = to_club_local(club, session.ends_at) if session.ends_at else None

    time_str = format_session_time(session.starts_at, club)
    if local_end:
        time_str = f"{time_str} - {format_session_time(session.ends_at, club)}"
    date_str = date_format(local_start, "l, j M Y")

    detail_rows = [
        {"label": "Date", "value": f"{date_str} at {time_str}"},
    ]
    if session.location:
        detail_rows.append({"label": "Location", "value": session.location})

    context = {
        "club": club,
        "session": session,
        "membership": membership,
        "user": membership.user if membership is not None else None,
        "local_start": local_start,
        "date_str": date_str,
        "local_end": local_end,
        "location": session.location,
        "subject": subject_line(
            club, f"{short_when(club, session.starts_at)} \u2013 session is back on"
        ),
        "detail_rows": detail_rows,
    }

    return render_email("change", "session_back_on", context, club)


def build_changed(club, session, old_start, new_start, membership=None) -> tuple[str, str, str]:
    """Build the session changed email content.

    Args:
        club: Club instance.
        session: PlaySession instance.
        old_start: Old starts_at datetime (UTC).
        new_start: New starts_at datetime (UTC).
        membership: Membership the email is addressed to (adds the unsubscribe link).

    Returns:
        Tuple of (subject, text, html).
    """
    local_old_start = to_club_local(club, old_start)
    local_new_start = to_club_local(club, new_start)
    local_new_end = to_club_local(club, session.ends_at) if session.ends_at else None

    old_time_str = format_session_time(old_start, club)
    old_date_str = date_format(local_old_start, "l, j M Y")
    new_time_str = format_session_time(new_start, club)
    if local_new_end:
        new_time_str = f"{new_time_str} - {format_session_time(session.ends_at, club)}"
    new_date_str = date_format(local_new_start, "l, j M Y")

    detail_rows = [
        {"label": "Old date", "value": f"{old_date_str} at {old_time_str}"},
        {"label": "New date", "value": f"{new_date_str} at {new_time_str}"},
    ]
    if session.location:
        detail_rows.append({"label": "Location", "value": session.location})

    context = {
        "club": club,
        "session": session,
        "membership": membership,
        "user": membership.user if membership is not None else None,
        "local_old_start": local_old_start,
        "old_date_str": old_date_str,
        "new_date_str": new_date_str,
        "local_new_start": local_new_start,
        "local_new_end": local_new_end,
        "location": session.location,
        "subject": subject_line(club, f"session moved to {short_when(club, new_start)}"),
        "detail_rows": detail_rows,
    }

    return render_email("change", "session_changed", context, club)
