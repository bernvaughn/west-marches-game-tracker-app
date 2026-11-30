"""Tests for CSP form-action directive on the OAuth consent page."""

import json
from urllib.parse import urlencode

import pytest
from django.test import Client

REDIRECT = "http://localhost:6274/oauth/callback"
VERIFIER = "v" * 64
CHALLENGE = "a" * 43


def authorize_params(client_id, **extra):
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "scope": "mcp",
        "state": "xyz",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "resource": "http://testserver/mcp",
    }
    params.update(extra)
    return params


def register(user, auth_method="none", **extra):
    """Register an OAuth client as the given authenticated user."""
    client = Client()
    client.force_login(user)
    body = {
        "client_name": "Test Agent",
        "redirect_uris": [REDIRECT],
        "token_endpoint_auth_method": auth_method,
        "grant_types": ["authorization_code", "refresh_token"],
        **extra,
    }
    return client.post("/oauth/register/", json.dumps(body), content_type="application/json")


def _get_form_action_csp(response) -> str:
    """Extract form-action directive from CSP header."""
    csp = response.get("Content-Security-Policy", "")
    for part in csp.split(";"):
        part = part.strip()
        if part.startswith("form-action"):
            return part
    return ""


@pytest.fixture
def client_id(game_master):
    return register(game_master).json()["client_id"]


@pytest.fixture
def gm_client(game_master):
    c = Client()
    c.force_login(game_master)
    return c


@pytest.mark.django_db
def test_consent_get_has_redirect_origin_in_form_action(gm_client, client_id, club):
    """GET consent page includes the redirect URI origin in form-action."""
    params = authorize_params(client_id)
    url = "/oauth/authorize/?" + urlencode(params)
    page = gm_client.get(url)
    assert page.status_code == 200
    form_action = _get_form_action_csp(page)
    # Should contain 'self' and the redirect origin
    assert "'self'" in form_action
    assert "http://localhost:6274" in form_action
    # No wildcard
    assert "*" not in form_action


@pytest.mark.django_db
def test_consent_post_re_render_has_same_form_action(gm_client, client_id, club, other_club):
    """POST with validation error (no club selected) re-renders with same CSP."""
    params = authorize_params(client_id)
    url = "/oauth/authorize/?" + urlencode(params)
    gm_client.get(url)
    # POST without club (form error)
    data = {**params, "allow": "true"}
    response = gm_client.post(url, data)
    assert response.status_code == 200
    form_action = _get_form_action_csp(response)
    assert "'self'" in form_action
    assert "http://localhost:6274" in form_action
    assert "*" not in form_action


@pytest.mark.django_db
def test_consent_default_redirect_uri_uses_registered_origin(gm_client, game_master):
    """When no redirect_uri param, the app's default registered URI is used."""
    # Register with a specific redirect URI
    client = Client()
    client.force_login(game_master)
    body = {
        "client_name": "Default URI Test",
        "redirect_uris": ["https://example.test/callback"],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
    }
    reg = client.post("/oauth/register/", json.dumps(body), content_type="application/json")
    assert reg.status_code == 201
    client_id = reg.json()["client_id"]

    # Request without redirect_uri parameter
    params = authorize_params(client_id)
    del params["redirect_uri"]
    url = "/oauth/authorize/?" + urlencode(params)
    page = gm_client.get(url)
    assert page.status_code == 200
    form_action = _get_form_action_csp(page)
    assert "'self'" in form_action
    assert "https://example.test" in form_action
    assert "*" not in form_action


@pytest.mark.django_db
def test_consent_invalid_redirect_uri_adds_no_origin(gm_client, game_master, club):
    """Unregistered redirect_uri shows error page without extra form-action."""
    client = Client()
    client.force_login(game_master)
    body = {
        "client_name": "Invalid URI Test",
        "redirect_uris": ["https://example.test/callback"],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
    }
    reg = client.post("/oauth/register/", json.dumps(body), content_type="application/json")
    assert reg.status_code == 201
    client_id = reg.json()["client_id"]

    # Request with unregistered redirect_uri
    params = authorize_params(client_id, redirect_uri="https://evil.test/cb")
    url = "/oauth/authorize/?" + urlencode(params)
    page = gm_client.get(url)
    # Should be an error page (not 200 consent form)
    assert page.status_code != 200
    # If it renders an error page, it should not have the evil origin
    form_action = _get_form_action_csp(page)
    assert "evil.test" not in form_action


@pytest.mark.django_db
def test_other_page_form_action_stays_self_only(gm_client):
    """Non-consent pages keep form-action 'self' only."""
    # Home page (requires login)
    page = gm_client.get("/")
    assert page.status_code == 200
    form_action = _get_form_action_csp(page)
    assert form_action == "form-action 'self'"
    assert "*" not in form_action
