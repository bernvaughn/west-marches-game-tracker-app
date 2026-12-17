"""The one-screen wrap-up: one form, one save."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token
from downtime.services import DowntimeError, InsufficientPoints
from ledger.parcels import parcel_from_query, parcels_for
from ledger.services import LedgerError

from ..models import PlaySession, SessionSettings, SessionWrapup
from ..wrapup import WrapupError, WrapupExists, WrapupNotUndoable, save_wrapup, undo_wrapup
from ..wrapup_forms import WrapupForm


def wrapup_summary(wrapup):
    """Who saved the wrap-up and what each character got. Prefetched, so no per-row queries."""
    wrapup = (
        SessionWrapup.objects.select_related("created_by")
        .prefetch_related(
            "ledger_entries__lines__item",
            "ledger_entries__character",
            "point_entries__character",
            "xp_awards__character",
        )
        .get(pk=wrapup.pk)
    )
    rows = {}

    def row(character):
        return rows.setdefault(
            character.pk,
            {"character": character, "coins": 0, "items": [], "xp": 0, "points": 0},
        )

    for entry in wrapup.ledger_entries.all():
        r = row(entry.character)
        for line in entry.lines.all():
            if line.coins:
                r["coins"] += line.coins
            if line.item_id:
                r["items"].append((line.item, line.quantity))
    for entry in wrapup.point_entries.all():
        row(entry.character)["points"] += entry.delta
    for award in wrapup.xp_awards.all():
        row(award.character)["xp"] += award.amount
    ordered = sorted(rows.values(), key=lambda r: r["character"].name.lower())
    return {"wrapup": wrapup, "by": wrapup.created_by, "when": wrapup.created, "rows": ordered}


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def wrapup(request, club_slug, pk):
    club = request.club
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    here = reverse("play_sessions:wrapup", args=[club_slug, pk])
    if session.cancelled:
        messages.error(request, "A cancelled session cannot be wrapped up.")
        return redirect("play_sessions:session_detail", club_slug=club_slug, pk=pk)

    active = session.wrapups.filter(undone_at__isnull=True).first()
    context = {
        "session": session,
        "club": club,
        "back_url": reverse("play_sessions:session_detail", args=[club_slug, pk]),
        "attendance_url": reverse("play_sessions:attendance", args=[club_slug, pk]),
    }
    if request.method == "GET" and active:
        context["summary"] = wrapup_summary(active)
        return render(request, "play_sessions/wrapup.html", context)

    parcel = parcel_from_query(request) if request.method == "GET" else None
    if request.method == "POST":
        form = WrapupForm(request.POST, session=session, club=club)
        if form.is_valid():
            try:
                with transaction.atomic():
                    use_once_token(request)
                    save_wrapup(session, request.user, form.wrapup_data())
            except DuplicateSubmit:
                messages.info(request, DUPLICATE_MESSAGE)
                return redirect(here)
            except WrapupExists:
                messages.info(request, "This session is already wrapped up.")
                return redirect(here)
            except (WrapupError, LedgerError, DowntimeError) as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, "Session wrapped up.")
                return redirect(here)
    else:
        form = WrapupForm(session=session, club=club, parcel=parcel)

    award_points = (
        SessionSettings.objects.filter(club=club).values_list("award_points", flat=True).first()
        or 0
    )
    context.update(
        form=form,
        parcels=parcels_for(club),
        selected_parcel=parcel_from_query(request),
        award_points=award_points,
    )
    return render(request, "play_sessions/wrapup.html", context)


UNDONE_MESSAGE = (
    "Wrap-up undone. Loot, downtime points and XP were taken back. "
    "Attendance, the recap and map credit stay."
)


@admin_or_gm_required
@require_POST
def wrapup_undo(request, club_slug, pk):
    """Take back the awards of the active wrap-up. All or nothing."""
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    here = reverse("play_sessions:wrapup", args=[club_slug, pk])
    try:
        with transaction.atomic():
            use_once_token(request)
            active = session.wrapups.filter(undone_at__isnull=True).first()
            if active is None:
                messages.info(request, "Nothing to undo.")
                return redirect(here)
            undo_wrapup(active, request.user)
    except DuplicateSubmit:
        messages.info(request, DUPLICATE_MESSAGE)
    except (WrapupNotUndoable, InsufficientPoints) as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, UNDONE_MESSAGE)
    return redirect(here)
    try:
        with transaction.atomic():
            use_once_token(request)
            undo_wrapup(active, request.user)
    except DuplicateSubmit:
        messages.info(request, DUPLICATE_MESSAGE)
    except (WrapupNotUndoable, InsufficientPoints) as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, UNDONE_MESSAGE)
    return redirect(here)
