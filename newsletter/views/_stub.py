"""Stub views: plain "not built yet" 501 pages."""

from django.http import HttpResponse


def not_built(request, **kw):
    """Placeholder view returning 501 until the slice builds the real page."""
    return HttpResponse(
        "<h1>Not built yet</h1><p>This newsletter page is not built yet.</p>",
        status=501,
        content_type="text/html",
    )
