"""Summary of a proposed change for the Proposed changes list.

Reads only ``change.effective_payload`` — no database queries.
"""

import logging

from agent_access.change_kinds.downtime_action_update import SUMMARY_LABELS as _DOWNTIME_LABELS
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


def change_summary(change) -> str:
    """Short summary of a change for the list view.

    For item, quest and downtime action updates, shows the name followed by up
    to three changed fields as ``label → value``, then ``+N more``. Other kinds
    keep today's output (name, or kind key as fallback).
    """
    payload = change.effective_payload or {}
    kind = change.kind

    if kind in _UPDATE_LABELS:
        name = payload.get("name")
        if not name:
            return kind
        labels = _UPDATE_LABELS[kind]
        parts = []
        shown = 0
        for key, value in payload.items():
            if key == "name":
                continue
            label = labels.get(key, key.replace("_", " "))
            formatted = _collapse(_format_value(key, value))
            formatted = _cut(formatted)
            parts.append(f"{label} → {formatted}")
            shown += 1
            if shown >= 3:
                break
        if shown == 0:
            return str(name)
        total = sum(1 for k in payload if k != "name")
        result = f"{name}: " + ", ".join(parts)
        remaining = total - shown
        if remaining > 0:
            result += f", +{remaining} more"
        return result

    # Starting equipment kinds - dispatch to kind module
    if kind in STARTING_SUMMARIES:
        result = _call_summary(kind, change)
        if result is not None:
            return result

    # Other kinds keep today's summary.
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
        if payload.get("buy_mode"):
            parts.append(f"buy mode → {buy_mode_label(payload['buy_mode'])}")
        if payload.get("buy_list"):
            parts.append(f"{len(payload['buy_list'])} buy list change(s)")
        return ", ".join(parts) or "0 stock line(s)"
    return kind
