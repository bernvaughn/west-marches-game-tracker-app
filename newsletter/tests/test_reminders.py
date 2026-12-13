"""Tests for newsletter reminder functionality."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import NoticeSent
from newsletter.models import NewsletterIssue
from newsletter.utils import get_release_cutoff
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
    issue = NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )
    
    # Create a GM user
    gm_user = User.objects.create_user(
        email="gm@example.com",
        password="testpassword123",
        is_superuser=False
    )
    # Set username manually since it's derived from email
    gm_user.username = "gm_user"
    gm_user.save()
    
    # Create a regular user (not GM/admin)
    regular_user = User.objects.create_user(
        email="regular@example.com",
        password="testpassword123",
    )
    # Set username manually since it's derived from email
    regular_user.username = "regular_user"
    regular_user.save()
    
    # Create another GM user who is opted out of newsletter
    opt_out_user = User.objects.create_user(
        email="opt_out@example.com",
        password="testpassword123",
    )
    # Set username manually since it's derived from email
    opt_out_user.username = "opt_out_user"
    opt_out_user.save()
    
    # Opt out of newsletter
    membership = Membership.objects.create(
        user=opt_out_user,
        club=club,
    )
    newsletter_pref = EmailPreference.objects.create(
        membership=membership,
        kind="newsletter",
        enabled=False,
    )
    
    # Get the release cutoff (should be now - 2 days)
    cutoff = get_release_cutoff()
    
    # Call the function
    sent_count = call_command("run_mail_jobs")
    
    # Should send 1 email (only to GM user who is opted in)
    assert sent_count == 1
    
    # Check that a NoticeSent record was created for the GM user
    key = f"{session.pk}:{gm_user.id}"
    assert NoticeSent.objects.filter(
        kind="newsletter_reminder", 
        key=key, 
        user=gm_user
    ).exists()
    
    # Check that no email was sent to regular user (not GM/admin)
    # This would require additional checks in the test
    
    # Check that no email was sent to opted-out user
    # (would require checking that they're not in the eligible_users set)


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
    issue = NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.PUBLISHED,
    )
    
    # Create a GM user
    gm_user = User.objects.create_user(
        email="gm@example.com",
        password="testpassword123",
        is_superuser=False
    )
    # Set username manually since it's derived from email
    gm_user.username = "gm_user"
    gm_user.save()
    
    # Call the function
    sent_count = call_command("run_mail_jobs")
    
    # Should send 0 emails since the issue is already published
    assert sent_count == 0


@pytest.mark.django_db
def test_send_newsletter_reminders_respects_time_window():
    """Test that only sessions within 2-14 day window are considered."""
    club = Club.objects.create(name="Test Club", slug="test")
    
    now = timezone.now()
    
    # Create sessions outside the 2-14 day window
    old_session = PlaySession.objects.create(
        title="Old Session",
        club=club,
        starts_at=now - timedelta(days=20),  # Too old
        ends_at=now - timedelta(days=15),
        cancelled=False,
    )
    
    recent_session = PlaySession.objects.create(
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
    issue = NewsletterIssue.objects.create(
        club=club,
        session=valid_session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )
    
    # Create a GM user
    gm_user = User.objects.create_user(
        email="gm@example.com",
        password="testpassword123",
        is_superuser=False
    )
    # Set username manually since it's derived from email
    gm_user.username = "gm_user"
    gm_user.save()
    
    # Call the function
    sent_count = call_command("run_mail_jobs")
    
    # Should only send 1 email (to valid_session)
    assert sent_count == 1