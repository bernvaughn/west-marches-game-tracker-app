"""Shared helpers for the rotation change kinds.

Not a registered change kind itself. Holds the field list, the rotation field
reader, the rotation lookup, shop validation, and the shop-name lookup used by
create/update/retire. Reuses the date parsing and validation helpers from
downtime_action.py.
"""

from .base import ChangeInvalid
from .downtime_action import _date_iso

FIELDS = ["name", "start_date", "end_date", "shops"]


def rotation_fields(rotation) -> dict:
    """Read a Rotation's proposal fields as JSON-safe values.

    Shops are returned as [{"shop_id": n}, ...] sorted by id.
    """
    return {
        "name": rotation.name,
        "start_date": _date_iso(rotation.open_date),
        "end_date": _date_iso(rotation.close_date),
        "shops": [{"shop_id": shop.id} for shop in rotation.shops.all().order_by("id")],
    }


def find_rotation(club, rotation_id):
    """Return the rotation in the club with this id, or None."""
    from shops.models import Rotation

    return Rotation.objects.for_club(club).filter(pk=rotation_id).first()


def validate_rotation_id(value):
    """Validate rotation_id: required, a whole number."""
    if value is None:
        raise ChangeInvalid(
            "rotation_id is required.", errors={"rotation_id": "rotation_id is required."}
        )
    if isinstance(value, bool) or not isinstance(value, int):
        raise ChangeInvalid(
            "rotation_id must be a whole number.",
            errors={"rotation_id": "rotation_id must be a whole number."},
        )
    return value


def validate_shops(club, raw):
    """Validate and clean the shops list.

    Returns a list of {"shop_id": n}, de-duplicated and sorted by id.
    Accepts bare ints and {"shop_id": n} objects. Lists every unknown or
    other-club id in a single message.
    """
    from shops.models import Shop

    errors = {}
    cleaned = []
    seen = set()

    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ChangeInvalid("Shops must be a list.", errors={"shops": "Shops must be a list."})
    if len(raw) == 0:
        raise ChangeInvalid(
            "At least one shop is required.",
            errors={"shops": "At least one shop is required."},
        )

    all_shops = Shop.objects.in_bulk()
    club_shop_ids = set(Shop.objects.for_club(club).values_list("id", flat=True))

    unknown = []
    other_club = []

    for index, item in enumerate(raw):
        prefix = f"shops[{index}]"
        if isinstance(item, dict):
            shop_id = item.get("shop_id")
        elif isinstance(item, bool) or not isinstance(item, int):
            errors[prefix] = f"{prefix} must be a shop id or an object with shop_id."
            continue
        else:
            shop_id = item

        if isinstance(shop_id, bool) or not isinstance(shop_id, int):
            errors[prefix] = f"{prefix} shop_id must be a whole number."
            continue

        if shop_id not in all_shops:
            unknown.append(shop_id)
        elif shop_id not in club_shop_ids:
            other_club.append(shop_id)
        elif shop_id in seen:
            # Silently de-duplicate.
            continue
        else:
            seen.add(shop_id)
            cleaned.append({"shop_id": shop_id})

    messages = []
    if unknown:
        messages.append(f"Unknown shop id(s): {', '.join(map(str, sorted(unknown)))}.")
    if other_club:
        messages.append(f"Shop(s) not in this club: {', '.join(map(str, sorted(other_club)))}.")
    if messages:
        errors["shops"] = " ".join(messages)
    if errors:
        raise ChangeInvalid("Shops validation failed", errors=errors)

    cleaned.sort(key=lambda s: s["shop_id"])
    return cleaned


def shop_names(club, ids):
    """Return {shop_id: name} for the given ids in this club.

    Missing ids map to None so callers can render "shop #id".
    """
    from shops.models import Shop

    rows = Shop.objects.for_club(club).in_bulk(ids)
    return {shop_id: (rows[shop_id].name if shop_id in rows else None) for shop_id in ids}


def shop_labels(change, shops):
    """Return [(key, name)] for a rotation's shops.

    ``shop_id`` entries resolve to real shop names. ``shop_ref`` entries
    (bundle refs) resolve to the sibling bundle child's name, looked up through
    ``change.parent.children`` by temp id, or fall back to the temp id when the
    change is unsaved or has no sibling.
    """
    club = change.club
    rows = []
    shop_ids = [s.get("shop_id") for s in shops if s.get("shop_id") is not None]
    names = shop_names(club, shop_ids) if shop_ids else {}
    for s in shops:
        shop_id = s.get("shop_id")
        shop_ref = s.get("shop_ref")
        if shop_ref is not None:
            # A ref has no permanent id yet; print no id suffix for it.
            rows.append((None, _shop_ref_name(change, shop_ref)))
        elif shop_id is not None:
            rows.append((shop_id, names.get(shop_id) or f"shop #{shop_id}"))
        else:
            rows.append((None, "—"))
    return rows


def _shop_ref_name(change, shop_ref):
    """Resolve a shop_ref to the sibling bundle child's name, or the temp id."""
    parent = getattr(change, "parent", None)
    if parent is not None:
        sibling = parent.children.filter(temp_id=shop_ref).first()
        if sibling is not None:
            return (sibling.payload or {}).get("name", shop_ref)
    return shop_ref
