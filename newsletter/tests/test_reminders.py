"""Tests for newsletter reminder functionality."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import EmailMessage, EmailPreference, JobRun, NoticeSent
from newsletter.models import NewsletterIssue
from newsletter.reminders import send_newsletter_reminders
from play_sessions.models import PlaySession


@pytest.fixture
def reminder_setup(set_release_cutoff):
    """Common setup for reminder tests."""
    now = timezone.now()
    set_release_cutoff(now - timedelta(days=30))
    club = Club.objects.create(name="Test Club", slug="test")
    return {"now": now, "club": club}


@pytest.mark.django_db
def test_send_newsletter_reminders_sends_emails(reminder_setup):
    """Test that send_newsletter_reminders sends emails to eligible recipients."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Create a session 7 days ago (within 2-14 day window)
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
    assert NoticeSent.objects.filter(kind="newsletter_reminder", key=key, user=gm_user).exists()


@pytest.mark.django_db
def test_send_newsletter_reminders_excludes_published_issues(reminder_setup):
    """Test that published post issues are excluded."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Create a session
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
def test_send_newsletter_reminders_respects_time_window(reminder_setup):
    """Test that only sessions within 2-14 day window are considered."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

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


@pytest.mark.django_db
def test_reminder_day_2_boundary(reminder_setup):
    """Test that a session exactly 2 days ago (inclusive) sends a reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Session ended exactly 2 days ago (inclusive boundary)
    session = PlaySession.objects.create(
        title="Day 2 Session",
        club=club,
        starts_at=now - timedelta(days=3),
        ends_at=now - timedelta(days=2),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm2@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_2"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1


@pytest.mark.django_db
def test_reminder_day_1_boundary(reminder_setup):
    """Test that a session exactly 1 day ago (exclusive) sends no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Session ended exactly 1 day ago (too recent)
    session = PlaySession.objects.create(
        title="Day 1 Session",
        club=club,
        starts_at=now - timedelta(days=2),
        ends_at=now - timedelta(days=1),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm3@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_3"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_14_day_boundary(reminder_setup):
    """Test that a session exactly 14 days ago (exclusive) sends no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Session ended exactly 14 days ago (exclusive boundary)
    session = PlaySession.objects.create(
        title="Day 14 Session",
        club=club,
        starts_at=now - timedelta(days=15),
        ends_at=now - timedelta(days=14),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm4@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_4"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_13_days_ago(reminder_setup):
    """Test that a session 13 days ago (within window) sends a reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Day 13 Session",
        club=club,
        starts_at=now - timedelta(days=14),
        ends_at=now - timedelta(days=13),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm5@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_5"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1


@pytest.mark.django_db
def test_reminder_null_end_uses_starts_at(reminder_setup):
    """Test that a session with no ends_at uses starts_at for effective end."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Session with only starts_at, 7 days ago
    session = PlaySession.objects.create(
        title="Null End Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=None,
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm6@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_6"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1


@pytest.mark.django_db
def test_reminder_cancelled_session_excluded(reminder_setup):
    """Test that cancelled sessions are excluded."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Cancelled Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=True,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm7@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_7"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_missing_post_issue(reminder_setup):
    """Test that sessions with no post issue are skipped."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    PlaySession.objects.create(
        title="No Post Issue Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    # No NewsletterIssue created for this session

    gm_user = User.objects.create_user(
        email="gm8@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_8"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_draft_post_issue_sends(reminder_setup):
    """Test that a draft post issue triggers a reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Draft Post Issue Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm9@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_9"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1


@pytest.mark.django_db
def test_reminder_published_pre_issue_does_not_block(reminder_setup):
    """Test that a published pre issue does not block post issue reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Pre Published Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    # Create published pre issue
    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
    )

    # Create draft post issue
    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm10@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_10"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1


@pytest.mark.django_db
def test_reminder_published_post_issue_before_day_2(reminder_setup):
    """Test that a post issue published before day 2 sends no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Session 7 days ago, but post issue already published
    session = PlaySession.objects.create(
        title="Published Early Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.PUBLISHED,
        published_at=now - timedelta(days=6),  # Published before day 2
    )

    gm_user = User.objects.create_user(
        email="gm11@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_11"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_session_before_release_cutoff(reminder_setup, set_release_cutoff):
    """Test that sessions with effective end before release cutoff send no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Set release cutoff to 5 days ago
    set_release_cutoff(now - timedelta(days=5))

    # Session ended 7 days ago (before release cutoff of 5 days ago)
    session = PlaySession.objects.create(
        title="Before Cutoff Session",
        club=club,
        starts_at=now - timedelta(days=8),
        ends_at=now - timedelta(days=7),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm12@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_12"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_session_at_release_cutoff(reminder_setup, set_release_cutoff):
    """Test that session with effective end exactly at release cutoff sends no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Set release cutoff to 7 days ago
    set_release_cutoff(now - timedelta(days=7))

    # Session ended exactly at release cutoff
    session = PlaySession.objects.create(
        title="At Cutoff Session",
        club=club,
        starts_at=now - timedelta(days=8),
        ends_at=now - timedelta(days=7),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm13@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_13"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_newsletter_feature_off(reminder_setup):
    """Test that newsletter feature off prevents reminders."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Turn off newsletter feature for this club
    club.disabled_features = ["newsletter"]
    club.save()

    session = PlaySession.objects.create(
        title="Newsletter Off Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm14@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_14"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_sessions_feature_off(reminder_setup):
    """Test that sessions feature off prevents reminders."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Turn off sessions feature for this club
    club.disabled_features = ["sessions"]
    club.save()

    session = PlaySession.objects.create(
        title="Sessions Off Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm15@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_15"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_player_excluded(reminder_setup):
    """Test that members who are only players get no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Player Only Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # Create a player (not GM, not admin)
    player_user = User.objects.create_user(
        email="player@example.com", password="testpassword123", is_superuser=False
    )
    player_user.username = "player_user"
    player_user.save()

    Membership.objects.create(user=player_user, club=club)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_club_scope(reminder_setup):
    """Test that reminders only go to members of the session's club."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    # Create another club
    other_club = Club.objects.create(name="Other Club", slug="other")

    session = PlaySession.objects.create(
        title="Club Scope Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # GM in the other club
    other_gm = User.objects.create_user(
        email="other_gm@example.com", password="testpassword123", is_superuser=False
    )
    other_gm.username = "other_gm"
    other_gm.save()

    Membership.objects.create(user=other_gm, club=other_club, is_game_master=True)

    # GM in the session's club
    gm_user = User.objects.create_user(
        email="gm16@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_16"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1


@pytest.mark.django_db
def test_reminder_opted_out_manager(reminder_setup):
    """Test that GMs who opted out of newsletter get no reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Opted Out Manager Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # GM with newsletter disabled
    gm_user = User.objects.create_user(
        email="gm17@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_17"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=False)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0


@pytest.mark.django_db
def test_reminder_repeat_run_no_duplicate(reminder_setup):
    """Test that a second run sends no duplicate emails."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Repeat Run Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm18@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_18"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    # First run
    sent_count_1 = send_newsletter_reminders()
    # Second run
    sent_count_2 = send_newsletter_reminders()

    assert sent_count_1 == 1
    assert sent_count_2 == 0


@pytest.mark.django_db
def test_reminder_recipient_with_both_roles(reminder_setup):
    """Test that a user who is both GM and club admin gets only one reminder."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Dual Role Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # User who is both GM and club admin
    dual_user = User.objects.create_user(
        email="dual@example.com", password="testpassword123", is_superuser=False
    )
    dual_user.username = "dual_user"
    dual_user.save()

    dual_membership = Membership.objects.create(
        user=dual_user, club=club, is_game_master=True, is_club_admin=True
    )
    EmailPreference.objects.create(membership=dual_membership, kind="newsletter", enabled=True)

    sent_count = send_newsletter_reminders()
    assert sent_count == 1

    # Verify only one NoticeSent record
    key = f"{session.pk}:{dual_user.id}"
    notice_count = NoticeSent.objects.filter(
        kind="newsletter_reminder", key=key, user=dual_user
    ).count()
    assert notice_count == 1


@pytest.mark.django_db
def test_reminder_email_bodies_and_url(reminder_setup):
    """Test that email bodies contain session title and absolute editor URL."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Email Content Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    issue = NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm19@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_19"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    # Queue an email directly to inspect it
    from newsletter.builders_reminder import build_email_context

    context = build_email_context(session, gm_user, issue)
    assert context
    assert "subject" in context
    assert "text" in context
    assert "html" in context
    assert "issue_url" in context

    # Check subject
    assert "Email Content Session" in context["subject"]
    assert "(post)" in context["subject"]

    # Check text body
    assert "Email Content Session" in context["text"]
    assert context["issue_url"] in context["text"]

    # Check HTML body
    assert "Email Content Session" in context["html"]
    assert context["issue_url"] in context["html"]

    # Check URL is absolute (contains club slug and issue pk)
    assert f"/c/{club.slug}/newsletter/{issue.pk}/" in context["issue_url"]


@pytest.mark.django_db
def test_reminder_suppressed_recipient_no_dedupe_claim(reminder_setup):
    """Test that suppressed recipients (email off) leave no NoticeSent claim."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Suppressed Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    # GM with email preference off
    gm_user = User.objects.create_user(
        email="gm20@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_20"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=False)

    sent_count = send_newsletter_reminders()
    assert sent_count == 0

    # No NoticeSent record should exist
    key = f"{session.pk}:{gm_user.id}"
    assert not NoticeSent.objects.filter(kind="newsletter_reminder", key=key, user=gm_user).exists()


@pytest.mark.django_db
def test_reminder_job_registered_on_startup():
    """Test that app startup registers the reminder job."""
    from mail.jobs import registered_jobs

    jobs = registered_jobs()
    job_names = [name for name, _ in jobs]
    assert "send_newsletter_reminders" in job_names


@pytest.mark.django_db
def test_reminder_run_mail_jobs_queues_and_records(reminder_setup):
    """Test that run_mail_jobs runs the reminder job and records JobRun."""
    now = reminder_setup["now"]
    club = reminder_setup["club"]

    session = PlaySession.objects.create(
        title="Command Session",
        club=club,
        starts_at=now - timedelta(days=7),
        ends_at=now - timedelta(days=5),
        cancelled=False,
    )

    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )

    gm_user = User.objects.create_user(
        email="gm21@example.com", password="testpassword123", is_superuser=False
    )
    gm_user.username = "gm_user_21"
    gm_user.save()

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    EmailPreference.objects.create(membership=gm_membership, kind="newsletter", enabled=True)

    # Run the command
    call_command("run_mail_jobs")

    # Check JobRun was recorded
    job_run = JobRun.objects.filter(name="send_newsletter_reminders").first()
    assert job_run is not None
    assert job_run.ok is True
    assert job_run.note == ""

    # Check email was queued
    email = EmailMessage.objects.filter(
        kind=EmailMessage.Kind.NEWSLETTER_REMINDER, to_address=gm_user.email
    ).first()
    assert email is not None
    assert email.status == "queued"
