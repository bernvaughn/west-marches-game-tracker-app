"""Template tags for the AC badge and the "Apply to AC" menu item."""

from django import template

from character_build import adjustments
from core import request_memo
from items import armor

from ..worn import worn_state

register = template.Library()

_BADGES = {"armor": "Worn", "shield": "Shield", "bonus": "AC bonus"}


def _roles(character):
    def compute():
        state = worn_state(character)
        return {m.item_id: m.role for m in state.marks if state.is_held(m.item_id)}

    return request_memo.memo(("worn_roles", character.pk), compute)


@register.simple_tag(takes_context=True)
def ac_row(context, character, item):
    """Return ``badge`` text and ``can_apply`` for one inventory row."""
    role = _roles(character).get(item.pk)
    can_apply = bool(armor.roles_for(item)) and adjustments.can_adjust(
        context["request"].user, character
    )
    return {"badge": _BADGES.get(role, ""), "can_apply": can_apply}
