"""The bundle change kind: a parent proposal whose children are applied together.

A bundle is a parent ``ProposedChange`` with one child row per item create,
item update, item retire, action, shop, stock or quest.
Children link to each other by temp id (``$item1``). A ref is written
``item_ref: "$temp_id"`` or ``shop_ref: "$temp_id"`` in place of an ``item_id``
or ``shop_id`` at these locations:

* ``item_create``: ``slots[*].options[*].item_ref``
* ``downtime_action_create``: ``entries[*].items[*].item_ref``
* ``downtime_action_create`` adventure: ``adventure.prompts[*].choices[*].gate.item_ref``
  and ``...goes_to.outcome.entries[*].items[*].item_ref``
* ``shop_stock_update``: ``lines[*].item_ref`` and top-level ``shop_ref``
* ``shop_create``: ``buy_list[*].item_ref``
* ``quest_create``: ``requirements[*].item_ref`` and ``rewards[*].item_ref``
* ``starting_class_entry`` and ``starting_background_entry``: ``lines[*].item_ref``
* ``starting_level_grant``: top-level ``item_ref`` in place of ``coin_bag_item_id``
* ``goal_create`` and ``goal_update``: ``item_needs[*].item_ref`` and, in
  ``planned_rewards[*]``, ``shop_ref``, ``quest_ref`` or ``downtime_action_ref``

``character_option_create`` and ``character_option_update`` children (club admin
only) add or change a species, class or background. A ``starting_class_entry``
or ``starting_background_entry`` child names the new option by name: it needs no
ref, only a name link that orders the dry run, approval and undo.

Children must be in dependency order: a ref must point to an earlier child,
so forward refs (and therefore cycles) are refused.

``item_update`` and ``item_retire`` children act on an existing catalogue item
by name. Validation runs the children in listed order, so a name freed by an
earlier retire or rename (for example ``item_retire`` "Rope" followed by an
``item_update`` renaming "Hempen rope (50 ft)" to "Rope") can be claimed by a
later child. The same name dependencies order approval, undo and the
per-child "Waiting for" refusal.

Validation is a dry run inside a rolled-back transaction: each child is
validated and applied to an unsaved probe row so later children see the real
rows the earlier children would create. Nothing survives validation. The
cleaned payload keeps ``item_ref`` / ``shop_ref`` at ref positions.
"""

import copy
import json
import re

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.plan_limits import LimitReached

from ..mcp.limits import MAX_BUNDLE_CHILDREN
from ..models import ProposedChange, TokenAuditLog
from ..services import changes as changes_service
from ..services.audit import write_audit
from ..services.pending import PendingCapExceeded, check_pending_cap, find_by_idempotency_key
from ..services.plan_room import refused_from, require_agent_room
from ..summary import change_summary, update_display_name
from . import feature_off_message, kind_feature_off, lookups, register, tag
from . import get as get_kind
from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotApplicable,
    ChangeNotUndoable,
    ChangeStale,
    DiffRow,
    reject_unknown,
)
from .shop_create import rotation_summary

TEMP_ID_RE = re.compile(r"^\$[a-z][a-z0-9_]{0,38}$")

STARTING_TABLES = {
    "starting_class_entry": "class",
    "starting_class_entry_remove": "class",
    "starting_background_entry": "background",
    "starting_background_entry_remove": "background",
    "starting_level_grant": "coins",
    "starting_level_remove": "coins",
    "starting_magic_entitlement": "magic",
    "starting_magic_remove": "magic",
}

FLAT_KEYS = (
    "new_tags",
    "character_options",
    "subclasses",
    "feats",
    "features",
    "spells",
    "item_retires",
    "item_updates",
    "items",
    "enchantment_retires",
    "enchantment_updates",
    "enchantments",
    "enchanted_items",
    "shops",
    "stock",
    "rotation",
    "action",
    "quest",
    "goals",
    "starting_entries",
)

# Child kinds allowed in a bundle (S4). S8 extends this table.
CHILD_KINDS = {
    "tag_create",
    "item_create",
    "item_update",
    "item_retire",
    "enchantment_create",
    "enchantment_update",
    "enchantment_retire",
    "enchanted_item_create",
    "downtime_action_create",
    "shop_create",
    "shop_stock_update",
    "quest_create",
    "rotation_create",
    "goal_create",
    "goal_update",
    "character_option_create",
    "character_option_update",
    "subclass_create",
    "subclass_update",
    "feat_create",
    "feat_update",
    "option_feature_create",
    "option_feature_update",
    "spell_create",
    "spell_update",
    *STARTING_TABLES,
}

# Character option children (club admin only). A starting class or background
# entry in the same bundle names the new option, so the option goes first.
OPTION_KINDS = {"character_option_create", "character_option_update"}

# Subclass, feat, feature and spell children (club admin only). A feature or subclass
# child may name a class or subclass child of the same bundle by temp id.
CHARACTER_UPDATE_KINDS = {
    "subclass_update",
    "feat_update",
    "option_feature_update",
    "spell_update",
}
CHARACTER_KINDS = {
    "subclass_create",
    "feat_create",
    "option_feature_create",
    "spell_create",
    *CHARACTER_UPDATE_KINDS,
}

# Kinds that act on an existing item by name. They are not ref targets.
ITEM_CHANGE_KINDS = {"item_update", "item_retire"}

# Kinds that act on an existing enchantment by id. They are not ref targets.
ENCHANTMENT_CHANGE_KINDS = {"enchantment_update", "enchantment_retire"}

# Kinds whose ref and id are both checked: giving both is an error.
STRICT_REF_KINDS = {"subclass_create", "option_feature_create"}

# Child kinds that give a ref target, and the id space ("family") each lives in.
# An enchanted item is an item, so an item_ref may point at one.
REF_TARGET_FAMILY = {
    "item_create": "item",
    "enchanted_item_create": "item",
    "shop_create": "shop",
    "enchantment_create": "enchantment",
    "quest_create": "quest",
    "downtime_action_create": "downtime_action",
}

# Goal children hold their planned rewards closed until the goal finishes.
GOAL_KINDS = {"goal_create", "goal_update"}

# Ref spec table: kind -> list of ref specs.
# Each spec: (container_key, list_key, ref_key, target_key, target_family).
# The ref_key holds "$temp_id" in place of an integer target_key.
# target_family is "item" or "shop" to distinguish id spaces.
REF_SPECS = {
    "item_create": [
        ("slots", "options", "item_ref", "item_id", "item"),
        # Top-level ref: a bundle can create the potion and the vial it leaves
        # behind together (leaves_behind_ref points at an earlier item_create).
        (None, None, "leaves_behind_ref", "leaves_behind_item_id", "item"),
    ],
    "downtime_action_create": [
        ("entries", "items", "item_ref", "item_id", "item"),
    ],
    "enchanted_item_create": [
        (None, None, "base_item_ref", "base_item_id", "item"),
        (None, None, "enchantment_ref", "enchantment_id", "enchantment"),
    ],
    # ``replace_with`` is one object, not a list (see _walk_refs).
    "item_retire": [
        ("replace_with", None, "item_ref", "item_id", "item"),
        ("replace_with", None, "base_item_ref", "base_item_id", "item"),
        ("replace_with", None, "enchantment_ref", "enchantment_id", "enchantment"),
    ],
    "shop_stock_update": [
        ("lines", None, "item_ref", "item_id", "item"),
        ("lines", None, "base_item_ref", "base_item_id", "item"),
        ("lines", None, "enchantment_ref", "enchantment_id", "enchantment"),
        ("enchantment_lines", None, "enchantment_ref", "enchantment_id", "enchantment"),
        (None, None, "shop_ref", "shop_id", "shop"),
    ],
    "shop_create": [("buy_list", None, "item_ref", "item_id", "item")],
    "quest_create": [
        ("requirements", None, "item_ref", "item_id", "item"),
        ("rewards", None, "item_ref", "item_id", "item"),
    ],
    "starting_class_entry": [("lines", None, "item_ref", "item_id", "item")],
    "starting_background_entry": [("lines", None, "item_ref", "item_id", "item")],
    "starting_level_grant": [(None, None, "item_ref", "coin_bag_item_id", "item")],
    "rotation_create": [
        ("shops", None, "shop_ref", "shop_id", "shop"),
    ],
    "subclass_create": [(None, None, "class_ref", "class_id", "class")],
    "goal_create": [
        ("item_needs", None, "item_ref", "item_id", "item"),
        ("planned_rewards", None, "shop_ref", "shop_id", "shop"),
        ("planned_rewards", None, "quest_ref", "quest_id", "quest"),
        ("planned_rewards", None, "downtime_action_ref", "downtime_action_id", "downtime_action"),
    ],
    # The "source" family depends on the child's source_type (see _family_of).
    "option_feature_create": [(None, None, "source_ref", "source_id", "source")],
}

REF_SPECS["goal_update"] = REF_SPECS["goal_create"]

# New character options and feature sources use the same ref family names.
OPTION_TYPE_FAMILY = {"classes": "class", "species": "species", "backgrounds": "background"}
SOURCE_TYPE_FAMILY = {"subclasses": "subclass", **OPTION_TYPE_FAMILY}


def _ref_family(kind, payload):
    """The family a child of ``kind`` provides as a ref target, or None."""
    if kind in REF_TARGET_FAMILY:
        return REF_TARGET_FAMILY[kind]
    if kind == "subclass_create":
        return "subclass"
    if kind == "character_option_create":
        option_type = (payload or {}).get("option_type")
        if isinstance(option_type, str):
            return OPTION_TYPE_FAMILY.get(option_type)
    return None


def _validate_temp_id(temp_id, where):
    if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
        raise ChangeInvalid(
            f"{where}: temp_id is required and must match ^$[a-z][a-z0-9_]{{0,38}}$."
        )


def _kind_label(kind):
    """Return a short label for a child kind, used in ref type-check messages."""
    if kind in REF_TARGET_FAMILY:
        return REF_TARGET_FAMILY[kind]
    if kind == "subclass_create":
        return "subclass"
    if kind == "rotation_create":
        return "rotation"
    return kind


def _norm_name(name) -> str:
    """Normalize an item name for comparison (strip + casefold)."""
    return (name or "").strip().casefold()


