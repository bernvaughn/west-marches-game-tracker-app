import pytest
from django.urls import reverse

from accounts.models import Club, Membership, User
from config import plans

pytestmark = pytest.mark.django_db


def conn_url(club):
    return reverse("agent_access:connections", args=[club.slug])


def help_url(club):
    return reverse("agent_access:help", args=[club.slug])


@pytest.mark.story("U1405")
def test_connections_page_has_steps_and_copy_address(gm_client, club):
    html = gm_client.get(conn_url(club)).content.decode()
    assert "<ol>" in html
    assert "add a new connector" in html
    assert 'id="mcp-url"' in html
    assert "http://testserver/mcp" in html
    assert 'data-wm-copy-target="#mcp-url"' in html
    assert 'id="new-secret"' not in html
    assert 'id="new-header"' not in html


@pytest.mark.story("U1406")
def test_new_token_shows_token_and_header_with_copy_buttons(gm_client, club):
    response = gm_client.post(conn_url(club), {"label": "My agent"})
    html = response.content.decode()
    secret = response.context["new_secret"]
    assert 'id="new-secret"' in html
    assert 'data-wm-copy-target="#new-secret"' in html
    assert 'id="new-header"' in html
    assert 'data-wm-copy-target="#new-header"' in html
    assert f"Bearer {secret}" in html
    assert response.context["new_header"] == f"Bearer {secret}"


@pytest.mark.story("U1407")
def test_help_page_for_gm_and_admin_not_player(gm_client, club_admin_client, login, player, club):
    for client in (gm_client, club_admin_client):
        response = client.get(help_url(club))
        assert response.status_code == 200
        html = response.content.decode()
        assert "Revoke" in html
        assert "approves" in html
    assert login(player).get(help_url(club)).status_code in (302, 403)


@pytest.mark.story("U1407")
def test_connections_page_links_to_help(gm_client, club):
    assert help_url(club) in gm_client.get(conn_url(club)).content.decode()


@pytest.mark.story("U1408")
def test_free_plan_help_page_needs_plus(login):
    owner = User.objects.create_user("free@example.com", password="pw", plan=plans.FREE)
    club = Club.objects.create(name="Free", slug="free", owner=owner)
    Membership.objects.create(user=owner, club=club, is_club_admin=True, is_game_master=True)
    response = login(owner).get(help_url(club))
    assert response.status_code == 403
    assert "needs the Plus plan" in response.content.decode()
