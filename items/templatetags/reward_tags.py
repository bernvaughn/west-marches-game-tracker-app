"""Template filter that maps an item rarity to a reward card tier."""

from django import template

from items.rarity import Rarity

register = template.Library()

_TIERS = {
    Rarity.RARE.value: "glow",
    Rarity.VERY_RARE.value: "glow",
    Rarity.LEGENDARY.value: "big",
}


@register.filter
def reward_tier(rarity):
    """Return "plain", "glow" or "big" for a rarity value or an object with ``rarity``."""
    value = getattr(rarity, "rarity", rarity)
    return _TIERS.get(str(value) if value else "", "plain")
