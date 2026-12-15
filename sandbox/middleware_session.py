from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone

from sandbox import conf, policy
from sandbox.models import DemoSandbox

SEEN_INTERVAL = timedelta(seconds=60)


def _passes_through(path):
    return path == "/robots.txt" or path.startswith("/" + settings.STATIC_URL.lstrip("/"))


def _to_landing(request):
    url = reverse("sandbox:landing")
    if request.headers.get("HX-Request"):
        response = HttpResponse()
        response["HX-Redirect"] = url
        return response
    return redirect(url)


def _is_anonymous_page(request):
    try:
        match = resolve(request.path_info)
    except Resolver404:
        return False
    return match.view_name in policy.ANONYMOUS_NAMES


class DemoSessionMiddleware:
    """Tie each request to the visitor's sandbox in demo mode."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not conf.demo_mode() or _passes_through(request.path):
            return self.get_response(request)
        now = timezone.now()
        sandbox = DemoSandbox.objects.for_user(request.user)
        if sandbox is None:
            if _is_anonymous_page(request):
                return self.get_response(request)
            if request.user.is_authenticated:
                logout(request)
            return _to_landing(request)
        if sandbox.is_expired(now):
            DemoSandbox.objects.filter(pk=sandbox.pk, ended_at__isnull=True).update(ended_at=now)
            logout(request)
            if request.headers.get("HX-Request"):
                return _to_landing(request)
            return render(request, "sandbox/expired.html")
        if sandbox.last_seen_at is None or now - sandbox.last_seen_at >= SEEN_INTERVAL:
            DemoSandbox.objects.filter(pk=sandbox.pk).update(last_seen_at=now)
            sandbox.last_seen_at = now
        request.demo_sandbox = sandbox
        return self.get_response(request)
