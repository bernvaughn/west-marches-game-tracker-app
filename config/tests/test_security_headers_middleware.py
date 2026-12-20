"""Tests for SecurityHeadersMiddleware."""

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse
from django.utils.csp import CSP

from config.csp import csp_with
from config.middleware import SecurityHeadersMiddleware
from conftest import csp_violations


class TestSecurityHeadersMiddleware:
    """Test that SecurityHeadersMiddleware adds the required security headers."""

    @pytest.fixture
    def middleware(self):
        """Create middleware instance with a simple get_response."""

        def get_response(request):
            return HttpResponse("OK")

        return SecurityHeadersMiddleware(get_response)

    @pytest.fixture
    def factory(self):
        """Create a request factory."""
        return RequestFactory()

    def test_referrer_policy_header(self, middleware, factory):
        """Test Referrer-Policy header is added with correct value."""
        request = factory.get("/")
        response = middleware(request)

        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"

    def test_permissions_policy_header(self, middleware, factory):
        """Test Permissions-Policy header is added with restrictive defaults."""
        request = factory.get("/")
        response = middleware(request)

        expected = (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )
        assert response["Permissions-Policy"] == expected

    def test_cross_origin_opener_policy_header(self, middleware, factory):
        """Test Cross-Origin-Opener-Policy header is added."""
        request = factory.get("/")
        response = middleware(request)

        assert response["Cross-Origin-Opener-Policy"] == "same-origin"

    def test_cross_origin_embedder_policy_header(self, middleware, factory):
        """Test Cross-Origin-Embedder-Policy header is added."""
        request = factory.get("/")
        response = middleware(request)

        assert response["Cross-Origin-Embedder-Policy"] == "require-corp"

    def test_all_headers_present_on_response(self, middleware, factory):
        """Test all four security headers are present on every response."""
        request = factory.get("/")
        response = middleware(request)

        assert "Referrer-Policy" in response
        assert "Permissions-Policy" in response
        assert "Cross-Origin-Opener-Policy" in response
        assert "Cross-Origin-Embedder-Policy" in response

    def test_headers_on_post_request(self, middleware, factory):
        """Test headers are added on POST requests too."""
        request = factory.post("/", {"data": "test"})
        response = middleware(request)

        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response["Cross-Origin-Opener-Policy"] == "same-origin"

    def test_headers_on_error_response(self, middleware, factory):
        """Test headers are added on error responses (404, 500)."""

        def error_response(request):
            return HttpResponse("Not Found", status=404)

        middleware_404 = SecurityHeadersMiddleware(error_response)
        request = factory.get("/nonexistent")
        response = middleware_404(request)

        assert response.status_code == 404
        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response["Cross-Origin-Opener-Policy"] == "same-origin"

    def test_headers_on_json_response(self, middleware, factory):
        """Test headers are added on JSON API responses."""
        request = factory.get("/api/test", HTTP_ACCEPT="application/json")
        response = middleware(request)

        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response["Permissions-Policy"] == (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )

    def test_add_security_headers_static_method(self):
        """Test the static add_security_headers method directly."""
        response = HttpResponse("Test")
        SecurityHeadersMiddleware.add_security_headers(response)

        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response["Permissions-Policy"] == (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )
        assert response["Cross-Origin-Opener-Policy"] == "same-origin"
        assert response["Cross-Origin-Embedder-Policy"] == "require-corp"

    def test_middleware_chaining(self, factory):
        """Test middleware works when chained with other middleware."""

        def inner_response(request):
            return HttpResponse("Inner")

        def outer_middleware(get_response):
            def middleware(request):
                response = get_response(request)
                response["X-Custom"] = "test"
                return response

            return middleware

        # Create a chain: outer -> security -> inner
        security = SecurityHeadersMiddleware(inner_response)
        outer = outer_middleware(security)

        request = factory.get("/")
        response = outer(request)

        # All headers should be present
        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response["Cross-Origin-Opener-Policy"] == "same-origin"
        assert response["X-Custom"] == "test"


class TestDeadXssSettingRemoved:
    """Test the dead SECURE_BROWSER_XSS_FILTER setting is gone."""

    @pytest.fixture
    def middleware(self):
        """Create middleware instance with a simple get_response."""

        def get_response(request):
            return HttpResponse("OK")

        return SecurityHeadersMiddleware(get_response)

    @pytest.fixture
    def factory(self):
        """Create a request factory."""
        return RequestFactory()

    def test_secure_browser_xss_filter_setting_absent(self):
        """Django 6.1 removed SECURE_BROWSER_XSS_FILTER; it must not be set."""
        assert not hasattr(settings, "SECURE_BROWSER_XSS_FILTER")

    def test_no_xss_protection_header_on_response(self, middleware, factory):
        """No X-XSS-Protection header is sent; the header is deprecated."""
        request = factory.get("/")
        response = middleware(request)

        assert "X-XSS-Protection" not in response


