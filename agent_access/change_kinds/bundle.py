"""The bundle change kind: a parent proposal whose children are applied together.

A bundle is a parent ``ProposedChange`` with one child row per item create,
item update, item retire, action, shop, stock or quest.
Children link to each other by temp id (``$item1``). A ref is written
``item_ref: "$temp_id"`` or ``shop_ref: "$temp_id"`` in place of an ``item_id``
or ``shop_id`` at these locations:

* ``item_create``: ``slots[*].options[*].item_ref``
* ``downtime_action_create``: ``entries[*].items[*].item_ref``
* ``shop_stock_update``: ``lines[*].item_ref`` and top-level ``shop_ref``
* ``quest_create``: ``requirements[*].item_ref`` and ``rewards[*].item_ref``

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
import re

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from ..mcp.limits import MAX_BUNDLE_CHILDREN
from ..models import ProposedChange, TokenAuditLog
from ..services import changes as changes_service
from ..services.audit import write_audit
from ..services.pending import PendingCapExceeded, check_pending_cap
from . import feature_off_message, kind_feature_off, register
from . import get as get_kind
from .base import ChangeInvalid, ChangeKind, ChangeNotApplicable, ChangeNotUndoable, DiffRow
from .shop_create import rotation_summary

TEMP_ID_RE = re.compile(r"^\$[a-z][a-z0-9_]{0,38}$")

# Child kinds allowed in a bundle (S4). S8 extends this table.
CHILD_KINDS = {
    "item_create",
    "item_update",
    "item_retire",
    "downtime_action_create",
    "shop_create",
    "shop_stock_update",
    "quest_create",
    "rotation_create",
    # Starting equipment kinds (A20, A31, A51)
    "starting_class_entry",
    "starting_class_entry_remove",
    "starting_background_entry",
    "starting_background_entry_remove",
    "starting_level_grant",
    "starting_level_remove",
    "starting_magic_entitlement",
    "starting_magic_remove",
}

# Kinds that act on an existing item by name. They are not ref targets.
ITEM_CHANGE_KINDS = {
    "item_update",
    "item_retire",
}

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
    "shop_stock_update": [
        ("lines", None, "item_ref", "item_id", "item"),
        (None, None, "shop_ref", "shop_id", "shop"),
    ],
    "quest_create": [
        ("requirements", None, "item_ref", "item_id", "item"),
        ("rewards", None, "item_ref", "item_id", "item"),
    ],
    "rotation_create": [
        ("shops", None, "shop_ref", "shop_id", "shop"),
    ],
    # Starting equipment kinds: they target existing templates by name/template_id,
    # not other bundle children, so no ref specs needed.
    "starting_class_entry": [],
    "starting_class_entry_remove": [],
    "starting_background_entry": [],
    "starting_background_entry_remove": [],
    "starting_level_grant": [],
    "starting_level_remove": [],
    "starting_magic_entitlement": [],
    "starting_magic_remove": [],
}


def _validate_temp_id(temp_id, where):
    if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
        raise ChangeInvalid(
            f"{where}: temp_id is required and must match ^$[a-z][a-z0-9_]{{0,38}}$."
        )


def _kind_label(kind):
    """Return a short label for a child kind, used in ref type-check messages."""
    if kind == "item_create":
        return "item"
    if kind == "shop_create":
        return "shop"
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


def _walk_refs(payload, kind, fn):
    """Walk every ref location.

    ``fn(item_dict, ref_key, value, target_key, target_family)`` is called for
    each dict at the end of a ref path (slot option / reward item / stock line).

    Path shape: ``container_key`` (top-level list) -> ``list_key`` (list inside
    each group, or None for top-level) -> ``ref_key`` (the key holding ``$temp_id``).
    """
    for container_key, list_key, ref_key, target_key, target_family in REF_SPECS.get(kind, ()):
        if container_key is None:
            # Top-level ref (e.g., shop_ref on shop_stock_update)
            if isinstance(payload, dict):
                fn(payload, ref_key, payload.get(ref_key), target_key, target_family)
            continue

        container = payload.get(container_key)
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


def _resolve_refs(payload, kind, temp_to_id, declared, temp_id_to_kind):
    """Replace ``item_ref: "$temp"`` / ``shop_ref: "$temp"`` with real ids in place.

    ``temp_to_id`` maps (family, temp_id) to the real ids the dry run already created.
    ``declared`` is every temp id in the bundle. A ref to a temp id declared
    later in the bundle is a forward ref and is refused.
    ``temp_id_to_kind`` maps temp_id to child kind for type checking refs.
    """

    def fn(item, ref_key, value, target_key, target_family):
        if not (isinstance(value, str) and value.startswith("$")):
            return  # a real id, or no ref at this position
        temp_id = value
        key = (target_family, temp_id)
        # Type check: item_ref must point to item_create, shop_ref to shop_create.
        expected_kind = "item_create" if target_family == "item" else "shop_create"
        actual_kind = temp_id_to_kind.get(temp_id)
        if actual_kind and actual_kind != expected_kind:
            kind_label = "item" if target_family == "item" else "shop"
            actual_label = _kind_label(actual_kind)
            raise ChangeInvalid(f"{temp_id} is a {actual_label}, not a {kind_label}.")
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


def waiting_names(child, parent, approved_temp_ids):
    """Names of siblings this pending child waits for (not yet approved).

    Ref dependencies name the sibling's payload name. Name dependencies
    (item_update/item_retire children) name the sibling with its kind label and
    temp id, for example ``"Retire item: Rope ($retire_rope)"``.
    """
    names = []
    for temp_id, _family in _collect_refs(child.payload or {}, child.kind):
        if temp_id in approved_temp_ids:
            continue
        sibling = parent.children.filter(temp_id=temp_id).first()
        if sibling is not None:
            names.append((sibling.payload or {}).get("name", temp_id))
        else:
            names.append(temp_id)
    siblings = [
        {"temp_id": c.temp_id, "kind": c.kind, "payload": c.payload or {}}
        for c in parent.children.all()
    ]
    for temp_id in sorted(_name_predecessors(siblings).get(child.temp_id, set())):
        if temp_id in approved_temp_ids:
            continue
        sibling = parent.children.filter(temp_id=temp_id).first()
        if sibling is None:
            names.append(temp_id)
            continue
        try:
            label = get_kind(sibling.kind).label
        except ChangeInvalid:
            label = sibling.kind
        payload_name = (sibling.payload or {}).get("name", temp_id)
        names.append(f"{label}: {payload_name} ({temp_id})")
    return names


def validate(club, raw: dict, applied: dict | None = None) -> dict:
    """Dry-run validate a bundle. Rolls back every write. Returns the cleaned
    bundle payload with ``item_ref`` / ``shop_ref`` restored at ref positions.

    Accepts either ``children`` (native bundle format) or ``items``/
    ``item_updates``/``item_retires``/``shops``/``stock``/``action``/``quest``
    (the flat format used by the ``propose_bundle`` MCP tool and ``validate("bundle", ...)``).
    Flat entries are converted to ``children`` with appropriate kinds.

    ``applied`` maps temp id -> ``{"payload": ..., "before": ...}`` for
    children already approved in the real database (item_update/item_retire
    children). Their dry run is skipped and the stored payload/before is
    reused, because the item is already changed.
    """
    unknown = set(raw.keys()) - {
        "name",
        "children",
        "item_retires",
        "item_updates",
        "items",
        "shops",
        "stock",
        "rotation",
        "action",
        "quest",
        "starting_entries",
    }
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = (raw.get("name") or "").strip()
    children_raw = raw.get("children")

    # Convert flat ``item_retires``/``item_updates``/``items``/``shops``/
    # ``stock``/``rotation``/``action``/``quest``/``starting_entries`` to
    # ``children`` format.
    # Order: item_retires, item_updates, items, shops, stock, rotation,
    # action, quest, starting_entries.
    # starting_entries are processed last so they are checked for overlap together.
    if children_raw is None:
        flat = {}
        for key in (
            "item_retires",
            "item_updates",
            "items",
            "shops",
            "stock",
            "rotation",
            "action",
            "quest",
            "starting_entries",
        ):
            if key in raw:
                flat[key] = raw[key]
        children_raw = flat_to_children(flat)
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
        if kind_key not in CHILD_KINDS:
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

    # Approved item children (from update_bundle_children): reuse their stored
    # payload and skip their dry run; the item is already changed in the DB.
    applied = applied or {}
    for child in cleaned_children:
        stored = applied.get(child["temp_id"])
        if stored is not None and child["kind"] in ITEM_CHANGE_KINDS:
            child["payload"] = copy.deepcopy(stored["payload"])

    # One-target-per-name rule: a name may be targeted by only one update/retire.
    errors.update(_duplicate_target_name_errors(cleaned_children))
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
            lines = payload.get("lines") or []
            for line_idx, line in enumerate(lines):
                if not isinstance(line, dict):
                    continue
                # Check for both item_id and item_ref
                if "item_id" in line and "item_ref" in line:
                    errors[f"{temp_id}.lines[{line_idx}]"] = (
                        f"{temp_id}: lines[{line_idx}]: both item_id and item_ref provided."
                    )
                # Check for change/remove actions (bundle stock lines can only add)
                action = line.get("action")
                if action in ("change", "remove"):
                    errors[f"{temp_id}.lines[{line_idx}]"] = (
                        f"{temp_id}: lines[{line_idx}]: "
                        "Bundle stock lines can only add. Use propose_shop_stock to "
                        "change or remove stock."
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

    # Overlap rule: two starting children in one bundle must not overlap on
    # (template_id, table, class or background name, level range).
    # We check this by comparing the cleaned payloads of all starting children.
    starting_kinds = (
        "starting_class_entry",
        "starting_class_entry_remove",
        "starting_background_entry",
        "starting_background_entry_remove",
        "starting_level_grant",
        "starting_magic_entitlement",
        "starting_level_remove",
        "starting_magic_remove",
    )
    starting_children = [c for c in cleaned_children if c["kind"] in starting_kinds]
    # Sort by temp_id to ensure consistent pair checking
    starting_children = sorted(starting_children, key=lambda c: c["temp_id"])
    for i, child_i in enumerate(starting_children):
        payload_i = child_i["payload"]
        template_i = payload_i.get("template") or payload_i.get("name", "")
        # For class/background entries: template/name and class/background name
        # For level/entitlement entries: level range (min_level/max_level)
        for j, child_j in enumerate(starting_children):
            if i >= j:
                continue  # Avoid duplicate checks
            payload_j = child_j["payload"]
            template_j = payload_j.get("template") or payload_j.get("name", "")
            # Check for overlap: same template/name and same
            # table/class/background name or level range
            if template_i == template_j:
                kind_i = child_i["kind"]
                if kind_i in ("starting_class_entry", "starting_class_entry_remove"):
                    # Class entries: check if they have the same class_name
                    name_i = payload_i.get("class_name")
                    name_j = payload_j.get("class_name")
                    if name_i and name_j and name_i == name_j:
                        errors[child_i["temp_id"]] = (
                            f"{child_i['temp_id']}: starting children {child_i['temp_id']} and "
                            f"{child_j['temp_id']} overlap on class {name_i}"
                        )
                elif kind_i in ("starting_background_entry", "starting_background_entry_remove"):
                    # Background entries: check if they have the same background
                    name_i = payload_i.get("background")
                    name_j = payload_j.get("background")
                    if name_i and name_j and name_i == name_j:
                        errors[child_i["temp_id"]] = (
                            f"{child_i['temp_id']}: starting children {child_i['temp_id']} and "
                            f"{child_j['temp_id']} overlap on background {name_i}"
                        )
                elif kind_i in (
                    "starting_level_grant",
                    "starting_level_remove",
                    "starting_magic_entitlement",
                    "starting_magic_remove",
                ):
                    # Level/entitlement entries: check if they have the same level range
                    min_level_i = payload_i.get("min_level")
                    max_level_i = payload_i.get("max_level")
                    min_level_j = payload_j.get("min_level")
                    max_level_j = payload_j.get("max_level")
                    if min_level_i == min_level_j and max_level_i == max_level_j:
                        errors[child_i["temp_id"]] = (
                            f"{child_i['temp_id']}: starting children {child_i['temp_id']} and "
                            f"{child_j['temp_id']} overlap on level range "
                            f"{min_level_i}-{max_level_i}"
                        )

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    declared = {child["temp_id"] for child in cleaned_children}
    # Map temp_id -> kind for type checking refs.
    temp_id_to_kind = {child["temp_id"]: child["kind"] for child in cleaned_children}

    # Dry run: validate and apply each child in order so later children see the
    # real rows the earlier children would create. Every problem is collected
    # instead of stopping at the first; a child that references a failed child
    # is skipped silently because the root cause is already listed.
    with transaction.atomic():
        temp_to_id = {}  # (family, temp_id) -> real id created in this dry run
        id_to_temp = {}  # (family, real_id) -> temp_id (for restoring refs)
        for child in cleaned_children:
            temp_id = child["temp_id"]
            stored = applied.get(temp_id)
            if stored is not None and child["kind"] in ITEM_CHANGE_KINDS:
                # Already applied for real: reuse the stored payload and before.
                child["cleaned"] = copy.deepcopy(stored["payload"])
                child["before"] = stored.get("before", {})
                continue
            kind = get_kind(child["kind"])
            payload = copy.deepcopy(child["payload"])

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
                _resolve_refs(payload, child["kind"], temp_to_id, declared, temp_id_to_kind)
            except ChangeInvalid as exc:
                _record_child_error(errors, failed, temp_id, exc)
                continue
            try:
                cleaned = kind.validate(club, payload)
            except ChangeInvalid as exc:
                _record_child_error(errors, failed, temp_id, exc)
                continue
            probe = ProposedChange(club=club, kind=child["kind"], payload=cleaned, before={})
            if child["kind"] in ITEM_CHANGE_KINDS:
                # A real before snapshot: item_update/item_retire apply reads it
                # for the item_id lookup and the stale check. Taken mid-sequence,
                # so it matches the state at real apply time (same order).
                probe.before = kind.snapshot(club, cleaned)
            try:
                target = kind.apply(probe, None)
            except ChangeInvalid as exc:
                _record_child_error(errors, failed, temp_id, exc)
                continue
            # Register ref targets: only item_create and shop_create children
            # provide ref targets for other children to use.
            if child["kind"] in ("item_create", "shop_create"):
                family = "item" if child["kind"] == "item_create" else "shop"
                probe.target_id = target.pk
                temp_to_id[(family, child["temp_id"])] = probe.target_id
                id_to_temp[(family, probe.target_id)] = child["temp_id"]
            child["cleaned"] = cleaned
            child["before"] = probe.before
        # Restore refs so the stored payload keeps temp ids.
        for child in cleaned_children:
            if "cleaned" in child:
                _restore_refs(child["cleaned"], child["kind"], id_to_temp)
        transaction.set_rollback(True)

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    first_name = (cleaned_children[0]["cleaned"] or {}).get("name") or "unnamed"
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
        if child.kind == "item_create":
            result[("item", child.temp_id)] = child.target_id
        elif child.kind == "shop_create":
            result[("shop", child.temp_id)] = child.target_id
    return result


def ordered_children(parent):
    """Return parent's children in dependency order.

    Stable sort: refs and name dependencies (item_update/item_retire) pull the
    children they depend on earlier. Ties keep id order. For a bundle never
    updated, this equals id order.

    Starting equipment children are added last since they don't have refs to
    other bundle children and should be processed after all other children.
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

    # Starting equipment children: they don't have refs to other children,
    # so add artificial edges from all non-starting children to them
    # to ensure they are ordered last.
    starting_kinds = {
        "starting_class_entry",
        "starting_class_entry_remove",
        "starting_background_entry",
        "starting_background_entry_remove",
        "starting_level_grant",
        "starting_level_remove",
        "starting_magic_entitlement",
        "starting_magic_remove",
    }
    non_starting = [c for c in children if c.kind not in starting_kinds]
    starting = [c for c in children if c.kind in starting_kinds]
    for s_child in starting:
        for ns_child in non_starting:
            refs_of[s_child.temp_id].add(ns_child.temp_id)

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
    target = kind.apply(probe, actor)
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

    ids = _temp_to_id_map(change)
    applied_children = {}
    for child in ordered_locked:
        if child.status == ProposedChange.Status.APPROVED:
            applied_children[child.temp_id] = {"kind": child.kind, "id": child.target_id}
            if child.kind == "item_create":
                ids[("item", child.temp_id)] = child.target_id
            elif child.kind == "shop_create":
                ids[("shop", child.temp_id)] = child.target_id
            continue
        apply_child(child, actor, ids)
        if child.kind == "item_create":
            ids[("item", child.temp_id)] = child.target_id
        elif child.kind == "shop_create":
            ids[("shop", child.temp_id)] = child.target_id
        applied_children[child.temp_id] = {"kind": child.kind, "id": child.target_id}
    change.applied = {"children": applied_children}
    change.target = None
    return None