def _name_predecessors(children) -> dict:
    """Name dependencies between bundle children: ``{temp_id: {temp_id, ...}}``.

    Child A must run before child B when A frees an item name that B claims,
    or when A claims a name that B targets:

    * freed(A): ``item_retire`` -> payload ``name``; ``item_update`` with
      ``new_name`` -> payload ``name`` (the old name)
    * claimed(A): ``item_create`` -> payload ``name``; ``item_update`` with
      ``new_name`` -> ``new_name``
    * target(B): ``item_update`` / ``item_retire`` -> payload ``name``

    Names compare stripped and case-insensitive. Reads payloads only, so it
    works on cleaned children (dicts) and on DB rows passed as dicts.
    """
    freed = {}
    claimed = {}
    target = {}
    for child in children:
        temp_id = child["temp_id"]
        kind = child["kind"]
        payload = child.get("payload") or {}
        name = _norm_name(payload.get("name"))
        new_name = _norm_name(payload.get("new_name"))
        if kind == "item_retire":
            if name:
                freed.setdefault(temp_id, set()).add(name)
                target.setdefault(temp_id, set()).add(name)
        elif kind == "item_update":
            if name:
                target.setdefault(temp_id, set()).add(name)
            if name and new_name:
                freed.setdefault(temp_id, set()).add(name)
            if new_name:
                claimed.setdefault(temp_id, set()).add(new_name)
        elif kind == "item_create":
            if name:
                claimed.setdefault(temp_id, set()).add(name)
    # A tag_create child claims its tag; any child that names the tag waits for it.
    for child in children:
        temp_id = child["temp_id"]
        kind = child["kind"]
        payload = child.get("payload") or {}
        if kind == "tag_create":
            tag_name = _norm_name(payload.get("name"))
            if tag_name:
                claimed.setdefault(temp_id, set()).add(("tag", tag_name))
        else:
            for tag_name in tag.referenced_tag_names(kind, payload):
                target.setdefault(temp_id, set()).add(("tag", _norm_name(tag_name)))
    # Character option names are keyed by option type, apart from item names.
    for child in children:
        temp_id = child["temp_id"]
        kind = child["kind"]
        payload = child.get("payload") or {}
        if kind in OPTION_KINDS:
            new_name = _norm_name(payload.get("name"))
            if new_name:
                claimed.setdefault(temp_id, set()).add((payload.get("option_type"), new_name))
        elif kind == "starting_class_entry":
            class_name = _norm_name(payload.get("class_name"))
            if class_name:
                target.setdefault(temp_id, set()).add(("classes", class_name))
        elif kind == "starting_background_entry":
            background = _norm_name(payload.get("background"))
            if background:
                target.setdefault(temp_id, set()).add(("backgrounds", background))
    edges = {child["temp_id"]: set() for child in children}
    for b in children:
        bid = b["temp_id"]
        # A name B frees itself (retire, or rename of its target) must not also
        # make B wait on whoever claims that name: freeing is what lets the
        # claimer run after B, which the freed(A) ∩ claimed(B) edge already says.
        b_targets = target.get(bid, set()) - freed.get(bid, set())
        for a in children:
            aid = a["temp_id"]
            if aid == bid:
                continue
            if freed.get(aid, set()) & claimed.get(bid, set()):
                edges[bid].add(aid)
            if claimed.get(aid, set()) & b_targets:
                edges[bid].add(aid)
    return edges


def _replace_cycle_errors(children) -> dict:
    """A new item cannot take the retired name and also be the replacement.

    The retire must run after the new item (it names it), and the new item must
    run after the retire (it claims the name the retire frees).
    """
    new_items = {c["temp_id"]: c for c in children if c["kind"] == "item_create"}
    errors = {}
    for child in children:
        if child["kind"] != "item_retire":
            continue
        payload = child["payload"]
        replace_with = payload.get("replace_with")
        ref = replace_with.get("item_ref") if isinstance(replace_with, dict) else None
        new = new_items.get(ref) if isinstance(ref, str) else None
        retired_name = _norm_name(payload.get("name"))
        if (
            new is not None
            and retired_name
            and _norm_name(new["payload"].get("name")) == retired_name
        ):
            errors[f"{child['temp_id']}.replace_with"] = (
                f'{ref} takes the name "{payload.get("name")}" that this retire frees, '
                "and it is also the replacement. Give the new item another name."
            )
    return errors


def _duplicate_target_name_errors(children) -> dict:
    """One item name may be the target of only one update/retire child.

    Returns ``{temp_id: message}``; the message names both temp ids.
    """
    errors = {}
    seen = {}
    for child in children:
        if child["kind"] not in ITEM_CHANGE_KINDS:
            continue
        payload = child.get("payload") or {}
        raw_name = payload.get("name")
        norm = _norm_name(raw_name)
        if not norm:
            continue
        if norm in seen:
            first = seen[norm]
            errors[child["temp_id"]] = (
                f"{child['temp_id']}: item name {raw_name!r} is already the target of "
                f"{first}. Only one update or retire child may target the same name."
            )
        else:
            seen[norm] = child["temp_id"]
    return errors


def _duplicate_enchantment_target_errors(children) -> dict:
    """One enchantment id may be the target of only one update/retire child."""
    errors = {}
    seen = {}
    for child in children:
        if child["kind"] not in ENCHANTMENT_CHANGE_KINDS:
            continue
        target_id = (child.get("payload") or {}).get("enchantment_id")
        if target_id is None:
            continue
        if target_id in seen:
            errors[child["temp_id"]] = (
                f"{child['temp_id']}: enchantment {target_id} is already the target of "
                f"{seen[target_id]}. Only one update or retire child may target the same "
                "enchantment."
            )
        else:
            seen[target_id] = child["temp_id"]
    return errors


def _normalize_item_raw(raw: dict) -> dict:
    """Normalize an item_update/item_retire payload for comparison.

    Applies ``saved_payload_to_raw`` to both sides, then folds ``weight_lb``
    back to hundredths, so ``"2.0"`` (agent input) and ``200`` hundredths
    (stored payload) compare equal.
    """
    from .item import saved_payload_to_raw, validate_weight_lb

    normalized = saved_payload_to_raw(dict(raw or {}))
    if "weight_lb" in normalized:
        try:
            normalized["weight_hundredth_lb"] = validate_weight_lb(normalized["weight_lb"])
        except ChangeInvalid:
            pass  # invalid input compares as-is; the mismatch is reported anyway
        normalized.pop("weight_lb", None)
    return normalized


def _record_child_error(errors, failed, temp_id, exc):
    """Record one child's dry-run failure in ``errors`` and mark it failed.

    ``failed`` temp ids cascade: later children that reference them are skipped
    silently because the root cause is already listed.
    """
    failed.add(temp_id)
    exc_errors = getattr(exc, "errors", {})
    if exc_errors:
        for field, fmsg in exc_errors.items():
            errors[f"{temp_id}.{field}"] = f"{temp_id}: {fmsg}"
    else:
        errors[temp_id] = f"{temp_id}: {exc}"


def _adventure_ref_dicts(payload):
    """Yield ``(path, dict)`` for each adventure gate and outcome reward item.

    Levels with a bad shape are skipped: the tree validator reports them.
    """
    adventure = payload.get("adventure") if isinstance(payload, dict) else None
    prompts = adventure.get("prompts") if isinstance(adventure, dict) else None
    if not isinstance(prompts, list):
        return
    for p_idx, prompt in enumerate(prompts):
        choices = prompt.get("choices") if isinstance(prompt, dict) else None
        if not isinstance(choices, list):
            continue
        for c_idx, choice in enumerate(choices):
            if not isinstance(choice, dict):
                continue
            base = f"prompts[{p_idx}].choices[{c_idx}]"
            gate = choice.get("gate")
            if isinstance(gate, dict):
                yield f"{base}.gate", gate
            goes_to = choice.get("goes_to")
            outcome = goes_to.get("outcome") if isinstance(goes_to, dict) else None
            entries = outcome.get("entries") if isinstance(outcome, dict) else None
            if not isinstance(entries, list):
                continue
            for e_idx, entry in enumerate(entries):
                items = entry.get("items") if isinstance(entry, dict) else None
                if not isinstance(items, list):
                    continue
                for i_idx, item in enumerate(items):
                    if isinstance(item, dict):
                        yield f"{base}.goes_to.outcome.entries[{e_idx}].items[{i_idx}]", item


def _walk_refs(payload, kind, fn):
    """Walk every ref location.

    ``fn(item_dict, ref_key, value, target_key, target_family)`` is called for
    each dict at the end of a ref path (slot option / reward item / stock line).

    Path shape: ``container_key`` (top-level list) -> ``list_key`` (list inside
    each group, or None for top-level) -> ``ref_key`` (the key holding ``$temp_id``).
    """
    for container_key, list_key, ref_key, target_key, target_family in REF_SPECS.get(kind, ()):
        if target_family == "source":
            source_type = payload.get("source_type") if isinstance(payload, dict) else None
            target_family = (
                SOURCE_TYPE_FAMILY.get(source_type) if isinstance(source_type, str) else None
            )
        if container_key is None:
            # Top-level ref (e.g., shop_ref on shop_stock_update)
            if isinstance(payload, dict):
                fn(payload, ref_key, payload.get(ref_key), target_key, target_family)
            continue

        container = payload.get(container_key)
        if list_key is None and isinstance(container, dict):
            # One object, not a list (replace_with on item_retire)
            fn(container, ref_key, container.get(ref_key), target_key, target_family)
            continue
        if not isinstance(container, list):
            continue
        if list_key is None:
            # Container is directly the list of items (e.g., lines in shop_stock_update)
            items = container
        else:
            # Container is a list of groups, each containing a list_key
            items = []
            for group in container:
                if not isinstance(group, dict):
                    continue
                group_items = group.get(list_key)
                if isinstance(group_items, list):
                    items.extend(group_items)
        for item in items:
            if isinstance(item, dict):
                fn(item, ref_key, item.get(ref_key), target_key, target_family)
    if kind == "downtime_action_create":
        for _path, d in _adventure_ref_dicts(payload):
            fn(d, "item_ref", d.get("item_ref"), "item_id", "item")


def _resolve_refs(payload, kind, temp_to_id, declared, temp_id_to_target):
    """Replace ``item_ref: "$temp"`` / ``shop_ref: "$temp"`` with real ids in place.

    ``temp_to_id`` maps (family, temp_id) to the real ids the dry run already created.
    ``declared`` is every temp id in the bundle. A ref to a temp id declared
    later in the bundle is a forward ref and is refused.
    ``temp_id_to_target`` maps temp_id to ``(child kind, family)`` for type checking refs.
    """

    def fn(item, ref_key, value, target_key, target_family):
        if (kind in STARTING_TABLES or kind in STRICT_REF_KINDS) and ref_key in item:
            if target_key in item:
                raise ChangeInvalid(f"Both {target_key} and {ref_key} provided. Use exactly one.")
            if not isinstance(value, str) or not TEMP_ID_RE.fullmatch(value):
                raise ChangeInvalid(f"{ref_key} must be a temporary item ID such as $item1.")
            if target_family is None:
                raise ChangeInvalid(
                    f"{ref_key} needs source_type subclasses, classes, species or backgrounds."
                )
        if not (isinstance(value, str) and value.startswith("$")):
            return  # a real id, or no ref at this position
        temp_id = value
        key = (target_family, temp_id)
        # Type check: item_ref must point to item_create, shop_ref to shop_create.
        actual_kind, actual_family = temp_id_to_target.get(temp_id, (None, None))
        if actual_kind and actual_family != target_family:
            label = actual_family or _kind_label(actual_kind)
            raise ChangeInvalid(f"{temp_id} is a {label}, not a {target_family}.")
        if key not in temp_to_id:
            if temp_id in declared:
                raise ChangeInvalid(
                    f"Forward ref: {temp_id} (a ref must point to an earlier child)."
                )
            raise ChangeInvalid(f"Unknown temp id: {temp_id}.")
        item[target_key] = temp_to_id[key]
        del item[ref_key]

    _walk_refs(payload, kind, fn)


def _restore_refs(payload, kind, id_to_temp):
    """Put ``item_ref`` / ``shop_ref`` back where the dry run created the id from a temp id.

    Dry-run ids are new primary keys, distinct from every pre-existing id, so
    only ids that came from a temp id are restored. Safe even if validation
    reorders lists, because matching is by id, not by position.
    """
    count = 0

    def fn(item, ref_key, value, target_key, target_family):
        nonlocal count
        item_id = item.get(target_key)
        if isinstance(item_id, int):
            key = (target_family, item_id)
            if key in id_to_temp:
                item[ref_key] = id_to_temp[key]
                del item[target_key]
                count += 1

    _walk_refs(payload, kind, fn)
    return count


