"""Starting level grant change kind (A47).

One proposal sets flat coins and an optional coin bag for a band of levels
(2 to 20). The model keeps one row per level, so apply writes one row per
level in the band. Affected rows are snapshotted at proposal time, replaced
in one transaction at approval, and restored by undo.

A grant may cover free levels or whole existing bands. A grant that cuts
through an existing band is refused, naming both bands.
"""

from django.db import transaction

from agent_access.mcp.limits import MAX_INT, STARTING_LEVEL_MAX, STARTING_LEVEL_MIN
from items.models import Item
from starting_equipment.models import StartingEquipmentLevelCoins, StartingEquipmentTemplate

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .starting_common import (
    Band,
    active_template,
    format_cp,
    group_level_bands,
    resolve_template,
    template_for_apply,
)

KIND_KEY = "starting_level_grant"
LABEL = "Starting level grant"

BASE_KEYS = {
    "template",
    "template_id",
    "template_name",
    "active_template_id",
    "min_level",
    "max_level",
}
GRANT_KEYS = BASE_KEYS | {"coins_cp", "coin_bag_item_id"}


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def band_label(min_level, max_level) -> str:
    if _is_int(min_level) and _is_int(max_level):
        return f"Levels {min_level}-{max_level}"
    return "Level band"


def resolve_level_template(club, raw: dict):
    """Resolve the proposal template from `template` or `template_id`.

    A `template` value is matched by name first (case-insensitive), then by id
    when the value is all digits, so the remove router can pass an int id.
    Returns (template, active_template_id). A given `active_template_id` is
    kept so the review page can still report an active-template change after an
    admin edit round trip.
    """
    template_id = raw.get("template_id")
    if template_id is not None:
        if not _is_int(template_id):
            raise ChangeInvalid("template_id must be a whole number.")
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            raise ChangeInvalid(
                f"Unknown starting equipment template id {template_id} in this club."
            )
    else:
        value = raw.get("template")
        if value is None or (isinstance(value, str) and not value.strip()):
            resolved = resolve_template(club, "")
            template = resolved["template"]
        else:
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise ChangeInvalid("template must be a template name or id.")
            text = str(value).strip()
            template = (
                StartingEquipmentTemplate.objects.for_club(club).filter(name__iexact=text).first()
            )
            if template is None and text.isdigit():
                template = (
                    StartingEquipmentTemplate.objects.for_club(club).filter(pk=int(text)).first()
                )
            if template is None:
                # Raises the shared unknown-template message that lists names.
                resolve_template(club, text)

    given_active = raw.get("active_template_id")
    if given_active is not None:
        if not _is_int(given_active):
            raise ChangeInvalid("active_template_id must be a whole number.")
        active_id = given_active
    elif "active_template_id" in raw:
        active_id = None
    else:
        active = active_template(club)
        active_id = active.pk if active else None

    return template, active_id


def validate_levels(raw: dict) -> tuple[int, int]:
    min_level = raw.get("min_level")
    max_level = raw.get("max_level")
    if min_level is None:
        raise ChangeInvalid("min_level is required.")
    if max_level is None:
        raise ChangeInvalid("max_level is required.")
    for name, value in (("min_level", min_level), ("max_level", max_level)):
        if not _is_int(value):
            raise ChangeInvalid(
                f"{name} must be a whole number between {STARTING_LEVEL_MIN} and "
                f"{STARTING_LEVEL_MAX}."
            )
        if not STARTING_LEVEL_MIN <= value <= STARTING_LEVEL_MAX:
            raise ChangeInvalid(
                f"{name} must be between {STARTING_LEVEL_MIN} and {STARTING_LEVEL_MAX}."
            )
    if min_level > max_level:
        raise ChangeInvalid(f"min_level {min_level} is above max_level {max_level}.")
    return min_level, max_level


def validate_coins(raw: dict) -> int:
    coins_cp = raw.get("coins_cp")
    if coins_cp is None:
        raise ChangeInvalid("coins_cp is required.")
    if not _is_int(coins_cp):
        raise ChangeInvalid("coins_cp must be a whole number of copper.")
    if coins_cp < 0 or coins_cp > MAX_INT:
        raise ChangeInvalid(f"coins_cp must be between 0 and {MAX_INT}.")
    return coins_cp


def validate_bag(club, raw: dict) -> int | None:
    """Validate the optional coin bag item id. Returns the id or None."""
    bag_id = raw.get("coin_bag_item_id")
    if bag_id is None:
        return None
    if not _is_int(bag_id):
        raise ChangeInvalid("coin_bag_item_id must be a whole number (an item id).")
    item = Item.objects.for_club(club).filter(pk=bag_id).first()
    if item is None:
        raise ChangeInvalid(f"Unknown item id {bag_id} in this club.")
    if item.retired:
        raise ChangeInvalid(f"{item.name} is retired.")
    if not item.is_coin_bag:
        raise ChangeInvalid(f"{item.name} is not a coin bag. Pick an item with a coin range.")
    return bag_id


