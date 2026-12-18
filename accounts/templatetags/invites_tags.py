from django import template
from django.urls import reverse

from .. import invites
from ..permissions import is_club_admin

register = template.Library()


def _waiting_count(club):
    return invites.pending_for_club(club).count()


@register.simple_tag(takes_context=True)
def waiting_to_join_entry(context):
    """The People header entry for the join queue. Empty unless the user is a club admin."""
    request = context.get("request")
    club = context.get("club")
    if request is None or club is None or not is_club_admin(request.user, club):
        return []
    count = _waiting_count(club)
    label = f"Waiting to join ({count})" if count else "Waiting to join"
    return [{"url": reverse("invites:requests", args=[club.slug]), "label": label}]


@register.simple_tag(takes_context=True)
def invites_tabs(context, active):
    """Tabs for the Invites page: "email", "links" or "waiting". Empty unless a club admin."""
    request = context.get("request")
    club = context.get("club")
    if request is None or club is None or not is_club_admin(request.user, club):
        return []
    tabs = [
        {
            "label": "Add by email",
            "url": reverse("accounts:whitelist", args=[club.slug]),
            "active": active == "email",
        }
    ]
    if invites.links_enabled() or active == "links":
        tabs.append(
            {
                "label": "Links",
                "url": reverse("invites:links", args=[club.slug]),
                "active": active == "links",
            }
        )
    tabs.append(
        {
            "label": "Waiting",
            "url": reverse("invites:requests", args=[club.slug]),
            "active": active == "waiting",
            "count": _waiting_count(club),
        }
    )
    return tabs
