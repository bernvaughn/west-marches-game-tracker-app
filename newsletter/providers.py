"""Provider classes for the newsletter dashboard hooks."""

from datetime import timedelta

from django.db.models import F, Q
from django.db.models.expressions import Exists
from django.db.models.functions import Coalesce
from django.utils import timezone

from newsletter.access import newsletter_available, release_cutoff
from newsletter.models import NewsletterIssue
from play_sessions.last_session import ended_sessions


class BaseDashboardProvider:
    """Base class for dashboard providers."""

    key: str
    order: int
    template: str

    def get_context(self, request, club, character, membership) -> dict:
        raise NotImplementedError

    def should_show(self, request, club, character, membership) -> bool:
        raise NotImplementedError

    def register(self):
        """Register this provider with the dashboard system."""
        from accounts.dashboard_providers import register_provider

        register_provider(self)


class NewsletterDashboardProvider(BaseDashboardProvider):
    """Dashboard provider that shows a reminder for the latest eligible session."""

    key = "newsletter"
    order = 9
    template = "newsletter/_dashboard_newsletter_reminder.html"

    def get_context(self, request, club, character, membership) -> dict:
        """Return context for this provider's template."""
        # Get the latest ended session (at least 2 days ago)
        now = timezone.now()
        two_days_ago = now - timedelta(days=2)
        sessions = ended_sessions(club, two_days_ago)

        # Filter to sessions with effective end after release_cutoff()
        # Use Coalesce(ends_at, starts_at) as effective end

        # Get sessions that meet all criteria
        eligible_sessions = (
            sessions.filter(cancelled=False)
            .annotate(effective_end=Coalesce(F("ends_at"), F("starts_at")))
            .filter(
                Q(effective_end__gt=release_cutoff())
                &
                # Exclude sessions with a published post issue
                ~Exists(
                    NewsletterIssue.objects.filter(
                        session=F("pk"),
                        kind=NewsletterIssue.Kind.POST,
                        status=NewsletterIssue.Status.PUBLISHED,
                    )
                )
            )
            .order_by("-effective_end", "-id")[:1]
        )

        # Get the first eligible session (or None)
        latest_eligible = eligible_sessions.first()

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

    def should_show(self, request, club, character, membership) -> bool:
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
