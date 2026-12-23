"""Calendar views: the month grid page, the feed reset, and the public .ics feed."""

import calendar as cal_module

from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST, require_safe

from accounts.permissions import club_admin_required, club_member_required
from accounts.ratelimit import check_fixed_window

from .. import calendar as calendar_helpers
from .. import core
from ..feed import build_ics, get_or_create_token, reset_token
from ..feed_notice import notice_recipients, notice_unavailable_reason, send_calendar_reset_notices
from ..models import SessionSettings
from ..upcoming import upcoming_sessions


@club_member_required
def calendar_page(request, club_slug):
    """The session calendar page: month grid (wide) or upcoming list (phones)."""
    club = request.club
    now = timezone.now()
    today = core.to_club_local(club, now).date()
    year, month = calendar_helpers.parse_month(request.GET.get("month"), today)
    grid = calendar_helpers.month_grid(club, year, month, today)

    # Shared upcoming-sessions query (S0/S1): next 5 sessions across any months.
    membership = getattr(request, "membership", None)
    coming_up_data = upcoming_sessions(club, now, membership, 5)
    coming_up = coming_up_data["sessions"]
    first_month = coming_up_data["first_month"]
    show_month_link = False
    month_link = None
    month_link_label = None
    if first_month and (first_month[0] != year or first_month[1] != month):
        show_month_link = True
        month_link = f"{first_month[0]:04d}-{first_month[1]:02d}"
        month_link_label = f"{cal_module.month_name[first_month[1]]} {first_month[0]}"

    # Phone month list excludes sessions already shown in "Upcoming sessions".
    exclude_ids = {s["id"] for s in coming_up}
    upcoming = calendar_helpers.upcoming_list(club, year, month, today, exclude_ids=exclude_ids)

    token = get_or_create_token(club)  # creates the token on first use
    feed_url = request.build_absolute_uri(reverse("play_sessions_public:feed", args=[token]))
    webcal_url = "webcal://" + feed_url.split("://", 1)[1]
    can_manage = core.can_manage_sessions(request.user, club)
    add_session_url = (
        reverse("play_sessions:session_create", args=[club.slug]) if can_manage else None
    )
    context = {
        "club": club,
        "grid": grid,
        "add_session_url": add_session_url,
        "upcoming": upcoming,
        "today": today,
        "year": year,
        "month": month,
        "zone_name": core.club_zone(club).key,
        "can_manage": can_manage,
        "feed_url": feed_url,
        "webcal_url": webcal_url,
        "month_name": cal_module.month_name[month],
        "coming_up": coming_up,
        "first_month": first_month,
        "show_month_link": show_month_link,
        "month_link": month_link,
        "month_link_label": month_link_label,
        "membership": membership,
    }
    return render(request, "play_sessions/calendar.html", context)


@club_admin_required
@require_safe
def feed_reset_confirm(request, club_slug):
    """Confirm page for resetting the calendar link, with the email-members checkbox."""
    club = request.club
    context = {
        "club": club,
        "unavailable_reason": notice_unavailable_reason(),
        "member_count": notice_recipients(club).count(),
    }
    return render(request, "play_sessions/feed_reset_confirm.html", context)


@club_admin_required
@require_POST
def feed_reset(request, club_slug):
    """Reset the club's calendar link (admin only), and email members if asked."""
    club = request.club
    reset_token(club)
    reason = notice_unavailable_reason()
    if request.POST.get("notify_members") == "on" and not reason:
        allowed, _, _ = check_fixed_window(
            "feed_notice",
            str(club.id),
            settings.RATELIMIT_FEED_NOTICE_ATTEMPTS,
            settings.RATELIMIT_FEED_NOTICE_WINDOW,
        )
        if allowed:
            count = send_calendar_reset_notices(club)
            text = ngettext(
                "Calendar link reset. %(count)d email queued to club members.",
                "Calendar link reset. %(count)d emails queued to club members.",
                count,
            ) % {"count": count}
        else:
            text = (
                "Calendar link reset. No email was sent: members can get at most "
                f"{settings.RATELIMIT_FEED_NOTICE_ATTEMPTS} of these emails a day."
            )
    else:
        text = "Calendar link reset. Nobody was notified."
        if reason:
            text = f"{text} {reason}"
    messages.success(request, text)
    return redirect("play_sessions:calendar", club_slug=club.slug)


@require_safe
def public_feed(request, token):
    """Public read-only .ics feed. No login, no club_slug; the token identifies the club.

    Wrong or empty token: 404.
    """
    feed_settings = (
        SessionSettings.objects.filter(feed_token=token)
        .exclude(feed_token="")
        .select_related("club")
        .first()
    )
    if feed_settings is None:
        raise Http404("No such feed token")
    club = feed_settings.club
    if club.is_archived:
        raise Http404("No such feed token")
    ics = build_ics(club, timezone.now())
    return HttpResponse(
        ics,
        content_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "private, max-age=300"},
    )
