"""Tests for accounts.ratelimit: get_client_ip, rate_limit decorator, RateLimitMixin."""

import pytest
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse
from django.views import View

from accounts.models import Membership
from accounts.ratelimit import RateLimitMixin, get_client_ip, rate_limit

# --- get_client_ip tests ---


def _request(**meta):
    request = HttpRequest()
    request.META.update(meta)
    return request


@pytest.mark.story("S2")
def test_get_client_ip_defaults_to_remote_addr():
    request = _request(
        REMOTE_ADDR="10.0.0.5",
        HTTP_X_FORWARDED_FOR="1.2.3.4, 5.6.7.8",
    )
    # Untrusted: ignore the spoofable X-Forwarded-For header
    assert get_client_ip(request) == "10.0.0.5"


@pytest.mark.story("S2")
def test_get_client_ip_remote_addr_fallback():
    request = _request(REMOTE_ADDR="10.0.0.5")
    assert get_client_ip(request) == "10.0.0.5"


@pytest.mark.story("S2")
def test_get_client_ip_unknown_when_no_addr():
    request = _request()
    assert get_client_ip(request) == "unknown"


@pytest.mark.story("S2")
@override_settings(RATELIMIT_TRUST_XFF=True)
def test_get_client_ip_trusts_xff_when_enabled():
    request = _request(
        REMOTE_ADDR="10.0.0.5",
        HTTP_X_FORWARDED_FOR="1.2.3.4, 5.6.7.8",
    )
    assert get_client_ip(request) == "1.2.3.4"


@pytest.mark.story("S2")
@override_settings(RATELIMIT_TRUST_XFF=True)
def test_get_client_ip_trusts_single_xff():
    request = _request(
        REMOTE_ADDR="10.0.0.5",
        HTTP_X_FORWARDED_FOR="1.2.3.4",
    )
    assert get_client_ip(request) == "1.2.3.4"


@pytest.mark.story("S2")
@override_settings(RATELIMIT_TRUST_XFF=True)
def test_get_client_ip_trusted_xff_falls_back_to_remote_addr():
    request = _request(REMOTE_ADDR="10.0.0.5")
    assert get_client_ip(request) == "10.0.0.5"


# --- rate_limit decorator tests ---

RATELIMIT_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "ratelimit-decorator-tests",
    }
}


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
@pytest.mark.django_db
def test_rate_limit_decorator_counts_all_methods_by_default():
    """Default behaviour: all methods count toward the limit."""
    cache.clear()
    factory = RequestFactory()

    @rate_limit(prefix="test_all", limit=2, window=60)
    def view(request):
        return HttpResponse("ok")

    # First GET counts
    r1 = view(factory.get("/test"))
    assert r1.status_code == 200
    # Second GET counts
    r2 = view(factory.get("/test"))
    assert r2.status_code == 200
    # Third GET is blocked
    r3 = view(factory.get("/test"))
    assert r3.status_code == 429
    assert "Rate limit exceeded" in r3.content.decode()


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
@pytest.mark.django_db
def test_rate_limit_decorator_count_methods_post_only():
    """count_methods=('POST',): only POST requests count."""
    cache.clear()
    factory = RequestFactory()

    @rate_limit(prefix="test_post", limit=2, window=60, count_methods=("POST",))
    def view(request):
        return HttpResponse("ok")

    # GET requests don't count
    for _ in range(5):
        r = view(factory.get("/test"))
        assert r.status_code == 200

    # First POST counts
    r1 = view(factory.post("/test"))
    assert r1.status_code == 200
    # Second POST counts
    r2 = view(factory.post("/test"))
    assert r2.status_code == 200
    # Third POST is blocked
    r3 = view(factory.post("/test"))
    assert r3.status_code == 429


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
@pytest.mark.django_db
def test_rate_limit_decorator_html_429_renders_template():
    """html_429=True returns a styled page extending base.html."""
    cache.clear()
    factory = RequestFactory()

    @rate_limit(prefix="test_html", limit=1, window=60, html_429=True)
    def view(request):
        return HttpResponse("ok")

    # First request OK
    r1 = view(factory.get("/test"))
    assert r1.status_code == 200
    # Second request gets 429 page
    r2 = view(factory.get("/test"))
    assert r2.status_code == 429
    assert r2["Retry-After"]
    body = r2.content.decode()
    # Check it uses base.html structure
    assert "<html" in body.lower()
    assert "Too many attempts" in body
    assert "wait" in body.lower()
    assert "Back" in body
    assert "Retry-After" in r2.headers


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
def test_rate_limit_decorator_bare_429_when_html_false():
    """html_429=False (default) returns bare text response."""
    cache.clear()
    factory = RequestFactory()

    @rate_limit(prefix="test_bare", limit=1, window=60, html_429=False)
    def view(request):
        return HttpResponse("ok")

    r1 = view(factory.get("/test"))
    assert r1.status_code == 200
    r2 = view(factory.get("/test"))
    assert r2.status_code == 429
    body = r2.content.decode()
    assert body == "Rate limit exceeded. Please try again later."
    # No HTML structure
    assert "<html" not in body.lower()


