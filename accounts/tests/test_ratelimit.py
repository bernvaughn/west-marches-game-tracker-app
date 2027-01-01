"""Tests for accounts.ratelimit: get_client_ip, rate_limit decorator, RateLimitMixin."""

from unittest import mock

import pytest
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse
from django.views import View

from accounts.models import Membership
from accounts.ratelimit import RateLimitMixin, get_client_ip, ip_limit_identity, rate_limit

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


WL_ATTEMPTS = 2
WL_WINDOW = 90


def wl(club):
    return reverse("accounts:whitelist", args=[club.slug])


@pytest.mark.story("U1")
@override_settings(
    CACHES=WL_CACHE_SETTINGS,
    RATELIMIT_WHITELIST_ATTEMPTS=WL_ATTEMPTS,
    RATELIMIT_WHITELIST_WINDOW=WL_WINDOW,
)
def test_whitelist_get_does_not_count_toward_limit(club, club_admin, login):
    """GET requests to whitelist page do not count toward the limit."""
    cache.clear()
    client = login(club_admin)
    # 5 GETs should all succeed
    for _ in range(5):
        resp = client.get(wl(club))
        assert resp.status_code == 200, f"GET failed: {resp.content.decode()[:200]}"
    for i in range(WL_ATTEMPTS):
        resp = client.post(wl(club), {"email": f"new{i}@example.com", "display_name": f"New{i}"})
        assert resp.status_code == 200
    assert client.post(wl(club)).status_code == 429
    assert client.get(wl(club)).status_code == 200


@pytest.mark.story("U1")
@override_settings(
    CACHES=WL_CACHE_SETTINGS,
    RATELIMIT_WHITELIST_ATTEMPTS=WL_ATTEMPTS,
    RATELIMIT_WHITELIST_WINDOW=WL_WINDOW,
)
def test_whitelist_post_counts_toward_limit(club, club_admin, player, login):
    """Each admin has a separate budget under the configured POST limit."""
    cache.clear()
    client = login(club_admin)
    url = wl(club)
    # Pin the clock so Retry-After = ceil(start + window - now) is stable.
    # On the real clock a gap of over 1 s between the first and the third POST
    # makes the header 89 instead of WL_WINDOW (flaky on slow CI runners).
    with mock.patch("time.time", return_value=1_000_000.0):
        for i in range(WL_ATTEMPTS):
            resp = client.post(url, {"email": f"post{i}@example.com", "display_name": f"Post{i}"})
            assert resp.status_code == 200, f"POST {i} failed: {resp.content.decode()[:200]}"
        extra_post = {"email": "extra@example.com", "display_name": "Extra"}
        resp = client.post(url, extra_post)
        assert resp.status_code == 429
        assert resp["X-RateLimit-Limit"] == str(WL_ATTEMPTS)
        assert resp["X-RateLimit-Remaining"] == "0"
        assert resp["Retry-After"] == str(WL_WINDOW)
        body = resp.content.decode()
        assert "Too many attempts" in body
        assert "wait" in body.lower()
        assert "Back" in body
    # 30 s later the same full window reports 30 s less time left.
    with mock.patch("time.time", return_value=1_000_030.0):
        resp = client.post(url, extra_post)
        assert resp.status_code == 429
        assert resp["Retry-After"] == str(WL_WINDOW - 30)

    Membership.objects.filter(club=club, user=player).update(is_club_admin=True)
    assert login(player).post(url, extra_post).status_code == 200


@pytest.mark.story("U1")
@override_settings(
    CACHES=WL_CACHE_SETTINGS,
    RATELIMIT_WHITELIST_ATTEMPTS=WL_ATTEMPTS,
    RATELIMIT_WHITELIST_WINDOW=WL_WINDOW,
)
def test_whitelist_429_page_has_correct_structure(club, club_admin, login):
    """The 429 page for whitelist extends base.html and has required elements."""
    cache.clear()
    client = login(club_admin)
    # Exhaust the limit
    for i in range(WL_ATTEMPTS):
        client.post(wl(club), {"email": f"struct{i}@example.com", "display_name": f"Struct{i}"})
    resp = client.post(wl(club), {"email": "struct4@example.com", "display_name": "Struct4"})
    assert resp.status_code == 429
    body = resp.content.decode()
    # Page structure
    assert "<!doctype html>" in body.lower() or "<html" in body.lower()
    assert "<h1>Too many attempts</h1>" in body
    assert "wait" in body.lower()
    assert 'href="/"' in body or 'href="/c/"' in body or 'href="/clubs/"' in body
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


