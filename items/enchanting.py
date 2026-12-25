"""Enchantment service: the single entry point for eligibility and generated items (U207-U211).

Every caller (picker, shop stock, awards, magic starting slots) goes through
:func:`get_or_create_generated_item`. A generated item is an ordinary ``Item``
whose ``base_item`` and ``enchantment`` are set; the ledger stays item plus
quantity, so nothing downstream changes.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from django.db import IntegrityError, transaction
from django.db.models import Q

from accounts.plan_limits import require_room

from .models import Enchantment, Item, ItemTag
from .rarity import MAGIC

BASE_PLACEHOLDER = "{base}"


class EnchantingError(Exception):
    """Base class for enchanting refusals. The message is user-facing."""


class NotEligible(EnchantingError):
    """The base item does not meet the enchantment's rules. Carries ``reasons``."""

    def __init__(self, reasons):
        self.reasons = list(reasons)
        super().__init__("; ".join(self.reasons) if self.reasons else "Not eligible.")


class NameClash(EnchantingError):
    """The generated name matches an existing hand-written item."""


class ChoiceRequired(EnchantingError):
    """The enchantment has choices and none was given."""


class InvalidChoice(EnchantingError):
    """The given choice is not one of the enchantment's choices."""


class Retired(EnchantingError):
    """The base item or the enchantment is retired for new use (U213)."""


class GeneratedItemLocked(EnchantingError):
    """A generated item cannot be hand-edited. The message names its base and enchantment."""


def is_generated(item):
    """True when ``item`` was generated from a base plus an enchantment."""

    return item.base_item_id is not None


def ensure_hand_editable(item):
    """Raise GeneratedItemLocked if ``item`` is generated, naming its base and enchantment."""

    if is_generated(item):
        base = item.base_item
        enchantment = item.enchantment
        raise GeneratedItemLocked(
            f'"{item.name}" is generated from "{base.name}" and "{enchantment.name_pattern}". '
            "Edit the base item or the enchantment instead."
        )


def eligible_for(base, enchantment):
    """Return the refusal reasons for enchanting ``base`` with ``enchantment``.

    An empty list means eligible. Each string is one user-facing reason.
    """

    reasons = []
    if base.club_id != enchantment.club_id:
        reasons.append("The base item and the enchantment belong to different clubs.")
    if base.retired:
        reasons.append(f"{base.name} is retired.")
    if enchantment.retired:
        reasons.append(f"{enchantment.name_pattern} is retired.")
    if is_generated(base):
        reasons.append(f"{base.name} is already a generated item; one enchantment per item.")
    if base.rarity in MAGIC:
        reasons.append(f"{base.name} is a magic item (rarity {base.rarity}).")
    if base.is_container:
        reasons.append(f"{base.name} is a container; containers cannot be enchanted.")
    base_tag_ids = set(base.tags.values_list("id", flat=True))
    require_all = list(enchantment.require_all.all())
    missing = [t.name for t in require_all if t.id not in base_tag_ids]
    if missing:
        reasons.append(f"{base.name} is missing a required tag: {', '.join(missing)}.")
    require_any = list(enchantment.require_any.all())
    if require_any and not any(t.id in base_tag_ids for t in require_any):
        reasons.append(f"{base.name} needs one of: {', '.join(t.name for t in require_any)}.")
    require_none = list(enchantment.require_none.all())
    forbidden = [t.name for t in require_none if t.id in base_tag_ids]
    if forbidden:
        reasons.append(f"{base.name} must not have: {', '.join(forbidden)}.")
    return reasons


def _apply_tag_rules_to_items(qs, enchantment):
    """Apply the enchantment's tag rules to an item queryset, in SQL."""

    for tag in enchantment.require_all.all():
        qs = qs.filter(tags=tag)
    require_any = list(enchantment.require_any.all())
    if require_any:
        qs = qs.filter(tags__in=require_any)
    require_none = list(enchantment.require_none.all())
    if require_none:
        qs = qs.exclude(tags__in=require_none)
    return qs


def plain_bases(club):
    """``club``'s non-magic, non-container items, before tag rules."""

    return (
        Item.objects.for_club(club)
        .filter(retired=False, base_item__isnull=True, is_container=False)
        .exclude(rarity__in=MAGIC)
    )


def eligible_bases(club, enchantment):
    """Queryset of ``club``'s items that ``enchantment`` may be applied to.

    Gives the same answer as :func:`eligible_for` (cross-checked in tests).
    """

    qs = plain_bases(club)
    return _apply_tag_rules_to_items(qs, enchantment).distinct()


