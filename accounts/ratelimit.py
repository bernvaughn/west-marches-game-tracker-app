"""Rate limiting utilities using Django's cache framework."""

import time
from collections.abc import Callable
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


def get_client_ip(request: HttpRequest) -> str:
    """Extract the client IP address from the request.

    Returns REMOTE_ADDR by default: it is the IP of the immediate peer and
    cannot be spoofed by the sender. X-Forwarded-For is only used when
    RATELIMIT_TRUST_XFF is enabled, i.e. the app sits behind a single trusted
    proxy that replaces the header with the real client IP.
    """
    if getattr(settings, "RATELIMIT_TRUST_XFF", False):
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            # Take the first IP in the chain (client IP)
            return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def get_rate_limit_key(
    prefix: str,
    identifier: str,
    window: int,
) -> str:
    """Generate a cache key for rate limiting."""
    return f"ratelimit:{prefix}:{identifier}:{window}"


def check_rate_limit(
    key: str,
    limit: int,
    window: int,
) -> tuple[bool, int, int]:
    """
    Check if the rate limit has been exceeded.

    Returns:
        tuple: (allowed, remaining, retry_after)
    """
    current = cache.get(key, 0)
    if current >= limit:
        # Some cache backends (like DummyCache) don't support ttl
        try:
            ttl = cache.ttl(key)
        except AttributeError:
            ttl = window
        retry_after = max(ttl, 1) if ttl > 0 else window
        return False, 0, retry_after

    # Increment the counter
    new_count = cache.incr(key) if current > 0 else 1
    if current == 0:
        # Some cache backends (like DummyCache) don't support expire
        try:
            cache.expire(key, window)
        except AttributeError:
            # Fallback: set with timeout
            cache.set(key, new_count, window)

    remaining = max(limit - new_count, 0)
    try:
        ttl = cache.ttl(key)
    except AttributeError:
        ttl = window
    retry_after = max(ttl, 1) if ttl > 0 else window
    return True, remaining, retry_after


def add_rate_limit_headers(
    response: HttpResponse, limit: int, remaining: int, retry_after: int
) -> None:
    """Add rate limit headers to the response."""
    response["X-RateLimit-Limit"] = str(limit)
    response["X-RateLimit-Remaining"] = str(remaining)
    response["Retry-After"] = str(retry_after)


def _build_429_response(
    request: HttpRequest,
    limit: int,
    remaining: int,
    retry_after: int,
    html_429: bool = False,
) -> HttpResponse:
    """Build a 429 response, optionally as a styled HTML page."""
    if html_429:
        # Format wait time for display
        if retry_after < 60:
            wait_text = f"{retry_after} second{'s' if retry_after != 1 else ''}"
        elif retry_after < 3600:
            minutes = (retry_after + 59) // 60
            wait_text = f"{minutes} minute{'s' if minutes != 1 else ''}"
        else:
            hours = (retry_after + 3599) // 3600
            wait_text = f"{hours} hour{'s' if hours != 1 else ''}"

        response = render(
            request,
            "429.html",
            {
                "retry_after": retry_after,
                "wait_text": wait_text,
            },
            status=429,
        )
    else:
        response = HttpResponse(
            "Rate limit exceeded. Please try again later.",
            status=429,
        )
    add_rate_limit_headers(response, limit, remaining, retry_after)
    return response


