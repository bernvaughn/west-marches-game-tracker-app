"""Logic for the 'Last session' dashboard card.

Pure functions with no request or template code.
"""

from datetime import timedelta

from django.db.models import Exists, OuterRef, Q, Subquery
from django.urls import reverse

from core.request_memo import memo
from play_sessions.core import to_club_local
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from play_sessions.tables import table_recaps

MILESTONES = ((1, "First steps"), (5, "Regular"), (10, "Veteran"), (25, "Legend"))
NEW_DAYS = 7
STREAK_MIN = 2


def ended_sessions(club, now):
    """Return queryset of ended, non-cancelled sessions for a club.

    A session counts as ended when:
    - ends_at <= now, OR
    - ends_at is null AND starts_at <= now
    """
    return (
        PlaySession.objects.for_club(club)
        .filter(cancelled=False)
        .filter(Q(ends_at__lte=now) | Q(ends_at__isnull=True, starts_at__lte=now))
    )


def latest_ended_session(club, now):
    """Return the most recent ended session for a club, or None.

    Read once per request. ``now`` is not in the memo key: every caller in
    one request passes ``timezone.now()``.
    """
    return memo(
        ("latest_ended_session", club.pk),
        lambda: ended_sessions(club, now).order_by("-starts_at", "-id").first(),
    )


def last_played_subquery(character_ref="pk"):
    """Subquery for the latest start of a played, not cancelled session of a character.

    ``character_ref`` is the outer field that holds the character id.
    """
    return Subquery(
        SessionAttendance.objects.filter(
            character=OuterRef(character_ref), played=True, session__cancelled=False
        )
        .order_by("-session__starts_at")
        .values("session__starts_at")[:1]
    )


def played_sessions(character, now):
    """Return the character's attended sessions with played=True on ended sessions.

    Ordered by session starts_at, then id.
    """
    ended = ended_sessions(character.club_id, now).values_list("pk", flat=True)
    return (
        SessionAttendance.objects.filter(character=character, session__in=ended, played=True)
        .select_related("session")
        .order_by("session__starts_at", "session__id")
    )


def streak_stats(character, now, played=None):
    """Return (current_streak, best_streak) for a character.

    The current streak walks the ended, non-cancelled sessions from oldest to
    newest and counts how many in a row the character played. A missed ended
    session (attendance taken and played=False) resets the run to 0.
    Sessions where attendance has not been taken (no SessionAttendance rows)
    are skipped entirely and do not break the streak.
    Cancelled sessions are excluded entirely and never break the streak.
    Best is the longest run over all history.

    ``played`` is an optional set of session ids the character played on
    ended sessions. ``build`` passes it to skip one query.
    """
    if character is None:
        return 0, 0

    ended = ended_sessions(character.club_id, now).annotate(
        attendance_taken=Exists(SessionAttendance.objects.filter(session=OuterRef("pk")))
    )
    ended_rows = list(ended.order_by("starts_at", "id").values_list("pk", "attendance_taken"))
    attendance_taken_session_ids = {pk for pk, taken in ended_rows if taken}
    session_ids = [pk for pk, _ in ended_rows]

    if played is None:
        played = set(
            SessionAttendance.objects.filter(
                character=character, session__in=ended, played=True
            ).values_list("session_id", flat=True)
        )

    current = 0
    best = 0
    run = 0
    for session_id in session_ids:
        # Skip sessions where attendance has not been taken
        if session_id not in attendance_taken_session_ids:
            continue
        if session_id in played:
            run += 1
            best = max(best, run)
        else:
            run = 0
    current = run
    return current, best


def reached_at(session):
    """Return the datetime when the session is considered reached.

    Uses ends_at if present, otherwise starts_at.
    """
    return session.ends_at or session.starts_at


def build(club, membership, character, now):
    """Build context for the last session dashboard card.

    Returns None when no session has ended.
    """
    session = latest_ended_session(club, now)
    if session is None:
        return None

    # One query for the session's attendance rows. Order by pk so the
    # fallback picks the same row as before.
    attendance = list(
        SessionAttendance.objects.filter(session=session).select_related("character").order_by("pk")
    )
    attendance_pending = not attendance

    member_pk = membership.pk if membership is not None else None
    member_played = [a for a in attendance if a.played and a.character.owner_id == member_pk]

    # Prefer the selected character if they played
    played_row = None
    if character:
        for a in member_played:
            if a.character_id == character.pk:
                played_row = a
                break
    if played_row is None and member_played:
        # Fall back to any character the member played
        played_row = member_played[0]
    played_as = played_row.character.name if played_row else None

    # A GM can also play at another table. Only a played seat counts toward milestones.
    ran_table = None
    if membership is not None and not attendance_pending:
        table = session.tables.filter(gm_id=membership.user_id).select_related("gm").first()
        if table:
            ran_table = table.label

    no_show = (
        membership is not None
        and played_as is None
        and ran_table is None
        and not attendance_pending
        and PlayerRSVP.objects.filter(
            session=session, member=membership, answer=PlayerRSVP.Answer.YES
        ).exists()
    )

    # The player's own table first. A seat with no table is the Club table.
    recaps = table_recaps(session)
    for entry in recaps:
        entry["is_own"] = played_row is not None and (
            entry["table_id"] == played_row.table_id
            or (played_row.table_id is None and entry["is_default"])
        )
    recaps.sort(key=lambda entry: not entry["is_own"])

    played_list = list(played_sessions(character, now)) if character else []
    tally = len(played_list)

    # Streak: consecutive played sessions counting back from the newest ended one
    if character:
        current_streak, best_streak = streak_stats(
            character, now, {a.session_id for a in played_list}
        )
    else:
        current_streak, best_streak = 0, 0

    streak = current_streak if current_streak >= STREAK_MIN else 0
    streak_is_best = current_streak >= STREAK_MIN and current_streak == best_streak

    # Milestones
    milestones = []
    for count, label in MILESTONES:
        earned = tally >= count
        is_new = False
        if earned and played_list:
            # The session that reached this milestone is the (count-1)th index
            milestone_session = played_list[count - 1]
            reached = reached_at(milestone_session.session)
            if now - reached <= timedelta(days=NEW_DAYS):
                is_new = True
        milestones.append(
            {
                "count": count,
                "label": label,
                "earned": earned,
                "is_new": is_new,
            }
        )

    # Next milestone
    next_milestone = None
    for count, label in MILESTONES:
        if tally < count:
            next_milestone = {"label": label, "remaining": count - tally}
            break

    # Session detail URL
    detail_url = reverse(
        "play_sessions:session_detail",
        kwargs={"club_slug": club.slug, "pk": session.pk},
    )

    return {
        "session": {
            "title": session.title,
            "local_start": to_club_local(club, session.starts_at) if session.starts_at else None,
            "detail_url": detail_url,
            "recap": session.recap,
            "recaps": recaps,
        },
        "played_as": played_as,
        "ran_table": ran_table,
        "attendance_pending": attendance_pending,
        "no_show": no_show,
        "tally": tally,
        "milestones": milestones,
        "next_milestone": next_milestone,
        "streak": streak,
        "streak_is_best": streak_is_best,
    }
