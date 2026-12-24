"""Views for the rumour board."""

from django.contrib import messages
from django.db.models import Prefetch
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.utils.text import Truncator
from django.views.decorators.http import require_POST, require_safe

from accounts.features import feature_enabled
from accounts.htmx import is_htmx, set_hx_headers
from accounts.permissions import admin_or_gm_required, can_see_gm_details, club_member_required
from accounts.scoping import club_get_object_or_404
from map import visibility
from player_characters.selection import own_characters

from .. import core
from ..models import Rumour, RumourInterest
from ..rumour_forms import RumourForm


def _board_url(club_slug, pk=None):
    url = reverse("play_sessions:rumour_board", kwargs={"club_slug": club_slug})
    return f"{url}#rumour-{pk}" if pk else url


def _row(rumour, request, today, found, manage, my_id):
    club = request.club
    interests = list(rumour.interests.all())
    row = {
        "pk": rumour.pk,
        "text": rumour.text,
        "closed": rumour.closed,
        "is_starter": rumour.is_starter,
        "wanted": any(i.membership_id == my_id for i in interests),
        "place_name": None,
        "place_url": None,
        "place_hidden": False,
        "quest_name": None,
        "quest_url": None,
        "count": None,
        "names": None,
    }
    loc = rumour.location
    if loc is not None:
        map_on = feature_enabled(club, "map")
        if manage or (map_on and loc.pk in found):
            row["place_name"] = loc.name
            if map_on:
                row["place_url"] = reverse(
                    "map:tile",
                    args=[club.slug, loc.tile.map_id, loc.tile.q, loc.tile.r],
                )
        else:
            row["place_hidden"] = True
    quest = rumour.quest
    if quest is not None:
        live = quest.is_live_on(today)
        if manage or (live and feature_enabled(club, "quests")):
            row["quest_name"] = quest.name + ("" if live else " (not live)")
            if feature_enabled(club, "quests"):
                row["quest_url"] = reverse("quests:detail", args=[club.slug, quest.pk])
    if manage:
        row["count"] = len(interests)
        row["names"] = sorted(str(i.membership.user) for i in interests)
    return row


def _rows(request, qs, manage):
    club = request.club
    qs = qs.select_related("location__tile__map", "quest").prefetch_related(
        Prefetch(
            "interests",
            queryset=RumourInterest.objects.filter(
                membership__deactivated_at__isnull=True
            ).select_related("membership__user"),
        )
    )
    today = core.to_club_local(club, timezone.now()).date()
    found = set()
    if not manage and feature_enabled(club, "map"):
        found = visibility.found_location_ids(own_characters(request))
    membership = getattr(request, "membership", None)
    my_id = membership.pk if membership else None
    return [_row(r, request, today, found, manage, my_id) for r in qs]


@club_member_required
@require_safe
def board(request, club_slug):
    club = request.club
    manage = core.can_manage_sessions(request.user, club)
    qs = Rumour.objects.for_club(club)
    if not manage:
        qs = qs.filter(closed=False)
    rows = _rows(request, qs, manage)
    context = {
        "club": club,
        "can_manage": manage,
        "show_starter": can_see_gm_details(request.user, club),
        "open_rows": [r for r in rows if not r["closed"]],
        "closed_rows": [r for r in rows if r["closed"]],
        "calendar_url": reverse("play_sessions:calendar", kwargs={"club_slug": club_slug}),
        "create_url": reverse("play_sessions:rumour_create", kwargs={"club_slug": club_slug}),
    }
    return render(request, "play_sessions/rumours/board.html", context)


def _form_view(request, club_slug, rumour, saved_message, title):
    club = request.club
    if request.method == "POST":
        form = RumourForm(request.POST, instance=rumour, club=club)
        if form.is_valid():
            saved = form.save(commit=False)
            if saved.created_by_id is None:
                saved.created_by = request.user
            saved.is_starter = False
            saved.save()
            messages.success(request, saved_message)
            return redirect(_board_url(club_slug))
    else:
        form = RumourForm(instance=rumour, club=club)
    context = {"club": club, "form": form, "title": title, "cancel_url": _board_url(club_slug)}
    return render(request, "play_sessions/rumours/form.html", context)


@admin_or_gm_required
def create(request, club_slug):
    return _form_view(
        request, club_slug, Rumour(club=request.club), "Rumour posted.", "Post a rumour"
    )


@admin_or_gm_required
def edit(request, club_slug, pk):
    rumour = club_get_object_or_404(request, Rumour, pk=pk)
    return _form_view(request, club_slug, rumour, "Rumour saved.", "Edit rumour")


def _set_closed(request, club_slug, pk, closed):
    rumour = club_get_object_or_404(request, Rumour, pk=pk)
    rumour.closed = closed
    rumour.save(update_fields=["closed"])
    return redirect(_board_url(club_slug, pk))


@admin_or_gm_required
@require_POST
def close(request, club_slug, pk):
    return _set_closed(request, club_slug, pk, True)


@admin_or_gm_required
@require_POST
def reopen(request, club_slug, pk):
    return _set_closed(request, club_slug, pk, False)


@club_member_required
@require_POST
def interest(request, club_slug, pk):
    membership = getattr(request, "membership", None)
    if membership is None:
        return HttpResponseForbidden()
    rumour = club_get_object_or_404(request, Rumour, pk=pk, closed=False)
    want = request.POST.get("want")
    if want == "1":
        RumourInterest.objects.get_or_create(rumour=rumour, membership=membership)
    elif want == "0":
        RumourInterest.objects.filter(rumour=rumour, membership=membership).delete()
    else:
        return HttpResponseBadRequest("want must be 0 or 1")
    if is_htmx(request):
        manage = core.can_manage_sessions(request.user, request.club)
        (row,) = _rows(request, Rumour.objects.filter(pk=rumour.pk), manage)
        html = render_to_string(
            "play_sessions/rumours/_rumour_row.html",
            {
                "r": row,
                "club": request.club,
                "can_manage": manage,
                "show_starter": can_see_gm_details(request.user, request.club),
                "flash": True,
            },
            request=request,
        )
        text = Truncator(rumour.text).chars(60)
        verb = "are interested in" if want == "1" else "are no longer interested in"
        trigger = {"toast": {"message": f'You {verb} "{text}".', "type": "success"}}
        response = set_hx_headers(HttpResponse(html), trigger=trigger)
        patch_vary_headers(response, ["HX-Request"])
        return response
    return redirect(_board_url(club_slug, pk))
