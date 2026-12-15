from django.http import Http404, HttpResponse, HttpResponseNotAllowed

from sandbox.conf import demo_mode


def end(request):
    if not demo_mode():
        raise Http404
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    return HttpResponse("The demo is not ready yet.", content_type="text/plain")
