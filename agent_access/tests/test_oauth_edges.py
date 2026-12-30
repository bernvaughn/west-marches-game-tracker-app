"""Regression checks for agent consent, revocation, and MCP discovery."""

from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts.models import Membership
from agent_access.tests.test_a1_oauth import approve, register

pytestmark = pytest.mark.story("U2389")


@pytest.mark.parametrize("reason", ["ended", "archived"])
def test_consent_excludes_inactive_club(gm_client, game_master, club, other_club, reason):
    client_id = register(game_master).json()["client_id"]
    Membership.objects.create(user=game_master, club=other_club, is_game_master=True)
    if reason == "ended":
        Membership.objects.filter(user=game_master, club=other_club).update(
            deactivated_at=timezone.now()
        )
    else:
        other_club.archived_at = timezone.now()
        other_club.save(update_fields=["archived_at"])

    page, response = approve(gm_client, client_id, other_club)
    assert club.name in page.content.decode()
    assert other_club.name not in page.content.decode()
    assert response.status_code == 200  # The form rejects the submitted club.


@pytest.mark.django_db
def test_revoke_limit_per_client(client, settings):
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "oauth-revoke-test",
        }
    }
    cache.clear()
    url = "/oauth/revoke_token/"
    data = {"token": "invalid", "client_id": "unknown"}
    with patch("accounts.ratelimit.time") as clock:
        clock.time.return_value = 1000
        for _ in range(10):
            assert client.post(url, data).status_code == 401
        assert client.post(url, data).status_code == 429
        assert client.post(url, data, REMOTE_ADDR="192.0.2.1").status_code == 401
        clock.time.return_value += 60
        assert client.post(url, data).status_code == 401


def test_mcp_challenge_and_metadata_do_not_reveal_club(client, club):
    for slug in (club.slug, "no-such-club"):
        path = f"/mcp/{slug}"
        response = client.post(path)
        assert response.status_code == 401
        metadata = f"/.well-known/oauth-protected-resource{path}"
        assert response["WWW-Authenticate"] == (
            f'Bearer resource_metadata="http://testserver{metadata}"'
        )
        document = client.get(metadata)
        assert document.status_code == 200
        assert document.json()["resource"] == f"http://testserver{path}"
