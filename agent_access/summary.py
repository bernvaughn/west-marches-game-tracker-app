"""Summary of a proposed change for the Proposed changes list.

Reads ``change.effective_payload`` and ``change.before``. Only an enchanted item reads
rows, and only when it has no ``applied`` name.
"""

import logging

from agent_access.change_kinds.downtime_action_update import SUMMARY_LABELS as _DOWNTIME_LABELS
from agent_access.change_kinds.item import ARMOR_KEYS, armor_text
from agent_access.change_kinds.item_update import SUMMARY_LABELS as _ITEM_LABELS
from agent_access.change_kinds.quest_update import SUMMARY_LABELS as _QUEST_LABELS
from items.weights import format_weight
from ledger.coins import format_coins

logger = logging.getLogger(__name__)

# Starting equipment summaries - dispatch to each kind module's summary function
STARTING_SUMMARIES = {
    "starting_class_entry": "agent_access.change_kinds.starting_class_entry.summary",
    "starting_class_entry_remove": "agent_access.change_kinds.starting_class_entry_remove.summary",
    "starting_background_entry": "agent_access.change_kinds.starting_background_entry.summary",
    "starting_background_entry_remove": (
        "agent_access.change_kinds.starting_background_entry_remove.summary"
    ),
    "starting_level_grant": "agent_access.change_kinds.starting_level_grant.summary",
    "starting_level_remove": "agent_access.change_kinds.starting_level_remove.summary",
    "starting_magic_entitlement": "agent_access.change_kinds.starting_magic_entitlement.summary",
    "starting_magic_remove": "agent_access.change_kinds.starting_magic_remove.summary",
}


_COIN_LABELS = {
    "coins_min_cp": "smallest amount",
    "coins_max_cp": "largest amount",
    "coins_round_cp": "round to",
}

_UPDATE_LABELS = {
    "item_update": {**_ITEM_LABELS, **_COIN_LABELS},
    "quest_update": _QUEST_LABELS,
    "downtime_action_update": _DOWNTIME_LABELS,
}


def _collapse(text: str) -> str:
    """Collapse runs of whitespace in *text* to single spaces."""
    return " ".join(text.split())


def _cut(text: str, max_chars: int = 40) -> str:
    """Cut *text* to *max_chars*, appending ``…`` when truncated."""
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1] + "…"


def _format_value(key: str, value) -> str:
    """Format a payload value for display in the summary."""
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (list, dict)):
        return f"{len(value)} rows"
    if key == "value_cp":
        return format_coins(value)
    if key in ("coins_min_cp", "coins_max_cp", "coins_round_cp"):
        return format_coins(value)
    if key == "weight_hundredth_lb":
        return format_weight(value)
    return str(value)


def _call_summary(kind: str, change) -> str | None:
    """Call the summary function for a starting equipment kind.

    Returns None if the module or function cannot be imported or the summary
    itself fails. A failing summary is logged (with the traceback) and falls
    back to the kind key so the failure is visible instead of silent.
    """
    import importlib

    module_path = STARTING_SUMMARIES.get(kind)
    if not module_path:
        return None
    try:
        module = importlib.import_module(module_path.rsplit(".", 1)[0])
        fn = getattr(module, "summary", None)
        if fn:
            return fn(change)
    except Exception:
        logger.exception("Starting equipment summary failed for kind %s", kind)
    return None


UPDATE_NAME_KINDS = {
    "character_option_update",
    "subclass_update",
    "feat_update",
    "option_feature_update",
    "spell_update",
    "enchantment_update",
    "enchantment_retire",
    "goal_update",
}


def _stored_name(kind, before):
    """The target's saved name from the ``before`` snapshot, or ``""``."""
    before = before or {}
    if kind in ("enchantment_update", "enchantment_retire"):
        return (before.get("state") or {}).get("name_pattern") or ""
    if kind == "goal_update":
        return (before.get("fields") or {}).get("name") or ""
    return before.get("name") or ""


def update_display_name(kind, payload, before, temp_id="") -> str | None:
    """Display name of an update child, or None when *kind* is not one of them.

    Reads the saved name from ``before``. A rename shows ``Old -> New``. Falls back
    to the temp id when no name is known.
    """
    if kind not in UPDATE_NAME_KINDS:
        return None
    payload = payload or {}
    old = _stored_name(kind, before)
    new = payload.get("name_pattern" if kind.startswith("enchantment_") else "name")
    if old and new and new != old:
        return f"{old} -> {new}"
    return old or new or temp_id or None


