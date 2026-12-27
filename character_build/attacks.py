"""Attack rows for the weapons a character owns."""

import re
from dataclasses import asdict, dataclass

from character_options.editions import club_edition
from core.formatting import MINUS
from items import weapons
from items.models import Item
from ledger.services import item_quantities
from player_characters.sheet import ability_modifier, format_modifier

from . import build as build_module
from . import numbers

_MAGIC = re.compile(r"\+([123])")
_ABILITY_NAMES = {"strength": ("str", "Strength"), "dexterity": ("dex", "Dexterity")}


@dataclass(frozen=True)
class AttackRow:
    item_id: int
    name: str
    bonus: int | None
    bonus_text: str
    damage: str
    versatile_damage: str
    properties: str
    ability: str
    working: str
    trained: bool = True

    def as_dict(self):
        return asdict(self)


def _magic(item):
    return max(
        (int(m.group(1)) for tag in item.tags.all() if (m := _MAGIC.fullmatch(tag.name.strip()))),
        default=0,
    )


def _ability_key(item, scores):
    if item.weapon_category.endswith("_ranged"):
        return "dexterity"
    if "finesse" in weapons.property_keys(item):
        strength, dexterity = scores["strength"], scores["dexterity"]
        if strength is None or (dexterity is not None and dexterity > strength):
            return "dexterity"
    return "strength"


def _signed(number):
    return f"+{number}" if number > 0 else f"{MINUS}{-number}" if number < 0 else ""


def _damage(dice, modifier, magic, damage_type):
    if not dice:
        return ""
    return f"{dice}{_signed((modifier or 0) + magic)} {damage_type}".strip()


def covered(item, keys):
    """Return True when a weapon training key covers the weapon."""
    category = item.weapon_category
    props = set(weapons.property_keys(item))
    martial = category.startswith("martial")
    return (
        category.split("_")[0] in keys
        or (martial and "light" in props and "martial_light" in keys)
        or (martial and props & {"finesse", "light"} and "martial_finesse_or_light" in keys)
        or weapons.name_key((item.base_item or item).name) in keys
    )


def _row(item, scores, proficiency, edition, training, attack_effects):
    key = _ability_key(item, scores)
    short, label = _ABILITY_NAMES[key]
    modifier = ability_modifier(scores[key])
    magic = _magic(item)
    trained = training is None or covered(item, training)
    kind = "ranged" if item.weapon_category.endswith("_ranged") else "melee"
    extras = [
        (source.obj.name, effect["value"]) for source, effect, k in attack_effects if k == kind
    ]
    total = (proficiency if trained else 0) + magic + sum(value for _name, value in extras)
    bonus = None if modifier is None else modifier + total
    working = [
        f"{label} {format_modifier(modifier)}",
        f"proficiency +{proficiency}" if trained else "not proficient",
    ]
    working += [f"{name} {format_modifier(value)}" for name, value in extras]
    if magic:
        working.append(f"magic +{magic}")
    return AttackRow(
        item_id=item.pk,
        name=item.name,
        bonus=bonus,
        bonus_text="" if bonus is None else format_modifier(bonus),
        damage=_damage(item.damage_dice, modifier, magic, item.damage_type),
        versatile_damage=_damage(item.versatile_dice, modifier, magic, ""),
        properties=weapons.properties_text(item, edition),
        ability=short,
        working=", ".join(working),
        trained=trained,
    )


def weapon_training_keys(character, state):
    """Return every weapon training key of the build, or None.

    Training turns on only when the starting class has a weapon training effect.
    Once on, keys from species, feats, options and added classes count too.
    """
    class_id = character.class_option_id
    if class_id is None:
        return None
    found = [
        (source, key) for source, _effect, key in numbers.target_effects(state, "weapon_training")
    ]
    if not any(source.class_id == class_id for source, _key in found):
        return None
    return {key for _source, key in found if key is not None}


def attack_rows(character, *, build=None):
    """Return an ``AttackRow`` for each weapon the character owns, by item name."""
    owned = [pk for pk, quantity in item_quantities(character).items() if quantity >= 1]
    items = (
        Item.objects.filter(pk__in=owned, weapon_category__gt="")
        .select_related("base_item")
        .prefetch_related("tags")
        .order_by("name", "pk")
    )
    items = sorted(items, key=lambda item: item.name.lower())
    if not items:
        return []
    state = build if build is not None else build_module.load_build(character)
    scores = numbers.ability_scores(character, build=state)
    proficiency = build_module.proficiency_bonus(state.total)
    edition = character.rules_edition or club_edition(character.club)
    training = weapon_training_keys(character, state)
    attack_effects = numbers.target_effects(state, "attack")
    return [_row(item, scores, proficiency, edition, training, attack_effects) for item in items]
