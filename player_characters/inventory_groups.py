"""Group the inventory rows of the sheet: Worn, Favorites, Pack and a Junk fold."""

from dataclasses import dataclass

from accounts.dashboard_providers import is_consumable
from character_ac.preview import ac_previews
from character_ac.unworn import is_shield
from character_ac.worn import worn_state
from character_build import adjustments
from character_build.armor_training import character_edition, untrained_ids, untrained_note
from items import armor
from items.rarity import MAGIC
from ledger.coins import format_coins
from player_characters.junk import units_value

GROUPS = (
    ("worn", "Worn"),
    ("favorites", "Favorites"),
    ("pack", "Pack"),
)


@dataclass(frozen=True)
class JunkFold:
    count: int
    value_cp: int
    value_text: str
    rows: list


def _is_magic(item):
    return (
        item.rarity in MAGIC
        or bool(item.magic_type)
        or any(t.name.lower().startswith("+") for t in item.tags.all())
    )


def _unworn(row, state):
    item = row["item"]
    marked = any(m.item_id == item.pk for m in state.marks)
    return (
        state.is_held(item.pk)
        and not marked
        and (item.armor_base_ac is not None or is_shield(item))
    )


def decorate(character, row_dicts, *, user, is_owner, attacks, junk, listed_ids, build=None):
    """Add ``weapon``, ``worn``, ``not_worn``, ``armor_not_trained``, ``for_sale``, ``is_magic``,
    ``main_action``."""
    state = worn_state(character)
    worn_ids = {
        m.item_id for m in state.marks if m.role in ("armor", "shield") and state.is_held(m.item_id)
    }
    can_wear = adjustments.can_adjust(user, character)
    previews = ac_previews(character, [r["item"] for r in row_dicts if _unworn(r, state)])
    untrained = untrained_ids(character, [r["item"] for r in row_dicts], build=build)
    edition = character_edition(character) if untrained else ""
    for r in row_dicts:
        item = r["item"]
        r["armor_not_trained"] = (
            untrained_note(armor.category(item), edition) if item.pk in untrained else ""
        )
        r["weapon"] = attacks.get(item.pk)
        r["worn"] = item.pk in worn_ids
        r["not_worn"] = _unworn(r, state)
        r["ac_preview"] = previews.get(item.pk) if r["not_worn"] else None
        r["for_sale"] = item.pk in listed_ids
        r["is_magic"] = _is_magic(item)
        r["junk_qty"] = min(junk.get(item.pk, 0), r["owned"])
        r["is_junk"] = r["junk_qty"] >= r["owned"] > 0
        action = ""
        if r["not_worn"] and can_wear and armor.roles_for(item):
            action = "wear"
        elif is_consumable(item) and is_owner and r["available"] > 0:
            action = "use"
        r["main_action"] = action


def group_rows(row_dicts):
    """Return ``(groups, junk_fold)``. Precedence: Worn, Junk, Favorites, Pack.

    The fold lists every junk item. A fully junk row that is not worn lives only in the
    fold. Any other junk row stays in its group and gets a compact entry in the fold.
    """
    buckets = {"worn": [], "favorites": [], "pack": []}
    fold_rows = []
    units = value = 0
    for r in row_dicts:
        qty = r["junk_qty"]
        if r["worn"]:
            group = "worn"
        elif r["is_junk"]:
            r["group"] = "junk"
            fold_rows.append(r)
            units += qty
            value += units_value(r["item"], qty)
            continue
        elif r["is_favorite"]:
            group = "favorites"
        else:
            group = "pack"
        r["group"] = group
        buckets[group].append(r)
        if qty > 0:
            part_value = units_value(r["item"], qty)
            fold_rows.append(
                {
                    "compact": True,
                    "group": "junk",
                    "item": r["item"],
                    "junk_qty": qty,
                    "owned": r["owned"],
                    "value_cp": part_value,
                    "value_text": format_coins(part_value),
                }
            )
            units += qty
            value += part_value
    groups = [{"key": key, "label": label, "rows": buckets[key]} for key, label in GROUPS]
    fold = JunkFold(units, value, format_coins(value), fold_rows) if fold_rows else None
    return groups, fold


def gear_value(row_dicts):
    """Return the text for the total value of all item rows, junk included."""
    return format_coins(sum(r["value_cp"] or 0 for r in row_dicts))


def filter_chips(row_dicts, player_entry_count):
    """Return the filter chips as dicts with ``key``, ``label``, ``count``.

    A chip with a count of zero is dropped. A lone "All" chip is not worth showing.
    """
    counts = [
        ("all", "All", len(row_dicts) + player_entry_count),
        ("worn", "Worn", sum(r["group"] == "worn" for r in row_dicts)),
        ("favorites", "Favorites", sum(r["group"] == "favorites" for r in row_dicts)),
        ("magic", "Magic", sum(bool(r["is_magic"]) for r in row_dicts)),
        ("for_sale", "For sale", sum(bool(r["for_sale"]) for r in row_dicts)),
        ("junk", "Junk", sum(r["junk_qty"] > 0 for r in row_dicts)),
    ]
    chips = [{"key": k, "label": label, "count": n} for k, label, n in counts if n]
    return chips if len(chips) > 1 else []