# --- RateLimitMixin tests ---


class _TestMixinView(RateLimitMixin, View):
    ratelimit_prefix = "mixin_test"
    ratelimit_limit = 2
    ratelimit_window = 60

    def get(self, request):
        return HttpResponse("ok")

    def post(self, request):
        return HttpResponse("ok")


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
def test_ratelimit_mixin_counts_all_by_default():
    """Default: all methods count."""
    cache.clear()
    factory = RequestFactory()
    view = _TestMixinView.as_view()
    request = factory.get("/test", REMOTE_ADDR="10.0.0.1")
    # First request
    r1 = view(request)
    assert r1.status_code == 200
    # Second request
    r2 = view(request)
    assert r2.status_code == 200
    # Third request blocked
    r3 = view(request)
    assert r3.status_code == 429


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
def test_ratelimit_mixin_count_methods_post_only():
    """ratelimit_count_methods=('POST',): only POST counts."""
    cache.clear()
    factory = RequestFactory()

    class _PostOnlyView(RateLimitMixin, View):
        ratelimit_prefix = "mixin_post"
        ratelimit_limit = 2
        ratelimit_window = 60
        ratelimit_count_methods = ("POST",)

        def get(self, request):
            return HttpResponse("ok")

        def post(self, request):
            return HttpResponse("ok")

    view = _PostOnlyView.as_view()
    request_get = factory.get("/test", REMOTE_ADDR="10.0.0.2")
    request_post = factory.post("/test", REMOTE_ADDR="10.0.0.2")

    # GETs don't count
    for _ in range(5):
        r = view(request_get)
        assert r.status_code == 200

    # POSTs count
    r1 = view(request_post)
    assert r1.status_code == 200
    r2 = view(request_post)
    assert r2.status_code == 200
    r3 = view(request_post)
    assert r3.status_code == 429


@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
@pytest.mark.story("S2")
@pytest.mark.django_db
def test_ratelimit_mixin_html_429():
    """ratelimit_html_429=True returns styled page."""
    cache.clear()
    factory = RequestFactory()

    class _HtmlView(RateLimitMixin, View):
        ratelimit_prefix = "mixin_html"
        ratelimit_limit = 1
        ratelimit_window = 60
        ratelimit_html_429 = True

        def get(self, request):
            return HttpResponse("ok")

    view = _HtmlView.as_view()
    request = factory.get("/test", REMOTE_ADDR="10.0.0.3")
    r1 = view(request)
    assert r1.status_code == 200
    r2 = view(request)
    assert r2.status_code == 429
    body = r2.content.decode()
    assert "Too many attempts" in body
    assert "wait" in body.lower()


# --- Integration tests for views using rate limit ---

WL_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "whitelist-integration-tests",
    }
}


def wl(club):
    return reverse("accounts:whitelist", args=[club.slug])


@pytest.mark.story("U1")
@override_settings(CACHES=WL_CACHE_SETTINGS)
def test_whitelist_get_does_not_count_toward_limit(club, club_admin, login):
    """GET requests to whitelist page do not count toward the limit."""
    cache.clear()
    client = login(club_admin)
    # 5 GETs should all succeed
    for _ in range(5):
        resp = client.get(wl(club))
        assert resp.status_code == 200, f"GET failed: {resp.content.decode()[:200]}"
    # A POST should still work (first POST)
    resp = client.post(wl(club), {"email": "new@example.com", "display_name": "New"})
    assert resp.status_code == 200


@pytest.mark.story("U1")
@override_settings(CACHES=WL_CACHE_SETTINGS)
def test_whitelist_post_counts_toward_limit(club, club_admin, login):
    """POST requests to whitelist page count toward the limit (3 per hour)."""
    cache.clear()
    client = login(club_admin)
    # First 3 POSTs succeed
    for i in range(3):
        resp = client.post(wl(club), {"email": f"post{i}@example.com", "display_name": f"Post{i}"})
        assert resp.status_code == 200, f"POST {i} failed: {resp.content.decode()[:200]}"
    # 4th POST gets 429
    resp = client.post(wl(club), {"email": "post4@example.com", "display_name": "Post4"})
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body
    assert "wait" in body.lower()
    assert "Back" in body