class TestCspSettingsStrict:
    """Test that the real CSP settings contain no unsafe-inline."""

    def test_script_src_has_no_unsafe_inline(self):
        """script-src must not contain 'unsafe-inline' (real production CSP)."""
        directives = settings.SECURE_CSP
        script_src = directives.get("script-src", ())
        assert "'unsafe-inline'" not in script_src, (
            f"script-src contains 'unsafe-inline': {script_src}"
        )

    def test_style_src_has_no_unsafe_inline(self):
        """style-src must not contain 'unsafe-inline' (real production CSP)."""
        directives = settings.SECURE_CSP
        style_src = directives.get("style-src", ())
        assert "'unsafe-inline'" not in style_src, (
            f"style-src contains 'unsafe-inline': {style_src}"
        )

    def test_default_src_has_no_unsafe_inline(self):
        """default-src must not contain 'unsafe-inline' (real production CSP)."""
        directives = settings.SECURE_CSP
        default_src = directives.get("default-src", ())
        assert "'unsafe-inline'" not in default_src, (
            f"default-src contains 'unsafe-inline': {default_src}"
        )


class TestCspViolationsHelper:
    """Unit tests for the csp_violations() helper in conftest.py."""

    def test_csp_violations_matches_csp_text(self):
        """'Content Security Policy' text is flagged."""
        texts = [
            "Executing inline script violates the following Content Security Policy directive",
            "ordinary console message",
        ]
        result = csp_violations(texts)
        assert len(result) == 1
        assert "Content Security Policy" in result[0]

    def test_csp_violations_matches_refused_to(self):
        """'Refused to' text is flagged."""
        texts = [
            "Refused to load the script because it violates the CSP",
            "ordinary console message",
        ]
        result = csp_violations(texts)
        assert len(result) == 1
        assert "Refused to" in result[0]

    def test_csp_violations_case_sensitive(self):
        """Match is case-sensitive: 'refused to' (lowercase) is not flagged."""
        texts = ["refused to load the script", "CONTENT SECURITY POLICY violation"]
        result = csp_violations(texts)
        assert result == []

    def test_csp_violations_no_match(self):
        """Ordinary console messages are not flagged."""
        texts = ["page loaded", "click handler fired", "API response received"]
        result = csp_violations(texts)
        assert result == []

    def test_csp_violations_empty(self):
        """Empty input returns empty list."""
        assert csp_violations([]) == []


@pytest.mark.story("U800")
class TestBuiltInCsp:
    base_policy = {
        "base-uri": {"'self'"},
        "default-src": {"'self'"},
        "connect-src": {"'self'"},
        "object-src": {"'none'"},
        "font-src": {"'self'"},
        "style-src": {"'self'"},
        "script-src": {"'self'"},
        "frame-ancestors": {"'none'"},
        "form-action": {"'self'"},
        "img-src": {"'self'", "data:"},
    }

    @staticmethod
    def _policy(response):
        assert response.status_code == 200
        return {
            directive: set(sources)
            for directive, *sources in (
                part.split() for part in response["Content-Security-Policy"].split(";")
            )
        }

    @pytest.mark.django_db
    def test_plain_page_keeps_full_policy(self, client):
        assert self._policy(client.get(reverse("login"))) == self.base_policy

    def test_design_page_keeps_full_policy_with_inline_style_attributes(self, login, site_admin):
        response = login(site_admin).get(reverse("site_design"))
        assert self._policy(response) == {
            **self.base_policy,
            "style-src-attr": {"'unsafe-inline'"},
        }

    def test_appends_sources_without_mutating_the_base_policy(self):
        origin = "https://x.example"
        policy = csp_with("form-action", origin, origin)
        assert policy == {**settings.SECURE_CSP, "form-action": (CSP.SELF, origin)}
        assert csp_with("form-action", origin) == policy
        assert settings.SECURE_CSP["form-action"] == (CSP.SELF,)

    def test_adds_a_directive_missing_from_the_base_policy(self):
        policy = csp_with("style-src-attr", CSP.UNSAFE_INLINE)
        assert policy == {**settings.SECURE_CSP, "style-src-attr": (CSP.UNSAFE_INLINE,)}
        assert "style-src-attr" not in settings.SECURE_CSP

    def test_uses_django_csp_middleware(self):
        assert "csp" not in settings.INSTALLED_APPS
        assert all(not entry.startswith("csp.") for entry in settings.MIDDLEWARE)
        assert "django.middleware.csp.ContentSecurityPolicyMiddleware" in settings.MIDDLEWARE
