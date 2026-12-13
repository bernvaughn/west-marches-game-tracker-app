"""Custom template tags for pets."""

from django import template

register = template.Library()


@register.filter
def dictgetkey(d, key):
    """Return the value for a key from a dictionary."""
    if isinstance(d, dict):
        return d.get(key)
    return None


@register.filter
def dictsort(d):
    """Return a sorted list of keys from a dictionary."""
    if isinstance(d, dict):
        return sorted(d.keys())
    return []
