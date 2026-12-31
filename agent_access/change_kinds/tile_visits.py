"""Review visits to one map tile and undo only the visits created at approval."""

from datetime import date

from django.utils import timezone

from agent_access.mcp.limits import MAX_INT
from map.models import TileVisit
from map.services import record_visits
from play_sessions.core import to_club_local
from player_characters.models import Character

from . import register
from .base import ChangeKind, DiffRow, fail, is_whole, reject_unknown
from .map_location import _map


def _characters(club, ids, *, lock=False):
    characters = Character.objects.for_club(club).not_archived()
    if lock:
        characters = characters.select_for_update()
    by_id = characters.in_bulk(ids)
    if len(by_id) != len(ids):
        fail({"character_ids": "Choose active characters in this club."})
    return [by_id[pk] for pk in ids]


def validate(club, raw):
    reject_unknown(raw, ("map_id", "q", "r", "character_ids", "date"))
    world = _map(club, raw)
    for key in ("q", "r"):
        if not is_whole(raw.get(key)) or abs(raw[key]) > MAX_INT:
            fail({key: f"{key} must be a whole number between {-MAX_INT} and {MAX_INT}."})

    ids = raw.get("character_ids")
    if (
        not isinstance(ids, list)
        or not 1 <= len(ids) <= 100
        or any(not is_whole(pk) or not 0 < pk <= 2**63 - 1 for pk in ids)
        or len(set(ids)) != len(ids)
    ):
        fail({"character_ids": "Give 1 to 100 distinct character IDs."})
    _characters(club, ids)

    day = raw.get("date", "")
    if day == "":
        day = to_club_local(club, timezone.now()).date().isoformat()
    else:
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except (TypeError, ValueError):
            fail({"date": "Use YYYY-MM-DD for the date."})

    existing = set(
        world.visits.filter(character_id__in=ids, q=raw["q"], r=raw["r"]).values_list(
            "character_id", flat=True
        )
    )
    remaining = [pk for pk in ids if pk not in existing]
    if not remaining:
        fail({"character_ids": "Every character already has a visit recorded on this tile."})
    return {**raw, "character_ids": remaining, "date": day}


def snapshot(club, data):
    characters = _characters(club, data["character_ids"])
    return {"map_name": _map(club, data).name, "names": [c.name for c in characters]}


def apply(change, actor):
    data = change.effective_payload
    world = _map(change.club, data, lock=True)
    characters = _characters(change.club, data["character_ids"], lock=True)
    visits = record_visits(
        world, data["q"], data["r"], characters, date.fromisoformat(data["date"])
    )
    change.applied = {"visit_ids": [visit.pk for visit in visits]}
    return world


def undo(change, actor):
    TileVisit.objects.for_club(change.club).filter(pk__in=change.applied["visit_ids"]).delete()


def diff(change):
    if not change.before:
        return []
    data = change.effective_payload
    return [
        DiffRow("Tile", "—", f"{change.before['map_name']}, tile ({data['q']}, {data['r']})"),
        DiffRow("Characters", "—", ", ".join(change.before["names"])),
        DiffRow("Date", "—", data["date"]),
    ]


register(
    ChangeKind(
        key="tile_visits",
        label="Record visits",
        feature="map",
        game_master_kind=True,
        validate=validate,
        snapshot=snapshot,
        apply=apply,
        undo=undo,
        diff=diff,
    )
)
