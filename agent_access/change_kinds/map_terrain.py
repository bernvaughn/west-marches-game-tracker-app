"""The map_terrain change kind: set or clear terrain on many tiles of one map."""

from collections import defaultdict

from agent_access.mcp.limits import MAX_INT, MAX_TERRAIN_TILES
from map.models import HexMap
from map.terrain import TERRAIN_BY_KEY, terrain_label

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value

FIELDS = ("map_id", "tiles")
TILE_FIELDS = ("q", "r", "terrain")
STALE = "This map changed since it was proposed. Re-propose it."


def _pos(q, r) -> str:
    return f"{q},{r}"


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and abs(value) <= MAX_INT


def _find_map(club, raw_id, lock=False):
    if not isinstance(raw_id, int) or isinstance(raw_id, bool):
        raise ChangeInvalid("map_id must be a whole number.")
    qs = HexMap.objects.filter(club=club, pk=raw_id)
    if lock:
        qs = qs.select_for_update()
    hex_map = qs.first()
    if hex_map is None:
        raise ChangeInvalid(f"No map with id {raw_id} in this club.")
    return hex_map


def _current(hex_map, positions) -> dict:
    """Return {"q,r": terrain} for the positions, "" where no tile exists."""
    wanted = set(positions)
    result = dict.fromkeys(wanted, "")
    for q, r, terrain in hex_map.tiles.values_list("q", "r", "terrain"):
        key = _pos(q, r)
        if key in wanted:
            result[key] = terrain
    return result


def _group(items) -> dict:
    """Group (q, r, terrain) triples into {terrain: [(q, r), ...]}."""
    grouped = defaultdict(list)
    for q, r, terrain in items:
        grouped[terrain].append((q, r))
    return grouped


def _restore(hex_map, positions_to_terrain: dict) -> None:
    from map import services

    items = []
    for key, terrain in positions_to_terrain.items():
        q, r = (int(part) for part in key.split(","))
        items.append((q, r, terrain))
    for terrain, positions in _group(items).items():
        services.set_terrain(hex_map, positions, terrain)


def _validate_tile(index, tile, seen, errors):
    prefix = f"tiles[{index}]"
    if not isinstance(tile, dict):
        errors[prefix] = f"{prefix} must be an object with q, r and terrain."
        return None
    unknown = set(tile) - set(TILE_FIELDS)
    if unknown:
        errors[prefix] = f"Unknown fields in {prefix}: {', '.join(sorted(unknown))}"
    ok = True
    for axis in ("q", "r"):
        if not _is_int(tile.get(axis)):
            errors[f"{prefix}.{axis}"] = f"{prefix}.{axis} must be a whole number."
            ok = False
    terrain = tile.get("terrain")
    if not isinstance(terrain, str):
        errors[f"{prefix}.terrain"] = f"{prefix}.terrain must be a terrain key or empty."
        ok = False
    else:
        terrain = terrain.strip()
        if terrain and terrain not in TERRAIN_BY_KEY:
            allowed = ", ".join(TERRAIN_BY_KEY)
            errors[f"{prefix}.terrain"] = (
                f"{prefix}.terrain {terrain!r} is not a terrain. Allowed: {allowed}, or empty."
            )
            ok = False
    if not ok:
        return None
    position = (tile["q"], tile["r"])
    if position in seen:
        errors[prefix] = f"Position ({tile['q']}, {tile['r']}) appears more than once."
        return None
    seen.add(position)
    return {"q": tile["q"], "r": tile["r"], "terrain": terrain}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return {"map_id", "tiles"}. Collects every error."""
    if not isinstance(raw, dict):
        raise ChangeInvalid("Payload must be an object.")
    errors = {}
    unknown = set(raw) - set(FIELDS)
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"

    try:
        hex_map = _find_map(club, raw.get("map_id"))
        map_id = hex_map.pk
    except ChangeInvalid as exc:
        errors["map_id"] = str(exc)
        map_id = None

    tiles = raw.get("tiles")
    cleaned = []
    if not isinstance(tiles, list) or not tiles:
        errors["tiles"] = f"tiles must be a list of 1 to {MAX_TERRAIN_TILES} tiles."
    else:
        if len(tiles) > MAX_TERRAIN_TILES:
            errors["tiles"] = f"At most {MAX_TERRAIN_TILES} tiles per proposal."
        seen = set()
        for index, tile in enumerate(tiles):
            item = _validate_tile(index, tile, seen, errors)
            if item is not None:
                cleaned.append(item)

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)
    return {"map_id": map_id, "tiles": cleaned}


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot of the map's current terrain at each proposed position."""
    hex_map = HexMap.objects.filter(club=club, pk=cleaned["map_id"]).first()
    if hex_map is None:
        return {}
    keys = [_pos(t["q"], t["r"]) for t in cleaned["tiles"]]
    return {"map_id": hex_map.pk, "tiles": _current(hex_map, keys)}


