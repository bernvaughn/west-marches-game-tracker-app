from django import template
from django.urls import reverse

register = template.Library()


@register.inclusion_tag("accounts/_timezone_notice.html", takes_context=True)
def timezone_notice(context):
    """Show a one-time zone check to a club admin who has not answered it."""
    request = context.get("request")
    membership = getattr(request, "membership", None)
    if membership is None or not membership.is_club_admin or membership.timezone_notice_done_at:
        return {"show": False}
    club = request.club
    return {
        "show": True,
        "club": club,
        "next": request.get_full_path(),
        "settings_url": reverse("accounts:club_settings", args=[club.slug]),
        "csrf_token": context.get("csrf_token"),
    }
