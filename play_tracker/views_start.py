"""Stub owned by S4. It answers 404 until that slice lands."""

from django.http import Http404


def start(request, club_slug, pk):
    raise Http404
