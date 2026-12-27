"""Find feature text that states a rule no effect carries.

This module is pure: it reads no database. ``find_hints`` reads a description and
the effects saved next to it, and returns one ``Hint`` for each rule the text states
that no effect covers.
"""

import re
from dataclasses import dataclass

from . import effects as effect_rules
from . import rules

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_SKIP = re.compile(
    r"\brag(?:e|es|ing)\b|for 1 minute|for 1 hour|until the end|wild shape"
    r"|as a reaction|while you are in|\bforms?\b",
    re.IGNORECASE,
)
_ABILITY_NAMES = "|".join(sorted(rules.ABILITY_KEYS))
_AC = r"(?:AC|Armor Class)"
_PLUS = r"\s*(?:\+|plus)\s*"
_AC_DEX_ABILITY = re.compile(
    rf"\b{_AC}\s+(?:is|equals)\s+(\d+){_PLUS}your Dexterity modifier{_PLUS}"
    rf"your ({_ABILITY_NAMES}) modifier",
    re.IGNORECASE,
)
_AC_DEX = re.compile(
    rf"\b{_AC}\s+(?:is|equals)\s+(\d+){_PLUS}your Dexterity modifier", re.IGNORECASE
)
_AC_ABILITY = re.compile(
    rf"\b{_AC}\s+(?:is|equals)\s+(\d+){_PLUS}your ({_ABILITY_NAMES}) modifier", re.IGNORECASE
)
_AC_FLAT = re.compile(rf"\b{_AC}\s+(?:is|equals)\s+(\d+)\b(?!\s*(?:\+|plus))", re.IGNORECASE)
_AC_BONUS = re.compile(rf"\+(\d+) bonus to (?:your )?{_AC}", re.IGNORECASE)
_RESISTANCE = re.compile(r"resistance to ([a-z,\s]+?) damage", re.IGNORECASE)
_SPEED = re.compile(r"(?:walking )?speed increases by (\d+) feet", re.IGNORECASE)
_HALF_PROFICIENCY = re.compile(r"\bhalf your proficiency bonus\b", re.IGNORECASE)
_INITIATIVE = re.compile(r"advantage on initiative", re.IGNORECASE)
_MAX_HP = re.compile(r"Hit Point maximum increases by (\d+)", re.IGNORECASE)
_PER_LEVEL = re.compile(r"whenever you gain a level|for each level", re.IGNORECASE)


@dataclass(frozen=True)
class Hint:
    key: str
    text: str
    matched: str
    effect: dict


def _effect(target, amount, value=0, *, key="", ability="", condition="always"):
    item = {
        "target": target,
        "key": key,
        "amount": amount,
        "value": value,
        "ability": ability,
        "condition": condition,
    }
    return effect_rules.normalize([item])[0]


def _ac_condition(sentence):
    lowered = sentence.lower()
    if "light armor" in lowered:
        return "light_or_no_armor_no_shield"
    if "shield" in lowered:
        return "no_armor_no_shield"
    return "no_armor"


def _ac_base_hint(sentence):
    condition = _ac_condition(sentence)
    found = _AC_DEX_ABILITY.search(sentence)
    if found and int(found.group(1)) == 10 and found.group(2).lower() != "dexterity":
        ability = found.group(2).lower()
        return Hint(
            "ac_base",
            f"Your AC without armor is 10 + Dexterity + {ability.capitalize()}.",
            found.group(0),
            _effect("ac_base", "ability_mod", ability=ability, condition=condition),
        )
    found = _AC_DEX.search(sentence)
    if found and not _AC_DEX_ABILITY.search(sentence):
        bonus = int(found.group(1)) - 10
        if 1 <= bonus <= effect_rules.VALUE_MAX:
            return Hint(
                "ac_base",
                f"Your AC without armor is 10 + Dexterity + {bonus}.",
                found.group(0),
                _effect("ac_base", "fixed", bonus, condition=condition),
            )
        return None
    found = _AC_ABILITY.search(sentence)
    if found and found.group(2).lower() != "dexterity":
        base, ability = int(found.group(1)), found.group(2).lower()
        return Hint(
            "ac_base",
            f"Your AC without armor is {base} + {ability.capitalize()}.",
            found.group(0),
            _effect("ac_base", "base_ability", base, ability=ability, condition=condition),
        )
    found = _AC_FLAT.search(sentence)
    if found:
        base = int(found.group(1))
        return Hint(
            "ac_base",
            f"Your AC without armor is {base}.",
            found.group(0),
            _effect("ac_base", "flat_base", base, condition=condition),
        )
    return None


