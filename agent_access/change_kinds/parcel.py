"""GM and club admin proposals for loot parcels."""

from django.db import transaction
from django.db.models import Q

from items.models import Item
from ledger.coins import format_coins
from ledger.models import LootParcel, LootParcelLine
from ledger.parcels import DUPLICATE_ITEM, DUPLICATE_NAME, MAX_LINES, NOT_EMPTY
from map.models import Location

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
    yes_no,
)
from .edition_names import pending_payloads

FIELDS = ("name", "kind", "one_time", "coins", "location_id")
DEFAULTS = {
    "kind": LootParcel.Kind.EACH,
    "one_time": False,
    "coins": 0,
    "location_id": None,
}


def _lines(club, lines, parcel):
    if not isinstance(lines, list) or len(lines) > MAX_LINES:
        fail({"lines": f"Send a list of at most {MAX_LINES} items."})
    ids = set()
    for line in lines:
        if not isinstance(line, dict) or set(line) != {"item_id", "quantity"}:
            fail({"lines": "Each line needs an item_id and quantity."})
        if any(not is_whole(n) or not 1 <= n <= 2_147_483_647 for n in line.values()):
            fail({"lines": "Item ids and quantities must be positive whole numbers."})
        if line["item_id"] in ids:
            fail({"lines": DUPLICATE_ITEM})
        ids.add(line["item_id"])
    allowed = Q(retired=False)
    if parcel:
        allowed |= Q(pk__in=parcel.lines.values("item_id"))
    if Item.objects.for_club(club).filter(allowed, pk__in=ids).count() != len(ids):
        fail({"lines": "Choose an active item from this club."})


def _validate(club, raw, parcel=None):
    reject_unknown(raw, (*FIELDS, "lines", "parcel_id") if parcel else (*FIELDS, "lines"))
    data = dict(raw) if parcel else {**DEFAULTS, "lines": [], **raw}
    if "name" in data or not parcel:
        name = data.get("name")
        data["name"] = validate_name(name if isinstance(name, str) else "", max_len=100)
        matches = LootParcel.objects.for_club(club).filter(name__iexact=data["name"])
        if parcel:
            matches = matches.exclude(pk=parcel.pk)
        if matches.exists():
            fail({"name": DUPLICATE_NAME})
    if "kind" in data and data["kind"] not in LootParcel.Kind.values:
        fail({"kind": "Choose each or shared."})
    if "one_time" in data and not isinstance(data["one_time"], bool):
        fail({"one_time": "One-time must be true or false."})
    coins = data.get("coins", parcel.coins if parcel else 0)
    if not is_whole(coins) or not 0 <= coins <= 2_147_483_647:
        fail({"coins": "Coins must be a whole number, 0 or more."})
    location = data.get("location_id")
    if location is not None and (
        not is_whole(location) or not Location.objects.for_club(club).filter(pk=location).exists()
    ):
        fail({"location_id": "Choose a location in this club."})
    if "lines" in data:
        _lines(club, data["lines"], parcel)
    has_lines = bool(data["lines"]) if "lines" in data else parcel.lines.exists()
    if not coins and not has_lines:
        fail({"__all__": NOT_EMPTY})
    return data


def _find(club, parcel_id, *, lock=False):
    parcels = LootParcel.objects.for_club(club)
    if lock:
        parcels = parcels.select_for_update()
    return parcels.filter(pk=parcel_id).first()


def _editable(club, payload, *, lock=False):
    pk = payload.get("parcel_id")
    if not is_whole(pk):
        fail({"parcel_id": "Send a whole number for parcel_id."})
    parcel = _find(club, pk, lock=lock)
    if parcel is None:
        fail({"parcel_id": "The parcel does not exist."})
    if parcel.is_given_out:
        fail({"parcel_id": f"{parcel.name} was already given out."})
    return parcel


def validate_update(club, raw):
    parcel = _editable(club, raw)
    if set(raw) == {"parcel_id"}:
        fail({"__all__": "Send at least one field to change."})
    return _validate(club, raw, parcel)


