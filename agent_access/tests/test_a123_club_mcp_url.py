import json
from urllib.parse import urlencode

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from accounts.models import Membership
from agent_access.models import AgentConnection
from agent_access.site_tokens import create_site_token
from agent_access.tests.test_a1_oauth import (
    approve,
    authorize_params,
    code_of,
    exchange,
    register,
)
from conftest import MCP_HEADERS

pytestmark = pytest.mark.story("A123")

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@pytest.fixture(autouse=True)
def _cache():
    with override_settings(CACHES=CACHE, RATELIMIT_MCP_ATTEMPTS=100000):
        cache.clear()
        yield
        cache.clear()


def post(path, secret=None, method="tools/list"):
    extra = dict(MCP_HEADERS)
    if secret:
        extra["HTTP_AUTHORIZATION"] = f"Bearer {secret}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    return Client().post(path, json.dumps(body), content_type="application/json", **extra)


def test_metadata_names_the_club_url(club):
    prm = Client().get(f"/.well-known/oauth-protected-resource/mcp/{club.slug}").json()
    assert prm["resource"] == f"http://testserver/mcp/{club.slug}"


def test_anonymous_gets_challenge_with_slug_metadata(club):
    response = post(f"/mcp/{club.slug}")
    assert response.status_code == 401
    assert f"/.well-known/oauth-protected-resource/mcp/{club.slug}" in response["WWW-Authenticate"]


def test_plain_challenge_is_unchanged(club):
    response = post("/mcp")
    assert response.status_code == 401
    assert "oauth-protected-resource/mcp" in response["WWW-Authenticate"]
    assert "mcp/" not in response["WWW-Authenticate"].split("oauth-protected-resource")[1]


def test_unknown_slug_refuses_valid_token(gm_connection):
    _, secret = gm_connection
    assert post("/mcp/nope", secret).status_code == 401


def test_token_of_other_club_gets_401(club, other_club, game_master, gm_connection):
    _, secret = gm_connection
    assert post(f"/mcp/{club.slug}", secret).status_code == 200
    assert post("/mcp", secret).status_code == 200
    other = post(f"/mcp/{other_club.slug}", secret)
    assert other.status_code == 401
    assert f"mcp/{other_club.slug}" in other["WWW-Authenticate"]


def test_site_token_works_only_on_plain_mcp(club, site_admin):
    _, secret = create_site_token(site_admin, "dev agent")
    assert post("/mcp", secret).status_code == 200
    assert post(f"/mcp/{club.slug}", secret).status_code == 401


def test_sign_in_on_club_url_has_no_picker(club, other_club, game_master):
    Membership.objects.create(user=game_master, club=other_club, is_game_master=True)
    client = Client()
    client.force_login(game_master)
    client_id = register(game_master).json()["client_id"]
    resource = f"http://testserver/mcp/{other_club.slug}"
    url = "/oauth/authorize/?" + urlencode(authorize_params(client_id, resource=resource))
    page = client.get(url)
    assert page.status_code == 200
    html = page.content.decode()
    assert "<select" not in html
    assert other_club.name in html
    # Posting another club's pk still binds the club of the URL.
    data = authorize_params(client_id, resource=resource)
    data.update(allow="true", club=club.pk)
    code = code_of(client.post(url, data))["code"][0]
    token = exchange(client_id, code).json()["access_token"]
    assert AgentConnection.objects.get(kind="oauth").club == other_club
    assert post(f"/mcp/{other_club.slug}", token).status_code == 200
    assert post(f"/mcp/{club.slug}", token).status_code == 401


def test_sign_in_refused_for_non_game_master(club, other_club, game_master):
    client = Client()
    client.force_login(game_master)
    client_id = register(game_master).json()["client_id"]
    resource = f"http://testserver/mcp/{other_club.slug}"
    params = authorize_params(client_id, resource=resource)
    url = "/oauth/authorize/?" + urlencode(params)
    page = client.get(url)
    assert "not a game master of the club" in page.content.decode()
    assert 'name="allow"' not in page.content.decode()
    response = client.post(url, {**params, "allow": "true", "club": other_club.pk})
    assert response.status_code == 200
    assert not AgentConnection.objects.exists()


def test_plain_resource_keeps_picker(club, game_master):
    client = Client()
    client.force_login(game_master)
    client_id = register(game_master).json()["client_id"]
    page, _ = approve(client, client_id, club, allow=False)
    assert "<select" in page.content.decode()


def test_connections_page_shows_club_url(club, game_master, login):
    page = login(game_master).get(f"/c/{club.slug}/agent/connections/")
    assert page.status_code == 200
    assert f"http://testserver/mcp/{club.slug}" in page.content.decode()
