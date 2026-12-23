"""Rate limiting utilities using Django's cache framework."""

import hashlib
import ipaddress
import math
import time
from collections.abc import Callable
from functools import wraps

from django.conf import settings
from django.core.cache import cache, caches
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
        x_forwarded_for = request.headers.get("X-Forwarded-For")
        if x_forwarded_for:
            # Take the first IP in the chain (client IP)
            return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def ip_limit_identity(address: str) -> str:
    """Return the rate limit identity of an address.

    IPv4 stays whole, IPv6 becomes its /64 network, and an IPv4-mapped IPv6
    address becomes its IPv4 address. Text that is not an address is unchanged.
    """
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped is not None:
        return str(ip.ipv4_mapped)
    return str(ipaddress.IPv6Network((int(ip) >> 64 << 64, 64)))


def client_limit_key(request, *args, **kwargs) -> str:
    """Default key function: the rate limit identity of the client IP."""
    return ip_limit_identity(get_client_ip(request))


def lockout_cache():
    """Return the cache for lockout counters, or the default cache without one."""
    if "lockouts" in settings.CACHES:
        return caches["lockouts"]
    return cache


def get_rate_limit_key(
    prefix: str,
    identifier: str,
    window: int,
) -> str:
    """Generate a cache key for rate limiting."""
    return f"ratelimit:{prefix}:{identifier}:{window}"


def _read_window(key: str, window: int, now: float, store=None) -> tuple[float, int]:
    """Return (start, count) for a live window, or (now, 0) for a fresh one."""
    value = (cache if store is None else store).get(key)
    if isinstance(value, (tuple, list)) and len(value) == 2:
        start, count = value
        if isinstance(start, (int, float)) and isinstance(count, int) and now - start < window:
            return start, count
    return now, 0


def count_in_window(
    key: str, limit: int, window: int, now: float | None = None, store=None
) -> tuple[bool, int, int]:
    """Count one hit in a window that starts at the first hit.

    The value holds (start, count) and every write passes the time left as an
    explicit timeout, because BaseCache.incr on file and database caches resets
    the timeout to 300 s. The get/set pair is not atomic, so two workers can
    undercount by a few hits. Each file write is atomic.

    Returns:
        tuple: (allowed, remaining, retry_after)
    """
    if now is None:
        now = time.time()
    start, count = _read_window(key, window, now, store)
    left = max(math.ceil(start + window - now), 1)
    if count >= limit:
        return False, 0, left
    (cache if store is None else store).set(key, (start, count + 1), timeout=left)
    return True, limit - count - 1, left


def peek_window(
    key: str, limit: int, window: int, now: float | None = None, store=None
) -> tuple[bool, int]:
    """Return (blocked, retry_after) for a window without counting a hit."""
    if now is None:
        now = time.time()
    start, count = _read_window(key, window, now, store)
    return count >= limit, max(math.ceil(start + window - now), 1)


def login_account_key(email: str) -> str:
    """Cache key for an account's failed sign-in counter (no raw email stored)."""
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
    return f"ratelimit:login_account:{digest}"


def login_device_key(email: str, mark: str) -> str:
    """Cache key for the tries of one known device against one account."""
    raw = f"{email.strip().lower()}:{mark}"
    return f"ratelimit:login_device:{hashlib.sha256(raw.encode('utf-8')).hexdigest()}"


def clear_login_failures(sender, user, **kwargs) -> None:
    """password_set receiver: a new password clears the failed sign-in counter."""
    if getattr(user, "email", ""):
        lockout_cache().delete(login_account_key(user.email))


def check_rate_limit(
    key: str,
    limit: int,
    window: int,
    store=None,
) -> tuple[bool, int, int]:
    """
    Check if the rate limit has been exceeded.

    Returns:
        tuple: (allowed, remaining, retry_after)
    """
    return count_in_window(key, limit, window, store=store)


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
    lockout: bool = False,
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
        lockout: If True, keep the counter in the lockout cache, not the default one.
    """
    if key_func is None:
        key_func = client_limit_key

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
            allowed, remaining, retry_after = check_rate_limit(
                cache_key, limit_value, window_value, store=lockout_cache() if lockout else None
            )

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
            key_func = client_limit_key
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