def _collect_refs(payload, kind):
    """Return the temp ids referenced at ref locations, in document order.

    Each entry is a tuple (temp_id, target_family).
    """
    refs = []

    def fn(item, ref_key, value, target_key, target_family):
        if isinstance(value, str) and value.startswith("$"):
            refs.append((value, target_family))

    _walk_refs(payload, kind, fn)
    return refs


def _shop_date_clash_errors(cleaned_children) -> dict:
    """Clash errors: a dated shop child that a rotation child lists by shop_ref.

    A shop with start_date or end_date already gets its own one-shop rotation
    at approval, so a bundle rotation must not list that shop. Returns a dict
    keyed ``{rotation_temp}.shops[{i}]`` -> message, or {} when there is no
    clash. The message names the shop and the rotation and says how to fix.
    """
    errors = {}
    dated_by_temp = {}
    for child in cleaned_children:
        if child["kind"] != "shop_create":
            continue
        payload = child["payload"] or {}
        if payload.get("start_date") is None and payload.get("end_date") is None:
            continue
        dated_by_temp[child["temp_id"]] = child

    for child in cleaned_children:
        if child["kind"] != "rotation_create":
            continue
        rot_temp = child["temp_id"]
        shops = (child["payload"] or {}).get("shops") or []
        if not isinstance(shops, list):
            continue
        for shop_idx, entry in enumerate(shops):
            if not isinstance(entry, dict):
                continue
            shop_ref = entry.get("shop_ref")
            if shop_ref is None or shop_ref not in dated_by_temp:
                continue
            shop_child = dated_by_temp[shop_ref]
            shop_name = (shop_child["payload"] or {}).get("name")
            if isinstance(shop_name, str) and shop_name.strip():
                shop_text = f"{shop_ref} ({shop_name.strip()})"
            else:
                shop_text = shop_ref
            errors[f"{rot_temp}.shops[{shop_idx}]"] = (
                f"{rot_temp}: shops[{shop_idx}]: shop {shop_text} has "
                f"start_date/end_date, and rotation {rot_temp} also lists it. "
                f"A shop with dates already gets its own one-shop rotation. "
                f"Remove the dates from the shop, or take the shop out of "
                f"the rotation."
            )
    return errors


_GOAL_ID_REF_PAIRS = (
    ("item_id", "item_ref"),
    ("shop_id", "shop_ref"),
    ("quest_id", "quest_ref"),
    ("downtime_action_id", "downtime_action_ref"),
)


def _goal_ref_entries(payload):
    """Yield ``(path, dict)`` for each item need and planned reward of a goal child."""
    for key in ("item_needs", "planned_rewards"):
        rows = payload.get(key)
        for index, entry in enumerate(rows if isinstance(rows, list) else []):
            if isinstance(entry, dict):
                yield f"{key}[{index}]", entry


def _held_temp_ids(child) -> set:
    """Temp ids of the siblings a pending goal child holds closed (not its item needs)."""
    return {
        temp_id
        for temp_id, family in _collect_refs(child.payload or {}, child.kind)
        if family != "item"
    }


def _goal_holders(parent, child) -> list:
    """Pending goal children of ``parent`` that plan ``child`` as a reward."""
    return [
        goal
        for goal in parent.children.filter(
            status=ProposedChange.Status.PENDING, kind__in=GOAL_KINDS
        )
        if child.temp_id in _held_temp_ids(goal)
    ]


def _payload_name(payload, fallback) -> str:
    """Display name from a payload: ``name``, else an enchantment's ``name_pattern``."""
    payload = payload or {}
    return payload.get("name") or payload.get("name_pattern") or fallback


def waiting_names(child, parent, approved_temp_ids, children=None):
    """Names of siblings this pending child waits for (not yet approved).

    Ref dependencies name the sibling's payload name. Name dependencies
    (item_update/item_retire children) name the sibling with its kind label and
    temp id, for example ``"Retire item: Rope ($retire_rope)"``.

    Pass ``children`` (the parent's loaded children) to run no query.
    """
    if children is None:
        children = list(parent.children.all())
    by_temp = {}
    for c in children:
        by_temp.setdefault(c.temp_id, c)
    names = []
    for temp_id, _family in _collect_refs(child.payload or {}, child.kind):
        if temp_id in approved_temp_ids:
            continue
        sibling = by_temp.get(temp_id)
        if sibling is not None:
            names.append(_payload_name(sibling.payload, temp_id))
        else:
            names.append(temp_id)
    siblings = [
        {"temp_id": c.temp_id, "kind": c.kind, "payload": c.payload or {}} for c in children
    ]
    for temp_id in sorted(_name_predecessors(siblings).get(child.temp_id, set())):
        if temp_id in approved_temp_ids:
            continue
        sibling = by_temp.get(temp_id)
        if sibling is None:
            names.append(temp_id)
            continue
        try:
            label = get_kind(sibling.kind).label
        except ChangeInvalid:
            label = sibling.kind
        payload_name = _payload_name(sibling.payload, temp_id)
        names.append(f"{label}: {payload_name} ({temp_id})")
    return names


def _starting_overlap_errors(children):
    """Compare canonical targets, including both bounds of a moved class entry."""
    targets = {}
    errors = {}
    for child in children:
        table = STARTING_TABLES.get(child["kind"])
        payload = child.get("cleaned")
        if table is None or payload is None:
            continue
        temp_id = child["temp_id"]
        name = payload.get("class_name", payload.get("background", ""))
        key = (payload["template_id"], table, name)
        bounds = [(payload.get("min_level", 0), payload.get("max_level", 0))]
        before = child.get("before", {})
        if table == "class" and "min_level" in before:
            bounds.append((before["min_level"], before["max_level"]))
        previous = targets.setdefault(key, [])
        for lower, upper in bounds:
            for other_lower, other_upper, other_id in previous:
                if lower <= other_upper and other_lower <= upper:
                    errors[temp_id] = (
                        f"{temp_id}: starting targets {other_id} and {temp_id} overlap "
                        f"in {payload['template_name']} ({name or table})."
                    )
                    break
        previous.extend((lower, upper, temp_id) for lower, upper in bounds)
    return errors


