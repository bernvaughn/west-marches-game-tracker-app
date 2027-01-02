from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import admin_or_gm_required, club_admin_required
from accounts.scoping import club_get_object_or_404
from ledger.models import LootParcel

from .. import services
from ..forms import EncounterForm, LocationForm, MapEditForm, MapForm
from ..models import Encounter, HexMap, Location


def _tile_url(club_slug, tile):
    return reverse(
        "map:tile",
        kwargs={"club_slug": club_slug, "map_id": tile.map_id, "q": tile.q, "r": tile.r},
    )


FORM_TEMPLATE = "map/edit/form_page.html"


def _form_page(request, template, form, title, **extra):
    ctx = {"club": request.club, "form": form, "title": title, **extra}
    return render(request, template, ctx)


@club_admin_required
def map_create(request, club_slug):
    form = MapForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        hex_map = form.save(commit=False)
        hex_map.club = request.club
        hex_map.save()
        return redirect("map:detail", club_slug=club_slug, map_id=hex_map.pk)
    return _form_page(request, FORM_TEMPLATE, form, "New map")


@club_admin_required
def map_edit(request, club_slug, map_id):
    hex_map = club_get_object_or_404(request, HexMap, pk=map_id)
    form = MapEditForm(request.POST or None, instance=hex_map)
    if request.method == "POST" and form.is_valid():
        form.instance.is_starter = False
        form.save()
        return redirect("map:detail", club_slug=club_slug, map_id=hex_map.pk)
    return _form_page(request, FORM_TEMPLATE, form, "Rename or archive map", hex_map=hex_map)


@admin_or_gm_required
def location_create(request, club_slug, map_id, q, r):
    hex_map = club_get_object_or_404(request, HexMap, pk=map_id)
    form = LocationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        location = form.save(commit=False)
        location.tile = services.ensure_tile(hex_map, q, r)
        location.save()
        messages.success(request, f"Added {location.name}.")
        return redirect(_tile_url(club_slug, location.tile))
    back = reverse(
        "map:tile", kwargs={"club_slug": club_slug, "map_id": hex_map.pk, "q": q, "r": r}
    )
    return _form_page(
        request, "map/edit/location_form.html", form, f"Add a location at ({q}, {r})", back=back
    )


@admin_or_gm_required
def location_edit(request, club_slug, pk):
    location = club_get_object_or_404(request, Location, pk=pk)
    form = LocationForm(request.POST or None, instance=location, club=request.club)
    if request.method == "POST" and form.is_valid():
        form.instance.is_starter = False
        form.save()
        form.save_treasure()
        messages.success(request, f"Saved {location.name}.")
        return redirect(_tile_url(club_slug, location.tile))
    found_parcels = LootParcel.objects.filter(
        club=request.club, location=location, given_out_wrapup__isnull=False
    ).select_related("given_out_wrapup__session", "given_out_wrapup__table")
    return _form_page(
        request,
        "map/edit/location_form.html",
        form,
        "Edit location",
        back=_tile_url(club_slug, location.tile),
        found_parcels=found_parcels,
    )


@admin_or_gm_required
def location_delete(request, club_slug, pk):
    location = club_get_object_or_404(request, Location, pk=pk)
    tile = location.tile
    if request.method == "POST":
        name = location.name
        location.delete()
        messages.success(request, f"Deleted {name}.")
        services.prune_tile(tile)
        return redirect(_tile_url(club_slug, tile))
    return render(
        request,
        "map/edit/confirm_delete.html",
        {
            "club": request.club,
            "object_name": f"location {location.name}",
            "back": _tile_url(club_slug, tile),
        },
    )


@admin_or_gm_required
def encounter_create(request, club_slug, pk):
    location = club_get_object_or_404(request, Location, pk=pk)
    form = EncounterForm(request.POST or None, club=request.club)
    if request.method == "POST" and form.is_valid():
        encounter = form.save(commit=False)
        encounter.location = location
        encounter.save()
        messages.success(request, f"Added an encounter at {location.name}.")
        return redirect(_tile_url(club_slug, location.tile))
    return _form_page(
        request,
        FORM_TEMPLATE,
        form,
        f"Add an encounter at {location.name}",
        back=_tile_url(club_slug, location.tile),
    )


@admin_or_gm_required
def encounter_edit(request, club_slug, pk):
    encounter = club_get_object_or_404(request, Encounter, pk=pk)
    tile = encounter.location.tile
    form = EncounterForm(request.POST or None, club=request.club, instance=encounter)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved the encounter.")
        return redirect(_tile_url(club_slug, tile))
    return _form_page(
        request,
        FORM_TEMPLATE,
        form,
        "Edit encounter",
        back=_tile_url(club_slug, tile),
    )


@admin_or_gm_required
def encounter_delete(request, club_slug, pk):
    encounter = club_get_object_or_404(request, Encounter, pk=pk)
    tile = encounter.location.tile
    if request.method == "POST":
        encounter.delete()
        messages.success(request, "Deleted the encounter.")
        return redirect(_tile_url(club_slug, tile))
    return render(
        request,
        "map/edit/confirm_delete.html",
        {"club": request.club, "object_name": "this encounter", "back": _tile_url(club_slug, tile)},
    )
