"""Dashboard hooks for newsletter feature."""

from .providers import NewsletterDashboardProvider


def register():
    """Register dashboard hooks."""
    provider = NewsletterDashboardProvider()
    provider.register()