def approve_child(child, actor):
    """Approve one child of a bundle (used by the bundle page). Refuses if the
    parent or child is not pending, or if the child waits on unapproved
    siblings. When no child stays pending, marks the parent approved."""
    with transaction.atomic():
        parent = ProposedChange.objects.select_for_update().get(pk=child.parent_id)
        child = ProposedChange.objects.select_for_update().get(pk=child.pk)
        if parent.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(f"The bundle is already {parent.status}.")
        if child.status != ProposedChange.Status.PENDING:
            raise ChangeNotApplicable(
                f"Only pending children can be approved (current: {child.status})."
            )
        # Feature off: the child waits; it is not approved.
        child_off = kind_feature_off(child)
        if child_off is not None:
            raise ChangeNotApplicable(child_off)
        approved_temp_ids = {
            c.temp_id for c in parent.children.filter(status=ProposedChange.Status.APPROVED)
        }
        waiting = waiting_names(child, parent, approved_temp_ids)
        if waiting:
            raise ChangeNotApplicable("Waiting for: " + ", ".join(waiting))
        ids = _temp_to_id_map(parent)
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
            name = (child.payload or {}).get("name", child.temp_id)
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

            shop = Shop.objects.filter(pk=shop_id).first()
            if shop:
                return f"Stock for {shop.name}"
            return f"Stock for shop {shop_id}"
        return f"Stock for {child.temp_id}"
    if child.kind == "quest_create":
        return payload.get("name", child.temp_id)
    # Starting equipment children
    if child.kind in (
        "starting_class_entry",
        "starting_class_entry_remove",
    ):
        template = payload.get("template", "")
        name = payload.get("class_name", "")
        action = "add" if "_remove" not in child.kind else "remove"
        if template:
            return f"Starting {action} {template} -> {name}"
        return f"Starting {action} {name}"
    if child.kind in (
        "starting_background_entry",
        "starting_background_entry_remove",
    ):
        template = payload.get("template", "")
        name = payload.get("background", "")
        action = "add" if "_remove" not in child.kind else "remove"
        if template:
            return f"Starting {action} {template} -> {name}"
        return f"Starting {action} {name}"
    if child.kind in (
        "starting_level_grant",
        "starting_level_remove",
        "starting_magic_entitlement",
        "starting_magic_remove",
    ):
        template = payload.get("template", "")
        min_level = payload.get("min_level")
        max_level = payload.get("max_level")
        action = "grant" if "_grant" in child.kind or "_entitlement" in child.kind else "remove"
        if template:
            return f"Starting {action} {template} levels {min_level}-{max_level}"
        return f"Starting {action} levels {min_level}-{max_level}"
    return payload.get("name", child.temp_id)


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
            name = (child.get("payload") or {}).get("name", child.get("temp_id", "?"))
            if child.get("kind") == "item_update" and (child.get("payload") or {}).get("new_name"):
                name = f"{name} -> {child['payload']['new_name']}"
            if child.get("kind") == "shop_stock_update":
                payload = child.get("payload") or {}
                shop_ref = payload.get("shop_ref")
                shop_id = payload.get("shop_id")
                if shop_ref:
                    name = f"Stock for {shop_ref}"
                elif shop_id:
                    name = f"Stock for shop {shop_id}"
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


