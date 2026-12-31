"""Agent tools: list maps and read map terrain (story A74)."""

from typing import Any

from django.db.models import F, Prefetch

from accounts.models import Membership
from map import hexgrid
from map.models import Encounter, HexMap, Location, Tile
from map.terrain import TERRAINS, terrain_label
from map.visibility import (
    found_location_ids,
    is_map_editor,
    revealed_location_ids,
    visible_positions,
    visible_positions_for,
)
from player_characters.models import Character

from .paging import paginate
from .server import ToolError, agent_tool


def _get_map(ctx, map_id: int) -> HexMap:
    maps = HexMap.objects.filter(club=ctx.club, pk=map_id)
    if not is_map_editor(ctx.user, ctx.club):
        maps = maps.filter(archived=False)
    hex_map = maps.first()
    if hex_map is None:
        raise ToolError(f"No map with id {map_id} in this club.")
    return hex_map


@agent_tool(read_only=True, feature="map")
def list_maps(ctx) -> dict[str, Any]:
    """List this club's maps, ordered by name.

    Each row has `id`, `name` and `archived`. Archived maps are listed only
    for game masters and club admins. Use the `id` with `get_map_terrain`.
    """
    maps = HexMap.objects.filter(club=ctx.club).order_by("name", "pk")
    if not is_map_editor(ctx.user, ctx.club):
        maps = maps.filter(archived=False)
    return {"maps": [{"id": m.pk, "name": m.name, "archived": m.archived} for m in maps]}


@agent_tool(read_only=True, feature="map")
def get_map_terrain(ctx, map_id: int, q: int = 0, r: int = 0, radius: int = 6) -> dict[str, Any]:
    """Read the terrain of a hex window of one map.

    The window is centered on hex (`q`, `r`). `radius` is clamped to 1..15
    and the clamped value is returned. `tiles` lists only tiles that have a
    terrain, as `{q, r, terrain, label}`; a tile that is not listed has no
    terrain (blank means none). Tiles the caller may not see on the map are
    left out too. `terrains` is the full catalogue of `{key, label}` keys.
    To change terrain, use `propose_map_terrain`.
    """
    hex_map = _get_map(ctx, map_id)
    radius = max(1, min(hexgrid.MAX_RADIUS, radius))
    window = set(hexgrid.window_positions(q, r, radius))
    visible = visible_positions_for(ctx.user, ctx.club, hex_map)
    min_q, max_q, min_r, max_r = hexgrid.window_bounds(q, r, radius)
    rows = (
        Tile.objects.filter(map=hex_map, q__gte=min_q, q__lte=max_q, r__gte=min_r, r__lte=max_r)
        .exclude(terrain="")
        .values_list("q", "r", "terrain")
    )
    tiles = [
        {"q": tq, "r": tr, "terrain": key, "label": terrain_label(key)}
        for tq, tr, key in sorted(rows, key=lambda t: (t[1], t[0]))
        if (tq, tr) in window and (visible is None or (tq, tr) in visible)
    ]
    return {
        "map_id": hex_map.pk,
        "map_name": hex_map.name,
        "q": q,
        "r": r,
        "radius": radius,
        "terrains": [{"key": t.key, "label": t.label} for t in TERRAINS],
        "tiles": tiles,
    }


@agent_tool(read_only=True, feature="map")
def list_map_locations(
    ctx,
    map_id: int,
    q: int | None = None,
    r: int | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List the locations of one map, with their encounters.

    Send both `q` and `r` to read one tile, or neither to read the whole map.
    Rows are ordered by tile `r`, `q`, then name. Each row has `id`, `name`,
    `q`, `r`, `band` (`{key, label}` or null), `player_notes`,
    `revealed_to_club` and `encounters` (`{id, date, text}`, oldest first).
    Game masters and club admins also get `gm_notes` and `is_starter`, and see
    every location. Players see only locations their characters found or a
    game master showed to the club, on tiles they can see.
    """
    if (q is None) != (r is None):
        raise ToolError("Send both q and r, or neither.")
    hex_map = _get_map(ctx, map_id)
    editor = is_map_editor(ctx.user, ctx.club)
    qs = Location.objects.filter(tile__map=hex_map).select_related("tile")
    if q is not None:
        qs = qs.filter(tile__q=q, tile__r=r)
    if not editor:
        membership = Membership.objects.current().filter(user=ctx.user, club=ctx.club).first()
        if membership is None:
            characters = Character.objects.none()
        else:
            characters = (
                Character.objects.for_club(ctx.club).filter(owner=membership).not_archived()
            )
        visible = visible_positions(hex_map, characters)
        allowed = found_location_ids(characters) | revealed_location_ids(hex_map)
        keep = [
            pk
            for pk, tq, tr in qs.values_list("pk", "tile__q", "tile__r")
            if pk in allowed and (tq, tr) in visible
        ]
        qs = qs.filter(pk__in=keep)
    qs = qs.prefetch_related(
        Prefetch(
            "encounters",
            queryset=Encounter.objects.order_by(F("date").asc(nulls_last=True), "pk"),
        )
    ).order_by("tile__r", "tile__q", "name", "pk")
    rows, meta = paginate(qs, limit, offset)
    out = []
    for loc in rows:
        row = {
            "id": loc.pk,
            "name": loc.name,
            "q": loc.tile.q,
            "r": loc.tile.r,
            "band": (
                {"key": loc.target_band, "label": loc.get_target_band_display()}
                if loc.target_band
                else None
            ),
            "player_notes": loc.player_notes,
            "revealed_to_club": loc.revealed_to_club,
            "encounters": [
                {
                    "id": e.pk,
                    "date": e.date.isoformat() if e.date else None,
                    "text": e.description,
                }
                for e in loc.encounters.all()
            ],
        }
        if editor:
            row["gm_notes"] = loc.gm_notes
            row["is_starter"] = loc.is_starter
        out.append(row)
    return {"map_id": hex_map.pk, "locations": out, **meta}