def _pending_clash(club, cleaned, exclude_ids):
    if "name" not in cleaned:
        return {}
    for _, _, payload in pending_payloads(club, ("parcel_create",), exclude_ids):
        if cleaned["name"].casefold() == payload.get("name", "").casefold():
            return {"name": "A pending proposal already creates a parcel with this name."}
    return {}


def _state(parcel):
    return {
        **{key: getattr(parcel, key) for key in FIELDS},
        "lines": list(parcel.lines.order_by("pk").values("item_id", "quantity")),
    }


def snapshot(club, cleaned):
    parcel = _find(club, cleaned["parcel_id"])
    return _state(parcel) if parcel else {}


def _write(parcel, data):
    for field in FIELDS:
        if field in data:
            setattr(parcel, field, data[field])
    parcel.save()
    if "lines" in data:
        parcel.lines.all().delete()
        LootParcelLine.objects.bulk_create(
            [LootParcelLine(parcel=parcel, **line) for line in data["lines"]]
        )


def apply(change, actor):
    with transaction.atomic():
        payload = change.effective_payload
        parcel = None
        if change.kind == "parcel_update":
            parcel = _editable(change.club, payload, lock=True)
            if _state(parcel) != change.before:
                raise ChangeInvalid("The parcel changed after the proposal was made.")
        data = _validate(change.club, payload, parcel)
        if parcel is None:
            parcel = LootParcel(club=change.club, created_by=actor)
        _write(parcel, data)
        change.applied = _state(parcel)
        return parcel


def undo(change, actor):
    with transaction.atomic():
        if change.status != change.Status.APPROVED:
            raise ChangeNotUndoable("Only approved changes can be undone.")
        parcel = _find(change.club, change.target_id, lock=True)
        if parcel is None:
            raise ChangeNotUndoable("The parcel no longer exists.")
        if parcel.is_given_out:
            raise ChangeNotUndoable(f"{parcel.name} was already given out.")
        if _state(parcel) != change.applied:
            raise ChangeNotUndoable("The parcel changed after approval.")
        if change.kind == "parcel_create":
            parcel.delete()
            return
        try:
            _write(parcel, _validate(change.club, change.before, parcel))
        except ChangeInvalid as exc:
            raise ChangeNotUndoable(str(exc)) from exc


def _display(club, key, value):
    if key == "kind":
        return LootParcel.Kind(value).label
    if key == "one_time":
        return yes_no(value)
    if key == "coins":
        return format_coins(value)
    if key == "lines":
        items = Item.objects.for_club(club).in_bulk(row["item_id"] for row in value)
        names = {pk: item.name for pk, item in items.items()}
        return fmt_value(
            ", ".join(
                f"{row['quantity']} x {names.get(row['item_id'], 'Missing item')}" for row in value
            )
        )
    if key == "location_id":
        if value is None:
            return "Not placed"
        location = (
            Location.objects.for_club(club).select_related("tile__map").filter(pk=value).first()
        )
        return f"{location.tile.map.name}: {location.name}" if location else "Not placed"
    return fmt_value(value)


def diff(change):
    before = change.before or {}
    payload = change.effective_payload or {}
    labels = {
        "name": "Name",
        "kind": "Type",
        "one_time": "One-time",
        "coins": "Coins",
        "lines": "Items",
        "location_id": "Found at",
    }
    return [
        DiffRow(
            label,
            _display(change.club, key, before[key]) if key in before else "—",
            _display(change.club, key, payload[key]),
        )
        for key, label in labels.items()
        if key in payload
    ]


parcel_create = ChangeKind(
    key="parcel_create",
    label="Create loot parcel",
    game_master_kind=True,
    validate=_validate,
    snapshot=lambda club, cleaned: {},
    apply=apply,
    undo=undo,
    diff=diff,
    pending_clash=_pending_clash,
)
parcel_update = ChangeKind(
    key="parcel_update",
    label="Change loot parcel",
    game_master_kind=True,
    validate=validate_update,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
    pending_clash=_pending_clash,
)
register(parcel_create)
register(parcel_update)
