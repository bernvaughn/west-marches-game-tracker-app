from django import template
from django.urls import reverse

from ..starting_level_notice import notice_state

register = template.Library()


@register.inclusion_tag("accounts/_starting_level_notice.html", takes_context=True)
def starting_level_notice(context):
    """Show a one-time starting-level prompt to a club admin when most characters are above it."""
    request = context.get("request")
    membership = getattr(request, "membership", None)
    if membership is None or not membership.is_club_admin:
        return {"show": False}
    club = request.club
    if club.starting_level_notice_done_at:
        return {"show": False}
    state = notice_state(club)
    if state is None:
        return {"show": False}
    return {
        "show": True,
        "club": club,
        "typical": state["typical"],
        "next": request.get_full_path(),
        "settings_url": reverse("accounts:club_settings", args=[club.slug]) + "#starting-level",
        "csrf_token": context.get("csrf_token"),
    }
