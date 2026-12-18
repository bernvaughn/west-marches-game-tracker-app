from django import template
from django.urls import reverse

from .. import invites
from ..permissions import is_club_admin

register = template.Library()


@register.simple_tag(takes_context=True)
def waiting_to_join_entry(context):
    """The People header entry for the join queue. Empty unless the user is a club admin."""
    request = context.get("request")
    club = context.get("club")
    if request is None or club is None or not is_club_admin(request.user, club):
        return []
    count = invites.pending_for_club(club).count()
    label = f"Waiting to join ({count})" if count else "Waiting to join"
    return [{"url": reverse("invites:requests", args=[club.slug]), "label": label}]
