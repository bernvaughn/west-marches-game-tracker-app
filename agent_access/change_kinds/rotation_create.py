"""The rotation_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import _date_iso, _parse_date, validate_dates, validate_name
from .rotation import FIELDS, rotation_fields, shop_names, validate_shops

LABELS = {
    "name": "Name",
    "start_date": "Start date",
    "end_date": "End date",
    "shops": "Shops",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of the rotation fields.

    - Rejects unknown keys
    - Name required (trimmed, max 200)
    - Parses start/end dates; end not before start; past dates allowed
    - `shops` is a list of {"shop_id": n} (bare ints accepted), at least one,
      all in this club, de-duplicated and sorted

    Collects all errors and raises once with an errors dict.
    """
    errors = {}

    unknown = set(raw.keys()) - set(FIELDS)
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"

    try:
        name = validate_name(raw.get("name"))
    except ChangeInvalid as exc:
        errors["name"] = str(exc)
        name = None

    try:
        start_date, end_date = validate_dates(raw.get("start_date"), raw.get("end_date"))
    except ChangeInvalid as exc:
        errors["end_date"] = str(exc)
        start_date = end_date = None

    shops_raw = raw.get("shops")
    try:
        shops = validate_shops(club, shops_raw)
    except ChangeInvalid as exc:
        shop_errors = getattr(exc, "errors", {})
        if shop_errors:
            errors.update(shop_errors)
        else:
            errors["shops"] = str(exc)
        shops = []

    if errors:
        first_error = next(iter(errors.values()))
        raise ChangeInvalid(first_error, errors=errors)

    return {
        "name": name,
        "start_date": _date_iso(start_date),
        "end_date": _date_iso(end_date),
        "shops": shops,
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new rotation."""
    return {}


def apply(change, actor):
    """Create the Rotation, store `applied`, return it.

    Re-checks that the shops still exist in the club.
    """
    from shops.models import Rotation, Shop

    payload = change.effective_payload

    # Re-check that every shop id is still in the club.
    shop_ids = [s["shop_id"] for s in payload["shops"]]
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

    rotation = Rotation.objects.create(
        club=change.club,
        name=payload["name"],
        open_date=_parse_date(payload["start_date"]),
        close_date=_parse_date(payload["end_date"]),
    )
    rotation.shops.set(shop_ids)

    change.applied = rotation_fields(rotation)
    change.target = rotation
    return rotation


def undo(change, actor) -> None:
    """Delete the rotation if it is approved, exists, and untouched.

    Refuses if the rotation no longer matches `applied` (edited after
    creation). Deleting also clears the many-to-many shop links.
    """
    from shops.models import Rotation

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    rotation = (
        Rotation.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=change.target_id)
        .first()
    )
    if rotation is None:
        raise ChangeNotUndoable("The rotation no longer exists")

    if rotation_fields(rotation) != change.applied:
        raise ChangeNotUndoable("The rotation was edited after it was created")

    rotation.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field; before is "—" for a new rotation."""
    rows = []
    payload = change.effective_payload or {}
    rows.append(
        DiffRow(
            label=LABELS["name"],
            before="—",
            after=payload.get("name", "—"),
        )
    )
    rows.append(
        DiffRow(
            label=LABELS["start_date"],
            before="—",
            after=_fmt_date(payload.get("start_date")),
        )
    )
    rows.append(
        DiffRow(
            label=LABELS["end_date"],
            before="—",
            after=_fmt_end(payload.get("end_date")),
        )
    )
    rows.append(
        DiffRow(
            label=LABELS["shops"],
            before="—",
            after=_fmt_shops(change.club, payload.get("shops", [])),
        )
    )
    return rows


def _fmt_date(value):
    if value is None or value == "":
        return "—"
    return str(value)


def _fmt_end(value):
    if value is None or value == "":
        return "No close date"
    return str(value)


def _fmt_shops(club, shops):
    if not shops:
        return "—"
    parts = []
    shop_ids = [s.get("shop_id") for s in shops if s.get("shop_id") is not None]
    names = shop_names(club, shop_ids) if shop_ids else {}
    for s in shops:
        shop_ref = s.get("shop_ref")
        if shop_ref is not None:
            parts.append(shop_ref)
        else:
            shop_id = s.get("shop_id")
            parts.append(names.get(shop_id) or f"shop #{shop_id}")
    return ", ".join(parts)


rotation_create = ChangeKind(
    key="rotation_create",
    label="Create rotation",
    feature="shops",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(rotation_create)
