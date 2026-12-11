"""Template filters for character life state."""

from django import template

from player_characters.life import act_block_reason, buy_block_reason, inventory_lock_url

register = template.Library()


@register.filter(name="buy_block_reason")
def buy_block_reason_filter(character):
    """Return the buy block reason text, or empty string for None character."""
    if character is None:
        return ""
    return buy_block_reason(character)


@register.filter(name="act_block_reason")
def act_block_reason_filter(character):
    """Return the act block reason text, or empty string for None character."""
    if character is None:
        return ""
    return act_block_reason(character)


@register.filter(name="inventory_lock_url")
def inventory_lock_url_filter(character):
    """Return the next open starting-items step URL, or empty string for None/unlocked."""
    if character is None:
        return ""
    return inventory_lock_url(character)


@register.filter
def is_dead(character):
    """Return True if the character is dead, False for None or living."""
    if character is None:
        return False
    return character.is_dead
