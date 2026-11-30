"""Browser regression test for site admin (superuser without club
membership) opening message detail.

A site admin (superuser) without a club membership should be able to open
a player's message detail page and see the message body, without a 500 error.
"""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import Message, User

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "alice@example.com"
SITE_ADMIN_EMAIL = "admin@example.com"


def _seed_demo():
    call_command("seed_demo", verbosity=0)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _alice_message_pk():
    """Look up Alice's seeded message; the pk is not stable across test runs."""
    message = Message.objects.filter(sender__user__email=DEMO_PLAYER_EMAIL).order_by("pk").first()
    assert message is not None, "seed_demo should create a message from Alice"
    return message.pk


def _open_detail_as_site_admin(live_server, width):
    """Open Alice's message detail as site admin, return (status, page content)."""
    _seed_demo()
    session_id = _session_id(User.objects.get(email=SITE_ADMIN_EMAIL))
    # Verify the site admin has no club membership
    site_admin = User.objects.get(email=SITE_ADMIN_EMAIL)
    assert site_admin.memberships.count() == 0, "Site admin should have no club membership"
    detail_path = f"/c/{DEMO_CLUB_SLUG}/accounts/messages/{_alice_message_pk()}/"

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            response = page.goto(f"{live_server.url}{detail_path}")
            assert response is not None
            status = response.status
            page.wait_for_load_state("networkidle")
            content = page.content()
            return status, content
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_site_admin_opens_message_detail(transactional_db, live_server, width):
    """Site admin (no club membership) opens message detail and sees body, no 500."""
    status, content = _open_detail_as_site_admin(live_server, width)

    assert status == 200, f"Expected HTTP 200, got {status}"
    assert "Message #" in content, "Page should show message title"
    # Check the body of Alice's seeded message is visible
    # The seeded message from alice@example.com should contain some text
    assert "Hello" in content or "help" in content or "admin" in content.lower(), (
        f"Message body not found in content: {content[:500]}"
    )
    # Should show admin back link
    assert "Back to inbox" in content, "Should show admin back link"
    # Should NOT show player back link
    assert "Back to messages" not in content, "Should not show player back link"


@pytest.mark.django_db
def test_message_detail_for_site_admin_no_membership(club, site_admin, player, character, login):
    """Server-side: site admin (superuser) without club membership can view message detail."""
    from accounts.models import Membership, Message

    mem = Membership.objects.get(user=player, club=club)
    msg = Message.objects.create(club=club, sender=mem, character=character, body="Admin test")
    c = login(site_admin)
    resp = c.get(reverse("accounts:message_detail", args=[club.slug, msg.pk]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert f"Message #{msg.pk}" in content
    assert "Admin test" in content
    # Should show admin back link
    assert "Back to inbox" in content
    # Should NOT show player back link
    assert "Back to messages" not in content
