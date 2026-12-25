"""Tests for club time zone UI (P11)."""

import re

import pytest
from django.conf import settings
from django.urls import reverse

from accounts.models import Club, Membership
from mail.models import EmailMessage
from play_sessions import core
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("P11")]

CLUB_SETTINGS = "accounts:club_settings"
CLUB_NEW = "site_club_new"
CLUB_LIST = "site_clubs"


def _login(client, user):
    client.force_login(user)
    return client


def test_club_admin_get_settings(club_admin, login, club):
    """Club admin can open settings and sees warning and sorted zones."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    # Warning text present
    assert "Changing the time zone keeps the moment of every session" in body
    assert "19:00 can become 16:00" in body
    # The shift warning appears once: the alert keeps it, the field help no longer repeats it
    assert body.count("keeps the moment of every session") == 1
    # Sorted option list (first few from zoneinfo) - IANA values still in option values
    assert "America/New_York" in body
    assert "Europe/London" in body
    assert "UTC" in body
    # Friendly labels present in option text
    assert "Eastern Time (New York)" in body
    assert "Greenwich Mean Time (London)" in body
    assert "Coordinated Universal Time (UTC)" in body


def test_settings_page_renders_card_hierarchy_markers(club_admin, login, club):
    """Settings page renders each card role class exactly once."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert body.count("wm-settings-card--primary") == 1
    assert body.count("wm-settings-card--secondary") == 9
    assert body.count("wm-settings-card--utility") == 1


def test_settings_page_has_one_primary_button(club_admin, login, club, settings):
    """Page has exactly one btn-primary and it is the Save in the save bar."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    # Only one btn-primary in the settings cards
    assert body.count("btn-primary") == 1
    assert "Save time zone" not in body
    assert ">Save</button>" in body[body.index("wm-save-bar") :]
    # The other buttons (contact, test, Cancel) are btn-outline-secondary
    # Check that we have at least 4 btn-outline-secondary in the form actions areas
    assert body.count("btn-outline-secondary") >= 4


def test_settings_page_no_developer_text(club_admin, login, club, settings):
    """Page shows no database table names, field keys, or env var names."""
    # Test mail on with key
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    # Check for visible developer text, not HTML attributes
    forbidden_visible = [
        "RESEND_API_KEY",
        "ClubMailSettings",
        "Current contact email",
        "Stored in database table",
    ]
    for term in forbidden_visible:
        assert term not in body, f"Found forbidden term '{term}' in body with mail on + key"

    # Test mail on without key
    settings.RESEND_API_KEY = ""
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    for term in forbidden_visible:
        assert term not in body, f"Found forbidden term '{term}' in body with mail on - key"

    # Test mail off
    settings.MAIL_ENABLED = False
    settings.RESEND_API_KEY = None
    settings.DEBUG = False
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    for term in forbidden_visible:
        assert term not in body, f"Found forbidden term '{term}' in body with mail off"


def test_contact_card_has_one_email_input(club_admin, login, club, settings):
    """Contact card has one email input, with or without a stored address."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    from mail.models import ClubMailSettings

    ClubMailSettings.objects.get_or_create(club=club)[0]
    c = _login(login(club_admin), club_admin)

    # Without stored address
    club.mail_settings.contact_email = ""
    club.mail_settings.save()
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    # Count email inputs in the contact card area
    assert body.count('type="email"') == 1

    # With stored address
    club.mail_settings.contact_email = "test@example.com"
    club.mail_settings.save()
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    assert body.count('type="email"') == 1


def test_settings_page_has_back_link_no_cancel(club_admin, login, club):
    """Page has one back link to club home and no Cancel links."""
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    # One back link
    assert "Back to club home" in body
    # The only Cancel link sits in the save bar
    assert body.count("Cancel") == 1
    assert body.index("wm-save-bar") < body.index("Cancel")


