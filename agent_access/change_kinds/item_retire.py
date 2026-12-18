"""The item_retire change kind."""

from django.db import transaction

from accounts.plan_limits import can_add

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .item import (
    validate_name,
)

FIELD_LABELS = {
    "name": "Name",
    "retired": "Retired",
    "replace_with": "Replace with",
}

REPLACE_ITEM_KEYS = {"item_id"}
REPLACE_NAME_KEYS = {"name"}
REPLACE_GENERATED_KEYS = {"base_item_id", "enchantment_id", "choice"}
REPLACE_REF_KEYS = {"item_ref", "base_item_ref", "enchantment_ref"}


def _replace_fail(message: str):
    raise ChangeInvalid(message, errors={"replace_with": message})


def _whole_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _replacement_spec(club, rw):
    """Turn a ``replace_with`` object into ``(cleaned dict, ReplacementSpec)``."""
    from items.models import Enchantment, Item
    from items.replacement import ReplacementSpec

    if not isinstance(rw, dict):
        _replace_fail("replace_with must be an object.")
    refs = set(rw) & REPLACE_REF_KEYS
    if refs:
        _replace_fail(
            f"replace_with: {', '.join(sorted(refs))}: refs work only inside propose_bundle. "
            "Use item_id, or base_item_id and enchantment_id."
        )
    unknown = set(rw) - (REPLACE_NAME_KEYS | REPLACE_ITEM_KEYS | REPLACE_GENERATED_KEYS)
    if unknown:
        _replace_fail(f"Unknown fields in replace_with: {', '.join(sorted(unknown))}")
    forms = [
        bool(set(rw) & REPLACE_NAME_KEYS),
        bool(set(rw) & REPLACE_ITEM_KEYS),
        bool(set(rw) & {"base_item_id", "enchantment_id", "choice"}),
    ]
    if sum(forms) != 1:
        _replace_fail(
            "replace_with takes exactly one form: name, item_id, "
            "or base_item_id with enchantment_id (and choice)."
        )
    if forms[0]:
        name = validate_name(rw.get("name"))
        item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
        if item is None:
            _replace_fail(f"No active catalogue item with name {name!r} in this club.")
        return {"item_id": item.pk}, ReplacementSpec(item=item)
    if forms[1]:
        value = rw.get("item_id")
        if not _whole_number(value):
            _replace_fail("replace_with.item_id must be a whole number.")
        item = Item.objects.for_club(club).filter(pk=value).first()
        if item is None:
            _replace_fail(f"Item {value} not found in this club.")
        return {"item_id": item.pk}, ReplacementSpec(item=item)
    base_id, ench_id = rw.get("base_item_id"), rw.get("enchantment_id")
    if not _whole_number(base_id) or not _whole_number(ench_id):
        _replace_fail("replace_with needs base_item_id and enchantment_id as whole numbers.")
    base = Item.objects.for_club(club).filter(pk=base_id).first()
    if base is None:
        _replace_fail(f"Item {base_id} not found in this club.")
    enchantment = Enchantment.objects.for_club(club).filter(pk=ench_id).first()
    if enchantment is None:
        _replace_fail(f"Enchantment {ench_id} not found in this club.")
    choice = rw.get("choice") or ""
    if not isinstance(choice, str):
        _replace_fail("replace_with.choice must be a string.")
    choice = choice.strip()
    cleaned = {"base_item_id": base.pk, "enchantment_id": enchantment.pk}
    if choice:
        cleaned["choice"] = choice
    return cleaned, ReplacementSpec(base=base, enchantment=enchantment, choice=choice)


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name, plus replace_with if given.

    - Rejects unknown keys
    - Name required (200 max) and identifies the item (case-insensitive)
    - Sets retired=True
    """
    unknown = set(raw.keys()) - {"name", "replace_with"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))

    # Retire identifies active items only
    from items.models import Item

    item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
    if item is None:
        raise ChangeInvalid(
            f"No active catalogue item with name {name!r} in this club.",
            errors={"name": f"No active catalogue item with name {name!r} in this club."},
        )

    # Block retiring an item that gates an adventure choice.
    from items.services import _gate_choices

    if _gate_choices(item).exists():
        from items.services import _gate_refusal_message

        raise ChangeInvalid(_gate_refusal_message(item, "item"))

    cleaned = {"name": name}
    if raw.get("replace_with") is not None:
        from items.replacement import ReplacementError, check_replacement

        rw_cleaned, spec = _replacement_spec(club, raw["replace_with"])
        try:
            check_replacement(club, item, spec)
        except ReplacementError as exc:
            _replace_fail(str(exc))
        cleaned["replace_with"] = rw_cleaned
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot of the item's current retired status."""
    from items.models import Item

    item = Item.objects.for_club(club).filter(retired=False, name__iexact=cleaned["name"]).first()
    return {"retired": item.retired} if item else {}


