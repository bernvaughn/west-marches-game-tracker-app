from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404

from .. import services
from ..forms import TerrainForm
from ..models import HexMap, Tile


@admin_or_gm_required
def tile_terrain(request, club_slug, map_id, q, r):
    hex_map = club_get_object_or_404(request, HexMap, pk=map_id)
    tile = Tile.objects.filter(map=hex_map, q=q, r=r).first()
    data = request.POST if request.method == "POST" else None
    form = TerrainForm(data, initial={"terrain": tile.terrain if tile else ""})
    if data is not None and form.is_valid():
        with transaction.atomic():
            services.set_terrain(hex_map, [(q, r)], form.cleaned_data["terrain"])
        label = dict(form.fields["terrain"].choices).get(form.cleaned_data["terrain"])
        messages.success(
            request,
            f"Terrain set to {label}."
            if label and form.cleaned_data["terrain"]
            else "Terrain cleared.",
        )
        if request.POST.get("return_to") == "tile":
            return redirect("map:tile", club_slug=club_slug, map_id=hex_map.pk, q=q, r=r)
        detail = reverse("map:detail", kwargs={"club_slug": club_slug, "map_id": hex_map.pk})
        return redirect(f"{detail}?{urlencode({'q': q, 'r': r})}")
    back = reverse(
        "map:tile", kwargs={"club_slug": club_slug, "map_id": hex_map.pk, "q": q, "r": r}
    )
    ctx = {
        "club": request.club,
        "form": form,
        "title": f"Terrain at ({q}, {r})",
        "back": back,
        "hex_map": hex_map,
    }
    return render(request, "map/edit/form_page.html", ctx)
