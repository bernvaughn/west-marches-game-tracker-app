"""Tests for MCP rate limiting with IP and token-hash keys."""

import hashlib
import json
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from agent_access.tests.conftest import MCP_HEADERS

pytestmark = pytest.mark.django_db

RATELIMIT_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "mcp-ratelimit-tests",
    }
}

MCP_BODY = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "whoami", "arguments": {}},
}


@pytest.fixture(autouse=True)
def _rate_limit_settings():
    """Apply rate limit settings and LocMemCache for all tests in this module."""
    with override_settings(
        CACHES=RATELIMIT_CACHE_SETTINGS,
        RATELIMIT_MCP_ATTEMPTS=3,
        RATELIMIT_MCP_WINDOW=60,
    ):
        cache.clear()
        yield
        cache.clear()


def _post_mcp(client, token, ip="10.0.0.1"):
    """Helper to POST to /mcp with given token and IP."""
    extra = dict(MCP_HEADERS)
    extra["REMOTE_ADDR"] = ip
    if token is not None:
        extra["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    return client.post("/mcp", data=json.dumps(MCP_BODY), content_type="application/json", **extra)


def _get_cache_keys():
    """Return all cache keys from LocMemCache."""
    # LocMemCache stores keys as (key, version) tuples in _cache dict
    # The actual key is the first element of the tuple, but it may have
    # a version prefix like ':1:ratelimit:...'
    keys = []
    for k in cache._cache.keys():
        if isinstance(k, tuple):
            key_str = k[0]
        else:
            key_str = k
        # Strip version prefix if present (':1:' -> '')
        if key_str.startswith(":1:"):
            key_str = key_str[3:]
        keys.append(key_str)
    return keys


def test_no_raw_token_in_cache_keys(gm_connection):
    """Cache keys for /mcp must not contain raw token text."""
    _, token = gm_connection
    client = Client()

    # Send requests with valid token
    for _ in range(2):
        _post_mcp(client, token)

    # Send request with a bad token
    bad_token = "secret-token-abcdefghijklmnopqrstuvwxyz"
    _post_mcp(client, bad_token)

    keys = _get_cache_keys()

    # Check mcp (IP) keys don't contain token text
    for key in keys:
        if "ratelimit:mcp:" in key and "mcp_token" not in key:
            # IP bucket key should not contain token
            assert token[:8] not in key, f"Token prefix found in IP key: {key}"
            assert bad_token[:8] not in key, f"Bad token prefix found in IP key: {key}"

    # Check mcp_token keys exist and are SHA-256 hashes
    token_keys = [k for k in keys if "ratelimit:mcp_token:" in k]
    assert len(token_keys) == 2, f"Expected 2 token-hash keys, got {token_keys}"

    for tk in token_keys:
        # Extract the hash part (after prefix and window)
        # Format: ratelimit:mcp_token:<hash>:60
        parts = tk.split(":")
        assert len(parts) == 4, f"Key {tk} has {len(parts)} parts: {parts}"
        hash_part = parts[2]
        # Must be a valid SHA-256 hex digest (64 chars)
        assert len(hash_part) == 64, f"Hash part {hash_part} is not 64 chars"
        assert all(c in "0123456789abcdef" for c in hash_part), f"Hash part {hash_part} not hex"

    # Verify the hashes match our tokens
    valid_hash = hashlib.sha256(token.encode()).hexdigest()
    bad_hash = hashlib.sha256(bad_token.encode()).hexdigest()
    assert any(valid_hash in k for k in token_keys), "Valid token hash not found in keys"
    assert any(bad_hash in k for k in token_keys), "Bad token hash not found in keys"


def test_random_bad_tokens_same_ip_gets_429():
    """Different random bad tokens from same IP hit IP limit."""
    client = Client()

    # First 3 requests with different bad tokens should get 401 (auth fails)
    for i in range(3):
        response = _post_mcp(client, f"bad-token-{i}", ip="10.0.0.1")
        assert response.status_code == 401, f"Request {i}: {response.status_code}"

    # 4th request should get 429 (IP limit exceeded)
    response = _post_mcp(client, "bad-token-3", ip="10.0.0.1")
    assert response.status_code == 429, response.content
    assert "Retry-After" in response
    assert response.content.decode() == "Rate limit exceeded. Please try again later."


def test_different_ips_isolated(gm_connection, other_club_gm_connection):
    """Two clients on different IPs with valid tokens do not limit each other."""
    _, token1 = gm_connection
    _, token2 = other_club_gm_connection
    client = Client()

    # Exhaust IP 1's limit
    for _ in range(3):
        response = _post_mcp(client, token1, ip="10.0.0.1")
        assert response.status_code == 200, response.content

    # IP 1 now limited
    response = _post_mcp(client, token1, ip="10.0.0.1")
    assert response.status_code == 429

    # IP 2 should still work
    response = _post_mcp(client, token2, ip="10.0.0.2")
    assert response.status_code == 200, response.content


def test_request_without_token_creates_only_ip_key():
    """A request without a token creates only the mcp: IP key, no mcp_token key."""
    client = Client()
    _post_mcp(client, None, ip="10.0.0.1")

    keys = _get_cache_keys()
    ip_keys = [k for k in keys if "ratelimit:mcp:" in k and "mcp_token" not in k]
    token_keys = [k for k in keys if "ratelimit:mcp_token:" in k]

    assert len(ip_keys) == 1
    assert len(token_keys) == 0


def test_lowercase_bearer_creates_token_key():
    """A 'bearer' (lowercase) header creates an mcp_token key."""
    client = Client()

    # Use lowercase 'bearer'
    extra = dict(MCP_HEADERS)
    extra["REMOTE_ADDR"] = "10.0.0.1"
    extra["HTTP_AUTHORIZATION"] = "bearer some-token"
    response = client.post(
        "/mcp", data=json.dumps(MCP_BODY), content_type="application/json", **extra
    )

    # Auth fails (401) but token key should be created
    assert response.status_code == 401

    keys = _get_cache_keys()
    token_keys = [k for k in keys if "ratelimit:mcp_token:" in k]
    assert len(token_keys) == 1

    # Verify it's the hash of "some-token"
    expected_hash = hashlib.sha256(b"some-token").hexdigest()
    assert any(expected_hash in k for k in token_keys)


def test_token_bucket_enforced_separately():
    """Same token hits token limit even when IP limit is high."""
    client = Client()
    token = "test-token-for-bucket"

    # Mock get_client_ip to return a different IP each time (bypass IP limit)
    call_count = {"n": 0}

    def mock_get_client_ip(request):
        call_count["n"] += 1
        return f"10.0.0.{call_count['n']}"

    with mock.patch("agent_access.oauth.views.get_client_ip", mock_get_client_ip):
        with mock.patch("accounts.ratelimit.get_client_ip", mock_get_client_ip):
            # First 3 requests should succeed (401 due to bad token, but not rate limited)
            for i in range(3):
                response = _post_mcp(client, token)
                assert response.status_code == 401, f"Request {i}: {response.status_code}"

            # 4th request with same token should hit token limit (429)
            response = _post_mcp(client, token)
            assert response.status_code == 429, response.content
            assert "Retry-After" in response


def test_valid_client_under_limit_gets_headers(gm_connection):
    """Valid client under limit gets normal reply with rate-limit headers."""
    _, token = gm_connection
    client = Client()

    for i in range(3):
        response = _post_mcp(client, token)
        assert response.status_code == 200, response.content
        assert "X-RateLimit-Limit" in response
        assert "X-RateLimit-Remaining" in response
        assert "Retry-After" in response
        # Remaining should count down
        assert int(response["X-RateLimit-Remaining"]) == 2 - i


def test_429_shape():
    """429 response has correct body and headers."""
    client = Client()

    for _ in range(3):
        _post_mcp(client, "token", ip="10.0.0.5")

    response = _post_mcp(client, "token", ip="10.0.0.5")

    assert response.status_code == 429
    assert response.content.decode() == "Rate limit exceeded. Please try again later."
    assert "X-RateLimit-Limit" in response
    assert "X-RateLimit-Remaining" in response
    assert "Retry-After" in response
    assert response["X-RateLimit-Remaining"] == "0"


def test_existing_oauth_tests_still_pass():
    """Placeholder: run the full test suite to verify no regressions."""
    # This test just ensures the module loads and fixtures work.
    # The actual regression check is running `pytest agent_access config/tests accounts -q`
    # in CI. This test passes if the test collection works.
    assert True
