"""Signal receiver for attendance awards."""

import logging

from django.contrib import messages
from django.db import transaction
from django.urls import reverse
from django.utils.formats import date_format

from accounts.features import feature_enabled
from downtime.services import InsufficientPoints
from downtime.services import award as downtime_award
from play_sessions import core
from play_sessions.models import PlaySession, SessionAttendance, SessionAward, SessionSettings

logger = logging.getLogger(__name__)


def apply_attendance_awards(sender, session, characters, by, request=None, **kwargs):
    """Apply downtime point awards based on attendance.

    Args:
        sender: Signal sender.
        session: PlaySession instance.
        characters: List of Character instances whose attendance was saved.
        by: User who confirmed attendance.
        request: Optional HttpRequest for messages framework.

    Returns:
        List of notice strings (warnings for the GM).
    """
    notices = []

    # Get award_points from SessionSettings
    settings_obj = SessionSettings.objects.filter(club=session.club).first()
    award_points = settings_obj.award_points if settings_obj else 0

    if award_points == 0:
        return notices

    # Load played flags from SessionAttendance
    attendance_qs = SessionAttendance.objects.filter(session=session).select_related("character")
    played_map = {att.character_id: att.played for att in attendance_qs}

    # Deduplicate characters by pk
    unique_characters = {}
    for char in characters:
        unique_characters.setdefault(char.pk, char)

    total_held = 0
    for character in unique_characters.values():
        total_held += _sync_character(
            session, character, award_points, played_map, by, request, notices
        )

    # Downtime is off: the held points will be paid when it comes back on.
    if total_held:
        notices.append(f"Downtime is off. {total_held} points will be paid when it is back on.")

    return notices


def _sync_character(session, character, award_points, played_map, by, request, notices):
    """Sync a single character's award based on attendance.

    Returns the points held for later catch-up (0 when nothing is held).
    """
    played = played_map.get(character.pk, False)
    wanted = award_points if played else 0

    # Downtime off: record the target and pay nothing. The catch-up receiver
    # pays the hold when downtime is switched back on.
    if not feature_enabled(session.club, "downtime"):
        with transaction.atomic():
            award_row, _ = SessionAward.objects.select_for_update().get_or_create(
                session=session,
                character=character,
                defaults={"points": 0},
            )
            award_row.held_points = wanted
            award_row.save(update_fields=["held_points"])
        return wanted

    with transaction.atomic():
        award_row, _ = SessionAward.objects.select_for_update().get_or_create(
            session=session,
            character=character,
            defaults={"points": 0},
        )

        delta = wanted - award_row.points
        if delta == 0:
            return 0  # Second confirmation awards nothing

        # Use a savepoint for the award operation
        try:
            with transaction.atomic():
                _apply_award_delta(session, character, delta, award_row, by)
        except InsufficientPoints as e:
            # Savepoint rolled back, SessionAward unchanged
            notice = str(e)
            notices.append(notice)
            logger.warning(notice)
            if request:
                messages.warning(request, notice)
        return 0


def _apply_award_delta(session, character, delta, award_row, by):
    """Apply the delta through downtime award service and update SessionAward."""
    # Determine note based on delta sign - use house date format
    local_date = core.to_club_local(session.club, session.starts_at).date()
    date_str = date_format(local_date, "DATE_FORMAT")
    if delta > 0:
        note = f"Attended {session.title} on {date_str}"
    else:
        note = f"Removed: Attended {session.title} on {date_str}"

    source = f"play_session:{session.pk}"

    downtime_award(
        characters=character,
        delta=delta,
        note=note,
        by=by,
        kind="award",
        source=source,
        club=session.club,
    )

    award_row.points = award_row.points + delta
    award_row.save()


def pay_held_attendance_points(club, by=None):
    """Pay held attendance points for a club when downtime comes back on.

    For each SessionAward with a hold, pay the difference between the held
    target and what was already paid, then clear the hold. Idempotent: a second
    run finds nothing held. On InsufficientPoints the hold is left in place and
    the failure is logged.
    """
    with transaction.atomic():
        held_rows = (
            SessionAward.objects.for_club(club)
            .exclude(held_points__isnull=True)
            .select_for_update()
            .order_by("pk")
        )
        for row in held_rows:
            delta = row.held_points - row.points
            if not delta:
                row.held_points = None
                row.save(update_fields=["held_points"])
                continue
            try:
                _apply_award_delta(row.session, row.character, delta, row, by)
            except InsufficientPoints as e:
                # Leave the hold in place; try again next time.
                logger.warning("Held attendance payout failed for %s: %s", row, e)
                continue
            row.held_points = None
            row.save(update_fields=["held_points"])


def on_feature_toggled(sender, club, key, enabled, **kwargs):
    """Receiver: pay held attendance points when downtime is switched back on."""
    if key != "downtime" or not enabled:
        return
    pay_held_attendance_points(club)


def session_return_url(request, club):
    """Return the session detail URL if ?session=<id> is valid for this club.

    Parses request.GET["session"] as int, looks up PlaySession.objects.for_club(club),
    returns the play_sessions:session_detail URL or None. A bad id or another
    club's id returns None, so behaviour is unchanged.
    """
    session_param = request.GET.get("session")
    if not session_param:
        return None
    try:
        session_id = int(session_param)
    except (TypeError, ValueError):
        return None
    session = PlaySession.objects.for_club(club).filter(pk=session_id).first()
    if not session:
        return None
    return reverse("play_sessions:session_detail", args=[club.slug, session.pk])
