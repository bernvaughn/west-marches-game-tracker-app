"""Fixtures for the newsletter app tests."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import JobRun
from play_sessions.models import PlaySession


@pytest.fixture
def nl_club(db):
    return Club.objects.create(name="Newsletter Club", slug="newsletter-club", timezone="UTC")


@pytest.fixture
def nl_session(nl_club):
    """A past, non-cancelled session on a fixed club-local day."""
    starts_at = timezone.now() - timedelta(days=2)
    return PlaySession.objects.create(
        club=nl_club,
        title="Past session",
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=3),
        cancelled=False,
    )


@pytest.fixture
def nl_gm(nl_club):
    user = User.objects.create_user("nlgm@example.com", password="pw", display_name="NL GM")
    return Membership.objects.create(user=user, club=nl_club, is_game_master=True)


@pytest.fixture
def nl_member(nl_club):
    user = User.objects.create_user("nlmember@example.com", password="pw", display_name="NL Member")
    return Membership.objects.create(user=user, club=nl_club)


@pytest.fixture
def nl_draft(nl_session, nl_gm):
    """A draft post issue created via get_or_create_draft."""
    from newsletter.access import get_or_create_draft

    issue, _created = get_or_create_draft(nl_session, "post")
    return issue


@pytest.fixture
def set_release_cutoff():
    """Set the newsletter_reminders_since JobRun row to a given datetime."""

    def _set(dt):
        JobRun.objects.update_or_create(
            name="newsletter_reminders_since",
            defaults={"last_run_at": dt, "ok": True, "note": ""},
        )

    return _set
