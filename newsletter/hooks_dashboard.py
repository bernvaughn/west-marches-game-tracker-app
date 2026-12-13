"""Dashboard hooks: no-op until the dashboard slice builds."""

from datetime import timedelta
from django.db.models import Coalesce, Exists, F
from django.utils import timezone

from play_sessions.core import to_club_local
from play_sessions.last_session import ended_sessions, latest_ended_session
from newsletter.access import newsletter_available, release_cutoff
from .providers import NewsletterDashboardProvider


def register():
    """Register dashboard hooks."""
    from .providers import NewsletterDashboardProvider

    provider = NewsletterDashboardProvider()
    provider.register()


class NewsletterDashboardProvider(BaseDashboardProvider):
    """Dashboard provider that shows a reminder for the latest eligible session.

    Shows a reminder for the latest session that:
    - Ended at least 2 days ago (using ended_sessions with now - 2 days)
    - Has an effective end after release_cutoff()
    - Is not cancelled
    - Has no published post issue (using Exists subquery)
    - Is the first result when ordered by descending effective end and primary key
    - Is only shown when newsletter and sessions features are enabled for the club
    - Is restricted to club-home destination for managers without a selected character
    """

    key = "newsletter"
    order = 9  # Adjust as needed, placed after last_session (order 8)
    template = "newsletter/_dashboard_newsletter_reminder.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        """Return context for this provider's template."""
        # Get the latest ended session (at least 2 days ago)
        now = timezone.now()
        two_days_ago = now - timedelta(days=2)
        sessions = ended_sessions(club, two_days_ago)

        # Filter to sessions with effective end after release_cutoff()
        # Use Coalesce(ends_at, starts_at) as effective end
        from django.db.models import F

        # Get sessions that meet all criteria
        eligible_sessions = sessions.filter(
            cancelled=False
        ).annotate(
            effective_end=Coalesce(F("ends_at"), F("starts_at"))
        ).filter(
            effective_end__gt=release_cutoff(),
            # Exclude sessions with a published post issue
            ~Exists(
                NewsletterIssue.objects.filter(
                    session=F("pk"),
                    kind=NewsletterIssue.Kind.POST,
                    status=NewsletterIssue.Status.PUBLISHED
                )
            )
        ).order_by("-effective_end", "-id")[:1]

        # Get the first eligible session (or None)
        latest_eligible = sessions.first() if eligible_sessions else None

        # Check if newsletter is available for this club
        if not newsletter_available(club):
            return {}

        # Check if character is selected (for club-home restriction)
        if not character:
            # Check if user is a manager (GM or club admin)
            from accounts.permissions import is_club_admin, is_game_master

            is_manager = is_club_admin(request.user, club) or is_game_master(request.user, club)
            if not is_manager:
                # Not a manager, so this provider should not show
                return {}

        # Get the session details
        if latest_eligible:
            session_data = latest_eligible.get_data()
        else:
            session_data = None

        return {
            "session": session_data,
        }

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        """Whether to render this provider for the current user."""
        # Check if newsletter feature is enabled for the club
        if not newsletter_available(club):
            return False

        # Check if sessions feature is enabled for the club
        from accounts.features import feature_enabled
        if not feature_enabled(club, "sessions"):
            return False

        # Check if user is a manager (GM or club admin) - this provider is for managers
        from accounts.permissions import is_club_admin, is_game_master
        if not (is_club_admin(request.user, club) or is_game_master(request.user, club)):
            return False

        # Check if user has a selected character (for club-home restriction)
        if not character:
            # User doesn't have a selected character, so this provider is for club-home
            # which is for managers without a selected character
            # We already checked that user is a manager above, so this should show
            return True

        # If we get here, all conditions are met
        return True