"""The rotation_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import _date_iso, _parse_date, validate_dates, validate_name
from .rotation import (
    FIELDS,
    find_rotation,
    rotation_fields,
    shop_names,
    validate_rotation_id,
    validate_shops,
)

EDITABLE = ["name", "start_date", "end_date", "shops"]

FIELD_LABELS = {
    "name": "Name",
    "start_date": "Start date",
    "end_date": "End date",
    "shops": "Shops",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: rotation_id plus the fields to change.

    - Rejects unknown keys
    - rotation_id required (a whole number) and identifies the rotation
    - Accepts named fields to change: name, start_date, end_date, shops
    - `shops` replaces the full shop list
    - `start_date` cannot be cleared; `end_date: ""` clears it
    - At least one field must be provided
    - End not before start (merged with existing values)

    Collects all errors and raises once with an errors dict.
    """
    errors = {}

    unknown = set(raw.keys()) - set(FIELDS) - {"rotation_id"}
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"

    try:
        rotation_id = validate_rotation_id(raw.get("rotation_id"))
    except ChangeInvalid as exc:
        errors["rotation_id"] = str(exc)
        rotation_id = None

    rotation = None
    if rotation_id:
        rotation = find_rotation(club, rotation_id)
        if rotation is None:
            errors["rotation_id"] = f"No rotation with id {rotation_id} in this club."

    provided = [field for field in EDITABLE if field in raw]
    if not provided:
        message = "At least one of name, start_date, end_date or shops must be provided."
        errors["__all__"] = message

    cleaned = {}
    if rotation_id:
        cleaned["rotation_id"] = rotation_id

    if "name" in raw:
        try:
            cleaned["name"] = validate_name(raw["name"])
        except ChangeInvalid as exc:
            errors["name"] = str(exc)

    start_date = rotation.open_date if rotation else None
    end_date = rotation.close_date if rotation else None

    if "start_date" in raw:
        try:
            start_date = _parse_date(raw["start_date"])
            if start_date is None:
                errors["start_date"] = "The start date cannot be cleared."
            else:
                cleaned["start_date"] = _date_iso(start_date)
        except ChangeInvalid as exc:
            errors["start_date"] = str(exc)

    if "end_date" in raw:
        try:
            end_date = _parse_date(raw["end_date"])
            cleaned["end_date"] = _date_iso(end_date)
        except ChangeInvalid as exc:
            errors["end_date"] = str(exc)

    if rotation and ("start_date" in raw or "end_date" in raw):
        try:
            validate_dates(start_date, end_date)
        except ChangeInvalid as exc:
            errors["end_date"] = str(exc)

    if "shops" in raw:
        try:
            cleaned["shops"] = validate_shops(club, raw["shops"])
        except ChangeInvalid as exc:
            shop_errors = getattr(exc, "errors", {})
            if shop_errors:
                errors.update(shop_errors)
            else:
                errors["shops"] = str(exc)

    if errors:
        first_error = next(iter(errors.values()))
        raise ChangeInvalid(first_error, errors=errors)

    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Current field values of the rotation, including its shop list."""
    rotation_id = cleaned.get("rotation_id")
    rotation = find_rotation(club, rotation_id) if rotation_id else None
    if rotation is None:
        return {}
    return rotation_fields(rotation)


def apply(change, actor):
    """Update the named fields of the rotation, store `applied`, return it.

    Refuses (ChangeInvalid) if the rotation's current fields or shop list no
    longer match the snapshot taken at proposal time ("changed since proposal").
    Re-checks that the shops still exist in the club.
    """
    from shops.models import Rotation, Shop

    rotation_id = change.effective_payload["rotation_id"]
    rotation = Rotation.objects.for_club(change.club).filter(pk=rotation_id).first()
    if rotation is None:
        raise ChangeInvalid(f"No rotation with id {rotation_id} in this club.")

    # Stale check: current fields and shop list must match the snapshot.
    current = rotation_fields(rotation)
    if current != change.before:
        raise ChangeInvalid(
            "This rotation changed since it was proposed. Open it again and re-propose.",
        )

    payload = change.effective_payload
    if "name" in payload:
        rotation.name = payload["name"]
    if "start_date" in payload:
        rotation.open_date = _parse_date(payload["start_date"])
    if "end_date" in payload:
        rotation.close_date = _parse_date(payload["end_date"])
    if "shops" in payload:
        shop_ids = [s["shop_id"] for s in payload["shops"]]
        # Re-check that every shop id is still in the club.
        existing_ids = set(
            Shop.objects.for_club(change.club).filter(pk__in=shop_ids).values_list("pk", flat=True)
        )
        missing = [sid for sid in shop_ids if sid not in existing_ids]
        if missing:
            msg = f"Shop(s) no longer exist in this club: {', '.join(map(str, sorted(missing)))}"
            raise ChangeInvalid(
                msg,
                errors={"shops": msg},
            )
        rotation.shops.set(shop_ids)
    rotation.save()

    change.applied = rotation_fields(rotation)
    change.target = rotation
    return rotation


def undo(change, actor) -> None:
    """Restore the snapshot if the rotation exists and is untouched.

    Refuses if the scalar fields or the shop list differ from `applied`.
    Restores the scalar fields and the shop list from `before`.
    """
    from shops.models import Rotation

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    rotation_id = change.effective_payload["rotation_id"]
    rotation = Rotation.objects.for_club(change.club).filter(pk=rotation_id).first()
    if rotation is None:
        raise ChangeNotUndoable("The rotation no longer exists")

    if rotation_fields(rotation) != change.applied:
        raise ChangeNotUndoable("The rotation was edited after it was updated")

    before = change.before or {}
    if "name" in before:
        rotation.name = before["name"]
    if "start_date" in before:
        rotation.open_date = _parse_date(before["start_date"])
    if "end_date" in before:
        rotation.close_date = _parse_date(before["end_date"])
    if "shops" in before:
        shop_ids = [s["shop_id"] for s in before["shops"]]
        rotation.shops.set(shop_ids)
    rotation.save()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field: before = snapshot, after = payload
    (falling back to before when a field is not being changed)."""
    rows = []
    before = change.before or {}
    payload = change.effective_payload or {}
    for field in EDITABLE:
        rows.append(
            DiffRow(
                label=FIELD_LABELS[field],
                before=_fmt(before.get(field), field, change.club),
                after=_fmt(payload.get(field, before.get(field)), field, change.club),
            )
        )
    return rows


def _fmt(value, field, club):
    if value is None or value == "":
        if field == "end_date":
            return "No close date"
        if field == "shops":
            return "—"
        return "—"
    if field == "shops":
        shop_ids = [s["shop_id"] for s in value]
        names = shop_names(club, shop_ids)
        return ", ".join(f"{names.get(sid) or f'shop #{sid}'}" for sid in shop_ids)
    return str(value)


def _fmt_shops(club, shops):
    if not shops:
        return "—"
    shop_ids = [s["shop_id"] for s in shops]
    names = shop_names(club, shop_ids)
    return ", ".join(f"{names.get(sid) or f'shop #{sid}'}" for sid in shop_ids)


rotation_update = ChangeKind(
    key="rotation_update",
    label="Update rotation",
    feature="shops",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(rotation_update)