def stacked_kinds(club, enchantments):
    """Map each enchantment pk to the set of ``is_stacked`` values of its eligible bases.

    Runs two queries however many enchantments there are. The caller should
    prefetch the ``require_*`` relations. Same rules as :func:`eligible_bases`.
    """

    if not enchantments:
        return {}
    bases = list(plain_bases(club).values_list("pk", "is_stacked"))
    tags_by_item = {}
    through = Item.tags.through.objects.filter(item__in=plain_bases(club))
    for item_id, tag_id in through.values_list("item_id", "itemtag_id"):
        tags_by_item.setdefault(item_id, set()).add(tag_id)
    result = {}
    for enchantment in enchantments:
        need_all = {t.pk for t in enchantment.require_all.all()}
        need_any = {t.pk for t in enchantment.require_any.all()}
        need_none = {t.pk for t in enchantment.require_none.all()}
        kinds = set()
        for pk, is_stacked in bases:
            if is_stacked in kinds:
                continue
            tags = tags_by_item.get(pk, set())
            if need_all <= tags and (not need_any or need_any & tags) and not (need_none & tags):
                kinds.add(is_stacked)
        result[enchantment.pk] = kinds
    return result


def eligible_enchantments(base):
    """Queryset of the enchantments that may be applied to ``base``.

    Empty when ``base`` is not a plain non-magic base. Gives the same answer
    as :func:`eligible_for` (cross-checked in tests).
    """

    if base.retired or base.rarity in MAGIC or is_generated(base) or base.is_container:
        return Enchantment.objects.none()
    base_tag_ids = list(base.tags.values_list("id", flat=True))
    qs = Enchantment.objects.for_club(base.club).filter(retired=False)
    # require_all must be a subset of the base's tags: drop any enchantment
    # that requires a tag the base does not have.
    qs = qs.exclude(require_all__in=ItemTag.objects.exclude(id__in=base_tag_ids))
    # require_any (when set) must share at least one tag with the base.
    qs = qs.filter(Q(require_any__isnull=True) | Q(require_any__id__in=base_tag_ids))
    # require_none must share no tag with the base.
    qs = qs.exclude(require_none__id__in=base_tag_ids)
    return qs.distinct()


def generated_name(base, enchantment, choice=""):
    """Name of the generated item: the pattern with the base name, plus " (Choice)"."""

    name = enchantment.name_pattern.replace(BASE_PLACEHOLDER, base.name)
    if choice:
        name = f"{name} ({choice})"
    return name


def _merged_text(base_text, enchantment_text):
    """Base text, then a blank line, then the enchantment text; empty parts skipped."""

    parts = [text for text in (base_text, enchantment_text) if text and text.strip()]
    return "\n\n".join(parts)


def generated_fields(base, enchantment, choice=""):
    """Pure field dict for the generated item. No DB writes, no tags.

    Value is base value plus the flat amount per unit (U209): for a stacked
    bundle of ``value_units`` units the flat amount applies per unit.
    """

    return {
        "club": base.club,
        "name": generated_name(base, enchantment, choice),
        "base_item": base,
        "enchantment": enchantment,
        "enchantment_choice": choice,
        "rarity": enchantment.rarity,
        "magic_type": "",
        "value_cp": base.value_cp + enchantment.flat_cp * base.value_units,
        "is_stacked": base.is_stacked,
        "unit_name": base.unit_name,
        "value_units": base.value_units,
        "weight_hundredth_lb": base.weight_hundredth_lb,
        "weight_units": base.weight_units,
        "armor_base_ac": base.armor_base_ac,
        "armor_dex": base.armor_dex,
        "ac_bonus": base.ac_bonus,
        "weapon_category": base.weapon_category,
        "damage_dice": base.damage_dice,
        "damage_type": base.damage_type,
        "versatile_dice": base.versatile_dice,
        "weapon_properties": base.weapon_properties,
        "range_normal_ft": base.range_normal_ft,
        "range_long_ft": base.range_long_ft,
        "mastery": base.mastery,
        "symbol": base.symbol,
        "is_container": False,
        "retired": False,
        "description": _merged_text(base.description, enchantment.description),
        "gm_details": _merged_text(base.gm_details, enchantment.gm_details),
        "details": base.details,
        "no_starting_equipment": (enchantment.no_starting_equipment or base.no_starting_equipment),
        # Generated items inherit what the base leaves behind when consumed.
        "leaves_behind": base.leaves_behind,
        "leaves_behind_qty": base.leaves_behind_qty,
        # Coin range fields stay null: containers are not eligible.
    }


def generated_tag_ids(base, enchantment):
    """Tag ids of the generated item: base tags plus added minus removed (U211)."""

    ids = set(base.tags.values_list("id", flat=True))
    ids |= set(enchantment.tags_added.values_list("id", flat=True))
    ids -= set(enchantment.tags_removed.values_list("id", flat=True))
    return ids


