"""Session desk data builder for GM and club admin club home."""

from __future__ import annotations

from django.urls import reverse
from django.utils import timezone

from accounts import approvals
from accounts.features import feature_enabled
from accounts.permissions import is_club_admin, is_game_master
from core.request_memo import memo
from player_characters.selection import own_characters


def _is_gm_or_admin(request):
    return is_game_master(request.user, request.club) or is_club_admin(request.user, request.club)


def _has_open_table(session):
    from play_sessions.tables import DONE, is_idle_default, table_state, tables_for

    all_tables = list(tables_for(session))
    return any(
        table_state(table) != DONE for table in all_tables if not is_idle_default(table, all_tables)
    )


def session_day_session(club, now, sessions=None):
    """Return today's session, else the latest recent ended session with an open table.

    Today is read in the club's time zone. The fallback uses the 14-day rule of
    ``hooks_wrapup.wrapup_session``. ``sessions`` limits the candidates.
    """
    from django.db.models import Q
    from django.db.models.functions import Coalesce

    from play_sessions.core import club_zone
    from play_sessions.models import PlaySession

    zone = club_zone(club)
    today = now.astimezone(zone).date()
    candidates = PlaySession.objects.for_club(club).filter(cancelled=False)
    if sessions is not None:
        candidates = candidates.filter(pk__in=[s.pk for s in sessions])
    window = timezone.timedelta(days=1)
    nearby = candidates.filter(starts_at__gte=now - window * 2, starts_at__lte=now + window * 2)
    for session in nearby.order_by("starts_at", "id"):
        if session.starts_at.astimezone(zone).date() == today:
            return session
    cutoff = now - timezone.timedelta(days=14)
    ended = (
        candidates.annotate(effective_end=Coalesce("ends_at", "starts_at"))
        .filter(Q(effective_end__lte=now) & Q(effective_end__gte=cutoff))
        .order_by("-effective_end", "-id")
    )
    for session in ended:
        if _has_open_table(session):
            return session
    return None


def build_session_day(user, club, now, sessions=None):
    """Build the Session day card for one user, or None when there is nothing to show."""
    if not feature_enabled(club, "sessions"):
        return None
    session = session_day_session(club, now, sessions)
    if session is None:
        return None
    from play_sessions.table_access import can_finalize_table, state_label
    from play_sessions.tables import (
        DONE,
        WAITING,
        gm_line,
        my_table,
        pending_update,
        sent_back_update,
        shown_tables,
        table_characters,
        table_link,
        table_state,
    )

    session_url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    tables = shown_tables(user, session)
    mine_table = my_table(user, session)
    mine = None
    others = []
    for table in tables:
        state = table_state(table)
        review_url = None
        if state == WAITING and can_finalize_table(user, table):
            update = pending_update(table)
            if update is not None:
                review_url = reverse(
                    "play_sessions:table_update", args=[club.slug, session.pk, update.pk]
                )
        if mine_table is not None and table.pk == mine_table.pk:
            back = sent_back_update(table, user) if state != DONE else None
            steps = [
                ("Take attendance", "attendance", table_characters(table).exists()),
                ("Wrap up", "wrapup", state == DONE),
                ("Recap", "recap", bool(table.recap.strip())),
            ]
            mine = {
                "table": table,
                "state_label": state_label(user, table, state),
                "review_url": review_url,
                "steps": [
                    {
                        "label": label,
                        "url": table_link(name, table),
                        "done": done,
                        "sent_back": bool(back and name == "wrapup"),
                        "note": back.note if back and name == "wrapup" else "",
                    }
                    for label, name, done in steps
                ],
            }
        else:
            others.append(
                {
                    "label": table.label,
                    "gm_name": table.gm.display_name if table.gm else (gm_line(table) or ""),
                    "state_label": state_label(user, table, state),
                    "review_url": review_url,
                }
            )
    from play_sessions.core import can_manage_sessions

    seating_url = None
    if not session.cancelled and can_manage_sessions(user, club):
        if any(not table.is_default for table in tables):
            seating_url = reverse("play_sessions:seating", args=[club.slug, session.pk])
    return {
        "session": session,
        "session_url": session_url,
        "seating_url": seating_url,
        "mine": mine,
        "others": others,
        "add_table_url": session_url if mine is None else None,
    }


