from django.http import Http404, HttpResponse, HttpResponseNotAllowed

from sandbox.conf import demo_mode

PLACEHOLDER = "The demo is not ready yet."


def landing(request):
    if not demo_mode():
        raise Http404
    return HttpResponse(PLACEHOLDER, content_type="text/plain")


def start(request):
    if not demo_mode():
        raise Http404
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    return HttpResponse(PLACEHOLDER, content_type="text/plain")
