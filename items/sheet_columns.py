"""Item spreadsheet columns: format an item as a CSV row, parse cells, apply and fingerprint.

The item CSV export, the CSV import and the item grid share this module.
"""

import hashlib
import re
from decimal import Decimal

from django.core.exceptions import ValidationError

from character_options.srd_edits import note_srd_edit
from core.csv_cells import unguard

from . import armor
from .enchanting import is_generated
from .magic_types import MagicType
from .models import ItemTag, normalize_tag_name
from .rarity import Rarity

COLUMNS = (
    "id",
    "name",
    "rarity",
    "magic_type",
    "value_gp",
    "value_units",
    "unit_name",
    "weight_lb",
    "weight_units",
    "armor_base_ac",
    "armor_dex",
    "ac_bonus",
    "tags",
    "description",
    "retired",
    "generated",
)
EDITABLE = ("value", "weight", "rarity", "tags", "armor_base_ac", "armor_dex", "ac_bonus")
ARMOR_KEYS = ("armor_base_ac", "armor_dex", "ac_bonus")
EDITABLE_COLUMNS = {
    "value": "value_gp",
    "weight": "weight_lb",
    "rarity": "rarity",
    "tags": "tags",
    "armor_base_ac": "armor_base_ac",
    "armor_dex": "armor_dex",
    "ac_bonus": "ac_bonus",
}
TAG_SEPARATOR = "; "
MAX_UNITS = 2_147_483_647
GENERATED_REASON = "Takes its values from the base item."

_MAX_TEXT = f"{Decimal(MAX_UNITS) / 100:.2f}"
_NUMBER = re.compile(r"^\d+(\.\d{1,2})?$")
_WHOLE = re.compile(r"^\d+$")
_SIGNED = re.compile(r"^[+-]?\d+$")


def _hundredths(value):
    return f"{Decimal(value) / 100:.2f}"


def format_gp(cp):
    return _hundredths(cp)


def format_lb(hundredths):
    return "" if hundredths is None else _hundredths(hundredths)


def format_tags(tags):
    return TAG_SEPARATOR.join(tag.name for tag in tags)


def _yes_no(flag):
    return "yes" if flag else "no"


def export_row(item):
    """Return the cells of ``item`` in ``COLUMNS`` order. Prefetch ``tags`` first."""
    return [
        item.pk,
        item.name,
        item.rarity,
        item.magic_type,
        format_gp(item.value_cp),
        item.value_units,
        item.unit_name,
        format_lb(item.weight_hundredth_lb),
        item.weight_units,
        "" if item.armor_base_ac is None else item.armor_base_ac,
        item.armor_dex,
        "" if item.ac_bonus is None else item.ac_bonus,
        format_tags(item.sorted_tags),
        item.description,
        _yes_no(item.retired),
        _yes_no(is_generated(item)),
    ]


def _clean(text):
    return unguard((text or "").strip()).strip()


def _parse_hundredths(text, blank, negative, bad, too_big):
    """Parse a decimal with at most 2 places into hundredths. ``blank`` None means allowed."""
    text = _clean(text)
    if not text:
        if blank is None:
            return None
        raise ValidationError(blank)
    if text.startswith("-"):
        raise ValidationError(negative)
    if not _NUMBER.match(text):
        raise ValidationError(bad)
    amount = int(Decimal(text) * 100)
    if amount > MAX_UNITS:
        raise ValidationError(too_big)
    return amount


def parse_gp(text):
    return _parse_hundredths(
        text,
        "Enter a value in gp, such as 15 or 0.5.",
        "The value cannot be negative.",
        "Enter the value in gp with at most 2 decimals, such as 15 or 0.5.",
        f"The value must be at most {_MAX_TEXT} gp.",
    )


def parse_lb(text):
    return _parse_hundredths(
        text,
        None,
        "The weight cannot be negative.",
        "Enter the weight in lb with at most 2 decimals, such as 2 or 0.25. "
        "Leave it blank if unknown.",
        f"The weight must be at most {_MAX_TEXT} lb.",
    )


def _parse_choice(text, choices, message):
    text = _clean(text)
    if not text:
        return ""
    folded = text.lower()
    for key, label in choices:
        if folded in (key.lower(), label.lower()):
            return key
    raise ValidationError(message.format(text=text))


def parse_rarity(text):
    return _parse_choice(
        text,
        Rarity.choices,
        'Unknown rarity "{text}". Use one such as common, rare or very_rare.',
    )


def parse_magic_type(text):
    return _parse_choice(
        text,
        MagicType.choices,
        'Unknown magic type "{text}". Use one such as potion, weapon or wondrous.',
    )


def parse_base_ac(text):
    text = _clean(text)
    if not text:
        return None
    if not _WHOLE.match(text):
        raise ValidationError(
            "Enter the base AC as a whole number, such as 14. "
            "Leave it blank for an item that is not armor."
        )
    return int(text)


