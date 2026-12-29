"""Hooks for wrap-up feature (P21).

Provides a helper to find the latest ended session, the shared wrap-up
done-state logic, and registers the "Wrap up" session section for managers.
"""

from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone

from accounts.features import feature_enabled
from downtime.models import DowntimePointEntry
from ledger.models import LedgerEntry
from newsletter.access import newsletter_available
from newsletter.models import NewsletterIssue

from . import core, tables
from .models import PlaySession


def wrapup_session(club, now):
    """Return the most recent non-cancelled session that has ended, within 14 days.

    Effective end = Coalesce(ends_at, starts_at). A session with no end time
    counts as ended once it starts.

    Args:
        club: The club to search in.
        now: The reference time (typically timezone.now()).

    Returns:
        PlaySession or None.
    """
    cutoff = now - timezone.timedelta(days=14)
    return (
        PlaySession.objects.for_club(club)
        .filter(cancelled=False)
        .annotate(effective_end=Coalesce("ends_at", "starts_at"))
        .filter(effective_end__lte=now, effective_end__gte=cutoff)
        .order_by("-effective_end", "-id")
        .first()
    )


def _table_progress(session):
    """Only active wrap-ups count. A guest proposal still needs approval."""
    rows = list(session.tables.all())
    named = any(not table.is_default for table in rows)
    # Older seats and wrap-ups with no table belong to the club table.
    default_id = next((t.pk for t in rows if t.is_default), None)
    played = session.attendance.filter(played=True).values_list("table_id", flat=True)
    active = session.wrapups.filter(undone_at__isnull=True).values_list("table_id", flat=True)
    seated = {pk or default_id for pk in played}
    finished = {pk or default_id for pk in active}
    open_ids = seated - finished
    remaining = [t for t in rows if t.pk in open_ids]
    if named and None in open_ids:
        remaining.insert(0, tables.default_table(session))
    wrapped = seated <= finished if seated else bool(finished)
    return named, wrapped, len(seated), remaining


