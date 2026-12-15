"""The enchantment_create change kind (A54)."""

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from items.models import Enchantment

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .enchantment import (
    ENCHANTMENT_FIELDS,
    TAG_FIELDS,
    comparable_state,
    convert_legacy_enchantment_traits,
    enchantment_diff_rows,
    enchantment_state,
    name_pattern_taken,
    tags_for_names,
    validate_enchantment_fields,
)

KIND_KEY = "enchantment_create"
LABEL = "New enchantment"


def validate(club, raw: dict) -> dict:
    """Validate raw input and return the cleaned dict of every enchantment field.

    Refuses unknown keys, bad field values, unknown or retired tags, and a name
    pattern that clashes (case-insensitive) with another enchantment in the club.
    """
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    raw = convert_legacy_enchantment_traits(club, raw)
    unknown = set(raw) - set(ENCHANTMENT_FIELDS)
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")
    cleaned = validate_enchantment_fields(club, raw)
    if name_pattern_taken(club, cleaned["name_pattern"]):
        msg = "An enchantment with this name pattern already exists."
        raise ChangeInvalid(msg, errors={"name_pattern": msg})
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """A new enchantment has no before state."""
    return {}


def apply(change, actor):
    """Re-validate, create the Enchantment and set its five tag lists."""
    cleaned = validate(change.club, change.effective_payload or {})
    scalars = {k: v for k, v in cleaned.items() if k not in TAG_FIELDS}
    try:
        with transaction.atomic():
            enchantment = Enchantment.objects.create(club=change.club, **scalars)
    except IntegrityError as exc:
        msg = "An enchantment with this name pattern already exists."
        raise ChangeInvalid(msg, errors={"name_pattern": msg}) from exc
    for field in TAG_FIELDS:
        getattr(enchantment, field).set(tags_for_names(change.club, cleaned[field]))
    change.applied = {"enchantment_id": enchantment.pk, "state": enchantment_state(enchantment)}
    change.target = enchantment
    return enchantment


def undo(change, actor) -> None:
    """Delete the enchantment if it is unchanged and nothing uses it."""
    from agent_access.models import ProposedChange, ProposedLine

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    enchantment = (
        Enchantment.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=change.target_id)
        .first()
    )
    if enchantment is None:
        raise ChangeNotUndoable("The enchantment no longer exists")
    if enchantment_state(enchantment) != comparable_state((change.applied or {}).get("state")):
        raise ChangeNotUndoable("The enchantment was changed after it was approved")
    count = enchantment.generated_items.count()
    if count:
        raise ChangeNotUndoable(f"The enchantment is used by {count} generated item(s)")
    count = enchantment.shop_lines.count()
    if count:
        raise ChangeNotUndoable(f"The enchantment is offered by {count} shop line(s)")
    if ProposedLine.objects.filter(enchantment=enchantment).exists():
        raise ChangeNotUndoable("The enchantment is used by an award line")
    try:
        enchantment.delete()
    except ProtectedError as exc:
        raise ChangeNotUndoable("The enchantment is still in use") from exc


def diff(change) -> list[DiffRow]:
    payload = convert_legacy_enchantment_traits(change.club, change.effective_payload or {})
    return enchantment_diff_rows(None, payload)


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