def validate(club, raw: dict, applied: dict | None = None) -> dict:
    """Dry-run validate a bundle. Rolls back every write. Returns the cleaned
    bundle payload with ``item_ref`` / ``shop_ref`` restored at ref positions.

    Accepts either ``children`` (native bundle format) or ``items``/
    ``item_updates``/``item_retires``/``shops``/``stock``/``rotation``/``action``/
    ``quest``/``starting_entries`` (the flat MCP tool format).
    Flat entries are converted to ``children`` with appropriate kinds.

    ``applied`` maps temp id -> ``{"payload": ..., "before": ...}`` for
    decided item changes and starting entries. Their stored payload and
    snapshot are reused.
    """
    reject_unknown(raw, {"name", "children", *FLAT_KEYS})

    name = (raw.get("name") or "").strip()
    children_raw = raw.get("children")
    if children_raw is None:
        children_raw = flat_to_children(raw)
    if not isinstance(children_raw, list):
        raise ChangeInvalid("children must be a list of child proposals.")
    if not children_raw:
        raise ChangeInvalid("A bundle needs 1 or more children.")
    if len(children_raw) > MAX_BUNDLE_CHILDREN:
        raise ChangeInvalid(f"children exceeds the maximum of {MAX_BUNDLE_CHILDREN}.")

    errors = {}  # "<temp_id>" or "<temp_id>.<field>" -> message
    failed = set()  # temp ids whose child failed; cascades to dependents
    seen = set()
    cleaned_children = []

    # Per-child shape checks, collected so every problem is reported at once.
    for index, child in enumerate(children_raw):
        where = f"children[{index}]"
        if not isinstance(child, dict):
            errors[where] = f"{where} must be an object."
            continue
        temp_id = child.get("temp_id")
        kind_key = child.get("kind")
        payload = child.get("payload")
        try:
            _validate_temp_id(temp_id, where)
        except ChangeInvalid as exc:
            errors[where] = str(exc)
            continue
        if temp_id in seen:
            errors[where] = f"{where}: duplicate temp id {temp_id}."
            continue
        seen.add(temp_id)
        if not isinstance(kind_key, str) or kind_key not in CHILD_KINDS:
            errors[where] = (
                f"{where}: kind {kind_key!r} is not allowed in a bundle. "
                f"Allowed: {', '.join(sorted(CHILD_KINDS))}."
            )
            continue
        # A child of an off feature reports and waits: it is not applied,
        # but the error is collected with every other problem at once.
        kind = get_kind(kind_key)
        child_feature = getattr(kind, "feature", None)
        if child_feature is not None:
            off_message = feature_off_message(club, child_feature)
            if off_message is not None:
                errors[temp_id] = f"{temp_id}: {off_message}"
                failed.add(temp_id)
                continue
        if not isinstance(payload, dict):
            errors[where] = f"{where}: payload must be an object."
            continue
        cleaned_children.append({"temp_id": temp_id, "kind": kind_key, "payload": payload})

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    # One quest rule: a bundle may hold at most one quest.
    quest_count = sum(1 for child in cleaned_children if child["kind"] == "quest_create")
    if quest_count > 1:
        raise ChangeInvalid("A bundle may hold at most one quest.")

    # One rotation rule: a bundle may hold at most one rotation.
    rotation_count = sum(1 for child in cleaned_children if child["kind"] == "rotation_create")
    if rotation_count > 1:
        raise ChangeInvalid("A bundle may hold at most one rotation.")

    # Decided children have already been checked against the submitted payload.
    applied = applied or {}
    for child in cleaned_children:
        stored = applied.get(child["temp_id"])
        if stored is not None:
            child["payload"] = copy.deepcopy(stored["payload"])

    # One-target-per-name rule: a name may be targeted by only one update/retire.
    errors.update(_duplicate_target_name_errors(cleaned_children))
    errors.update(_duplicate_enchantment_target_errors(cleaned_children))
    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    # Bundle-specific rules: no id+ref in same position, no change/remove in stock.
    for child in cleaned_children:
        temp_id = child["temp_id"]
        payload = child["payload"]
        if child["kind"] == "shop_stock_update":
            # Check for shop_ref or shop_id
            if "shop_id" not in payload and "shop_ref" not in payload:
                errors[temp_id] = f"{temp_id}: stock entry requires shop_ref or shop_id."
            # Check for both shop_id and shop_ref
            if "shop_id" in payload and "shop_ref" in payload:
                errors[temp_id] = f"{temp_id}: both shop_id and shop_ref provided."
            for line_idx, line in enumerate(payload.get("enchantment_lines") or []):
                if not isinstance(line, dict):
                    continue
                if "enchantment_id" in line and "enchantment_ref" in line:
                    errors[f"{temp_id}.enchantment_lines[{line_idx}]"] = (
                        f"{temp_id}: enchantment_lines[{line_idx}]: "
                        "both enchantment_id and enchantment_ref provided."
                    )
                if line.get("action") not in (None, "add"):
                    errors[f"{temp_id}.enchantment_lines[{line_idx}]"] = (
                        f"{temp_id}: enchantment_lines[{line_idx}]: "
                        "Bundle stock lines can only add. Use propose_shop_stock to "
                        "change or remove stock."
                    )
            lines = payload.get("lines") or []
            for line_idx, line in enumerate(lines):
                if not isinstance(line, dict):
                    continue
                # Check for both id and ref of one pair
                for id_key, ref_key in _ID_REF_PAIRS:
                    if id_key in line and ref_key in line:
                        errors[f"{temp_id}.lines[{line_idx}]"] = (
                            f"{temp_id}: lines[{line_idx}]: both {id_key} and {ref_key} provided."
                        )
                # Check for change/remove actions (bundle stock lines can only add)
                action = line.get("action")
                if action in ("change", "remove"):
                    errors[f"{temp_id}.lines[{line_idx}]"] = (
                        f"{temp_id}: lines[{line_idx}]: "
                        "Bundle stock lines can only add. Use propose_shop_stock to "
                        "change or remove stock."
                    )
        if child["kind"] == "shop_stock_update" and (
            "buy_mode" in payload or "buy_list" in payload
        ):
            errors[temp_id] = (
                f"{temp_id}: Bundle stock entries cannot change a buy list. Use propose_shop_stock."
            )
        if child["kind"] == "item_retire" and isinstance(payload.get("replace_with"), dict):
            for id_key, ref_key in _ID_REF_PAIRS:
                if id_key in payload["replace_with"] and ref_key in payload["replace_with"]:
                    errors[f"{temp_id}.replace_with"] = (
                        f"{temp_id}: replace_with: both {id_key} and {ref_key} provided."
                    )
        if child["kind"] == "shop_create":
            buy_list = payload.get("buy_list")
            for idx, entry in enumerate(buy_list if isinstance(buy_list, list) else []):
                if isinstance(entry, dict) and "item_id" in entry and "item_ref" in entry:
                    errors[f"{temp_id}.buy_list[{idx}]"] = (
                        f"{temp_id}: buy_list[{idx}]: both item_id and item_ref provided."
                    )
        if child["kind"] == "downtime_action_create":
            for path, obj in _adventure_ref_dicts(payload):
                if "item_id" in obj and "item_ref" in obj:
                    errors[f"{temp_id}.adventure.{path}"] = (
                        f"{temp_id}: adventure.{path}: both item_id and item_ref provided."
                    )
        if child["kind"] == "quest_create":
            payload = child["payload"]
            # Check requirements for both item_id and item_ref
            requirements = payload.get("requirements") or []
            for req_idx, req in enumerate(requirements):
                if isinstance(req, dict) and "item_id" in req and "item_ref" in req:
                    errors[f"{temp_id}.requirements[{req_idx}]"] = (
                        f"{temp_id}: requirements[{req_idx}]: both item_id and item_ref provided."
                    )
            # Check rewards for both item_id and item_ref
            rewards = payload.get("rewards") or []
            for rew_idx, rew in enumerate(rewards):
                if isinstance(rew, dict) and "item_id" in rew and "item_ref" in rew:
                    errors[f"{temp_id}.rewards[{rew_idx}]"] = (
                        f"{temp_id}: rewards[{rew_idx}]: both item_id and item_ref provided."
                    )
        if child["kind"] in GOAL_KINDS:
            for where, entry in _goal_ref_entries(payload):
                for id_key, ref_key in _GOAL_ID_REF_PAIRS:
                    if id_key in entry and ref_key in entry:
                        errors[f"{temp_id}.{where}"] = (
                            f"{temp_id}: {where}: both {id_key} and {ref_key} provided."
                        )
        if child["kind"] == "rotation_create":
            payload = child["payload"]
            for shop_idx, s in enumerate(payload.get("shops") or []):
                if isinstance(s, dict) and "shop_id" in s and "shop_ref" in s:
                    errors[f"{temp_id}.shops[{shop_idx}]"] = (
                        f"{temp_id}: shops[{shop_idx}]: both shop_id and shop_ref provided."
                    )

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    # Clash rule: a shop with dates plus a rotation that lists it by shop_ref.
    # Seeded here (after the early raise above, before the dry run) so child
    # errors join the same dict and every problem reports at once.
    errors.update(_shop_date_clash_errors(cleaned_children))

    errors.update(_replace_cycle_errors(cleaned_children))
    option_predecessors = _name_predecessors(cleaned_children)
    declared = {child["temp_id"] for child in cleaned_children}
    # Map temp_id -> (kind, family) for type checking refs.
    temp_id_to_target = {
        child["temp_id"]: (child["kind"], _ref_family(child["kind"], child["payload"]))
        for child in cleaned_children
    }

    # Dry run: validate and apply each child in order so later children see the
    # real rows the earlier children would create. Every problem is collected
    # instead of stopping at the first; a child that references a failed child
    # is skipped silently because the root cause is already listed.
    with transaction.atomic():
        temp_to_id = {}  # (family, temp_id) -> real id created in this dry run
        id_to_temp = {}  # (family, real_id) -> temp_id (for restoring refs)
        starting_probes = []
        for child in cleaned_children:
            temp_id = child["temp_id"]
            stored = applied.get(temp_id)
            if stored is not None:
                # Already applied for real: reuse the stored payload and before.
                child["cleaned"] = copy.deepcopy(stored["payload"])
                child["before"] = stored.get("before", {})
                family = _ref_family(child["kind"], child["cleaned"])
                if family is not None and stored.get("target_id") is not None:
                    temp_to_id[(family, temp_id)] = stored["target_id"]
                    id_to_temp[(family, stored["target_id"])] = temp_id
                continue
            kind = get_kind(child["kind"])
            payload = copy.deepcopy(child["payload"])

            # Cascade: skip a starting entry whose new option failed.
            if child["kind"] in STARTING_TABLES and (
                option_predecessors.get(temp_id, set()) & failed
            ):
                failed.add(temp_id)
                continue

            # Cascade: skip children that reference a failed child.
            child_refs = [
                ref_temp
                for ref_temp, _fam in _collect_refs(payload, child["kind"])
                if ref_temp in failed
            ]
            if child_refs:
                failed.add(temp_id)
                continue

            try:
                _resolve_refs(payload, child["kind"], temp_to_id, declared, temp_id_to_target)
            except ChangeInvalid as exc:
                _record_child_error(errors, failed, temp_id, exc)
                continue
            try:
                cleaned = kind.validate(club, payload)
            except ChangeInvalid as exc:
                _record_child_error(errors, failed, temp_id, exc)
                continue
            probe = ProposedChange(club=club, kind=child["kind"], payload=cleaned, before={})
            if (
                child["kind"] in ITEM_CHANGE_KINDS
                or child["kind"] in ENCHANTMENT_CHANGE_KINDS
                or child["kind"] in OPTION_KINDS
                or child["kind"] in CHARACTER_UPDATE_KINDS
                or child["kind"] == "goal_update"
                or child["kind"] in STARTING_TABLES
            ):
                probe.before = kind.snapshot(club, cleaned)
            if child["kind"] in STARTING_TABLES:
                # Resolve every starting target against the original tables before
                # any starting write can change a target or create a probe entry ID.
                child["cleaned"] = cleaned
                child["before"] = probe.before
                starting_probes.append((temp_id, kind, probe))
                continue
            try:
                target = kind.apply(probe, None)
            except (ChangeInvalid, LimitReached) as exc:
                _record_child_error(errors, failed, temp_id, exc)
                continue
            # Register ref targets: only the kinds in REF_TARGET_FAMILY provide
            # ref targets for other children to use.
            family = _ref_family(child["kind"], cleaned)
            if family is not None:
                probe.target_id = target.pk
                temp_to_id[(family, child["temp_id"])] = probe.target_id
                id_to_temp[(family, probe.target_id)] = child["temp_id"]
            child["cleaned"] = cleaned
            child["before"] = probe.before
        overlaps = _starting_overlap_errors(cleaned_children)
        errors.update(overlaps)
        if not overlaps:
            for temp_id, kind, probe in starting_probes:
                try:
                    kind.apply(probe, None)
                except (ChangeInvalid, LimitReached) as exc:
                    _record_child_error(errors, failed, temp_id, exc)

        # Restore refs so the stored payload keeps temp ids.
        for child in cleaned_children:
            if "cleaned" in child:
                _restore_refs(child["cleaned"], child["kind"], id_to_temp)
        transaction.set_rollback(True)

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    first_cleaned = cleaned_children[0]["cleaned"] or {}
    first_name = first_cleaned.get("name") or first_cleaned.get("name_pattern") or "unnamed"
    return {
        "name": name or f"Bundle: {first_name}",
        "children": [
            {
                "temp_id": child["temp_id"],
                "kind": child["kind"],
                "payload": child["cleaned"],
                "before": child.get("before", {}),
            }
            for child in cleaned_children
        ],
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new bundle."""
    return {}


def _temp_to_id_map(parent):
    """Map (family, temp_id) -> real target id for the parent's approved children."""
    result = {}
    for child in parent.children.filter(status=ProposedChange.Status.APPROVED):
        family = _ref_family(child.kind, child.payload)
        if family is not None:
            result[(family, child.temp_id)] = child.target_id
    return result


def ordered_children(parent):
    """Return parent's children in dependency order.

    Stable sort: refs and name dependencies (item_update/item_retire) pull the
    children they depend on earlier. Ties keep id order. For a bundle never
    updated, this equals id order.
    """
    children = list(parent.children.all())
    if not children:
        return children

    # Build adjacency: for each child, the temp ids it references (by family).
    child_by_temp = {c.temp_id: c for c in children}
    temp_to_child = {c.temp_id: c for c in children}

    # For each child, collect its ref temp ids (by family) that point to siblings.
    refs_of = {}
    for child in children:
        refs = set()
        payload = child.payload or {}
        for temp_id, _family in _collect_refs(payload, child.kind):
            if temp_id in temp_to_child:
                refs.add(temp_id)
        refs_of[child.temp_id] = refs

    # Name dependencies (item_update/item_retire) add edges on top of refs.
    child_dicts = [
        {"temp_id": c.temp_id, "kind": c.kind, "payload": c.payload or {}} for c in children
    ]
    for temp_id, preds in _name_predecessors(child_dicts).items():
        if temp_id in refs_of:
            refs_of[temp_id] |= preds

    # Topological sort: referenced children come first. Stable on id for ties.
    # Kahn's algorithm with id as tiebreaker.
    in_degree = {c.temp_id: 0 for c in children}
    dependents = {c.temp_id: [] for c in children}
    for child in children:
        for ref_temp in refs_of[child.temp_id]:
            dependents[ref_temp].append(child.temp_id)
            in_degree[child.temp_id] += 1

    # Start with zero in-degree, sorted by id for stability.
    zero_degree = [c.temp_id for c in children if in_degree[c.temp_id] == 0]
    queue = sorted(zero_degree, key=lambda t: child_by_temp[t].id)
    result = []
    while queue:
        temp = queue.pop(0)
        result.append(child_by_temp[temp])
        for dep in dependents[temp]:
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                # Insert keeping id order
                queue.append(dep)
                queue.sort(key=lambda t: child_by_temp[t].id)
    # A cycle must never drop a child: append any leftovers by id.
    if len(result) < len(children):
        seen = {c.temp_id for c in result}
        for child in sorted(children, key=lambda c: c.id):
            if child.temp_id not in seen:
                result.append(child)
    return result


def apply_child(child, actor, ids):
    """Apply one pending child: resolve refs to real ids, run the child kind's
    apply on a probe row, copy applied/target back, and mark the child approved."""
    kind = get_kind(child.kind)
    payload = copy.deepcopy(child.payload or {})
    try:
        _resolve_refs(payload, child.kind, ids, set(ids.keys()), {})
    except ChangeInvalid as exc:
        raise ChangeInvalid(f"{child.temp_id}: {exc}", errors=exc.errors) from exc
    probe = ProposedChange(
        club=child.club, kind=child.kind, payload=payload, before=child.before or {}
    )
    require_agent_room(child.club, [child.kind])
    try:
        target = kind.apply(probe, actor)
    except LimitReached as exc:
        raise refused_from(exc) from exc
    child.applied = probe.applied
    child.target = target
    child.status = ProposedChange.Status.APPROVED
    child.approved_by = actor
    child.approved_at = timezone.now()
    child.save(
        update_fields=[
            "applied",
            "target_content_type",
            "target_id",
            "status",
            "approved_by",
            "approved_at",
        ]
    )
    write_audit(child, actor, TokenAuditLog.Action.APPROVE)
    return child


def undo_child(child, actor):
    """Undo one approved child and mark it reversed."""
    if child.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved children can be undone")
    kind = get_kind(child.kind)
    kind.undo(child, actor)
    child.status = ProposedChange.Status.REVERSED
    child.reversed_by = actor
    child.reversed_at = timezone.now()
    child.save(update_fields=["status", "reversed_by", "reversed_at"])
    write_audit(child, actor, TokenAuditLog.Action.UNDO)


def apply(change, actor):
    """Apply every child of the bundle in dependency order. Approved children
    contribute their target id; pending children are applied. Any error aborts
    the whole services.changes.approve transaction, so nothing remains."""
    children = list(change.children.select_for_update().order_by("id"))
    # Re-order by dependency while keeping the locked queryset
    ordered = ordered_children(change)
    # Map by pk to preserve the lock
    by_pk = {c.pk: c for c in children}
    ordered_locked = [by_pk[c.pk] for c in ordered if c.pk in by_pk]

    require_agent_room(
        change.club,
        [c.kind for c in ordered_locked if c.status == ProposedChange.Status.PENDING],
    )
    ids = _temp_to_id_map(change)
    applied_children = {}
    for child in ordered_locked:
        if child.status == ProposedChange.Status.APPROVED:
            applied_children[child.temp_id] = {"kind": child.kind, "id": child.target_id}
            family = _ref_family(child.kind, child.payload)
            if family is not None:
                ids[(family, child.temp_id)] = child.target_id
            continue
        apply_child(child, actor, ids)
        family = _ref_family(child.kind, child.payload)
        if family is not None:
            ids[(family, child.temp_id)] = child.target_id
        applied_children[child.temp_id] = {"kind": child.kind, "id": child.target_id}
    change.applied = {"children": applied_children}
    change.target = None
    return None


def approve_child(child, actor, expected_revision=None, expected_parent_revision=None):
    """Approve one child of a bundle (used by the bundle page). Refuses if the
    parent or child is not pending, if the child or the bundle changed since the
    page showed them (ChangeStale; None skips a check), or if the child waits on
    unapproved siblings. When no child stays pending, marks the parent approved."""
    with transaction.atomic():
        parent = ProposedChange.objects.select_for_update().get(pk=child.parent_id)
        child = ProposedChange.objects.select_for_update().get(pk=child.pk)
        if parent.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(f"The bundle is already {parent.status}.")
        if child.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending children can be approved (current: {child.status})."
            )
        if expected_revision is not None and expected_revision != child.revision:
            raise ChangeStale("This bundle changed after it was shown.")
        if expected_parent_revision is not None and expected_parent_revision != parent.revision:
            raise ChangeStale("This bundle changed after it was shown.")
        # Feature off: the child waits; it is not approved.
        child_off = kind_feature_off(child)
        if child_off is not None:
            raise ChangeNotApplicable(child_off)
        holders = _goal_holders(parent, child)
        if holders:
            goal_name = _payload_name(holders[0].payload, holders[0].temp_id)
            raise ChangeNotApplicable(
                f"The goal {goal_name!r} plans this as a reward and keeps it closed until the "
                "goal finishes. Approve the goal: it approves this with it."
            )
        approved_temp_ids = {
            c.temp_id for c in parent.children.filter(status=ProposedChange.Status.APPROVED)
        }
        held = []
        if child.kind in GOAL_KINDS:
            wanted = _held_temp_ids(child)
            held = [
                c
                for c in ordered_children(parent)
                if c.temp_id in wanted and c.status == ProposedChange.Status.PENDING
            ]
            approved_temp_ids = approved_temp_ids | {c.temp_id for c in held}
        waiting = []
        for waiter in (*held, child):
            if waiter is not child:
                held_off = kind_feature_off(waiter)
                if held_off is not None:
                    raise ChangeNotApplicable(held_off)
            for name in waiting_names(waiter, parent, approved_temp_ids):
                if name not in waiting:
                    waiting.append(name)
        if waiting:
            raise ChangeNotApplicable("Waiting for: " + ", ".join(waiting))
        ids = _temp_to_id_map(parent)
        # Planned targets approve in the goal's transaction, so none is ever live alone.
        for sibling in held:
            apply_child(sibling, actor, ids)
            family = _ref_family(sibling.kind, sibling.payload)
            if family is not None:
                ids[(family, sibling.temp_id)] = sibling.target_id
        apply_child(child, actor, ids)
        if not parent.children.filter(status=ProposedChange.Status.PENDING).exists():
            parent.status = ProposedChange.Status.APPROVED
            parent.applied = {
                "children": {
                    c.temp_id: {"kind": c.kind, "id": c.target_id}
                    for c in parent.children.order_by("id")
                }
            }
            parent.approved_by = actor
            parent.approved_at = timezone.now()
            parent.save(update_fields=["status", "applied", "approved_by", "approved_at"])
            write_audit(parent, actor, TokenAuditLog.Action.APPROVE)
    return child


