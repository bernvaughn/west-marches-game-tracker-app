"""The bundle change kind: a parent proposal whose children are applied together.

A bundle is a parent ``ProposedChange`` with one child row per item/action.
Children link to each other by temp id (``$item1``). A ref is written
``item_ref: "$temp_id"`` in place of an ``item_id`` at these locations:

* ``item_create``: ``slots[*].options[*].item_ref``
* ``downtime_action_create``: ``entries[*].items[*].item_ref``

Children must be in dependency order: a ref must point to an earlier child,
so forward refs (and therefore cycles) are refused.

Validation is a dry run inside a rolled-back transaction: each child is
validated and applied to an unsaved probe row so later children see the real
rows the earlier children would create. Nothing survives validation. The
cleaned payload keeps ``item_ref`` at ref positions.
"""

import copy
import re

from django.db import transaction
from django.utils import timezone

from ..mcp.limits import MAX_BUNDLE_CHILDREN
from ..models import ProposedChange, TokenAuditLog
from ..services import changes as changes_service
from ..services.audit import write_audit
from ..services.pending import PendingCapExceeded, check_pending_cap
from . import get as get_kind
from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotApplicable, ChangeNotUndoable, DiffRow

TEMP_ID_RE = re.compile(r"^\$[a-z][a-z0-9_]{0,38}$")

# Child kinds allowed in a bundle (S4). S8 extends this table.
CHILD_KINDS = {"item_create", "downtime_action_create"}

# Ref locations: kind -> list of (container list key, list item key, ref key).
# The ref key holds "$temp_id" in place of an integer id.
REF_PATHS = {
    "item_create": [("slots", "options", "item_ref")],
    "downtime_action_create": [("entries", "items", "item_ref")],
}


def _validate_temp_id(temp_id, where):
    if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
        raise ChangeInvalid(
            f"{where}: temp_id is required and must match ^$[a-z][a-z0-9_]{{0,38}}$."
        )


