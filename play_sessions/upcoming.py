"""Shared upcoming-sessions query.

Every screen that lists upcoming sessions uses this single query so they
cannot disagree about what counts as "upcoming".

``now`` must be an aware datetime (normally UTC). The club-local day of
"now" decides start-of-today in the club time zone.
"""

from datetime import datetime, time

from django.db.models import Count, OuterRef, Q, Subquery
from django.urls import reverse

from core.request_memo import memo

from . import core
from .models import PlayerRSVP, PlaySession


def _when_text(delta_days: int) -> str:
    """Club-local calendar day wording for the next session."""
    if delta_days <= 0:
        return "today"
    if delta_days == 1:
        return "tomorrow"
    if delta_days < 14:
        return f"in {delta_days} days"
    return f"in {delta_days // 7} weeks"


def _row(club, zone, session, now, my_answer, *, is_next, when_text):
    """Build one session row dict. Shared so the lists cannot drift."""
    cancelled = session.cancelled
    return {
        "id": session.pk,
        "title": session.title,
        "location": session.location,
        "local_start": core.to_club_local(club, session.starts_at),
        "zone_label": zone.key,
        "yes_count": session.yes_count,
        "my_answer": my_answer,
        "cancelled": cancelled,
        "cancel_reason": session.cancel_reason if cancelled else "",
        "can_rsvp": not cancelled and session.starts_at > now,
        "detail_url": reverse("play_sessions:session_detail", args=[club.slug, session.pk]),
        "is_next": is_next,
        "when_text": when_text,
    }


def next_open_session(club, now, membership):
    """Return the first session that is not cancelled and has not started, or None.

    Unlike :func:`upcoming_sessions`, a session that already started is
    skipped, so the row can always take an answer.
    """
    zone = core.club_zone(club)
    qs = PlaySession.objects.for_club(club)
    if membership is not None:
        qs = qs.annotate(
            my_rsvp_answer=Subquery(
                PlayerRSVP.objects.filter(session=OuterRef("pk"), member=membership).values(
                    "answer"
                )[:1]
            )
        )
    session = (
        qs.filter(cancelled=False, starts_at__gt=now)
        .annotate(
            yes_count=Count(
                "player_rsvps",
                filter=Q(
                    player_rsvps__answer="yes",
                    player_rsvps__member__deactivated_at__isnull=True,
                ),
            )
        )
        .order_by("starts_at", "id")
        .first()
    )
    if session is None:
        return None
    today = core.to_club_local(club, now).date()
    local_day = core.to_club_local(club, session.starts_at).date()
    return _row(
        club,
        zone,
        session,
        now,
        getattr(session, "my_rsvp_answer", None) or "none",
        is_next=True,
        when_text=_when_text(max(0, (local_day - today).days)),
    )


def upcoming_sessions(club, now, membership, limit):
    """Return the club's upcoming sessions, read once per request.

    ``now`` is not in the memo key: every caller in one request passes
    ``timezone.now()``. Callers must not change the returned value.
    """
    key = (
        "upcoming_sessions",
        club.pk,
        membership.pk if membership is not None else None,
        limit,
    )
    return memo(key, lambda: _upcoming_sessions(club, now, membership, limit))


def _upcoming_sessions(club, now, membership, limit):
    """Return the club's upcoming sessions plus ``first_month``.

    "Upcoming" means the session's club-local day is today or later, where
    today is computed in the club time zone via :func:`core.club_zone` and
    :func:`core.from_club_local`. A session counts while
    ``starts_at >= start_of_today`` OR ``ends_at >= start_of_today``, so a
    7 PM session stays listed through the local evening and a session that
    ends after midnight counts through the day it ends.

    Cancelled sessions are included. Results are ordered by ``starts_at``
    then id and ``limit`` applies to the whole list.

    ``yes_count`` is annotated from ``player_rsvps`` (answer "yes") and the
    member's own answer is a subquery annotation on the same query.

    Returns ``{"sessions": [...], "first_month": (year, month) | None}``.
    Each session dict holds id, title, local_start, zone_label, gm_name,
    yes_count, my_answer, cancelled, can_rsvp, detail_url, is_next,
    when_text. ``can_rsvp`` is true only for non-cancelled sessions that
    have not started yet (``starts_at > now``).
    """
    zone = core.club_zone(club)
    now_local = core.to_club_local(club, now)
    today = now_local.date()
    start_of_today_utc = core.from_club_local(club, datetime.combine(today, time.min))

    my_answer_sq = (
        Subquery(
            PlayerRSVP.objects.filter(session=OuterRef("pk"), member=membership).values("answer")[
                :1
            ]
        )
        if membership is not None
        else None
    )
    qs = PlaySession.objects.for_club(club)
    if my_answer_sq is not None:
        qs = qs.annotate(my_rsvp_answer=my_answer_sq)
    qs = (
        qs.filter(Q(starts_at__gte=start_of_today_utc) | Q(ends_at__gte=start_of_today_utc))
        .annotate(
            yes_count=Count(
                "player_rsvps",
                filter=Q(
                    player_rsvps__answer="yes",
                    player_rsvps__member__deactivated_at__isnull=True,
                ),
            )
        )
        .order_by("starts_at", "id")
    )
    if limit is not None:
        qs = qs[:limit]
    sessions = list(qs)

    rows = []
    next_seen = False
    for session in sessions:
        cancelled = session.cancelled
        local_start = core.to_club_local(club, session.starts_at)
        if cancelled:
            my_answer = None
            is_next = False
            when_text = None
        else:
            my_answer = getattr(session, "my_rsvp_answer", None) or "none"
            if not next_seen:
                next_seen = True
                is_next = True
                delta_days = max(0, (local_start.date() - today).days)
                when_text = _when_text(delta_days)
            else:
                is_next = False
                when_text = None
        rows.append(_row(club, zone, session, now, my_answer, is_next=is_next, when_text=when_text))

    first_month = None
    if rows:
        first_local = rows[0]["local_start"]
        first_month = (first_local.year, first_local.month)

    return {"sessions": rows, "first_month": first_month}
