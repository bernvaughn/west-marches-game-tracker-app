from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404, club_queryset
from core.numbers import int_or
from player_characters.models import Character

from .. import services
from ..forms_credit import PickForm
from ..models import FoundMark, HexMap, Location, LocationCredit, TileVisit
from ..visibility import pick_characters


def _picked(request):
    return list(pick_characters(request, request.POST.getlist("characters"), allow_any=True))


def _bound_form(request, chars):
    form = PickForm(request.POST, club=request.club)
    ok = form.is_valid()
    if ok and not chars:
        form.add_error(None, "Pick at least one character.")
        ok = False
    return form, ok


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def visits(request, club_slug, map_id, q, r):
    hex_map = club_get_object_or_404(request, HexMap, pk=map_id)
    form = PickForm(club=request.club)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "remove":
            visit = club_get_object_or_404(
                request,
                TileVisit,
                pk=_int_or_404(request.POST.get("visit_id")),
                map=hex_map,
                q=q,
                r=r,
            )
            visit.delete()
            messages.success(request, "Visit removed.")
            return redirect(request.path)
        chars = _picked(request)
        form, ok = _bound_form(request, chars)
        if action == "add" and ok:
            created = services.record_visits(hex_map, q, r, chars, form.cleaned_data["date"])
            n = len(created)
            messages.success(
                request, "Recorded 1 new visit." if n == 1 else f"Recorded {n} new visits."
            )
            return redirect(request.path)
    visit_list = (
        TileVisit.objects.for_club(request.club)
        .filter(map=hex_map, q=q, r=r)
        .select_related("character")
        .order_by("character__name")
    )
    visit_list = list(visit_list)
    visited_ids = {v.character_id for v in visit_list}
    return render(
        request,
        "map/credit/visits.html",
        {
            "club": request.club,
            "hex_map": hex_map,
            "q": q,
            "r": r,
            "visits": visit_list,
            "characters": club_queryset(request, Character)
            .present()
            .exclude(pk__in=visited_ids)
            .order_by("name"),
            "form": form,
        },
    )


def _int_or_404(value):
    number = int_or(value)
    if number is None:
        raise Http404
    return number


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def credit(request, club_slug, pk, kind):
    if kind not in LocationCredit.Kind.values:
        raise Http404
    location = club_get_object_or_404(request, Location, pk=pk)
    form = PickForm(club=request.club)
    if request.method == "POST":
        action = request.POST.get("action")
        chars = _picked(request)
        if action == "remove":
            if chars:
                services.remove_from_credit(location, kind, chars)
                messages.success(request, f"Removed {len(chars)} character(s).")
            else:
                messages.error(request, "Pick at least one character to remove.")
            return redirect(request.path)
        form, ok = _bound_form(request, chars)
        if action == "add" and ok:
            services.add_to_credit(location, kind, chars, form.cleaned_data["date"])
            messages.success(request, f"Added {len(chars)} character(s).")
            return redirect(request.path)
    entry = LocationCredit.objects.filter(location=location, kind=kind).first()
    credited = list(entry.characters.order_by("name")) if entry else []
    credited_ids = {c.pk for c in credited}
    available = [
        c
        for c in club_queryset(request, Character).present().order_by("name")
        if c.pk not in credited_ids
    ]
    tile = location.tile
    return render(
        request,
        "map/credit/credit.html",
        {
            "club": request.club,
            "hex_map": tile.map,
            "q": tile.q,
            "r": tile.r,
            "location": location,
            "kind": kind,
            "other_kind": "explored" if kind == "discovered" else "discovered",
            "credit": entry,
            "credited": credited,
            "available": available,
            "form": form,
        },
    )


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def found(request, club_slug, pk):
    location = club_get_object_or_404(request, Location, pk=pk)
    form = PickForm(club=request.club)
    if request.method == "POST":
        action = request.POST.get("action")
        chars = _picked(request)
        if action == "remove":
            if chars:
                services.remove_found_marks(location, chars)
                messages.success(request, f"Removed {len(chars)} character(s).")
            else:
                messages.error(request, "Pick at least one character to remove.")
            return redirect(request.path)
        form, ok = _bound_form(request, chars)
        if action == "add" and ok:
            services.add_found_marks(
                location, chars, form.cleaned_data["date"], created_by=request.membership
            )
            messages.success(request, f"Added {len(chars)} character(s).")
            return redirect(request.path)
    marks = list(
        FoundMark.objects.for_club(request.club)
        .filter(location=location)
        .select_related("character", "created_by__user")
        .order_by("character__name")
    )
    marked_ids = {m.character_id for m in marks}
    available = [
        c
        for c in club_queryset(request, Character).present().order_by("name")
        if c.pk not in marked_ids
    ]
    tile = location.tile
    return render(
        request,
        "map/credit/found.html",
        {
            "club": request.club,
            "hex_map": tile.map,
            "q": tile.q,
            "r": tile.r,
            "location": location,
            "marks": marks,
            "available": available,
            "form": form,
        },
    )
