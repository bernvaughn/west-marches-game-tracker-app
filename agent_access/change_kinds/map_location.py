"""Review and reverse edits to map locations and their encounters."""

from datetime import date

from agent_access.mcp.limits import MAX_DESCRIPTION, MAX_INT
from goals.models import GoalReward
from map.models import BANDS, Encounter, HexMap, Location
from map.services import ensure_tile, prune_tile

from . import register
from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotUndoable,
    DiffRow,
    fail,
    fmt_value,
    is_whole,
    reject_unknown,
    validate_name,
)

LABELS = {
    "name": "Name",
    "target_band": "Target band",
    "player_notes": "Player notes",
    "gm_notes": "GM notes",
}
BAND_LABELS = dict(BANDS)


def _id(data, key):
    value = data.get(key)
    if not is_whole(value) or not 0 < value <= 2**63 - 1:
        fail({key: f"{key} must be a positive whole number."})
    return value


def _map(club, data, *, lock=False):
    maps = HexMap.objects.filter(club=club, archived=False)
    if lock:
        maps = maps.select_for_update()
    obj = maps.filter(pk=_id(data, "map_id")).first()
    if not obj:
        fail({"map_id": "Choose an active map in this club."})
    return obj


def _location(club, data, *, lock=False):
    locations = (
        Location.objects.for_club(club)
        .filter(tile__map__archived=False)
        .select_related("tile__map")
    )
    if lock:
        locations = locations.select_for_update()
    loc = locations.filter(pk=_id(data, "location_id")).first()
    if not loc:
        fail({"location_id": "Choose a location on an active map in this club."})
    return loc


def _fields(raw):
    fields = {}
    for key in LABELS:
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, str):
            fail({key: f"{key} must be text."})
        if key == "name":
            value = validate_name(value)
        elif key == "target_band":
            if value and value not in BAND_LABELS:
                fail({key: "Choose a target band or leave it empty."})
        elif len(value) > MAX_DESCRIPTION:
            fail({key: f"{key} must be at most {MAX_DESCRIPTION} characters."})
        fields[key] = value
    return fields


def validate_create(club, raw):
    reject_unknown(raw, ("map_id", "q", "r", *LABELS))
    _map(club, raw)
    for key in ("q", "r"):
        if not is_whole(raw.get(key)) or abs(raw[key]) > MAX_INT:
            fail({key: f"{key} must be a whole number between {-MAX_INT} and {MAX_INT}."})
    fields = _fields(raw)
    if "name" not in fields:
        fail({"name": "Name is required."})
    return {**raw, **fields}


def validate_update(club, raw):
    reject_unknown(raw, ("location_id", *LABELS))
    loc = _location(club, raw)
    fields = _fields(raw)
    if all(getattr(loc, key) == value for key, value in fields.items()):
        fail({"location_id": "Change at least one location field."})
    return {"location_id": raw["location_id"], **fields}


def validate_encounter(club, raw):
    reject_unknown(raw, ("location_id", "text", "date"))
    _location(club, raw)
    text = raw.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_DESCRIPTION:
        fail({"text": f"Give encounter text of 1 to {MAX_DESCRIPTION} characters."})
    if raw.get("date") not in (None, ""):
        try:
            if date.fromisoformat(raw["date"]).isoformat() != raw["date"]:
                raise ValueError
        except (ValueError, TypeError):
            fail({"date": "Use YYYY-MM-DD for the date."})
    return {
        "location_id": raw["location_id"],
        "date": raw.get("date") or None,
        "text": text.strip(),
    }


def _place(world, q, r):
    return f"{world.name}, tile ({q}, {r})"


def snapshot_create(club, data):
    return {"place": _place(_map(club, data), data["q"], data["r"])}


def _state(loc):
    # Include site-only fields so undo cannot discard a later site edit.
    return {
        key: getattr(loc, key)
        for key in ("id", "tile_id", *LABELS, "color", "symbol", "revealed_to_club", "is_starter")
    }


def snapshot_location(club, data):
    return _location_snapshot(_location(club, data))


def _location_snapshot(loc):
    return {**_state(loc), "place": _place(loc.tile.map, loc.tile.q, loc.tile.r)}


