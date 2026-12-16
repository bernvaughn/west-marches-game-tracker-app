"""The enchantment_update change kind (A54): change fields of an existing enchantment."""

from types import SimpleNamespace

from django.db import transaction

from items.enchanting import EnchantingError, NameClash, generated_name
from items.models import Enchantment, Item, ItemTag, normalize_tag_name
from shops.models import ShopStock

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .enchantment import (
    ENCHANTMENT_FIELDS,
    FIELD_LABELS,
    TAG_FIELDS,
    comparable_state,
    convert_legacy_enchantment_traits,
    enchanting_error_to_invalid,
    enchantment_diff_rows,
    enchantment_state,
    name_pattern_taken,
    stale_key,
    tags_for_names,
    validate_enchantment_fields,
)

KIND_KEY = "enchantment_update"
LABEL = "Change enchantment"

STALE = "This enchantment changed since it was proposed. Open it again and re-propose."
PATTERN_TAKEN = "An enchantment with this name pattern already exists."


def find_enchantment(club, raw_id, *, lock=False) -> Enchantment:
    """The enchantment ``raw_id`` in ``club``, or ``ChangeInvalid``."""
    if isinstance(raw_id, bool) or not isinstance(raw_id, int):
        msg = "enchantment_id must be a whole number."
        raise ChangeInvalid(msg, errors={"enchantment_id": msg})
    rows = Enchantment.objects.filter(club=club, pk=raw_id)
    if lock:
        rows = rows.select_for_update()
    enchantment = rows.first()
    if enchantment is None:
        msg = f"No enchantment with id {raw_id} in this club."
        raise ChangeInvalid(msg, errors={"enchantment_id": msg})
    return enchantment


def affected_counts(enchantment) -> dict:
    """How many generated items and shop lines a change to the enchantment touches."""
    return {
        "generated_items": enchantment.generated_items.count(),
        "shop_lines": enchantment.shop_lines.count()
        + ShopStock.objects.filter(item__enchantment=enchantment).count(),
    }


def generated_name_clash(enchantment, pattern) -> str | None:
    """The service's clash text if ``pattern`` would rename a generated item onto another item."""
    probe = SimpleNamespace(name_pattern=pattern)
    own = enchantment.generated_items.all()
    for row in own.select_related("base_item"):
        name = generated_name(row.base_item, probe, row.enchantment_choice)
        taken = (
            Item.objects.filter(club=enchantment.club, name__iexact=name)
            .exclude(pk__in=own.values("pk"))
            .exists()
        )
        if taken:
            return (
                f'"{name}" already exists as an item in this club; '
                "change the enchantment's name pattern."
            )
    return None


def check_pattern(enchantment, pattern) -> None:
    """Refuse a new name pattern that another enchantment holds or that clashes with an item."""
    if name_pattern_taken(enchantment.club, pattern, exclude_id=enchantment.pk):
        raise ChangeInvalid(PATTERN_TAKEN, errors={"name_pattern": PATTERN_TAKEN})
    if pattern.strip().lower() == enchantment.name_pattern.lower():
        return
    clash = generated_name_clash(enchantment, pattern)
    if clash:
        raise enchanting_error_to_invalid(NameClash(clash))


def check_fields(enchantment, fields: dict) -> None:
    """Rules that depend on the current row: effective choice label, pattern checks."""
    choices = fields.get("choices", enchantment.choices or [])
    label = fields.get("choice_label", enchantment.choice_label)
    if choices and not label:
        msg = "A choice label is required when choices are set."
        raise ChangeInvalid(msg, errors={"choice_label": msg})
    if "name_pattern" in fields:
        check_pattern(enchantment, fields["name_pattern"])


