"""Hit point pages. Not built yet: every page is a 404."""

from django.http import Http404


def hit_points(request, club_slug, pk):
    raise Http404


def history(request, club_slug, pk):
    raise Http404


def clear(request, club_slug, pk, row_pk):
    raise Http404
