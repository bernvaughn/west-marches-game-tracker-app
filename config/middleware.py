"""Security headers middleware for additional protection."""

import logging
import time
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.db import connection
from django.http import HttpResponse
from django.shortcuts import resolve_url
from django.utils.http import url_has_allowed_host_and_scheme

slow_logger = logging.getLogger("wm.slow_request")
_clock = time.perf_counter  # tests patch this


class SlowRequestLogMiddleware:
    """Log one WARNING line for each request slower than SETTINGS.SLOW_REQUEST_MS.

    The line holds the method, URL pattern, status, milliseconds and query count.
    It never holds the raw path, query string, user, club, header or SQL.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        limit = settings.SLOW_REQUEST_MS
        if limit <= 0:
            return self.get_response(request)
        counter = [0]

        def count(execute, sql, params, many, context):
            counter[0] += 1
            return execute(sql, params, many, context)

        start = _clock()
        with connection.execute_wrapper(count):
            response = self.get_response(request)
        ms = round((_clock() - start) * 1000)
        if ms > limit:
            match = getattr(request, "resolver_match", None)
            route = (match.route if match else "") or "unresolved"
            slow_logger.warning(
                "slow_request method=%s route=%s status=%s ms=%d queries=%d",
                request.method,
                route,
                response.status_code,
                ms,
                counter[0],
            )
        return response


class SecurityHeadersMiddleware:
    """Add security headers to all responses.

    Headers added:
    - Referrer-Policy: strict-origin-when-cross-origin
    - Permissions-Policy: restrictive defaults (disable most browser features)
    - Cross-Origin-Opener-Policy: same-origin
    - Cross-Origin-Embedder-Policy: require-corp
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        self.add_security_headers(response)
        return response

    @staticmethod
    def add_security_headers(response: HttpResponse) -> None:
        """Add security headers to the response."""
        # Referrer-Policy: strict-origin-when-cross-origin
        # Sends origin, path, and query string for same-origin requests.
        # Sends only origin for cross-origin requests with same security level (HTTPS->HTTPS).
        # Sends no referrer for cross-origin requests to less secure destinations (HTTPS->HTTP).
        response["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions-Policy: restrictive defaults
        # Disables access to most browser features and APIs by default.
        # Features can be explicitly enabled per-origin if needed.
        response["Permissions-Policy"] = (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )

        # Cross-Origin-Opener-Policy: same-origin
        # Isolates the browsing context from cross-origin documents.
        # Prevents cross-origin documents from sharing the same browsing context group.
        response["Cross-Origin-Opener-Policy"] = "same-origin"

        # Cross-Origin-Embedder-Policy: require-corp
        # Requires cross-origin resources to explicitly opt-in via CORS or CORP headers.
        # Prevents loading of cross-origin resources that don't grant permission.
        response["Cross-Origin-Embedder-Policy"] = "require-corp"


class HtmxLoginRedirectMiddleware:
    """Send a signed-out htmx request to the sign-in page.

    htmx follows a 302 and swaps the login page into the target. For an htmx request
    that is redirected to the login page, return an empty 200 with ``HX-Redirect``
    so the browser leaves the page and comes back to the current page after sign-in.
    """

    REDIRECT_CODES = (301, 302, 303, 307, 308)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.headers.get("HX-Request") != "true":
            return response
        if response.status_code not in self.REDIRECT_CODES:
            return response
        location = response.get("Location", "")
        login_path = resolve_url(settings.LOGIN_URL)
        if urlsplit(location).path != login_path:
            return response
        target = self._target(request, login_path) or location
        new_response = HttpResponse(status=200)
        new_response["HX-Redirect"] = target
        new_response.cookies = response.cookies
        return new_response

    @staticmethod
    def _target(request, login_path):
        current = urlsplit(request.headers.get("HX-Current-URL", ""))
        host = request.get_host()
        if not current.netloc or current.netloc != host:
            return None
        next_url = current.path or "/"
        if current.query:
            next_url += "?" + current.query
        if not url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={host}, require_https=request.is_secure()
        ):
            return None
        return f"{login_path}?{urlencode({'next': next_url})}"
