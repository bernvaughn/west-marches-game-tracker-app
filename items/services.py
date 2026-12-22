"""Ledger service: the only place that writes ledger entries.

Also holds the stacked-item conversion service (stories U123, U124).
"""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Sum

from agent_access.models import ProposedBatch, ProposedLine
from character_options.srd_edits import note_srd_edit
from downtime.models import AdventureChoice, DowntimeEntryItem
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import Line, record_many
from player_characters.models import Character, JunkMark
from quests.models import QuestRequirement, QuestReward
from shops.models import ShopStock
from starting_equipment.models import (
    MagicItemStartingOption,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassLine,
    StartingEquipmentRequest,
)

from .enchanting import is_generated
from .models import ContainerSlotOption, Item
from .stacked import bundle_label, bundle_price, sale_price, unit_label


class GatedReferenceError(ValidationError):
    """Raised when a gated item or tag cannot be retired or deleted."""


def _gate_refusal_message(obj, kind_label: str) -> str:
    """Build the refusal message for a gated item or tag."""
    if kind_label == "item":
        choices = AdventureChoice.objects.filter(
            gate_kind=AdventureChoice.GateKind.ITEM, gate_item=obj
        ).select_related("prompt__action")
    else:
        choices = AdventureChoice.objects.filter(
            gate_kind=AdventureChoice.GateKind.TAG, gate_tag=obj
        ).select_related("prompt__action")

    names = ", ".join(f'"{c.label}"' for c in choices[:3])
    more = f" and {len(choices) - 3} more" if len(choices) > 3 else ""
    return (
        f'Cannot retire or delete "{obj}": it gates the adventure choice(s) {names}{more}. '
        "Remove or change the gate first."
    )


def _gate_choices(item):
    """Return AdventureChoice rows that gate on this item (gate_kind='item')."""
    return AdventureChoice.objects.filter(gate_kind=AdventureChoice.GateKind.ITEM, gate_item=item)


def _gate_choices_for_tag(tag):
    """Return AdventureChoice rows that gate on this tag (gate_kind='tag')."""
    return AdventureChoice.objects.filter(gate_kind=AdventureChoice.GateKind.TAG, gate_tag=tag)


def item_is_referenced(item):
    """True if any model points at the item (any relation, including CASCADE/SET_NULL ones)."""
    for rel in item._meta.related_objects:
        if rel.related_model._default_manager.filter(**{rel.field.name: item}).exists():
            return True
    return False


def delete_or_retire(item):
    """Delete an unused item; retire a used one. Returns True when deleted.

    Raises :class:`GatedReferenceError` if the item gates an adventure choice.
    """
    with transaction.atomic():
        if _gate_choices(item).exists():
            raise GatedReferenceError(_gate_refusal_message(item, "item"))
        if item_is_referenced(item):
            item.retired = True
            item.save(update_fields=["retired"])
            return False
        item.delete()
        return True


INT_LIMIT = 2147483647


class StackedConversionError(Exception):
    """Raised when a stacked-item conversion must be refused; it writes nothing."""


@dataclass(frozen=True)
class ConversionPreview:
    """Impact of converting ``item`` to stacked. Computed without writing anything."""

    item: Item
    holders: list
    total_owned: int
    shop_line_count: int
    junk_mark_count: int
    reference_count: int
    refusal_reasons: list
    non_blocking_warnings: list


def conversion_preview(item, factor=1):
    """Preview converting ``item`` to stacked. Writes nothing.

    ``factor`` is how many units one old item is worth; it defaults to 1 so
    the preview can run without a conversion factor (it then only flags totals
    already at the integer limit).
    """
    refusals = []
    if item.is_container:
        refusals.append(f'"{item.name}" is a container and cannot be stacked.')
    if item.is_stacked:
        refusals.append(f'"{item.name}" is already stacked.')

    holders = []
    total_owned = 0
    overflow = []
    negative = []
    rows = (
        LedgerLine.objects.filter(item=item)
        .values("entry__character_id")
        .annotate(total=Sum("quantity"))
        .order_by("entry__character_id")
    )
    char_ids = [row["entry__character_id"] for row in rows]
    characters = {c.pk: c for c in Character.objects.filter(pk__in=char_ids)}
    for row in rows:
        owned = row["total"] or 0
        character = characters.get(row["entry__character_id"])
        new_total = owned * factor
        holders.append(
            {
                "id": character.pk,
                "name": character.name,
                "owned": owned,
                "new": new_total,
                "skipped": owned == 0,
            }
        )
        total_owned += owned
        if new_total > INT_LIMIT:
            overflow.append(character.name)
        if owned < 0:
            negative.append(character.name)
    if overflow:
        refusals.append(
            f"Converting by factor {factor} would push a quantity past the {INT_LIMIT} limit for: "
            + ", ".join(overflow)
            + "."
        )
    if negative:
        refusals.append(
            "These holders have a negative net total and cannot be converted: "
            + ", ".join(negative)
            + "."
        )

    pending_proposal = ProposedLine.objects.filter(
        item=item, batch__status=ProposedBatch.Status.PENDING
    ).exists()
    if pending_proposal:
        refusals.append(
            f'A pending agent proposal names "{item.name}". '
            f"Confirm or discard it before converting."
        )

    shop_line_count = ShopStock.objects.filter(item=item).count()
    junk_mark_count = item.junk_marks.count()
    reference_count = (
        QuestRequirement.objects.filter(item=item).count()
        + QuestReward.objects.filter(item=item).count()
        + ContainerSlotOption.objects.filter(item=item).count()
        + StartingEquipmentClassLine.objects.filter(item=item).count()
        + StartingEquipmentBackgroundLine.objects.filter(item=item).count()
        + MagicItemStartingOption.objects.filter(item=item).count()
        + StartingEquipmentRequest.objects.filter(item=item).count()
        + DowntimeEntryItem.objects.filter(item=item).count()
    )

    warnings = []
    if reference_count:
        warnings.append(
            f"{reference_count} quest, container, starting-equipment or downtime rows reference "
            f'"{item.name}". Their quantities mean units for a stacked item and are not changed '
            f"by conversion."
        )

    return ConversionPreview(
        item=item,
        holders=holders,
        total_owned=total_owned,
        shop_line_count=shop_line_count,
        junk_mark_count=junk_mark_count,
        reference_count=reference_count,
        refusal_reasons=refusals,
        non_blocking_warnings=warnings,
    )


