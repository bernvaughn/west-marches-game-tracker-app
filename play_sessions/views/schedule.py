"""Views for creating, editing, and cancelling play sessions."""

from datetime import date

from django.conf import settings
from django.contrib import messages
from django.db.models import Count, Prefetch, Q
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_GET, require_POST

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from mail.hooks_reminders import change_notice_skipped

from ..forms import CancelReasonForm, SessionForm
from ..models import PlaySession, Rumour, RumourInterest
from ..services import (
    SessionAlreadyPlayed,
    SessionNotCancelled,
    can_cancel,
    cancel_session,
    create_sessions,
    set_cancel_reason,
    uncancel_session,
    update_session,
)


def _rumour_interest(club):
    """Open rumours of the club, most wanted first, then newest. Two queries in total."""
    interests = (
        RumourInterest.objects.filter(membership__deactivated_at__isnull=True)
        .select_related("membership__user")
        .order_by("membership__user__display_name", "membership__user__email")
    )
    return list(
        Rumour.objects.filter(club=club, closed=False)
        .select_related("location", "quest")
        .annotate(
            interest_count=Count(
                "interests", filter=Q(interests__membership__deactivated_at__isnull=True)
            )
        )
        .prefetch_related(Prefetch("interests", queryset=interests, to_attr="current_interests"))
        .order_by("-interest_count", "-created", "-pk")
    )


def _rumour_board_url(club):
    try:
        return reverse("play_sessions:rumours", args=[club.slug])
    except NoReverseMatch:
        return None


def _date_from_query(request):
    """Return the ?date=YYYY-MM-DD value as a date, or None if missing or invalid."""
    try:
        return date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return None


@admin_or_gm_required
def session_create(request, club_slug):
    """Create a single play session."""
    club = request.club
    membership = request.membership

    if request.method == "POST":
        form = SessionForm(club, membership, data=request.POST)
        if form.is_valid():
            sessions = create_sessions(club, membership, form.cleaned_data)
            count = len(sessions)
            messages.success(
                request,
                format_html(
                    'Scheduled {} {}. <a href="{}" class="alert-link wm-alert-action">'
                    "Add another session</a>",
                    count,
                    "session" if count == 1 else "sessions",
                    reverse("play_sessions:session_create", args=[club.slug]),
                ),
            )
            return redirect(
                "play_sessions:session_detail",
                club_slug=club.slug,
                pk=sessions[0].pk,
            )
    else:
        initial = {}
        prefill = _date_from_query(request)
        if prefill:
            initial["date"] = prefill
        form = SessionForm(club, membership, initial=initial)

    back_url = reverse("play_sessions:calendar", args=[club.slug])

    return render(
        request,
        "play_sessions/session_form.html",
        {
            "form": form,
            "club": club,
            "title": "New session",
            "session": None,
            "back_url": back_url,
            "rumours": _rumour_interest(club),
            "rumour_board_url": _rumour_board_url(club),
        },
    )


@admin_or_gm_required
def session_edit(request, club_slug, pk):
    """Edit a single play session. No past-date check."""
    club = request.club
    membership = request.membership
    session = club_get_object_or_404(request, PlaySession, pk=pk)

    if request.method == "POST":
        form = SessionForm(club, membership, instance=session, data=request.POST)
        if form.is_valid():
            update_session(session, form.cleaned_data)
            messages.success(request, "Session updated.")
            if change_notice_skipped(session):
                messages.warning(
                    request,
                    "Members were not emailed about this change. A session can send at most "
                    f"{settings.RATELIMIT_SESSION_CHANGE_NOTICE_ATTEMPTS} change emails a day.",
                )
            return redirect(
                "play_sessions:session_detail",
                club_slug=club.slug,
                pk=session.pk,
            )
    else:
        form = SessionForm(club, membership, instance=session)

    return render(
        request,
        "play_sessions/session_form.html",
        {
            "form": form,
            "club": club,
            "title": "Edit session",
            "session": session,
            "back_url": reverse("play_sessions:session_detail", args=[club.slug, session.pk]),
            "rumours": _rumour_interest(club),
            "rumour_board_url": _rumour_board_url(club),
        },
    )


PLAYED_MESSAGE = "This session has attendance or a wrap-up, so it cannot be canceled."


@require_GET
@admin_or_gm_required
def session_cancel_confirm(request, club_slug, pk):
    """Ask the GM to confirm a cancel and give a reason (GET only; cancels nothing)."""
    club = request.club
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    if not can_cancel(session):
        if session.cancelled:
            messages.error(request, "This session is already canceled.")
        else:
            messages.error(request, PLAYED_MESSAGE)
        return redirect("play_sessions:session_detail", club_slug=club.slug, pk=session.pk)
    return render(
        request,
        "play_sessions/session_cancel_confirm.html",
        {"club": club, "session": session, "form": CancelReasonForm()},
    )


@require_POST
@admin_or_gm_required
def session_uncancel(request, club_slug, pk):
    """Put a canceled session back on (POST only). Emails the people who got the cancel email."""
    club = request.club
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    try:
        uncancel_session(session)
    except SessionAlreadyPlayed:
        messages.error(request, "This session has attendance or a wrap-up, so it stays as it is.")
    else:
        messages.success(request, "Session is back on.")
    return redirect("play_sessions:session_detail", club_slug=club.slug, pk=session.pk)


@require_POST
@admin_or_gm_required
def session_cancel(request, club_slug, pk):
    """Cancel a single session (POST only)."""
    club = request.club
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    form = CancelReasonForm(request.POST)
    if not form.is_valid():
        messages.error(request, "The reason must be 300 characters or fewer.")
    else:
        try:
            cancel_session(session, form.cleaned_data["reason"])
        except SessionAlreadyPlayed:
            messages.error(request, PLAYED_MESSAGE)
        else:
            messages.success(request, "Session canceled.")
    return redirect(
        "play_sessions:session_detail",
        club_slug=club.slug,
        pk=session.pk,
    )


@require_POST
@admin_or_gm_required
def session_cancel_reason(request, club_slug, pk):
    """Add or change the reason on a cancelled session (POST only). Sends no email."""
    club = request.club
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    form = CancelReasonForm(request.POST)
    if not form.is_valid():
        messages.error(request, "The reason must be 300 characters or fewer.")
    else:
        try:
            set_cancel_reason(session, form.cleaned_data["reason"])
        except SessionNotCancelled:
            messages.error(request, "Only a canceled session has a reason.")
        else:
            messages.success(request, "Reason saved.")
    return redirect(
        "play_sessions:session_detail",
        club_slug=club.slug,
        pk=session.pk,
    )