def apply_create(change, actor):
    data = change.effective_payload
    world = _map(change.club, data, lock=True)
    tile = ensure_tile(world, data["q"], data["r"])
    loc = Location.objects.create(tile=tile, **_fields(data))
    change.applied = _state(loc)
    return loc


def apply_update(change, actor):
    data = change.effective_payload
    loc = _location(change.club, data, lock=True)
    if _location_snapshot(loc) != change.before:
        raise ChangeInvalid("The location changed. Propose the edit again.")
    fields = _fields(data)
    for key, value in fields.items():
        setattr(loc, key, value)
    loc.is_starter = False
    loc.save(update_fields=[*fields, "is_starter"])
    change.applied = _state(loc)
    return loc


def apply_encounter(change, actor):
    data = change.effective_payload
    loc = _location(change.club, data, lock=True)
    if (
        loc.pk != change.before["id"]
        or loc.name != change.before["name"]
        or loc.tile_id != change.before["tile_id"]
    ):
        raise ChangeInvalid("The location changed. Propose the encounter again.")
    when = date.fromisoformat(data["date"]) if data.get("date") else None
    encounter = Encounter.objects.create(location=loc, date=when, description=data["text"])
    change.applied = {
        "location_id": loc.pk,
        "date": data.get("date"),
        "text": encounter.description,
    }
    return encounter


def undo_location(change, actor):
    loc = (
        Location.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=change.target_id)
        .first()
    )
    if not loc or _state(loc) != change.applied:
        raise ChangeNotUndoable("The location changed or was deleted.")
    if change.kind == "location_update":
        for key in (*LABELS, "is_starter"):
            setattr(loc, key, change.before[key])
        loc.save(update_fields=[*LABELS, "is_starter"])
        return

    if (
        loc.credits.exists()
        or loc.found_marks.exists()
        or loc.encounters.exists()
        or loc.loot_parcels.exists()
        or loc.maprequest_set.exists()
        or loc.rumours.exists()
        or GoalReward.objects.filter(location=loc).exists()
    ):
        raise ChangeNotUndoable("Other records now use this location.")
    tile = loc.tile
    loc.delete()
    prune_tile(tile)


def undo_encounter(change, actor):
    data = change.applied
    encounter = (
        Encounter.objects.for_club(change.club)
        .select_for_update()
        .filter(
            pk=change.target_id,
            location_id=data["location_id"],
            date=data["date"],
            description=data["text"],
        )
        .first()
    )
    if not encounter:
        raise ChangeNotUndoable("The encounter changed or was deleted.")
    encounter.delete()


def _display(key, value):
    if key == "target_band":
        return BAND_LABELS.get(value, "None")
    return fmt_value(value)


def diff(change):
    before = change.before or {}
    data = change.effective_payload
    if not before:
        return []
    rows = [DiffRow("Map and tile", "—", before["place"])]
    if "location_id" in data:
        rows.append(DiffRow("Location", "—", before["name"]))
    if change.kind == "encounter_create":
        return [
            *rows,
            DiffRow("Date", "—", fmt_value(data.get("date"))),
            DiffRow("Encounter", "—", data["text"]),
        ]
    for key, label in LABELS.items():
        if key in data and data[key] != before.get(key):
            rows.append(
                DiffRow(
                    label,
                    _display(key, before[key]) if key in before else "—",
                    _display(key, data[key]),
                )
            )
    return rows


for key, label, validate, snapshot, apply, undo in (
    (
        "location_create",
        "Create location",
        validate_create,
        snapshot_create,
        apply_create,
        undo_location,
    ),
    (
        "location_update",
        "Edit location",
        validate_update,
        snapshot_location,
        apply_update,
        undo_location,
    ),
    (
        "encounter_create",
        "Add encounter",
        validate_encounter,
        snapshot_location,
        apply_encounter,
        undo_encounter,
    ),
):
    register(
        ChangeKind(
            key=key,
            label=label,
            feature="map",
            game_master_kind=True,
            validate=validate,
            snapshot=snapshot,
            apply=apply,
            undo=undo,
            diff=diff,
        )
    )
