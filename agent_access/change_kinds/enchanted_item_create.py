"""The enchanted_item_create change kind (A55).

Makes the generated item for one base item plus one enchantment plus a choice,
through ``items.enchanting.get_or_create_generated_item``, the service the site
uses. If the item already exists, approval reuses it and undo leaves it alone.
"""

from items.enchanting import (
    ChoiceRequired,
    InvalidChoice,
    NameClash,
    NotEligible,
    Retired,
    eligible_for,
    generated_fields,
    generated_name,
    get_or_create_generated_item,
)
from ledger.coins import format_coins

from ..mcp.limits import MAX_NAME
from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .enchantment import enchanting_error_to_invalid
from .item import item_fields, with_armor_defaults

KIND_KEY = "enchanted_item_create"
LABEL = "New enchanted item"

ALLOWED_KEYS = {"base_item_id", "enchantment_id", "choice"}
REF_KEYS = {"base_item_ref", "enchantment_ref"}


def _fail(field: str, message: str):
    raise ChangeInvalid(message, errors={field: message})


def _find(model, club, raw: dict, field: str, label: str):
    value = raw.get(field)
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(field, f"{field} is required and must be a whole number.")
    row = model.objects.for_club(club).filter(pk=value).first()
    if row is None:
        _fail(field, f"{label} {value} not found in this club.")
    return row


def _check(base, enchantment, choice: str) -> str:
    """Mirror the service's checks, in its order, without writing. Return the canonical choice."""
    try:
        if base.retired:
            raise Retired(f"{base.name} is retired, so it cannot be enchanted for new use.")
        if enchantment.retired:
            raise Retired(f"{enchantment.name_pattern} is retired, so it cannot make new items.")
        choices = enchantment.choices or []
        if choices:
            if not choice.strip():
                label = enchantment.choice_label or "choice"
                raise ChoiceRequired(
                    f"{enchantment.name_pattern} needs a {label}: one of {', '.join(choices)}."
                )
            canonical = next((c for c in choices if c.lower() == choice.strip().lower()), None)
            if canonical is None:
                raise InvalidChoice(
                    f"{choice!r} is not a valid choice for {enchantment.name_pattern}; "
                    f"pick one of: {', '.join(choices)}."
                )
            choice = canonical
        elif choice.strip():
            raise InvalidChoice(f"{enchantment.name_pattern} has no choices.")
        else:
            choice = ""
        reasons = eligible_for(base, enchantment)
        if reasons:
            raise NotEligible(reasons)
        from items.models import Item

        name = generated_name(base, enchantment, choice)
        clash = (
            Item.objects.filter(club=base.club, name__iexact=name)
            .exclude(base_item=base, enchantment=enchantment, enchantment_choice=choice)
            .exists()
        )
        if clash:
            raise NameClash(
                f'"{name}" already exists as an item in this club; '
                "change the enchantment's name pattern."
            )
    except (Retired, ChoiceRequired, InvalidChoice, NotEligible, NameClash) as exc:
        raise enchanting_error_to_invalid(exc) from exc
    return choice


def validate(club, raw: dict) -> dict:
    """Validate the payload without writing. Mirrors the service's refusals."""
    from items.models import Enchantment, Item

    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    refs = set(raw) & REF_KEYS
    if refs:
        raise ChangeInvalid(
            f"{', '.join(sorted(refs))}: refs work only inside propose_bundle. "
            "Use base_item_id and enchantment_id."
        )
    unknown = set(raw) - ALLOWED_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    base = _find(Item, club, raw, "base_item_id", "Item")
    enchantment = _find(Enchantment, club, raw, "enchantment_id", "Enchantment")
    choice = raw.get("choice", "")
    if choice is None:
        choice = ""
    if not isinstance(choice, str):
        _fail("choice", "choice must be a string.")
    choice = choice.strip()
    if len(choice) > MAX_NAME:
        _fail("choice", f"choice must be at most {MAX_NAME} characters.")

    canonical = _check(base, enchantment, choice)
    return {"base_item_id": base.pk, "enchantment_id": enchantment.pk, "choice": canonical}


