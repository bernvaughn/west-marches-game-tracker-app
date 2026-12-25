"""Builders for session reminder, cancel, and change emails (E5)."""

from dataclasses import dataclass
from datetime import datetime

from django.urls import reverse
from django.utils.formats import date_format

from mail.builders import base_context, render_email, subject_line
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


def build_reminder(
    club, session, days: int, membership=None, variant: str = "ask", counts: dict | None = None
) -> tuple[str, str, str]:
    """Build the session reminder email content.

    Args:
        club: Club instance.
        session: PlaySession instance.
        days: Number of days before the session.
        membership: Membership the reminder is addressed to (player-level email).
        variant: "ask" (default), "host" (answer counts, no buttons) or "note" (short note).
        counts: answers of players (yes, maybe, no, none); used by the host version.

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

    when_short = short_when(club, session.starts_at)
    host_lines: list[str] = []
    page_url = ""
    if variant == "host":
        counts = counts or {}
        yes, maybe, no, none = (counts.get(k, 0) for k in ("yes", "maybe", "no", "none"))
        answered = yes + maybe + no
        tail = f"{answered} of {answered + none} players answered"
        host_lines = [
            f"Players answered: {answered} of {answered + none}",
            f"Yes: {yes}",
            f"Maybe: {maybe}",
            f"No: {no}",
            f"Not answered: {none}",
        ]
        page_url = base_context(club, "reminder")["site_url"] + reverse(
            "play_sessions:session_detail", args=[club.slug, session.pk]
        )
    elif variant == "note":
        weekday = date_format(local_start, "l")
        subject = subject_line(club, f"See you {weekday}: {session.title}")
        host_lines = ["You answered Yes. We look forward to seeing you."]
    else:
        tail = _reminder_tail(membership, session)
    if variant != "note":
        subject = subject_line(club, f"{when_short} \u2013 {tail}")
    context = {
        "club": club,
        "session": session,
        "days": days,
        "membership": membership,
        "user": membership.user if membership is not None else None,
        "subject": subject,
        "detail_rows": detail_rows,
        "variant": variant,
        "intro_lines": host_lines,
        "page_url": page_url,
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


@dataclass(frozen=True)
class OldSession:
    """The start, end and location a session had before an edit."""

    starts_at: datetime
    ends_at: datetime | None
    location: str


def _day_and_time(club, moment) -> str:
    local = to_club_local(club, moment)
    return f"{date_format(local, 'l, j M Y')} at {format_session_time(moment, club)}"


def _end_text(club, moment, start) -> str:
    """Return an end time, with its date when the day differs from the start."""
    clock = format_session_time(moment, club)
    if to_club_local(club, moment).date() == to_club_local(club, start).date():
        return clock
    return _day_and_time(club, moment)


def change_lines(club, session, old) -> list[str]:
    """Return one sentence for each change of start, end and location."""
    lines = []
    if session.starts_at != old.starts_at:
        lines.append(
            f"Start changed from {_day_and_time(club, old.starts_at)} "
            f"to {_day_and_time(club, session.starts_at)}."
        )
    if session.ends_at != old.ends_at:
        if old.ends_at is None:
            lines.append(f"End time added: {_end_text(club, session.ends_at, session.starts_at)}.")
        elif session.ends_at is None:
            lines.append("End time removed.")
        else:
            lines.append(
                f"End changed from {_end_text(club, old.ends_at, old.starts_at)} "
                f"to {_end_text(club, session.ends_at, session.starts_at)}."
            )
    old_location = (old.location or "").strip()
    new_location = (session.location or "").strip()
    if old_location != new_location:
        if not old_location:
            lines.append(f"Location added: {new_location}.")
        elif not new_location:
            lines.append(f"Location removed (was {old_location}).")
        else:
            lines.append(f"Location changed from {old_location} to {new_location}.")
    return lines


def build_changed(club, session, old, membership=None) -> tuple[str, str, str]:
    """Build the session changed email content.

    Args:
        club: Club instance.
        session: PlaySession instance, as it is now.
        old: OldSession with the start, end and location before the edit.
        membership: Membership the email is addressed to (adds the unsubscribe link).

    Returns:
        Tuple of (subject, text, html).
    """
    local_start = to_club_local(club, session.starts_at)
    time_str = format_session_time(session.starts_at, club)
    if session.ends_at:
        time_str = f"{time_str} - {format_session_time(session.ends_at, club)}"
    date_str = date_format(local_start, "l, j M Y")

    detail_rows = [
        {"label": "Session", "value": session.title},
        {"label": "Date", "value": f"{date_str} at {time_str}"},
    ]
    if session.location:
        detail_rows.append({"label": "Location", "value": session.location})

    if session.starts_at != old.starts_at:
        summary = f"session moved to {short_when(club, session.starts_at)}"
    else:
        summary = "session changed"

    context = {
        "club": club,
        "session": session,
        "membership": membership,
        "user": membership.user if membership is not None else None,
        "changes": change_lines(club, session, old),
        "subject": subject_line(club, summary),
        "detail_rows": detail_rows,
    }

    return render_email("change", "session_changed", context, club)
