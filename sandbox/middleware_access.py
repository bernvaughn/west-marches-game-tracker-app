from django.http import HttpResponse
from django.shortcuts import render

from sandbox import conf
from sandbox.models import DemoSandbox
from sandbox.policy import club_matches, is_allowed

ROBOTS_TXT = "User-agent: *\nDisallow: /\n"
NOINDEX = "noindex, nofollow"


class DemoAccessMiddleware:
    """Lockdown of risky pages in demo mode. Does nothing when demo mode is off."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not conf.demo_mode():
            return self.get_response(request)
        if request.path == "/robots.txt":
            response = HttpResponse(ROBOTS_TXT, content_type="text/plain")
        else:
            response = self.get_response(request)
        response["X-Robots-Tag"] = NOINDEX
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not conf.demo_mode():
            return None
        sandbox = getattr(request, "demo_sandbox", None)
        if sandbox is None:
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated:
                sandbox = DemoSandbox.objects.for_user(user)
        match = request.resolver_match
        if not is_allowed(match, sandbox is not None) or not club_matches(match, sandbox):
            return render(request, "sandbox/not_in_demo.html", status=404)
        return None
