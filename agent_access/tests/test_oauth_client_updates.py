import json
from urllib.parse import urlencode

import pytest
from django.conf import settings
from django.core.cache import cache
from django.test import Client, override_settings
from django.utils import timezone
from oauth2_provider.models import get_application_model

from agent_access.tests.test_a1_oauth import authorize_params, register

pytestmark = pytest.mark.story("U480")

HTTPS = "https://example.com/cb"
CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "oauth-dcr-tests",
    }
}


def body(**extra):
    return {
        "client_name": "Agent",
        "redirect_uris": [HTTPS],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        **extra,
    }


@pytest.fixture
def registered(game_master):
    response = register(game_master, redirect_uris=[HTTPS])
    assert response.status_code == 201
    return response.json()


def put(registered, **extra):
    return Client().put(
        f"/oauth/register/{registered['client_id']}/",
        json.dumps(body(**extra)),
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {registered['registration_access_token']}",
    )


def snapshot(registered):
    app = get_application_model().objects.get(client_id=registered["client_id"])
    return app.authorization_grant_type, app.client_type, app.redirect_uris


@pytest.mark.parametrize(
    "extra",
    [
        {"grant_types": ["password"]},
        {"grant_types": ["implicit"]},
        {"grant_types": ["client_credentials"]},
        {"token_endpoint_auth_method": "client_secret_basic"},
    ],
)
def test_put_with_unsafe_metadata_is_refused(registered, extra):
    before = snapshot(registered)
    assert put(registered, **extra).status_code == 400
    assert snapshot(registered) == before


@pytest.mark.parametrize("uri", ["https://user:pw@example.com/cb", "https://example.com/cb#frag"])
def test_put_with_bad_redirect_uri_is_refused(registered, uri):
    before = snapshot(registered)
    assert put(registered, redirect_uris=[uri]).status_code == 400
    assert snapshot(registered) == before


def test_put_with_http_redirect_uri_is_refused(registered):
    cfg = {**settings.OAUTH2_PROVIDER, "ALLOWED_REDIRECT_URI_SCHEMES": ["https"]}
    before = snapshot(registered)
    with override_settings(OAUTH2_PROVIDER=cfg):
        assert put(registered, redirect_uris=["http://example.com/cb"]).status_code == 400
    assert snapshot(registered) == before


def test_valid_put_still_works(registered):
    assert put(registered, redirect_uris=["https://example.org/cb"]).status_code == 200
    assert snapshot(registered)[2] == "https://example.org/cb"


def test_deactivated_gm_cannot_register(game_master):
    game_master.memberships.update(deactivated_at=timezone.now())
    assert register(game_master, redirect_uris=[HTTPS]).status_code in (401, 403)


def test_gm_of_archived_club_cannot_register(game_master, club):
    club.archived_at = timezone.now()
    club.save()
    assert register(game_master, redirect_uris=[HTTPS]).status_code in (401, 403)


def test_consent_page_shows_host_and_registrant(club_admin, game_master, login):
    app_id = register(club_admin, client_name="Claude", redirect_uris=["https://evil.example/cb"])
    client_id = app_id.json()["client_id"]
    params = authorize_params(client_id, redirect_uri="https://evil.example/cb")
    page = login(game_master).get("/oauth/authorize/?" + urlencode(params))
    text = page.content.decode()
    assert "evil.example" in text.split("wm-agent-consent")[1].split("<form")[0]
    assert "Only approve if you started this connection." in text
    assert "registered by Admin" in text


def test_consent_page_omits_registrant_for_own_client(game_master, login):
    client_id = register(game_master).json()["client_id"]
    page = login(game_master).get("/oauth/authorize/?" + urlencode(authorize_params(client_id)))
    assert "registered by" not in page.content.decode()


@override_settings(CACHES=CACHE)
def test_eleventh_registration_in_an_hour_is_limited(game_master):
    cache.clear()
    codes = [register(game_master, redirect_uris=[HTTPS]).status_code for _ in range(11)]
    assert codes[:10] == [201] * 10
    assert codes[10] == 429
