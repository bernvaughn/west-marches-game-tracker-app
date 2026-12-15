"""The item_retire change kind."""

from accounts.plan_limits import can_add

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .item import (
    validate_name,
)

FIELD_LABELS = {
    "name": "Name",
    "retired": "Retired",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name only.

    - Rejects unknown keys
    - Name required (200 max) and identifies the item (case-insensitive)
    - Sets retired=True
    """
    unknown = set(raw.keys()) - {"name"}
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

    return {"name": name}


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

    item.retired = False
    item.save(update_fields=["retired"])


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
