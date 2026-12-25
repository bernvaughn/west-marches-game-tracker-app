"""Downtime point payouts for session RSVPs."""

import logging

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.formats import date_format

from accounts.features import feature_enabled
from accounts.models import Club
from downtime.services import award
from player_characters.models import Character

from . import core
from .models import DEFAULT_RSVP_POINTS, PlayerRSVP, PlaySession, SessionRsvpAward, SessionSettings

logger = logging.getLogger(__name__)


def rsvp_points_for(club):
    settings = SessionSettings.objects.filter(club=club).first()
    return settings.rsvp_points if settings else DEFAULT_RSVP_POINTS


def payable_sessions(club, now):
    """Find sessions at the next start time, unless a session is still running."""
    sessions = PlaySession.objects.for_club(club).filter(cancelled=False)
    first_start = (
        sessions.filter(Q(ends_at__gt=now) | Q(ends_at__isnull=True, starts_at__gt=now))
        .order_by("starts_at", "pk")
        .values_list("starts_at", flat=True)
        .first()
    )
    if first_start is None or first_start <= now:
        return sessions.none()
    return sessions.filter(starts_at=first_start)


def _lock_club(club_id):
    # Serialize payouts, character catch-up and release of holds. Allow FK inserts
    # in concurrent transactions while the club's settings are locked for payout.
    return Club.objects.select_for_update(no_key=True).get(pk=club_id)


@transaction.atomic
def pay_due_rsvp_points(club, *, now=None):
    """Pay due answers. Return {member id: points paid now}; held points do not count."""
    club = _lock_club(club.pk)
    now = now if now is not None else timezone.now()
    points = rsvp_points_for(club)
    paid = {}
    if not points or club.archived_at or not feature_enabled(club, "sessions"):
        return paid

    rsvps = (
        PlayerRSVP.objects.select_for_update(of=("self",))
        .filter(
            session__in=payable_sessions(club, now),
            member__club=club,
            member__deactivated_at__isnull=True,
            points_paid_at__isnull=True,
        )
        .select_related("session", "member", "answered_by")
        .order_by("pk")
    )
    hold = not feature_enabled(club, "downtime")
    for rsvp in rsvps:
        characters = (
            Character.objects.for_club(club)
            .filter(owner_id=rsvp.member_id)
            .select_related("owner")
            .order_by("pk")
        )
        for character in characters:
            if core.character_is_active(character):
                if _pay_character(club, rsvp, character, points, hold=hold) and not hold:
                    paid[rsvp.member_id] = paid.get(rsvp.member_id, 0) + points
        rsvp.points_paid_at = now
        rsvp.save(update_fields=["points_paid_at"])
    return paid


def pay_all_due_rsvp_points(now=None):
    """Revisit answers as the schedule advances, with one transaction per club."""
    cutoff = now if now is not None else timezone.now()
    club_ids = PlayerRSVP.objects.filter(
        session__starts_at__gt=cutoff,
        session__cancelled=False,
        session__club__archived_at__isnull=True,
        points_paid_at__isnull=True,
        member__deactivated_at__isnull=True,
    ).values_list("session__club_id", flat=True)
    for club in Club.objects.filter(pk__in=club_ids):
        try:
            pay_due_rsvp_points(club, now=now)
        except Exception:
            logger.exception("RSVP payout failed for club %s", club.pk)


def _write_award(club, row, points, by=None):
    session = row.session
    local_date = core.to_club_local(club, session.starts_at).date()
    date_str = date_format(local_date, "DATE_FORMAT")
    award(
        characters=row.character,
        delta=points,
        note=f"RSVP award: answered for {session.title} on {date_str}",
        by=by,
        kind="award",
        source=f"play_session_rsvp:{session.pk}",
        club=club,
    )
    row.points += points
    row.held_points = None
    row.save(update_fields=["points", "held_points"])


def _pay_character(club, rsvp, character, points, *, hold):
    row, created = SessionRsvpAward.objects.get_or_create(
        session=rsvp.session,
        character=character,
        defaults={"held_points": points if hold else None},
    )
    if created and not hold:
        _write_award(club, row, points, rsvp.answered_by)
        return True
    return False


@transaction.atomic
def pay_held_rsvp_points(club):
    club = _lock_club(club.pk)
    if not feature_enabled(club, "downtime"):
        return

    held_rows = (
        SessionRsvpAward.objects.for_club(club)
        .filter(held_points__isnull=False)
        .select_related("session", "character")
        .order_by("pk")
    )
    for row in held_rows:
        _write_award(club, row, row.held_points - row.points)


def on_feature_toggled(sender, club, key, enabled, **kwargs):
    if key == "downtime" and enabled:
        pay_held_rsvp_points(club)


def on_character_created(sender, instance, created, raw, **kwargs):
    if not created or raw or not instance.owner_id or not core.character_is_active(instance):
        return

    with transaction.atomic():
        club = _lock_club(instance.club_id)
        rsvps = list(
            PlayerRSVP.objects.for_club(club)
            .filter(
                member_id=instance.owner_id,
                points_paid_at__isnull=False,
                session__cancelled=False,
                session__starts_at__gt=timezone.now(),
            )
            .select_related("session", "answered_by")
            .order_by("pk")
        )
        if not rsvps:
            return
        points = rsvp_points_for(club)
        if points:
            hold = not feature_enabled(club, "downtime")
            for rsvp in rsvps:
                _pay_character(club, rsvp, instance, points, hold=hold)
