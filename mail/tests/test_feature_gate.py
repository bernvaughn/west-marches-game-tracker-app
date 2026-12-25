"""Tests for the mail feature gate (U233).

Covers:
- Gate unit: each kind maps correctly; welcome, password_reset, email_change,
  test never blocked; club None never blocked.
- queue_email with sessions off: reminder/cancel/change return refused, no row,
  log line captured. Welcome/password_reset/email_change still return queued
  with all nine features off.
- Reminder job and session cancel/change hooks send nothing with sessions off;
  send again after set_feature(..., True).
- Send time: queue a reminder, turn sessions off, run send_message and
  send_due_messages. Row is FAILED with feature_off, payload gone, no HTTP call,
  log line present. Welcome queued then all features off still sends.
- Preferences page: sessions off hides reminder and notice cards; welcome and
  password cards remain; POST of kind=reminder writes no row. Sessions on shows
  all four.
- Nav entry "Reminders" hidden with sessions off.
- Gap 3: Newsletter kinds blocked when sessions is off (U310)
"""

import logging
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse

from accounts.features import set_feature
from accounts.models import Club, Membership, User
from mail.feature_gate import blocked_feature, pref_blocked_feature
from mail.models import ClubMailSettings, EmailMessage, EmailPreference
from mail.sending import send_due_messages, send_message, send_now
from mail.service import queue_email

pytestmark = [pytest.mark.django_db]


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club", timezone="UTC")


@pytest.fixture
def club_off(db):
    """Club with all nine features off."""
    club = Club.objects.create(name="Club Off", slug="club-off", timezone="UTC")
    for key in (
        "shops",
        "quests",
        "downtime",
        "map",
        "sessions",
        "stats",
        "newsletter",
        "pets",
        "graveyard",
    ):
        set_feature(club, key, False)
    club.refresh_from_db()
    return club


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        "test@example.com", password="pass12345678", display_name="Test User"
    )


@pytest.fixture
def membership(user, club):
    return Membership.objects.create(user=user, club=club)


@pytest.fixture
def gm_user(django_user_model):
    return django_user_model.objects.create_user(
        "gm@example.com", password="pass12345678", display_name="GM User"
    )


@pytest.fixture
def gm_membership(gm_user, club):
    return Membership.objects.create(user=gm_user, club=club, is_club_admin=True)


# =============================================================================
# Gate unit tests
# =============================================================================


class TestBlockedFeature:
    def test_reminder_blocked_when_sessions_off(self, club_off):
        assert blocked_feature("reminder", club_off) == "sessions"

    def test_cancel_blocked_when_sessions_off(self, club_off):
        assert blocked_feature("cancel", club_off) == "sessions"

    def test_change_blocked_when_sessions_off(self, club_off):
        assert blocked_feature("change", club_off) == "sessions"

    def test_rsvp_blocked_when_sessions_off(self, club_off):
        assert blocked_feature("rsvp", club_off) == "sessions"

    def test_newsletter_blocked_when_newsletter_off(self, club_off):
        assert blocked_feature("newsletter", club_off) == "newsletter"

    def test_welcome_never_blocked(self, club_off):
        assert blocked_feature("welcome", club_off) is None

    def test_password_reset_never_blocked(self, club_off):
        assert blocked_feature("password_reset", club_off) is None

    def test_email_change_never_blocked(self, club_off):
        assert blocked_feature("email_change", club_off) is None

    def test_test_never_blocked(self, club_off):
        assert blocked_feature("test", club_off) is None

    def test_kind_not_in_map_never_blocked(self, club_off):
        """Kinds not in the map (e.g. unsubscribe) are never blocked."""
        assert blocked_feature("unsubscribe", club_off) is None

    def test_club_none_never_blocked(self, club_off):
        assert blocked_feature("reminder", None) is None

    def test_not_blocked_when_feature_on(self, club):
        assert blocked_feature("reminder", club) is None


class TestPrefBlockedFeature:
    def test_reminder_blocked_when_sessions_off(self, club_off):
        assert pref_blocked_feature("reminder", club_off) == "sessions"

    def test_notice_blocked_when_sessions_off(self, club_off):
        assert pref_blocked_feature("notice", club_off) == "sessions"

    def test_welcome_never_blocked(self, club_off):
        assert pref_blocked_feature("welcome", club_off) is None

    def test_password_reset_never_blocked(self, club_off):
        assert pref_blocked_feature("password_reset", club_off) is None

    def test_club_none_never_blocked(self, club_off):
        assert pref_blocked_feature("reminder", None) is None


