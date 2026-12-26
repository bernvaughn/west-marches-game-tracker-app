"""The AC base: by hand, or the best base worked out from what the character wears."""

from contextvars import ContextVar
from dataclasses import dataclass

from django.core.exceptions import ObjectDoesNotExist

from character_build import numbers
from core import request_memo
from core.formatting import MINUS
from items import armor
from player_characters.models import ABILITIES

from . import worn
from .models import CharacterAc

_COLLECT = ContextVar("character_ac_collect", default=None)
_ABBR = {key: abbr.title() for key, abbr, _label in ABILITIES}
_NEEDS = {
    "armor": "Needs worn armor",
    "no_armor": "Needs no armor",
    "no_shield": "Needs no shield",
    "no_armor_no_shield": "Needs no armor and no shield",
    "light_or_no_armor_no_shield": "Needs light or no armor and no shield",
}
NO_ARMOR = "No armor"


@dataclass(frozen=True)
class Candidate:
    """One way to get the AC base. ``note`` says why it is not used."""

    label: str
    value: object
    detail: str
    used: bool = False
    note: str = ""


def _term(amount, name):
    sign = "+" if amount >= 0 else MINUS
    return f" {sign} {abs(amount)} {name}".rstrip()


def _armor_candidate(item, dex):
    rule = item.armor_dex
    mod = armor.dex_value(rule, dex)
    base = item.armor_base_ac
    if mod is None:
        return Candidate(item.name, None, f"{base} + Dex")
    if rule == "none":
        return Candidate(item.name, base, str(base))
    cap = " (max 2)" if rule == "max2" else ""
    return Candidate(item.name, base + mod, f"{base}{_term(mod, 'Dex')}{cap}")


def _unarmored(dex):
    if dex is None:
        return Candidate(NO_ARMOR, None, "10 + Dex")
    return Candidate(NO_ARMOR, 10 + dex, f"10{_term(dex, 'Dex')}")


def _formula(entry, dex):
    effect = entry.effect
    if effect["amount"] == "flat_base":
        return Candidate(entry.label, entry.amount, str(entry.amount))
    if effect["amount"] == "base_ability":
        name = _ABBR.get(effect.get("ability"), "")
        base = effect["value"]
        if entry.amount is None:
            return Candidate(entry.label, None, f"{base} + {name}")
        return Candidate(entry.label, entry.amount, f"{base}{_term(entry.amount - base, name)}")
    if effect["amount"] == "ability_mod":
        name = _ABBR.get(effect.get("ability"), "")
    else:
        name = ""
    if dex is None or entry.amount is None:
        return Candidate(entry.label, None, "10 + Dex" + (f" + {name}" if name else ""))
    detail = f"10{_term(dex, 'Dex')}{_term(entry.amount, name)}"
    return Candidate(entry.label, 10 + dex + entry.amount, detail)


def _gather(ctx):
    """Return every candidate, in order, with the condition notes set."""
    dex = ctx.modifiers.get("dexterity")
    state = ctx.worn
    found = []
    if state.armor_item is not None:
        found.append((_armor_candidate(state.armor_item, dex), None))
    unarmored = _unarmored(dex)
    found.append((unarmored, "Wearing armor" if state.armor else None))
    for entry in ctx.entries("ac_base"):
        found.append((_formula(entry, dex), None if entry.holds else _NEEDS[entry.condition]))
    return found


def _choose(found):
    """Return the candidates with ``used`` and ``note`` set, and the winner."""
    eligible = [c for c, blocked in found if blocked is None]
    best = None
    for candidate in eligible:
        if candidate.value is not None and (best is None or candidate.value > best.value):
            best = candidate
    if best is None and eligible:
        best = eligible[0]
    result = []
    for candidate, blocked in found:
        if candidate is best:
            result.append(Candidate(*_fields(candidate), used=True))
        elif blocked is not None:
            result.append(Candidate(*_fields(candidate), note=blocked))
        elif candidate.value is None:
            result.append(Candidate(*_fields(candidate), note="Needs a Dexterity score"))
        else:
            result.append(Candidate(*_fields(candidate), note=f"Lower than {best.label}"))
    return result, best


def _fields(candidate):
    return candidate.label, candidate.value, candidate.detail


def _lines(state):
    lines = []
    shield = state.shield_item
    if shield is not None and shield.ac_bonus is not None:
        lines.append(numbers.Line(shield.name, shield.ac_bonus, "Shield", True, shield))
    for item in state.bonuses:
        if item.ac_bonus is not None:
            lines.append(numbers.Line(item.name, item.ac_bonus, "Worn bonus", True, item))
    item = state.armor_item
    if item is not None and item.ac_bonus is not None:
        lines.append(numbers.Line(item.name, item.ac_bonus, "Magic bonus", True, item))
    return tuple(lines)


def base(ctx, key):
    """Return the hand base, or the best worked base when the worn state is known."""
    if ctx.worn is None:
        return numbers.Base(
            value=ctx.character.armor_class, label=numbers.BY_HAND, kind=numbers.HAND
        )
    candidates, best = _choose(_gather(ctx))
    collected = _COLLECT.get()
    if collected is not None:
        collected.extend(candidates)
    return numbers.Base(
        value=None if best is None else best.value,
        label=NO_ARMOR if best is None else best.label,
        kind=numbers.COMPUTED,
        detail="" if best is None else best.detail,
        lines=_lines(ctx.worn),
    )


def _worked(character):
    """Return True in worked mode. Costs one query, then none: a memo or the instance holds it."""
    if getattr(character, "pk", None) is None:
        return False
    if request_memo.is_active():
        return worn.worn_state(character).method == CharacterAc.Method.WORKED
    try:
        return character.ac_method.method == CharacterAc.Method.WORKED
    except ObjectDoesNotExist:
        return False


def worn_loader(character, state):
    """Return the worn state in worked mode, else None. Hand mode costs one cached query."""
    blank = getattr(character, "pk", None) is not None and character.armor_class is None
    return worn.loader(character, state) if blank or _worked(character) else None


def candidates(character):
    """Return every base candidate, each marked used or with the reason it is not."""
    found = []
    token = _COLLECT.set(found)
    try:
        numbers.sheet_numbers(character, worn=worn.worn_state(character))
    finally:
        _COLLECT.reset(token)
    return found


def with_and_without_shield(character):
    """Return (with, without) AC totals, or None when no held item is marked as a shield."""
    state = worn.worn_state(character)
    if not worn.works_out(character, state) or not state.shield:
        return None
    with_shield = numbers.sheet_numbers(character)[("ac", "")].total
    without = numbers.sheet_numbers(character, worn=state.without_shield())[("ac", "")].total
    return with_shield, without
