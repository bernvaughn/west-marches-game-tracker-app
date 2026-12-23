"""Tests for change email (E9)."""

import re
from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from accounts.models import Club, Membership, User, WhitelistEntry
from mail.models import EmailMessage, OneTimeToken

pytestmark = [pytest.mark.django_db, pytest.mark.story("E9")]

PW = "pw"

EMAIL_CHANGE_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "email-change-tests",
    }
}


# ===== Fixtures =====


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def club_admin_user(db):
    return User.objects.create_user("admin@test.com", password="pw", display_name="Admin")


@pytest.fixture
def club_admin(club, club_admin_user):
    return Membership.objects.create(user=club_admin_user, club=club, is_club_admin=True)


@pytest.fixture
def player_user(db):
    return User.objects.create_user("player@test.com", password="pw", display_name="Player")


@pytest.fixture
def player(club, player_user):
    return Membership.objects.create(user=player_user, club=club)


@pytest.fixture
def another_user(db):
    return User.objects.create_user("other@test.com", password="pw", display_name="Other")


# ===== Club view tests =====


def test_change_email_get_requires_member(player, login, club):
    """Only club members can access the change email view."""
    url = reverse("mail:change_email", args=[club.slug])
    c = login(player.user)
    r = c.get(url)
    assert r.status_code == 200


def test_change_email_get_shows_current_email(player, login, club):
    """GET shows the current email address."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    assert "player@test.com" in r.content.decode()


def test_change_email_post_same_email_rejected(player, login, club):
    """Submitting the same email is rejected."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "player@test.com", "current_password": PW})
    assert r.status_code == 400
    body = r.content.decode()
    assert "already your email" in body.lower()


def test_change_email_post_invalid_email_rejected(player, login, club):
    """Invalid email format is rejected."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "not-an-email", "current_password": PW})
    assert r.status_code == 400
    body = r.content.decode()
    assert "valid email" in body.lower()


def test_change_email_post_blank_rejected(player, login, club):
    """Blank email is rejected."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "", "current_password": PW})
    assert r.status_code == 400
    body = r.content.decode()
    assert "enter an email" in body.lower()


def test_change_email_post_issues_token_and_queues_email(player, login, club, settings):
    """Valid new email issues token and queues confirmation email to new address."""
    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})
    assert r.status_code == 200
    body = r.content.decode()
    assert "we sent a confirmation link" in body.lower()

    # Token should exist
    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is not None
    assert token.extra.get("new_email") == "new@test.com"
    assert token.extra.get("old_email") == "player@test.com"

    # Email should be queued to NEW address
    msg = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com").first()
    assert msg is not None
    assert msg.status == EmailMessage.Status.QUEUED
    assert msg.payload is not None


def test_change_email_post_user_not_logged_in_uses_neutral_answer(player, login, club, settings):
    """If email belongs to another account, shows neutral answer and sends nothing."""
    # Create another user with that email
    User.objects.create_user("new@test.com", password="pw")

    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})
    assert r.status_code == 200
    body = r.content.decode()
    assert "we sent a confirmation link" in body.lower()

    # No token should be created
    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is None

    # No email should be queued
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com")
    assert msgs.count() == 0


def test_change_email_post_case_insensitive_duplicate_caught(player, login, club, settings):
    """Case-insensitive duplicate emails are caught."""
    # Create another user with different case
    User.objects.create_user("NEW@test.com", password="pw")

    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})  # lowercase
    assert r.status_code == 200
    body = r.content.decode()
    assert "we sent a confirmation link" in body.lower()

    # No token should be created
    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is None


def test_change_email_email_off_neutral_answer(player, login, club, settings):
    """When email is off, shows neutral answer (no error)."""
    settings.MAIL_ENABLED = False
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})
    assert r.status_code == 200
    body = r.content.decode()
    assert "we sent a confirmation link" in body.lower()

    # No email queued
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com")
    assert msgs.count() == 0


def test_change_email_suppressed_address_neutral_answer(player, login, club, settings):
    """Suppressed address gets neutral answer."""
    from mail.suppression import suppress

    suppress("new@test.com", "bounce")

    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})
    assert r.status_code == 200
    body = r.content.decode()
    assert "we sent a confirmation link" in body.lower()

    # No email queued
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com")
    assert msgs.count() == 0