def apply(change, actor):
    """Set terrain on every tile, once per distinct terrain. Refuses on a stale snapshot."""
    from map import services

    payload = change.effective_payload
    hex_map = _find_map(change.club, payload["map_id"], lock=True)
    tiles = payload["tiles"]
    keys = [_pos(t["q"], t["r"]) for t in tiles]
    current = _current(hex_map, keys)
    before = change.before or {}
    snap = before.get("tiles", {}) if before.get("map_id") == hex_map.pk else {}
    for key in keys:
        if key in snap and current[key] != snap[key]:
            raise ChangeInvalid(STALE)

    services_before = {key: snap.get(key, current[key]) for key in keys}
    for terrain, positions in _group((t["q"], t["r"], t["terrain"]) for t in tiles).items():
        services.set_terrain(hex_map, positions, terrain)

    change.applied = {
        "map_id": hex_map.pk,
        "before": services_before,
        "tiles": {_pos(t["q"], t["r"]): t["terrain"] for t in tiles},
    }
    change.target = hex_map
    return hex_map


def undo(change, actor) -> None:
    """Restore the previous terrain when every tile still equals what was applied."""
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    applied = change.applied or {}
    try:
        hex_map = _find_map(change.club, applied.get("map_id"), lock=True)
    except ChangeInvalid as exc:
        raise ChangeNotUndoable("The map no longer exists") from exc
    expected = applied.get("tiles", {})
    current = _current(hex_map, expected)
    if any(current[key] != terrain for key, terrain in expected.items()):
        raise ChangeNotUndoable("The map was edited after this change was approved")
    _restore(hex_map, applied.get("before", {}))


def _label(terrain) -> str:
    return fmt_value(terrain_label(terrain) if terrain else "")


def diff(change) -> list[DiffRow]:
    """One row per tile: before and after as terrain names."""
    payload = change.effective_payload or {}
    tiles = payload.get("tiles", [])
    applied = change.applied or {}
    before = change.before or {}
    old = applied.get("before")
    if old is None and before.get("map_id") == payload.get("map_id"):
        old = before.get("tiles", {})
    old = old or {}
    live = None
    rows = []
    for tile in tiles:
        key = _pos(tile["q"], tile["r"])
        if key in old:
            was = old[key]
        else:
            if live is None:
                hex_map = HexMap.objects.filter(club=change.club, pk=payload.get("map_id")).first()
                live = _current(hex_map, [_pos(t["q"], t["r"]) for t in tiles]) if hex_map else {}
            was = live.get(key, "")
        rows.append(
            DiffRow(
                label=f"({tile['q']}, {tile['r']})",
                before=_label(was),
                after=_label(tile["terrain"]),
            )
        )
    return rows


map_terrain = ChangeKind(
    key="map_terrain",
    label="Map terrain",
    feature="map",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(map_terrain)