def snapshot(club, cleaned: dict) -> dict:
    """Nothing exists before approval."""
    return {}


def apply(change, actor):
    """Make the generated item through the service, or reuse the existing one."""
    from items.enchanting import EnchantingError
    from items.models import Enchantment, Item

    payload = change.effective_payload or {}
    base = Item.objects.for_club(change.club).filter(pk=payload.get("base_item_id")).first()
    enchantment = (
        Enchantment.objects.for_club(change.club).filter(pk=payload.get("enchantment_id")).first()
    )
    if base is None or enchantment is None:
        raise ChangeInvalid("The base item or the enchantment no longer exists.")
    choice = payload.get("choice", "")
    # The approve transaction makes a race between this check and the service unlikely.
    existed = Item.objects.filter(
        base_item=base, enchantment=enchantment, enchantment_choice=choice
    ).exists()
    try:
        item = get_or_create_generated_item(base, enchantment, choice, actor=actor)
    except EnchantingError as exc:
        raise enchanting_error_to_invalid(exc) from exc

    change.applied = {
        "item_id": item.pk,
        "created": not existed,
        "name": item.name,
        "value_cp": item.value_cp,
        "fields": item_fields(item),
    }
    change.target = item
    return item


def undo(change, actor) -> None:
    """Delete an item this change made when unchanged and unused. Leave a reused item."""
    from items.models import Item

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    applied = change.applied or {}
    if not applied.get("created"):
        return

    item = (
        Item.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=applied.get("item_id"))
        .first()
    )
    if item is None:
        raise ChangeNotUndoable("The item no longer exists")
    if item_fields(item) != with_armor_defaults(applied.get("fields") or {}):
        raise ChangeNotUndoable(
            "The item changed after it was created (its base item or enchantment was edited)"
        )
    for rel in item._meta.related_objects:
        if rel.related_model._default_manager.filter(**{rel.field.name: item}).exists():
            raise ChangeNotUndoable("The item is referenced and cannot be deleted")
    item.delete()


def _ref_or_dash(payload: dict, id_key: str, ref_key: str) -> str:
    if payload.get(id_key) is not None:
        return str(payload[id_key])
    return str(payload.get(ref_key) or "—")


def diff(change) -> list[DiffRow]:
    """Rows for the result name, base, enchantment, choice and value. Never raises."""
    from items.models import Enchantment, Item

    payload = change.effective_payload or {}
    club = change.club
    base_id = payload.get("base_item_id")
    ench_id = payload.get("enchantment_id")
    base = Item.objects.for_club(club).filter(pk=base_id).first() if base_id else None
    ench = Enchantment.objects.for_club(club).filter(pk=ench_id).first() if ench_id else None
    choice = payload.get("choice") or ""
    applied = change.applied or {}
    approved = bool(applied.get("item_id"))

    name = value_cp = None
    if approved:
        name, value_cp = applied.get("name"), applied.get("value_cp")
    elif base is not None and ench is not None:
        name = generated_name(base, ench, choice)
        value_cp = generated_fields(base, ench, choice)["value_cp"]

    existing = None
    if base is not None and ench is not None and not approved:
        existing = Item.objects.filter(
            base_item=base, enchantment=ench, enchantment_choice=choice
        ).first()
    if approved:
        result = "Created" if applied.get("created") else "Reused existing item"
    elif existing is not None:
        result = f"Already exists (item_id={existing.pk}); approval reuses it"
    elif base is not None and ench is not None:
        result = "New item"
    else:
        result = "—"

    value = f"{format_coins(value_cp)} ({value_cp} cp)" if value_cp is not None else "—"
    return [
        DiffRow("Name", "—", name or "—"),
        DiffRow(
            "Base item",
            "—",
            base.name if base else _ref_or_dash(payload, "base_item_id", "base_item_ref"),
        ),
        DiffRow(
            "Enchantment",
            "—",
            ench.name_pattern
            if ench
            else _ref_or_dash(payload, "enchantment_id", "enchantment_ref"),
        ),
        DiffRow("Choice", "—", choice or "—"),
        DiffRow("Value", "—", value),
        DiffRow("Result", "—", result),
    ]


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
