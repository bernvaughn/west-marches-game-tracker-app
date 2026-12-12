"""Starting magic entitlement change kind (A48).

One proposal replaces the full rarity list of exactly one fixed level band.
Level 1 gets no magic items. The band rows are snapshotted at proposal time,
replaced in one transaction at approval, and restored by undo.
"""

from types import SimpleNamespace

from django.db import transaction

from agent_access.mcp.limits import MAGIC_BANDS, MAX_LINE_QUANTITY
from items.rarity import Rarity
from starting_equipment.magic import MAGIC
from starting_equipment.models import MagicEntitlement, StartingEquipmentTemplate

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .starting_common import active_template, resolve_template, template_for_apply

KIND_KEY = "starting_magic_entitlement"
LABEL = "Starting magic entitlement"

MAGIC_RARITIES = tuple(rarity.value for rarity in MAGIC)
BANDS = {tuple(band) for band in MAGIC_BANDS}
BAND_LIST_TEXT = ", ".join(
    f"levels {min_level}-{max_level}" for min_level, max_level in MAGIC_BANDS
)
LEVEL_ONE_MESSAGE = "Level 1 gets no magic items."
EMPTY_RARITIES_MESSAGE = (
    "Send at least one rarity, or use "
    'propose_starting_level_remove(table="magic") to remove the band.'
)

BASE_KEYS = {
    "template",
    "template_id",
    "template_name",
    "active_template_id",
    "min_level",
    "max_level",
}
ENTITLEMENT_KEYS = BASE_KEYS | {"rarities"}


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def band_label(min_level, max_level) -> str:
    if _is_int(min_level) and _is_int(max_level):
        return f"Levels {min_level}-{max_level}"
    return "Magic band"


def rarity_label(rarity: str) -> str:
    try:
        return Rarity(rarity).label
    except ValueError:
        return str(rarity)


def resolve_magic_template(club, raw: dict):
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


def validate_band(raw: dict) -> tuple[int, int]:
    min_level = raw.get("min_level")
    max_level = raw.get("max_level")
    if min_level is None:
        raise ChangeInvalid("min_level is required.")
    if max_level is None:
        raise ChangeInvalid("max_level is required.")
    if not _is_int(min_level):
        raise ChangeInvalid("min_level must be a whole number.")
    if not _is_int(max_level):
        raise ChangeInvalid("max_level must be a whole number.")
    if (min_level, max_level) in BANDS:
        return min_level, max_level
    if min_level == 1 or max_level == 1:
        raise ChangeInvalid(LEVEL_ONE_MESSAGE)
    raise ChangeInvalid(f"Band must be one of: {BAND_LIST_TEXT}.")


def validate_rarities(value) -> list[dict]:
    if not isinstance(value, list) or not value:
        raise ChangeInvalid(EMPTY_RARITIES_MESSAGE)

    errors: list[str] = []
    cleaned: list[dict] = []
    seen: set[str] = set()
    for idx, row in enumerate(value):
        if not isinstance(row, dict):
            errors.append(f"Rarity row {idx}: must be an object with rarity and count.")
            continue
        unknown = set(row) - {"rarity", "count"}
        if unknown:
            errors.append(f"Rarity row {idx}: unknown fields: {', '.join(sorted(unknown))}.")
        rarity = row.get("rarity")
        count = row.get("count")
        rarity_ok = isinstance(rarity, str) and rarity in MAGIC_RARITIES
        if not rarity_ok:
            errors.append(f"Rarity row {idx}: rarity must be one of: {', '.join(MAGIC_RARITIES)}.")
        elif rarity in seen:
            errors.append(f"Rarity row {idx}: duplicate rarity '{rarity}'.")
            rarity_ok = False
        if isinstance(count, bool) or not isinstance(count, int):
            errors.append(f"Rarity row {idx}: count must be a whole number.")
        elif count < 1 or count > MAX_LINE_QUANTITY:
            errors.append(f"Rarity row {idx}: count must be between 1 and {MAX_LINE_QUANTITY}.")
        if rarity_ok and isinstance(count, int) and not isinstance(count, bool):
            if 1 <= count <= MAX_LINE_QUANTITY and rarity not in seen:
                cleaned.append({"rarity": rarity, "count": count})
                seen.add(rarity)

    if errors:
        message = "; ".join(errors)
        raise ChangeInvalid(message, errors={"rarities": message})
    return sorted(cleaned, key=lambda row: MAGIC_RARITIES.index(row["rarity"]))


def band_rows(template, min_level: int, max_level: int, *, for_update: bool = False):
    qs = MagicEntitlement.objects.filter(
        template=template, min_level=min_level, max_level=max_level
    )
    if for_update:
        qs = qs.select_for_update()
    return qs


def rarities_from_rows(rows) -> list[dict]:
    cleaned = [
        {"rarity": row.rarity, "count": int(row.count)}
        for row in rows
        if row.rarity in MAGIC_RARITIES
    ]
    return sorted(cleaned, key=lambda row: MAGIC_RARITIES.index(row["rarity"]))