def test_settings_page_test_email_post_no_key_shows_plain_text(club_admin, login, club, settings):
    """POST test email with mail on but no key shows plain text, not RESEND_API_KEY."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = ""
    c = _login(login(club_admin), club_admin)
    url = reverse("mail:test_email", args=[club.slug])
    r = c.post(
        url,
        {"recipient": Membership.objects.get(user=club_admin, club=club).pk},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 400
    body = r.content.decode()
    assert "No RESEND_API_KEY is set" not in body
    # One message: the unavailable alert. No repeated red line for the blocked reason.
    assert "Test email unavailable" in body
    assert 'class="text-danger' not in body


def test_post_valid_zone_saves(club_admin, login, club):
    """POST valid zone saves and redirects."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"timezone": "America/New_York"})
    assert r.status_code == 302
    assert r.url == url
    club.refresh_from_db()
    assert club.timezone == "America/New_York"


def test_post_weight_settings_saves(club_admin, login, club):
    """POST count_coin_weight saves."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"count_coin_weight": "on"})
    assert r.status_code == 302
    club.weight_settings.refresh_from_db()
    assert club.weight_settings.count_coin_weight is True


def test_post_weight_form_marker_saves_unchecked(club_admin, login, club):
    """POST with only the weight marker saves count_coin_weight=False and redirects."""
    from items.models import ClubWeightSettings

    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    weight_settings, _ = ClubWeightSettings.objects.get_or_create(club=club)
    weight_settings.count_coin_weight = True
    weight_settings.save()
    r = c.post(url, {"form": "weight"})
    assert r.status_code == 302
    assert r.url == url
    weight_settings.refresh_from_db()
    assert weight_settings.count_coin_weight is False


def test_post_no_form_key_renders_instead_of_500(club_admin, login, club):
    """POST with no form keys re-renders the page instead of raising 500."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {})
    assert r.status_code == 200
    body = r.content.decode()
    assert "Weight tracking" in body


def test_post_contact_email_saves_and_clears(club_admin, login, club, settings):
    """POST contact email saves and clears."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    c = _login(login(club_admin), club_admin)
    url = reverse("mail:contact_email", args=[club.slug])

    # Save email
    r = c.post(url, {"contact_email": "new@example.com"})
    assert r.status_code == 302
    club.mail_settings.refresh_from_db()
    assert club.mail_settings.contact_email == "new@example.com"

    # Clear email
    r = c.post(url, {"action": "remove", "confirmed": "yes"})
    assert r.status_code == 302
    club.mail_settings.refresh_from_db()
    assert club.mail_settings.contact_email == ""


def test_post_test_email_sends(club_admin, login, club, settings, mailoutbox):
    """POST test email still sends when key is set."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    c = _login(login(club_admin), club_admin)
    url = reverse("mail:test_email", args=[club.slug])
    r = c.post(url, {"recipient": Membership.objects.get(user=club_admin, club=club).pk})
    # The view returns 200 with the card swapped
    assert r.status_code == 200


def test_time_zone_card_no_accent_border_in_css():
    """Time zone card wrapper has no accent border rule in accounts.css."""
    css_path = "static/css/areas/accounts.css"
    with open(css_path) as f:
        css = f.read()
    # The old rule was:
    # .wm-settings-card--primary > .wm-card { border: 2px solid var(--wm-accent); }
    # It should be removed
    assert ".wm-settings-card--primary > .wm-card" not in css


def test_settings_page_mail_cards_get_context_on_plain_load(club_admin, login, club, settings):
    """Plain GET must give the mail cards their context (not only after HTMX actions)."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    c = _login(login(club_admin), club_admin)
    r = c.get(reverse(CLUB_SETTINGS, args=[club.slug]))
    body = r.content.decode()
    assert "Email is disabled" not in body
    assert club_admin.email in body  # recipient dropdown lists club admins
    # No key notice because we have a key
    assert "No RESEND_API_KEY is set" not in body
    assert 'class="form-select" disabled' not in body
    assert 'class="btn btn-primary" disabled' not in body


@pytest.mark.story("E11")
def test_settings_page_test_email_card_has_balanced_divs(club_admin, login, club, settings):
    """The Recent test emails card closes every div it opens on a plain GET."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    EmailMessage.objects.create(
        club=club,
        kind="test",
        to_address="recipient@example.com",
        subject="Test",
        status=EmailMessage.Status.SENT,
    )
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    assert "Recent test emails" in body
    assert "recipient@example.com" in body
    # Parse the whole page and walk the div stack. Every opened div must be
    # closed by the end of the document; an unclosed div in the test email
    # card (the missing </div>) leaves the stack non-empty.
    stack = []
    tag_re = re.compile(r"</?div\b")
    pos = 0
    while pos < len(body):
        m = tag_re.search(body, pos)
        if m is None:
            break
        if m.group(0).startswith("</div"):
            if stack:
                stack.pop()
            else:
                stack.append("unmatched-close")
        else:
            stack.append(None)
        pos = m.end()
    assert not stack, f"unclosed divs on the settings page: {len(stack)} left open"


