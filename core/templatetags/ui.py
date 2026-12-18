"""Template filters for the shared look."""

from django import template
from django.db.models import QuerySet

from core.ui import EMPTY_MARK

register = template.Library()


@register.filter
def or_dash(value):
    """Return the value, or the empty mark for None, "" and an empty list or queryset.

    0, 0.0 and False are values and stay.
    """
    if value is None or (isinstance(value, str) and value == ""):
        return EMPTY_MARK
    if isinstance(value, (list, tuple, QuerySet)) and not value:
        return EMPTY_MARK
    return value
