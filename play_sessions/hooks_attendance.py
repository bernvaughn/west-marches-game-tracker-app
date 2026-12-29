"""Hooks for attendance feature (P5, P6, P14, P15).

Registers the "Who is coming" session section (players only: managers see the
single "Answers" card on the RSVP section instead) and provides the manager
card context shared with that card.
"""

from django.db.models import Exists, OuterRef
from django.urls import reverse
from django.utils import timezone

from accounts.names import person_name

from . import core
from .models import AttendanceHint, PlayerRSVP, SessionAttendance, SessionTable
from .services_attendance import who_is_coming


def _attendance_complete(session):
    return (
        not session.cancelled
        and (session.ends_at or session.starts_at) <= timezone.now()
        and session.attendance.exists()
    )


def ran_tables(session):
    """Name the hosts of confirmed tables, including guest GMs."""
    if not _attendance_complete(session):
        return []
    tables = session.tables.filter(gm__isnull=False).select_related("gm")
    return [f"{person_name(table.gm)} ({table.label})" for table in tables]


def no_shows(session):
    """Members who said Yes but neither played nor ran a table."""
    if not _attendance_complete(session):
        return []
    hosted = SessionTable.objects.filter(session=session, gm_id=OuterRef("member__user_id"))
    played = SessionAttendance.objects.filter(
        session=session, played=True, character__owner=OuterRef("member")
    )
    rsvps = (
        PlayerRSVP.objects.filter(session=session, answer=PlayerRSVP.Answer.YES)
        .filter(~Exists(played), ~Exists(hosted))
        .select_related("member__user")
    )
    members = [r.member for r in rsvps]
    members.sort(key=lambda m: (m.user.display_name or str(m.user)).lower())
    return members


def manager_card_context(request, session):
    """Extra context for the manager "Answers" card on the RSVP section.

    Returns attendance_url, session_started, attendance_confirmed, can_bring,
    hinted_pks, membership and played_names.
    """
    club = request.club
    membership = getattr(request, "membership", None)
    session_started = session.starts_at <= timezone.now()
    attendance_confirmed = session.attendance.exists()
    played_names = [
        a.character.name
        for a in SessionAttendance.objects.filter(session=session, played=True)
        .select_related("character")
        .order_by("character__name")
    ]
    return {
        "attendance_url": reverse(
            "play_sessions:attendance",
            kwargs={"club_slug": club.slug, "pk": session.pk},
        ),
        "session_started": session_started,
        "attendance_confirmed": attendance_confirmed,
        "can_bring": session_started and not attendance_confirmed,
        "hinted_pks": list(
            AttendanceHint.objects.filter(session=session).values_list("character_id", flat=True)
        ),
        "membership": membership,
        "played_names": played_names,
        "ran_tables": ran_tables(session),
        "no_shows": no_shows(session),
    }


def _who_is_coming_context(request, session):
    """Context function for the "Who is coming" section (players only)."""
    data = who_is_coming(session)
    data["is_staff"] = core.can_manage_sessions(request.user, session.club)
    membership = getattr(request, "membership", None)
    session_started = session.starts_at <= timezone.now()
    attendance_confirmed = session.attendance.exists()
    return {
        "groups": data["groups"],
        "unanswered": data["unanswered"],
        "hinted_pks": data["hinted_pks"],
        "membership": membership,
        "session_started": session_started,
        "attendance_confirmed": attendance_confirmed,
        "can_bring": session_started and not attendance_confirmed,
        "played_names": [
            a.character.name
            for a in SessionAttendance.objects.filter(session=session, played=True)
            .select_related("character")
            .order_by("character__name")
        ],
        "ran_tables": ran_tables(session),
        "no_shows": no_shows(session),
    }


def register():
    """Register the "Who is coming" session section.

    Hidden for managers: they use the "Answers" card on the RSVP section
    instead. Players keep this section unchanged.
    """
    core.register_session_section(
        "who_is_coming",
        20,
        "play_sessions/_who_is_coming.html",
        _who_is_coming_context,
        visible_fn=lambda request, session: (
            not core.can_manage_sessions(request.user, request.club)
        ),
    )
