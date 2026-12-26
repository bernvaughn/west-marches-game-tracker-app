"""The AC a character would have if they wore an unworn armor or shield."""

from dataclasses import dataclass, replace

from character_build import numbers
from core.formatting import MINUS

from . import unworn, worn


@dataclass(frozen=True)
class AcPreview:
    value: int
    current: int
    delta: int
    hand: bool
    working: str

    @property
    def direction(self):
        return "up" if self.delta > 0 else "down" if self.delta < 0 else ""

    @property
    def delta_text(self):
        if self.delta > 0:
            return f"+{self.delta}"
        return f"{MINUS}{-self.delta}" if self.delta < 0 else ""

    @property
    def sr_text(self):
        if self.delta > 0:
            return f"{self.delta} higher than now"
        if self.delta < 0:
            return f"{-self.delta} lower than now"
        return "same as now"

    @property
    def hand_note(self):
        if not self.hand:
            return ""
        return (
            "Your sheet AC is entered by hand. "
            f"This compares with the worked-out AC, {self.current}."
        )


def _working(number):
    lines = [f"{number.base.label} {number.base.amount}"]
    if number.base.detail:
        lines[0] = f"{number.base.label} {number.base.amount} ({number.base.detail})"
    for line in number.effects:
        if line.counted and isinstance(line.amount, int):
            sign = "+" if line.amount >= 0 else MINUS
            lines.append(f"{line.label} {sign}{abs(line.amount)}")
    return ", ".join(lines)


def _total(character, state):
    return numbers.sheet_numbers(character, worn=state)[("ac", "")]


def ac_previews(character, items):
    """Return ``{item_id: AcPreview}`` for the armor and shields in ``items``."""
    state = worn.worn_state(character)
    hand = not worn.works_out(character, state)
    current = _total(character, state).total
    if current is None:
        return {}
    out = {}
    for item in items:
        if item.armor_base_ac is not None:
            hypo = replace(state, armor=True, armor_item=item)
        elif unworn.is_shield(item):
            hypo = replace(state, shield=True, shield_item=item)
        else:
            continue
        number = _total(character, hypo)
        if number.total is None:
            continue
        out[item.pk] = AcPreview(
            value=number.total,
            current=current,
            delta=number.total - current,
            hand=hand,
            working=_working(number),
        )
    return out