def test_change_email_whitelist_unchanged(player, login, club, settings):
    """Whitelist entries are not modified when email changes."""
    # Create a whitelist entry for the old email
    WhitelistEntry.objects.create(club=club, email="player@test.com")

    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})
    assert r.status_code == 200

    # Complete the confirmation flow
    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is not None

    # For now just check whitelist still exists with old email
    assert WhitelistEntry.objects.filter(club=club, email="player@test.com").exists()


# ===== ConfirmEmailView tests =====


def test_confirm_email_get_shows_page(player, login, club):
    """GET shows confirmation page with new email."""
    # Create a token manually
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "new@test.com" in body
    assert "player@test.com" in body
    assert "Confirm change" in body


def test_confirm_email_get_invalid_token(player, login, club):
    """GET with invalid token shows error."""
    url = reverse("mail_public:confirm_email", args=["invalid-token"])
    r = login(player.user).get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Invalid or expired" in body


def test_confirm_email_get_expired_token(player, login, club):
    """GET with expired token shows error."""
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, ttl=timedelta(seconds=-1), extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Invalid or expired" in body


def test_confirm_email_get_wrong_user(player, login, club, another_user):
    """GET with token for different user shows error."""
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "other@test.com"}
    raw = issue("email_change", another_user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "different account" in body.lower()


def test_confirm_email_post_consumes_token_and_changes_email(player, login, club, settings):
    """POST consumes token, changes email, sends notice to old address."""
    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).post(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "changed successfully" in body.lower()
    assert "new@test.com" in body

    # User email should be changed
    player.user.refresh_from_db()
    assert player.user.email == "new@test.com"

    # Token should be consumed
    token = OneTimeToken.objects.get(user=player.user, purpose="email_change")
    assert token.used_at is not None

    # Email changed notice should be queued to OLD address
    msg = EmailMessage.objects.filter(kind="email_change", to_address="player@test.com").first()
    assert msg is not None
    assert msg.status == EmailMessage.Status.QUEUED


def test_confirm_email_post_token_single_use(player, login, club, settings):
    """Token can only be used once."""
    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    # First use
    r1 = login(player.user).post(url)
    assert r1.status_code == 200

    # Second use should fail
    r2 = login(player.user).post(url)
    assert r2.status_code == 200
    body = r2.content.decode()
    assert "Invalid or expired" in body


def test_confirm_email_post_expired_token(player, login, club, settings):
    """Expired token cannot be used."""
    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, ttl=timedelta(seconds=-1), extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).post(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Invalid or expired" in body


def test_confirm_email_post_address_already_in_use_neutral(
    player, login, club, settings, another_user
):
    """If new email is now used by another account, neutral answer, no change."""
    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "other@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).post(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "not already in use" in body.lower()

    # User email should NOT be changed
    player.user.refresh_from_db()
    assert player.user.email == "player@test.com"

    # No email should be sent to old address
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="player@test.com")
    assert msgs.count() == 0


def test_confirm_email_post_case_insensitive_in_use(player, login, club, settings):
    """Case-insensitive check for address in use at confirmation time."""
    # Create user with different case
    User.objects.create_user("NEW@test.com", password="pw")

    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).post(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "not already in use" in body.lower()

    # User email should NOT be changed
    player.user.refresh_from_db()
    assert player.user.email == "player@test.com"


def test_confirm_email_post_sends_notice_to_old_address(player, login, club, settings):
    """After confirmation, old address gets 'email changed' notice."""
    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).post(url)
    assert r.status_code == 200

    # Check notice sent to old address
    msg = EmailMessage.objects.filter(kind="email_change", to_address="player@test.com").first()
    assert msg is not None
    assert "changed" in msg.subject.lower()

    # Payload should have the notice content
    assert msg.payload is not None
    assert "player@test.com" in msg.payload.text
    assert "new@test.com" in msg.payload.text


@pytest.mark.story("U953")
def test_confirm_email_post_signs_out_every_session(player, login, club, settings, another_user):
    """After confirmation, every session of the person ends. Other people stay signed in."""
    settings.MAIL_ENABLED = True
    from django.contrib.sessions.models import Session

    from mail.tokens import issue, peek

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)
    reset = issue("password_reset", player.user)
    client_a = login(player.user)
    client_b = login(player.user)
    client_other = login(another_user)
    keys = [c.session.session_key for c in (client_a, client_b, client_other)]

    r = client_a.post(reverse("mail_public:confirm_email", args=[raw]))
    assert r.status_code == 200

    assert not Session.objects.filter(session_key=keys[0]).exists()
    assert not Session.objects.filter(session_key=keys[1]).exists()
    assert Session.objects.filter(session_key=keys[2]).exists()
    assert peek(reset, "password_reset") is None