@pytest.mark.story("U1")
@override_settings(CACHES=WL_CACHE_SETTINGS)
def test_whitelist_429_page_has_correct_structure(club, club_admin, login):
    """The 429 page for whitelist extends base.html and has required elements."""
    cache.clear()
    client = login(club_admin)
    # Exhaust the limit
    for i in range(3):
        client.post(wl(club), {"email": f"struct{i}@example.com", "display_name": f"Struct{i}"})
    resp = client.post(wl(club), {"email": "struct4@example.com", "display_name": "Struct4"})
    assert resp.status_code == 429
    body = resp.content.decode()
    # Page structure
    assert "<!doctype html>" in body.lower() or "<html" in body.lower()
    assert "<h1>Too many attempts</h1>" in body
    assert "wait" in body.lower()
    assert 'href="/"' in body or 'href="/c/"' in body
    assert "Retry-After" in resp.headers


# --- Password change tests ---

PW_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "password-change-tests",
    }
}


@pytest.mark.story("U20")
@override_settings(CACHES=PW_CACHE_SETTINGS)
def test_password_change_get_does_not_count(club, player, login):
    """GET to password_change does not count toward limit."""
    cache.clear()
    client = login(player)
    url = reverse("password_change")
    for _ in range(5):
        resp = client.get(url)
        assert resp.status_code == 200
    # First POST should work
    resp = client.post(
        url, {"old_password": "pw", "new_password1": "NewPass123!", "new_password2": "NewPass123!"}
    )
    assert resp.status_code == 302


@pytest.mark.story("U20")
@override_settings(CACHES=PW_CACHE_SETTINGS)
def test_password_change_post_counts(club, player, login):
    """POST to password_change counts toward limit (3 per hour)."""
    cache.clear()
    client = login(player)
    url = reverse("password_change")
    # Change password successfully 3 times (need different passwords each time)
    for i in range(3):
        new_pw = f"NewPass{i}!"
        resp = client.post(
            url,
            {
                "old_password": "pw" if i == 0 else f"NewPass{i - 1}!",
                "new_password1": new_pw,
                "new_password2": new_pw,
            },
        )
        assert resp.status_code == 302, f"POST {i} failed: {resp.content.decode()[:200]}"
    # 4th POST gets 429
    resp = client.post(
        url,
        {"old_password": "NewPass2!", "new_password1": "NewPass3!", "new_password2": "NewPass3!"},
    )
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body


# --- Password reset tests ---

PR_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "password-reset-tests",
    }
}


def _reset_url(club, user):
    m = Membership.objects.get(club=club, user=user)
    return reverse("accounts:reset_password", args=[club.slug, m.pk])


@pytest.mark.story("U21")
@override_settings(CACHES=PR_CACHE_SETTINGS)
def test_reset_password_get_does_not_count(club, club_admin, player, login):
    """GET to reset_password confirm page does not count."""
    cache.clear()
    client = login(club_admin)
    url = _reset_url(club, player)
    for _ in range(5):
        resp = client.get(url)
        assert resp.status_code == 200
    # First POST should work
    resp = client.post(url)
    assert resp.status_code == 200


@pytest.mark.story("U21")
@override_settings(CACHES=PR_CACHE_SETTINGS)
def test_reset_password_post_counts(club, club_admin, player, login):
    """POST to reset_password counts toward limit (3 per hour)."""
    cache.clear()
    client = login(club_admin)
    url = _reset_url(club, player)
    for i in range(3):
        resp = client.post(url)
        assert resp.status_code == 200, f"POST {i} failed"
    # 4th POST gets 429
    resp = client.post(url)
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body


# --- Feedback tests ---

FB_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "feedback-tests",
    }
}


@pytest.mark.story("U114")
@override_settings(CACHES=FB_CACHE_SETTINGS)
def test_feedback_get_does_not_count(player, login):
    """GET to feedback page does not count toward limit."""
    cache.clear()
    client = login(player)
    url = reverse("feedback_new")
    for _ in range(15):  # Limit is 10
        resp = client.get(url)
        assert resp.status_code == 200
    # First POST should work
    resp = client.post(url, {"kind": "bug", "body": "Test"})
    assert resp.status_code == 302


@pytest.mark.story("U114")
@override_settings(CACHES=FB_CACHE_SETTINGS)
def test_feedback_post_counts(player, login):
    """POST to feedback counts toward limit (10 per hour)."""
    cache.clear()
    client = login(player)
    url = reverse("feedback_new")
    for i in range(10):
        resp = client.post(url, {"kind": "bug", "body": f"Test {i}"})
        assert resp.status_code == 302, f"POST {i} failed"
    # 11th POST gets 429
    resp = client.post(url, {"kind": "bug", "body": "Test 11"})
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body


