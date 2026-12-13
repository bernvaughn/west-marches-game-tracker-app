"""Utility functions for the newsletter app."""

from datetime import timedelta
from django.conf import settings


def get_release_cutoff() -> timedelta:
    """Get the release cutoff date.

    This is used to determine which sessions are eligible for newsletter reminders.
    Sessions from exactly 2 through 14 days ago are eligible, with the effective end
    of the session being strictly after the cutoff.
    """
    # The release cutoff is defined in the spec as 2 days before the current date
    # We use timezone-aware dates throughout the application
    from django.utils import timezone
    
    now = timezone.now()
    cutoff = now - timedelta(days=2)
    return cutoff