def rows_in_range(template, min_level: int, max_level: int, *, for_update: bool = False):
    qs = StartingEquipmentLevelCoins.objects.filter(
        template=template, level__gte=min_level, level__lte=max_level
    )
    if for_update:
        qs = qs.select_for_update()
    return qs


def row_dicts(rows) -> list[dict]:
    return [
        {"level": row.level, "coins_cp": row.coins_cp, "coin_bag_id": row.coin_bag_id}
        for row in rows
    ]


def template_rows(template) -> list[dict]:
    return row_dicts(StartingEquipmentLevelCoins.objects.filter(template=template))


def check_band_cut(template, min_level: int, max_level: int) -> None:
    """Refuse a grant range that cuts through an existing band, naming both."""
    for band in group_level_bands(template_rows(template)):
        overlaps = band.min_level <= max_level and band.max_level >= min_level
        inside = band.min_level >= min_level and band.max_level <= max_level
        if overlaps and not inside:
            raise ChangeInvalid(
                f"Proposed levels {min_level}-{max_level} cut through the existing band "
                f"{band.min_level}-{band.max_level} ({format_cp(band.coins_cp)}). "
                "Cover whole bands or free levels."
            )


def snapshot_rows(club, cleaned: dict) -> dict:
    """Snapshot the existing rows inside the proposed range."""
    template = template_for_apply(club, cleaned)
    rows = row_dicts(rows_in_range(template, cleaned["min_level"], cleaned["max_level"]))
    return {
        "min_level": cleaned["min_level"],
        "max_level": cleaned["max_level"],
        "rows": rows,
    }


def _check_not_stale(change, template) -> None:
    """Refuse when a snapshotted row changed since the proposal."""
    before = change.before or {}
    snap_min = before.get("min_level")
    snap_max = before.get("max_level")
    if snap_min is None or snap_max is None:
        return
    snapshot_rows_by_level = {row["level"]: row for row in before.get("rows", [])}
    current_rows = row_dicts(rows_in_range(template, snap_min, snap_max, for_update=True))
    current_by_level = {row["level"]: row for row in current_rows}
    for level in range(snap_min, snap_max + 1):
        if current_by_level.get(level) != snapshot_rows_by_level.get(level):
            raise ChangeInvalid(
                f"Level {level} changed since it was proposed. Open it again and re-propose."
            )


def _bag_still_valid(club, bag_id: int | None) -> None:
    if bag_id is None:
        return
    bag = Item.objects.for_club(club).filter(pk=bag_id).first()
    if bag is None or bag.retired or not bag.is_coin_bag:
        raise ChangeInvalid(
            "The coin bag is no longer available. Open the proposal again and re-propose."
        )


def apply(change, actor):
    payload = change.effective_payload or {}
    template = template_for_apply(change.club, payload)
    min_level = payload["min_level"]
    max_level = payload["max_level"]
    coins_cp = payload["coins_cp"]
    bag_id = payload.get("coin_bag_item_id")

    with transaction.atomic():
        _bag_still_valid(change.club, bag_id)
        _check_not_stale(change, template)
        # Re-run the band-cut check against current rows (covers an admin edit
        # that widened the range).
        check_band_cut(template, min_level, max_level)
        before_rows = row_dicts(rows_in_range(template, min_level, max_level))
        new_rows = [
            {"level": level, "coins_cp": coins_cp, "coin_bag_id": bag_id}
            for level in range(min_level, max_level + 1)
        ]
        rows_in_range(template, min_level, max_level).delete()
        StartingEquipmentLevelCoins.objects.bulk_create(
            [
                StartingEquipmentLevelCoins(
                    template=template,
                    level=row["level"],
                    coins_cp=row["coins_cp"],
                    coin_bag_id=row["coin_bag_id"],
                )
                for row in new_rows
            ]
        )
        change.applied = {
            "min_level": min_level,
            "max_level": max_level,
            "before_rows": before_rows,
            "rows": new_rows,
        }
        change.target = template
    return template


def undo(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    payload = change.effective_payload or {}
    template_id = payload.get("template_id")
    template = (
        StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=template_id).first()
        if _is_int(template_id)
        else None
    )
    if template is None:
        name = payload.get("template_name") or f"id={template_id}"
        raise ChangeNotUndoable(f'The template "{name}" no longer exists.')

    applied = change.applied or {}
    min_level = applied.get("min_level", payload["min_level"])
    max_level = applied.get("max_level", payload["max_level"])
    with transaction.atomic():
        current = row_dicts(rows_in_range(template, min_level, max_level, for_update=True))
        if current != (applied.get("rows") or []):
            raise ChangeNotUndoable("Level rows in this band changed after it was approved.")
        rows_in_range(template, min_level, max_level).delete()
        before_rows = applied.get("before_rows") or []
        StartingEquipmentLevelCoins.objects.bulk_create(
            [
                StartingEquipmentLevelCoins(
                    template=template,
                    level=row["level"],
                    coins_cp=row["coins_cp"],
                    coin_bag_id=row["coin_bag_id"],
                )
                for row in before_rows
            ]
        )