def undo(change, actor):
    """Undo every approved child in reverse dependency order, then reverse the
    bundle. A refusal changes nothing (the service transaction rolls back)."""
    children = list(change.children.select_for_update().order_by("id"))
    # Re-order by dependency while keeping the locked queryset
    ordered = ordered_children(change)
    by_pk = {c.pk: c for c in children}
    ordered_locked = [by_pk[c.pk] for c in ordered if c.pk in by_pk]

    for child in reversed(ordered_locked):
        if child.status != ProposedChange.Status.APPROVED:
            continue
        try:
            undo_child(child, actor)
        except ChangeNotUndoable as exc:
            name = _child_name(child)
            raise ChangeNotUndoable(f"{name}: {exc}") from exc
    change.status = ProposedChange.Status.REVERSED
    change.reversed_by = actor
    change.reversed_at = timezone.now()
    change.save(update_fields=["status", "reversed_by", "reversed_at"])
    write_audit(change, actor, TokenAuditLog.Action.UNDO)
    return change


def _child_name(child) -> str:
    """Return a display name for a bundle child (used by diff and views)."""
    payload = child.payload or {}
    if child.kind == "item_update" and payload.get("new_name"):
        return f"{payload.get('name', child.temp_id)} -> {payload['new_name']}"
    if child.kind == "shop_create":
        return payload.get("name", child.temp_id)
    if child.kind == "shop_stock_update":
        shop_ref = payload.get("shop_ref")
        shop_id = payload.get("shop_id")
        if shop_ref:
            return f"Stock for {shop_ref}"
        if shop_id:
            from shops.models import Shop

            shop = lookups.get(Shop, shop_id)
            if shop:
                return f"Stock for {shop.name}"
            return f"Stock for shop {shop_id}"
        return f"Stock for {child.temp_id}"
    if child.kind in STARTING_TABLES:
        return change_summary(child)
    named = update_display_name(child.kind, payload, child.before, child.temp_id)
    if child.kind == "goal_update" and named == child.temp_id:
        from goals.models import ClubGoal

        goal = lookups.get(ClubGoal, payload.get("goal_id"))
        if goal:
            named = goal.name
    if named:
        return named
    return payload.get("name") or payload.get("name_pattern") or child.temp_id


def _rotation_diff_tail(payload) -> str:
    """Dates and shops fragment for a rotation_create diff row.

    Example: ", opens 2026-06-01, no close date, shops $s1, $s2"
    """
    tail = rotation_summary(payload)
    shops = payload.get("shops") or []
    shop_refs = [
        s.get("shop_ref") or str(s.get("shop_id"))
        for s in shops
        if s.get("shop_ref") or s.get("shop_id") is not None
    ]
    if shop_refs:
        tail += ", shops " + ", ".join(shop_refs)
    return tail


def diff(change) -> list[DiffRow]:
    """One row per child: temp id, kind label and name/status.

    Works for both saved changes (reads child rows from the database) and
    unsaved changes (reads children from the payload, as used during validate).
    """
    rows = []
    db_children = change.children.all() if change.pk else []
    if db_children:
        children_iter = db_children.order_by("id")
        for child in children_iter:
            try:
                kind_label = get_kind(child.kind).label
            except ChangeInvalid:
                kind_label = child.kind
            name = _child_name(child)
            after = f"{kind_label}: {name} ({child.get_status_display()})"
            if child.kind == "shop_create":
                after += rotation_summary(child.payload or {})
            if child.kind == "rotation_create":
                after += _rotation_diff_tail(child.payload or {})
            rows.append(
                DiffRow(
                    label=child.temp_id,
                    before="—",
                    after=after,
                )
            )
    else:
        # Unsaved change: read children from the payload.
        for child in (change.effective_payload or {}).get("children", []):
            try:
                kind_label = get_kind(child.get("kind", "")).label
            except ChangeInvalid:
                kind_label = child.get("kind", "?")
            child_payload = child.get("payload") or {}
            name = (
                child_payload.get("name")
                or child_payload.get("name_pattern")
                or child.get("temp_id", "?")
            )
            if child.get("kind") == "item_update" and (child.get("payload") or {}).get("new_name"):
                name = f"{name} -> {child['payload']['new_name']}"
            named = update_display_name(
                child.get("kind"), child_payload, child.get("before"), child.get("temp_id", "?")
            )
            if named:
                name = named
            if child.get("kind") == "shop_stock_update":
                payload = child.get("payload") or {}
                shop_ref = payload.get("shop_ref")
                shop_id = payload.get("shop_id")
                if shop_ref:
                    name = f"Stock for {shop_ref}"
                elif shop_id:
                    name = f"Stock for shop {shop_id}"
            if child.get("kind") in STARTING_TABLES:
                probe = ProposedChange(
                    club=change.club,
                    kind=child["kind"],
                    payload=child["payload"],
                    before=child["before"],
                )
                name = change_summary(probe)
            after = f"{kind_label}: {name} (pending)"
            if child.get("kind") == "shop_create":
                after += rotation_summary(child.get("payload") or {})
            if child.get("kind") == "rotation_create":
                after += _rotation_diff_tail(child.get("payload") or {})
            rows.append(
                DiffRow(
                    label=child.get("temp_id", "?"),
                    before="—",
                    after=after,
                )
            )
    return rows


_STOCK_LINE_KEYS = ("item_id", "item_ref", "base_item_id", "base_item_ref")
_REPLACE_REF_KEYS = {"item_ref", "base_item_ref", "enchantment_ref"}

_ID_REF_PAIRS = (
    ("item_id", "item_ref"),
    ("base_item_id", "base_item_ref"),
    ("enchantment_id", "enchantment_ref"),
)

# flat key -> (child kind, default temp id prefix or None when temp_id is required)
_ENCHANTMENT_FLAT = (
    ("enchantment_retires", "enchantment_retire", "$enchantment_retire"),
    ("enchantment_updates", "enchantment_update", "$enchantment_update"),
    ("enchantments", "enchantment_create", None),
    ("enchanted_items", "enchanted_item_create", None),
)


# flat key -> (allowed kinds, default temp id prefix)
_CHARACTER_FLAT = (
    ("subclasses", ("subclass_create", "subclass_update"), "$subclass"),
    ("feats", ("feat_create", "feat_update"), "$feat"),
    ("features", ("option_feature_create", "option_feature_update"), "$feature"),
    ("spells", ("spell_create", "spell_update"), "$spell"),
)