def _enchantment_summary(change, payload) -> str:
    """Summary for the enchantment kinds. Reads the saved state from ``change.before``."""
    from agent_access.change_kinds.enchantment import ENCHANTMENT_FIELDS, FIELD_LABELS

    kind = change.kind
    before = change.before or {}
    old_pattern = (before.get("state") or {}).get("name_pattern")
    if kind == "enchantment_create":
        return f'Enchantment: "{payload.get("name_pattern", "")}" (new)'
    if kind == "enchantment_retire":
        return f'Retire enchantment: "{old_pattern or payload.get("enchantment_id")}"'
    name = old_pattern or f"enchantment {payload.get('enchantment_id')}"
    keys = [k for k in ENCHANTMENT_FIELDS if k in payload]
    parts = [
        f"{FIELD_LABELS[k]} → {_cut(_collapse(_format_enchantment_value(k, payload[k])))}"
        for k in keys[:3]
    ]
    result = f'Enchantment: "{name}"'
    if parts:
        result += ": " + ", ".join(parts)
    if len(keys) > 3:
        result += f", +{len(keys) - 3} more"
    return result


def _format_enchantment_value(key, value) -> str:
    if key == "flat_cp":
        return format_coins(value) if value else "—"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or "—"
    return _format_value(key, value)


def _enchanted_item_summary(change, payload) -> str:
    applied = change.applied or {}
    if applied.get("name"):
        return f"Enchanted item: {applied['name']}"
    from items.enchanting import generated_name
    from items.models import Enchantment, Item

    base = Item.objects.filter(club=change.club, pk=payload.get("base_item_id")).first()
    ench = Enchantment.objects.filter(club=change.club, pk=payload.get("enchantment_id")).first()
    if base and ench:
        return f"Enchanted item: {generated_name(base, ench, payload.get('choice') or '')}"
    left = base.name if base else payload.get("base_item_ref") or payload.get("base_item_id")
    right = ench.name_pattern if ench else payload.get("enchantment_ref")
    return f"Enchanted item: {left} + {right or payload.get('enchantment_id')}"


def change_summary(change) -> str:
    """Short summary of a change for the list view.

    For item, quest and downtime action updates, shows the name followed by up
    to three changed fields as ``label → value``, then ``+N more``. Other kinds
    keep today's output (name, or kind key as fallback).
    """
    payload = change.effective_payload or {}
    kind = change.kind

    before = change.before or {}
    if kind in ("location_create", "location_update", "encounter_create") and not before:
        return kind
    if kind == "tile_visits" and before:
        count = len(payload["character_ids"])
        noun = "character" if count == 1 else "characters"
        return f"Visits to {before['map_name']} ({payload['q']}, {payload['r']}): {count} {noun}"
    if kind == "location_create":
        return f"{payload['name']} · {before['place']}"
    if kind == "location_update":
        from agent_access.change_kinds.map_location import LABELS

        fields = [
            label
            for key, label in LABELS.items()
            if key in payload and payload[key] != before.get(key)
        ]
        return f"{before['name']}: {', '.join(fields)}"
    if kind == "encounter_create":
        return f"Encounter at {before['name']}: {_collapse(payload['text'])[:40]}"

    if kind in _UPDATE_LABELS:
        name = payload.get("name")
        if not name:
            return kind
        labels = _UPDATE_LABELS[kind]
        entries = []
        armor_done = False
        for key, value in payload.items():
            if key == "name":
                continue
            if kind == "item_update" and key in ARMOR_KEYS:
                if not armor_done:
                    armor_done = True
                    before = (change.before or {}).get("fields", {})
                    merged = {k: before[k] for k in ARMOR_KEYS if k in before}
                    merged.update({k: payload[k] for k in ARMOR_KEYS if k in payload})
                    entries.append(f"AC → {_cut(armor_text(merged))}")
                continue
            label = labels.get(key, key.replace("_", " "))
            entries.append(f"{label} → {_cut(_collapse(_format_value(key, value)))}")
        if not entries:
            return str(name)
        result = f"{name}: " + ", ".join(entries[:3])
        if len(entries) > 3:
            result += f", +{len(entries) - 3} more"
        return result

    if kind.startswith("enchantment_"):
        return _enchantment_summary(change, payload)
    if kind == "enchanted_item_create":
        return _enchanted_item_summary(change, payload)

    # Starting equipment kinds - dispatch to kind module
    if kind in STARTING_SUMMARIES:
        result = _call_summary(kind, change)
        if result is not None:
            return result

    named = update_display_name(kind, payload, before)
    if named:
        return named

    # Other kinds keep today's summary.
    if kind == "item_create" and payload.get("name"):
        armor = armor_text(payload)
        if armor != "—":
            return f"{payload['name']} ({armor})"
    if payload.get("name"):
        return str(payload["name"])
    if kind == "feature_request":
        text = str(payload.get("text") or payload.get("request") or "")
        return text[:60]
    if kind == "shop_stock_update":
        from .change_kinds.shop_buy_list import buy_mode_label

        parts = []
        if payload.get("lines"):
            parts.append(f"{len(payload['lines'])} stock line(s)")
        if payload.get("enchantment_lines"):
            parts.append(f"{len(payload['enchantment_lines'])} enchantment line(s)")
        if payload.get("buy_mode"):
            parts.append(f"buy mode → {buy_mode_label(payload['buy_mode'])}")
        if payload.get("buy_list"):
            parts.append(f"{len(payload['buy_list'])} buy list change(s)")
        return ", ".join(parts) or "0 stock line(s)"
    return kind