def convert_to_stacked(item, factor, unit_name, actor=None, mark_srd_edit=False):
    """Convert ``item`` to stacked inside one atomic transaction.

    Multiplies every holder's owned quantity by ``factor`` once (one
    adjustment ledger entry per holder), turns the item's shop lines into
    bundle lines of ``factor`` units keeping their stock, and scales junk
    marks. Raises :class:`StackedConversionError` and writes nothing on any
    refusal.
    """
    if factor < 1:
        raise StackedConversionError("Factor must be at least 1.")
    if is_generated(item):
        raise StackedConversionError(
            f'"{item.name}" is a generated item; edit the base item or the enchantment instead.'
        )
    unit_name = (unit_name or "").strip()
    if not unit_name:
        raise StackedConversionError("A stacked item needs a unit name.")
    if len(unit_name) > 40:
        raise StackedConversionError("Unit name must be at most 40 characters.")

    preview = conversion_preview(item, factor=factor)
    if preview.refusal_reasons:
        raise StackedConversionError(" ".join(preview.refusal_reasons))

    with transaction.atomic():
        item = Item.objects.select_for_update().get(pk=item.pk)
        # Re-run every refusal check inside the lock.
        preview = conversion_preview(item, factor=factor)
        if preview.refusal_reasons:
            raise StackedConversionError(" ".join(preview.refusal_reasons))

        item.is_stacked = True
        item.unit_name = unit_name
        item.value_units = factor
        fields = ["is_stacked", "unit_name", "value_units"]
        if item.weight_hundredth_lb is not None:
            item.weight_units = factor
            fields.append("weight_units")
        if mark_srd_edit and note_srd_edit(item):
            fields.append("srd_edited")
        item.save(update_fields=fields)

        if factor > 1:
            specs = []
            note = f"Converted to stacked item: each {item.name} is now {unit_label(item, factor)}"
            for holder in preview.holders:
                owned = holder["owned"]
                if owned <= 0:
                    continue
                character = Character.objects.get(pk=holder["id"])
                specs.append(
                    dict(
                        character=character,
                        kind=LedgerEntry.Kind.ADJUSTMENT,
                        lines=[Line(item=item, quantity=owned * (factor - 1))],
                        note=note,
                        actor=actor,
                    )
                )
            if specs:
                record_many(specs)

        ShopStock.objects.filter(item=item).update(bundle_units=factor)
        JunkMark.objects.filter(item=item).update(quantity=F("quantity") * factor)

    return preview


def can_toggle_stacked(item):
    """Whether the edit form or admin may flip is_stacked directly.

    An unsaved item may be created stacked. A saved item that is referenced
    anywhere (owned, listed in a shop, slotted in a container, required or
    rewarded by a quest, starting equipment, downtime) must go through
    conversion so owned counts are multiplied instead of silently
    reinterpreted. An unreferenced item has no counts to break.
    """
    if item.pk is None:
        return True
    return not item_is_referenced(item)


class StackedPricingService:
    """Stateless service for stacked item pricing and labels.

    All methods are static and delegate to the pure functions in items.stacked.
    This is the preferred import path for application code.
    """

    @staticmethod
    def sale_price(item, units, buy_percent):
        """Revenue from selling ``units`` units at ``buy_percent``."""
        return sale_price(item, units, buy_percent)

    @staticmethod
    def bundle_price(item, bundle_units, sell_percent):
        """Price of one bundle of ``bundle_units`` units at ``sell_percent``."""
        return bundle_price(item, bundle_units, sell_percent)

    @staticmethod
    def unit_label(item, qty):
        """Label for a quantity of an item."""
        return unit_label(item, qty)

    @staticmethod
    def bundle_label(item, bundle_units):
        """Label for a shop bundle line."""
        return bundle_label(item, bundle_units)