def test_settings_page_shows_disabled_reason_when_mail_off(club_admin, login, club, settings):
    """When mail really is off, the banner explains why (plain text, no RESEND_API_KEY)."""
    settings.MAIL_ENABLED = False
    settings.RESEND_API_KEY = None
    settings.DEBUG = False
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    assert "Email is disabled" in body
    assert "RESEND_API_KEY" not in body
    assert "A site admin can turn it on" in body


def test_settings_page_test_email_unavailable_without_key(club_admin, login, club, settings):
    """MAIL_ENABLED under DEBUG with no key: notice shows, controls disabled."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = ""
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    assert "RESEND_API_KEY" not in body
    assert "Test email is not available on this site yet" in body
    assert 'class="form-select" disabled' in body
    assert 'class="btn btn-outline-secondary" disabled' in body


def test_settings_page_test_email_enabled_with_key(club_admin, login, club, settings):
    """With a RESEND_API_KEY, no notice and the test email controls are enabled."""
    settings.MAIL_ENABLED = True
    settings.RESEND_API_KEY = "resend_test_key"
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    assert "No RESEND_API_KEY is set" not in body
    assert "Email is disabled" not in body
    assert 'class="form-select" disabled' not in body
    assert 'class="btn btn-primary" disabled' not in body


def test_superuser_get_settings(site_admin, login, club):
    """Superuser can open settings."""
    c = _login(login(site_admin), site_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200


def test_player_get_settings_403(player, login, club):
    """Player gets 403 on settings page."""
    c = _login(login(player), player)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    assert c.get(url).status_code == 403


def test_player_post_settings_403(player, login, club):
    """Player gets 403 on POST to settings."""
    c = _login(login(player), player)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    assert c.post(url, {"timezone": "America/New_York"}).status_code == 403


def test_anonymous_get_settings_redirects(club):
    """Anonymous user redirected to login."""
    from django.test import Client

    c = Client()
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 302
    assert "/accounts/login/" in r.url


def test_club_admin_cannot_change_other_club(club_b_admin, login, club, other_club):
    """Club admin of club B cannot change club A."""
    c = _login(login(club_b_admin), club_b_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    # Should get 404 (middleware - not a member of club A)
    r = c.post(url, {"timezone": "America/New_York"})
    assert r.status_code == 404
    # Zone unchanged
    club.refresh_from_db()
    assert club.timezone == settings.TIME_ZONE


def test_post_invalid_zone_refused(club_admin, login, club):
    """POST invalid zone gives 200 with error and zone unchanged."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    original = club.timezone
    r = c.post(url, {"timezone": "Mars/Olympus"})
    assert r.status_code == 200
    body = r.content.decode()
    assert "Choose a time zone from the list" in body
    club.refresh_from_db()
    assert club.timezone == original


def test_post_blank_zone_refused(club_admin, login, club):
    """POST blank zone is refused."""
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    original = club.timezone
    r = c.post(url, {"timezone": ""})
    assert r.status_code == 200
    body = r.content.decode()
    assert "This field is required" in body
    club.refresh_from_db()
    assert club.timezone == original


def test_zone_change_keeps_session_moment(club_admin, login, club):
    """Changing zone keeps session's UTC starts_at; local display changes."""
    c = _login(login(club_admin), club_admin)
    # Create a session with a specific UTC time
    import datetime

    utc_time = datetime.datetime(2024, 6, 15, 23, 0, tzinfo=datetime.UTC)
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=utc_time,
    )
    utc_before = session.starts_at

    # Change zone via form
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"timezone": "America/Los_Angeles"})
    assert r.status_code == 302

    # Reload session - UTC should be same
    session.refresh_from_db()
    assert session.starts_at == utc_before

    # Local time should change (verify via to_club_local)
    club.refresh_from_db()
    local = core.to_club_local(club, session.starts_at)
    # 23:00 UTC = 16:00 PDT (America/Los_Angeles in June)
    assert local.hour == 16