def validate(club, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - GRANT_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    template, active_id = resolve_level_template(club, raw)
    min_level, max_level = validate_levels(raw)
    coins_cp = validate_coins(raw)
    bag_id = validate_bag(club, raw)
    if coins_cp <= 0 and bag_id is None:
        raise ChangeInvalid("Send coins_cp above 0 or a coin bag item, or both.")
    check_band_cut(template, min_level, max_level)
    return {
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_id,
        "min_level": min_level,
        "max_level": max_level,
        "coins_cp": coins_cp,
        "coin_bag_item_id": bag_id,
    }


def snapshot(club, cleaned: dict) -> dict:
    return snapshot_rows(club, cleaned)


def _bag_id_of(row) -> int | None:
    if isinstance(row, Band):
        return row.coin_bag_id
    return row.get("coin_bag_id")


def _items_by_id(club, rows) -> dict:
    bag_ids = {bag_id for row in rows if (bag_id := _bag_id_of(row))}
    if not bag_ids:
        return {}
    return {item.pk: item for item in Item.objects.for_club(club).filter(pk__in=bag_ids)}


def band_text(band: Band, items_by_id: dict) -> str:
    text = format_cp(band.coins_cp)
    if band.coin_bag_id:
        name = items_by_id.get(band.coin_bag_id)
        text += f" + {name.name}" if name else f" + item {band.coin_bag_id}"
    return text


def after_band(payload: dict) -> Band | None:
    """The band a grant writes, or None for a remove."""
    if "coins_cp" not in payload:
        return None
    return Band(
        payload.get("min_level"),
        payload.get("max_level"),
        payload.get("coins_cp") or 0,
        payload.get("coin_bag_item_id"),
    )


def diff(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before_rows = (change.before or {}).get("rows", [])
    before_bands = group_level_bands(before_rows)
    after = after_band(payload)
    items_by_id = _items_by_id(change.club, before_rows + ([after] if after else []))
    label = band_label(payload.get("min_level"), payload.get("max_level"))

    rows: list[DiffRow] = []
    for band in before_bands:
        covered = (
            after is not None
            and after.min_level <= band.min_level
            and after.max_level >= band.max_level
        )
        rows.append(
            DiffRow(
                label=band_label(band.min_level, band.max_level),
                before=band_text(band, items_by_id),
                after=band_text(after, items_by_id) if covered else "—",
            )
        )
    if after is not None and not any(
        band_label(b.min_level, b.max_level) == band_label(after.min_level, after.max_level)
        for b in before_bands
    ):
        extends = not before_bands or (
            after.min_level < before_bands[0].min_level
            or after.max_level > before_bands[-1].max_level
        )
        if extends:
            rows.append(
                DiffRow(
                    label=band_label(after.min_level, after.max_level),
                    before="—",
                    after=band_text(after, items_by_id),
                )
            )
    if not rows:
        rows.append(DiffRow(label=label, before="—", after="—"))
    return rows


def _band_block(band: Band, items_by_id: dict, template_name: str) -> dict:
    lines = []
    if band.coin_bag_id:
        item = items_by_id.get(band.coin_bag_id)
        if item is not None:
            lines.append({"item": item, "quantity": 1, "choice_group": "", "is_choice": False})
    return {
        "heading": band_label(band.min_level, band.max_level),
        "coins_text": format_cp(band.coins_cp),
        "note": template_name,
        "lines": lines,
    }


def preview_for_kind(change, after: Band | None):
    from .starting_common import review_context

    ctx = review_context(change, [], [])
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "")
    before_rows = (change.before or {}).get("rows", [])
    items_by_id = _items_by_id(change.club, before_rows + ([after] if after else []))
    ctx["before_blocks"] = [
        _band_block(band, items_by_id, template_name) for band in group_level_bands(before_rows)
    ]
    ctx["after_blocks"] = (
        [_band_block(after, items_by_id, template_name)] if after is not None else []
    )
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview(change):
    return preview_for_kind(change, after_band(change.effective_payload or {}))


def summary(change) -> str:
    payload = change.effective_payload or {}
    label = band_label(payload.get("min_level"), payload.get("max_level"))
    template_name = payload.get("template_name", "unknown template")
    after = after_band(payload)
    if after is None:
        return f"{LABEL}: {label} ({template_name})"
    text = format_cp(after.coins_cp)
    if after.coin_bag_id:
        text += " + coin bag"
    return f"{LABEL}: {label}, {text} ({template_name})"


kind = ChangeKind(
    key=KIND_KEY,
    label=LABEL,
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(kind)
