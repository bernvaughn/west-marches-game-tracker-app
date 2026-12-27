"""Template helpers for the play copy circles."""

from django import template

from character_options.feature_numbers import pool_amount
from play_tracker import actions
from player_characters.access import owns_character

register = template.Library()


def circle_name(box):
    """The name a circle label starts with, by kind of box."""
    if box.kind == "spell_slot":
        return f"{box.label.replace(' level', '-level')} slot"
    if box.kind == "pact_slot":
        return "Pact Magic slot"
    if box.kind == "hit_dice":
        return f"{box.label} hit die"
    if box.kind == "feature_use":
        return f"{box.label} use"
    return box.label


def trade_name(use, cost, *, summary=False):
    """Describe a payer in the select or in the trade summary."""
    if cost.kind == "feature_use":
        amount = pool_amount(cost.resource, actions.cost_amount(use))
        return f"{amount} from {cost.label}" if summary else f"{amount} ({cost.label})"
    name = circle_name(cost)
    return f"a {name}" if summary else name


@register.simple_tag
def pc_death_note(state):
    return actions.death_note(state)


@register.simple_tag
def pc_name(box):
    return circle_name(box)


@register.simple_tag
def pc_circles(box, state):
    spent = int((state.get("spent") or {}).get(box.key, 0))
    name = circle_name(box)
    return [
        {
            "n": n,
            "spent": n <= spent,
            "label": f"{name} {n} of {box.count}, {'spent' if n <= spent else 'ready'}",
        }
        for n in range(1, box.count + 1)
    ]


@register.simple_tag
def pc_trade(box, boxes, state):
    """The boxes that may pay to restore a use of ``box``, each with whether it can pay now."""
    return [
        {
            "key": c.key,
            "name": trade_name(box, c),
            "amount": actions.cost_amount(box),
            "count": c.count,
            "can_pay": actions.can_pay(box, c, state),
        }
        for c in actions.candidates(boxes, box)
    ]


@register.simple_tag
def pc_death(state, which):
    marked = int((state.get("death") or {}).get(which, 0))
    return [
        {
            "n": n,
            "spent": n <= marked,
            "label": f"Death save {which} {n} of 3, {'marked' if n <= marked else 'not marked'}",
        }
        for n in range(1, 4)
    ]


@register.filter
def owns(user, character):
    return owns_character(user, character)


GROUP_TITLES = {
    "hit_dice": "Hit dice",
    "spell_slots": "Spell slots",
    "pact": "Pact Magic",
    "features": "Feature uses",
    "items": "Items",
}


@register.filter
def group_title(group):
    return GROUP_TITLES.get(group, group.replace("_", " ").title())


@register.filter
def get_item(mapping, key):
    return mapping.get(key)


@register.filter
def pc_any_spent(circles):
    return any(c["spent"] for c in circles)


@register.filter
def pc_any_payer(options):
    return any(o["can_pay"] for o in options)