def flat_to_children(flat: dict) -> list[dict]:
    """Convert and validate flat bundle format to children list.

    Accepts a dict with optional keys: item_retires, item_updates, items,
    shops, stock, action, quest.
    Order: item_retires, item_updates, items, shops, stock, rotation, action,
    quest. This order ensures refs resolve and names free up: a retire or
    rename listed earlier frees its old name for a later update or new item;
    items can be referenced by stock, shops can be referenced by stock,
    action can reference items, quest can reference items.

    Each item/shop/stock/action/quest dict must have a ``temp_id`` field (required for
    items and shops; optional for stock, action and quest with defaults
    $stock1.., $action, $quest). Each item_retires/item_updates entry takes the
    propose_item_retire / propose_item_update fields plus an optional
    ``temp_id`` (defaults $retire1.., $update1..).
    Stock entries require shop_ref or shop_id and a non-empty lines list.
    Each line requires item_ref or item_id and action must be 'add'.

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
    # Item retires (first: they free item names for later children)
    if item_retires:
        for idx, entry in enumerate(item_retires):
            where = f"item_retires[{idx}]"
            if not isinstance(entry, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(entry)
            temp_id = payload.pop("temp_id", f"$retire{idx + 1}")
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id must match ^\\$[a-z][a-z0-9_]{{0,38}}$.")
            children.append({"temp_id": temp_id, "kind": "item_retire", "payload": payload})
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
            if not isinstance(lines, list) or not lines:
                raise ChangeInvalid(f"{where}: stock entry requires a non-empty lines list.")
            for line_idx, line in enumerate(lines):
                if not isinstance(line, dict):
                    raise ChangeInvalid(f"{where}: lines[{line_idx}] must be an object.")
                if "item_ref" not in line and "item_id" not in line:
                    raise ChangeInvalid(f"{where}: lines[{line_idx}] requires item_ref or item_id.")
                if "item_ref" in line and "item_id" in line:
                    raise ChangeInvalid(
                        f"{where}: lines[{line_idx}]: both item_id and item_ref provided."
                    )
                if "action" in line and line["action"] != "add":
                    raise ChangeInvalid(
                        f"{where}: lines[{line_idx}]: bundle stock lines can only add. "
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
            if kind not in (
                "starting_class_entry",
                "starting_class_entry_remove",
                "starting_background_entry",
                "starting_background_entry_remove",
                "starting_level_grant",
                "starting_level_remove",
                "starting_magic_entitlement",
                "starting_magic_remove",
            ):
                raise ChangeInvalid(
                    f"{where}: kind {kind!r} is not a valid starting equipment kind."
                )
            temp_id = payload.pop("temp_id", f"$starting{idx + 1}")
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id must match ^\\$[a-z][a-z0-9_]{{0,38}}$.")
            children.append({"temp_id": temp_id, "kind": kind, "payload": payload})

    return children


bundle = ChangeKind(
    key="bundle",
    label="Bundle",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(bundle)


# ---------------------------------------------------------------------------
# Service: propose a bundle (parent row + child rows in one transaction)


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

    # Validate up front (dry run, rolled back) so the child rows can be created
    # from the cleaned result without re-reading the stored payload after propose.
    cleaned = validate(club, raw)

    with transaction.atomic():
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
        flat = {}
        for key in (
            "item_retires",
            "item_updates",
            "items",
            "shops",
            "stock",
            "rotation",
            "action",
            "quest",
            "starting_entries",
        ):
            if key in raw:
                flat[key] = raw[key]
        children_raw = flat_to_children(flat)

    # 2. Basic structure validation (minimal shape checks before validate).
    if not isinstance(children_raw, list) or not children_raw:
        raise ChangeInvalid("A bundle needs 1 or more children.")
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
        if kind_key not in CHILD_KINDS:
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

    # 4. Validate and normalize the WHOLE bundle via bundle.validate.
    # This returns cleaned children with full defaults and restored refs.
    # For frozen children, temporarily rename their targets to avoid name clash.
    # The shop-dates vs rotation clash rule runs inside validate, so updates
    # are checked by the same rule as new bundles.
    # Approved item_update/item_retire children are already applied, so their
    # dry run is skipped: validate reuses their stored payload and before.
    applied = {
        temp_id: {"payload": child.payload, "before": child.before}
        for temp_id, child in existing_children.items()
        if child.status == ProposedChange.Status.APPROVED and child.kind in ITEM_CHANGE_KINDS
    }
    validation_children = []
    for child_data in children_raw:
        validation_children.append(
            {
                "temp_id": child_data["temp_id"],
                "kind": child_data["kind"],
                "payload": child_data["payload"],
            }
        )
    validation_raw = {"name": raw.get("name", ""), "children": validation_children}

    if frozen_temp_ids:
        with transaction.atomic():
            # Temporarily rename frozen children's targets to avoid name clash.
            # Item update/retire children are skipped: their targets already
            # hold the real (post-apply) names, which pending children must see.
            for temp_id in frozen_temp_ids:
                child = existing_children[temp_id]
                if child.kind in ITEM_CHANGE_KINDS:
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
