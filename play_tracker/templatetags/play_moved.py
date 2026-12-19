from django import template

from play_tracker import moved

register = template.Library()


@register.simple_tag
def play_moved(copy, can_track):
    """Return the lines for the sheet-moved warning; skip the reader when nobody sees it."""
    if not can_track or copy.deleted_at is not None:
        return []
    return moved.changes(copy)
