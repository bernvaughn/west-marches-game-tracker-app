from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from sandbox import conf
from sandbox.claim import CLAIMED, EXISTING, FULL, claim_sandbox
from sandbox.models import DemoSandbox


def _live_sandbox(request):
    sandbox = DemoSandbox.objects.for_user(request.user)
    if sandbox is not None and sandbox.is_expired(timezone.now()):
        return None
    return sandbox


def _landing(request):
    sandbox = _live_sandbox(request)
    if sandbox is not None:
        sandbox = DemoSandbox.objects.select_related("club").get(pk=sandbox.pk)
    return render(request, "sandbox/landing.html", {"demo_sandbox": sandbox})


@require_GET
def _landing_checked(request):
    return _landing(request)


def landing(request):
    if not conf.demo_mode():
        raise Http404
    return _landing_checked(request)


@require_POST
def _start_checked(request):
    result = claim_sandbox(request)
    if result.outcome in (CLAIMED, EXISTING):
        return redirect("characters:create", club_slug=result.sandbox.club.slug)
    reason = "full" if result.outcome == FULL else "ip_limited"
    status = 503 if result.outcome == FULL else 429
    response = render(
        request,
        "sandbox/full.html",
        {"reason": reason, "limit": conf.claims_per_ip_per_day()},
        status=status,
    )
    response["Retry-After"] = str(result.retry_after)
    return response


def start(request):
    if not conf.demo_mode():
        raise Http404
    return _start_checked(request)
