import importlib
import json
from datetime import timedelta
from urllib.parse import urlparse

import pytest
from django.apps import apps
from django.test import Client
from django.utils import timezone
from oauth2_provider.models import (
    get_access_token_model,
    get_application_model,
    get_refresh_token_model,
)

from agent_access.models import AgentConnection
from agent_access.tests.test_a1_oauth import (
    REDIRECT,
    approve,
    code_of,
    get_token,
    register,
)

pytestmark = pytest.mark.story("U484")

migration = importlib.import_module("agent_access.migrations.0012_hash_stored_oauth_tokens")


@pytest.fixture
def client_id(game_master):
    return register(game_master).json()["client_id"]


def refresh(client_id, raw):
    return Client().post(
        "/oauth/token/",
        {"grant_type": "refresh_token", "refresh_token": raw, "client_id": client_id},
    )


@pytest.mark.story("U484")
def test_password_grant_is_refused(game_master):
    app = get_application_model().objects.create(
        name="legacy",
        client_type="public",
        authorization_grant_type="password",
        redirect_uris=REDIRECT,
    )
    game_master.set_password("a-long-password-1")
    game_master.save()
    response = Client().post(
        "/oauth/token/",
        {
            "grant_type": "password",
            "username": game_master.get_username(),
            "password": "a-long-password-1",
            "client_id": app.client_id,
        },
    )
    assert response.status_code == 400
    assert not get_access_token_model().objects.exists()


def test_query_string_token_is_refused(gm_client, client_id, club):
    token = get_token(gm_client, client_id, club)["access_token"]
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = Client().post(
        f"/mcp?access_token={token}", json.dumps(body), content_type="application/json"
    )
    assert response.status_code == 401


def test_new_tokens_are_stored_hashed(gm_client, client_id, club):
    get_token(gm_client, client_id, club)
    for model in (get_access_token_model(), get_refresh_token_model()):
        rows = list(model.objects.all())
        assert rows
        assert all(row.token == "" and len(row.token_checksum) == 64 for row in rows)


def test_authorization_redirect_carries_issuer(gm_client, client_id, club):
    _, response = approve(gm_client, client_id, club)
    assert code_of(response)["iss"] == ["http://testserver"]
    assert urlparse(response["Location"]).netloc == urlparse(REDIRECT).netloc


def test_old_tokens_survive_the_migration(gm_client, client_id, club, game_master, mcp):
    old = get_token(gm_client, client_id, club)
    # Put the plaintext back, as the code before this change stored it.
    get_access_token_model().objects.update(token=old["access_token"])
    get_refresh_token_model().objects.update(token=old["refresh_token"])
    assert get_access_token_model().objects.exclude(token="").exists()

    migration.clear_plaintext_tokens(apps, None)

    for model in (get_access_token_model(), get_refresh_token_model()):
        assert not model.objects.exclude(token="").exists()
    assert mcp(old["access_token"], "whoami")[0] == 200
    assert refresh(client_id, old["refresh_token"]).status_code == 200
    assert AgentConnection.objects.filter(kind="oauth", user=game_master).exists()


def age_access_token(delta):
    get_access_token_model().objects.update(expires=timezone.now() - delta)


def test_refresh_token_unused_for_30_days_is_refused(gm_client, client_id, club):
    old = get_token(gm_client, client_id, club)
    age_access_token(timedelta(days=30, seconds=1))
    assert refresh(client_id, old["refresh_token"]).status_code == 400


def test_refresh_token_unused_for_29_days_works(gm_client, client_id, club):
    old = get_token(gm_client, client_id, club)
    age_access_token(timedelta(days=29))
    assert refresh(client_id, old["refresh_token"]).status_code == 200


def test_replayed_refresh_token_revokes_the_family(gm_client, client_id, club):
    first = get_token(gm_client, client_id, club)
    second = refresh(client_id, first["refresh_token"])
    assert second.status_code == 200
    assert refresh(client_id, first["refresh_token"]).status_code == 400
    assert refresh(client_id, second.json()["refresh_token"]).status_code == 400