def _sentence_hints(sentence):
    hints = []
    found = _HALF_PROFICIENCY.search(sentence)
    if found and "ability check" in sentence.lower() and "round up" not in sentence.lower():
        hints.append(
            Hint(
                "half_proficiency",
                "The text adds half your Proficiency Bonus to skills you are not proficient in.",
                found.group(0),
                _effect("skill", "half_proficiency", key=effect_rules.ALL_SKILLS),
            )
        )
    ac_base = _ac_base_hint(sentence)
    if ac_base:
        hints.append(ac_base)
    found = _AC_BONUS.search(sentence)
    if found:
        condition = "armor" if "while wearing armor" in sentence.lower() else "always"
        hints.append(
            Hint(
                "ac",
                f"The text gives +{found.group(1)} to AC.",
                found.group(0),
                _effect("ac", "fixed", int(found.group(1)), condition=condition),
            )
        )
    found = _RESISTANCE.search(sentence)
    if found:
        for word in re.split(r",|\band\b|\bor\b", found.group(1).lower()):
            word = word.strip()
            if word in rules.DAMAGE_TYPE_KEYS:
                hints.append(
                    Hint(
                        f"resistance:{word}",
                        f"The text gives resistance to {word} damage.",
                        found.group(0),
                        _effect("resistance", "resistance", key=word),
                    )
                )
    found = _SPEED.search(sentence)
    if found:
        hints.append(
            Hint(
                "speed",
                f"The text raises your speed by {found.group(1)} feet.",
                found.group(0),
                _effect("speed", "fixed", int(found.group(1))),
            )
        )
    found = _INITIATIVE.search(sentence)
    if found:
        hints.append(
            Hint(
                "initiative",
                "The text gives advantage on initiative rolls.",
                found.group(0),
                _effect("initiative", "advantage"),
            )
        )
    found = _MAX_HP.search(sentence)
    if found:
        if _PER_LEVEL.search(sentence):
            hints.append(
                Hint(
                    "max_hp",
                    "The text raises your Hit Point maximum by 1 for each level.",
                    found.group(0),
                    _effect("max_hp", "per_level", 1),
                )
            )
        else:
            hints.append(
                Hint(
                    "max_hp",
                    f"The text raises your Hit Point maximum by {found.group(1)}.",
                    found.group(0),
                    _effect("max_hp", "fixed", int(found.group(1))),
                )
            )
    return hints


def _covered(hint, effects):
    target = hint.effect["target"]
    keyed = bool(hint.effect["key"])
    for effect in effects or []:
        if not isinstance(effect, dict) or effect.get("target") != target:
            continue
        if hint.key == "half_proficiency" and effect.get("amount") != hint.effect["amount"]:
            continue
        if not keyed or effect.get("key") == hint.effect["key"]:
            return True
    return False


def find_hints(description, effects, *, source_kind, dismissed=()):
    """Return a hint for each rule the text states that no effect carries."""
    dismissed = set(dismissed or ())
    result = []
    seen = set()
    for sentence in _SENTENCE_SPLIT.split(description or ""):
        if not sentence.strip() or _SKIP.search(sentence):
            continue
        for hint in _sentence_hints(sentence):
            if hint.key in dismissed or hint.key in seen or _covered(hint, effects):
                continue
            if effect_rules.effect_errors([hint.effect], source_kind=source_kind):
                continue
            seen.add(hint.key)
            result.append(hint)
    return result