def test_new_club_form_initial_zone(site_admin, login):
    """New club form has an empty first zone choice and no preselected zone."""
    c = _login(login(site_admin), site_admin)
    r = c.get(reverse(CLUB_NEW))
    assert r.status_code == 200
    body = r.content.decode()
    assert '<option value="" selected>' in body or '<option value="">' in body
    assert "selected>Coordinated Universal Time" not in body


def test_new_club_post_valid_zone_creates_club(site_admin, login):
    """POST with valid zone creates club with that zone."""
    c = _login(login(site_admin), site_admin)
    url = reverse(CLUB_NEW)
    r = c.post(
        url,
        {
            "name": "Zone Club",
            "slug": "",
            "admin_email": "zoneadmin@example.com",
            "admin_display_name": "Zone Admin",
            "timezone": "Europe/Paris",
        },
    )
    assert r.status_code == 200
    club = Club.objects.get(slug="zone-club")
    assert club.timezone == "Europe/Paris"


def test_new_club_post_bad_zone_no_club(site_admin, login):
    """POST with bad zone creates no club."""
    c = _login(login(site_admin), site_admin)
    url = reverse(CLUB_NEW)
    before = Club.objects.count()
    r = c.post(
        url,
        {
            "name": "Bad Zone Club",
            "slug": "",
            "admin_email": "badmin@example.com",
            "admin_display_name": "Bad Admin",
            "timezone": "Mars/Olympus",
        },
    )
    assert r.status_code == 200
    body = r.content.decode()
    assert "Choose a time zone from the list" in body
    assert Club.objects.count() == before


def test_admin_nav_shows_club_settings_for_admin(club_admin, login, club):
    """Admin nav shows Club settings for club admin."""
    c = _login(login(club_admin), club_admin)
    url = reverse("club_home", args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Club settings" in body
    assert reverse(CLUB_SETTINGS, args=[club.slug]) in body


def test_admin_nav_hides_club_settings_for_player(player, login, club):
    """Admin nav does not show Club settings for player."""
    c = _login(login(player), player)
    url = reverse("club_home", args=[club.slug])
    r = c.get(url, follow=True)  # Player redirects to dashboard
    body = r.content.decode()
    # Player dashboard should not have Club settings
    assert "Club settings" not in body


@pytest.mark.story("U1425")
def test_settings_and_new_club_group_time_zones(club_admin, login, club, site_admin):
    c = _login(login(club_admin), club_admin)
    body = c.get(reverse(CLUB_SETTINGS, args=[club.slug])).content.decode()
    assert body.index('<optgroup label="Common">') < body.index('<optgroup label="All time zones">')
    assert 'value="Factory"' not in body
    c = _login(login(site_admin), site_admin)
    body = c.get(reverse(CLUB_NEW)).content.decode()
    assert body.index('<optgroup label="Common">') < body.index('<optgroup label="All time zones">')
    assert 'value="Factory"' not in body


@pytest.mark.story("U1427")
def test_unlisted_saved_zone_stays_valid(club_admin, login, club):
    Club.objects.filter(pk=club.pk).update(timezone="GMT")
    c = _login(login(club_admin), club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    body = c.get(url).content.decode()
    assert re.search(r'<option value="GMT"[^>]*selected', body)
    r = c.post(url, {"timezone": "GMT"})
    assert r.status_code == 302
    club.refresh_from_db()
    assert club.timezone == "GMT"


@pytest.mark.story("U1426")
def test_factory_zone_is_refused(club_admin, login, club):
    c = _login(login(club_admin), club_admin)
    r = c.post(reverse(CLUB_SETTINGS, args=[club.slug]), {"timezone": "Factory"})
    assert r.status_code == 200
    club.refresh_from_db()
    assert club.timezone != "Factory"
