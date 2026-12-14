"""Remove starting level grant change kind (A47).

The shared router `propose_starting_level_remove(table="coins")` sends a
template name, a numeric template id, or an int id here; the kind resolves all
three. A remove proposal deletes exactly one existing band's level rows, and
undo restores them.
"""

from django.db import transaction

from starting_equipment.models import StartingEquipmentLevelCoins

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .starting_common import (
    band_label,
    format_cp,
    group_level_bands,
    resolve_band_template,
    template_for_apply,
    template_for_undo,
)
from .starting_level_grant import (
    BAND_FALLBACK,
    BASE_KEYS,
    _check_not_stale,
    preview_for_kind,
    row_dicts,
    rows_in_range,
    snapshot_rows,
    template_rows,
    validate_levels,
)

KIND_KEY = "starting_level_remove"
LABEL = "Remove starting level grant"


def existing_bands_text(template) -> str:
    bands = group_level_bands(template_rows(template))
    if not bands:
        return ""
    return ", ".join(
        f"levels {band.min_level}-{band.max_level} ({format_cp(band.coins_cp)})" for band in bands
    )


def validate(club, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - BASE_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    template, active_id = resolve_band_template(club, raw)
    min_level, max_level = validate_levels(raw)
    bands = group_level_bands(template_rows(template))
    if not any(band.min_level == min_level and band.max_level == max_level for band in bands):
        listing = existing_bands_text(template)
        if listing:
            raise ChangeInvalid(
                f"No level band {min_level}-{max_level} in {template.name}. "
                f"Existing bands: {listing}."
            )
        raise ChangeInvalid(f"{template.name} has no level coin rows. Nothing to remove.")
    return {
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_id,
        "min_level": min_level,
        "max_level": max_level,
    }


def snapshot(club, cleaned: dict) -> dict:
    return snapshot_rows(club, cleaned)


def apply(change, actor):
    payload = change.effective_payload or {}
    template = template_for_apply(change.club, payload)
    min_level = payload["min_level"]
    max_level = payload["max_level"]

    with transaction.atomic():
        _check_not_stale(change, template)
        # Re-match the band against current rows (covers an admin edit that
        # changed the range).
        bands = group_level_bands(template_rows(template))
        if not any(band.min_level == min_level and band.max_level == max_level for band in bands):
            listing = existing_bands_text(template)
            if listing:
                raise ChangeInvalid(
                    f"No level band {min_level}-{max_level} in {template.name}. "
                    f"Existing bands: {listing}."
                )
            raise ChangeInvalid(f"{template.name} has no level coin rows. Nothing to remove.")
        removed_rows = row_dicts(rows_in_range(template, min_level, max_level, for_update=True))
        rows_in_range(template, min_level, max_level).delete()
        change.applied = {
            "min_level": min_level,
            "max_level": max_level,
            "removed_rows": removed_rows,
        }
        change.target = template
    return template


def undo(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    payload = change.effective_payload or {}
    template = template_for_undo(change)

    applied = change.applied or {}
    min_level = applied.get("min_level", payload["min_level"])
    max_level = applied.get("max_level", payload["max_level"])
    with transaction.atomic():
        if rows_in_range(template, min_level, max_level).exists():
            raise ChangeNotUndoable(
                "Level rows were added back to this band after it was approved."
            )
        removed_rows = applied.get("removed_rows") or []
        StartingEquipmentLevelCoins.objects.bulk_create(
            [
                StartingEquipmentLevelCoins(
                    template=template,
                    level=row["level"],
                    coins_cp=row["coins_cp"],
                    coin_bag_id=row["coin_bag_id"],
                )
                for row in removed_rows
            ]
        )


def diff(change) -> list[DiffRow]:
    from .starting_level_grant import diff as grant_diff

    return grant_diff(change)


def preview(change):
    return preview_for_kind(change, None)


def summary(change) -> str:
    payload = change.effective_payload or {}
    label = band_label(payload.get("min_level"), payload.get("max_level"), BAND_FALLBACK)
    template_name = payload.get("template_name", "unknown template")
    return f"{LABEL}: {label} ({template_name})"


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