def memo_session_day(user, club, sessions=None, key=None):
    """Build the Session day card once per request."""
    return memo(
        ("session_day", club.pk, user.pk, key),
        lambda: build_session_day(user, club, timezone.now(), sessions),
    )


def build_session_desk(request):
    """Build session desk data for the club home.

    Returns None if the user is not a GM or club admin.
    Otherwise returns a dict with:
    - "waiting": list of Approval items (same as pending_approvals)
    - "show_after": True when the sessions feature is off or the club has a started,
      non-cancelled session; the After the session block shows only then
    - "after": list of (label, url) tuples for post-session actions
    - "after_tools": Map and Character slips tuples shown with the wrap-up checklist
    - "wrapup": wrap-up status dict or None (shared with the session page)
    - "wrapup_title": session title or None
    - "before": "before the next session" block dict or None
    - "dashboard_url": str or None (player dashboard URL if user owns a character)
    - "coming_up": up to 3 upcoming session dicts
    - "club": Club
    - "membership": Membership
    - "can_manage_sessions": bool
    - "wrapup_session": PlaySession or None (the session the wrap-up panel covers)
    """
    if not _is_gm_or_admin(request):
        return None

    club = request.club
    membership = request.membership
    waiting = approvals.pending_approvals(request)
    now = timezone.now()

    # Find the wrap-up session and its shared done-state status
    from play_sessions.hooks_wrapup import next_session_block, wrapup_session, wrapup_status

    wrapup_session_obj = wrapup_session(club, now)
    wrapup = wrapup_status(club, wrapup_session_obj) if wrapup_session_obj else None

    bulk_award_url = reverse("characters:bulk_award", args=[club.slug])
    downtime_url = reverse("downtime:points_award", args=[club.slug])
    if wrapup:
        bulk_award_url = wrapup["bulk_award_url"]
        downtime_url = wrapup["downtime_url"]

    after = [("Award loot to party", bulk_award_url)]
    if feature_enabled(club, "downtime"):
        after.append(("Downtime points", downtime_url))
    if feature_enabled(club, "map"):
        after.append(("Map", reverse("map:index", args=[club.slug])))
    after.append(("Character slips", reverse("characters:slips", args=[club.slug])))

    after_tools = []
    if feature_enabled(club, "map"):
        after_tools.append(("Map", reverse("map:index", args=[club.slug])))
    after_tools.append(("Character slips", reverse("characters:slips", args=[club.slug])))

    wrapup_title = wrapup_session_obj.title if wrapup_session_obj else None

    from play_sessions.models import PlaySession
    from play_sessions.upcoming import upcoming_sessions

    sessions_on = feature_enabled(club, "sessions")
    if not sessions_on:
        coming_up = []
        wrapup = None
        before = None
        show_after = True
    else:
        show_after = (
            PlaySession.objects.for_club(club).filter(cancelled=False, starts_at__lte=now).exists()
        )
        coming_up = upcoming_sessions(club, timezone.now(), membership, 3)["sessions"]
        before = next_session_block(club, now)
        # When shops are off, clear leaving_shops but keep the rest of before block
        if not feature_enabled(club, "shops") and before is not None:
            before = dict(before)
            before["leaving_shops"] = []

    dashboard_url = None
    if own_characters(request).exists():
        dashboard_url = reverse("accounts:player_dashboard", args=[club.slug])

    from play_sessions.core import can_manage_sessions

    return {
        "waiting": waiting,
        "show_after": show_after,
        "after": after,
        "after_tools": after_tools,
        "wrapup": wrapup,
        "wrapup_title": wrapup_title,
        "before": before,
        "dashboard_url": dashboard_url,
        "coming_up": coming_up,
        "club": club,
        "membership": membership,
        "can_manage_sessions": can_manage_sessions(request.user, club),
        "wrapup_session": wrapup_session_obj,
        "sessions_on": sessions_on,
        "session_day": build_session_day(request.user, club, now),
    }