# =============================================================================
# queue_email tests
# =============================================================================


class TestQueueEmailFeatureGate:
    def test_reminder_refused_when_sessions_off(self, club_off, caplog):
        caplog.set_level(logging.INFO)
        result = queue_email(
            kind="reminder",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "refused"
        assert result.message is None
        assert EmailMessage.objects.count() == 0
        assert any(
            "mail dropped: feature off" in rec.getMessage() and "kind=reminder" in rec.getMessage()
            for rec in caplog.records
        )

    def test_cancel_refused_when_sessions_off(self, club_off):
        result = queue_email(
            kind="cancel",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "refused"
        assert EmailMessage.objects.count() == 0

    def test_change_refused_when_sessions_off(self, club_off):
        result = queue_email(
            kind="change",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "refused"
        assert EmailMessage.objects.count() == 0

    def test_welcome_queued_with_all_features_off(self, club_off):
        """Welcome still queues even with all nine features off."""
        result = queue_email(
            kind="welcome",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"
        assert result.message is not None
        assert result.message.kind == "welcome"

    def test_password_reset_queued_with_all_features_off(self, club_off):
        """Password reset still queues even with all nine features off."""
        result = queue_email(
            kind="password_reset",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"

    def test_email_change_queued_with_all_features_off(self, club_off):
        """Email change still queues even with all nine features off."""
        result = queue_email(
            kind="email_change",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"

    def test_reminder_queued_when_sessions_on(self, club):
        result = queue_email(
            kind="reminder",
            to="user@example.com",
            club=club,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"


# =============================================================================
# Reminder job tests
# =============================================================================


def _give_character(club, user):
    from player_characters.models import Character

    owner = Membership.objects.get(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name=f"Hero {user.pk}")


class TestRemindersJob:
    def test_clubs_with_feature_skips_sessions_off(self, club_off, club):
        """clubs_with_feature('sessions') excludes clubs with sessions off."""
        from accounts.features import clubs_with_feature

        clubs = clubs_with_feature("sessions")
        assert club.pk in [c.pk for c in clubs]
        assert club_off.pk not in [c.pk for c in clubs]

    def test_send_reminders_queues_nothing_when_sessions_off(self, club_off, club, player):
        """send_reminders queues no reminders for a club with sessions off."""
        from mail.models import NoticeSent
        from mail.reminders import send_reminders
        from play_sessions.models import PlaySession

        ClubMailSettings.objects.create(club=club_off)
        ClubMailSettings.objects.create(club=club)

        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        PlaySession.objects.create(
            club=club_off,
            title="Off Session",
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=3, hours=3),
            cancelled=False,
        )
        PlaySession.objects.create(
            club=club,
            title="On Session",
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=3, hours=3),
            cancelled=False,
        )

        _give_character(club, player)
        send_reminders()

        messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
        assert messages.count() == 1  # only the sessions-on club
        assert {m.club_id for m in messages} == {club.pk}
        assert NoticeSent.objects.filter(kind=NoticeSent.Kind.REMINDER).count() == 1

    def test_send_reminders_queues_after_switch_on(self, club_off, club, player):
        """send_reminders queues reminders again after sessions is switched on."""
        from mail.models import EmailPreference
        from mail.reminders import send_reminders
        from play_sessions.models import PlaySession

        ClubMailSettings.objects.create(club=club_off)
        ClubMailSettings.objects.create(club=club)

        # Add a member to club_off so reminders have someone to send to
        off_user = User.objects.create_user(
            "offuser@club-off.example.com", password="pw", display_name="Off User"
        )
        off_membership = Membership.objects.create(user=off_user, club=club_off)
        _give_character(club_off, off_user)
        EmailPreference.objects.create(
            membership=off_membership, kind=EmailPreference.Kind.REMINDER, enabled=True
        )

        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        PlaySession.objects.create(
            club=club_off,
            title="Off Session",
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=3, hours=3),
            cancelled=False,
        )

        # First run: sessions off, nothing queued
        send_reminders()
        assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() == 0

        # Turn sessions back on
        set_feature(club_off, "sessions", True)

        # Second run: reminders queued
        send_reminders()
        assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() > 0

    def test_send_reminders_no_members_no_crash(self, club_off):
        """send_reminders doesn't crash when there are no members."""
        from mail.reminders import send_reminders

        ClubMailSettings.objects.create(club=club_off)
        send_reminders()  # Should not raise


# =============================================================================
# Session cancel/change hooks tests
# =============================================================================


class TestSessionNotices:
    def test_cancel_no_mail_when_sessions_off(self, club_off, player, caplog):
        """Cancelling a session queues no cancel notice when sessions is off."""
        import logging

        from mail.hooks_reminders import _send_session_notices
        from mail.models import EmailMessage
        from play_sessions.models import PlaySession

        caplog.set_level(logging.INFO)

        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        session = PlaySession.objects.create(
            club=club_off,
            title="Session to cancel",
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=3, hours=3),
            cancelled=False,
        )

        # Capture old state (simulating pre_save)
        session._mail_old_cancelled = False
        session._mail_old_starts_at = session.starts_at

        # Cancel the session
        session.cancelled = True
        session.save()

        # Run the post_save handler directly
        _send_session_notices(
            type(session),
            session,
            created=False,
        )

        assert EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL).count() == 0

    def test_cancel_queues_mail_when_sessions_on(self, club, player, caplog):
        """Cancelling a session queues a cancel notice when sessions is on."""
        import logging

        from accounts.models import Membership
        from mail.hooks_reminders import _send_session_notices
        from mail.models import EmailMessage
        from play_sessions.models import PlayerRSVP, PlaySession

        caplog.set_level(logging.INFO)

        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        session = PlaySession.objects.create(
            club=club,
            title="Session to cancel",
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=3, hours=3),
            cancelled=False,
        )

        # A YES RSVP makes the member eligible for cancel notice
        membership = Membership.objects.get(user=player, club=club)
        PlayerRSVP.objects.create(session=session, member=membership, answer=PlayerRSVP.Answer.YES)

        # Capture old state
        session._mail_old_cancelled = False
        session._mail_old_starts_at = session.starts_at

        # Cancel the session
        session.cancelled = True
        session.save()

        _send_session_notices(
            type(session),
            session,
            created=False,
        )

        assert EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL).count() == 1

    def test_change_no_mail_when_sessions_off(self, club_off, player, caplog):
        """Changing a session start time queues no change notice when sessions is off."""
        import logging

        from mail.hooks_reminders import _send_session_notices
        from mail.models import EmailMessage
        from play_sessions.models import PlaySession

        caplog.set_level(logging.INFO)

        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        old_start = now + timedelta(days=3)
        new_start = now + timedelta(days=4)
        session = PlaySession.objects.create(
            club=club_off,
            title="Session to change",
            starts_at=old_start,
            ends_at=old_start + timedelta(hours=3),
            cancelled=False,
        )

        # Capture old state
        session._mail_old_cancelled = False
        session._mail_old_starts_at = old_start

        # Change the start time (and keep ends_at after starts_at)
        session.starts_at = new_start
        session.ends_at = new_start + timedelta(hours=3)
        session.save()

        _send_session_notices(
            type(session),
            session,
            created=False,
        )

        assert EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE).count() == 0

    def test_change_queues_mail_when_sessions_on(self, club, player, caplog):
        """Changing a session start time queues a change notice when sessions is on."""
        import logging

        from mail.hooks_reminders import _send_session_notices
        from mail.models import EmailMessage
        from play_sessions.models import PlaySession

        caplog.set_level(logging.INFO)

        from datetime import timedelta

        from django.utils import timezone

        now = timezone.now()
        old_start = now + timedelta(days=3)
        new_start = now + timedelta(days=4)
        session = PlaySession.objects.create(
            club=club,
            title="Session to change",
            starts_at=old_start,
            ends_at=old_start + timedelta(hours=3),
            cancelled=False,
        )

        # Capture old state
        session._mail_old_cancelled = False
        session._mail_old_starts_at = old_start

        # Change the start time (and keep ends_at after starts_at)
        session.starts_at = new_start
        session.ends_at = new_start + timedelta(hours=3)
        session.save()

        _send_session_notices(
            type(session),
            session,
            created=False,
        )

        assert EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE).count() == 1