def parse_dex(text):
    try:
        return armor.parse_dex(_clean(text))
    except ValueError:
        raise ValidationError(
            f'Unknown Dexterity rule "{_clean(text)}". Use full, max2 or none.'
        ) from None


def parse_ac_bonus(text):
    text = _clean(text)
    if not text:
        return None
    if not _SIGNED.match(text):
        raise ValidationError("Enter the AC bonus as a whole number, such as 2 or -1.")
    return int(text)


def parse_tags(club, text, item=None):
    """Return the club's tags named in ``text``, sorted by name. Never creates a tag."""
    names = []
    for part in _clean(text).split(";"):
        name = normalize_tag_name(part)
        if name and name not in names:
            names.append(name)
    if not names:
        return []
    by_name = {normalize_tag_name(tag.name): tag for tag in ItemTag.objects.for_club(club)}
    held = set(item.tags.values_list("pk", flat=True)) if item is not None and item.pk else set()
    unknown = [name for name in names if name not in by_name]
    retired = [name for name in names if name in by_name and _is_blocked(by_name[name], held)]
    messages = []
    if unknown:
        messages.append("Unknown tags: " + ", ".join(unknown) + ".")
    if retired:
        messages.append("Retired tags: " + ", ".join(retired) + ".")
    if messages:
        raise ValidationError(messages)
    return sorted((by_name[name] for name in names), key=lambda tag: tag.name.lower())


def _is_blocked(tag, held):
    return tag.retired and tag.pk not in held


def parse_values(club, cells, item=None):
    """Parse the editable cells present in ``cells``. Return ``(values, errors)``."""
    parsers = {
        "value": parse_gp,
        "weight": parse_lb,
        "rarity": parse_rarity,
        "tags": lambda text: parse_tags(club, text, item),
        "armor_base_ac": parse_base_ac,
        "armor_dex": parse_dex,
        "ac_bonus": parse_ac_bonus,
    }
    values, errors = {}, {}
    for field in EDITABLE:
        column = EDITABLE_COLUMNS[field]
        if column not in cells:
            continue
        try:
            values[field] = parsers[field](cells[column])
        except ValidationError as exc:
            errors[field] = " ".join(exc.messages)
    armor_parsed = any(key in values for key in ARMOR_KEYS)
    if armor_parsed and not any(key in errors for key in ARMOR_KEYS):
        merged = {key: _held(item, key) for key in ARMOR_KEYS}
        merged.update({key: values[key] for key in ARMOR_KEYS if key in values})
        errors.update(
            armor.armor_errors(merged["armor_base_ac"], merged["armor_dex"], merged["ac_bonus"])
        )
    return values, errors


def _held(item, key):
    if item is None:
        return "" if key == "armor_dex" else None
    return getattr(item, key)


def _tag_ids(item):
    return tuple(sorted(tag.pk for tag in item.tags.all()))


def current_values(item):
    return {
        "value": item.value_cp,
        "weight": item.weight_hundredth_lb,
        "rarity": item.rarity,
        "tags": _tag_ids(item),
        "armor_base_ac": item.armor_base_ac,
        "armor_dex": item.armor_dex,
        "ac_bonus": item.ac_bonus,
    }


def normalized(values):
    """Turn a ``parse_values`` result into the ``current_values`` shape."""
    result = dict(values)
    if "tags" in result:
        result["tags"] = tuple(sorted(tag.pk for tag in result["tags"]))
    return result


_FIELDS = {
    "value": "value_cp",
    "weight": "weight_hundredth_lb",
    "rarity": "rarity",
    "armor_base_ac": "armor_base_ac",
    "armor_dex": "armor_dex",
    "ac_bonus": "ac_bonus",
}


def apply_values(item, values):
    """Save the given editable values on ``item``. Callers own the transaction."""
    if is_generated(item):
        raise ValidationError(GENERATED_REASON)
    changed = []
    for key, field in _FIELDS.items():
        if key in values:
            setattr(item, field, values[key])
            changed.append(field)
    if changed:
        if note_srd_edit(item):
            changed.append("srd_edited")
        item.save(update_fields=changed)
    if "tags" in values:
        item.tags.set(values["tags"])


def fingerprint(item):
    """Return a short stable hash of the editable fields and the other unit fields."""
    weight = item.weight_hundredth_lb
    parts = [
        item.value_cp,
        item.value_units,
        "" if weight is None else weight,
        item.weight_units,
        item.rarity,
        ",".join(str(pk) for pk in _tag_ids(item)),
        "" if item.armor_base_ac is None else item.armor_base_ac,
        item.armor_dex,
        "" if item.ac_bonus is None else item.ac_bonus,
    ]
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12]
