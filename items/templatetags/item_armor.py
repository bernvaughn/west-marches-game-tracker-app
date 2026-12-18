"""Template filter for armor data on an item."""

from django import template

from items import armor

register = template.Library()


@register.filter
def armor_text(item):
    return armor.describe(item)
