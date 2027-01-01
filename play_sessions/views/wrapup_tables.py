"""Session-wide wrap-up actions for managers."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.names import person_name
from accounts.scoping import club_get_object_or_404
from core.redirects import safe_next_url
from rewards.marks import mark_nothing
from rewards.models import RewardMark

from .. import core, table_access, tables
from ..models import PlaySession
from .wrapup import wrapup_summary


def _table_row(user, table):
    active = tables.table_wrapup(table)
    update = None if active else tables.pending_update(table)
    state = tables.DONE if active else tables.DRAFT
    review_url = None
    if update:
        state = tables.WAITING
        if table_access.can_finalize_table(user, table):
            review_url = reverse(
                "play_sessions:table_update",
                args=[table.session.club.slug, table.session_id, update.pk],
            )

    # A character can play without receiving anything in the saved wrap-up.
    characters = {c.pk: {"character": c} for c in tables.table_characters(table)}
    locations = []
    if active:
        summary = wrapup_summary(active)
        locations = summary["locations"]
        for reward in summary["rows"]:
            characters[reward["character"].pk] = reward
    return {
        "table": table,
        "gm": person_name(table.gm) if table.gm else "Any GM",
        "state": state,
        "label": "Ready to review" if state == tables.WAITING else tables.STATE_LABELS[state],
        "characters": characters.values(),
        "locations": locations,
        "url": tables.table_link("wrapup", table),
        "review_url": review_url,
    }


@login_required
@require_GET
def overview(request, club_slug, pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    if not core.can_manage_sessions(request.user, request.club):
        mine = tables.my_table(request.user, session)
        if mine and mine.gm_is_guest and table_access.can_run_table(request.user, mine):
            return redirect(tables.table_link("wrapup", mine))
        raise PermissionDenied
    back_url = reverse("play_sessions:session_detail", args=[club_slug, pk])
    if session.cancelled:
        messages.error(request, "A canceled session cannot be wrapped up.")
        return redirect(back_url)
    rows = [_table_row(request.user, t) for t in tables.shown_tables(request.user, session)]
    return render(
        request,
        "play_sessions/wrapup_tables.html",
        {
            "club": request.club,
            "session": session,
            "rows": rows,
            "back_url": back_url,
        },
    )


@login_required
@require_POST
@transaction.atomic
def no_loot(request, club_slug, pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    if not core.can_manage_sessions(request.user, request.club):
        raise PermissionDenied
    if (
        session.cancelled
        or session.starts_at > timezone.now()
        or session.tables.filter(is_default=False).exists()
    ):
        raise PermissionDenied
    for seat in session.attendance.filter(played=True).select_related("character"):
        mark_nothing(seat.character, session, [RewardMark.Reward.LOOT], request.user)
    messages.success(request, "You marked this session as having no loot.")
    back = reverse("play_sessions:session_detail", args=[club_slug, pk]) + "#section-wrapup"
    return redirect(safe_next_url(request, request.POST.get("next")) or back)