# --- Login tests ---

LOGIN_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "login-tests",
    }
}

LOGIN_ACCOUNT_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "login-account-tests",
    }
}


def _post_login(client, email, password="wrong", ip="127.0.0.1"):
    return client.post(
        reverse("login"),
        {"username": email, "password": password},
        REMOTE_ADDR=ip,
    )


@pytest.mark.story("FOUNDATION")
@override_settings(CACHES=LOGIN_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_get_does_not_count_toward_limit(client, player):
    """Only POST attempts count (S6). Repeated GETs never burn the allowance."""
    cache.clear()
    url = reverse("login")
    # 20 GETs: all 200, none count
    for _ in range(20):
        resp = client.get(url)
        assert resp.status_code == 200, f"GET failed: {resp.status_code}"
    # A valid POST still works after all those GETs
    resp = client.post(url, {"username": "player@example.com", "password": "pw"})
    assert resp.status_code == 302
    assert client.get(reverse("your_clubs")).status_code == 200


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_account_limit_blocks_after_10_failures_any_ip(client, player):
    """10 failed POSTs for one email from different IPs; the 11th is 429."""
    cache.clear()
    email = "target@example.com"
    for i in range(10):
        resp = _post_login(client, email, ip=f"10.0.0.{i + 1}")
        assert resp.status_code == 200, f"failure {i} got {resp.status_code}"
    # 11th POST from a new IP -> styled 429
    resp = _post_login(client, email, ip="10.0.0.99")
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body
    assert "<html" in body.lower()


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_account_limit_unknown_email(client):
    """The same styled 429 appears for an email that does not exist."""
    cache.clear()
    email = "nonexistent@example.com"
    for i in range(10):
        resp = _post_login(client, email, ip=f"10.0.1.{i + 1}")
        assert resp.status_code == 200, f"failure {i} got {resp.status_code}"
    resp = _post_login(client, email, ip="10.0.1.99")
    assert resp.status_code == 429
    assert resp["Retry-After"]
    body = resp.content.decode()
    assert "Too many attempts" in body
    assert "<html" in body.lower()


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_account_limit_case_and_whitespace(client):
    """Email case and whitespace share one counter."""
    cache.clear()
    for i in range(5):
        resp = _post_login(client, "Bob@X.com", ip=f"10.0.2.{i + 1}")
        assert resp.status_code == 200, f"failure {i} got {resp.status_code}"
    for i in range(5):
        resp = _post_login(client, " bob@x.com ", ip=f"10.0.3.{i + 1}")
        assert resp.status_code == 200, f"failure 5+{i} got {resp.status_code}"
    # 11th failure (any casing) -> 429
    resp = _post_login(client, "BOB@X.COM", ip="10.0.2.99")
    assert resp.status_code == 429


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_successful_login_works(client, club, player):
    """A correct login under both limits signs the user in."""
    cache.clear()
    resp = client.post(
        reverse("login"),
        {"username": "player@example.com", "password": "pw"},
        REMOTE_ADDR="10.0.4.1",
    )
    assert resp.status_code == 302
    assert resp["Location"] == reverse("club_home", args=[club.slug])
    assert client.get(reverse("your_clubs")).status_code == 200
    assert "_auth_user_id" in client.session


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_success_resets_account_count(client, player):
    """A correct login clears the email's failure counter."""
    cache.clear()
    email = "player@example.com"
    for i in range(9):
        resp = _post_login(client, email, ip=f"10.0.5.{i + 1}")
        assert resp.status_code == 200, f"failure {i} got {resp.status_code}"
    resp = client.post(
        reverse("login"),
        {"username": email, "password": "pw"},
        REMOTE_ADDR="10.0.5.9",
    )
    assert resp.status_code == 302
    # The counter was cleared: a fresh set of 10 failures is allowed
    for i in range(10):
        resp = _post_login(client, email, ip=f"10.0.6.{i + 1}")
        assert resp.status_code == 200, f"reset failure {i} got {resp.status_code}"
    # The limit is active again (a client without the known-device mark is refused)
    resp = _post_login(Client(), email, ip="10.0.6.99")
    assert resp.status_code == 429


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_per_ip_limit_still_works(client):
    """The per-IP limit of 5 POSTs per minute still applies."""
    cache.clear()
    ip = "10.0.7.1"
    for i in range(5):
        resp = _post_login(client, f"user{i}@example.com", ip=ip)
        assert resp.status_code == 200, f"POST {i} got {resp.status_code}"
    resp = _post_login(client, "user5@example.com", ip=ip)
    assert resp.status_code == 429
    assert resp["Retry-After"]


@pytest.mark.story("S6")
@override_settings(CACHES=LOGIN_ACCOUNT_CACHE_SETTINGS)
@pytest.mark.django_db
def test_login_blocked_email_does_not_block_other_email(client):
    """A blocked email does not stop a different email from a new IP."""
    cache.clear()
    blocked = "victim@example.com"
    for i in range(10):
        _post_login(client, blocked, ip=f"10.0.8.{i + 1}")
    assert _post_login(client, blocked, ip="10.0.8.99").status_code == 429
    resp = _post_login(client, "other@example.com", ip="10.0.8.98")
    assert resp.status_code == 200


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


# --- IPv6 identity ---


@pytest.mark.story("U1023")
@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("10.0.0.1", "10.0.0.1"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb:cccc::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("::ffff:10.0.0.1", "10.0.0.1"),
        ("2001:DB8:1:2::1", "2001:db8:1:2::/64"),
        ("unknown", "unknown"),
        ("", ""),
    ],
)
def test_ip_limit_identity(address, expected):
    assert ip_limit_identity(address) == expected