# =============================================================================
# Send time drop tests
# =============================================================================


class TestSendTimeDrop:
    def test_send_message_drops_queued_reminder(self, club_off, club):
        """Queue a reminder, turn sessions off, send_message marks FAILED."""
        # First queue with sessions on
        set_feature(club_off, "sessions", True)
        result = queue_email(
            kind="reminder",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"
        message = result.message
        assert message.status == EmailMessage.Status.QUEUED

        # Now turn sessions off
        set_feature(club_off, "sessions", False)

        # send_message should drop it
        send_message(message)

        message.refresh_from_db()
        assert message.status == EmailMessage.Status.FAILED
        assert message.last_error == "feature_off: sessions"
        assert message.next_attempt_at is None
        # Payload should be deleted
        assert (
            not hasattr(message, "payload")
            or EmailMessage.objects.filter(pk=message.pk).first().payload is None
        )

    def test_send_due_messages_drops_queued_reminder(self, club_off):
        """send_due_messages drops queued reminder when sessions is off."""

        set_feature(club_off, "sessions", True)
        result = queue_email(
            kind="reminder",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"
        message = result.message

        # Turn sessions off
        set_feature(club_off, "sessions", False)

        with patch("httpx.Client") as mock_client_class:
            send_due_messages()

        message.refresh_from_db()
        assert message.status == EmailMessage.Status.FAILED
        assert message.last_error == "feature_off: sessions"
        # No HTTP call was made
        mock_client_class.assert_not_called()

    def test_send_message_sent_row_stays_sent(self, club_off):
        """send_message leaves an already-SENT row untouched when sessions is off."""
        message = EmailMessage.objects.create(
            club=club_off,
            kind="reminder",
            to_address="user@example.com",
            subject="Test",
            status=EmailMessage.Status.SENT,
            provider_id="p1",
        )

        # Turn sessions off
        set_feature(club_off, "sessions", False)

        send_message(message)

        message.refresh_from_db()
        assert message.status == EmailMessage.Status.SENT
        assert message.provider_id == "p1"

    def test_send_now_sent_row_stays_sent(self, club_off):
        """send_now leaves an already-SENT row untouched when sessions is off."""
        message = EmailMessage.objects.create(
            club=club_off,
            kind="reminder",
            to_address="user@example.com",
            subject="Test",
            status=EmailMessage.Status.SENT,
            provider_id="p1",
        )

        # Turn sessions off
        set_feature(club_off, "sessions", False)

        result = send_now(message)

        message.refresh_from_db()
        assert message.status == EmailMessage.Status.SENT
        assert result.ok is True

    def test_welcome_still_sends_with_all_features_off(self, club_off, settings):
        """Welcome email still sends even with all nine features off."""
        settings.RESEND_API_KEY = "test_key"
        settings.EMAIL_FROM = "from@test.com"

        result = queue_email(
            kind="welcome",
            to="user@example.com",
            club=club_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"
        message = result.message

        with patch("httpx.Client") as mock_client_class:
            mock_client = MagicMock()
            mock_client_class.return_value.__enter__.return_value = mock_client
            mock_response = MagicMock()
            mock_response.json.return_value = {"id": "msg_abc123"}
            mock_response.raise_for_status = MagicMock()
            mock_client.post.return_value = mock_response

            send_message(message)

        message.refresh_from_db()
        assert message.status == EmailMessage.Status.SENT
        # HTTP call was made
        mock_client_class.assert_called_once()


# =============================================================================
# Preferences page tests
# =============================================================================


class TestPreferencesPage:
    def test_sessions_off_hides_reminder_and_notice(self, club_off, client):
        """With sessions off, reminder and notice cards are not listed."""
        user = User.objects.create_user(
            "user@club-off.example.com", password="pw", display_name="User"
        )
        Membership.objects.create(user=user, club=club_off)
        client.force_login(user)
        url = reverse("mail:preferences", kwargs={"club_slug": club_off.slug})
        response = client.get(url)
        assert response.status_code == 200

        content = response.content.decode()
        # Welcome and password cards remain
        assert "Welcome email" in content
        assert "Password reset email" in content
        # Reminder and notice are hidden
        assert "Session reminders" not in content
        assert "Session notices" not in content

    def test_sessions_on_shows_all_four(self, club, client, membership):
        """With sessions on, all four cards are shown."""
        client.force_login(membership.user)
        url = reverse("mail:preferences", kwargs={"club_slug": club.slug})
        response = client.get(url)
        assert response.status_code == 200

        content = response.content.decode()
        assert "Welcome email" in content
        assert "Password reset email" in content
        assert "Session reminders" in content
        assert "Session notices" in content

    def test_post_hidden_kind_writes_no_row(self, club_off, client):
        """POST for kind=reminder with sessions off writes no preference row."""
        user = User.objects.create_user(
            "user2@club-off.example.com", password="pw", display_name="User2"
        )
        membership = Membership.objects.create(user=user, club=club_off)
        client.force_login(user)
        url = reverse("mail:preferences", kwargs={"club_slug": club_off.slug})
        client.post(url, {"kind": "reminder", "enabled": "off"})

        assert not EmailPreference.objects.filter(membership=membership, kind="reminder").exists()


# =============================================================================
# Nav entry tests
# =============================================================================


class TestNavEntry:
    def test_reminders_nav_hidden_when_sessions_off(self, club_off, gm_membership, rf):
        """The Reminders nav entry is hidden when sessions is off."""
        from accounts import navigation

        request = rf.get("/")
        request.user = gm_membership.user
        request.club = club_off
        request.membership = gm_membership
        nav = navigation.entries_for(request)
        reminder_links = [link for link in nav["mail"] if link.label == "Reminders"]
        assert len(reminder_links) == 0

    def test_reminders_nav_shown_when_sessions_on(self, club, gm_membership, rf):
        """The Reminders nav entry is shown when sessions is on."""
        from accounts import navigation

        request = rf.get("/")
        request.user = gm_membership.user
        request.club = club
        request.membership = gm_membership
        nav = navigation.entries_for(request)
        reminder_links = [link for link in nav["mail"] if link.label == "Reminders"]
        assert len(reminder_links) == 1


# =============================================================================
# Gap 3: Newsletter kinds blocked when sessions is off (U310)
# =============================================================================


class TestNewsletterKindsRequireSessions:
    """Tests for Gap 3: newsletter and newsletter_reminder blocked when sessions off."""

    @pytest.fixture
    def club_newsletter_on_sessions_off(self, db):
        """Club with newsletter on but sessions off."""
        club = Club.objects.create(name="NL On Sessions Off", slug="nl-on-sess-off", timezone="UTC")
        for key in (
            "shops",
            "quests",
            "downtime",
            "map",
            "sessions",
            "stats",
            "pets",
            "graveyard",
        ):
            set_feature(club, key, False)
        # newsletter stays on
        club.refresh_from_db()
        return club

    def test_blocked_feature_newsletter_returns_sessions_when_sessions_off(
        self, club_newsletter_on_sessions_off
    ):
        """blocked_feature('newsletter') returns 'sessions' when sessions is off."""
        assert blocked_feature("newsletter", club_newsletter_on_sessions_off) == "sessions"

    def test_blocked_feature_newsletter_reminder_returns_sessions_when_sessions_off(
        self, club_newsletter_on_sessions_off
    ):
        """blocked_feature('newsletter_reminder') returns 'sessions' when sessions is off."""
        assert blocked_feature("newsletter_reminder", club_newsletter_on_sessions_off) == "sessions"

    def test_pref_blocked_feature_newsletter_returns_sessions_when_sessions_off(
        self, club_newsletter_on_sessions_off
    ):
        """pref_blocked_feature('newsletter') returns 'sessions' when sessions is off."""
        assert pref_blocked_feature("newsletter", club_newsletter_on_sessions_off) == "sessions"

    def test_queue_newsletter_refused_when_sessions_off(self, club_newsletter_on_sessions_off):
        """queue_email for newsletter returns refused when sessions is off."""
        result = queue_email(
            kind="newsletter",
            to="user@example.com",
            club=club_newsletter_on_sessions_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "refused"
        assert result.message is None
        assert EmailMessage.objects.count() == 0

    def test_queue_newsletter_reminder_refused_when_sessions_off(
        self, club_newsletter_on_sessions_off
    ):
        """queue_email for newsletter_reminder returns refused when sessions is off."""
        result = queue_email(
            kind="newsletter_reminder",
            to="user@example.com",
            club=club_newsletter_on_sessions_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "refused"
        assert result.message is None
        assert EmailMessage.objects.count() == 0

    def test_send_queued_newsletter_fails_when_sessions_off(
        self, club_newsletter_on_sessions_off, settings
    ):
        """A queued newsletter message fails at send with feature_off: sessions."""
        # Queue with both on first
        set_feature(club_newsletter_on_sessions_off, "sessions", True)
        result = queue_email(
            kind="newsletter",
            to="user@example.com",
            club=club_newsletter_on_sessions_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"
        message = result.message

        # Turn sessions off
        set_feature(club_newsletter_on_sessions_off, "sessions", False)

        # Send should fail
        send_message(message)
        message.refresh_from_db()
        assert message.status == EmailMessage.Status.FAILED
        assert message.last_error == "feature_off: sessions"

    def test_send_queued_newsletter_reminder_fails_when_sessions_off(
        self, club_newsletter_on_sessions_off
    ):
        """A queued newsletter_reminder message fails at send with feature_off: sessions."""
        # Queue with both on first
        set_feature(club_newsletter_on_sessions_off, "sessions", True)
        result = queue_email(
            kind="newsletter_reminder",
            to="user@example.com",
            club=club_newsletter_on_sessions_off,
            subject="Test",
            text="Hello",
        )
        assert result.status == "queued"
        message = result.message

        # Turn sessions off
        set_feature(club_newsletter_on_sessions_off, "sessions", False)

        # Send should fail
        with patch("httpx.Client") as mock_client_class:
            send_message(message)

        message.refresh_from_db()
        assert message.status == EmailMessage.Status.FAILED
        assert message.last_error == "feature_off: sessions"
        mock_client_class.assert_not_called()


class TestNewsletterPreferenceToggleHiddenWhenSessionsOff:
    """Tests for newsletter preference toggle hidden when sessions is off."""

    @pytest.fixture
    def club_newsletter_on_sessions_off(self, db):
        """Club with newsletter on but sessions off."""
        club = Club.objects.create(name="NL On Sessions Off", slug="nl-on-sess-off", timezone="UTC")
        for key in (
            "shops",
            "quests",
            "downtime",
            "map",
            "sessions",
            "stats",
            "pets",
            "graveyard",
        ):
            set_feature(club, key, False)
        # newsletter stays on
        club.refresh_from_db()
        return club

    def test_newsletter_toggle_hidden_when_sessions_off(
        self, club_newsletter_on_sessions_off, client
    ):
        """Newsletter preference toggle is hidden when sessions is off."""
        user = User.objects.create_user(
            "user@nl-on-sess-off.example.com", password="pw", display_name="User"
        )
        Membership.objects.create(user=user, club=club_newsletter_on_sessions_off)
        client.force_login(user)
        url = reverse(
            "mail:preferences", kwargs={"club_slug": club_newsletter_on_sessions_off.slug}
        )
        response = client.get(url)
        assert response.status_code == 200

        content = response.content.decode()
        # Newsletter toggle should be hidden
        assert "Receive newsletter issues" not in content
        assert 'name="kind" value="newsletter"' not in content

    def test_pref_blocked_feature_newsletter_direct_assertion(
        self, club_newsletter_on_sessions_off
    ):
        """Direct assertion of pref_blocked_feature for newsletter."""
        # This exposes the shared gate defect - it should return 'sessions' not 'newsletter'
        assert pref_blocked_feature("newsletter", club_newsletter_on_sessions_off) == "sessions"

    def test_newsletter_post_ignored_when_sessions_off(
        self, club_newsletter_on_sessions_off, client
    ):
        """POST for newsletter preference is ignored when sessions off."""
        user = User.objects.create_user(
            "user2@nl-on-sess-off.example.com", password="pw", display_name="User2"
        )
        membership = Membership.objects.create(user=user, club=club_newsletter_on_sessions_off)
        client.force_login(user)
        url = reverse(
            "mail:preferences", kwargs={"club_slug": club_newsletter_on_sessions_off.slug}
        )
        client.post(url, {"kind": "newsletter", "enabled": "off"})

        # No preference row should be created
        from mail.models import EmailPreference

        assert not EmailPreference.objects.filter(membership=membership, kind="newsletter").exists()