def test_confirm_email_whitelist_entries_unchanged(player, login, club, settings):
    """Whitelist entries are unchanged after email change."""
    # Create whitelist entry for old email
    WhitelistEntry.objects.create(club=club, email="player@test.com")

    settings.MAIL_ENABLED = True
    from mail.tokens import issue

    extra = {"new_email": "new@test.com", "old_email": "player@test.com"}
    raw = issue("email_change", player.user, club=club, extra=extra)

    url = reverse("mail_public:confirm_email", args=[raw])
    r = login(player.user).post(url)
    assert r.status_code == 200

    # Whitelist should still have old email (not updated)
    assert WhitelistEntry.objects.filter(club=club, email="player@test.com").exists()
    assert not WhitelistEntry.objects.filter(club=club, email="new@test.com").exists()


def test_confirm_email_token_24_hour_expiry(player, login, club, settings):
    """Token expires after 24 hours."""
    from mail.tokens import TTLS

    assert TTLS["email_change"] == timedelta(hours=24)


# ===== Navigation test =====


def test_change_email_nav_entry_registered(club_admin, login, club):
    """Nav entry 'My email address' appears in account group for members."""
    c = login(club_admin.user)
    url = reverse("accounts:index", args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "My email address" in body
    assert reverse("mail:change_email", args=[club.slug]) in body


# ===== Design system tests =====


def test_change_email_get_design_system(player, login, club):
    """GET shows design-system page: title, h1, back link, btn-primary, cancel, warning alert."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    # Title block
    assert "Change email address - Test Club" in body
    # Exactly one h1 from page_header
    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0].get_text(strip=True) == "Change email address"
    # h1 inside wm-page-header
    assert h1s[0].find_parent(class_="wm-page-header") is not None

    # Back link
    back_link = soup.find(class_="wm-back-link")
    assert back_link is not None
    assert "Back to email settings" in back_link.get_text(strip=True)
    assert back_link["href"] == reverse("mail:preferences", args=[club.slug])

    # One btn-primary (Send confirmation link)
    primary_btns = soup.find_all(class_="btn-primary")
    visible_primary = [
        b
        for b in primary_btns
        if b.get("style") != "display: none" and "d-none" not in b.get("class", [])
    ]
    assert len(visible_primary) == 1
    assert "Send confirmation link" in visible_primary[0].get_text(strip=True)

    # Cancel button (btn-outline-secondary)
    cancel_btns = soup.find_all(class_="btn-outline-secondary")
    cancel_link = None
    for btn in cancel_btns:
        if "Cancel" in btn.get_text(strip=True):
            cancel_link = btn
            break
    assert cancel_link is not None
    assert cancel_link["href"] == reverse("mail:preferences", args=[club.slug])

    # Warning alert for sign-in email note
    warning_alerts = soup.find_all(class_="wm-alert--warning")
    assert len(warning_alerts) == 1
    assert "changes the email you use to sign in" in warning_alerts[0].get_text()

    # No Tailwind-style classes in the main content (excluding base.html framework classes)
    # Extract main content area to avoid false positives from base.html
    page_header = soup.find(class_="wm-page-header")
    main_content = soup.find("main") or page_header.find_parent() if page_header else soup
    main_html = str(main_content)

    tailwind_patterns = [
        r"\bpx-\d",
        r"\bpy-\d",
        r"\bbg-(blue|gray|amber|red|green)-\d",
        r"\bborder-(gray|blue)-\d",
        r"\btext-(gray|blue|white|amber|red|green)-\d",
        r"\brounded-(md|lg)",
        r"\bshadow-sm",
        r"\bfocus:ring-\d",
        r"\bfocus:border-",
        r"\bhover:bg-",
        r"\binline-flex",
        r"\bitems-center",
        r"\bjustify-center",
        r"\bflex\b",
        r"\bgap-\d",
        r"\bspace-y-\d",
        r"\bmax-w-",
        r"\bcontainer\b",
        r"\bmx-auto\b",
    ]
    for pattern in tailwind_patterns:
        matches = re.findall(pattern, main_html)
        assert not matches, f"Tailwind pattern {pattern} found in main content: {matches}"

    # Current email shown in card
    assert "player@test.com" in body
    assert "<strong>player@test.com</strong>" in body.replace(" ", "")

    # Confirmation note
    assert "confirmation link will be sent" in body.lower()


def test_change_email_post_invalid_email_shows_inline_error(player, login, club):
    """POST with invalid email shows inline error in wm-field-error."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "not-an-email", "current_password": PW})
    assert r.status_code == 400
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    # Error should be in wm-field-error
    field_errors = soup.find_all(class_="wm-field-error")
    assert len(field_errors) >= 1
    error_text = " ".join(e.get_text(strip=True) for e in field_errors)
    assert "valid email" in error_text.lower()

    # Input should have aria-invalid or is-invalid
    email_input = soup.find("input", {"name": "new_email"})
    assert email_input is not None
    assert email_input.get("aria-invalid") == "true" or "is-invalid" in email_input.get("class", [])


def test_change_email_post_same_email_shows_inline_error(player, login, club):
    """POST with same email shows inline error."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "player@test.com", "current_password": PW})
    assert r.status_code == 400
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    field_errors = soup.find_all(class_="wm-field-error")
    assert len(field_errors) >= 1
    error_text = " ".join(e.get_text(strip=True) for e in field_errors)
    assert "already your email" in error_text.lower()


def test_change_email_post_success_message_shows_once(player, login, club, settings):
    """POST success shows success message once."""
    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": PW})
    assert r.status_code == 200
    body = r.content.decode()

    # Success message should appear exactly once
    count = body.lower().count("we sent a confirmation link")
    assert count == 1

    # Token should exist
    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is not None


def test_change_email_no_tailwind_classes_in_body(player, login, club):
    """No Tailwind utility classes remain in the rendered page."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    # Check for common Tailwind patterns that should not be present in main content
    page_header = soup.find(class_="wm-page-header")
    main_content = soup.find("main") or page_header.find_parent() if page_header else soup
    main_html = str(main_content)

    forbidden = [
        r"\bpx-\d",
        r"\bpy-\d",
        r"\bbg-(blue|gray|amber|red|green|slate|zinc|neutral|stone)-\d",
        r"\bborder-(gray|blue|slate|zinc|neutral|stone)-\d",
        r"\btext-(gray|blue|white|amber|red|green|slate|zinc|neutral|stone)-\d",
        r"\brounded-(md|lg|sm|xl)",
        r"\bshadow-(sm|md|lg|xl)",
        r"\bfocus:ring-\d",
        r"\bfocus:border-",
        r"\bhover:bg-",
        r"\binline-flex",
        r"\bmax-w-",
        r"\bcontainer\b",
        r"\bmx-auto\b",
        r"\bspace-y-\d",
        r"\bgap-\d",
        r"\bflex\b(?!-)",
        r"\bgrid\b",
    ]
    for pattern in forbidden:
        matches = re.findall(pattern, main_html)
        # Allow 'flex' in 'flex-wrap' etc but not standalone utility
        if pattern == r"\bflex\b(?!-)":
            # Check for standalone flex utility class
            standalone_flex = re.findall(r"(?:^|\s)flex(?:\s|$)", main_html)
            assert not standalone_flex, "Standalone 'flex' utility class found"
        else:
            assert not matches, f"Forbidden Tailwind pattern {pattern} found: {matches}"


# ===== Current password field tests =====


def test_change_email_get_has_current_password_field(club, player, login):
    """GET form renders a current-password field."""
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    pw_input = soup.find("input", {"name": "current_password"})
    assert pw_input is not None
    assert pw_input.get("type") == "password"
    assert pw_input.get("autocomplete") == "current-password"


def test_change_email_post_wrong_password(club, player, login, settings):
    """Wrong password: 400, field error, no token, no mail, password not echoed."""
    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": "wrong"})
    assert r.status_code == 400
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    field_errors = soup.find_all(class_="wm-field-error")
    error_text = " ".join(e.get_text(strip=True) for e in field_errors)
    assert "That password is not correct." in error_text

    # Password value is not echoed in the body
    assert "wrong" not in body

    # No token issued
    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is None

    # No email queued
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com")
    assert msgs.count() == 0


def test_change_email_post_missing_password(club, player, login, settings):
    """Missing current password: 400, no token or mail."""
    settings.MAIL_ENABLED = True
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com"})
    assert r.status_code == 400
    body = r.content.decode()
    assert "Enter your current password" in body

    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is None
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com")
    assert msgs.count() == 0


def test_change_email_post_wrong_password_duplicate_email_no_oracle(club, player, login, settings):
    """Wrong password for an address used by another account: password error, no neutral message."""
    settings.MAIL_ENABLED = True
    User.objects.create_user("new@test.com", password="pw")
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    r = c.post(url, {"new_email": "new@test.com", "current_password": "wrong"})
    assert r.status_code == 400
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")

    field_errors = soup.find_all(class_="wm-field-error")
    error_text = " ".join(e.get_text(strip=True) for e in field_errors)
    assert "That password is not correct." in error_text
    assert "not already in use" not in body.lower()

    token = OneTimeToken.objects.filter(user=player.user, purpose="email_change").first()
    assert token is None
    msgs = EmailMessage.objects.filter(kind="email_change", to_address="new@test.com")
    assert msgs.count() == 0


# ===== Rate limit tests =====


@pytest.mark.story("E9")
@override_settings(CACHES=EMAIL_CHANGE_CACHE_SETTINGS)
def test_change_email_rate_limit_fourth_post_is_429(club, player, login):
    """3 POSTs pass, the 4th returns the styled 429 page."""
    cache.clear()
    client = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    for i in range(3):
        r = client.post(url, {"new_email": f"limit{i}@test.com", "current_password": PW})
        assert r.status_code == 200, f"POST {i} failed: {r.content.decode()[:200]}"
    r = client.post(url, {"new_email": "limit4@test.com", "current_password": PW})
    assert r.status_code == 429
    assert r["Retry-After"]
    body = r.content.decode()
    assert "Too many attempts" in body
    assert "<html" in body.lower()


@pytest.mark.story("E9")
@override_settings(CACHES=EMAIL_CHANGE_CACHE_SETTINGS)
def test_change_email_rate_limit_different_user_not_limited(club, player, another_user, login):
    """A different user's POST still succeeds after the first user is limited."""
    cache.clear()
    # Another user must be a member of the same club to access the view
    Membership.objects.create(user=another_user, club=club)
    url = reverse("mail:change_email", args=[club.slug])
    client = login(player.user)
    for i in range(3):
        r = client.post(url, {"new_email": f"other{i}@test.com", "current_password": PW})
        assert r.status_code == 200
    r = client.post(url, {"new_email": "other4@test.com", "current_password": PW})
    assert r.status_code == 429

    # Different user is not limited
    other_client = login(another_user)
    r = other_client.post(url, {"new_email": "other-new@test.com", "current_password": PW})
    assert r.status_code == 200


@pytest.mark.story("E9")
@override_settings(CACHES=EMAIL_CHANGE_CACHE_SETTINGS)
def test_change_email_get_does_not_count_toward_limit(club, player, login):
    """GET requests are not counted; POSTs after 5 GETs still pass."""
    cache.clear()
    client = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    for _ in range(5):
        r = client.get(url)
        assert r.status_code == 200
    for i in range(3):
        r = client.post(url, {"new_email": f"getcount{i}@test.com", "current_password": PW})
        assert r.status_code == 200, f"POST {i} failed: {r.content.decode()[:200]}"


@pytest.mark.story("E9")
@override_settings(CACHES=EMAIL_CHANGE_CACHE_SETTINGS)
def test_change_email_wrong_password_consumes_budget(club, player, login):
    """Wrong-password POSTs consume the rate-limit budget."""
    cache.clear()
    client = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    for i in range(3):
        r = client.post(url, {"new_email": f"budget{i}@test.com", "current_password": "wrong"})
        assert r.status_code == 400, f"POST {i} failed: {r.content.decode()[:200]}"
    # 4th POST (right password) is blocked because the budget is exhausted
    r = client.post(url, {"new_email": "budget4@test.com", "current_password": PW})
    assert r.status_code == 429


# ===== Token TTL test =====


def test_email_change_token_ttl():
    """Email change token TTL is 24 hours."""
    from datetime import timedelta

    from mail.tokens import TTLS

    assert TTLS["email_change"] == timedelta(hours=24)


@pytest.mark.story("U520")
def test_change_email_same_message_for_used_and_free_address(
    player, login, club, settings, django_user_model
):
    """A member cannot tell a registered address from a free one."""
    from tests.html_utils import visible_text

    settings.MAIL_ENABLED = True
    django_user_model.objects.create_user("taken@example.com", password="pw")
    c = login(player.user)
    url = reverse("mail:change_email", args=[club.slug])
    used = c.post(url, {"new_email": "taken@example.com", "current_password": PW})
    free = c.post(url, {"new_email": "free@example.com", "current_password": PW})
    msg = "If that address is free, we sent a confirmation link to it."
    assert msg in visible_text(used.content.decode())
    assert msg in visible_text(free.content.decode())
    assert visible_text(used.content.decode()) == visible_text(free.content.decode())
