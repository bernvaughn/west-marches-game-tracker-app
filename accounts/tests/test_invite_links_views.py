from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import ClubInviteLink

pytestmark = pytest.mark.story("U555")


def url(name, club, *args):
    return reverse(f"invites:{name}", args=[club.slug, *args])


@pytest.fixture
def link(club, club_admin):
    return invites.create_link(club, created_by=club_admin, label="Flyer")


def test_page_renders_form(club, club_admin, login):
    r = login(club_admin).get(url("links", club))
    assert r.status_code == 200
    html = r.content.decode()
    for d in ("1 day", "7 days", "30 days"):
        assert d in html
    assert '<option value="7" selected>' in html


def test_post_makes_link(club, club_admin, login):
    r = login(club_admin).post(url("links", club), {"label": "Fair", "days": "30"})
    assert r.status_code == 302
    link = ClubInviteLink.objects.get(club=club)
    assert link.label == "Fair"
    assert abs(link.expires_at - (timezone.now() + timedelta(days=30))) < timedelta(minutes=1)


def test_bad_days_makes_nothing(club, club_admin, login):
    r = login(club_admin).post(url("links", club), {"label": "x", "days": "3"})
    assert r.status_code == 200
    assert not ClubInviteLink.objects.exists()


def test_states_and_url(club, club_admin, login, link):
    expired = invites.create_link(club, created_by=club_admin, label="Old")
    expired.expires_at = timezone.now() - timedelta(days=1)
    expired.save()
    off = invites.create_link(club, created_by=club_admin, label="Dead")
    invites.disable_link(off)
    html = login(club_admin).get(url("links", club)).content.decode()
    assert "Live" in html and "Expired" in html and "Off" in html
    assert "http://testserver" + reverse("join", args=[link.token]) in html
    assert "data-wm-copy-target" in html


def test_switch_off(club, club_admin, login, link):
    c = login(club_admin)
    assert c.get(url("link_off", club, link.pk)).status_code == 405
    assert c.post(url("link_off", club, link.pk)).status_code == 302
    link.refresh_from_db()
    assert link.disabled_at is not None
    assert "Off" in c.get(url("links", club)).content.decode()


def test_qr(club, club_admin, login, link):
    c = login(club_admin)
    r = c.get(url("link_qr", club, link.pk))
    assert r.status_code == 200
    assert r["Content-Type"] == "image/svg+xml"
    assert b"<svg" in r.content
    assert b"http://www.w3.org/2000/svg" in r.content
    invites.disable_link(link)
    assert c.get(url("link_qr", club, link.pk)).status_code == 404


def test_qr_expired_404(club, club_admin, login, link):
    link.expires_at = timezone.now() - timedelta(minutes=1)
    link.save()
    assert login(club_admin).get(url("link_qr", club, link.pk)).status_code == 404


def test_gm_and_player_403(club, game_master, player, login, link):
    for user in (game_master, player):
        c = login(user)
        assert c.get(url("links", club)).status_code == 403
        assert c.post(url("link_off", club, link.pk)).status_code == 403
        assert c.get(url("link_qr", club, link.pk)).status_code == 403


def test_anonymous_redirected(client, club, link):
    assert client.get(url("links", club)).status_code == 302


def test_other_club_404(club, other_club, club_b_admin, login, link):
    c = login(club_b_admin)
    assert c.post(url("link_off", other_club, link.pk)).status_code == 404
    assert c.get(url("link_qr", other_club, link.pk)).status_code == 404
    link.refresh_from_db()
    assert link.is_live()


def test_demo_mode(club, club_admin, login, monkeypatch):
    monkeypatch.setattr(invites, "links_enabled", lambda: False)
    c = login(club_admin)
    assert "off in the demo" in c.get(url("links", club)).content.decode()
    assert c.post(url("links", club), {"days": "7"}).status_code == 302
    assert not ClubInviteLink.objects.exists()


def test_people_page_links_here(club, club_admin, login):
    html = login(club_admin).get(reverse("accounts:whitelist", args=[club.slug])).content.decode()
    assert url("links", club) in html


def test_textarea_rendering(link, login):
    """The invite link page should render the join URL in a readonly textarea, not an input."""
    r = login(link.created_by).get(url("links", link.club))
    assert r.status_code == 200
    html = r.content.decode()
    # Verify that the textarea with the correct id exists
    assert f'id="invite-link-{link.pk}"' in html
    # Ensure it is a textarea, not an input (check the specific element)
    expected_attrs = (
        'class="form-control form-control-sm font-monospace w-100 mb-2 min-width-0" '
        f'id="invite-link-{link.pk}"'
    )
    assert f"<textarea {expected_attrs}" in html
    # Ensure it is readonly
    assert "readonly" in html
    # Ensure the join URL is in the textarea content
    expected_url = "http://testserver" + reverse("join", args=[link.token])
    assert expected_url in html


@pytest.mark.story("U926")
def test_checkbox_defaults_off_and_makes_flagged_link(club, club_admin, login):
    client = login(club_admin)
    html = client.get(url("links", club)).content.decode()
    assert "Approve people who join with this link automatically" in html
    client.post(url("links", club), {"label": "Plain", "days": "7"})
    client.post(url("links", club), {"label": "Auto", "days": "7", "auto_approve": "on"})
    assert not ClubInviteLink.objects.get(label="Plain").auto_approve
    assert ClubInviteLink.objects.get(label="Auto").auto_approve


@pytest.mark.story("U926")
def test_link_auto_switches_and_rows_show_state(club, club_admin, login, link):
    client = login(club_admin)
    assert "An admin approves" in client.get(url("links", club)).content.decode()
    assert client.post(url("link_auto", club, link.pk), {"on": "1"}).status_code == 302
    link.refresh_from_db()
    assert link.auto_approve
    assert "Approves automatically" in client.get(url("links", club)).content.decode()
    client.post(url("link_auto", club, link.pk), {"on": "0"})
    link.refresh_from_db()
    assert not link.auto_approve


@pytest.mark.story("U926")
def test_link_auto_is_admin_post_only_and_club_scoped(
    club, club_admin, login, link, other_club, club_b_admin
):
    assert login(club_admin).get(url("link_auto", club, link.pk)).status_code == 405
    assert login(club_b_admin).post(url("link_auto", club, link.pk), {"on": "1"}).status_code in (
        403,
        404,
        302,
    )
    link.refresh_from_db()
    assert not link.auto_approve
    assert login(club_admin).post(
        url("link_auto", other_club, link.pk), {"on": "1"}
    ).status_code in (
        403,
        404,
    )
