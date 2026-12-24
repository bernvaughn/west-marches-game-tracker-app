"""FK repointing for the rename merge step."""

from collections.abc import Callable

from django.db.models import F

from agent_access.models import ProposedItem, ProposedLine
from character_ac.models import UnwornGearDismissal
from character_build.models import CharacterChoice
from downtime.models import AdventureChoice, DowntimeEntryItem
from items.models import (
    ContainerOpening,
    ContainerSlot,
    ContainerSlotOption,
    Item,
    RecentItemPick,
)
from player_characters.models import JunkMark
from quests.models import QuestRequirement, QuestReward
from shops.models import ShopBuyEntry, ShopStock
from starting_equipment.models import (
    MagicItemStartingOption,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassLine,
    StartingEquipmentRequest,
)


def _repoint_fk(source: Item, target: Item, log: Callable[[str], None]) -> dict[str, int]:
    """Repoint all FKs from source to target, handling unique constraints.

    Returns a dict of relation_name -> count of rows updated.
    """
    counts = {}

    # Relations to repoint (excluding LedgerLine which is append-only)
    # Format: (accessor_name, model, field_name, unique_fields_list_or_None)
    # unique_fields_list: if not None, these fields plus 'item' form a unique constraint
    relations = [
        # (accessor, model, fk_field, unique_with_item_fields)
        ("slots", ContainerSlot, "container", None),
        ("container_option_uses", ContainerSlotOption, "item", None),
        ("openings", ContainerOpening, "container", None),
        ("stock_entries", ShopStock, "item", ["shop", "bundle_units"]),
        ("buy_entries", ShopBuyEntry, "item", ["shop"]),
        ("questrequirement_set", QuestRequirement, "item", None),
        ("questreward_set", QuestReward, "item", None),
        ("downtimeentryitem_set", DowntimeEntryItem, "item", None),
        ("adventurechoice_set", AdventureChoice, "gate_item", None),
        ("proposedline_set", ProposedLine, "item", None),
        (
            "startingequipmentclassline_set",
            StartingEquipmentClassLine,
            "item",
            ["class_entry", "is_choice", "choice_group", "choice_option"],
        ),
        (
            "startingequipmentbackgroundline_set",
            StartingEquipmentBackgroundLine,
            "item",
            ["background_entry", "is_choice", "choice_group", "choice_option"],
        ),
        ("magicitemstartingoption_set", MagicItemStartingOption, "item", ["template"]),
        ("startingequipmentrequest_set", StartingEquipmentRequest, "item", None),
        ("junk_marks", JunkMark, "item", ["character"]),
        ("unworn_dismissals", UnwornGearDismissal, "item", ["character"]),
        ("recent_picks", RecentItemPick, "item", ["membership"]),
        ("mastery_choices", CharacterChoice, "weapon", None),
        # Generated items made from the merged item follow the survivor.
        ("generated_items", Item, "base_item", ["enchantment", "enchantment_choice"]),
        # Items that leave the merged item behind now leave the survivor.
        ("left_behind_by", Item, "leaves_behind", None),
    ]

    # The survivor itself may point at the source: that link would become a
    # loop (target.leaves_behind == target), so clear it instead of repointing.
    if target.leaves_behind_id == source.pk:
        target.leaves_behind = None
        target.save(update_fields=["leaves_behind"])
        log("    Cleared survivor's leaves_behind self-link after merge")

    for accessor, model, fk_field, unique_with in relations:
        qs = getattr(source, accessor).all()
        if not qs.exists():
            counts[accessor] = 0
            continue

        if unique_with is None:
            # Simple repoint
            updated = qs.update(**{fk_field: target})
            counts[accessor] = updated
            if updated:
                log(f"    Repointed {updated} {model.__name__}.{fk_field}")
        else:
            # Need to handle unique constraint conflicts
            unique_with + ["item"]
            updated = 0
            for obj in qs:
                # Check if target already has a row with same unique fields
                filter_kwargs = {fk_field: target}
                for uf in unique_with:
                    filter_kwargs[uf] = getattr(obj, uf)
                existing = model.objects.filter(**filter_kwargs).first()
                if existing:
                    # Merge: combine quantities if applicable, or just keep one
                    if hasattr(obj, "quantity") and hasattr(existing, "quantity"):
                        existing.quantity += obj.quantity
                        existing.save(update_fields=["quantity"])
                    elif hasattr(obj, "qty_min") and hasattr(existing, "qty_max"):
                        # ContainerSlotOption: merge quantities
                        existing.qty_min += obj.qty_min
                        existing.qty_max += obj.qty_max
                        existing.save(update_fields=["qty_min", "qty_max"])
                    elif hasattr(obj, "max_per_character") and hasattr(
                        existing, "max_per_character"
                    ):
                        # MagicItemStartingOption: keep max
                        existing.max_per_character = max(
                            existing.max_per_character, obj.max_per_character
                        )
                        existing.save(update_fields=["max_per_character"])
                    obj.delete()
                    updated += 1
                    log(f"    Merged duplicate {model.__name__} (unique constraint)")
                else:
                    setattr(obj, fk_field, target)
                    obj.save(update_fields=[fk_field])
                    updated += 1
            counts[accessor] = updated
            if updated:
                log(f"    Repointed/merged {updated} {model.__name__}.{fk_field}")

    # After repointing, clear any leaves_behind link that would now point at
    # the item itself (the DB constraint item_not_leave_itself forbids it).
    Item.objects.filter(leaves_behind=F("id")).update(leaves_behind=None)

    # Handle ProposedItem.approved_item (related_name="+", no accessor)
    proposed_items = ProposedItem.objects.filter(approved_item=source)
    pi_updated = proposed_items.update(approved_item=target)
    if pi_updated:
        log(f"    Repointed {pi_updated} ProposedItem.approved_item")
    counts["proposeditem_approved_item"] = pi_updated

    # Bulk repoint skips signals, so sync the generated items made from the
    # survivor so they stay in step with their base.
    if counts.get("generated_items"):
        from items.enchanting import sync_generated_items

        sync_generated_items(base=target)

    return counts