def wrapup_status(club, session):
    """Return the wrap-up done-state rows and links for a session.

    Pure of request: takes club and session only, so the session page and
    the club-home desk both call it and show identical done states.

    Returns:
        dict with rows (attendance, recap, loot, newsletter, points),
        done_count, total, all_done, wrapped, downtime_url, bulk_award_url,
        attendance_url, recap_edit_url. Every row has done True or False, and
        only rows that are not optional count. The newsletter row is optional and
        appears only when the feature is available and the club has published an
        issue. It never counts toward done_count, total or all_done.
        The points row appears only when
        downtime is on.
        Points is done when a wrap-up is active or attendance points were given.
        Named tables drive loot and XP by their active wrap-ups. Otherwise
        a tracked session uses reward states, with a saved wrap-up closing loot.
        Only a tracked session has the XP row.
    """
    attendance_rows = list(session.attendance.values_list("character_id", "played"))
    attendance_done = bool(attendance_rows)
    played_pks = sorted(char_id for char_id, played in attendance_rows if played)

    attendance_url = reverse(
        "play_sessions:attendance", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    recap_edit_url = reverse(
        "play_sessions:recap_edit", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    bulk_award_url = reverse("characters:bulk_award", args=[club.slug])
    bulk_award_url = f"{bulk_award_url}?session={session.pk}"
    downtime_url = reverse("downtime:points_award", args=[club.slug])
    if played_pks:
        downtime_url = f"{downtime_url}?characters={','.join(map(str, played_pks))}"

    recap_done = bool(session.recap.strip())

    session_day = core.to_club_local(club, session.starts_at).date()
    from rewards import states

    named, wrapped, seated, remaining = _table_progress(session)
    tracked = states.is_tracked(session)
    reward_states = {}
    downtime = feature_enabled(club, "downtime")
    if tracked and played_pks and (not named or downtime):
        reward_states = states.states_for(club, [(pk, session.pk) for pk in played_pks])

    def _none_open(reward):
        if not played_pks:
            return False
        for row in reward_states.values():
            value = getattr(row, reward)
            if value is not None and value.state == states.OPEN:
                return False
        return True

    args = [club.slug, session.pk]
    wrapup_url = reverse(
        "play_sessions:wrapup_tables" if named else "play_sessions:wrapup", args=args
    )
    if named:
        loot_done = xp_done = bool(seated) and wrapped
    elif tracked:
        loot_done = wrapped or _none_open("loot")
        xp_done = _none_open("xp")
    else:
        from rewards.models import RewardMark

        loot_done = wrapped or (
            bool(played_pks)
            and LedgerEntry.objects.filter(
                club=club,
                kind=LedgerEntry.Kind.AWARD,
                date=session_day,
                character_id__in=played_pks,
            ).exists()
        )
        if played_pks and not loot_done:
            marked = RewardMark.objects.filter(
                session=session, character_id__in=played_pks, reward=states.LOOT
            ).count()
            loot_done = marked == len(played_pks)

    # Newsletter row - only when newsletter feature is available
    newsletter_done = False
    newsletter_url = None
    newsletter_shown = False
    if newsletter_available(club):
        newsletter_shown = NewsletterIssue.objects.filter(
            club=club, status=NewsletterIssue.Status.PUBLISHED
        ).exists()
        newsletter_issue = NewsletterIssue.objects.filter(
            club=club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.PUBLISHED,
        ).first()
        newsletter_done = newsletter_issue is not None
        newsletter_url = reverse(
            "newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk}
        )

    rows = [
        {
            "key": "attendance",
            "label": "Attendance confirmed",
            "done": attendance_done or wrapped,
            "url": attendance_url,
            "link_done": "Review attendance",
            "link_todo": "Take attendance",
        },
        {
            "key": "recap",
            "label": "Recap written",
            "done": recap_done or wrapped,
            "url": recap_edit_url,
            "link_done": "Edit recap",
            "link_todo": "Write recap",
        },
        {
            "key": "loot",
            "label": "Award loot",
            "done": loot_done,
            "url": bulk_award_url,
            "link_done": "Award loot",
            "link_todo": "Award loot",
        },
    ]
    if not named and played_pks and not loot_done:
        rows[-1]["no_loot_url"] = reverse("play_sessions:wrapup_no_loot", args=args)
    if tracked:
        rows.append(
            {
                "key": "xp",
                "label": "XP recorded",
                "done": xp_done,
                "url": wrapup_url,
                "link_done": "Award XP",
                "link_todo": "Award XP",
            }
        )

    if named:
        next_url = tables.table_link("wrapup", remaining[0]) if remaining else wrapup_url
        for row in rows:
            if row["key"] in ("loot", "xp"):
                row.update(
                    url=next_url, link_done="See wrap-up", link_todo="Wrap up the next table"
                )
                if not seated:
                    row["link_todo"] = "See tables"
                elif remaining:
                    row["help"] = f"{seated - len(remaining)} of {seated} tables wrapped up"

    # Optional newsletter row: only once the club has published an issue
    if newsletter_shown:
        rows.append(
            {
                "key": "newsletter",
                "label": "Newsletter published",
                "done": newsletter_done,
                "url": newsletter_url,
                "link_done": "Edit post-session issue",
                "link_todo": "Publish post-session issue",
                "optional": True,
                "help": "A write-up players read on the site.",
            }
        )

    if downtime:
        points_given = (
            not tracked
            and not wrapped
            and bool(played_pks)
            and (
                DowntimePointEntry.objects.filter(
                    character_id__in=played_pks, source=f"play_session:{session.pk}"
                ).aggregate(total=Sum("delta"))["total"]
                or 0
            )
            > 0
        )
        rows.append(
            {
                "key": "points",
                "label": "Downtime points",
                "done": _none_open("points") if tracked else (wrapped or points_given),
                "url": downtime_url,
                "link_done": "Award downtime points",
                "link_todo": "Award downtime points",
            }
        )

    counted = [row for row in rows if not row.get("optional")]
    done_count = sum(1 for row in counted if row["done"])
    total = len(counted)
    all_done = done_count == total

    return {
        "rows": rows,
        "done_count": done_count,
        "total": total,
        "all_done": all_done,
        "wrapped": wrapped,
        "downtime_url": downtime_url,
        "bulk_award_url": bulk_award_url,
        "attendance_url": attendance_url,
        "recap_edit_url": recap_edit_url,
        "wrapup_url": wrapup_url,
    }


def wrapup_button(club, session, now, user=None):
    """Return the header button for the session page, or None.

    None for a cancelled session or one that has not started. Does not call
    wrapup_status. Managers see the overview when there are named tables.
    """
    if session.cancelled or session.starts_at > now:
        return None
    named, wrapped, _, _ = _table_progress(session)
    if named and (user is None or core.can_manage_sessions(user, club)):
        url = reverse("play_sessions:wrapup_tables", args=[club.slug, session.pk])
    elif user is not None and (mine := tables.my_table(user, session)) is not None:
        wrapped = tables.table_state(mine) == tables.DONE
        url = tables.table_link("wrapup", mine)
    else:
        url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    return {
        "url": url,
        "label": "See wrap-up" if wrapped else "Wrap up this session",
        "wrapped": wrapped,
    }


def next_session_block(club, now):
    """Return the "before the next session" block, or None when none is upcoming.

    The next session is the first non-cancelled session starting after now.
    Counts use the same member set as the session page "Answers" card:
    every current member of the club, with or without a character
    (`answer_card_members`).
    Leaving shops are open shops whose leave date falls before the session's
    club-local day (S13 rule).

    Returns:
        dict with session, title, detail_url, yes_count, not_answered_count,
        leaving_shops; or None.
    """
    session = (
        PlaySession.objects.for_club(club)
        .filter(cancelled=False, starts_at__gt=now)
        .order_by("starts_at", "id")
        .first()
    )
    if session is None:
        return None

    # Imported here to avoid import cycles.
    from play_sessions.services_attendance import answer_counts
    from shops.services._core import leave_dates, open_shops

    counts = answer_counts(session)
    yes_count = counts["yes"]
    not_answered_count = counts["not_answered"]

    today = timezone.localdate()
    open_shop_list = list(open_shops(club, today))
    leaves = leave_dates(open_shop_list, today)
    session_day = core.to_club_local(club, session.starts_at).date()
    leaving_shops = []
    for shop in open_shop_list:
        leaves_on = leaves.get(shop.pk)
        if leaves_on is not None and leaves_on < session_day:
            leaving_shops.append(
                {
                    "name": shop.name,
                    "leave_date": leaves_on,
                    "url": reverse("shops:detail", args=[club.slug, shop.pk]),
                }
            )

    detail_url = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    return {
        "session": session,
        "title": session.title,
        "detail_url": detail_url,
        "yes_count": yes_count,
        "not_answered_count": not_answered_count,
        "leaving_shops": leaving_shops,
    }


def _context_fn(request, session):
    return {"wrapup": wrapup_status(request.club, session)}


def _visible_fn(request, session):
    """Show only for managers, only on the wrap-up session itself."""
    if not core.can_manage_sessions(request.user, request.club):
        return False
    ws = wrapup_session(request.club, timezone.now())
    return ws is not None and ws.pk == session.pk


def register():
    """Register the "Wrap up" session section."""
    core.register_session_section(
        key="wrapup",
        order=10,
        template="play_sessions/_wrapup_section.html",
        context_fn=_context_fn,
        visible_fn=_visible_fn,
    )