def _flat_character_children(flat: dict) -> list[dict]:
    """Children for the subclasses, feats, features and spells flat keys, in that order."""
    children = []
    for key, kinds, prefix in _CHARACTER_FLAT:
        entries = flat.get(key)
        if entries is None:
            continue
        if not isinstance(entries, list):
            raise ChangeInvalid(f"{key} must be a list of child proposals.")
        for idx, entry in enumerate(entries):
            where = f"{key}[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            kind = payload.pop("kind", None)
            if not kind:
                raise ChangeInvalid(f"{where}: kind is required.")
            if kind not in kinds:
                raise ChangeInvalid(
                    f"{where}: kind {kind!r} is not allowed here. Use {' or '.join(kinds)}."
                )
            temp_id = payload.pop("temp_id", f"{prefix}{idx + 1}")
            _validate_temp_id(temp_id, where)
            children.append({"temp_id": temp_id, "kind": kind, "payload": payload})
    return children


def _flat_enchantment_children(flat: dict) -> list[dict]:
    """Children for the four enchantment flat keys, in FLAT_KEYS order."""
    children = []
    for key, kind, prefix in _ENCHANTMENT_FLAT:
        entries = flat.get(key)
        if entries is None:
            continue
        if not isinstance(entries, list):
            raise ChangeInvalid(f"{key} must be a list of child proposals.")
        for idx, entry in enumerate(entries):
            where = f"{key}[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            if prefix is None:
                temp_id = payload.pop("temp_id", None)
                if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                    raise ChangeInvalid(f"{where}: temp_id is required (for example $ench1).")
            else:
                temp_id = payload.pop("temp_id", f"{prefix}{idx + 1}")
                if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                    raise ChangeInvalid(f"{where}: temp_id must match ^\\$[a-z][a-z0-9_]{{0,38}}$.")
            children.append({"temp_id": temp_id, "kind": kind, "payload": payload})
    return children


