"""Shared rules for ``Item.leaves_behind``.

An item can say what it leaves behind when it is consumed, for example a
potion that leaves an empty vial. The model, the forms, the admin and the
MCP proposals all call the validators here so the rules never drift.
"""

from django.core.exceptions import ValidationError

MAX_LEAVES_BEHIND_QTY = 99


def validate_leaves_behind_qty(qty):
    """Return ``qty`` as an int in 1..MAX_LEAVES_BEHIND_QTY.

    Raises ``ValidationError`` for anything else, booleans included.
    """
    if isinstance(qty, bool):
        raise ValidationError(
            f"Quantity left behind must be a whole number from 1 to {MAX_LEAVES_BEHIND_QTY}."
        )
    try:
        value = int(qty)
    except (TypeError, ValueError) as err:
        raise ValidationError(
            f"Quantity left behind must be a whole number from 1 to {MAX_LEAVES_BEHIND_QTY}."
        ) from err
    if not 1 <= value <= MAX_LEAVES_BEHIND_QTY:
        raise ValidationError(
            f"Quantity left behind must be from 1 to {MAX_LEAVES_BEHIND_QTY}."
        )
    return value


def validate_leaves_behind_target(item, target):
    """Validate that ``item`` may leave behind ``target`` (an Item or None).

    Refuses self-reference, a target from another club, a retired target
    (unless the link already exists unchanged) and any loop. Raises
    ``ValidationError`` on the first problem found.
    """
    if target is None:
        return
    if item.pk is not None and target.pk == item.pk:
        raise ValidationError("An item cannot leave behind itself.")
    if item.club_id is not None and target.club_id != item.club_id:
        raise ValidationError("Can only leave behind an item from the same club.")
    # Retired targets are refused unless the stored link already is this
    # target (unchanged). Compare against the DB value, not the in-memory one.
    stored_target_id = None
    if item.pk is not None:
        stored_target_id = (
            type(item).objects.filter(pk=item.pk).values_list("leaves_behind_id", flat=True).first()
        )
    if target.retired and stored_target_id != target.pk:
        raise ValidationError("Cannot leave behind a retired item.")
    # Loop check: walk the leaves-behind chain from the target. Reaching the
    # item itself means the links form a cycle, which is refused.
    if item.pk is not None:
        visited = set()
        current = target
        while current is not None and current.pk not in visited:
            if current.pk == item.pk:
                raise ValidationError("Leaves-behind links must not form a loop.")
            visited.add(current.pk)
            current = current.leaves_behind


def leftover_for(item):
    """Return the item ``item`` leaves behind when consumed, or None.

    A retired empty item leaves nothing behind.
    """
    target = item.leaves_behind
    if target is not None and not target.retired:
        return target
    return None
