"""Option cards: the options of one deck card, with plain text for a new player."""

import re
from dataclasses import dataclass

from django.utils.text import Truncator

from items import weapons

from . import choices
from .option_lines import MASTERY_LINES, SKILL_LINES

LINE_MAX = 160

# choice_kind -> function(allowed value) -> (group key, group label). Empty for now.
GROUPS = {}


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
    recommended = (feature.recommended_pick or "").strip().casefold()
    group_for = GROUPS.get(feature.choice_kind)
    result = []
    for value in choices.allowed_values(character, feature, slot=slot, build=build):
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
            )
        )
    return result