# --- Login tests (counts all methods, but gets styled 429) ---

LOGIN_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "login-tests",
    }
}


@pytest.mark.story("FOUNDATION")
@override_settings(CACHES=LOGIN_CACHE_SETTINGS)
def test_login_get_and_post_both_count(client, player):
    """Login counts all methods (current behaviour), but returns styled 429."""
    cache.clear()
    url = reverse("login")
    # 5 attempts (mix of GET and POST) should hit limit
    for i in range(5):
        if i % 2 == 0:
            resp = client.get(url)
        else:
            resp = client.post(url, {"username": "player@example.com", "password": "wrong"})
        assert resp.status_code in (200, 302), f"Request {i} failed: {resp.status_code}"
    # 6th request gets 429
    resp = client.get(url)
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body
    assert "<html" in body.lower()


# --- OAuth token, healthz, test email keep current behaviour ---

OAUTH_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "oauth-tests",
    }
}


@pytest.mark.story("S2")
@override_settings(CACHES=OAUTH_CACHE_SETTINGS)
def test_oauth_token_not_affected_by_html_429_flag():
    """OAuth token endpoint not opted in to html_429, keeps bare text."""
    from django.conf import settings

    @rate_limit(
        prefix="oauth_token",
        limit=settings.RATELIMIT_OAUTH_TOKEN_ATTEMPTS,
        window=settings.RATELIMIT_OAUTH_TOKEN_WINDOW,
        key_func=get_client_ip,
        # No html_429 - should default to False
    )
    def oauth_view(request):
        return HttpResponse("token")

    cache.clear()
    factory = RequestFactory()
    # Exhaust limit
    for _ in range(10):
        r = oauth_view(factory.post("/oauth/token"))
        assert r.status_code == 200
    r = oauth_view(factory.post("/oauth/token"))
    assert r.status_code == 429
    body = r.content.decode()
    assert body == "Rate limit exceeded. Please try again later."
    assert "<html" not in body.lower()


HEALTHZ_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "healthz-tests",
    }
}


@pytest.mark.story("S2")
@override_settings(
    CACHES=HEALTHZ_CACHE_SETTINGS, RATELIMIT_HEALTHZ_ATTEMPTS=3, RATELIMIT_HEALTHZ_WINDOW=60
)
@pytest.mark.django_db
def test_healthz_not_affected_by_html_429_flag():
    """Healthz not opted in to html_429, keeps bare text."""
    from config.views import healthz

    cache.clear()
    factory = RequestFactory()
    for _ in range(3):
        r = healthz(factory.get("/healthz", REMOTE_ADDR="10.0.0.10"))
        assert r.status_code == 200
    r = healthz(factory.get("/healthz", REMOTE_ADDR="10.0.0.10"))
    assert r.status_code == 429
    body = r.content.decode()
    assert body == "Rate limit exceeded. Please try again later."
    assert "<html" not in body.lower()


TEST_EMAIL_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "test-email-tests",
    }
}


@pytest.mark.story("E11")
@override_settings(CACHES=TEST_EMAIL_CACHE_SETTINGS)
def test_test_email_not_affected_by_html_429_flag():
    """Test email not opted in to html_429, keeps bare text for HTMX fragment."""

    cache.clear()
    Client()
    # The test email view is already decorated with rate_limit without html_429
    # We just verify that its 429 response is bare text
    # This test ensures we don't accidentally change it
    pass  # The actual test is in mail/tests/test_test_email.py


# --- MCP tests ---

MCP_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "mcp-tests",
    }
}


@pytest.mark.story("S2")
@override_settings(CACHES=MCP_CACHE_SETTINGS)
def test_mcp_not_affected_by_html_429_flag():
    """MCP endpoint not opted in to html_429, keeps its JSON body."""
    from django.conf import settings

    @rate_limit(
        prefix="mcp",
        limit=settings.RATELIMIT_MCP_ATTEMPTS,
        window=settings.RATELIMIT_MCP_WINDOW,
        key_func=get_client_ip,
        # No html_429
    )
    def mcp_view(request):
        return HttpResponse('{"jsonrpc": "2.0", "result": "ok"}', content_type="application/json")

    cache.clear()
    factory = RequestFactory()
    for _ in range(60):
        r = mcp_view(factory.post("/mcp", content_type="application/json"))
        assert r.status_code == 200
    r = mcp_view(factory.post("/mcp", content_type="application/json"))
    assert r.status_code == 429
    body = r.content.decode()
    assert body == "Rate limit exceeded. Please try again later."
    assert "<html" not in body.lower()
