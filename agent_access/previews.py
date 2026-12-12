"""Preview renderers for proposed changes.

Each preview is a callable ``fn(change) -> (template_name, context) | None``.
Previews are built from ``change.effective_payload`` so they reflect the admin's
edits, and they tolerate missing fields so they work before the kind's own story
(S1 items, S3 bundles, ...) has landed. Returning ``None`` hides the preview
section for that kind.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .change_kinds.base import ChangeInvalid
from .change_kinds.downtime_action import _date_iso
from .change_kinds.item import item_names
from .change_kinds.rotation import find_rotation, rotation_fields, shop_labels
from .change_kinds.starting_common import review_context

# ---------------------------------------------------------------------------
# Downtime actions
# ---------------------------------------------------------------------------


def _downtime_reward_entries(payload):
    """Build reward entries with chance percents, tolerant of missing entries."""
    entries = payload.get("entries")
    if not entries:
        return []
    total = sum(int(e.get("weight", 1) or 1) for e in entries)
    return [
        {
            "entry": entry,
            "chance_pct": int(entry.get("weight", 1) or 1) * 100 / total,
        }
        for entry in entries
    ]


def preview_downtime_action(change):
    """Preview for downtime actions - returns the shared template."""
    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/downtime_action.html", ctx)


# ---------------------------------------------------------------------------
# Shop actions
# ---------------------------------------------------------------------------


def preview_shop_create(change):
    """Preview for shop creation."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/shop_create.html", ctx)


def preview_shop_stock_update(change):
    """Preview for shop stock update."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/shop_stock_update.html", ctx)


# ---------------------------------------------------------------------------
# Item actions
# ---------------------------------------------------------------------------


def preview_item(change):
    """Preview for item actions."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/item.html", ctx)


# ---------------------------------------------------------------------------
# Quest actions
# ---------------------------------------------------------------------------


def preview_quest(change):
    """Preview for quest actions."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/quest.html", ctx)


# ---------------------------------------------------------------------------
# Rotation actions
# ---------------------------------------------------------------------------


def preview_rotation(change):
    """Preview for rotation actions."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/rotation.html", ctx)


# ---------------------------------------------------------------------------
# Plain text actions
# ---------------------------------------------------------------------------


def preview_plain_text(change):
    """Preview for plain text actions."""
    text = change.effective_payload.get("text", "No text provided")
    return ("agent_access/changes/preview/plain_text.html", {"change": change, "text": text})


# ---------------------------------------------------------------------------
# Starting equipment actions
# ---------------------------------------------------------------------------


def preview_starting_class_entry(change):
    """Preview for starting class entry."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_class_entry_remove(change):
    """Preview for starting class entry removal."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_background_entry(change):
    """Preview for starting background entry."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_background_entry_remove(change):
    """Preview for starting background entry removal."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_level_grant(change):
    """Preview for starting level grant."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_level_remove(change):
    """Preview for starting level removal."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_magic_entitlement(change):
    """Preview for starting magic entitlement."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def preview_starting_magic_remove(change):
    """Preview for starting magic removal."""
    from .change_kinds.starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def review_context(change, before_entries, after_entries):
    """Build context for the starting equipment review template."""
    payload = change.effective_payload or {}
    template_id = payload.get("template_id")
    active_template_id = payload.get("active_template_id")

    # Check if stored template is active now
    current_active = active_template(change.club)
    current_active_id = current_active.pk if current_active else None

    not_active = template_id != active_template_id
    active_changed = (
        active_template_id is not None
        and current_active_id is not None
        and active_template_id != current_active_id
    )

    # Build before blocks
    before_blocks = []
    for entry, lines in before_entries:
        if entry is None:
            continue
        name = getattr(
            entry,
            CLASS_SPEC.name_field if hasattr(entry, "class_option") else BACKGROUND_SPEC.name_field,
        ).name
        coins_text = format_cp(entry.coins_cp)
        if hasattr(entry, "min_level"):
            note = f"Levels {entry.min_level}-{entry.max_level}"
        else:
            note = ""
        before_blocks.append(_build_block(None, [entry], lines, name, coins_text, note))

    # Build after blocks
    after_blocks = []
    for entry, lines in after_entries:
        if entry is None:
            continue
        name = getattr(
            entry,
            CLASS_SPEC.name_field if hasattr(entry, "class_option") else BACKGROUND_SPEC.name_field,
        ).name
        coins_text = format_cp(entry.coins_cp)
        if hasattr(entry, "min_level"):
            note = f"Levels {entry.min_level}-{entry.max_level}"
        else:
            note = ""
        after_blocks.append(_build_block(None, [entry], lines, name, coins_text, note))

    return {
        "change": change,
        "payload": payload,
        "before_blocks": before_blocks,
        "after_blocks": after_blocks,
        "not_active": not_active,
        "active_changed": active_changed,
    }


def _build_block(template, entries, lines_by_entry, heading, coins_text, note=""):
    """Build a block dict for the review template."""
    lines_out = []
    for line in lines_by_entry:
        item = line.item
        lines_out.append(
            {
                "item": item,
                "quantity": line.quantity,
                "choice_group": line.choice_group,
                "is_choice": line.is_choice,
            }
        )
    return {
        "heading": heading,
        "coins_text": coins_text,
        "lines": lines_out,
        "note": note,
    }


# ---------------------------------------------------------------------------
# Template resolution helpers
# ---------------------------------------------------------------------------


def active_template(club):
    """Get the currently active template for a club."""
    return StartingEquipmentTemplate.objects.for_club(club).filter(is_active=True).first()


def resolve_template(club, name: str | None) -> dict[str, Any]:
    """Resolve a template by name or return the active template."""
    if name is None or not name.strip():
        # Use active template
        active = active_template(club)
        if active is None:
            names = list(
                StartingEquipmentTemplate.objects.for_club(club)
                .order_by("name")
                .values_list("name", flat=True)
            )
            if names:
                msg = (
                    "This club has no active starting equipment template. "
                    f"Name one of: {', '.join(names)}."
                )
            else:
                msg = "This club has no starting equipment templates. Create one first."
            raise ChangeInvalid(msg)
        return {
            "template": active,
            "template_id": active.pk,
            "template_name": active.name,
            "active_template_id": active.pk,
        }

    # Look up by name (case-insensitive, club-scoped)
    tpl = StartingEquipmentTemplate.objects.for_club(club).filter(name__iexact=name.strip()).first()
    if tpl is None:
        names = list(
            StartingEquipmentTemplate.objects.for_club(club)
            .order_by("name")
            .values_list("name", flat=True)
        )
        msg = f'Unknown starting equipment template "{name}". '
        if names:
            msg += f"Available: {', '.join(names)}."
        else:
            msg += "This club has no templates."
        raise ChangeInvalid(msg)

    active = active_template(club)
    return {
        "template": tpl,
        "template_id": tpl.pk,
        "template_name": tpl.name,
        "active_template_id": active.pk if active else None,
    }


def template_for_apply(club, payload: dict) -> StartingEquipmentTemplate:
    """Load the template by template_id from payload for apply/snapshot."""
    template_id = payload.get("template_id")
    if template_id is None:
        raise ChangeInvalid("template_id is required in payload")

    tpl = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
    if tpl is None:
        tpl_name = payload.get("template_name", f"id={template_id}")
        raise ChangeInvalid(f'The template "{tpl_name}" no longer exists.')
    return tpl


def preview_for(change):
    """Return the preview for a change."""
    return getattr(change.kind, "preview")(change)

COIN_UNIT_SENTENCE = (
    "Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50."
)