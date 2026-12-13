"""Hooks for the newsletter dashboard reminder (U308, U311)."""

from django.urls import reverse

from accounts import approvals
from accounts.dashboard_providers import register_provider
from newsletter.access import can_manage, newsletter_available

from .providers import NewsletterDashboardProvider, reminder_for_request


def pending_newsletter_reminder(request):
    """Club-home "Waiting for you" entry pointing at the post editor."""
    club = getattr(request, "club", None)
    if club is None:
        return None
    match = getattr(request, "resolver_match", None)
    if match is None or match.url_name != "club_home":
        return None
    if not newsletter_available(club) or not can_manage(request.user, club):
        return None
    session = reminder_for_request(request, club)
    if session is None:
        return None
    url = reverse(
        "newsletter:post_edit",
        kwargs={"club_slug": club.slug, "session_pk": session.pk},
    )
    return ("Newsletter due", 1, url)


def register():
    """Register the dashboard provider and the club-home waiting entry."""
    register_provider(NewsletterDashboardProvider())
    approvals.register(pending_newsletter_reminder, feature="newsletter")
