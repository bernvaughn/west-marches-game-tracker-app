"""Tests for welcome email with sign-in link (E3)."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.forms.people import WhitelistForm
from accounts.models import Club, JoinRequest, Membership
from accounts.passwords import ComplexityValidator, PasswordHistoryValidator
from mail.models import EmailMessage, OneTimeToken
from mail.service import queue_email
from mail.tokens import consume, issue, peek, revoke_older


@pytest.fixture
def admin_user(django_user_model):
    """Create an admin user."""
    return django_user_model.objects.create_user("admin@test.com", password="pw")


@pytest.fixture
def test_user(django_user_model):
    """Create a test user."""
    return django_user_model.objects.create_user("test@example.com", password="pw")


@pytest.fixture
def test_club(db, admin_user):
    """Create a test club with admin."""
    club = Club.objects.create(name="Test Club", slug="test-club")
    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    return club


@pytest.fixture
def test_club_with_user(db, admin_user, test_user):
    """Create a test club with both admin and regular user."""
    club = Club.objects.create(name="Test Club", slug="test-club")
    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    Membership.objects.create(user=test_user, club=club)
    return club


@pytest.fixture
def client_with_admin(client, admin_user):
    """Client logged in as admin."""
    client.force_login(admin_user)
    return client


@pytest.fixture
def settings_email_on(settings):
    """Enable email for tests."""
    settings.MAIL_ENABLED = True
    return settings


# ===== Form Tests =====


@pytest.mark.django_db
class TestWhitelistForm:
    def test_send_welcome_link_field_exists(self):
        """Form has send_welcome_link checkbox field."""
        form = WhitelistForm()
        assert "send_welcome_link" in form.fields
        field = form.fields["send_welcome_link"]
        assert field.label == "Email them a sign-in link"
        assert "7-day sign-in link" in field.help_text
        assert field.required is False

    def test_send_welcome_link_default_when_email_on(self, settings_email_on):
        """Checkbox defaults to True when email is enabled."""
        form = WhitelistForm()
        assert form.fields["send_welcome_link"].initial is True

    def test_send_welcome_link_default_when_email_off(self, settings):
        """Checkbox defaults to False when email is disabled."""
        settings.MAIL_ENABLED = False
        form = WhitelistForm()
        assert form.fields["send_welcome_link"].initial is False


# ===== Token Tests =====


@pytest.mark.django_db
class TestWelcomeTokens:
    def test_welcome_token_ttl_is_7_days(self, test_user):
        """Welcome tokens have 7-day TTL."""
        issue("welcome", test_user)
        token = OneTimeToken.objects.get(user=test_user, purpose="welcome")
        expected_expires = token.created + timedelta(days=7)
        assert abs((token.expires_at - expected_expires).total_seconds()) < 2

    def test_welcome_link_works_once(self, test_user, test_club):
        """Welcome link works once, then is consumed."""
        raw = issue("welcome", test_user, club=test_club)

        # First peek - should work
        token = peek(raw, "welcome")
        assert token is not None

        # First consume - should work
        consumed = consume(raw, "welcome")
        assert consumed is not None
        assert consumed.used_at is not None

        # Second peek - should be None (used)
        token = peek(raw, "welcome")
        assert token is None

        # Second consume - should be None
        consumed = consume(raw, "welcome")
        assert consumed is None

    def test_welcome_link_expires_after_7_days(self, test_user, monkeypatch):
        """Welcome link works just under 7 days and fails just over 7 days."""
        start = timezone.now()
        monkeypatch.setattr("django.utils.timezone.now", lambda: start)
        raw = issue("welcome", test_user)

        monkeypatch.setattr(
            "django.utils.timezone.now", lambda: start + timedelta(days=7, minutes=-1)
        )
        assert peek(raw, "welcome") is not None

        monkeypatch.setattr(
            "django.utils.timezone.now", lambda: start + timedelta(days=7, minutes=1)
        )
        assert peek(raw, "welcome") is None

    def test_resend_cancels_older_link(self, test_user, test_club):
        """Resending welcome email revokes older links."""
        raw1 = issue("welcome", test_user, club=test_club)
        raw2 = issue("welcome", test_user, club=test_club)

        # Both should be valid initially
        assert peek(raw1, "welcome") is not None
        assert peek(raw2, "welcome") is not None

        # Revoke older
        count = revoke_older("welcome", test_user, test_club)
        assert count == 2

        # Both should be revoked
        assert peek(raw1, "welcome") is None
        assert peek(raw2, "welcome") is None


# ===== Queue Email Tests =====


@pytest.mark.django_db
class TestWelcomeQueueEmail:
    def test_welcome_queued_when_email_on(self, test_club, test_user, settings_email_on):
        """Welcome email is queued when email is enabled."""
        result = queue_email(
            kind="welcome",
            to=test_user.email,
            club=test_club,
            subject="Welcome",
            text="Welcome text",
            html="<p>Welcome HTML</p>",
            user=test_user,
        )
        assert result.status == "queued"
        assert result.message is not None
        assert result.message.kind == "welcome"
        assert result.message.status == EmailMessage.Status.QUEUED

    def test_welcome_refused_for_do_not_email(self, test_club, test_user, settings_email_on):
        """Welcome email refused for do-not-email addresses."""
        from mail.suppression import suppress

        suppress(test_user.email, "manual")

        result = queue_email(
            kind="welcome",
            to=test_user.email,
            club=test_club,
            subject="Welcome",
            text="Welcome text",
            user=test_user,
        )
        assert result.status == "refused"
        assert result.message is None

    def test_welcome_refused_for_invalid_suffix(self, test_club, settings_email_on):
        """Welcome email refused for .invalid addresses."""
        result = queue_email(
            kind="welcome",
            to="test@invalid.invalid",
            club=test_club,
            subject="Welcome",
            text="Welcome text",
        )
        assert result.status == "refused"
        assert result.message is None

    def test_welcome_failed_when_email_off(self, test_club, test_user, settings):
        """Welcome email fails when email is disabled."""
        settings.MAIL_ENABLED = False
        result = queue_email(
            kind="welcome",
            to=test_user.email,
            club=test_club,
            subject="Welcome",
            text="Welcome text",
            user=test_user,
        )
        assert result.status == "failed"
        assert result.message is not None
        assert result.message.status == EmailMessage.Status.FAILED
        assert "RESEND_API_KEY" in result.message.last_error
        assert "site admin" in result.message.last_error


# ===== View Tests =====


@pytest.mark.django_db
class TestWelcomeSetPasswordView:
    def test_get_shows_form_when_token_valid(self, client, test_user, test_club):
        """GET shows password form when token is valid."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.get(url)
        assert response.status_code == 200
        assert "Set your password" in response.content.decode()
        assert (
            "valid" in response.content.decode().lower()
            or "password" in response.content.decode().lower()
        )

    def test_get_shows_error_when_token_invalid(self, client):
        """GET shows error when token is invalid."""
        url = reverse("mail_public:welcome_set_password", args=["invalid-token"])
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "Invalid or expired" in content

    def test_get_shows_error_when_token_expired(self, client, test_user):
        """GET shows error when token is expired."""
        raw = issue("welcome", test_user, ttl=timedelta(seconds=-1))
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "Invalid or expired" in content

    def test_get_never_changes_anything(self, client, test_user, test_club):
        """GET never consumes token or changes state."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])

        # GET multiple times
        client.get(url)
        client.get(url)

        # Token should still be valid
        token = peek(raw, "welcome")
        assert token is not None
        assert token.used_at is None

    def test_post_sets_password_and_consumes_token(self, client, test_user, test_club):
        """POST sets password, clears must_change_password, consumes token."""
        raw = issue("welcome", test_user, club=test_club)
        test_user.set_password("oldpassword")
        test_user.must_change_password = True
        test_user.save()

        url = reverse("mail_public:welcome_set_password", args=[raw])
        client.post(
            url,
            {
                "password": "NewPass123!",
                "confirm": "NewPass123!",
            },
            follow=True,
        )

        # The person is signed in
        assert client.session["_auth_user_id"] == str(test_user.pk)

        # Token should be consumed
        assert peek(raw, "welcome") is None

        # Password should be changed
        test_user.refresh_from_db()
        assert test_user.check_password("NewPass123!")
        assert not test_user.must_change_password

    def test_post_rejects_mismatched_passwords(self, client, test_user, test_club):
        """POST rejects mismatched passwords."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.post(
            url,
            {
                "password": "NewPass123!",
                "confirm": "DifferentPass123!",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "do not match" in content.lower()

    def test_post_rejects_weak_password(self, client, test_user, test_club):
        """POST rejects password that doesn't meet complexity requirements."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.post(
            url,
            {
                "password": "weak",
                "confirm": "weak",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "uppercase" in content.lower()
            or "lowercase" in content.lower()
            or "number" in content.lower()
            or "special" in content.lower()
        )

    def test_post_rejects_reused_password(self, client, test_user, test_club):
        """POST rejects recently used password."""
        from django.contrib.auth.hashers import make_password

        from accounts.models import PasswordHistory

        # Add a password to history
        PasswordHistory.objects.create(user=test_user, password_hash=make_password("OldPass123!"))

        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.post(
            url,
            {
                "password": "OldPass123!",
                "confirm": "OldPass123!",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "Not one of your last 5 passwords." in content
        assert "Not met" in content

    def test_post_rejects_too_short_password(self, client, test_user, test_club):
        """POST rejects password shorter than 8 characters (Aa1!)."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.post(
            url,
            {
                "password": "Aa1!",
                "confirm": "Aa1!",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Token should not be consumed
        assert peek(raw, "welcome") is not None
        # Should contain min length error
        assert "too short" in content.lower() or "at least 8" in content.lower()

    def test_post_rejects_common_password(self, client, test_user, test_club):
        """POST rejects common password (Password1!)."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.post(
            url,
            {
                "password": "Password1!",
                "confirm": "Password1!",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Token should not be consumed
        assert peek(raw, "welcome") is not None
        # Should contain common password error
        assert "too common" in content.lower() or "common" in content.lower()

    def test_post_rejects_numeric_only_password(self, client, test_user, test_club):
        """POST rejects numeric-only password (12345678)."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        response = client.post(
            url,
            {
                "password": "12345678",
                "confirm": "12345678",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Token should not be consumed
        assert peek(raw, "welcome") is not None
        # Should contain numeric-only error (also fails complexity, so either message is fine)
        assert (
            "entirely numeric" in content.lower()
            or "number" in content.lower()
            or "digit" in content.lower()
        )

    def test_post_rejects_similar_to_email(self, client, test_user, test_club):
        """POST rejects password similar to user's email."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        # Password based on email
        response = client.post(
            url,
            {
                "password": "test@example.com1A!",
                "confirm": "test@example.com1A!",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Token should not be consumed
        assert peek(raw, "welcome") is not None
        # Should contain similarity error
        assert "Not too close to your email or name." in content
        assert "Not met" in content

    def test_post_shows_each_message_once(self, client, test_user, test_club):
        """Multiple validation failures show each message once."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])
        # Password that fails multiple validators: too short, common, numeric
        response = client.post(
            url,
            {
                "password": "123",
                "confirm": "123",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Token should not be consumed
        assert peek(raw, "welcome") is not None
        # One summary line, and each rule shown once
        assert content.count("does not meet the rules marked Not met") == 1
        assert content.count("At least 8 characters.") == 1

    def test_post_strong_password_works(self, client, test_user, test_club):
        """Strong password still works and resets successfully."""
        raw = issue("welcome", test_user, club=test_club)
        test_user.set_password("oldpassword")
        test_user.must_change_password = True
        test_user.save()

        url = reverse("mail_public:welcome_set_password", args=[raw])
        client.post(
            url,
            {
                "password": "Zq7!vLm#2pXe",
                "confirm": "Zq7!vLm#2pXe",
            },
            follow=True,
        )

        # The person is signed in
        assert client.session["_auth_user_id"] == str(test_user.pk)

        # Token should be consumed
        assert peek(raw, "welcome") is None

        # Password should be changed
        test_user.refresh_from_db()
        assert test_user.check_password("Zq7!vLm#2pXe")
        assert not test_user.must_change_password

    def test_post_rejects_last_5_passwords(self, client, test_user, test_club):
        """POST rejects any of the last 5 passwords."""
        from django.contrib.auth.hashers import make_password

        from accounts.models import PasswordHistory

        # Add 5 passwords to history
        for i in range(5):
            PasswordHistory.objects.create(
                user=test_user, password_hash=make_password(f"OldPass{i}!")
            )

        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])

        # Should reject each of the 5
        for i in range(5):
            response = client.post(
                url,
                {
                    "password": f"OldPass{i}!",
                    "confirm": f"OldPass{i}!",
                },
            )
            assert response.status_code == 200
            content = response.content.decode()
            assert "Not one of your last 5 passwords." in content
            assert "Not met" in content
            # Token should not be consumed
            assert peek(raw, "welcome") is not None

        # Should accept a new password
        response = client.post(
            url,
            {
                "password": "NewPass123!",
                "confirm": "NewPass123!",
            },
            follow=True,
        )
        assert client.session["_auth_user_id"] == str(test_user.pk)
        assert peek(raw, "welcome") is None

    def test_post_token_used_once(self, client, test_user, test_club):
        """Token can only be used once."""
        raw = issue("welcome", test_user, club=test_club)
        url = reverse("mail_public:welcome_set_password", args=[raw])

        # First POST succeeds
        client.post(url, {"password": "NewPass123!", "confirm": "NewPass123!"})

        # Second POST fails
        response = client.post(url, {"password": "AnotherPass123!", "confirm": "AnotherPass123!"})
        assert response.status_code == 200
        content = response.content.decode()
        assert "already been used" in content.lower() or "expired" in content.lower()

    def test_no_password_in_any_payload(self, client, test_user, test_club, settings_email_on):
        """No password appears in any email payload."""
        raw = issue("welcome", test_user, club=test_club)

        from mail.builders import render_email

        subject, text, html = render_email(
            "welcome",
            "welcome",
            {
                "subject": f"Welcome to {test_club.name}",
                "user": test_user,
                "club": test_club,
                "welcome_link": f"http://testserver/mail/welcome/{raw}/",
            },
            test_club,
        )

        # Check no password in email content
        assert "password" not in text.lower() or "set your password" in text.lower()
        assert "password" not in html.lower() or "set your password" in html.lower()
        assert test_user.password not in text
        assert test_user.password not in html


@pytest.mark.django_db
class TestWelcomeShowLinkView:
    def test_admin_can_show_fresh_link_for_failed_message(
        self, client_with_admin, test_club, test_user
    ):
        """Admin can show fresh link for failed welcome message."""
        Membership.objects.create(user=test_user, club=test_club)
        test_user.must_change_password = True
        test_user.save()
        # Create a failed welcome message
        message = EmailMessage.objects.create(
            club=test_club,
            user=test_user,
            kind=EmailMessage.Kind.WELCOME,
            to_address=test_user.email,
            subject="Welcome",
            status=EmailMessage.Status.FAILED,
            last_error=(
                "Email is disabled because RESEND_API_KEY is not configured. "
                "A site admin needs to set it to enable outgoing email."
            ),
        )

        url = reverse("mail:welcome_show_link", args=[test_club.slug, message.pk])
        response = client_with_admin.post(url, follow=True)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Welcome email resent" in content or "Fresh sign-in link" in content
        assert "mail/welcome/" in content

    def test_admin_cannot_show_link_for_sent_message(self, client_with_admin, test_club, test_user):
        """Admin cannot show link for already sent message."""
        message = EmailMessage.objects.create(
            club=test_club,
            user=test_user,
            kind=EmailMessage.Kind.WELCOME,
            to_address=test_user.email,
            subject="Welcome",
            status=EmailMessage.Status.SENT,
        )

        url = reverse("mail:welcome_show_link", args=[test_club.slug, message.pk])
        response = client_with_admin.post(url, follow=True)

        # Should redirect with error
        assert response.redirect_chain[-1][0].endswith(
            reverse("accounts:whitelist", args=[test_club.slug])
        )

    def test_admin_only_for_that_club(self, client_with_admin, admin_user, test_user):
        """Admin of one club cannot show link for another club's message."""
        club1 = Club.objects.create(name="Club 1", slug="club-1")
        club2 = Club.objects.create(name="Club 2", slug="club-2")
        Membership.objects.create(user=admin_user, club=club1, is_club_admin=True)
        Membership.objects.create(user=test_user, club=club2)

        message = EmailMessage.objects.create(
            club=club2,
            user=test_user,
            kind=EmailMessage.Kind.WELCOME,
            to_address=test_user.email,
            subject="Welcome",
            status=EmailMessage.Status.FAILED,
        )

        url = reverse("mail:welcome_show_link", args=[club1.slug, message.pk])
        response = client_with_admin.post(url)
        assert response.status_code == 404

    def test_never_cached(self, client_with_admin, test_club, test_user):
        """Response is never cached."""
        Membership.objects.create(user=test_user, club=test_club)
        test_user.must_change_password = True
        test_user.save()
        message = EmailMessage.objects.create(
            club=test_club,
            user=test_user,
            kind=EmailMessage.Kind.WELCOME,
            to_address=test_user.email,
            subject="Welcome",
            status=EmailMessage.Status.FAILED,
        )

        url = reverse("mail:welcome_show_link", args=[test_club.slug, message.pk])
        response = client_with_admin.post(url)

        assert "Cache-Control" in response.headers
        assert (
            "no-cache" in response.headers["Cache-Control"]
            or "no-store" in response.headers["Cache-Control"]
        )

    def _post_and_expect_refusal(self, client, club, user, status):
        """POST the show-link URL and check that nothing about the account changed."""
        message = EmailMessage.objects.create(
            club=club,
            user=user,
            kind=EmailMessage.Kind.WELCOME,
            to_address=user.email,
            subject=f"You've been added to {club.name}",
            status=status,
        )
        url = reverse("mail:welcome_show_link", args=[club.slug, message.pk])
        response = client.post(url, follow=True)

        assert response.redirect_chain[-1][0].endswith(
            reverse("accounts:whitelist", args=[club.slug])
        )
        content = response.content.decode()
        assert "You cannot show a sign-in link for this account." in content
        assert "mail/welcome/" not in content
        assert not OneTimeToken.objects.filter(user=user).exists()
        assert EmailMessage.objects.filter(user=user).count() == 1

    @pytest.mark.story("E3")
    @pytest.mark.parametrize("status", [EmailMessage.Status.FAILED, EmailMessage.Status.BOUNCED])
    def test_refused_for_account_with_own_password(
        self, client_with_admin, test_club_with_user, test_user, status
    ):
        """An existing account added to the club keeps control of its password."""
        assert not test_user.must_change_password
        self._post_and_expect_refusal(client_with_admin, test_club_with_user, test_user, status)

    @pytest.mark.story("E3")
    @pytest.mark.parametrize("must_change", [False, True])
    def test_refused_for_site_admin_account(
        self, client_with_admin, test_club, site_admin, must_change
    ):
        """A club admin never gets a link for a site admin's account."""
        Membership.objects.create(user=site_admin, club=test_club)
        site_admin.must_change_password = must_change
        site_admin.save()
        self._post_and_expect_refusal(
            client_with_admin, test_club, site_admin, EmailMessage.Status.FAILED
        )

    @pytest.mark.story("E3")
    def test_refused_for_member_of_another_club(
        self, client_with_admin, test_club_with_user, test_user, other_club
    ):
        """The admin must administer every club the account is in, as for a password reset."""
        Membership.objects.create(user=test_user, club=other_club)
        test_user.must_change_password = True
        test_user.save()
        self._post_and_expect_refusal(
            client_with_admin, test_club_with_user, test_user, EmailMessage.Status.FAILED
        )


@pytest.mark.django_db
class TestWelcomeResendView:
    @pytest.mark.story("U1436")
    def test_admin_can_resend_welcome(
        self, client_with_admin, test_club_with_user, test_user, settings_email_on
    ):
        """Admin can resend welcome email from People page."""
        # Create a membership without a welcome message (simulating existing member)
        test_user.must_change_password = True
        test_user.save()
        membership = Membership.objects.get(user=test_user, club=test_club_with_user)

        url = reverse("mail:welcome_resend", args=[test_club_with_user.slug])
        response = client_with_admin.post(url, {"membership_pk": membership.pk}, follow=True)

        assert response.redirect_chain[-1][0].endswith(
            reverse("accounts:index", args=[test_club_with_user.slug])
        )
        # Check a welcome message was queued
        assert EmailMessage.objects.filter(user=test_user, kind=EmailMessage.Kind.WELCOME).exists()
        texts = [str(m) for m in response.context["messages"]]
        assert any(t.startswith("New sign-in link queued for") for t in texts)
        assert not any("emailed" in t for t in texts)

    def test_resend_revokes_older_links(
        self, client_with_admin, test_club_with_user, test_user, settings_email_on
    ):
        """Resend revokes older welcome links."""
        # Issue some tokens first
        test_user.must_change_password = True
        test_user.save()
        raw1 = issue("welcome", test_user, club=test_club_with_user)
        raw2 = issue("welcome", test_user, club=test_club_with_user)
        assert peek(raw1, "welcome") is not None
        assert peek(raw2, "welcome") is not None

        membership = Membership.objects.get(user=test_user, club=test_club_with_user)
        url = reverse("mail:welcome_resend", args=[test_club_with_user.slug])
        client_with_admin.post(url, {"membership_pk": membership.pk})

        # Old tokens should be revoked
        assert peek(raw1, "welcome") is None
        assert peek(raw2, "welcome") is None

        # New token should exist
        new_messages = EmailMessage.objects.filter(
            user=test_user, kind=EmailMessage.Kind.WELCOME
        ).order_by("-created")
        assert new_messages.count() >= 1


@pytest.mark.django_db
class TestExistingAccountAddedToClub:
    def test_existing_account_gets_invitation_email_with_accept_link(
        self, client_with_admin, test_club, test_user, settings_email_on
    ):
        """Existing account added to club gets an invitation offer, not an instant membership."""
        # User already exists and is member of another club
        other_club = Club.objects.create(name="Other Club", slug="other-club")
        Membership.objects.create(user=test_user, club=other_club)

        # Add to test_club via whitelist
        url = reverse("accounts:whitelist", args=[test_club.slug])
        response = client_with_admin.post(
            url,
            {
                "email": test_user.email,
                "display_name": "Test User",
                "is_club_admin": False,
                "is_game_master": False,
                "character_name": "",
                "send_welcome_link": True,
            },
            follow=True,
        )

        assert response.redirect_chain[-1][0].endswith(
            reverse("accounts:whitelist", args=[test_club.slug])
        )

        # No instant membership: an email offer is created instead.
        assert Membership.objects.filter(user=test_user, club=test_club).count() == 0
        offer = JoinRequest.objects.get(
            club=test_club, user=test_user, source=JoinRequest.Source.EMAIL
        )
        assert offer.status == JoinRequest.Status.PENDING

        # The admin sees the offer message.
        assert f"We asked {test_user.email} to join." in response.content.decode()

        # The email is an invitation with an accept link.
        message = EmailMessage.objects.get(
            club=test_club, user=test_user, kind=EmailMessage.Kind.WELCOME
        )
        assert message.payload is not None
        assert message.subject == f"{test_club.name} invited you to join"
        assert reverse("offer_accept", args=[offer.pk]) in message.payload.text

    def test_refused_queue_shows_reason_and_temp_password(
        self, client_with_admin, test_club, settings
    ):
        """When queue_email refuses, admin sees reason and temporary password."""
        settings.MAIL_ENABLED = False

        url = reverse("accounts:whitelist", args=[test_club.slug])
        response = client_with_admin.post(
            url,
            {
                "email": "newuser@example.com",
                "display_name": "New User",
                "is_club_admin": False,
                "is_game_master": False,
                "character_name": "",
                "send_welcome_link": True,
            },
        )

        # Should show the whitelist page with temp password
        assert response.status_code == 200
        content = response.content.decode()
        assert "temporary password" in content.lower() or "temp_password" in content.lower()


# ===== Password Validator Tests =====


@pytest.mark.django_db
class TestPasswordValidators:
    def test_complexity_validator(self):
        """ComplexityValidator requires uppercase, lowercase, digit, special."""
        validator = ComplexityValidator()

        # Valid password
        validator.validate("ValidPass123!")

        # Missing uppercase
        with pytest.raises(Exception) as exc:
            validator.validate("validpass123!")
        assert "uppercase" in str(exc.value).lower()

        # Missing lowercase
        with pytest.raises(Exception) as exc:
            validator.validate("VALIDPASS123!")
        assert "lowercase" in str(exc.value).lower()

        # Missing digit
        with pytest.raises(Exception) as exc:
            validator.validate("ValidPass!")
        assert "number" in str(exc.value).lower() or "digit" in str(exc.value).lower()

        # Missing special
        with pytest.raises(Exception) as exc:
            validator.validate("ValidPass123")
        assert "special" in str(exc.value).lower()

    def test_password_history_validator(self, test_user):
        """PasswordHistoryValidator rejects last 5 passwords."""
        from django.contrib.auth.hashers import make_password

        from accounts.models import PasswordHistory

        validator = PasswordHistoryValidator()

        # Add 5 passwords to history
        for i in range(5):
            PasswordHistory.objects.create(
                user=test_user, password_hash=make_password(f"OldPass{i}!")
            )

        # Should reject any of the 5
        for i in range(5):
            with pytest.raises(Exception) as exc:
                validator.validate(f"OldPass{i}!", test_user)
            assert "recently" in str(exc.value).lower() or "reused" in str(exc.value).lower()

        # Should accept new password
        validator.validate("NewPass123!", test_user)


@pytest.fixture
def clean_cache(settings):
    """Use a real cache, so the send limit counts."""
    from django.core.cache import cache

    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "welcome-limit-tests",
        }
    }
    cache.clear()
    yield
    cache.clear()


def _texts(response):
    return " ".join(str(m) for m in response.context["messages"])


@pytest.mark.django_db
@pytest.mark.story("U520")
class TestWelcomeSendLimit:
    def test_fourth_send_refused_across_both_views(
        self, client_with_admin, test_club_with_user, test_user, settings_email_on, clean_cache
    ):
        test_user.must_change_password = True
        test_user.save()
        membership = Membership.objects.get(user=test_user, club=test_club_with_user)
        resend = reverse("mail:welcome_resend", args=[test_club_with_user.slug])
        for _ in range(2):
            client_with_admin.post(resend, {"membership_pk": membership.pk})
        msg = EmailMessage.objects.create(
            club=test_club_with_user,
            user=test_user,
            kind=EmailMessage.Kind.WELCOME,
            to_address=test_user.email,
            status=EmailMessage.Status.FAILED,
        )
        show = reverse("mail:welcome_show_link", args=[test_club_with_user.slug, msg.pk])
        assert client_with_admin.post(show).status_code == 200
        raw = issue("welcome", test_user, club=test_club_with_user)
        before = EmailMessage.objects.filter(user=test_user, kind="welcome").count()

        response = client_with_admin.post(resend, {"membership_pk": membership.pk}, follow=True)
        assert "already got 3 sign-in emails" in _texts(response)
        assert EmailMessage.objects.filter(user=test_user, kind="welcome").count() == before
        assert peek(raw, "welcome") is not None

        refused = client_with_admin.post(show, follow=True)
        assert "already got 3 sign-in emails" in _texts(refused)
        assert peek(raw, "welcome") is not None


@pytest.mark.story("U925")
@pytest.mark.django_db
def test_welcome_page_lists_password_rules(client, test_user, test_club):
    raw = issue("welcome", test_user, club=test_club)
    response = client.get(reverse("mail_public:welcome_set_password", args=[raw]))
    body = response.content.decode()
    assert "At least 8 characters." in body
    assert "At least one uppercase letter." in body
    assert "Not met" not in body
    assert 'aria-describedby="id_password_helptext"' in body
    assert 'id="id_password_helptext"' in body


@pytest.mark.story("U1375")
def test_welcome_weak_password_marks_failed_rules(client, test_user, test_club):
    raw = issue("welcome", test_user, club=test_club)
    response = client.post(
        reverse("mail_public:welcome_set_password", args=[raw]),
        {"password": "abcdefgh", "confirm": "abcdefgh"},
    )
    body = response.content.decode()
    assert '<li class="text-danger">' in body
    assert "<strong>Not met</strong>" in body
    assert "Met" in body
    assert "does not meet the rules marked Not met" in body
    assert 'aria-describedby="id_password_helptext"' in body