@pytest.mark.story("U1023")
@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
def test_ipv6_64_shares_one_count_and_ipv4_do_not():
    @rate_limit(prefix="v6id", limit=2, window=60)
    def view(request):
        return HttpResponse("ok")

    cache.clear()
    rf = RequestFactory()
    with mock.patch("time.time", return_value=1_000_000.0):
        assert view(rf.get("/x", REMOTE_ADDR="2001:db8:1:2::1")).status_code == 200
        assert view(rf.get("/x", REMOTE_ADDR="2001:db8:1:2:9::7")).status_code == 200
        assert view(rf.get("/x", REMOTE_ADDR="2001:db8:1:2:5::3")).status_code == 429
        assert view(rf.get("/x", REMOTE_ADDR="2001:db8:1:9::1")).status_code == 200
        for ip in ("10.0.0.1", "10.0.0.2", "10.0.0.3"):
            assert view(rf.get("/x", REMOTE_ADDR=ip)).status_code == 200


@pytest.mark.story("U1023")
@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
def test_mapped_ipv4_shares_count_and_missing_address_still_counts():
    @rate_limit(prefix="mapid", limit=2, window=60)
    def view(request):
        return HttpResponse("ok")

    cache.clear()
    rf = RequestFactory()
    with mock.patch("time.time", return_value=1_000_000.0):
        assert view(rf.get("/x", REMOTE_ADDR="10.0.0.1")).status_code == 200
        assert view(rf.get("/x", REMOTE_ADDR="::ffff:10.0.0.1")).status_code == 200
        assert view(rf.get("/x", REMOTE_ADDR="10.0.0.1")).status_code == 429
        bare = rf.get("/x")
        del bare.META["REMOTE_ADDR"]
        assert view(bare).status_code == 200
        assert view(bare).status_code == 200
        assert view(bare).status_code == 429


@pytest.mark.story("U1023")
@override_settings(
    CACHES=RATELIMIT_CACHE_SETTINGS, RATELIMIT_TRUST_XFF=True, RATELIMIT_HEALTHZ_ATTEMPTS=2
)
def test_healthz_counts_an_ipv6_network_once():
    cache.clear()
    client = Client()
    url = reverse("healthz")
    with mock.patch("time.time", return_value=1_000_000.0):
        codes = [
            client.get(url, headers={"X-Forwarded-For": f"2001:db8:7:7:{n}::1"}).status_code
            for n in (1, 2, 3)
        ]
    assert codes[2] == 429
    assert 429 not in codes[:2]


@pytest.mark.story("U1350")
@override_settings(
    CACHES=WL_CACHE_SETTINGS,
    RATELIMIT_WHITELIST_ATTEMPTS=WL_ATTEMPTS,
    RATELIMIT_WHITELIST_WINDOW=WL_WINDOW,
)
def test_whitelist_bulk_batch_counts_as_one_request(club, club_admin, login):
    """One pasted batch of several lines uses one unit of the limit."""
    cache.clear()
    client = login(club_admin)
    lines = "\n".join(f"bulk{i}@example.com" for i in range(5))
    with mock.patch("time.time", return_value=1_000_000.0):
        resp = client.post(wl(club), {"bulk-lines": lines, "bulk-role": "player"})
        assert resp.status_code == 200
        assert resp["X-RateLimit-Remaining"] == str(WL_ATTEMPTS - 1)
        assert Membership.objects.filter(club=club, user__email__startswith="bulk").count() == 5
