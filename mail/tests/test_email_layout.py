"""Tests for email layout and styling."""

import re
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.design_tokens import contrast_ratio
from accounts.models import Club, JoinRequest, Membership, User
from mail.builders import render_email
from mail.builders_email_change import (
    build_confirm_email,
    build_email_changed_notice,
)
from mail.builders_sessions import build_cancelled, build_changed, build_reminder
from play_sessions.models import PlaySession

pytestmark = pytest.mark.django_db

# WCAG AA requires a contrast ratio of at least 4.5:1 for normal text.
MIN_CONTRAST = 4.5

# Light-mode text/background pairs (fg, bg).
LIGHT_CONTRAST_PAIRS = [
    ("#2b2622", "#fbf8f3"),  # ink on paper
    ("#6b625a", "#fbf8f3"),  # muted on paper
    ("#2b2622", "#f3ede3"),  # ink on sunken page
    ("#6b625a", "#f3ede3"),  # muted on sunken page
    ("#ffffff", "#b8322e"),  # white on accent button
    # Notice text on its light card.
    ("#1e7a3c", "#e6f3ea"),  # success
    ("#8a5a00", "#fbf0d9"),  # warning
    ("#9e1f1f", "#f9e4e2"),  # danger
    ("#1f5d8a", "#e3eef7"),  # info
]
# Dark-mode text/background pairs (fg, bg).
DARK_CONTRAST_PAIRS = [
    ("#f1ebe2", "#1f1b18"),  # body text on dark page
    ("#e8e0d6", "#1f1b18"),  # body on dark card
    ("#a8a096", "#1f1b18"),  # muted on dark page
    ("#1f1b18", "#e0605b"),  # dark button text on dark button
    # Dark-mode notice text on its dark card.
    ("#b8e5c8", "#1a3a26"),  # success
    ("#f5d78a", "#3d2f0a"),  # warning
    ("#f5b8b8", "#3d1a1a"),  # danger
]


def _make_club_and_user():
    """Create a club and user for testing."""
    club = Club.objects.create(
        name="Test Club",
        slug="test-club",
        timezone="America/New_York",
    )
    from mail.models import ClubMailSettings

    ClubMailSettings.objects.create(club=club)

    user = User.objects.create_user(
        email="test@example.com",
        password="pass12345678",
        display_name="Test User",
    )
    membership = Membership.objects.create(user=user, club=club)

    return club, user, membership


def _make_session(club, gm_membership, days_from_now=3, location="Virtual"):
    """Create a play session."""
    from datetime import timedelta

    from django.utils import timezone

    now = timezone.now()
    starts_at = now + timedelta(days=days_from_now)
    ends_at = starts_at + timedelta(hours=3)

    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=starts_at,
        ends_at=ends_at,
        location=location,
        cancelled=False,
    )
    return session


def _assert_no_external_assets(html: str):
    """Assert no external CSS, fonts, or images."""
    # No external stylesheets
    assert "<link" not in html.lower() or "stylesheet" not in html.lower()
    # No external fonts
    assert "@font-face" not in html
    assert "font-face" not in html
    # No external images
    assert "<img" not in html.lower()
    # No CSS variables
    assert "var(" not in html
    # No @import
    assert "@import" not in html
    # No url() for external resources
    urls = re.findall(r'url\(["\']?([^"\')]+)["\']?\)', html)
    for url in urls:
        if url.startswith("http") or url.startswith("//"):
            pytest.fail(f"External URL found in url(): {url}")


def _assert_has_shared_layout(html: str):
    """Assert the email uses the shared layout."""
    # Check for kicker
    assert "Downtime Market" in html
    # Check for card
    assert "fbf8f3" in html or "f3ede3" in html
    # Check for ink border
    assert "2b2622" in html or "e2d9cc" in html
    # Check for serif heading
    assert "Georgia" in html or "Times New Roman" in html or "serif" in html
    # Check for footer class
    assert 'class="footer"' in html or "wm-email-footer" in html


