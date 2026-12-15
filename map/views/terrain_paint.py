from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404

from .. import services
from ..hexgrid import (
    hex_points,
    pan_links,
    parse_window,
    to_pixel,
    window_bounds,
    window_positions,
)
from ..models import HexMap, Tile
from ..terrain import TERRAIN_BY_KEY, TERRAINS, terrain_label

SIZE = 30


def _cells(hex_map, cq, cr, radius):
    q_min, q_max, r_min, r_max = window_bounds(cq, cr, radius)
    tiles = {
        (t.q, t.r): t.terrain
        for t in Tile.objects.filter(map=hex_map, q__range=(q_min, q_max), r__range=(r_min, r_max))
    }
    cells = []
    for q, r in window_positions(cq, cr, radius):
        x, y = to_pixel(q, r, SIZE)
        terrain = tiles.get((q, r), "")
        cells.append(
            {
                "q": q,
                "r": r,
                "x": round(x, 2),
                "y": round(y, 2),
                "points": hex_points(x, y, SIZE),
                "terrain": terrain,
                "label": terrain_label(terrain),
                "value": f"{q},{r}",
            }
        )
    xs = [c["x"] for c in cells]
    ys = [c["y"] for c in cells]
    pad = SIZE
    viewbox = (
        f"{min(xs) - pad:.0f} {min(ys) - pad:.0f} "
        f"{max(xs) - min(xs) + 2 * pad:.0f} {max(ys) - min(ys) + 2 * pad:.0f}"
    )
    return cells, viewbox


def _parse_positions(values, window):
    allowed = set(window)
    found = []
    for value in values:
        parts = value.split(",")
        if len(parts) != 2:
            continue
        try:
            pos = (int(parts[0]), int(parts[1]))
        except ValueError:
            continue
        if pos in allowed and pos not in found:
            found.append(pos)
    return found


def _plural(count):
    return f"{count} tile" if count == 1 else f"{count} tiles"


@admin_or_gm_required
def terrain_paint(request, club_slug, map_id):
    hex_map = club_get_object_or_404(request, HexMap, pk=map_id)
    params = request.POST if request.method == "POST" else request.GET
    cq, cr, radius = parse_window(params)
    error = ""
    selected_terrain = ""
    if request.method == "POST":
        selected_terrain = request.POST.get("terrain", "")
        positions = _parse_positions(request.POST.getlist("tile"), window_positions(cq, cr, radius))
        if selected_terrain and selected_terrain not in TERRAIN_BY_KEY:
            error = "Pick a terrain from the list."
            selected_terrain = ""
        elif not positions:
            error = "Pick at least one tile."
        else:
            services.set_terrain(hex_map, positions, selected_terrain)
            if selected_terrain:
                text = f"Set {terrain_label(selected_terrain)} on {_plural(len(positions))}."
            else:
                text = f"Cleared terrain on {_plural(len(positions))}."
            messages.success(request, text)
            url = reverse("map:terrain_paint", args=[club_slug, hex_map.pk])
            return redirect(f"{url}?{urlencode({'q': cq, 'r': cr, 'radius': radius})}")
    base = reverse("map:terrain_paint", args=[club_slug, hex_map.pk])
    pan = [
        {"name": name, "url": f"{base}?{urlencode({'q': q, 'r': r, 'radius': radius})}"}
        for name, (q, r) in pan_links(cq, cr, radius).items()
    ]
    detail = reverse("map:detail", args=[club_slug, hex_map.pk])
    cells, viewbox = _cells(hex_map, cq, cr, radius)
    return render(
        request,
        "map/edit/terrain_paint.html",
        {
            "club": request.club,
            "hex_map": hex_map,
            "cells": cells,
            "viewbox": viewbox,
            "terrains": TERRAINS,
            "svg_id": "paint",
            "q": cq,
            "r": cr,
            "radius": radius,
            "selected_terrain": selected_terrain,
            "error": error,
            "pan": pan,
            "back_url": f"{detail}?{urlencode({'q': cq, 'r': cr, 'radius': radius})}",
        },
    )
