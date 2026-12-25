import datetime

from django import template
from django.utils.formats import date_format

from play_sessions.core import to_club_local

register = template.Library()


@register.filter
def club_date(value, club):
    """Return the date of a stored time in the club's time zone.

    Returns a date, so a following ``|date`` filter keeps the club's day.
    """
    if value in (None, ""):
        return ""
    if not club or not isinstance(value, datetime.datetime) or value.tzinfo is None:
        return value
    return to_club_local(club, value).date()


@register.filter
def club_datetime(value, club):
    """Return a stored time as text in the club's time zone."""
    if value in (None, ""):
        return ""
    if not club or not isinstance(value, datetime.datetime) or value.tzinfo is None:
        return value
    return date_format(to_club_local(club, value), "DATETIME_FORMAT")
