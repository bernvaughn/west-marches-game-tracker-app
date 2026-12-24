from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.models import AgentConnection, TokenAuditLog
from agent_access.tokens import create_token
from player_items.models import PlayerNotice

pytestmark = [pytest.mark.story("U1373"), pytest.mark.django_db]


def url(club):
    return reverse("agent_access:connections", kwargs={"club_slug": club.slug})


def revoke_url(club, pk):
    return reverse("agent_access:connection_revoke", kwargs={"club_slug": club.slug, "pk": pk})


def index_url(club):
    return reverse("agent_access:index", kwargs={"club_slug": club.slug})


@pytest.fixture
def second_gm(club):
    user = User.objects.create_user("gm3@example.com", password="pw", display_name="GM Three")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


def test_admin_sees_other_gm_live_token(club_admin_client, club, game_master):
    create_token(game_master, club, "Riley agent")
    response = club_admin_client.get(url(club))
    html = response.content.decode()
    assert response.status_code == 200
    assert "Riley agent" in html
    assert "Owner" in html
    assert game_master.display_name in html
    assert "Only game masters can create a token." in html
    assert 'name="label"' not in html


def test_admin_does_not_see_revoked_or_expired(club_admin_client, club, game_master):
    old, _ = create_token(game_master, club, "Revoked agent")
    old.revoked_at = timezone.now()
    old.save()
    gone, _ = create_token(game_master, club, "Expired agent")
    gone.expires_at = timezone.now() - timedelta(days=1)
    gone.save()
    html = club_admin_client.get(url(club)).content.decode()
    assert "Revoked agent" not in html
    assert "Expired agent" not in html


def test_admin_cannot_create(club_admin_client, club):
    assert club_admin_client.post(url(club), {"label": "x"}).status_code == 403
    assert not AgentConnection.objects.exists()


def test_admin_revokes_and_owner_is_told(club_admin_client, club, game_master):
    conn, _ = create_token(game_master, club, "Riley agent")
    response = club_admin_client.post(revoke_url(club, conn.pk))
    assert response.status_code == 302
    conn.refresh_from_db()
    assert conn.revoked_at is not None
    assert TokenAuditLog.objects.filter(connection=conn, action="revoke").count() == 1
    notice = PlayerNotice.objects.get()
    assert notice.membership.user == game_master
    assert notice.kind == PlayerNotice.Kind.GENERIC
    assert "Riley agent" in notice.text
    club_admin_client.post(revoke_url(club, conn.pk))
    assert PlayerNotice.objects.count() == 1


def test_revoking_own_token_sends_no_notice(gm_client, club, game_master):
    conn, _ = create_token(game_master, club, "Mine")
    gm_client.post(revoke_url(club, conn.pk))
    conn.refresh_from_db()
    assert conn.revoked_at is not None
    assert not PlayerNotice.objects.exists()


def test_gm_sees_only_own_and_cannot_revoke_other(gm_client, club, game_master, second_gm):
    create_token(game_master, club, "Mine")
    other, _ = create_token(second_gm, club, "Theirs")
    html = gm_client.get(url(club)).content.decode()
    assert "Mine" in html
    assert "Theirs" not in html
    assert gm_client.post(revoke_url(club, other.pk)).status_code == 404


def test_admin_cannot_touch_other_club(club_admin_client, club, other_club_gm_connection):
    conn, _ = other_club_gm_connection
    assert club_admin_client.post(revoke_url(club, conn.pk)).status_code == 404


def test_index_links(club_admin_client, gm_client, club):
    admin_html = club_admin_client.get(index_url(club)).content.decode()
    assert "Connections" in admin_html
    assert "Batches" not in admin_html
    gm_html = gm_client.get(index_url(club)).content.decode()
    assert "Connections" in gm_html
    assert "Batches" in gm_html
