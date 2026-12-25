"""Agent tools: list maps and read map terrain (story A74)."""

from typing import Any

from map import hexgrid
from map.models import HexMap, Tile
from map.terrain import TERRAINS, terrain_label
from map.visibility import is_map_editor, visible_positions_for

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
