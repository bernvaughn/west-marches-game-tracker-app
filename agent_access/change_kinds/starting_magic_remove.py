"""Remove starting magic entitlement change kind (A48).

The shared router `propose_starting_level_remove(table="magic")` sends a
template name, a numeric template id, or an int id here; the kind resolves all
three. A remove proposal deletes exactly one fixed band's rows.
"""

from . import register
from .base import ChangeInvalid, ChangeKind, DiffRow
from .starting_common import band_label, resolve_band_template
from .starting_magic_entitlement import (
    BAND_FALLBACK,
    BASE_KEYS,
    apply_band,
    band_rows,
    diff_magic,
    preview_magic,
    rarities_from_rows,
    snapshot_band,
    undo_band,
    validate_band,
)

KIND_KEY = "starting_magic_remove"
LABEL = "Remove starting magic entitlement"


def validate(club, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - BASE_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    template, active_id = resolve_band_template(club, raw)
    min_level, max_level = validate_band(raw)
    rows = rarities_from_rows(band_rows(template, min_level, max_level))
    if not rows:
        raise ChangeInvalid(
            f"No magic rows for levels {min_level} to {max_level} in {template.name}."
        )
    return {
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_id,
        "min_level": min_level,
        "max_level": max_level,
    }


def snapshot(club, cleaned: dict) -> dict:
    return snapshot_band(club, cleaned)


def apply(change, actor):
    return apply_band(change, [])


def undo(change, actor) -> None:
    undo_band(change)


def diff(change) -> list[DiffRow]:
    return diff_magic(change, [])


def preview(change):
    return preview_magic(change, [])


def summary(change) -> str:
    payload = change.effective_payload or {}
    label = band_label(payload.get("min_level"), payload.get("max_level"), BAND_FALLBACK)
    template_name = payload.get("template_name", "unknown template")
    return f"Remove magic entitlement: {label} ({template_name})"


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