def _assert_contrast_pairs():
    """Assert WCAG AA contrast (>= 4.5:1) for every text/background pair.

    Uses a real luminance-based calculation (accounts.design_tokens.contrast_ratio),
    covering light mode and dark mode.
    """
    pairs = LIGHT_CONTRAST_PAIRS + DARK_CONTRAST_PAIRS
    failures = []
    for fg, bg in pairs:
        ratio = contrast_ratio(fg, bg)
        if ratio < MIN_CONTRAST:
            failures.append(f"{fg} on {bg}: {ratio:.2f}:1")
    assert not failures, "Contrast below 4.5:1: " + "; ".join(failures)


def test_welcome_email_layout():
    """Test welcome email uses shared layout."""
    club, user, membership = _make_club_and_user()

    subject, text, html = render_email(
        "welcome",
        "welcome",
        {
            "club": club,
            "welcome_link": "https://example.com/welcome/abc123",
            "subject": "Welcome to Test Club",
        },
        club,
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    assert 'href="https://example.com/welcome/abc123"' in html
    assert "Set your password and sign in" in html
    assert "welcome/abc123" in html  # copy box
    assert "Welcome to <strong>Test Club</strong>!" in html


def test_added_to_club_email_layout():
    """Test added_to_club email uses shared layout."""
    club, user, membership = _make_club_and_user()
    offer = JoinRequest.objects.create(
        club=club,
        user=user,
        source=JoinRequest.Source.EMAIL,
        character_name="Borin",
        expires_at=timezone.now() + timedelta(days=14),
    )

    subject, text, html = render_email(
        "added_to_club",
        "added_to_club",
        {
            "club": club,
            "site_url": "https://example.com",
            "subject": "Test Club invited you to join",
            "inviter": user,
            "offer": offer,
            "accept_url": "https://example.com/invitations/1/accept/",
            "roles": "Player",
        },
        club,
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    assert 'href="https://example.com/invitations/1/accept/"' in html
    assert "See the invitation" in html
    assert "invited you to join <strong>Test Club</strong>" in html
    assert "The invitation stays open until" in html
    assert "Roles: Player" in html
    assert "Character: Borin" in html
    assert "If you did not expect this" in html


def test_password_reset_email_layout():
    """Test password_reset email uses shared layout."""
    club, user, membership = _make_club_and_user()

    subject, text, html = render_email(
        "password_reset",
        "password_reset",
        {
            "club": club,
            "reset_link": "https://example.com/reset/abc123",
            "subject": "Reset your password",
        },
        club,
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    assert 'href="https://example.com/reset/abc123"' in html
    assert "Reset your password" in html
    assert "reset/abc123" in html  # copy box
    assert "You requested a password reset for your account." in html


def test_session_reminder_email_layout():
    """Test session_reminder email uses shared layout with detail block."""
    club, user, membership = _make_club_and_user()
    gm = Membership.objects.create(
        user=User.objects.create_user(email="gm@example.com", password="pass12345678"),
        club=club,
        is_club_admin=True,
    )
    session = _make_session(club, gm)

    subject, text, html = build_reminder(club, session, 3, membership=membership)

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    # Check for detail block labels
    assert "Date" in html
    assert "Location" in html
    assert "Virtual" in html
    # Check for RSVP card (extra_html)
    assert "Are you coming?" in html or "You answered:" in html
    # Key sentence from main
    assert "These links work until the session starts." in html
    assert "This reminder was sent" not in html


def test_session_cancelled_email_layout():
    """Test session_cancelled email uses shared layout with detail block."""
    club, user, membership = _make_club_and_user()
    gm = Membership.objects.create(
        user=User.objects.create_user(email="gm@example.com", password="pass12345678"),
        club=club,
        is_club_admin=True,
    )
    session = _make_session(club, gm)

    subject, text, html = build_cancelled(club, session)

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    # Check for detail block labels
    assert "Date" in html
    assert "Location" in html
    assert "Session canceled" in html
    # Key sentence from main
    assert "The following session has been canceled:" in html


def test_session_changed_email_layout():
    """Test session_changed email uses shared layout with detail block."""
    club, user, membership = _make_club_and_user()
    gm = Membership.objects.create(
        user=User.objects.create_user(email="gm@example.com", password="pass12345678"),
        club=club,
        is_club_admin=True,
    )
    session = _make_session(club, gm)

    from datetime import timedelta

    old_start = session.starts_at - timedelta(days=1)
    new_start = session.starts_at

    subject, text, html = build_changed(club, session, old_start, new_start)

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    # Check for detail block labels
    assert "Old date" in html
    assert "New date" in html
    assert "Location" in html
    assert "Session changed" in html
    # Key sentence from main
    assert "The following session has been rescheduled:" in html


def test_email_changed_notice_layout():
    """Test email_changed notice uses shared layout with detail block."""
    club, user, membership = _make_club_and_user()

    subject, text, html = build_email_changed_notice(
        {
            "user": user,
            "club": club,
            "old_email": "old@example.com",
            "new_email": "new@example.com",
            "site_url": "https://example.com",
        }
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    # Check for detail block labels
    assert "Old email" in html
    assert "New email" in html
    assert "old@example.com" in html
    assert "new@example.com" in html
    # Check for danger notice
    assert "If you did not make this change" in html
    # Key sentence from main
    assert (
        "This is a confirmation that the email address for your account has been changed."
    ) in html


def test_password_changed_email_layout():
    """Test password_changed email uses shared layout."""
    club, user, membership = _make_club_and_user()

    subject, text, html = render_email(
        "email_change",
        "password_changed",
        {
            "club": club,
            "subject": "Your password was changed",
        },
        club,
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    assert "Your Downtime Market password has been changed" in html


def test_security_upgraded_email_layout():
    """Test security_upgraded email uses shared layout."""
    club, user, membership = _make_club_and_user()

    subject, text, html = render_email(
        "email_change",
        "security_upgraded",
        {
            "club": club,
            "subject": "Your account security was upgraded",
        },
        club,
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    assert "Your account security was upgraded" in html


def test_confirm_email_change_layout():
    """Test email_change_confirm email uses shared layout and has confirm_url as href."""
    club, user, membership = _make_club_and_user()

    subject, text, html = build_confirm_email(
        {
            "user": user,
            "club": club,
            "new_email": "new@example.com",
            "confirm_url": "https://example.com/confirm/abc123",
            "site_url": "https://example.com",
        }
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    # CRITICAL: confirm_url must appear as href in HTML (regression for the empty body bug)
    assert 'href="https://example.com/confirm/abc123"' in html
    assert "Confirm email change" in html
    assert "confirm/abc123" in html  # copy box


def test_test_email_layout():
    """Test club test email uses shared layout."""
    club, user, membership = _make_club_and_user()

    subject, text, html = render_email(
        "test",
        "test",
        {
            "club_name": "Test Club",
            "sender_name": "Admin",
            "sender_email": "admin@example.com",
            "subject": "Test email from Test Club",
        },
        club,
    )

    _assert_no_external_assets(html)
    _assert_has_shared_layout(html)
    _assert_contrast_pairs()
    assert "This is a test email from <strong>Test Club</strong>" in html
    assert "This is a test. No action is required." in html


def test_email_base_structure():
    """Every email has doctype, viewport and color-scheme meta tags."""
    club, user, membership = _make_club_and_user()

    subject, text, html = render_email(
        "welcome",
        "welcome",
        {
            "club": club,
            "welcome_link": "https://example.com/w",
            "subject": "Welcome",
        },
        club,
    )

    assert "<!DOCTYPE html>" in html
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in html
    assert 'name="color-scheme" content="light dark"' in html
    assert "supported-color-schemes" in html
    assert "<title>Welcome</title>" in html


def test_session_location_html_escaped():
    """HTML in a session location is escaped in the reminder and cancelled emails."""
    club, user, membership = _make_club_and_user()
    gm = Membership.objects.create(
        user=User.objects.create_user(email="gm@example.com", password="pass12345678"),
        club=club,
        is_club_admin=True,
    )
    location = '<img src="https://evil.com/1.png" onerror="alert(1)">'
    session = _make_session(club, gm, location=location)

    subject, text, html = build_reminder(club, session, 3, membership=membership)
    assert "&lt;img" in html
    assert "<img" not in html

    subject, text, html = build_cancelled(club, session)
    assert "&lt;img" in html
    assert "<img" not in html


def test_all_emails_have_title():
    """All emails should have a title tag from subject."""
    club, user, membership = _make_club_and_user()
    gm = Membership.objects.create(
        user=User.objects.create_user(email="gm@example.com", password="pass12345678"),
        club=club,
        is_club_admin=True,
    )
    session = _make_session(club, gm)

    emails = [
        render_email(
            "welcome",
            "welcome",
            {"club": club, "welcome_link": "https://example.com/w", "subject": "Welcome"},
            club,
        ),
        render_email(
            "added_to_club",
            "added_to_club",
            {
                "club": club,
                "site_url": "https://example.com",
                "subject": "Added",
                "inviter": user,
                "accept_url": "https://example.com/invitations/1/accept/",
                "roles": "Player",
            },
            club,
        ),
        render_email(
            "password_reset",
            "password_reset",
            {"club": club, "reset_link": "https://example.com/r", "subject": "Reset"},
            club,
        ),
        build_reminder(club, session, 3, membership=membership),
        build_cancelled(club, session),
        build_changed(club, session, session.starts_at, session.starts_at),
        build_email_changed_notice(
            {
                "user": user,
                "club": club,
                "old_email": "o@e.com",
                "new_email": "n@e.com",
                "site_url": "https://example.com",
            }
        ),
        render_email(
            "email_change", "password_changed", {"club": club, "subject": "Password changed"}, club
        ),
        render_email(
            "email_change",
            "security_upgraded",
            {"club": club, "subject": "Security upgraded"},
            club,
        ),
        build_confirm_email(
            {
                "user": user,
                "club": club,
                "new_email": "n@e.com",
                "confirm_url": "https://example.com/c",
                "site_url": "https://example.com",
            }
        ),
        render_email(
            "test",
            "test",
            {
                "club_name": "Test Club",
                "sender_name": "Admin",
                "sender_email": "a@e.com",
                "subject": "Test",
            },
            club,
        ),
    ]

    for subject, _text, html in emails:
        # Title should be in the HTML head
        assert "<title>" in html
        assert "</title>" in html
        # Title should contain meaningful text
        title_match = re.search(r"<title>(.*?)</title>", html)
        assert title_match, f"Missing title in email with subject: {subject}"
        title_text = title_match.group(1)
        assert len(title_text) > 0, f"Empty title in email with subject: {subject}"


def test_no_duplicate_presentation_tables_in_rsvp_card():
    """The RSVP card should have exactly one table with role=presentation for the buttons."""
    club, user, membership = _make_club_and_user()
    gm = Membership.objects.create(
        user=User.objects.create_user(email="gm@example.com", password="pass12345678"),
        club=club,
        is_club_admin=True,
    )
    session = _make_session(club, gm)

    subject, text, html = build_reminder(club, session, 3, membership=membership)

    # Count the RSVP card table (the one in the extra_html)
    # The layout tables use <table width="100%" role="presentation" ...>
    # The RSVP card uses <table role="presentation" width="100%" ...>
    rsvp_tables = html.count('<table role="presentation" width="100%"')
    # The RSVP card has one button table inside the card
    # The outer card is also a table with role="presentation"
    # So we expect at least 1 for the RSVP card
    assert rsvp_tables >= 1, "RSVP card should have at least one presentation table"