def snapshot_band(club, cleaned: dict) -> dict:
    template = template_for_apply(club, cleaned)
    rows = band_rows(template, cleaned["min_level"], cleaned["max_level"])
    return {"rarities": rarities_from_rows(rows)}


def apply_band(change, new_rarities: list[dict]):
    """Replace one band's rows after the stale check; store `applied`."""
    payload = change.effective_payload or {}
    template = template_for_apply(change.club, payload)
    min_level = payload["min_level"]
    max_level = payload["max_level"]

    with transaction.atomic():
        rows = list(band_rows(template, min_level, max_level, for_update=True))
        current = rarities_from_rows(rows)
        before = (change.before or {}).get("rarities", [])
        if current != before:
            raise ChangeInvalid(
                "This magic band changed since it was proposed. Open it again and re-propose.",
            )
        MagicEntitlement.objects.filter(pk__in=[row.pk for row in rows]).delete()
        MagicEntitlement.objects.bulk_create(
            [
                MagicEntitlement(
                    template=template,
                    min_level=min_level,
                    max_level=max_level,
                    rarity=row["rarity"],
                    count=row["count"],
                )
                for row in new_rarities
            ]
        )
        change.applied = {"rarities": [dict(row) for row in new_rarities]}
        change.target = template
    return template


def undo_band(change) -> None:
    """Restore the snapshot band; refuse if it changed after approval."""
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

    min_level = payload["min_level"]
    max_level = payload["max_level"]
    with transaction.atomic():
        rows = list(band_rows(template, min_level, max_level, for_update=True))
        current = rarities_from_rows(rows)
        applied = (change.applied or {}).get("rarities", [])
        if current != applied:
            raise ChangeNotUndoable("The magic band was edited after it was approved.")
        MagicEntitlement.objects.filter(pk__in=[row.pk for row in rows]).delete()
        before = (change.before or {}).get("rarities", [])
        MagicEntitlement.objects.bulk_create(
            [
                MagicEntitlement(
                    template=template,
                    min_level=min_level,
                    max_level=max_level,
                    rarity=row["rarity"],
                    count=row["count"],
                )
                for row in before
            ]
        )


def _rarity_counts(rarities) -> dict[str, int]:
    return {row["rarity"]: row["count"] for row in rarities or []}


def diff_magic(change, after_rarities) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = (change.before or {}).get("rarities", [])
    min_level = payload.get("min_level")
    max_level = payload.get("max_level")
    rows = [DiffRow(label=band_label(min_level, max_level), before="", after="")]
    before_counts = _rarity_counts(before)
    after_counts = _rarity_counts(after_rarities)
    for rarity in MAGIC_RARITIES:
        if rarity in before_counts or rarity in after_counts:
            rows.append(
                DiffRow(
                    label=rarity_label(rarity),
                    before=fmt_value(before_counts.get(rarity)),
                    after=fmt_value(after_counts.get(rarity)),
                )
            )
    return rows


def _magic_block(template_name: str, label: str, rarities: list[dict]) -> dict:
    lines = [
        {
            "item": SimpleNamespace(
                name=f"{rarity_label(row['rarity'])} magic items", is_container=False
            ),
            "quantity": row["count"],
            "choice_group": "",
            "is_choice": False,
        }
        for row in rarities
    ]
    return {"heading": label, "coins_text": "", "note": template_name, "lines": lines}


def preview_magic(change, after_rarities) -> tuple[str, dict]:
    from .starting_common import review_context

    ctx = review_context(change, [], [])
    payload = change.effective_payload or {}
    before = (change.before or {}).get("rarities", [])
    label = band_label(payload.get("min_level"), payload.get("max_level"))
    template_name = payload.get("template_name", "")
    ctx["before_blocks"] = [_magic_block(template_name, label, before)] if before else []
    ctx["after_blocks"] = (
        [_magic_block(template_name, label, after_rarities)] if after_rarities else []
    )
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def validate(club, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - ENTITLEMENT_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    template, active_id = resolve_magic_template(club, raw)
    min_level, max_level = validate_band(raw)
    rarities = validate_rarities(raw.get("rarities"))
    return {
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_id,
        "min_level": min_level,
        "max_level": max_level,
        "rarities": rarities,
    }


def snapshot(club, cleaned: dict) -> dict:
    return snapshot_band(club, cleaned)


def apply(change, actor):
    return apply_band(change, (change.effective_payload or {})["rarities"])


def undo(change, actor) -> None:
    undo_band(change)


def diff(change) -> list[DiffRow]:
    return diff_magic(change, (change.effective_payload or {}).get("rarities", []))


def preview(change):
    return preview_magic(change, (change.effective_payload or {}).get("rarities", []))


def summary(change) -> str:
    payload = change.effective_payload or {}
    label = band_label(payload.get("min_level"), payload.get("max_level"))
    rarities = payload.get("rarities", [])
    counts = ", ".join(f"{row['count']} {row['rarity']}" for row in rarities)
    template_name = payload.get("template_name", "unknown template")
    if counts:
        return f"Magic entitlement: {label}: {counts} ({template_name})"
    return f"Magic entitlement: {label} ({template_name})"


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
