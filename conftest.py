"""Conftest for the newsletter app tests."""

import pytest

from django.conf import settings
from django.test import Client


@pytest.fixture(autouse=True)
def setup_django():
    """Setup Django before tests run."""
    if not settings.configured:
        import django

        django.setup()


@pytest.fixture
def client():
    """Django test client."""
    return Client()


@pytest.fixture
def issue(nl_session):
    """Create a draft newsletter issue for testing."""
    from newsletter.access import get_or_create_draft
    from play_sessions.models import PlaySession

    # Get or create a session
    session = PlaySession.objects.get(pk=nl_session.pk)

    # Create a draft issue
    issue, _ = get_or_create_draft(session, "post")
    return issue
