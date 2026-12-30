"""Option cards: the options of one deck card, with plain text for a new player."""

import re
from dataclasses import dataclass

from django.utils.text import Truncator

from character_options import rules
from items import weapons

from . import choices
from .option_lines import MASTERY_LINES, SKILL_LINES

LINE_MAX = 160

_ABILITY_LABELS = {key: label for key, _short, label in rules.ABILITIES}
_SKILL_ABILITY = {key: ability for key, _label, ability in rules.SKILLS}
_FEAT_LABELS = dict(rules.FEAT_CATEGORIES)


def _mastery_group(value):
    if value.value.weapon_category.startswith("simple_"):
        return "simple", "Simple"
    return "martial", "Martial"


def _feat_group(value):
    key = value.value.category
    return key, _FEAT_LABELS.get(key, key)


def _skill_group(value):
    ability = _SKILL_ABILITY.get(value.key)
    return ability, _ABILITY_LABELS.get(ability, "Other")


def _skill_tool_group(value):
    if value.key in rules.SKILL_KEYS:
        return "skills", "Skills"
    return "tools", "Tools"


# choice_kind -> function(allowed value) -> (group key, group label).
# tool, subclass and option have no entry: they show as one list.
GROUPS = {
    "mastery": _mastery_group,
    "feat": _feat_group,
    "skill": _skill_group,
    "expertise": _skill_group,
    "skill_tool": _skill_tool_group,
}

# choice_kind -> group keys in display order. The allowed values do not come in group order.
_ABILITY_ORDER = [key for key, _short, _label in rules.ABILITIES]
GROUP_ORDER = {
    "mastery": ["simple", "martial"],
    "feat": [key for key, _label in rules.FEAT_CATEGORIES],
    "skill": _ABILITY_ORDER,
    "expertise": _ABILITY_ORDER,
    "skill_tool": ["skills", "tools"],
}


@dataclass(frozen=True)
class OptionCard:
    key: str
    name: str
    plain_line: str
    rule_label: str
    good_first_pick: bool
    is_srd: bool
    group: object
    description: str
    srd_edited: bool = False


def first_sentence(text):
    """Return the first sentence of the text, at most 160 characters."""
    text = " ".join((text or "").split())
    match = re.search(r"[.!?](?=\s|$)", text)
    if match:
        text = text[: match.end()]
    if len(text) > LINE_MAX:
        text = Truncator(text).chars(LINE_MAX)
    return text


def card_options(character, card, build=None):
    """Return one OptionCard for each allowed value, in the order of allowed_values."""
    feature = card.feature
    slot = card.open_slots[0].slot if card.open_slots else None
    allowed = choices.allowed_values(character, feature, slot=slot, build=build)
    return allowed_cards(feature, allowed)


def allowed_cards(feature, allowed):
    """Return one OptionCard for each AllowedValue, in order."""
    recommended = (feature.recommended_pick or "").strip().casefold()
    group_for = GROUPS.get(feature.choice_kind)
    result = []
    for value in allowed:
        row = value.value
        description, line, label = "", "", ""
        if isinstance(row, str):
            name = value.label
            if feature.choice_kind in ("skill", "expertise") or row in SKILL_LINES:
                line, label = SKILL_LINES.get(row, ("", ""))
        elif hasattr(row, "mastery"):
            name = row.name
            line, label = MASTERY_LINES.get(row.mastery, ("", ""))
            label = label or dict(weapons.MASTERIES).get(row.mastery, row.mastery)
        else:
            name = row.name
            description = row.description
            line = row.plain_line or first_sentence(row.description)
            label = row.rule_label
        result.append(
            OptionCard(
                key=value.key,
                name=name,
                plain_line=line,
                rule_label=label,
                good_first_pick=bool(getattr(row, "good_first_pick", False))
                or (bool(recommended) and recommended == name.casefold()),
                is_srd=bool(getattr(row, "is_srd", False)),
                group=group_for(value) if group_for else None,
                description=description,
                srd_edited=bool(getattr(row, "srd_edited", False)),
            )
        )
    return result


def group_options(kind, options):
    """Return [(key, label, [OptionCard, ...])] for the non-empty groups, in GROUP_ORDER.

    A kind with no groups gives an empty list. The option order is kept inside a group.
    """
    order = GROUP_ORDER.get(kind)
    if not order:
        return []
    found = {}
    for option in options:
        if option.group is None:
            continue
        key, label = option.group
        found.setdefault(key, (label, []))[1].append(option)
    keys = [k for k in order if k in found] + [k for k in found if k not in order]
    return [(k, found[k][0], found[k][1]) for k in keys]
