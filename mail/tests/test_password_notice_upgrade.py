"""Password notices: real password change vs Django hash upgrade on login.

A real change (set_password via the change form, the reset flow, or the
admin) still sends exactly one "password_changed" email. A login that makes
Django rewrite an outdated stored hash sends no "password_changed" email and,
instead, one "security_upgraded" notice at most.
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from accounts.passwords import set_temporary_password
from mail.models import EmailMessage

MD5_ONLY = ["django.contrib.auth.hashers.MD5PasswordHasher"]
PBKDF2_THEN_MD5 = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.MD5PasswordHasher",
]


@pytest.fixture
def test_user(django_user_model):
    """Create a test user under the default test hasher (MD5)."""
    return django_user_model.objects.create_user("test@example.com", password="OldPass123!")


@pytest.fixture
def test_club(db, test_user):
    """Create a test club with the user as admin."""
    from accounts.models import Club, Membership

    club = Club.objects.create(name="Test Club", slug="test-club")
    Membership.objects.create(user=test_user, club=club, is_club_admin=True)
    return club


@pytest.fixture
def settings_email_on(settings):
    """Enable email for tests."""
    settings.MAIL_ENABLED = True
    return settings


@pytest.mark.django_db
class TestPasswordNoticeRealChange:
    """Real password changes still send exactly one password_changed email."""

    @pytest.mark.parametrize("hashers", [MD5_ONLY, PBKDF2_THEN_MD5])
    def test_change_password_sends_password_changed_once(
        self, test_user, settings_email_on, hashers
    ):
        with override_settings(PASSWORD_HASHERS=hashers):
            test_user.set_password("NewPass123!")
            test_user.save()

        messages = EmailMessage.objects.filter(to_address=test_user.email)
        assert messages.filter(kind="password_changed").count() == 1
        assert messages.filter(kind="security_upgraded").count() == 0
        assert messages.count() == 1

    @pytest.mark.parametrize("hashers", [MD5_ONLY, PBKDF2_THEN_MD5])
    def test_admin_reset_sends_password_changed_once(
        self, test_user, test_club, settings_email_on, hashers
    ):
        with override_settings(PASSWORD_HASHERS=hashers):
            set_temporary_password(test_user)

        messages = EmailMessage.objects.filter(to_address=test_user.email)
        assert messages.filter(kind="password_changed").count() == 1
        assert messages.filter(kind="security_upgraded").count() == 0

    def test_real_change_then_second_save_sends_one_email(self, test_user, settings_email_on):
        """A second save of the same instance must not resend the notice."""
        test_user.set_password("NewPass123!")
        test_user.save()
        test_user.save()

        messages = EmailMessage.objects.filter(to_address=test_user.email)
        assert messages.filter(kind="password_changed").count() == 1
        assert messages.count() == 1

    def test_no_notice_on_account_creation(self, settings_email_on):
        """No notice sent on account creation."""
        User = get_user_model()
        User.objects.create_user("new@example.com", password="NewPass123!")

        assert not EmailMessage.objects.filter(to_address="new@example.com").exists()


@pytest.mark.django_db
class TestPasswordNoticeHashUpgrade:
    """A login that upgrades the stored hash sends security_upgraded, not password_changed."""

    def test_login_upgrading_hash_sends_security_upgraded_once(self, test_user, settings_email_on):
        # test_user was created under the test default (MD5) hasher.
        assert test_user.password.startswith("md5$")

        with override_settings(PASSWORD_HASHERS=PBKDF2_THEN_MD5):
            client = Client()
            assert client.login(username=test_user.email, password="OldPass123!")

            # Django rewrote the hash with the default (PBKDF2) hasher.
            test_user.refresh_from_db()
            assert test_user.password.startswith("pbkdf2_sha256$")

            # The old raw password still works against the new hash.
            assert test_user.check_password("OldPass123!")

        messages = EmailMessage.objects.filter(to_address=test_user.email)
        assert messages.filter(kind="password_changed").count() == 0
        assert messages.filter(kind="security_upgraded").count() == 1
        # One login sends at most one email in total (the last_login save
        # must not resend).
        assert messages.count() == 1

    def test_login_with_current_hasher_sends_no_email(self, test_user, settings_email_on):
        # Default test hasher is MD5 and the stored hash is already MD5,
        # so no upgrade happens on login.
        client = Client()
        assert client.login(username=test_user.email, password="OldPass123!")

        assert not EmailMessage.objects.filter(to_address=test_user.email).exists()


@pytest.mark.django_db
class TestSecurityUpgradedNoticeTemplates:
    """The security_upgraded notice is its own email kind with its own text."""

    def test_security_upgraded_notice_content(self, test_user, settings_email_on):
        from mail.builders import render_email

        subject, text, html = render_email(
            "security_upgraded",
            "security_upgraded",
            {
                "subject": "Your account security was upgraded",
                "user": test_user,
                "club": None,
            },
            None,
        )

        assert subject == "Your account security was upgraded"
        assert "password" in text.lower()
        assert "same" in text.lower()
        assert "nothing" in text.lower()
        assert "reset" not in text.lower()
        assert "reset" not in html.lower()
        assert "http" not in text and "http" not in html  # no link
