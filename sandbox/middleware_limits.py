"""Request limits and budgets for the demo instance (U347)."""

import os
import time
from datetime import UTC, datetime, timedelta

from django.core.cache import cache
from django.db import connection
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse

from accounts.ratelimit import check_fixed_window, client_limit_key, too_many_requests
from sandbox import conf
from sandbox.models import DemoSandbox

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
DISK_FRACTION = 0.75


def db_used_bytes():
    """Live SQLite pages plus the WAL file. Free pages do not count."""
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA page_count")
        pages = cursor.fetchone()[0]
        cursor.execute("PRAGMA freelist_count")
        free = cursor.fetchone()[0]
        cursor.execute("PRAGMA page_size")
        page_size = cursor.fetchone()[0]
    used = (pages - free) * page_size
    wal = f"{connection.settings_dict['NAME']}-wal"
    if os.path.exists(wal):
        used += os.path.getsize(wal)
    return used


def _seconds_to_midnight():
    now = datetime.fromtimestamp(time.time(), UTC)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(int((tomorrow - now).total_seconds()), 1)


def _bytes_key():
    day = datetime.fromtimestamp(time.time(), UTC).date().isoformat()
    return f"demo:bytes:{day}"


def _try_later(request, reason, status, retry_after, **extra):
    _prepare_for_render(request)
    response = render(request, "sandbox/try_later.html", {"reason": reason, **extra}, status=status)
    response["Retry-After"] = str(retry_after)
    return response


def _prepare_for_render(request):
    """Later middleware has not run yet. Give the navigation safe defaults."""
    for name in ("club", "membership"):
        if not hasattr(request, name):
            setattr(request, name, None)


class DemoLimitsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not conf.demo_mode():
            return self.get_response(request)
        refusal = self._refuse(request)
        if refusal is not None:
            return refusal
        response = self.get_response(request)
        self._count_bytes(response)
        return response

    def _refuse(self, request):
        limit = conf.requests_per_minute()
        allowed, _, retry_after = check_fixed_window(
            "demo_ip", client_limit_key(request), limit, 60
        )
        if not allowed:
            return too_many_requests(request, limit, retry_after)

        if cache.get(_bytes_key(), 0) >= conf.daily_bytes():
            return _try_later(request, "budget", 503, _seconds_to_midnight())

        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        if length > conf.max_body_bytes():
            return HttpResponse("Request body too large.", status=413, content_type="text/plain")

        if request.method == "POST" and request.path == reverse("sandbox:start"):
            if db_used_bytes() > DISK_FRACTION * conf.max_db_mb() * 1024 * 1024:
                return _try_later(request, "disk", 503, 3600)

        return self._check_writes(request)

    def _check_writes(self, request):
        if request.method in SAFE_METHODS or not request.user.is_authenticated:
            return None
        if request.path in {
            reverse("sandbox:start"),
            reverse("sandbox:end"),
            reverse("logout"),
        }:
            return None
        sandbox = DemoSandbox.objects.for_user(request.user)
        if sandbox is None:
            return None
        cap = conf.writes_per_sandbox()
        if sandbox.write_count >= cap:
            expires = sandbox.expires_at()
            wait = int((expires - datetime.now(UTC)).total_seconds()) if expires else 60
            return _try_later(request, "writes", 429, max(wait, 60), limit=cap)
        limit = conf.posts_per_minute()
        allowed, _, retry_after = check_fixed_window("demo_post", str(sandbox.pk), limit, 60)
        if not allowed:
            _prepare_for_render(request)
            return too_many_requests(request, limit, retry_after, html=True)
        DemoSandbox.objects.filter(pk=sandbox.pk).update(write_count=F("write_count") + 1)
        return None

    def _count_bytes(self, response):
        if response.streaming:
            size = int(response.get("Content-Length") or 0)
        else:
            size = len(response.content)
        key = _bytes_key()
        # Single sync worker: the non-atomic get/set is fine.
        cache.set(key, cache.get(key, 0) + size, _seconds_to_midnight() + 3600)
