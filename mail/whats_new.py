"""Job that sends one what's-new email a set number of days after a played session."""

from datetime import datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from accounts.features import clubs_with_feature
from accounts.models import Membership
from core.whats_new import collect, local_day
from mail.builders_whats_new import build_whats_new
from mail.jobs import register_job
from mail.models import ClubMailSettings, EmailMessage, EmailPreference, NoticeSent
from mail.reminders import _is_opted_out, _is_suppressed
from mail.service import queue_email
from play_sessions.core import from_club_local, to_club_local
from play_sessions.models import PlaySession

DUE_HOUR = 9
SOON_DAYS = 2


def send_whats_new(now=None) -> None:
    """Send the what's-new email for each club's latest played session once it is due."""
    now = now or timezone.now()
    days_by_club = dict(
        ClubMailSettings.objects.filter(whats_new_days__isnull=False).values_list(
            "club_id", "whats_new_days"
        )
    )
    if not days_by_club:
        return
    for club in clubs_with_feature("sessions"):
        days = days_by_club.get(club.pk)
        if days is None:
            continue
        session = _latest_played(club, now)
        if session is None:
            continue
        day = to_club_local(club, session.starts_at).date() + timedelta(days=days)
        due = from_club_local(club, datetime.combine(day, time(DUE_HOUR)))
        if now < due or _later_session_soon(club, session, now):
            continue
        _send_for_session(club, session, now)


def _latest_played(club, now):
    """The newest started, not cancelled session that was played."""
    played = Q(wrapups__isnull=False, wrapups__undone_at__isnull=True) | Q(attendance__played=True)
    return (
        PlaySession.objects.filter(club=club, cancelled=False, starts_at__lte=now)
        .filter(played)
        .distinct()
        .order_by("-starts_at")
        .first()
    )


def _later_session_soon(club, session, now) -> bool:
    return PlaySession.objects.filter(
        club=club,
        cancelled=False,
        starts_at__gt=session.starts_at,
        starts_at__lte=now + timedelta(days=SOON_DAYS),
    ).exists()


def _send_for_session(club, session, now) -> None:
    today = to_club_local(club, now).date()
    key = str(session.pk)
    found_by_day = {}
    memberships = Membership.objects.current().filter(
        club=club, user__email_unconfirmed_since__isnull=True
    )
    for membership in memberships.select_related("user"):
        user = membership.user
        if NoticeSent.objects.filter(kind=NoticeSent.Kind.DIGEST, key=key, user=user).exists():
            continue
        if _is_opted_out(membership, EmailPreference.Kind.DIGEST) or _is_suppressed(user.email):
            continue
        since = local_day(club, membership.last_seen or membership.created)
        if since not in found_by_day:
            found_by_day[since] = collect(club, since=since, today=today)
        found = found_by_day[since]
        if not found["new"] and not found["ending"]:
            continue
        subject, text, html = build_whats_new(club, membership, found)
        result = queue_email(
            kind=EmailMessage.Kind.DIGEST,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )
        if result.status == "queued" and result.message:
            NoticeSent.objects.create(kind=NoticeSent.Kind.DIGEST, key=key, user=user)


register_job("send_whats_new", send_whats_new)
