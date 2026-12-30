"""Template filters and tags for character life state and the inventory lock."""

from django import template
from django.utils.html import format_html

from player_characters.life import (
    act_block_reason,
    buy_block_reason,
    inventory_lock_reason,
    inventory_lock_url,
)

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
def can_adjust_xp(character, user):
    from player_characters.xp_adjust import can_adjust_xp as rule

    return rule(user, character)


@register.filter
def is_dead(character):
    """Return True if the character is dead, False for None or living."""
    if character is None:
        return False
    return character.is_dead


@register.simple_tag
def lock_link(character, reason):
    """Render a claim link when the reason matches the inventory lock reason.

    Only renders when ``reason`` is non-empty and equals
    ``inventory_lock_reason(character)``, so a dead or archived character never
    shows a claim link. Works for both buy and sell block reasons.
    """
    if not character or not reason:
        return ""
    if reason != inventory_lock_reason(character):
        return ""
    url = inventory_lock_url(character)
    if not url:
        return ""
    return format_html(' <a class="wm-lock-link" href="{}">Claim your starting items</a>', url)


@register.filter
def lock_url(tags):
    """Extract the claim URL from message tags containing ``wm-lock-url:``.

    Django message tags are space-separated; the extra tag is
    ``wm-lock-url:<url>``. Returns the URL or empty string.
    """
    for tag in tags.split():
        if tag.startswith("wm-lock-url:"):
            return tag[len("wm-lock-url:") :]
    return ""
