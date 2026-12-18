from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET

from sandbox import conf
from sandbox.models import DemoSandbox


@require_GET
def _room_checked(request):
    has_room = DemoSandbox.objects.filter(claimed_at__isnull=True, ended_at__isnull=True).exists()
    response = JsonResponse({"has_room": has_room})
    response["Cache-Control"] = "public, max-age=30"
    return response


def room(request):
    if not conf.demo_mode():
        raise Http404
    return _room_checked(request)
