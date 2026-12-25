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

from . import core
from .models import PlaySession, SessionTable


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


def _session_wrapped(session):
    """True when every table with seats is Done, or any table is Done when none has seats."""
    from . import tables

    rows = list(SessionTable.objects.filter(session=session))
    if not rows:
        return session.wrapups.filter(undone_at__isnull=True).exists()
    seated = [t for t in rows if tables.table_characters(t).exists()]
    if seated:
        return all(tables.table_state(t) == tables.DONE for t in seated)
    return any(tables.table_state(t) == tables.DONE for t in rows)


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
        For a tracked session (rewards.states.is_tracked) the loot, XP and points
        rows are done when played characters exist and none is Open. Only a tracked
        session has the XP row.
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

    tracked = states.is_tracked(session)
    reward_states = {}
    if tracked and played_pks:
        reward_states = states.states_for(club, [(pk, session.pk) for pk in played_pks])

    def _none_open(reward):
        if not played_pks:
            return False
        for row in reward_states.values():
            value = getattr(row, reward)
            if value is not None and value.state == states.OPEN:
                return False
        return True

    loot_done = (
        not tracked
        and bool(played_pks)
        and LedgerEntry.objects.filter(
            club=club,
            kind=LedgerEntry.Kind.AWARD,
            date=session_day,
            character_id__in=played_pks,
        ).exists()
    )

    wrapped = _session_wrapped(session)
    wrapup_url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])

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
            "done": _none_open("loot") if tracked else (loot_done or wrapped),
            "url": bulk_award_url,
            "link_done": "Award loot",
            "link_todo": "Award loot",
        },
    ]
    if tracked:
        rows.append(
            {
                "key": "xp",
                "label": "XP recorded",
                "done": _none_open("xp"),
                "url": wrapup_url,
                "link_done": "Award XP",
                "link_todo": "Award XP",
            }
        )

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

    if feature_enabled(club, "downtime"):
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
    wrapup_status. A user with a table in the session gets their own table.
    """
    if session.cancelled or session.starts_at > now:
        return None
    from . import tables

    mine = tables.my_table(user, session) if user is not None else None
    if mine is not None:
        wrapped = tables.table_state(mine) == tables.DONE
        url = tables.table_link("wrapup", mine)
    else:
        wrapped = _session_wrapped(session)
        url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    return {
        "url": url,
        "label": "See wrap-up" if wrapped else "Wrap up this session",
        "wrapped": wrapped,
    }


def next_session_block(club, now):
    """Return the "before the next session" block, or None when none is upcoming.

    The next session is the first non-cancelled session starting after now.
    Counts use the same member set as the session page "Who is coming"
    section: members who own an active character.
    Leaving shops are open shops whose leave date falls before the session's
    club-local day (S13 rule).

    Returns:
        dict with session, title, detail_url, yes_count, not_answered_count,
        leaving_shops; or None.

    Both counts use the same member set as the session page "Who is coming"
    section: members who own an active character (who_is_coming).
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
    from play_sessions.services_attendance import who_is_coming
    from shops.services._core import leave_dates, open_shops

    # Same member set as the session page "Who is coming" section.
    coming = who_is_coming(session)
    yes_count = sum(len(rows) for label, rows in coming["groups"] if label == "Yes")
    not_answered_count = len(coming["unanswered"])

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
