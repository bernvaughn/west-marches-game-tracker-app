import pytest
from django.urls import reverse
from oauth2_provider.models import (
    get_access_token_model,
    get_grant_model,
    get_refresh_token_model,
)

from accounts.models import Membership
from agent_access.models import AgentConnection, TokenAuditLog
from agent_access.revocation import revoke_for_user_in_club
from agent_access.tests.test_a1_oauth import approve, code_of, exchange, register
from agent_access.tokens import create_token

pytestmark = pytest.mark.story("U1016")


def roles_url(club, gm):
    pk = Membership.objects.get(user=gm, club=club).pk
    return reverse("accounts:member_roles", args=[club.slug, pk])


def set_gm(client, club, gm, on):
    data = {"is_game_master": "on"} if on else {}
    assert client.post(roles_url(club, gm), data).status_code == 302


def oauth_token(gm, gm_client, club):
    cid = register(gm).json()["client_id"]
    _, response = approve(gm_client, cid, club)
    token = exchange(cid, code_of(response)["code"])
    assert token.status_code == 200, token.content
    return cid, token.json()


def reasons(conn):
    return list(
        TokenAuditLog.objects.filter(connection=conn, action="revoke").values_list(
            "metadata", flat=True
        )
    )


def test_role_removal_revokes_connections(club_admin_client, club, game_master, gm_client):
    _, secret = create_token(game_master, club, "Personal")
    oauth_token(game_master, gm_client, club)
    set_gm(club_admin_client, club, game_master, False)
    conns = AgentConnection.objects.filter(user=game_master, club=club)
    assert conns.count() == 2
    for c in conns:
        assert c.revoked_at
        assert reasons(c) == [{"source": "role_removed"}]


def test_deactivation_revokes_connections(club_admin_client, club, game_master, gm_client):
    create_token(game_master, club, "Personal")
    oauth_token(game_master, gm_client, club)
    pk = Membership.objects.get(user=game_master, club=club).pk
    url = reverse("accounts:member_deactivate", args=[club.slug, pk])
    assert club_admin_client.post(url, {"reason": "left"}).status_code == 302
    conns = AgentConnection.objects.filter(user=game_master, club=club)
    assert conns.count() == 2
    for c in conns:
        assert c.revoked_at
        assert reasons(c) == [{"source": "membership_deactivated"}]


def test_role_given_back_restores_nothing(club_admin_client, club, game_master, gm_client, mcp):
    _, secret = create_token(game_master, club, "Personal")
    cid, token = oauth_token(game_master, gm_client, club)
    set_gm(club_admin_client, club, game_master, False)
    set_gm(club_admin_client, club, game_master, True)
    assert mcp(secret, "whoami")[0] == 401
    assert mcp(token["access_token"], "whoami")[0] == 401
    response = gm_client.__class__().post(
        "/oauth/token/",
        {
            "grant_type": "refresh_token",
            "refresh_token": token["refresh_token"],
            "client_id": cid,
        },
    )
    assert response.status_code == 400
    assert not AgentConnection.objects.filter(user=game_master, revoked_at__isnull=True).exists()


def test_other_club_stays_live(club_admin_client, club, other_club, game_master, login, mcp):
    Membership.objects.create(user=game_master, club=other_club, is_game_master=True)
    _, secret = create_token(game_master, other_club, "Other personal")
    _, token = oauth_token(game_master, login(game_master), other_club)
    set_gm(club_admin_client, club, game_master, False)
    live = AgentConnection.objects.filter(user=game_master, club=other_club, revoked_at=None)
    assert live.count() == 2
    assert get_access_token_model().objects.filter(user=game_master).exists()
    assert get_refresh_token_model().objects.filter(user=game_master).exists()
    assert mcp(secret, "whoami")[0] == 200
    assert mcp(token["access_token"], "whoami")[0] == 200


def test_no_change_no_revoke(club_admin_client, club, game_master):
    create_token(game_master, club, "Personal")
    set_gm(club_admin_client, club, game_master, True)
    assert AgentConnection.objects.filter(user=game_master, revoked_at=None).count() == 1
    assert revoke_for_user_in_club(game_master, club, "x") == 1
    assert revoke_for_user_in_club(game_master, club, "x") == 0
    assert TokenAuditLog.objects.filter(action="revoke").count() == 1
    assert not get_grant_model().objects.filter(user=game_master).exists()
