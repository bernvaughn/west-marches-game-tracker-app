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
def nl_club():
    """Create a test club."""
    from accounts.models import Club

    return Club.objects.create(
        name="Test Club",
        slug="test-club",
    )


@pytest.fixture
def nl_gm(nl_club):
    """Create a test GM user and membership."""
    from accounts.models import Membership, User

    user = User.objects.create_user(
        email="gm@example.com",
        password="pw",
        display_name="Test GM",
    )
    membership = Membership.objects.create(
        user=user,
        club=nl_club,
        is_game_master=True,
        is_club_admin=True,
    )
    return membership


@pytest.fixture
def nl_member(nl_club):
    """Create a test member user and membership."""
    from accounts.models import Membership, User

    user = User.objects.create_user(
        email="member@example.com",
        password="pw",
        display_name="Test Member",
    )
    membership = Membership.objects.create(
        user=user,
        club=nl_club,
        is_game_master=False,
        is_club_admin=False,
    )
    return membership


@pytest.fixture
def nl_session(nl_club):
    """Create a test play session."""
    from datetime import timedelta

    from django.utils import timezone

    from play_sessions.models import PlaySession

    session = PlaySession.objects.create(
        club=nl_club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
        ends_at=timezone.now() + timedelta(days=1, hours=4),
    )
    return session


@pytest.fixture
def nl_draft(nl_session, nl_gm):
    """A draft post issue created via get_or_create_draft."""
    from newsletter.access import get_or_create_draft

    issue, _created = get_or_create_draft(nl_session, "post")
    return issue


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


@pytest.fixture
def set_release_cutoff():
    """Set the newsletter_reminders_since JobRun row to a given datetime."""

    def _set(dt):
        from mail.models import JobRun

        JobRun.objects.update_or_create(
            name="newsletter_reminders_since",
            defaults={"last_run_at": dt, "ok": True, "note": ""},
        )

    return _set
