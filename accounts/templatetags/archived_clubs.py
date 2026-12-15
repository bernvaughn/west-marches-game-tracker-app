from django import template
from django.utils import timezone

from ..models import Club
from ..views.club_archive import can_manage_archive as _can_manage_archive

register = template.Library()


@register.filter
def can_manage_archive(club, user):
    return _can_manage_archive(user, club)


@register.inclusion_tag("accounts/clubs/_archived_clubs.html", takes_context=True)
def archived_clubs_section(context):
    user = context["request"].user
    if not user.is_authenticated:
        return {"archived": [], "request": context["request"]}
    clubs = Club.objects.filter(archived_at__isnull=False)
    if not user.is_superuser:
        clubs = clubs.filter(owner=user)
    now = timezone.now()
    rows = [{"club": c, "delete_on": c.delete_on, "can_restore": now < c.delete_on} for c in clubs]
    return {"archived": rows, "request": context["request"]}