def rate_limit(
    prefix: str,
    limit: int | Callable[[], int],
    window: int | Callable[[], int],
    key_func: Callable[..., str] | None = None,
    count_methods: tuple[str, ...] | None = None,
    html_429: bool = False,
):
    """
    Decorator to apply rate limiting to a view.

    `limit` and `window` may be integers or zero-argument callables. Callables
    are resolved on every request, which keeps the rate limit responsive to
    `override_settings` in tests and to runtime changes of the setting.

    Args:
        prefix: A prefix for the cache key (e.g., 'login', 'password_change')
        limit: Maximum number of requests allowed in the window
        window: Time window in seconds
        key_func: Optional function to extract the rate limit key from the request.
                  Can accept the request and any view kwargs.
                  Defaults to client IP.
        count_methods: Optional tuple of HTTP methods to count toward the limit.
                       If None (default), all methods are counted (current behaviour).
                       Example: ("POST",) counts only POST requests.
        html_429: If True, return a styled HTML page extending base.html for 429 responses.
                  If False (default), return a bare text response.
    """
    if key_func is None:
        key_func = get_client_ip

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request: HttpRequest, *args, **kwargs) -> HttpResponse:

            # Skip rate limit check for methods not in count_methods
            if count_methods is not None and request.method not in count_methods:
                return view_func(request, *args, **kwargs)

            limit_value = limit() if callable(limit) else limit
            window_value = window() if callable(window) else window
            identifier = key_func(request, *args, **kwargs)
            cache_key = get_rate_limit_key(prefix, identifier, window_value)
            allowed, remaining, retry_after = check_rate_limit(cache_key, limit_value, window_value)

            if not allowed:
                return _build_429_response(request, limit_value, remaining, retry_after, html_429)

            response = view_func(request, *args, **kwargs)
            add_rate_limit_headers(response, limit_value, remaining, retry_after)
            return response

        return wrapped

    return decorator


class RateLimitMixin:
    """
    Mixin to add rate limiting to class-based views.

    Subclasses must define:
        ratelimit_prefix: str - prefix for cache key
        ratelimit_limit: int - max requests allowed
        ratelimit_window: int - time window in seconds
        ratelimit_key_func: Optional[Callable] - function to extract key from request

    Optional attributes:
        ratelimit_count_methods: Optional[tuple[str, ...]] - HTTP methods to count.
            If None (default), all methods are counted.
        ratelimit_html_429: bool - if True, return styled HTML page for 429.
    """

    ratelimit_prefix: str = ""
    ratelimit_limit: int = 5
    ratelimit_window: int = 60
    ratelimit_key_func: Callable[[HttpRequest], str] | None = None
    ratelimit_count_methods: tuple[str, ...] | None = None
    ratelimit_html_429: bool = False

    def dispatch(self, request, *args, **kwargs):
        if not self.ratelimit_prefix:
            return super().dispatch(request, *args, **kwargs)

        # Skip rate limit check for methods not in count_methods
        if (
            self.ratelimit_count_methods is not None
            and request.method not in self.ratelimit_count_methods
        ):
            return super().dispatch(request, *args, **kwargs)

        if self.ratelimit_key_func is None:
            key_func = get_client_ip
        else:
            key_func = self.ratelimit_key_func

        identifier = key_func(request)
        cache_key = get_rate_limit_key(self.ratelimit_prefix, identifier, self.ratelimit_window)
        allowed, remaining, retry_after = check_rate_limit(
            cache_key, self.ratelimit_limit, self.ratelimit_window
        )

        if not allowed:
            return _build_429_response(
                request,
                self.ratelimit_limit,
                remaining,
                retry_after,
                self.ratelimit_html_429,
            )

        response = super().dispatch(request, *args, **kwargs)
        add_rate_limit_headers(response, self.ratelimit_limit, remaining, retry_after)
        return response


def check_fixed_window(
    prefix: str,
    identifier: str,
    limit: int,
    window: int,
    now: float | None = None,
) -> tuple[bool, int, int]:
    """Count a hit in a fixed time window. Works on any cache backend.

    The bucket number is part of the key, so a counter never has to expire to
    reset. Each write sets an explicit timeout, because FileBasedCache has no
    native incr and would otherwise apply the 300 second default on every hit.
    The get/set pair is not atomic. That is fine for the single-worker demo.

    Returns:
        tuple: (allowed, remaining, retry_after)
    """
    if now is None:
        now = time.time()
    bucket = int(now // window)
    retry_after = max(int(window - now % window), 1)
    key = get_rate_limit_key(prefix, f"{identifier}:{bucket}", window)
    current = cache.get(key, 0)
    if current >= limit:
        return False, 0, retry_after
    cache.set(key, current + 1, window * 2)
    return True, max(limit - current - 1, 0), retry_after


def too_many_requests(
    request: HttpRequest, limit: int, retry_after: int, html: bool = False
) -> HttpResponse:
    """Build a 429 response with rate limit headers."""
    return _build_429_response(request, limit, 0, retry_after, html)
