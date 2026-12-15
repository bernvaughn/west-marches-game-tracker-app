from django.contrib.auth import logout
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import redirect
from django.utils import timezone

from sandbox.conf import demo_mode
from sandbox.models import DemoSandbox


def end(request):
    if not demo_mode():
        raise Http404
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    sandbox = getattr(request, "demo_sandbox", None)
    if sandbox is not None:
        DemoSandbox.objects.filter(pk=sandbox.pk, ended_at__isnull=True).update(
            ended_at=timezone.now()
        )
    logout(request)
    return redirect("sandbox:landing")
