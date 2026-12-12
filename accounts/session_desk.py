"""Session desk data builder for GM and club admin club home."""

from __future__ import annotations

from django.urls import reverse
from django.utils import timezone

from accounts import approvals
from accounts.features import feature_enabled
from accounts.permissions import is_club_admin, is_game_master
from player_characters.selection import own_characters


def _is_gm_or_admin(request):
    return is_game_master(request.user, request.club) or is_club_admin(request.user, request.club)


def build_session_desk(request):
    """Build session desk data for the club home.

    Returns None if the user is not a GM or club admin.
    Otherwise returns a dict with:
    - "waiting": list of Approval items (same as pending_approvals)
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

    after = [("Award Loot to Party", bulk_award_url)]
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

    from play_sessions.upcoming import upcoming_sessions

    sessions_on = feature_enabled(club, "sessions")
    if not sessions_on:
        coming_up = []
        wrapup = None
        before = None
    else:
        coming_up = upcoming_sessions(club, timezone.now(), membership, 3)["sessions"]
        before = next_session_block(club, now)
        # When shops are off, clear leaving_shops but keep the rest of before block
        if not feature_enabled(club, "shops") and before is not None:
            before = dict(before)
            before["leaving_shops"] = []

    # When downtime is off, filter out the points row from wrapup
    if wrapup is not None and not feature_enabled(club, "downtime"):
        wrapup = dict(wrapup)
        wrapup["rows"] = [row for row in wrapup["rows"] if row.get("key") != "points"]

    dashboard_url = None
    if own_characters(request).exists():
        dashboard_url = reverse("accounts:player_dashboard", args=[club.slug])

    from play_sessions.core import can_manage_sessions

    return {
        "waiting": waiting,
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
    }
