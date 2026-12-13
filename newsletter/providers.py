"""Dashboard provider for the newsletter reminder (U308, U311)."""

from datetime import timedelta

from django.db.models import OuterRef
from django.db.models.expressions import Exists
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import BaseDashboardProvider
from newsletter.access import can_manage, newsletter_available, release_cutoff
from newsletter.models import NewsletterIssue
from play_sessions.last_session import ended_sessions

# Reminder window: a session that ended 2 to 14 days ago, boundaries inclusive.
MIN_AGE = timedelta(days=2)
MAX_AGE = timedelta(days=14)

_REQUEST_CACHE_ATTR = "_newsletter_reminder_session"


def latest_eligible_session(club, now=None):
    """Return the most recent session that still needs a post issue, or None.

    A session is eligible when it ended 2 to 14 days before ``now`` (both
    boundaries inclusive), is not cancelled, has an effective end strictly
    after ``release_cutoff()``, and has no published post issue. The effective
    end is ``ends_at``, falling back to ``starts_at`` when it is null.
    """
    if now is None:
        now = timezone.now()
    published_post = NewsletterIssue.objects.filter(
        session=OuterRef("pk"),
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.PUBLISHED,
    )
    return (
        ended_sessions(club, now - MIN_AGE)
        .annotate(effective_end=Coalesce("ends_at", "starts_at"))
        .filter(
            effective_end__gte=now - MAX_AGE,
            effective_end__gt=release_cutoff(),
        )
        .exclude(Exists(published_post))
        .order_by("-effective_end", "-id")
        .first()
    )


def reminder_for_request(request, club):
    """Return the eligible session for this request, looking it up once."""
    if not hasattr(request, _REQUEST_CACHE_ATTR):
        setattr(request, _REQUEST_CACHE_ATTR, latest_eligible_session(club))
    return getattr(request, _REQUEST_CACHE_ATTR)


class NewsletterDashboardProvider(BaseDashboardProvider):
    """Dashboard card reminding managers to publish the post-session issue."""

    key = "newsletter"
    order = 9
    template = "newsletter/_dashboard_reminder.html"

    def should_show(self, request, club, character, membership) -> bool:
        if not newsletter_available(club):
            return False
        if not can_manage(request.user, club):
            return False
        # Always show for managers so the partial endpoint returns 200
        # even when no eligible session, allowing HTMX refresh.
        return True

    def get_context(self, request, club, character, membership) -> dict:
        session = reminder_for_request(request, club)
        if session is None:
            return {"session": None}
        return {
            "session": {
                "title": session.title,
                "effective_end": session.ends_at or session.starts_at,
                "edit_url": reverse(
                    "newsletter:post_edit",
                    kwargs={"club_slug": club.slug, "session_pk": session.pk},
                ),
            }
        }
