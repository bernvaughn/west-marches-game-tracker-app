"""Tests for newsletter reminder functionality."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import EmailPreference, NoticeSent
from newsletter.models import NewsletterIssue
from newsletter.reminders import send_newsletter_reminders
from play_sessions.models import PlaySession


@pytest.mark.django_db
def test_send_newsletter_reminders_sends_emails():
    """Test that send_newsletter_reminders sends emails to eligible recipients."""
    # Set up test data
    club = Club.objects.create(name="Test Club", slug="test")

    # Create a session 7 days ago (within 2-14 day window)
    now = timezone.now()
    session = PlaySession.objects.create(
        title="Test Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    # Create a post-session issue
    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # Create a GM user with membership and newsletter preference enabled
    gm_user = User.objects.create_user(
        email="gm@example.com",
        password="testpassword123",
        is_superuser=False,
    )
    gm_user.username = "gm_user"
    gm_user.save()

    gm_membership = Membership.objects.create(
        user=gm_user,
        club=club,
        is_game_master=True,
    )
    EmailPreference.objects.create(
        membership=gm_membership,
        kind="newsletter",
        enabled=True,
    )

    # Create a regular user (not GM/admin) with membership
    regular_user = User.objects.create_user(
        email="regular@example.com",
        password="testpassword123",
    )
    regular_user.username = "regular_user"
    regular_user.save()

    Membership.objects.create(
        user=regular_user,
        club=club,
    )

    # Create another GM user who is opted out of newsletter
    opt_out_user = User.objects.create_user(
        email="opt_out@example.com",
        password="testpassword123",
    )
    opt_out_user.username = "opt_out_user"
    opt_out_user.save()

    opt_out_membership = Membership.objects.create(
        user=opt_out_user,
        club=club,
        is_game_master=True,
    )
    EmailPreference.objects.create(
        membership=opt_out_membership,
        kind="newsletter",
        enabled=False,
    )

    # Call the function directly
    sent_count = send_newsletter_reminders()

    # Should send 1 email (only to GM user who is opted in)
    assert sent_count == 1

    # Check that a NoticeSent record was created for the GM user
    key = f"{session.pk}:{gm_user.id}"
    assert NoticeSent.objects.filter(
        kind="newsletter_reminder", key=key, user=gm_user
    ).exists()


@pytest.mark.django_db
def test_send_newsletter_reminders_excludes_published_issues():
    """Test that published post issues are excluded."""
    club = Club.objects.create(name="Test Club", slug="test")

    # Create a session
    now = timezone.now()
    session = PlaySession.objects.create(
        title="Test Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    # Create a post-session issue that's already published
    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.PUBLISHED,
    )

    # Create a GM user with membership
    gm_user = User.objects.create_user(
        email="gm@example.com",
        password="testpassword123",
        is_superuser=False,
    )
    gm_user.username = "gm_user"
    gm_user.save()

    gm_membership = Membership.objects.create(
        user=gm_user,
        club=club,
        is_game_master=True,
    )
    EmailPreference.objects.create(
        membership=gm_membership,
        kind="newsletter",
        enabled=True,
    )

    # Call the function directly
    sent_count = send_newsletter_reminders()

    # Should send 0 emails since the issue is already published
    assert sent_count == 0


@pytest.mark.django_db
def test_send_newsletter_reminders_respects_time_window():
    """Test that only sessions within 2-14 day window are considered."""
    club = Club.objects.create(name="Test Club", slug="test")

    now = timezone.now()

    # Create sessions outside the 2-14 day window
    PlaySession.objects.create(
        title="Old Session",
        club=club,
        starts_at=now - timedelta(days=20),  # Too old
        ends_at=now - timedelta(days=15),
        cancelled=False,
    )

    PlaySession.objects.create(
        title="Recent Session",
        club=club,
        starts_at=now - timedelta(days=1),  # Too recent
        ends_at=now,
        cancelled=False,
    )

    # Create a session within the valid window
    valid_session = PlaySession.objects.create(
        title="Valid Session",
        club=club,
        starts_at=now - timedelta(days=7),  # Within 2-14 days
        ends_at=now - timedelta(days=3),
        cancelled=False,
    )

    # Create a post-session issue for the valid session
    NewsletterIssue.objects.create(
        club=club,
        session=valid_session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # Create a GM user with membership
    gm_user = User.objects.create_user(
        email="gm@example.com",
        password="testpassword123",
        is_superuser=False,
    )
    gm_user.username = "gm_user"
    gm_user.save()

    gm_membership = Membership.objects.create(
        user=gm_user,
        club=club,
        is_game_master=True,
    )
    EmailPreference.objects.create(
        membership=gm_membership,
        kind="newsletter",
        enabled=True,
    )

    # Call the function directly
    sent_count = send_newsletter_reminders()

    # Should only send 1 email (to valid_session)
    assert sent_count == 1