def _walk_refs(payload, kind, fn):
    """Walk every ref location. ``fn(item_dict, ref_key, value)`` is called for
    each dict at the end of a ref path (slot option / reward item).

    Path shape: ``container_key`` (top-level list) -> ``list_key`` (list inside
    each group) -> ``ref_key`` (the key holding ``$temp_id`` on each item).
    """
    for container_key, list_key, ref_key in REF_PATHS.get(kind, ()):
        container = payload.get(container_key)
        if not isinstance(container, list):
            continue
        for group in container:
            if not isinstance(group, dict):
                continue
            items = group.get(list_key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    fn(item, ref_key, item.get(ref_key))


def _resolve_refs(payload, kind, temp_to_id, declared):
    """Replace ``item_ref: "$temp"`` with ``item_id: <real id>`` in place.

    ``temp_to_id`` maps temp ids to the real ids the dry run already created.
    ``declared`` is every temp id in the bundle. A ref to a temp id declared
    later in the bundle is a forward ref and is refused.
    """

    def fn(item, ref_key, value):
        if not (isinstance(value, str) and value.startswith("$")):
            return  # a real id, or no ref at this position
        temp_id = value
        if temp_id not in temp_to_id:
            if temp_id in declared:
                raise ChangeInvalid(
                    f"Forward ref: {temp_id} (a ref must point to an earlier child)."
                )
            raise ChangeInvalid(f"Unknown temp id: {temp_id}.")
        item["item_id"] = temp_to_id[temp_id]
        del item[ref_key]

    _walk_refs(payload, kind, fn)


def _restore_refs(payload, kind, id_to_temp):
    """Put ``item_ref`` back where the dry run created the id from a temp id.

    Dry-run ids are new primary keys, distinct from every pre-existing id, so
    only ids that came from a temp id are restored. Safe even if validation
    reorders lists, because matching is by id, not by position.
    """
    count = 0

    def fn(item, ref_key, value):
        nonlocal count
        item_id = item.get("item_id")
        if isinstance(item_id, int) and item_id in id_to_temp:
            item[ref_key] = id_to_temp[item_id]
            del item["item_id"]
            count += 1

    _walk_refs(payload, kind, fn)
    return count


def _collect_refs(payload, kind):
    """Return the temp ids referenced at ref locations, in document order."""
    refs = []

    def fn(item, ref_key, value):
        if isinstance(value, str) and value.startswith("$"):
            refs.append(value)

    _walk_refs(payload, kind, fn)
    return refs


def validate(club, raw: dict) -> dict:
    """Dry-run validate a bundle. Rolls back every write. Returns the cleaned
    bundle payload with ``item_ref`` restored at ref positions.

    Accepts either ``children`` (native bundle format) or ``items`` (the flat
    format used by the ``propose_bundle`` MCP tool). ``items`` entries are
    converted to ``children`` with ``kind: item_create``.
    """
    unknown = set(raw.keys()) - {"name", "children", "items", "action"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = (raw.get("name") or "").strip()
    children_raw = raw.get("children")

    # Convert flat ``items`` (and optional ``action``) to ``children`` format.
    if children_raw is None:
        children_raw = []
        items_raw = raw.get("items") or []
        if not isinstance(items_raw, list):
            raise ChangeInvalid("items must be a list of child proposals.")
        for index, item in enumerate(items_raw):
            where = f"items[{index}]"
            if not isinstance(item, dict):
                raise ChangeInvalid(f"{where} must be an object.")
            payload = dict(item)
            temp_id = payload.pop("temp_id", None)
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ChangeInvalid(f"{where}: temp_id is required (for example $rope).")
            children_raw.append({"temp_id": temp_id, "kind": "item_create", "payload": payload})
        action_raw = raw.get("action")
        if action_raw is not None:
            if not isinstance(action_raw, dict):
                raise ChangeInvalid("action must be an object.")
            payload = dict(action_raw)
            temp_id = payload.pop("temp_id", "$action")
            children_raw.append(
                {"temp_id": temp_id, "kind": "downtime_action_create", "payload": payload}
            )
    if not isinstance(children_raw, list):
        raise ChangeInvalid("children must be a list of child proposals.")
    if not children_raw:
        raise ChangeInvalid("A bundle needs 1 or more children.")
    if len(children_raw) > MAX_BUNDLE_CHILDREN:
        raise ChangeInvalid(f"children exceeds the maximum of {MAX_BUNDLE_CHILDREN}.")

    cleaned_children = []
    seen = set()
    for index, child in enumerate(children_raw):
        where = f"children[{index}]"
        if not isinstance(child, dict):
            raise ChangeInvalid(
                f"{where} must be an object.", errors={where: f"{where} must be an object."}
            )
        temp_id = child.get("temp_id")
        kind_key = child.get("kind")
        payload = child.get("payload")
        _validate_temp_id(temp_id, where)
        if temp_id in seen:
            raise ChangeInvalid(f"{where}: duplicate temp id {temp_id}.")
        seen.add(temp_id)
        if kind_key not in CHILD_KINDS:
            raise ChangeInvalid(
                f"{where}: kind {kind_key!r} is not allowed in a bundle. "
                f"Allowed: {', '.join(sorted(CHILD_KINDS))}."
            )
        if not isinstance(payload, dict):
            raise ChangeInvalid(
                f"{where}: payload must be an object.",
                errors={where: f"{where}: payload must be an object."},
            )
        cleaned_children.append({"temp_id": temp_id, "kind": kind_key, "payload": payload})

    declared = {child["temp_id"] for child in cleaned_children}
    # Dry run: validate and apply each child in order so later children see the
    # real rows the earlier children would create (name clashes, entry item
    # checks, container depth/cycles all reuse the child kinds' own code).
    with transaction.atomic():
        temp_to_id = {}  # temp id -> real id created in this dry run
        id_to_temp = {}  # real id -> temp id (for restoring refs)
        for child in cleaned_children:
            kind = get_kind(child["kind"])
            payload = copy.deepcopy(child["payload"])
            try:
                _resolve_refs(payload, child["kind"], temp_to_id, declared)
            except ChangeInvalid as exc:
                raise ChangeInvalid(f"{child['temp_id']}: {exc}", errors=exc.errors) from exc
            try:
                cleaned = kind.validate(club, payload)
            except ChangeInvalid as exc:
                raise ChangeInvalid(f"{child['temp_id']}: {exc}", errors=exc.errors) from exc
            probe = ProposedChange(club=club, kind=child["kind"], payload=cleaned, before={})
            try:
                kind.apply(probe, None)
            except ChangeInvalid as exc:
                raise ChangeInvalid(f"{child['temp_id']}: {exc}", errors=exc.errors) from exc
            temp_to_id[child["temp_id"]] = probe.target_id
            id_to_temp[probe.target_id] = child["temp_id"]
            child["cleaned"] = cleaned
            child["before"] = probe.before
        # Restore refs so the stored payload keeps temp ids.
        for child in cleaned_children:
            _restore_refs(child["cleaned"], child["kind"], id_to_temp)
        transaction.set_rollback(True)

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
    """Map temp id -> real target id for the parent's approved children."""
    return {
        child.temp_id: child.target_id
        for child in parent.children.filter(status=ProposedChange.Status.APPROVED)
    }


def _waiting_names(child, parent, approved_temp_ids):
    """Names of siblings this pending child waits for (not yet approved)."""
    names = []
    for temp_id in _collect_refs(child.payload or {}, child.kind):
        if temp_id in approved_temp_ids:
            continue
        sibling = parent.children.filter(temp_id=temp_id).first()
        if sibling is not None:
            names.append((sibling.payload or {}).get("name", temp_id))
        else:
            names.append(temp_id)
    return names


def apply_child(child, actor, ids):
    """Apply one pending child: resolve refs to real ids, run the child kind's
    apply on a probe row, copy applied/target back, and mark the child approved."""
    kind = get_kind(child.kind)
    payload = copy.deepcopy(child.payload or {})
    try:
        _resolve_refs(payload, child.kind, ids, set(ids))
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
    """Apply every child of the bundle in id order. Approved children contribute
    their target id; pending children are applied. Any error aborts the whole
    services.changes.approve transaction, so nothing remains."""
    children = change.children.select_for_update().order_by("id")
    ids = _temp_to_id_map(change)
    applied_children = {}
    for child in children:
        if child.status == ProposedChange.Status.APPROVED:
            applied_children[child.temp_id] = {"kind": child.kind, "id": child.target_id}
            continue
        apply_child(child, actor, ids)
        ids[child.temp_id] = child.target_id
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
        approved_temp_ids = {
            c.temp_id for c in parent.children.filter(status=ProposedChange.Status.APPROVED)
        }
        waiting = _waiting_names(child, parent, approved_temp_ids)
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
    """Undo every approved child in reverse id order, then reverse the bundle.
    A refusal changes nothing (the service transaction rolls back)."""
    children = list(change.children.select_for_update().order_by("id"))
    for child in reversed(children):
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
            name = (child.payload or {}).get("name", child.temp_id)
            rows.append(
                DiffRow(
                    label=child.temp_id,
                    before="—",
                    after=f"{kind_label}: {name} ({child.get_status_display()})",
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
            rows.append(
                DiffRow(
                    label=child.get("temp_id", "?"),
                    before="—",
                    after=f"{kind_label}: {name} (pending)",
                )
            )
    return rows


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