def get_or_create_generated_item(base, enchantment, choice="", actor=None):
    """Return the generated item for base plus enchantment plus choice, creating it once.

    Safe under two requests at once: the partial unique key on
    (base_item, enchantment, enchantment_choice) is the backstop, and a lost
    race re-fetches the winner. Validation order: retired, choice, eligibility,
    then name clash. ``actor`` is accepted for the lifecycle/audit child and is
    unused here.
    """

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
    with transaction.atomic():
        existing = Item.objects.filter(
            base_item=base, enchantment=enchantment, enchantment_choice=choice
        ).first()
        if existing is not None:
            return existing
        fields = generated_fields(base, enchantment, choice)
        # Exclude this very combo: under a race its row can appear between the
        # lookup above and this check, and it is not a clash.
        clash = (
            Item.objects.filter(club=base.club, name__iexact=fields["name"])
            .exclude(base_item=base, enchantment=enchantment, enchantment_choice=choice)
            .exists()
        )
        if clash:
            raise NameClash(
                f'"{fields["name"]}" already exists as an item in this club; '
                "change the enchantment's name pattern."
            )
        require_room(base.club, "items")
        try:
            with transaction.atomic():
                item = Item.objects.create(**fields)
                item.tags.set(generated_tag_ids(base, enchantment))
        except IntegrityError:
            # A concurrent request inserted the same row first; return the winner.
            item = Item.objects.get(
                base_item=base, enchantment=enchantment, enchantment_choice=choice
            )
        return item


def _synced_fields():
    """Scalar fields that sync copies from ``generated_fields`` onto the row.

    Excludes the identity links (club, base_item, enchantment, enchantment_choice),
    ``magic_type`` (copied from the base, never re-synced), and ``retired`` (a
    transition handled separately). Tags are set through the m2m relation.
    """

    return [
        "name",
        "value_cp",
        "rarity",
        "is_stacked",
        "unit_name",
        "value_units",
        "weight_hundredth_lb",
        "weight_units",
        "armor_base_ac",
        "armor_dex",
        "ac_bonus",
        "weapon_category",
        "damage_dice",
        "damage_type",
        "versatile_dice",
        "weapon_properties",
        "range_normal_ft",
        "range_long_ft",
        "mastery",
        "symbol",
        "is_container",
        "description",
        "gm_details",
        "details",
        "no_starting_equipment",
    ]


def _sync_row(row, base, enchantment, retire_changed):
    """Rewrite one generated row from its parts; return the changed field names."""

    ench = enchantment if enchantment is not None else row.enchantment
    item_base = base if base is not None else row.base_item
    fields = generated_fields(item_base, ench, row.enchantment_choice)

    changed = []
    new_name = fields["name"]
    clash = Item.objects.filter(club=row.club, name__iexact=new_name).exclude(pk=row.pk).exists()
    for field in _synced_fields():
        value = fields[field]
        if field == "name":
            # A name clash keeps the old name; otherwise copy the new name.
            if not clash and row.name != new_name:
                row.name = new_name
                changed.append("name")
            continue
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed.append(field)

    # Name clash: keep the old name, record a visible warning. Clear the warning
    # on the next clean sync when the new name is free.
    if clash:
        message = f'"{new_name}" clashes with an existing item in this club; keeping "{row.name}".'
        if row.sync_warning != message:
            row.sync_warning = message
            changed.append("sync_warning")
    else:
        if row.sync_warning:
            row.sync_warning = ""
            changed.append("sync_warning")

    # Tags: base tags plus added minus removed, set through the m2m relation.
    tag_ids = generated_tag_ids(item_base, ench)
    current_tag_ids = set(row.tags.values_list("id", flat=True))
    if tag_ids != current_tag_ids:
        row.tags.set(tag_ids)

    # Retired: a transition only, flipped when retire_changed is True.
    # Set when either part is retired; cleared only when both are active.
    if retire_changed:
        new_retired = item_base.retired or ench.retired
        if row.retired != new_retired:
            row.retired = new_retired
            changed.append("retired")

    if changed:
        row.save(update_fields=changed)
    return changed


_sync_paused = ContextVar("generated_sync_paused", default=False)


@contextmanager
def generated_sync_paused():
    """Skip :func:`sync_generated_items` inside the block.

    Only for seeding a club that has no generated items yet: the sync would
    find nothing to rewrite, but it still costs a savepoint and a locked read.
    """
    token = _sync_paused.set(True)
    try:
        yield
    finally:
        _sync_paused.reset(token)


def sync_generated_items(base=None, enchantment=None, *, retire_changed=False):
    """Rewrite the generated items made from ``base`` and/or ``enchantment``.

    Runs in one transaction and locks the rows. Rewrites name, value, rarity,
    text, tags, flags and the stacked/weight fields from ``generated_fields``.
    Re-reads base, enchantment and generated rows from the DB, so signal
    receivers may pass instances captured mid-form-save. Never touches ledger,
    stock or inventory rows: held items stay, and eligibility is not re-checked.
    ``retired`` only changes when ``retire_changed`` is True.
    """

    if base is None and enchantment is None:
        raise ValueError("sync_generated_items needs a base item or an enchantment.")
    if _sync_paused.get():
        return
    with transaction.atomic():
        if base is not None:
            base = Item.objects.select_for_update().get(pk=base.pk)
        if enchantment is not None:
            enchantment = Enchantment.objects.select_for_update().get(pk=enchantment.pk)

        filters = Q()
        if base is not None:
            filters &= Q(base_item=base)
        if enchantment is not None:
            filters &= Q(enchantment=enchantment)
        rows = (
            Item.objects.select_for_update()
            .filter(filters)
            .select_related("base_item", "enchantment")
            .order_by("pk")
        )
        for row in rows:
            _sync_row(row, base, enchantment, retire_changed)