def apply(change, actor):
    """Set the item's retired=True (never deletes it), store applied, return it.

    Refuses (ChangeInvalid) if the item's retired status no longer matches the
    snapshot taken at proposal time ("changed since proposal").
    """
    from items.models import Item

    payload = change.effective_payload or {}
    name = payload["name"]
    item = Item.objects.for_club(change.club).filter(retired=False, name__iexact=name).first()
    if item is None:
        raise ChangeInvalid(f"No active catalogue item with name {name!r} in this club.")

    # Stale check: current retired must match the snapshot taken at proposal.
    if item.retired != change.before.get("retired", False):
        raise ChangeInvalid(
            "This item changed since it was proposed. Open it again and re-propose.",
        )

    # Check again at the mutation: a gate may have been added after proposal.
    from items.services import _gate_choices, _gate_refusal_message

    if _gate_choices(item).exists():
        raise ChangeInvalid(_gate_refusal_message(item, "item"))

    rw = payload.get("replace_with")
    if rw:
        from items.replacement import ReplacementError, retire_with_replacement

        try:
            _cleaned, spec = _replacement_spec(change.club, rw)
            record = retire_with_replacement(change.club, item, spec, actor, via_agent=True)
        except ReplacementError as exc:
            raise ChangeInvalid(str(exc), errors={"replace_with": str(exc)}) from exc
        new = Item.objects.get(pk=record["replacement_id"])
        change.applied = {
            "retired": True,
            **record,
            "replacement_name": new.name,
        }
    else:
        item.retired = True
        item.save(update_fields=["retired"])
        change.applied = {"retired": True}
    change.target = item
    return item


def undo(change, actor) -> None:
    """Set retired=False unless an active item now holds the name."""
    from items.models import Item

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    # Use change.target to get the exact item that was retired
    if change.target is None:
        raise ChangeNotUndoable("The item no longer exists")
    item = change.target

    if not item.retired:
        raise ChangeNotUndoable("The item was edited after it was retired")

    # Check if another active item now has this name
    payload = change.effective_payload or {}
    name = payload["name"]
    clash = (
        Item.objects.for_club(change.club)
        .filter(retired=False, name__iexact=name)
        .exclude(pk=item.pk)
        .first()
    )
    if clash is not None:
        msg = (
            f"An active catalogue item with this name already exists "
            f"(item_id={clash.pk}). Cannot restore."
        )
        raise ChangeNotUndoable(msg)

    room = can_add(change.club, "items")
    if not room.ok:
        raise ChangeNotUndoable(room.message)

    applied = change.applied or {}
    new = None
    if applied.get("replacement_id") is not None:
        new = Item.objects.for_club(change.club).filter(pk=applied["replacement_id"]).first()

    if new is not None and change.parent_id:
        made_here = ProposedChange.objects.filter(
            parent_id=change.parent_id,
            kind__in=("item_create", "enchanted_item_create"),
            target_id=new.pk,
        ).exists()
        if made_here:
            raise ChangeNotUndoable(
                f'"{new.name}" was made in this bundle and now holds the swapped copies, '
                "so the bundle cannot be undone."
            )

    with transaction.atomic():
        item.retired = False
        item.save(update_fields=["retired"])
        if new is not None:
            from items.replacement import swap_back

            result = swap_back(change.club, item, new, applied, actor, via_agent=True)
            change.applied = {**applied, "undo_note": result["note"]}
            change.save(update_fields=["applied"])


def _replacement_row(change):
    """Name and price of the replacement for the diff, or None."""
    rw = (change.effective_payload or {}).get("replace_with")
    if not rw:
        return None
    from items.enchanting import generated_fields
    from items.models import Enchantment, Item
    from items.values import format_item_value

    club = change.club
    if rw.get("item_id") is not None:
        new = Item.objects.for_club(club).filter(pk=rw["item_id"]).first()
        if new is not None:
            return f"{new.name} ({format_item_value(new)})"
    base = Item.objects.for_club(club).filter(pk=rw.get("base_item_id")).first()
    ench = Enchantment.objects.for_club(club).filter(pk=rw.get("enchantment_id")).first()
    if base is not None and ench is not None:
        fields = generated_fields(base, ench, rw.get("choice") or "")
        return fields["name"]
    # Inside a bundle the replacement may be a ref that is not resolved yet.
    ref = next((rw[k] for k in sorted(REPLACE_REF_KEYS) if k in rw), None)
    return str(ref) if ref else "the replacement"


def diff(change) -> list[DiffRow]:
    """Return one DiffRow for retired: before = snapshot, after = True."""
    before = change.before or {}
    rows = []
    rows.append(
        DiffRow(
            label=FIELD_LABELS["retired"],
            before="Yes" if before.get("retired") else "No",
            after="Yes",
        )
    )
    replacement = _replacement_row(change)
    if replacement:
        rows.append(DiffRow(label=FIELD_LABELS["replace_with"], before="—", after=replacement))
    return rows


item_retire = ChangeKind(
    key="item_retire",
    label="Retire item",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(item_retire)