def flat_to_children(flat: dict) -> list[dict]:
    """Convert and validate flat bundle format to children list.

    Accepts a dict with optional keys: new_tags, character_options, item_retires,
    item_updates, items,
    enchantment_retires, enchantment_updates, enchantments, enchanted_items,
    shops, stock, action, quest.
    Order: new_tags, character_options, subclasses, feats, features, spells, item_retires,
    item_updates, items, enchantment_retires, enchantment_updates, enchantments,
    enchanted_items, shops, stock, rotation, action,
    quest, then starting entries. This order ensures refs resolve and names free up: a retire or
    rename listed earlier frees its old name for a later update or new item;
    items can be referenced by stock, shops can be referenced by stock,
    action can reference items, quest can reference items.

    Each new_tags entry takes a ``name`` and an optional ``temp_id`` (default $tag1..).

    Each character_options entry takes a ``kind`` (character_option_create or
    character_option_update), the fields for that kind and an optional
    ``temp_id`` (default $option1..).

    Each subclasses, feats, features and spells entry takes a ``kind`` (the create or update
    kind of that family), the fields for that kind and an optional ``temp_id``
    (default $subclass1.., $feat1.., $feature1.., $spell1..). A subclass create entry may use
    ``class_ref`` in place of ``class_id``. A feature create entry may use
    ``source_ref`` in place of ``source_id``; it must match ``source_type``
    (``subclasses``, ``classes``, ``species`` or ``backgrounds``).

    Each item/shop/stock/action/quest dict must have a ``temp_id`` field (required for
    items and shops; optional for stock, action and quest with defaults
    $stock1.., $action, $quest). Each item_retires/item_updates entry takes the
    propose_item_retire / propose_item_update fields plus an optional
    ``temp_id`` (defaults $retire1.., $update1..).
    Stock entries require shop_ref or shop_id and a non-empty lines or enchantment_lines
    list. Each line requires item_ref, item_id, base_item_ref or base_item_id; each
    enchantment line requires enchantment_ref or enchantment_id. Action must be 'add'.

    Raises ChangeInvalid with A20-compatible messages for any validation failure.
    """
    # Validate types at top level
    item_retires = flat.get("item_retires")
    item_updates = flat.get("item_updates")
    items = flat.get("items")
    shops = flat.get("shops")
    stock = flat.get("stock")
    action = flat.get("action")

    if item_retires is not None:
        if not isinstance(item_retires, list):
            raise ChangeInvalid("item_retires must be a list of child proposals.")
    if item_updates is not None:
        if not isinstance(item_updates, list):
            raise ChangeInvalid("item_updates must be a list of child proposals.")
    if items is not None:
        if not isinstance(items, list):
            raise ChangeInvalid("items must be a list of child proposals.")
    if shops is not None:
        if not isinstance(shops, list):
            raise ChangeInvalid("shops must be a list of child proposals.")
    if stock is not None:
        if not isinstance(stock, list):
            raise ChangeInvalid("stock must be a list of child proposals.")
    if action is not None:
        if not isinstance(action, dict):
            raise ChangeInvalid("action must be an object.")
    quest = flat.get("quest")
    if quest is not None:
        if not isinstance(quest, dict):
            raise ChangeInvalid("quest must be an object.")

    children = []
    # New tags (first: items and enchantments in the bundle may use them)
    new_tags = flat.get("new_tags")
    if new_tags is not None and not isinstance(new_tags, list):
        raise ChangeInvalid("new_tags must be a list of child proposals.")
    for idx, entry in enumerate(new_tags or []):
        where = f"new_tags[{idx}]"
        if not isinstance(entry, dict):
            raise ChangeInvalid(f"{where} must be an object.")
        payload = dict(entry)
        temp_id = payload.pop("temp_id", f"$tag{idx + 1}")
        _validate_temp_id(temp_id, where)
        children.append({"temp_id": temp_id, "kind": "tag_create", "payload": payload})
    # Character options (a starting entry names the new option)
    character_options = flat.get("character_options")
    if character_options is not None and not isinstance(character_options, list):
        raise ChangeInvalid("character_options must be a list of child proposals.")
    for idx, entry in enumerate(character_options or []):
        where = f"character_options[{idx}]"
        if not isinstance(entry, dict):
            raise ChangeInvalid(f"{where} must be an object.")
        payload = dict(entry)
        kind = payload.pop("kind", None)
        if not kind:
            raise ChangeInvalid(f"{where}: kind is required.")
        if kind not in OPTION_KINDS:
            raise ChangeInvalid(
                f"{where}: kind {kind!r} is not a character option kind. "
                f"Use {' or '.join(sorted(OPTION_KINDS))}."
            )
        temp_id = payload.pop("temp_id", f"$option{idx + 1}")
        _validate_temp_id(temp_id, where)
        children.append({"temp_id": temp_id, "kind": kind, "payload": payload})
    # Subclasses, feats, features and spells (a feature may name a class or subclass above it)
    children.extend(_flat_character_children(flat))
    # Item retires (first: they free item names for later children)
    ref_retires = []
    if item_retires:
        for idx, entry in enumerate(item_retires):
            where = f"item_retires[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            temp_id = payload.pop("temp_id", f"$retire{idx + 1}")
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id must match ^\\$[a-z][a-z0-9_]{{0,38}}$.")
            child = {"temp_id": temp_id, "kind": "item_retire", "payload": payload}
            replace_with = payload.get("replace_with")
            if isinstance(replace_with, dict) and set(replace_with) & _REPLACE_REF_KEYS:
                # A replacement made in this bundle must come first (refs point earlier).
                ref_retires.append(child)
            else:
                children.append(child)
    # Item updates (after retires, before new items)
    if item_updates:
        for idx, entry in enumerate(item_updates):
            where = f"item_updates[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            temp_id = payload.pop("temp_id", f"$update{idx + 1}")
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id must match ^\\$[a-z][a-z0-9_]{{0,38}}$.")
            children.append({"temp_id": temp_id, "kind": "item_update", "payload": payload})
    # Items
    if items:
        for idx, item in enumerate(items):
            where = f"items[{idx}]"
            if not isinstance(item, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(item)
            temp_id = payload.pop("temp_id", None)
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id is required (for example $rope).")
            children.append({"temp_id": temp_id, "kind": "item_create", "payload": payload})
    # Enchantments (after items: an enchanted item may use an item and an enchantment)
    children.extend(_flat_enchantment_children(flat))
    # Retires whose replace_with names a child made above
    children.extend(ref_retires)
    # Shops
    if shops:
        for idx, shop in enumerate(shops):
            where = f"shops[{idx}]"
            if not isinstance(shop, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(shop)
            temp_id = payload.pop("temp_id", None)
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id is required (for example $shop1).")
            children.append({"temp_id": temp_id, "kind": "shop_create", "payload": payload})
    # Stock
    if stock:
        for idx, stock_entry in enumerate(stock):
            where = f"stock[{idx}]"
            if not isinstance(stock_entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(stock_entry)
            temp_id = payload.pop("temp_id", f"$stock{idx + 1}")
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id must match ^\\$[a-z][a-z0-9_]{{0,38}}$.")
            # Validate stock entry structure
            if "shop_ref" not in payload and "shop_id" not in payload:
                raise ChangeInvalid(f"{where}: stock entry requires shop_ref or shop_id.")
            if "shop_ref" in payload and "shop_id" in payload:
                raise ChangeInvalid(f"{where}: both shop_ref and shop_id provided.")
            lines = payload.get("lines")
            ench_lines = payload.get("enchantment_lines")
            if lines is not None and not isinstance(lines, list):
                raise ChangeInvalid(f"{where}: lines must be a list.")
            if ench_lines is not None and not isinstance(ench_lines, list):
                raise ChangeInvalid(f"{where}: enchantment_lines must be a list.")
            if not lines and not ench_lines:
                raise ChangeInvalid(
                    f"{where}: stock entry requires a non-empty lines or enchantment_lines list."
                )
            for line_idx, line in enumerate(lines or []):
                if not isinstance(line, dict):
                    raise ChangeInvalid(f"{where}: lines[{line_idx}] must be an object.")
                if not any(key in line for key in _STOCK_LINE_KEYS):
                    raise ChangeInvalid(
                        f"{where}: lines[{line_idx}] requires item_ref, item_id, "
                        "base_item_ref or base_item_id."
                    )
                for pair in _ID_REF_PAIRS:
                    if pair[0] in line and pair[1] in line:
                        raise ChangeInvalid(
                            f"{where}: lines[{line_idx}]: both {pair[0]} and {pair[1]} provided."
                        )
                if "action" in line and line["action"] != "add":
                    raise ChangeInvalid(
                        f"{where}: lines[{line_idx}]: bundle stock lines can only add. "
                        f"Use propose_shop_stock to change or remove stock."
                    )
            for line_idx, line in enumerate(ench_lines or []):
                if not isinstance(line, dict):
                    raise ChangeInvalid(
                        f"{where}: enchantment_lines[{line_idx}] must be an object."
                    )
                if "enchantment_id" not in line and "enchantment_ref" not in line:
                    raise ChangeInvalid(
                        f"{where}: enchantment_lines[{line_idx}] requires "
                        "enchantment_ref or enchantment_id."
                    )
                if "enchantment_id" in line and "enchantment_ref" in line:
                    raise ChangeInvalid(
                        f"{where}: enchantment_lines[{line_idx}]: "
                        "both enchantment_id and enchantment_ref provided."
                    )
                if "action" in line and line["action"] != "add":
                    raise ChangeInvalid(
                        f"{where}: enchantment_lines[{line_idx}]: bundle stock lines can only add. "
                        f"Use propose_shop_stock to change or remove stock."
                    )
            children.append({"temp_id": temp_id, "kind": "shop_stock_update", "payload": payload})
    # Rotation (after stock, before action: order is items, shops, stock,
    # rotation, action, quest; the rotation waits for its shops).
    rotation = flat.get("rotation")
    if rotation is not None:
        if not isinstance(rotation, dict):
            raise ChangeInvalid("rotation must be an object.")
        payload = dict(rotation)
        temp_id = payload.pop("temp_id", "$rotation")
        if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
            raise ChangeInvalid("rotation: temp_id must match ^\\$[a-z][a-z0-9_]{0,38}$")
        children.append({"temp_id": temp_id, "kind": "rotation_create", "payload": payload})
    # Action
    if action is not None:
        payload = dict(action)
        temp_id = payload.pop("temp_id", "$action")
        if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
            raise ChangeInvalid("action: temp_id must match ^\\$[a-z][a-z0-9_]{0,38}$")
        children.append({"temp_id": temp_id, "kind": "downtime_action_create", "payload": payload})

    # Quest (appended last, after action, so its items always come earlier)
    quest = flat.get("quest")
    if quest is not None:
        if not isinstance(quest, dict):
            raise ChangeInvalid("quest must be an object.")
        payload = dict(quest)
        temp_id = payload.pop("temp_id", "$quest")
        if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
            raise ChangeInvalid("quest: temp_id must match ^\\$[a-z][a-z0-9_]{0,38}$")
        children.append({"temp_id": temp_id, "kind": "quest_create", "payload": payload})

    # Goals (after quest, so a planned reward may point at any earlier child)
    goals = flat.get("goals")
    if goals is not None:
        if not isinstance(goals, list):
            raise ChangeInvalid("goals must be a list of child proposals.")
        for idx, entry in enumerate(goals):
            where = f"goals[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            kind = payload.pop("kind", "goal_create")
            if kind not in GOAL_KINDS:
                raise ChangeInvalid(f"{where}: kind must be goal_create or goal_update.")
            temp_id = payload.pop("temp_id", f"$goal{idx + 1}")
            _validate_temp_id(temp_id, where)
            children.append({"temp_id": temp_id, "kind": kind, "payload": payload})

    # Starting equipment entries (added last, after quest, so they don't
    # interfere with item/shop dependencies and are checked for overlap together)
    starting_entries = flat.get("starting_entries")
    if starting_entries is not None:
        if not isinstance(starting_entries, list):
            raise ChangeInvalid("starting_entries must be a list of child proposals.")
        for idx, entry in enumerate(starting_entries):
            where = f"starting_entries[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            kind = payload.pop("kind", None)
            if not kind:
                raise ChangeInvalid(f"{where}: kind is required.")
            if not isinstance(kind, str) or kind not in STARTING_TABLES:
                raise ChangeInvalid(
                    f"{where}: kind {kind!r} is not a valid starting equipment kind."
                )
            temp_id = payload.pop("temp_id", f"$starting{idx + 1}")
            _validate_temp_id(temp_id, where)
            children.append({"temp_id": temp_id, "kind": kind, "payload": payload})

    return children


def _children_pending_clash(club, children, exclude_ids) -> dict[str, str]:
    """Run each child's ``pending_clash`` hook. Keys are ``{temp_id}.{field}``.

    A child that names a row of this bundle by ref (``class_ref``, ``source_ref``)
    is skipped: its scope is a row that does not exist yet.
    """
    errors = {}
    for child in children:
        payload = child.get("payload") or {}
        if "class_ref" in payload or "source_ref" in payload:
            continue
        hook = getattr(get_kind(child["kind"]), "pending_clash", None)
        if hook is None:
            continue
        for field, message in hook(club, payload, exclude_ids).items():
            errors[f"{child['temp_id']}.{field}"] = f"{child['temp_id']}: {message}"
    return errors


def pending_clash(club, cleaned, exclude_ids) -> dict[str, str]:
    """Clashes of the bundle's children with other pending proposals."""
    return _children_pending_clash(club, cleaned.get("children") or [], exclude_ids)


bundle = ChangeKind(
    key="bundle",
    label="Bundle",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
    pending_clash=pending_clash,
)

register(bundle)


# ---------------------------------------------------------------------------
# Service: propose a bundle (parent row + child rows in one transaction)


def bundle_admin_message(connection, children_raw) -> str | None:
    """Sentence for the first child that needs a club admin, else None."""
    from . import admin_only_message

    for child in children_raw if isinstance(children_raw, list) else []:
        if not isinstance(child, dict):
            continue
        try:
            kind = get_kind(child.get("kind"))
        except ChangeInvalid:
            continue
        message = admin_only_message(connection, kind)
        if message is not None:
            return f"{child.get('temp_id')}: {message}"
    return None


def propose_bundle(connection, children_raw, name="", note="", idempotency_key=""):
    """Propose a bundle: one parent row plus one child row per child.

    Returns ``(change, created)``. With an idempotency key that matches an
    existing row, returns that row with ``created: False``.

    Refuses an empty bundle (needs 1 or more children) and more than
    ``MAX_BUNDLE_CHILDREN`` children. Validation is the bundle kind's dry run,
    so every child kind rule applies unchanged.
    """
    if len(note or "") > 2000:
        raise ChangeInvalid("Note exceeds 2000 characters")
    idempotency_key = (idempotency_key or "").strip()
    if idempotency_key and len(idempotency_key) > 200:
        raise ChangeInvalid("idempotency_key must be at most 200 characters.")

    club = connection.club
    raw = {"name": name, "children": children_raw}

    admin_message = bundle_admin_message(connection, children_raw)
    if admin_message is not None:
        raise ChangeInvalid(admin_message)

    # Validate up front (dry run, rolled back) so the child rows can be created
    # from the cleaned result without re-reading the stored payload after propose.
    cleaned = validate(club, raw)

    with transaction.atomic():
        if find_by_idempotency_key(connection, idempotency_key) is None:
            require_agent_room(club, [child["kind"] for child in cleaned["children"]])
        try:
            check_pending_cap(connection, "bundle", "bundle")
        except PendingCapExceeded:
            raise
        change, created = changes_service.propose(
            connection, "bundle", raw, note=note, idempotency_key=idempotency_key
        )
        if not created:
            return change, False
        for child in cleaned["children"]:
            ProposedChange.objects.create(
                club=club,
                connection=connection,
                kind=child["kind"],
                payload=child["payload"],
                before=child.get("before", {}),
                parent=change,
                temp_id=child["temp_id"],
                status=ProposedChange.Status.PENDING,
            )
        write_audit(change, connection.user, TokenAuditLog.Action.PROPOSE)

    return change, True


# ---------------------------------------------------------------------------
# Service: update a pending bundle's children by temp id matching


class _BundleUpdateResult:
    """Result of updating a bundle's children."""

    def __init__(self, added, changed, dropped, changed_flag, admin_edit_children=None):
        self.added = sorted(added)
        self.changed_list = sorted(changed)
        self.dropped = sorted(dropped)
        self.changed = changed_flag  # bool: whether anything was written
        # admin_edit_children: dict of temp_id -> list of field names the admin edited
        self.admin_edit_children = admin_edit_children or {}


def _same_starting_payload(kind, raw, stored):
    """Compare a decided row with a public or cleaned resubmission."""
    raw = copy.deepcopy(raw)
    expected = dict(stored)
    template = raw.pop("template", None)
    if template is not None and (
        not isinstance(template, str)
        or (template.strip() and _norm_name(template) != _norm_name(stored["template_name"]))
    ):
        return False

    derived = {"template_id", "template_name", "active_template_id"}
    if kind in {"starting_class_entry_remove", "starting_background_entry_remove"}:
        derived.update({"class_name", "background", "min_level", "max_level"})
    if kind == "starting_class_entry" and raw.get("entry_id") is None:
        # An exact-band match may have resolved this ID at proposal time.
        raw["entry_id"] = stored.get("entry_id")
    if kind == "starting_level_grant" and "coin_bag_item_id" in stored:
        raw.setdefault("coin_bag_item_id", None)
    for field in derived - raw.keys():
        expected.pop(field, None)

    for field in ("class_name", "background", "template_name"):
        if isinstance(raw.get(field), str) and field in expected:
            raw[field] = _norm_name(raw[field])
            expected[field] = _norm_name(expected[field])
    if isinstance(raw.get("lines"), list):
        for line in raw["lines"]:
            if not isinstance(line, dict):
                return False
            group = line.get("choice_group")
            if group is None or isinstance(group, str):
                line.pop("choice_group", None)
                if group and group.strip():
                    line["choice_group"] = group.strip()
            option = line.get("choice_option")
            if option is None or isinstance(option, str):
                line.pop("choice_option", None)
                if option and option.strip():
                    line["choice_option"] = option.strip()
            coins = line.get("coins_cp")
            if coins is None or (coins == 0 and not isinstance(coins, bool)):
                line.pop("coins_cp", None)
            if line.get("item_id") is None and "item_ref" not in line:
                line.pop("item_id", None)
            if line.get("item_ref") is None:
                line.pop("item_ref", None)
    if "rarities" in raw:
        from .starting_magic_entitlement import validate_rarities

        try:
            raw["rarities"] = validate_rarities(raw["rarities"])
        except ChangeInvalid:
            return False
    # JSON comparison distinguishes booleans, numbers and strings.
    return json.dumps(raw, sort_keys=True) == json.dumps(expected, sort_keys=True)


def _option_raw(payload) -> dict:
    """An option payload with the name stripped, for comparing raw with stored."""
    payload = dict(payload or {})
    if isinstance(payload.get("name"), str):
        payload["name"] = payload["name"].strip()
    return payload


def update_bundle_children(connection, parent, raw, note):
    """Update a pending bundle's children by temp id matching.

    Children are matched by temp id: known ids update in place, new ids add
    a child, left-out pending children are dropped. Frozen (approved/rejected/
    reversed) children cannot be changed or dropped.

    The whole bundle is validated and normalized via ``bundle.validate`` once.
    The diff compares CLEANED payloads (raw vs stored cleaned), so an identical
    retry is a no-op. Stored payloads are the cleaned versions from validate.

    Returns a _BundleUpdateResult with added/changed_list/dropped (sorted temp
    id lists) and a changed flag. Raises PendingUpdateError on validation
    failure or refusal; nothing is written (caller is in transaction.atomic()).
    """
    from django.db import transaction

    from ..services.pending_update import PendingUpdateError, _set_aside_admin_edits

    club = connection.club

    # 1. Normalize raw input into children list (flat or native).
    children_raw = raw.get("children")
    if children_raw is None:
        children_raw = flat_to_children(raw)

    # 2. Basic structure validation (minimal shape checks before validate).
    if not isinstance(children_raw, list) or not children_raw:
        raise ChangeInvalid("A bundle needs 1 or more children.")
    admin_message = bundle_admin_message(connection, children_raw)
    if admin_message is not None:
        raise ChangeInvalid(admin_message)
    if len(children_raw) > MAX_BUNDLE_CHILDREN:
        raise ChangeInvalid(
            f"children exceeds the maximum of {MAX_BUNDLE_CHILDREN}.",
            errors={"children": f"exceeds the maximum of {MAX_BUNDLE_CHILDREN}."},
        )

    seen = set()
    for index, child in enumerate(children_raw):
        where = f"children[{index}]"
        if not isinstance(child, dict):
            raise ChangeInvalid(f"{where} must be an object.")
        temp_id = child.get("temp_id")
        kind_key = child.get("kind")
        payload = child.get("payload")
        _validate_temp_id(temp_id, where)
        if temp_id in seen:
            raise ChangeInvalid(
                f"{where}: duplicate temp id {temp_id}.",
                errors={where: f"duplicate temp id {temp_id}."},
            )
        seen.add(temp_id)
        if not isinstance(kind_key, str) or kind_key not in CHILD_KINDS:
            raise ChangeInvalid(
                f"{where}: kind {kind_key!r} is not allowed in a bundle. "
                f"Allowed: {', '.join(sorted(CHILD_KINDS))}.",
                errors={where: f"kind {kind_key!r} is not allowed in a bundle."},
            )
        if not isinstance(payload, dict):
            raise ChangeInvalid(
                f"{where}: payload must be an object.",
                errors={where: f"{where}: payload must be an object."},
            )

    # One quest rule.
    quest_count = sum(1 for c in children_raw if c.get("kind") == "quest_create")
    if quest_count > 1:
        raise ChangeInvalid("A bundle may hold at most one quest.")

    # One rotation rule.
    rotation_count = sum(1 for c in children_raw if c.get("kind") == "rotation_create")
    if rotation_count > 1:
        raise ChangeInvalid("A bundle may hold at most one rotation.")

    # 3. Check frozen children for DROPPED before validate (refs would fail).
    existing_children = {c.temp_id: c for c in parent.children.all()}
    frozen_temp_ids = {
        tid for tid, c in existing_children.items() if c.status != ProposedChange.Status.PENDING
    }

    # Build new_temp_ids from raw input (before validate).
    new_temp_ids = {c["temp_id"] for c in children_raw}

    # Refuse if any frozen child is dropped (not in new content).
    errors = {}
    for temp_id in sorted(frozen_temp_ids):
        child = existing_children[temp_id]
        if temp_id not in new_temp_ids:
            errors[temp_id] = f"{temp_id} is {child.status} and cannot be dropped."

    if errors:
        raise PendingUpdateError("Frozen child cannot be dropped.", errors=errors)

    # Reuse decided starting rows, even if approval deleted their targets.
    # Refuse changed values before validate replaces the submitted payload.
    applied = {}
    for data in children_raw:
        temp_id = data["temp_id"]
        if temp_id not in frozen_temp_ids:
            continue
        child = existing_children[temp_id]
        if data["kind"] != child.kind:
            errors[temp_id] = f"{temp_id} is {child.status} and its kind cannot change."
        elif child.kind in STARTING_TABLES:
            if not _same_starting_payload(child.kind, data["payload"], child.payload):
                errors[temp_id] = f"{temp_id} is {child.status} and cannot be changed."
            applied[temp_id] = {"payload": child.effective_payload, "before": child.before}
        elif child.status == ProposedChange.Status.APPROVED and child.kind in OPTION_KINDS:
            if _option_raw(data["payload"]) != _option_raw(child.payload):
                errors[temp_id] = f"{temp_id} is {child.status} and cannot be changed."
            applied[temp_id] = {
                "payload": child.payload,
                "before": child.before,
                "target_id": child.target_id,
            }
        elif child.status == ProposedChange.Status.APPROVED and child.kind in CHARACTER_KINDS:
            if _option_raw(data["payload"]) != _option_raw(child.payload):
                errors[temp_id] = f"{temp_id} is {child.status} and cannot be changed."
            applied[temp_id] = {
                "payload": child.payload,
                "before": child.before,
                "target_id": child.target_id,
            }
        elif child.status == ProposedChange.Status.APPROVED and child.kind in ITEM_CHANGE_KINDS:
            applied[temp_id] = {"payload": child.payload, "before": child.before}
    if errors:
        raise PendingUpdateError("Frozen child cannot be changed.", errors=errors)

    # Validate the whole bundle against the same rules as a new proposal.
    validation_raw = {"name": raw.get("name", ""), "children": children_raw}

    if frozen_temp_ids:
        with transaction.atomic():
            # Temporarily rename frozen children's targets to avoid name clash.
            # Item update/retire children are skipped: their targets already
            # hold the real (post-apply) names, which pending children must see.
            for temp_id in frozen_temp_ids:
                child = existing_children[temp_id]
                if (
                    child.kind in ITEM_CHANGE_KINDS
                    or child.kind in OPTION_KINDS
                    or child.kind in CHARACTER_KINDS
                    or child.kind in STARTING_TABLES
                ):
                    continue
                if child.target_id and child.target_content_type:
                    model_class = child.target_content_type.model_class()
                    if model_class and hasattr(model_class, "name"):
                        model_class.objects.filter(pk=child.target_id).update(
                            name=f"_temp_validate_{child.target_id}"
                        )
            try:
                cleaned = validate(club, validation_raw, applied=applied)
            except ChangeInvalid as exc:
                transaction.set_rollback(True)
                raise PendingUpdateError(str(exc), errors=getattr(exc, "errors", {})) from exc
            # Roll back the temp renames (savepoint rollback).
            transaction.set_rollback(True)
    else:
        try:
            cleaned = validate(club, validation_raw, applied=applied)
        except ChangeInvalid as exc:
            raise PendingUpdateError(str(exc), errors=getattr(exc, "errors", {})) from exc

    # 5. Diff by temp id: compare CLEANED new payloads with STORED CLEANED payloads.
    new_by_temp = {c["temp_id"]: c for c in cleaned["children"]}
    new_temp_ids = set(new_by_temp.keys())

    # Clash with other pending proposals, for the new and still-pending children.
    # The bundle's own children are excluded, so an unchanged resubmit passes.
    clashes = _children_pending_clash(
        club,
        [c for c in cleaned["children"] if c["temp_id"] not in frozen_temp_ids],
        {parent.pk},
    )
    if clashes:
        raise PendingUpdateError(next(iter(clashes.values())), errors=clashes)

    # Check frozen children constraints: kind change and payload change.
    frozen_temp_ids = {
        tid for tid, c in existing_children.items() if c.status != ProposedChange.Status.PENDING
    }
    errors = {}
    for temp_id in sorted(frozen_temp_ids):
        child = existing_children[temp_id]
        if temp_id not in new_temp_ids:
            # Already handled above, but keep for safety
            errors[temp_id] = f"{temp_id} is {child.status} and cannot be dropped."
        else:
            new_child = new_by_temp[temp_id]
            if new_child["kind"] != child.kind:
                errors[temp_id] = f"{temp_id} is {child.status} and its kind cannot change."
            # Payload comparison happens below using cleaned payloads.

    if errors:
        raise PendingUpdateError("Frozen child cannot be changed or dropped.", errors=errors)

    added = []
    changed = []
    dropped = []

    for temp_id, child in existing_children.items():
        if temp_id not in new_temp_ids:
            if child.status == ProposedChange.Status.PENDING:
                dropped.append(temp_id)
            # Frozen children not in new content already refused above.
        elif child.status == ProposedChange.Status.PENDING:
            new_child = new_by_temp[temp_id]
            if new_child["kind"] != child.kind:
                errors[temp_id] = f"Kind cannot change for {temp_id}."
            elif new_child["payload"] != child.payload:
                changed.append(temp_id)

    for temp_id in new_temp_ids:
        if temp_id not in existing_children:
            added.append(temp_id)

    if errors:
        raise PendingUpdateError("Validation failed.", errors=errors)

    added.sort()
    changed.sort()
    dropped.sort()

    # 5. No-op check: compare CLEANED name and note.
    # cleaned["name"] is the normalized name (defaults to "Bundle: <first>").
    cleaned_name = (cleaned.get("name") or "").strip()
    old_name = (parent.payload or {}).get("name", "").strip()
    new_note = note if note is not None else parent.note
    note_changed = new_note != parent.note

    # Check frozen children's cleaned payloads match stored cleaned payloads.
    # Must run before no-op check so a changed approved child is refused.
    # Item update/retire children skip their dry run in validate, so their
    # stored payload is compared with the agent's raw payload (both normalized).
    raw_by_temp = {c["temp_id"]: c.get("payload") or {} for c in children_raw}
    for child_data in cleaned["children"]:
        temp_id = child_data["temp_id"]
        if temp_id in frozen_temp_ids:
            stored_child = existing_children[temp_id]
            stored = stored_child.payload
            if stored_child.kind in ITEM_CHANGE_KINDS:
                changed_frozen = _normalize_item_raw(raw_by_temp.get(temp_id, {})) != (
                    _normalize_item_raw(stored or {})
                )
            elif stored_child.kind in STARTING_TABLES or (
                stored_child.kind in OPTION_KINDS | CHARACTER_KINDS
                and stored_child.status == ProposedChange.Status.APPROVED
            ):
                continue  # Already compared before validation.
            else:
                changed_frozen = child_data["payload"] != stored
            if changed_frozen:
                child_status = stored_child.status
                msg = f"{temp_id} is {child_status} and cannot be changed."
                raise PendingUpdateError(msg, errors={temp_id: msg})

    if not added and not changed and not dropped and cleaned_name == old_name and not note_changed:
        return _BundleUpdateResult([], [], [], False)

    # 7. Write changes using CLEANED payloads and `before` from validate.
    name_changed = cleaned_name != old_name
    anything_changed = bool(added or changed or dropped or name_changed or note_changed)

    if not anything_changed:
        return _BundleUpdateResult([], [], [], False)

    # Update parent: name from cleaned, note, revision, changed_at
    parent_payload = dict(parent.payload or {})
    parent_payload["name"] = cleaned["name"]
    parent.payload = parent_payload
    parent.revision = F("revision") + 1
    parent.changed_at = timezone.now()
    parent.note = new_note
    parent.save(update_fields=["payload", "note", "revision", "changed_at"])
    parent.refresh_from_db(fields=["revision"])

    admin_edit_children = {}

    # Update changed children in place with CLEANED payload and `before`
    for temp_id in changed:
        child = existing_children[temp_id]
        new_child = new_by_temp[temp_id]
        # Record admin edits before setting aside
        admin_was_set_aside = False
        if child.edited_payload is not None:
            admin_edit_children[temp_id] = sorted(
                k
                for k in set(child.edited_payload.keys()) | set(child.payload.keys())
                if child.edited_payload.get(k) != child.payload.get(k)
            )
            # Set aside admin edits using the real helper
            _set_aside_admin_edits(child, child.payload)
            admin_was_set_aside = True
        child.payload = new_child["payload"]
        child.before = new_child.get("before", {})
        child.revision = F("revision") + 1
        child.changed_at = timezone.now()
        update_fields = ["payload", "before", "revision", "changed_at"]
        if admin_was_set_aside:
            update_fields.extend(["replaced_edits", "edited_payload"])
        child.save(update_fields=update_fields)
        child.refresh_from_db(fields=["revision"])

    # Add new children with CLEANED payload and `before`
    for temp_id in added:
        child_data = new_by_temp[temp_id]
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind=child_data["kind"],
            payload=child_data["payload"],
            before=child_data.get("before", {}),
            parent=parent,
            temp_id=child_data["temp_id"],
            status=ProposedChange.Status.PENDING,
        )

    # Drop left-out pending children
    for temp_id in dropped:
        existing_children[temp_id].delete()

    # Set transient attributes on parent for the tool result.
    parent.added = added
    parent.changed_list = changed
    parent.dropped = dropped
    parent.admin_edits_replaced = bool(admin_edit_children)
    parent.admin_edited_fields = sorted(
        f for fields in admin_edit_children.values() for f in fields
    )

    return _BundleUpdateResult(added, changed, dropped, True, admin_edit_children)