def validate(club, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    enchantment = find_enchantment(club, raw.get("enchantment_id"))
    raw = convert_legacy_enchantment_traits(club, raw, current=enchantment_state(enchantment))
    unknown = set(raw) - {"enchantment_id", *ENCHANTMENT_FIELDS}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")
    given = {key: value for key, value in raw.items() if key != "enchantment_id"}
    if not given:
        raise ChangeInvalid("At least one field to change must be provided.")
    fields = validate_enchantment_fields(club, given, partial=True)
    check_fields(enchantment, fields)
    return {"enchantment_id": enchantment.pk, **fields}


def snapshot(club, cleaned: dict) -> dict:
    enchantment = Enchantment.objects.get(club=club, pk=cleaned["enchantment_id"])
    return {
        "enchantment_id": enchantment.pk,
        "state": enchantment_state(enchantment),
        **affected_counts(enchantment),
    }


def apply(change, actor):
    enchantment = find_enchantment(change.club, change.before.get("enchantment_id"), lock=True)
    if stale_key(enchantment_state(enchantment)) != stale_key(change.before["state"]):
        raise ChangeInvalid(STALE)
    payload = convert_legacy_enchantment_traits(
        change.club, change.effective_payload or {}, current=enchantment_state(enchantment)
    )
    given = {key: value for key, value in payload.items() if key != "enchantment_id"}
    if not given:
        raise ChangeInvalid("At least one field to change must be provided.")
    try:
        fields = validate_enchantment_fields(change.club, given, partial=True)
        check_fields(enchantment, fields)
        for field, value in fields.items():
            if field not in TAG_FIELDS:
                setattr(enchantment, field, value)
        enchantment.save()
        for field in TAG_FIELDS:
            if field in fields:
                getattr(enchantment, field).set(tags_for_names(change.club, fields[field]))
    except EnchantingError as exc:
        raise enchanting_error_to_invalid(exc) from exc
    change.applied = {"enchantment_id": enchantment.pk, "state": enchantment_state(enchantment)}
    change.target = enchantment
    return enchantment


def undo(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    applied = change.applied or {}
    enchantment = (
        Enchantment.objects.select_for_update()
        .filter(club=change.club, pk=applied.get("enchantment_id"))
        .first()
    )
    if enchantment is None:
        raise ChangeNotUndoable("The enchantment no longer exists")
    if stale_key(enchantment_state(enchantment)) != stale_key(applied["state"]):
        raise ChangeNotUndoable("The enchantment was edited after it was changed")
    old = comparable_state(change.before["state"])
    if name_pattern_taken(change.club, old["name_pattern"], exclude_id=enchantment.pk):
        raise ChangeNotUndoable(PATTERN_TAKEN)
    if old["name_pattern"] != enchantment.name_pattern:
        clash = generated_name_clash(enchantment, old["name_pattern"])
        if clash:
            raise ChangeNotUndoable(clash)
    tags = {}
    club_tags = {normalize_tag_name(t.name): t for t in ItemTag.objects.filter(club=change.club)}
    for field in TAG_FIELDS:
        rows = [club_tags.get(normalize_tag_name(name)) for name in old[field]]
        if None in rows:
            raise ChangeNotUndoable("A tag the enchantment used no longer exists")
        tags[field] = rows
    with transaction.atomic():
        for field in ENCHANTMENT_FIELDS:
            if field not in TAG_FIELDS:
                setattr(enchantment, field, old[field])
        enchantment.save()
        for field, rows in tags.items():
            getattr(enchantment, field).set(rows)


def diff(change) -> list[DiffRow]:
    before = comparable_state((change.before or {}).get("state"))
    payload = convert_legacy_enchantment_traits(
        change.club, change.effective_payload or {}, current=before
    )
    keys = [key for key in ENCHANTMENT_FIELDS if key in payload]
    after = {**before, **{key: payload[key] for key in keys}}
    labels = {FIELD_LABELS[key] for key in keys}
    rows = [row for row in enchantment_diff_rows(before, after) if row.label in labels]
    counts = change.before or {}
    rows.append(DiffRow("Generated items re-synced", "—", str(counts.get("generated_items", 0))))
    rows.append(DiffRow("Shop lines affected", "—", str(counts.get("shop_lines", 0))))
    return rows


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
